"""Strateji denemesi (SplitCord-Turkey yöntemi): discord.com/app'e gerçek TLS isteği.
Ad çözümü DoH ile yapılır (yerel DNS zehirlenmesinden etkilenmesin)."""
from __future__ import annotations

import json
import socket
import ssl
import struct
import subprocess
import time
import urllib.request

from . import strategies as st
from .paths import bin_dir
from .winutil import CREATE_NO_WINDOW, IS_WIN

TARGET = "discord.com"
DOH = ["https://cloudflare-dns.com/dns-query?name={}&type=A", "https://dns.google/resolve?name={}&type=A"]


def resolve(host: str) -> str:
    for url in DOH:
        try:
            req = urllib.request.Request(url.format(host), headers={"Accept": "application/dns-json"})
            with urllib.request.urlopen(req, timeout=4) as r:
                for a in json.load(r).get("Answer", []):
                    if a.get("type") == 1:
                        return a["data"]
        except Exception:
            continue
    return socket.gethostbyname(host)


def _tls_get(sock: socket.socket, host: str, path="/app") -> int:
    ctx = ssl.create_default_context()
    with ctx.wrap_socket(sock, server_hostname=host) as s:
        s.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n".encode())
        line = s.recv(64).split(b"\r\n")[0].decode("latin-1")
        parts = line.split()
        if len(parts) < 2 or not parts[0].startswith("HTTP/"):
            raise OSError("geçersiz yanıt")
        return int(parts[1])


def direct(host=TARGET, ip=None, timeout=6) -> float:
    ip = ip or resolve(host)
    t = time.time()
    s = socket.create_connection((ip, 443), timeout=timeout)
    _tls_get(s, host)
    return time.time() - t


def via_socks(port: int, host=TARGET, ip=None, timeout=6) -> float:
    ip = ip or resolve(host)
    t = time.time()
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    try:
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            raise OSError("SOCKS el sıkışma")
        s.sendall(b"\x05\x01\x00\x01" + socket.inet_aton(ip) + struct.pack(">H", 443))
        rep = s.recv(10)
        if len(rep) < 2 or rep[1] != 0:
            raise OSError("SOCKS bağlantı reddi")
        _tls_get(s, host)
    except Exception:
        s.close()
        raise
    return time.time() - t


def _wait_port(port, proc, timeout=3.0) -> bool:
    end = time.time() + timeout
    while time.time() < end and proc.poll() is None:
        with socket.socket() as so:
            so.settimeout(0.2)
            if so.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.05)
    return False


def try_byedpi(s, desync: str, ip: str) -> tuple[bool, float, str]:
    exe = bin_dir() / "ciadpi.exe"
    p = subprocess.Popen([str(exe)] + st.byedpi_args(s, st.BYEDPI_TEST_PORT, desync), cwd=str(exe.parent),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
    try:
        if not _wait_port(st.BYEDPI_TEST_PORT, p):
            return False, 0, "geçersiz argüman" if p.poll() is not None else "proxy açılmadı"
        return True, via_socks(st.BYEDPI_TEST_PORT, ip=ip), "OK"
    except Exception as e:
        return False, 0, type(e).__name__
    finally:
        p.terminate()
        try:
            p.wait(3)
        except subprocess.TimeoutExpired:
            p.kill()


def try_gdpi(s, desync: str, ip: str) -> tuple[bool, float, str]:
    """Gerçek uygulamalarla aynı yol: GoodbyeDPI + DNS yönlendirmesi + sistem çözücüsü."""
    exe = bin_dir() / "goodbyedpi.exe"
    args = st.gdpi_args(s, desync=desync)
    p = subprocess.Popen([str(exe)] + args, cwd=str(exe.parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
    try:
        time.sleep(1.5)
        if p.poll() is not None:
            return False, 0, f"başlatılamadı (kod {p.returncode})"
        from .dnsproxy import flush_system_cache
        flush_system_cache()
        try:
            sys_ip = socket.getaddrinfo(TARGET, 443, socket.AF_INET)[0][4][0]
        except OSError:
            return False, 0, "DNS çözülemedi"
        return True, direct(ip=sys_ip), "OK"
    except Exception as e:
        return False, 0, type(e).__name__
    finally:
        p.terminate()
        try:
            p.wait(3)
        except subprocess.TimeoutExpired:
            p.kill()


def scan(s, all_: bool, on_step, should_stop=lambda: False) -> str | None:
    """Motor kapalıyken çağrılmalı. İlk çalışanı (all_=False) ya da en hızlıyı döndürür."""
    cands = st.scan_candidates(s.engine, s.banned)
    try:
        ip = resolve(TARGET)
    except Exception:
        on_step(0, len(cands), ("", False, 0, "Ad çözümlenemedi (internet yok?)"))
        return None
    fn = try_gdpi if s.engine == "gdpi" else try_byedpi
    dns = None
    if s.engine == "gdpi" and s.dns == "doh":
        from .dnsproxy import GDPI_PORT, DnsProxy
        dns = DnsProxy()
        if not dns.start(GDPI_PORT):
            dns = None
    try:
        return _scan(cands, fn, s, ip, all_, on_step, should_stop)
    finally:
        if dns:
            dns.stop()


def _scan(cands, fn, s, ip, all_, on_step, should_stop):
    best = None
    for i, a in enumerate(cands, 1):
        if should_stop():
            break
        ok, sec, msg = fn(s, a, ip)
        on_step(i, len(cands), (a, ok, sec, msg))
        if ok:
            if not all_:
                return a
            if best is None or sec < best[1]:
                best = (a, sec)
    return best[0] if best else None
