"""Otomatik strateji kontrolü: belirli aralıklarla ve ağ değişince, canlı bağlantıyı kesmeden en hızlı ve
sorunsuz stratejiyi bulup uygular.

- ByeDPI: adaylar test portunda ayrı ciadpi.exe ile ölçülür (canlı proxy'ye dokunulmaz); geçiş kullanıcı
  boştayken yapılır (ciadpi yeniden başlar), mevcut strateji çalışmıyorsa hemen.
- GoodbyeDPI: yalnızca yeni bağlantıların ilk paketlerine dokunduğu için geçişte açık bağlantılar kopmaz.
  Adaylar ise canlı süreç yerine geçici olarak çalıştırılarak ölçülür; bu yüzden yalnızca kullanıcı boştayken
  (ya da mevcut strateji zaten çalışmıyorsa) yapılır.
"""
from __future__ import annotations

import logging
import socket
import threading
import time

from . import probe
from . import strategies as st
from .winutil import IS_WIN

log = logging.getLogger("autotune")
IDLE_S = 180            # kullanıcı bu kadar süredir dokunmuyorsa "boş"
WAIT_IDLE_S = 15 * 60   # mevcut çalışıyorsa daha iyisine geçmek için en fazla bu kadar boş an beklenir


def decide(cur: str, live_ok: bool, results: list[tuple[str, float | None]], managed: bool):
    """(eylem, en_iyi, mevcut_ms). eylem: none | now | idle | warn. Süreler saniye."""
    cur_ms = next((ms for a, ms in results if a == cur), None)
    ok = [(a, ms) for a, ms in results if ms is not None]
    if not ok:
        return "none", None, cur_ms
    best = min(ok, key=lambda x: x[1])
    broken = not live_ok and cur_ms is None
    faster = cur_ms is not None and best[1] <= cur_ms * 0.75 and cur_ms - best[1] >= 0.08
    if best[0] == cur or not (broken or faster):
        return "none", best, cur_ms
    if not managed:
        return ("warn" if broken else "none"), best, cur_ms
    return ("now" if broken else "idle"), best, cur_ms


def user_idle_s() -> float:
    if not IS_WIN:
        return 0.0
    import ctypes
    from ctypes import wintypes

    class LII(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
    li = LII(ctypes.sizeof(LII), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0


def local_ip() -> str:
    """Varsayılan çıkış arayüzünün adresi (paket gönderilmez); Wi‑Fi/Ethernet/hotspot değişince değişir."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 53))
            return s.getsockname()[0]
    except OSError:
        return ""


def median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2]


class Tuner:
    def __init__(self, ctl):
        self.ctl = ctl
        self.info = ""                 # Ayarlar'da gösterilen son sonuç
        self._lock = threading.Lock()
        self._next = time.time() + 90
        self._net = local_ip()
        self._net_at = 0.0
        self._stop = threading.Event()
        threading.Thread(target=self._loop, name="autotune", daemon=True).start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        while not self._stop.wait(5):
            try:
                s = self.ctl.store.s
                ip = local_ip()
                if ip != self._net:
                    self._net = ip
                    self._net_at = time.time() + 8 if ip else 0     # ağ değişti: oturunca kontrol
                due_net = self._net_at and time.time() >= self._net_at
                due_time = s.auto_tune_min > 0 and time.time() >= self._next
                if (due_net or due_time) and s.auto_tune_min > 0:
                    self._net_at = 0
                    self._next = time.time() + s.auto_tune_min * 60
                    self.run_once(periodic=not due_net)
            except Exception:
                log.exception("otomatik ayar")

    # ---- tek tur ----
    def run_once(self, periodic: bool):
        eng = self.ctl.engine
        if not eng.running or self.ctl.scanning or not self._lock.acquire(blocking=False):
            return
        try:
            s = self.ctl.store.s
            cur = st.desync_args(s)
            managed = not s.use_custom and (s.gdpi_preset if s.engine == "gdpi" else s.byedpi_preset) == "auto"
            ip = probe.resolve(probe.TARGET)
            live = self._live(eng, ip)
            cands = [cur] + [a for a in st.scan_candidates(s.engine, s.banned) if a != cur]
            if eng.active_engine == "byedpi":
                results = [(a, self._m(probe.try_byedpi(s, a, ip, n=3))) for a in cands]
            else:
                # GoodbyeDPI adaylarını ölçmek canlı süreci geçici olarak değiştirir: yalnızca boşta ya da bozuksa
                if live is not None and user_idle_s() < IDLE_S:
                    self._set_info(live, None)
                    return
                results = eng.with_gdpi_paused(lambda: [(a, self._m(probe.try_gdpi(s, a, ip, n=3))) for a in cands])
            act, best, cur_ms = decide(cur, live is not None, results, managed)
            self._set_info(live if live is not None else cur_ms, None)
            if act == "warn":
                self.ctl.notify("Seçili strateji çalışmıyor", "Strateji \"Otomatik\" olursa çalışan en hızlı strateji kendiliğinden uygulanır.")
            if act not in ("now", "idle"):
                return
            if act == "idle" and eng.active_engine == "byedpi":
                end = time.time() + WAIT_IDLE_S
                while user_idle_s() < IDLE_S:
                    if time.time() > end or self._stop.is_set() or not eng.running:
                        return
                    time.sleep(10)
            s2 = self.ctl.store.s
            if not eng.running or st.desync_args(s2) != cur:
                return
            if eng.hot_swap(best[0]):
                key = "gdpi_auto" if s2.engine == "gdpi" else "byedpi_auto"
                self.ctl.store.update(**{key: best[0]})
                self._set_info(best[1], cur_ms)
                log.info("otomatik ayar: %s -> %s (%s -> %.0f ms)", cur, best[0], cur_ms and round(cur_ms * 1000), best[1] * 1000)
        finally:
            self._lock.release()

    @staticmethod
    def _m(r):
        ok, sec, _ = r
        return sec if ok else None

    def _live(self, eng, ip):
        try:
            if eng.active_engine == "byedpi":
                return median([probe.via_socks(st.BYEDPI_PORT, ip=ip) for _ in range(2)])
            sys_ip = socket.getaddrinfo(probe.TARGET, 443, socket.AF_INET)[0][4][0]
            return median([probe.direct(ip=sys_ip) for _ in range(2)])
        except Exception:
            return None

    def _set_info(self, now, before):
        t = time.strftime("%H:%M")
        if now is None:
            self.info = f"Son kontrol {t}: mevcut strateji yanıt vermedi"
        elif before is not None:
            self.info = f"Son kontrol {t}: daha hızlı stratejiye geçildi ({before * 1000:.0f} → {now * 1000:.0f} ms)"
        else:
            self.info = f"Son kontrol {t}: {now * 1000:.0f} ms"
        self.ctl.tune_changed()
