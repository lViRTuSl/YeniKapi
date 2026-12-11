"""Motor yöneticisi: GoodbyeDPI (WinDivert, sistem geneli) veya ByeDPI (ciadpi + PAC proxy).
Alt süreç iş nesnesine (Job Object) bağlanır; çökerse geri çekilmeli yeniden başlatılır; sistem ayarları her durumda geri yüklenir."""
from __future__ import annotations

import logging
import socket
import subprocess
import threading
import time
from pathlib import Path

from . import strategies as st
from . import dnsproxy, sysdns, sysproxy
from .paths import bin_dir, data_dir
from .winutil import CREATE_NO_WINDOW, IS_WIN, JobObject

log = logging.getLogger("engine")

IDLE, STARTING, RUNNING, ERROR = "idle", "starting", "running", "error"


class Engine:
    def __init__(self, store, on_state=None):
        self.store = store
        self.on_state = on_state or (lambda *_: None)
        self.state = IDLE
        self.error = ""
        self.since = 0.0
        self.proc: subprocess.Popen | None = None
        self.udp_proc: subprocess.Popen | None = None
        self._udp_out = None
        self.job = JobObject()
        self.pac = sysproxy.PacServer()
        self._lock = threading.RLock()
        self._want = False
        self._watch: threading.Thread | None = None
        self._fails: list[float] = []
        self.active_engine = None
        self.active_args: list[str] = []
        self.dns: dnsproxy.DnsProxy | None = None

    # ---- durum ----
    def _set(self, state, error=""):
        self.state, self.error = state, error
        if state == RUNNING and not self.since:
            self.since = time.time()
        if state != RUNNING:
            self.since = 0.0
        self.on_state(state, error)

    @property
    def running(self):
        return self.state in (RUNNING, STARTING)

    # ---- başlat / durdur ----
    def start(self):
        with self._lock:
            self._want = True
            self._start_locked()
            if self._watch is None or not self._watch.is_alive():
                self._watch = threading.Thread(target=self._watchdog, name="engine-watch", daemon=True)
                self._watch.start()

    def stop(self):
        with self._lock:
            self._want = False
            self._stop_locked()
            self._set(IDLE)

    def restart(self):
        with self._lock:
            if self._want:
                self._stop_locked()
                self._start_locked()

    def _start_locked(self):
        s = self.store.s
        self._set(STARTING)
        try:
            if s.engine == "gdpi":
                self._start_gdpi(s)
            else:
                self._start_byedpi(s)
            if s.voice_udp:
                self._start_voice()
            self._set(RUNNING)
        except Exception as e:
            log.exception("start")
            self._stop_locked()
            self._set(ERROR, str(e))

    def _spawn(self, exe: Path, args: list[str]):
        if not exe.exists():
            raise RuntimeError(f"{exe.name} bulunamadı. Uygulamayı yeniden kurun (antivirüs silmiş olabilir).")
        log.info("spawn %s %s", exe.name, args)
        # Çıktı dosyaya: boru dolup sürecin kilitlenmesi mümkün olmasın
        self._out = open(data_dir() / "engine.log", "wb")
        self.proc = subprocess.Popen([str(exe)] + args, cwd=str(exe.parent), stdout=self._out, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
        self.job.add(self.proc.pid)
        self.active_args = args

    def _start_dns(self, dns: str, port: int) -> bool:
        self.dns = dnsproxy.DnsProxy(dnsproxy.upstream_for(dns))
        if not self.dns.start(port):
            self.dns = None
            return False
        return True

    def _system_dns_local(self, s) -> bool:
        """Sistem DNS'ini yerel sunucuya (127.0.0.1:53) ayarlar; seçilen yöntemle (DoH / özel port) çözer."""
        if s.dns_backup is not None:
            return True
        if not self._start_dns(s.dns, 53):
            return False
        v6 = "::1" if len(self.dns.ports) > 1 else None
        try:
            self.store.update(dns_backup={"items": sysdns.apply("127.0.0.1", v6)})
        except Exception:
            log.exception("sistem DNS'i ayarlanamadı")
            self.dns.stop()
            self.dns = None
            return False
        return True

    def _start_gdpi(self, s):
        fallback = False
        if s.dns == "doh" and not self._system_dns_local(s):
            log.warning("127.0.0.1:53 kullanımda; GoodbyeDPI Yandex 1253 yönlendirmesine geçiyor")
            fallback = True
        bl = None
        if s.host_mode == "list":
            p = data_dir() / "blacklist.txt"
            p.write_text("\n".join(st.host_list(s)) + "\n", encoding="utf-8")
            bl = str(p)
        self._gdpi_opts = (bl, fallback)
        self._spawn(bin_dir() / "goodbyedpi.exe", st.gdpi_args(s, blacklist_path=bl, doh_fallback=fallback))
        self.active_engine = "gdpi"
        time.sleep(1.2)  # WinDivert sürücüsü yüklenirken hata verirse hemen çıkar
        self._check_alive()
        dnsproxy.flush_system_cache()  # önceden zehirlenmiş kayıtlar kalmasın

    def _start_byedpi(self, s):
        if _port_busy(st.BYEDPI_PORT):
            raise RuntimeError(f"{st.BYEDPI_PORT} portu kullanımda (başka bir ByeDPI çalışıyor olabilir).")
        self._spawn(bin_dir() / "ciadpi.exe", st.byedpi_args(s))
        self.active_engine = "byedpi"
        for _ in range(40):
            self._check_alive()
            if _port_busy(st.BYEDPI_PORT):
                break
            time.sleep(0.05)
        else:
            raise RuntimeError("ByeDPI yanıt vermiyor.")
        # Sistem ayarlarını değiştirmeden önce yedekle (çökme sonrası da geri yüklenebilsin)
        if s.proxy_backup is None:
            self.store.update(proxy_backup=_enc(sysproxy.read()))
        url = self.pac.start(st.pac_script(st.host_list(s) if s.byedpi_scope == "list" else None))
        sysproxy.apply_pac(url)
        if s.dns != "system" and s.dns_backup is None:
            # Windows'ta DNS portu seçilemez: yerel sunucu (127.0.0.1:53) seçilen yöntemle (DoH / özel port) çözer
            if not self._system_dns_local(s):
                log.warning("127.0.0.1:53 kullanımda; DNS doğrudan ayarlanıyor")
                ip = st.dns_target(s.dns)[0] if s.dns != "doh" else "1.1.1.1"
                self.store.update(dns_backup={"items": sysdns.apply(ip)})
        dnsproxy.flush_system_cache()

    # ---- otomatik strateji kontrolü ----
    def hot_swap(self, desync: str) -> bool:
        """Yalnızca DPI sürecini yeni stratejiyle yeniler; DNS, proxy, PAC ve ses eşliği yerinde kalır.
        GoodbyeDPI'de açık bağlantılar etkilenmez."""
        with self._lock:
            if self.state != RUNNING or not self.proc:
                return False
            s = self.store.s
            old_args = list(self.active_args)
            if self.active_engine == "gdpi":
                bl, fb = getattr(self, "_gdpi_opts", (None, False))
                args, exe = st.gdpi_args(s, desync=desync, blacklist_path=bl, doh_fallback=fb), "goodbyedpi.exe"
            else:
                args, exe = st.byedpi_args(s, desync=desync), "ciadpi.exe"
            self._kill_proc()
            try:
                self._spawn(bin_dir() / exe, args)
                self._wait_ready()
                self.hot_desync = desync
                return True
            except Exception:
                log.exception("sıcak değişim başarısız; eski stratejiye dönülüyor")
                self._kill_proc()
                self._spawn(bin_dir() / exe, old_args)
                self._wait_ready()
                return False

    def with_gdpi_paused(self, fn):
        """GoodbyeDPI adaylarını ölçmek için canlı süreci geçici durdurur; sonra aynı argümanlarla geri açar.
        Kilit tutulduğu için bekçi bu arada müdahale etmez."""
        with self._lock:
            if self.state != RUNNING or self.active_engine != "gdpi":
                return []
            args = list(self.active_args)
            self._kill_proc()
            try:
                return fn()
            finally:
                self._spawn(bin_dir() / "goodbyedpi.exe", args)
                self._wait_ready()

    def _kill_proc(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        if getattr(self, "_out", None):
            try:
                self._out.close()
            except OSError:
                pass

    def _wait_ready(self):
        if self.active_engine == "gdpi":
            time.sleep(1.2)
            self._check_alive()
        else:
            for _ in range(60):
                self._check_alive()
                if _port_busy(st.BYEDPI_PORT):
                    return
                time.sleep(0.05)
            raise RuntimeError("ByeDPI yanıt vermiyor.")

    def _start_voice(self):
        """Discord ses (UDP) eşlik süreci. Başlamazsa ana motor yine çalışır; yalnızca kaydedilir."""
        exe = bin_dir() / "winws.exe"
        if not exe.exists():
            log.warning("winws.exe yok; sesli kanal desteği kapalı")
            return
        try:
            self._udp_out = open(data_dir() / "voice.log", "wb")
            self.udp_proc = subprocess.Popen([str(exe)] + st.winws_voice_args(str(exe.parent)), cwd=str(exe.parent),
                                             stdout=self._udp_out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                             creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
            self.job.add(self.udp_proc.pid)
        except OSError:
            log.exception("winws başlatılamadı")
            self._stop_voice()

    def _stop_voice(self):
        p, self.udp_proc = self.udp_proc, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        if self._udp_out:
            self._udp_out.close()
            self._udp_out = None

    def _check_alive(self):
        if self.proc and self.proc.poll() is not None:
            try:
                err = (data_dir() / "engine.log").read_bytes()[-2000:].decode("utf-8", "replace").strip()
            except OSError:
                err = ""
            code = self.proc.returncode
            self.proc = None
            raise RuntimeError(_explain(code, err))

    def _stop_locked(self):
        self._stop_voice()
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        out = getattr(self, "_out", None)
        if out:
            out.close()
            self._out = None
        cleanup_system(self.store, self.pac)
        if self.dns:
            self.dns.stop()
            self.dns = None
            dnsproxy.flush_system_cache()
        self.active_engine = None

    def _watchdog(self):
        while True:
            time.sleep(2)
            with self._lock:
                if not self._want:
                    return
                if (self.state == RUNNING and self.udp_proc and self.udp_proc.poll() is not None
                        and time.time() - getattr(self, "_udp_restart", 0) > 30):
                    log.warning("ses eşlik süreci kapandı (kod %s); yeniden başlatılıyor", self.udp_proc.returncode)
                    self._udp_restart = time.time()
                    self._stop_voice()
                    self._start_voice()
                if self.state == RUNNING and self.proc and self.proc.poll() is not None:
                    now = time.time()
                    self._fails = [t for t in self._fails if now - t < 120] + [now]
                    log.warning("motor beklenmedik şekilde kapandı (kod %s)", self.proc.returncode)
                    if len(self._fails) > 5:
                        self._stop_locked()
                        self._set(ERROR, "Motor tekrar tekrar kapandı. Stratejiyi değiştirin veya çakışan programları kapatın.")
                        self._want = False
                        return
                    time.sleep(min(2 ** len(self._fails), 20))
                    self._stop_locked()
                    self._start_locked()


def cleanup_system(store, pac=None):
    """Proxy ve DNS'i yedekten geri yükler. Başlangıçta da çağrılır (önceki çökmeden kalanlar için)."""
    s = store.s
    try:
        from . import netpause
        netpause.restore_leftover(store)
    except Exception:
        log.exception("hız testi bekletmesi geri alınamadı")
    if s.proxy_backup is not None:
        try:
            sysproxy.write(_dec(s.proxy_backup))
        except Exception:
            log.exception("proxy restore")
        store.update(proxy_backup=None)
    if pac:
        pac.stop()
    if s.dns_backup is not None:
        try:
            sysdns.restore(s.dns_backup.get("items"))
        except Exception:
            log.exception("dns restore")
        store.update(dns_backup=None)


def _enc(state: dict) -> dict:
    return {k: (list(v) if v is not None else None) for k, v in state.items()}


def _dec(state: dict) -> dict:
    return {k: (tuple(v) if v is not None else None) for k, v in state.items()}


def _port_busy(port: int) -> bool:
    with socket.socket() as so:
        so.settimeout(0.2)
        return so.connect_ex(("127.0.0.1", port)) == 0


def _explain(code, err: str) -> str:
    low = err.lower()
    if "windivert" in low or "error opening filter" in low or code in (5, 1275, 577):
        return ("WinDivert sürücüsü yüklenemedi. Uygulamayı yönetici olarak çalıştırın; Kaspersky/ESET gibi antivirüsler "
                "veya başka bir GoodbyeDPI/zapret hizmeti engelliyor olabilir.")
    if "unknown option" in low or "invalid" in low:
        return "Strateji argümanları geçersiz: " + err[:200]
    return f"Motor başlatılamadı (kod {code}). {err[:200]}"
