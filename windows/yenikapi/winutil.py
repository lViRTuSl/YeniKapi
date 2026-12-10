"""Windows yardımcıları (ctypes). Windows dışında güvenli şekilde etkisizdir (testler için)."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys

IS_WIN = sys.platform == "win32"
CREATE_NO_WINDOW = 0x08000000


def is_admin() -> bool:
    if not IS_WIN:
        return os.geteuid() == 0 if hasattr(os, "geteuid") else False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def run(cmd: list[str], timeout: float = 20) -> subprocess.CompletedProcess:
    """Konsol penceresi açmadan komut çalıştırır."""
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          creationflags=CREATE_NO_WINDOW if IS_WIN else 0, encoding="utf-8", errors="replace")


def powershell(script: str, timeout: float = 30) -> subprocess.CompletedProcess:
    return run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script], timeout)


class JobObject:
    """Alt süreçleri uygulamaya bağlar: uygulama ne şekilde kapanırsa kapansın onlar da kapanır."""

    def __init__(self):
        self.handle = None
        if not IS_WIN:
            return
        from ctypes import wintypes as w
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                          "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                        ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t),
                        ("ActiveProcessLimit", w.DWORD), ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]

        class EXT(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO_COUNTERS), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32.CreateJobObjectW.restype = w.HANDLE
        k32.OpenProcess.restype = w.HANDLE
        self._k32 = k32
        h = k32.CreateJobObjectW(None, None)
        info = EXT()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if h and k32.SetInformationJobObject(w.HANDLE(h), 9, ctypes.byref(info), ctypes.sizeof(info)):
            self.handle = h

    def add(self, pid: int):
        if not self.handle:
            return
        h = self._k32.OpenProcess(0x1F0FFF, False, pid)
        if h:
            self._k32.AssignProcessToJobObject(ctypes.c_void_p(self.handle), ctypes.c_void_p(h))
            self._k32.CloseHandle(ctypes.c_void_p(h))


def notify_settings_changed():
    """WinINet'e proxy ayarlarının değiştiğini bildirir (tarayıcılar hemen uygular)."""
    if not IS_WIN:
        return
    wininet = ctypes.WinDLL("wininet")
    wininet.InternetSetOptionW(None, 39, None, 0)  # INTERNET_OPTION_SETTINGS_CHANGED
    wininet.InternetSetOptionW(None, 37, None, 0)  # INTERNET_OPTION_REFRESH


def conflicts() -> list[str]:
    """Çakışabilecek başka DPI araçları (SplitWire/GoodbyeDPI hizmeti, zapret vb.)."""
    found = []
    try:
        import psutil
        mine = {os.getpid()} | {c.pid for c in psutil.Process().children(recursive=True)}
        for p in psutil.process_iter(["name", "pid"]):
            n = (p.info["name"] or "").lower()
            if p.info["pid"] not in mine and n in ("goodbyedpi.exe", "winws.exe", "winws2.exe", "ciadpi.exe", "byedpi.exe", "wiresock-client.exe"):
                found.append(f"{p.info['name']} (PID {p.info['pid']})")
    except Exception:
        pass
    if IS_WIN:
        for svc in ("GoodbyeDPI", "zapret", "winws1", "WinDivert"):
            try:
                r = run(["sc", "query", svc], 5)
                if "RUNNING" in r.stdout and svc != "WinDivert":
                    found.append(f"Hizmet: {svc}")
            except Exception:
                pass
    return found


def stop_conflicts():
    """Yalnızca kullanıcı istediğinde çağrılır."""
    if not IS_WIN:
        return
    for svc in ("GoodbyeDPI", "zapret", "winws1"):
        run(["sc", "stop", svc], 15)
    import psutil
    mine = {os.getpid()} | {c.pid for c in psutil.Process().children(recursive=True)}
    for p in psutil.process_iter(["name", "pid"]):
        if p.info["pid"] not in mine and (p.info["name"] or "").lower() in ("goodbyedpi.exe", "winws.exe", "winws2.exe", "ciadpi.exe"):
            try:
                p.kill()
            except Exception:
                pass
