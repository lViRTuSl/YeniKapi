import os
import sys
from pathlib import Path


def app_dir() -> Path:
    """Kurulum/çalışma klasörü (PyInstaller onedir: exe'nin yanı)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def bin_dir() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", app_dir()))
        cand = base / "bin"
        return cand if cand.exists() else app_dir() / "bin"
    return app_dir() / "bin"


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / "YeniKapi"
    d.mkdir(parents=True, exist_ok=True)
    return d


def exe_path() -> str:
    return sys.executable if getattr(sys, "frozen", False) else f'"{sys.executable}" -m yenikapi'
