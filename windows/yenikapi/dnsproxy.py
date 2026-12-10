"""Yerel DNS sunucusu: gelen UDP DNS sorgularını şifreli DNS (DoH) ile çözer.
İSS'lerin 53. porttaki DNS'e müdahalesini (zehirleme) tamamen atlatır. Yedek: Yandex 1253 (UDP).
GoodbyeDPI DNS'i buraya yönlendirir (--dns-addr 127.0.0.1 --dns-port 53535); ByeDPI modunda sistem DNS'i 127.0.0.1 olur."""
from __future__ import annotations

import http.client
import logging
import socket
import ssl
import struct
import threading
import time
from collections import OrderedDict

log = logging.getLogger("dnsproxy")

# IP ile bağlanılır: DoH sunucusunun adını çözmek için DNS gerekmez (tavuk-yumurta sorunu yok)
DOH = [("1.1.1.1", "cloudflare-dns.com"), ("8.8.8.8", "dns.google"), ("9.9.9.9", "dns.quad9.net")]
FALLBACK = ("77.88.8.8", 1253)
GDPI_PORT = 53535


def min_ttl(r: bytes) -> int:
    try:
        def u16(o): return (r[o] << 8) | r[o + 1]
        def skip(p):
            while True:
                l = r[p]
                if l == 0: return p + 1
                if l & 0xC0 == 0xC0: return p + 2
                p += l + 1
        p = 12
        for _ in range(u16(4)): p = skip(p) + 4
        m = None
        for _ in range(u16(6)):
            p = skip(p)
            ttl = struct.unpack_from(">I", r, p + 4)[0]
            m = ttl if m is None else min(m, ttl)
            p += 10 + u16(p + 8)
        return 60 if m is None else m
    except Exception:
        return 60


class Upstream:
    """DoH istemcisi: iş parçacığı başına kalıcı HTTPS bağlantısı (hızlı), sırayla yedek sağlayıcılar."""

    def __init__(self):
        self.local = threading.local()
        self.good = 0

    def _conn(self, i):
        conns = getattr(self.local, "c", None)
        if conns is None:
            conns = self.local.c = {}
        c = conns.get(i)
        if c is None:
            ip, host = DOH[i]
            c = conns[i] = http.client.HTTPSConnection(ip, 443, timeout=4, context=self._ctx_for(host))
        return c

    def _ctx_for(self, host):
        ctx = ssl.create_default_context()
        ctx.check_hostname = True
        return _SNIContext(ctx, host)

    def query(self, q: bytes) -> bytes | None:
        wire = b"\x00\x00" + q[2:]
        for k in range(len(DOH)):
            i = (self.good + k) % len(DOH)
            for attempt in (0, 1):  # kopmuş kalıcı bağlantıda bir kez yeniden dene
                try:
                    c = self._conn(i)
                    c.request("POST", "/dns-query", body=wire, headers={
                        "Content-Type": "application/dns-message", "Accept": "application/dns-message", "Host": DOH[i][1]})
                    r = c.getresponse()
                    data = r.read()
                    if r.status != 200 or len(data) < 12:
                        raise OSError(f"HTTP {r.status}")
                    self.good = i
                    return q[:2] + data[2:]
                except Exception as e:
                    self.local.c.pop(i, None)
                    if attempt:
                        log.debug("DoH %s: %s", DOH[i][0], e)
        try:  # son çare: Yandex özel port
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(3)
                s.sendto(q, FALLBACK)
                return s.recv(4096)
        except OSError:
            return None


class _SNIContext:
    """IP'ye bağlanırken sertifikayı ve SNI'yi DoH sunucusunun adıyla doğrular."""

    def __init__(self, ctx, host):
        self.ctx, self.host = ctx, host

    def wrap_socket(self, sock, server_hostname=None, **kw):
        return self.ctx.wrap_socket(sock, server_hostname=self.host, **kw)

    def __getattr__(self, n):
        return getattr(self.ctx, n)


class UdpUpstream:
    """Standart dışı porta düz DNS (ör. Yandex 1253)."""

    def __init__(self, ip: str, port: int):
        self.addr = (ip, port)

    def query(self, q: bytes) -> bytes | None:
        fam = socket.AF_INET6 if ":" in self.addr[0] else socket.AF_INET
        for _ in range(2):
            try:
                with socket.socket(fam, socket.SOCK_DGRAM) as s:
                    s.settimeout(2.5)
                    s.sendto(q, self.addr)
                    r = s.recv(4096)
                    if r[:2] == q[:2]:
                        return r
            except OSError:
                continue
        return None


def upstream_for(dns: str):
    if dns == "doh":
        return Upstream()
    ip, _, port = dns.partition(":")
    return UdpUpstream(ip, int(port or 53))


class DnsProxy:
    def __init__(self, upstream=None):
        self.up = upstream or Upstream()
        self.cache: OrderedDict[bytes, tuple[bytes, float]] = OrderedDict()
        self.lock = threading.Lock()
        self.socks: list[socket.socket] = []
        self.running = False
        self.ports: list[int] = []
        self.sem = threading.BoundedSemaphore(32)

    def start(self, port: int, v6: bool = True) -> bool:
        """127.0.0.1 (ve varsa ::1) üzerinde dinler. Port kullanımdaysa False."""
        if self.running:
            return True
        try:
            s4 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s4.bind(("127.0.0.1", port))
            self.socks = [s4]
        except OSError as e:
            log.warning("DNS %s dinlenemedi: %s", port, e)
            return False
        if v6:
            try:
                s6 = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
                s6.bind(("::1", port))
                self.socks.append(s6)
            except OSError:
                pass
        self.running = True
        self.ports = [s.getsockname()[1] for s in self.socks]
        for s in self.socks:
            threading.Thread(target=self._serve, args=(s,), name="dns", daemon=True).start()
        return True

    @property
    def port(self) -> int:
        return self.ports[0] if self.ports else 0

    def stop(self):
        self.running = False
        for s in self.socks:
            try:
                s.close()
            except OSError:
                pass
        self.socks = []

    def _serve(self, s):
        while self.running:
            try:
                q, addr = s.recvfrom(4096)
            except OSError:
                break
            if len(q) < 12:
                continue
            if not self.sem.acquire(blocking=False):
                continue  # aşırı yükte düşür; istemci yeniden sorar
            threading.Thread(target=self._answer, args=(s, q, addr), daemon=True).start()

    def _answer(self, s, q, addr):
        try:
            r = self.resolve(q)
            if r:
                s.sendto(r, addr)
        except OSError:
            pass
        finally:
            self.sem.release()

    def resolve(self, q: bytes) -> bytes | None:
        key = q[2:]
        now = time.time()
        with self.lock:
            hit = self.cache.get(key)
            if hit and hit[1] > now:
                self.cache.move_to_end(key)
                return q[:2] + hit[0][2:]
        r = self.up.query(q)
        if r:
            ttl = max(30, min(min_ttl(r), 600))
            with self.lock:
                self.cache[key] = (r, now + ttl)
                if len(self.cache) > 2000:
                    self.cache.popitem(last=False)
        return r


def flush_system_cache():
    """Windows DNS önbelleğini temizler (eski/zehirli kayıtlar kalmasın)."""
    try:
        import ctypes
        ctypes.WinDLL("dnsapi").DnsFlushResolverCache()
    except Exception:
        pass


def build_query(name: str, qtype: int = 1) -> bytes:
    out = b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"
    for part in name.strip(".").split("."):
        out += bytes([len(part)]) + part.encode()
    return out + b"\x00" + struct.pack(">HH", qtype, 1)
