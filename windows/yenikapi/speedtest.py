"""Hız testi: Speedtest (Ookla sunucuları) ve Fast.com (Netflix).
Adlar test başlamadan çözülür ve bağlantılar doğrudan IP'ye (SNI ile) açılır; böylece test sırasında
diğer uygulamalar (DNS istemcisi dahil) güvenlik duvarıyla bekletilebilir."""
from __future__ import annotations

import http.client
import json
import os
import re
import socket
import ssl
import threading
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
PHASE_S = 10.0
WARMUP_S = 1.5
PROVIDERS = (("speedtest", "Speedtest"), ("fast", "Fast.com"))


class Cancelled(Exception):
    pass


@dataclass
class Result:
    provider: str
    down_mbps: float = 0.0
    up_mbps: float = 0.0
    ping_ms: int = 0
    jitter_ms: int = 0
    server: str = ""
    isp: str = ""
    ip: str = ""
    down_bytes: int = 0
    up_bytes: int = 0
    paused: bool = False
    at: float = field(default_factory=time.time)


@dataclass
class Target:
    host: str
    port: int
    down_path: str   # yol + sorgu
    up_path: str


def mbps(nbytes: int, secs: float) -> float:
    return 0.0 if secs <= 0 else nbytes * 8 / secs / 1e6


def fast_token(js: str) -> str | None:
    m = re.search(r'token:"([A-Za-z]+)"', js)
    return m.group(1) if m else None


def fast_range(url: str, n: int) -> str:
    q = url.find("?")
    return f"{url}/range/0-{n}" if q < 0 else f"{url[:q]}/range/0-{n}{url[q:]}"


def ookla_servers(data: list) -> list[tuple[str, int, str]]:
    out = []
    for o in data or []:
        hp = (o or {}).get("host") or ""
        if not hp:
            continue
        host, _, port = hp.rpartition(":") if ":" in hp else (hp, "", "8080")
        name = " — ".join(x for x in (o.get("sponsor"), o.get("name")) if x)
        out.append((host, int(port) if port.isdigit() else 8080, name))
    return out


def ookla_client(xml: str) -> tuple[str, str]:
    m = re.search(r"<client [^>]*>", xml)
    if not m:
        return "", ""
    tag = m.group(0)

    def attr(n):
        a = re.search(rf'\b{n}="([^"]*)"', tag)
        return a.group(1) if a else ""
    return attr("ip"), attr("isp")


