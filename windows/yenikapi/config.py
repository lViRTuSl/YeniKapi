"""Ayarlar: %APPDATA%\\YeniKapi\\settings.json (atomik yazım, bozuk dosyada varsayılana döner)."""
from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass, field, fields

from .paths import data_dir
from .strategies import DEFAULT_HOSTS


@dataclass
class Settings:
    engine: str = "gdpi"            # gdpi = GoodbyeDPI (sistem geneli) | byedpi = ByeDPI (proxy)
    gdpi_preset: str = "auto"       # auto | önayar adı
    gdpi_auto: str = ""             # taramada bulunan argümanlar
    byedpi_preset: str = "auto"
    byedpi_auto: str = ""
    custom_args: str = ""
    use_custom: bool = False
    banned: list = field(default_factory=list)
    host_mode: str = "all"          # all | list
    voice_udp: bool = True          # Discord sesli kanal (UDP/STUN) desteği — winws.exe eşlik süreci
    hosts: str = "\n".join(DEFAULT_HOSTS)
    dns: str = "doh"                # doh | ip[:port] | system  (bkz. strategies.DNS_OPTIONS)
    byedpi_scope: str = "all"       # all = tüm proxy trafiği | list = yalnızca listedeki alan adları (PAC)
    usage_stats: bool = True        # uygulama başına veri sayacı
    monitor: bool = True            # uç nokta / bağlantı izleme
    autostart: bool = True
    start_minimized: bool = True
    want_running: bool = False
    auto_update: bool = True
    last_update_check: float = 0.0
    theme: str = "dark"             # dark | light
    cfg_ver: int = 2
    # Çökme sonrası geri yükleme
    proxy_backup: dict | None = None
    dns_backup: dict | None = None
    pause_backup: dict | None = None     # hız testi: güvenlik duvarı giden varsayılanları
    speed_provider: str = "speedtest"
    auto_tune_min: int = 60              # otomatik strateji kontrolü (dk); 0 = kapalı
    seen_version: str = ""               # yenilikler bu sürüm için gösterildi


class Store:
    def __init__(self, path=None):
        self.path = path or (data_dir() / "settings.json")
        self._lock = threading.RLock()
        self._listeners = []
        self.fresh = not self.path.exists()   # ilk kurulum (yenilikler gösterilmez)
        self.s = self._load()

    def _load(self) -> Settings:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            known = {f.name for f in fields(Settings)}
            s = Settings(**{k: v for k, v in raw.items() if k in known})
            if raw.get("cfg_ver", 1) < 2:
                # 0.4.x ve öncesi: 53. port DNS'leri İSS tarafından zehirlenebiliyordu -> şifreli DNS'e geç
                if s.dns in ("1.1.1.1", "8.8.8.8", "77.88.8.8", "94.140.14.14", "9.9.9.9"):
                    s.dns = "doh"
                s.cfg_ver = 2
            return s
        except Exception:
            return Settings()

    def save(self):
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(asdict(self.s), ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)

    def update(self, **kw):
        with self._lock:
            old = asdict(self.s)
            for k, v in kw.items():
                if not hasattr(self.s, k):
                    raise AttributeError(k)
                setattr(self.s, k, v)
            changed = {k for k, v in asdict(self.s).items() if old.get(k) != v}
            if changed:
                self.save()
        for cb in list(self._listeners):
            if changed:
                cb(changed)

    def listen(self, cb):
        self._listeners.append(cb)
