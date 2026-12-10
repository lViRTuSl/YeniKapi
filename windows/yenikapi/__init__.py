"""YeniKapı Windows — GoodbyeDPI / ByeDPI tabanlı DPI aşım aracı."""
try:
    from ._version import VERSION  # derlemede üretilir
except ImportError:  # geliştirme ortamı
    import pathlib
    _v = pathlib.Path(__file__).resolve().parents[2] / "VERSION"
    VERSION = _v.read_text().strip() if _v.exists() else "0.0.0"

APP_NAME = "YeniKapı"
REPO = "lViRTuSl/YeniKapi"