class _Conn(http.client.HTTPSConnection):
    """Önceden çözülmüş IP'ye bağlanır; sertifika ve SNI asıl ada göre doğrulanır."""

    def __init__(self, host, port, ip, timeout=6):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class SpeedTest:
    """run() çağıran iş parçacığını bloklar. on_progress(faz, canlı_mbps, ilerleme 0..1)."""

    def __init__(self, provider: str, on_progress=None, pause=None):
        self.provider = provider
        self.on_progress = on_progress or (lambda *_: None)
        self.pause = pause            # (aç: bool) -> bool ; True = diğer uygulamalar bekletildi
        self._stop = threading.Event()
        self._ips: dict[str, str] = {}

    def cancel(self):
        self._stop.set()

    def _check(self):
        if self._stop.is_set():
            raise Cancelled()

    # ---- HTTP yardımcıları ----
    def _ip(self, host: str) -> str:
        if host not in self._ips:
            self._ips[host] = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)[0][4][0]
        return self._ips[host]

    def _get(self, url: str) -> str:
        u = urllib.parse.urlsplit(url)
        c = _Conn(u.hostname, u.port or 443, self._ip(u.hostname))
        try:
            c.request("GET", (u.path or "/") + (f"?{u.query}" if u.query else ""), headers={"User-Agent": UA})
            r = c.getresponse()
            if r.status >= 300:
                raise RuntimeError(f"HTTP {r.status}: {u.hostname}")
            return r.read().decode("utf-8", "replace")
        finally:
            c.close()

    # ---- akış ----
    def run(self) -> Result:
        self.on_progress("Sunucu aranıyor", 0.0, 0.02)
        targets, res = self._ookla() if self.provider == "speedtest" else self._fast()
        for t in targets:
            self._ip(t.host)          # bekletmeden önce tüm adlar çözülsün
        self._check()
        res.paused = bool(self.pause and self.pause(True))
        try:
            self.on_progress("Gecikme", 0.0, 0.05)
            res.ping_ms, res.jitter_ms = self._latency(targets[0])
            res.down_mbps, res.down_bytes = self._measure("İndirme", 0.1, targets, 6, self._download)
            res.up_mbps, res.up_bytes = self._measure("Yükleme", 0.55, targets, 4, self._upload)
        finally:
            if res.paused:
                self.pause(False)
        return res

    def _latency(self, t: Target) -> tuple[int, int]:
        ip = self._ip(t.host)
        vals = []
        for _ in range(6):
            self._check()
            try:
                t0 = time.perf_counter()
                socket.create_connection((ip, t.port), 3).close()
                vals.append((time.perf_counter() - t0) * 1000)
            except OSError:
                pass
        vals = vals[1:]
        if not vals:
            return 0, 0
        jit = sum(abs(a - b) for a, b in zip(vals, vals[1:])) / max(1, len(vals) - 1)
        return int(min(vals)), int(jit)

    def _measure(self, name, base, targets, n, worker):
        count = [0]
        lock = threading.Lock()
        t0 = time.perf_counter()

        def stop():
            return self._stop.is_set() or time.perf_counter() - t0 >= PHASE_S

        def add(k):
            with lock:
                count[0] += k

        def loop(i):
            k = 0
            while not stop() and k < 50:
                try:
                    worker(targets[(i + k) % len(targets)], add, stop)
                except Exception:
                    time.sleep(0.2)
                k += 1

        ths = [threading.Thread(target=loop, args=(i,), daemon=True) for i in range(n)]
        for th in ths:
            th.start()
        warm = None
        while not stop():
            time.sleep(0.2)
            el = time.perf_counter() - t0
            if warm is None and el >= WARMUP_S:
                warm = count[0]
            live = mbps(count[0] - warm, el - WARMUP_S) if warm is not None and el > WARMUP_S else mbps(count[0], el)
            self.on_progress(name, live, base + 0.45 * min(1.0, el / PHASE_S))
        for th in ths:
            th.join(8)
        self._check()
        el = time.perf_counter() - t0
        total = count[0]
        if total < 64 * 1024:
            raise RuntimeError(f"{name} ölçülemedi: sunucuya ulaşılamadı.")
        return (mbps(total - warm, el - WARMUP_S) if warm is not None else mbps(total, el)), total

    def _download(self, t: Target, add, stop):
        c = _Conn(t.host, t.port, self._ip(t.host))
        try:
            c.request("GET", t.down_path.replace("{r}", uuid.uuid4().hex), headers={"User-Agent": UA, "Cache-Control": "no-cache"})
            r = c.getresponse()
            if r.status >= 300:
                raise RuntimeError(f"HTTP {r.status}")
            while not stop():
                b = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                if not b:
                    break
                add(len(b))
        finally:
            c.close()

    _junk = os.urandom(256 * 1024)

    def _upload(self, t: Target, add, stop):
        size = 25 * 1024 * 1024
        c = _Conn(t.host, t.port, self._ip(t.host))
        try:
            c.putrequest("POST", t.up_path.replace("{r}", uuid.uuid4().hex), skip_accept_encoding=True)
            for k, v in (("User-Agent", UA), ("Content-Type", "application/octet-stream"), ("Content-Length", str(size))):
                c.putheader(k, v)
            c.endheaders()
            sent = 0
            while sent < size and not stop():
                n = min(len(self._junk), size - sent)
                c.send(self._junk[:n])
                sent += n
                add(n)
            if sent >= size:
                c.getresponse().read()
        finally:
            c.close()

    # ---- sağlayıcılar ----
    def _ookla(self):
        data = json.loads(self._get("https://www.speedtest.net/api/js/servers?engine=js&https_functional=true&limit=10"))
        servers = ookla_servers(data)
        if not servers:
            raise RuntimeError("Speedtest sunucusu bulunamadı.")
        ranked = []
        for host, port, name in servers[:6]:
            self._check()
            try:
                ip = self._ip(host)
                t0 = time.perf_counter()
                socket.create_connection((ip, port), 1.5).close()
                ranked.append((time.perf_counter() - t0, host, port, name))
            except OSError:
                continue
        if not ranked:
            raise RuntimeError("Speedtest sunucularına ulaşılamadı.")
        ranked.sort()
        _, host, port, name = ranked[0]
        t = Target(host, port, "/download?nocache={r}&size=25000000", "/upload?nocache={r}")
        try:
            ip, isp = ookla_client(self._get("https://www.speedtest.net/speedtest-config.php"))
        except Exception:
            ip, isp = "", ""
        return [t], Result("speedtest", server=name, isp=isp, ip=ip)

    def _fast(self):
        page = self._get("https://fast.com/")
        m = re.search(r'src="(/app-[^"]+\.js)"', page)
        if not m:
            raise RuntimeError("Fast.com yanıtı anlaşılamadı.")
        token = fast_token(self._get("https://fast.com" + m.group(1)))
        if not token:
            raise RuntimeError("Fast.com anahtarı alınamadı.")
        o = json.loads(self._get(f"https://api.fast.com/netflix/speedtest/v2?https=true&token={token}&urlCount=5"))
        tg = o.get("targets") or []
        if not tg:
            raise RuntimeError("Fast.com sunucusu bulunamadı.")
        targets = []
        for x in tg:
            u = urllib.parse.urlsplit(fast_range(x["url"], 26214400))
            path = u.path + (f"?{u.query}" if u.query else "")
            targets.append(Target(u.hostname, u.port or 443, path, path))
        loc = tg[0].get("location") or {}
        c = o.get("client") or {}
        where = ", ".join(v for v in (loc.get("city"), loc.get("country")) if v)
        return targets, Result("fast", server="Netflix" + (f" — {where}" if where else ""), isp=c.get("isp") or "", ip=c.get("ip") or "")
