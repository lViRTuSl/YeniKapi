"""GitHub Releases üzerinden kendi kendini güncelleme (Windows).
Kurulu sürüm: kurulum dosyası indirilir, SHA-256 doğrulanır, sessiz kurulur ve uygulama yeniden açılır.
Taşınabilir sürüm: kullanıcı sürüm sayfasına yönlendirilir."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import urllib.request

from . import REPO, VERSION
from .strategies import parse_version
from .winutil import IS_WIN

log = logging.getLogger("updater")
LATEST = f"https://github.com/{REPO}/releases/latest/download/latest.json"
PAGE = f"https://github.com/{REPO}/releases/latest"
APP_ID = "{8C1E5B52-0B7A-4F43-9D3C-6E2A1F4B7D10}"


def _get(url: str, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": f"YeniKapi/{VERSION}", "Accept": "application/octet-stream, application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_latest() -> dict:
    with _get(LATEST) as r:
        return json.load(r)


def newer(info: dict, current: str = VERSION) -> bool:
    return parse_version(info.get("version", "0")) > parse_version(current)


def is_installed() -> bool:
    """Inno Setup ile kurulu mu (yoksa taşınabilir)."""
    if not IS_WIN or not getattr(sys, "frozen", False):
        return False
    import winreg
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (0, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(root, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1", 0, winreg.KEY_READ | view) as k:
                    loc = winreg.QueryValueEx(k, "InstallLocation")[0]
                    return os.path.normcase(os.path.abspath(loc)).rstrip("\\") == os.path.normcase(os.path.dirname(sys.executable)).rstrip("\\")
            except OSError:
                continue
    return False


def download(info: dict, progress=lambda f: None) -> str:
    w = info["windows"]
    url, want = w["setup"], w["sha256"].lower()
    fd, path = tempfile.mkstemp(prefix="YeniKapi-Setup-", suffix=".exe")
    h = hashlib.sha256()
    try:
        with os.fdopen(fd, "wb") as out, _get(url, 60) as r:
            total = int(r.headers.get("Content-Length") or w.get("size") or 0)
            done = 0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if total:
                    progress(min(done / total, 1.0))
        if h.hexdigest() != want:
            raise RuntimeError("İndirilen dosya doğrulanamadı (SHA-256 uyuşmuyor).")
        return path
    except Exception:
        try:
            os.remove(path)
        except OSError:
            pass
        raise


def launch_installer(path: str):
    """Kurulumu bağımsız başlatır; çağıran uygulama hemen temiz şekilde kapanmalıdır.
    Kurulum bitince uygulamayı --after-update ile yeniden açar (installer.iss [Run])."""
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/UPDATE=1"],
                     creationflags=flags if IS_WIN else 0, close_fds=True)
