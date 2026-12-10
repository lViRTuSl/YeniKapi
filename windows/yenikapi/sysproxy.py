"""Windows (WinINet) sistem proxy'si: PAC ile ByeDPI'ye yönlendirme; önceki ayar yedeklenir ve geri yüklenir."""
from __future__ import annotations

import http.server
import threading

from .winutil import IS_WIN, notify_settings_changed

KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
VALUES = ("ProxyEnable", "ProxyServer", "ProxyOverride", "AutoConfigURL")


def read() -> dict:
    out = {}
    if not IS_WIN:
        return out
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
        for v in VALUES:
            try:
                out[v] = winreg.QueryValueEx(k, v)
            except FileNotFoundError:
                out[v] = None
    return out


def write(state: dict):
    if not IS_WIN:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        for v in VALUES:
            val = state.get(v)
            if val is None:
                try:
                    winreg.DeleteValue(k, v)
                except FileNotFoundError:
                    pass
            else:
                winreg.SetValueEx(k, v, 0, val[1], val[0])
    notify_settings_changed()


def apply_pac(url: str):
    if not IS_WIN:
        return
    import winreg
    write({"ProxyEnable": (0, winreg.REG_DWORD), "ProxyServer": None, "ProxyOverride": None, "AutoConfigURL": (url, winreg.REG_SZ)})


class PacServer:
    """PAC dosyasını 127.0.0.1 üzerinden sunar. Önbelleği atlatmak için URL'ye sürüm eklenir."""

    def __init__(self):
        self.body = b""
        self.version = 0
        self.httpd = None

    def start(self, body: str) -> str:
        self.body = body.encode()
        self.version += 1
        if self.httpd is None:
            outer = self

            class H(http.server.BaseHTTPRequestHandler):
                def do_GET(self):
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-ns-proxy-autoconfig")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(outer.body)))
                    self.end_headers()
                    self.wfile.write(outer.body)

                def log_message(self, *a):
                    pass

            last = None
            for port in (18780, 18781, 18782, 0):
                try:
                    self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
                    break
                except OSError as e:
                    last = e
            if self.httpd is None:
                raise last
            self.httpd.daemon_threads = True
            threading.Thread(target=self.httpd.serve_forever, name="pac", daemon=True).start()
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/yenikapi.pac?v={self.version}"

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
