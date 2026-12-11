"""Hız testi sırasında diğer uygulamaların internetini geçici olarak bekletir.
Windows Güvenlik Duvarı'nda giden trafik varsayılanı "Engelle" yapılır, yalnızca YeniKapı'ya izin verilir.
Önceki değerler settings.json'a (pause_backup) yedeklenir; test bitince, uygulama kapanırken ve
açılışta (çökme sonrası) geri yüklenir. Yerel (127.0.0.1) trafik güvenlik duvarından etkilenmez."""
from __future__ import annotations

import json
import logging
import sys
import threading

from .winutil import IS_WIN, powershell

log = logging.getLogger("netpause")
RULE = "YeniKapi-HizTesti"
_lock = threading.Lock()
active = False


def _q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _profiles() -> list[dict]:
    r = powershell("Get-NetFirewallProfile | ForEach-Object { [pscustomobject]@{ name=[string]$_.Name; "
                   "out=[string]$_.DefaultOutboundAction; on=[string]$_.Enabled } } | ConvertTo-Json -Compress", 30)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError("güvenlik duvarı profilleri okunamadı")
    d = json.loads(r.stdout)
    return d if isinstance(d, list) else [d]


def pause(store) -> bool:
    """True: diğer uygulamalar bekletiliyor. Başarısızsa hiçbir şeyi değiştirmeden False döner."""
    global active
    if not IS_WIN:
        return False
    with _lock:
        if active:
            return True
        try:
            profs = _profiles()
            if not any(p.get("on") == "True" for p in profs):
                log.info("güvenlik duvarı kapalı; bekletme yapılamaz")
                return False
            # Önce yedek: çökse bile açılışta geri yüklenir
            store.update(pause_backup={p["name"]: p["out"] for p in profs})
            r = powershell(
                f"Remove-NetFirewallRule -Name {_q(RULE)} -ErrorAction SilentlyContinue; "
                f"New-NetFirewallRule -Name {_q(RULE)} -DisplayName {_q('YeniKapı hız testi')} -Direction Outbound "
                f"-Action Allow -Program {_q(sys.executable)} -Profile Any | Out-Null; "
                "Set-NetFirewallProfile -All -DefaultOutboundAction Block", 30)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip()[-300:])
            active = True
            return True
        except Exception:
            log.exception("bekletme başarısız")
            _restore(store)
            return False


def resume(store):
    global active
    with _lock:
        _restore(store)
        active = False


def restore_leftover(store):
    """Açılışta/kapanışta: önceki oturumdan kalan bekletmeyi geri alır (etkin test yoksa)."""
    if not active and store.s.pause_backup is not None:
        with _lock:
            _restore(store)


def _restore(store):
    b = store.s.pause_backup
    if b is None or not IS_WIN:
        return
    cmds = [f"Remove-NetFirewallRule -Name {_q(RULE)} -ErrorAction SilentlyContinue"]
    for name, act in b.items():
        act = act if act in ("Allow", "Block", "NotConfigured") else "NotConfigured"
        cmds.append(f"Set-NetFirewallProfile -Name {_q(name)} -DefaultOutboundAction {act}")
    r = powershell("; ".join(cmds), 30)
    if r.returncode != 0:
        log.error("bekletme geri alınamadı: %s", r.stderr.strip()[-300:])
        return  # yedek silinmez; sonraki açılışta tekrar denenir
    store.update(pause_backup=None)
