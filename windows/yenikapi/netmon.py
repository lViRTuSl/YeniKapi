"""ETW olaylarını uygulama başına sayaçlara, canlı hızlara ve uç nokta kayıtlarına dönüştürür.
Olay iş parçacığında yalnızca hafif sayma yapılır; ağır işler (süreç adı, veritabanı) periyodik."""
from __future__ import annotations

import ipaddress
import logging
import os
import threading
import time

import psutil

from .etw import NET_EVENTS, EtwSession, parse_net

log = logging.getLogger("netmon")

SYSTEM = ("Sistem", "")


class NetMonitor:
    def __init__(self, stats, track_endpoints: bool, save_usage: bool = True):
        self.stats = stats
        self.track = track_endpoints
        self.save_usage = save_usage
        self._last_ips = time.time()
        self.lock = threading.Lock()
        self.session: EtwSession | None = None
        self.pid_app: dict[int, tuple[str, str, float]] = {}
        self.local_ips: set = set()
        self.dns: dict[str, str] = {}
        self.app_tick: dict[int, list[int]] = {}      # pid -> [rx, tx] (son tick'ten beri)
        self.app_flush: dict[tuple, list[int]] = {}   # (app, path) -> [rx, tx] (son kayıttan beri)
        self.session_total: dict[str, list[int]] = {} # app -> [rx, tx] (oturum)
        self.flows: dict[tuple, list] = {}            # (pid, proto, rip, rport) -> [rx, tx, first, last, flushed_rx, flushed_tx, counted]
        self.live: dict[str, tuple[int, int]] = {}    # app -> hız (B/s)
        self.paths: dict[str, str] = {}
        self._be = None          # port bayt sırası (kendini ayarlar)
        self._votes = [0, 0]
        self._last_tick = time.time()
        self._last_flush = time.time()
        self.error = ""
        self._refresh_ips()

    # ---- yaşam döngüsü ----
    def start(self) -> bool:
        self.session = EtwSession(self._on_net, self._on_dns if self.track else None)
        try:
            ok = self.session.start()
        except Exception as e:  # ör. Windows dışı / yetki yok
            self.session.error = str(e)
            ok = False
        if not ok:
            self.error = "ETW başlatılamadı: " + self.session.error
            log.warning(self.error)
            self.session = None
        return ok

    def stop(self):
        if self.session:
            self.session.stop()
            self.session = None
        self.flush(force=True)

    # ---- olaylar (ETW iş parçacığı) ----
    def _on_net(self, eid: int, data: bytes):
        if self._be is None:
            self._calibrate(eid, data)
            return
        ev = parse_net(eid, data, self._be)
        if not ev:
            return
        pid, size, proto, v6, send, a, pa, b, pb = ev
        if a.is_loopback and b.is_loopback:
            return  # yerel proxy trafiği iki kez sayılmasın
        if str(b) in self.local_ips or b.is_loopback:
            rip, rport = a, pa
        else:
            rip, rport = b, pb
        now = time.time()
        with self.lock:
            c = self.app_tick.setdefault(pid, [0, 0])
            c[1 if send else 0] += size
            if self.track:
                k = (pid, proto, str(rip), rport)
                f = self.flows.get(k)
                if f is None:
                    if len(self.flows) > 20000:
                        return
                    f = self.flows[k] = [0, 0, now, now, 0, 0, False]
                f[1 if send else 0] += size
                f[3] = now

    def _calibrate(self, eid, data):
        """Port bayt sırasını iyi bilinen portlara göre belirler (ağ sırası beklenir)."""
        well = {53, 80, 443, 853, 5228, 8080, 993, 587}
        for i, be in enumerate((True, False)):
            ev = parse_net(eid, data, be)
            if ev and (ev[6] in well or ev[8] in well):
                self._votes[i] += 1
        if sum(self._votes) >= 20:
            self._be = self._votes[0] >= self._votes[1]
            log.info("port bayt sırası: %s", "big-endian" if self._be else "little-endian")

    def _on_dns(self, name: str, ips: list[str]):
        if len(self.dns) > 20000:
            self.dns.clear()
        for ip in ips:
            self.dns[ip] = name

    # ---- periyodik (UI zamanlayıcısı) ----
    def _refresh_ips(self):
        ips = set()
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                ips.add(a.address.split("%")[0])
        self.local_ips = ips

    def app_of(self, pid: int) -> tuple[str, str]:
        if pid in (0, 4):
            return SYSTEM
        now = time.time()
        c = self.pid_app.get(pid)
        if c and now - c[2] < 300:
            return c[0], c[1]
        try:
            p = psutil.Process(pid)
            path = p.exe()
            name = os.path.basename(path) or p.name()
        except Exception:
            name, path = (c[0], c[1]) if c else (f"PID {pid}", "")
        if name.lower() == "ciadpi.exe":
            name = "ByeDPI (proxy üzerinden)"
        self.pid_app[pid] = (name, path, now)
        if len(self.pid_app) > 5000:
            self.pid_app = {k: v for k, v in self.pid_app.items() if now - v[2] < 300}
        return name, path

    def tick(self):
        """Canlı hızları hesaplar; dakikada bir veritabanına yazar. Yaklaşık 1 sn'de bir çağrılır."""
        now = time.time()
        dt = max(now - self._last_tick, 0.2)
        self._last_tick = now
        with self.lock:
            ticks, self.app_tick = self.app_tick, {}
        live = {}
        for pid, (rx, tx) in ticks.items():
            name, path = self.app_of(pid)
            self.paths[name] = path
            l = live.get(name, (0, 0))
            live[name] = (l[0] + int(rx / dt), l[1] + int(tx / dt))
            f = self.app_flush.setdefault((name, path), [0, 0])
            f[0] += rx
            f[1] += tx
            s = self.session_total.setdefault(name, [0, 0])
            s[0] += rx
            s[1] += tx
        self.live = live
        if now - self._last_flush >= 60:
            self.flush()
        if now - self._last_ips >= 60:
            self._last_ips = now
            self._refresh_ips()

    def flush_if_stale(self, secs: float):
        if time.time() - self._last_flush >= secs:
            self.tick()
            self.flush()

    def live_flows(self, limit=300):
        now = time.time()
        out = []
        with self.lock:
            items = list(self.flows.items())
        for (pid, proto, ip, port), f in items:
            if now - f[3] > 30:
                continue
            name, _ = self.app_of(pid)
            out.append((name, proto, ip, port, self.dns.get(ip), f[0], f[1], f[2], f[3]))
        out.sort(key=lambda x: -x[8])
        return out[:limit]

    def flush(self, force=False):
        now = time.time()
        self._last_flush = now
        usage = [(now, a, p, rx, tx) for (a, p), (rx, tx) in self.app_flush.items() if rx + tx > 0]
        self.app_flush = {}
        eps = []
        if self.track:
            with self.lock:
                items = list(self.flows.items())
                for k, f in items:
                    if now - f[3] > 300 or force:
                        del self.flows[k]
            for (pid, proto, ip, port), f in items:
                drx, dtx = f[0] - f[4], f[1] - f[5]
                if drx + dtx <= 0 and f[6]:
                    continue
                name, _ = self.app_of(pid)
                eps.append((now, name, ip, port, proto, self.dns.get(ip), drx, dtx, 0 if f[6] else 1))
                f[4], f[5], f[6] = f[0], f[1], True
        try:
            if usage and self.save_usage:
                self.stats.add_usage(usage)
            if eps:
                self.stats.add_endpoints(eps)
        except Exception:
            log.exception("db")
