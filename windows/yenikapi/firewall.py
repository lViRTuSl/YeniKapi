"""Windows Defender Güvenlik Duvarı kuralları ("YeniKapi" grubu).
Uygulama, adres ya da uygulama+adres engellenebilir. Kurallar YeniKapı kapalıyken de geçerlidir;
kaldırma sırasında hepsi silinir. Engellenen hedefe ait açık TCP bağlantıları da hemen kesilir."""
from __future__ import annotations

import ctypes
import ipaddress
import json
import logging
import os
import socket

from .winutil import IS_WIN, powershell

log = logging.getLogger("firewall")
GROUP = "YeniKapi"


def _q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def list_rules() -> list[dict]:
    if not IS_WIN:
        return []
    r = powershell(
        f"Get-NetFirewallRule -Group {_q(GROUP)} -ErrorAction SilentlyContinue | ForEach-Object {{ "
        "$a = $_ | Get-NetFirewallApplicationFilter; $r = $_ | Get-NetFirewallAddressFilter; "
        "[pscustomobject]@{ name=$_.Name; display=$_.DisplayName; desc=$_.Description; program=[string]$a.Program; "
        "remote=(@($r.RemoteAddress) -join ','); enabled=[string]$_.Enabled } } | ConvertTo-Json -Compress", 60)
    if r.returncode != 0 or not r.stdout.strip():
        return []
    data = json.loads(r.stdout)
    rows = data if isinstance(data, list) else [data]
    for x in rows:
        x["program"] = "" if x.get("program") in (None, "Any") else x["program"]
        x["remote"] = "" if x.get("remote") in (None, "Any") else x["remote"]
    return rows


def resolve(target: str) -> list[str]:
    """IP ise kendisi; alan adıysa şu anki IPv4/IPv6 adresleri (DoH, olmazsa sistem DNS'i)."""
    try:
        ipaddress.ip_network(target, strict=False)
        return [target]
    except ValueError:
        pass
    ips: list[str] = []
    try:
        from .probe import DOH
        import urllib.request
        for t in ("A", "AAAA"):
            for url in DOH:
                try:
                    req = urllib.request.Request(url.format(target).replace("type=A", f"type={t}"), headers={"Accept": "application/dns-json"})
                    with urllib.request.urlopen(req, timeout=4) as r:
                        ips += [a["data"] for a in json.load(r).get("Answer", []) if a.get("type") in (1, 28)]
                    break
                except Exception:
                    continue
    except Exception:
        pass
    if not ips:
        try:
            ips = list({i[4][0] for i in socket.getaddrinfo(target, None)})
        except OSError:
            pass
    return sorted(set(ips))


def add(program: str | None = None, target: str | None = None) -> str:
    """Kural ekler; oluşan kural adını döndürür. En az biri verilmelidir."""
    if not program and not target:
        raise ValueError("uygulama ya da adres gerekli")
    parts = ["New-NetFirewallRule", f"-Group {_q(GROUP)}", "-Direction Outbound", "-Action Block", "-Profile Any"]
    label = []
    if program:
        parts.append(f"-Program {_q(program)}")
        label.append(os.path.basename(program))
    ips = []
    if target:
        ips = resolve(target)
        if not ips:
            raise RuntimeError(f"{target} çözümlenemedi")
        parts.append("-RemoteAddress " + ",".join(_q(i) for i in ips))
        label.append(target)
    disp = "YeniKapı: " + " → ".join(label)
    parts += [f"-DisplayName {_q(disp)}", f"-Description {_q(target or '')}"]
    r = powershell(" ".join(parts) + " | Select-Object -ExpandProperty Name", 60)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:300] or "kural eklenemedi")
    kill_connections(program, ips)
    return r.stdout.strip()


def remove(name: str):
    if IS_WIN:
        powershell(f"Remove-NetFirewallRule -Name {_q(name)} -ErrorAction SilentlyContinue", 60)


def remove_all():
    if IS_WIN:
        powershell(f"Remove-NetFirewallRule -Group {_q(GROUP)} -ErrorAction SilentlyContinue", 60)


def refresh_domains():
    """Alan adı kurallarının IP'lerini günceller (CDN adresleri değişebilir)."""
    for r in list_rules():
        dom = (r.get("desc") or "").strip()
        if not dom or any(c.isdigit() for c in dom.split(".")[-1]):
            continue
        ips = resolve(dom)
        if ips:
            powershell(f"Get-NetFirewallRule -Name {_q(r['name'])} | Set-NetFirewallRule -RemoteAddress " + ",".join(_q(i) for i in ips), 60)


def kill_connections(program: str | None, ips: list[str]):
    """Açık TCP (IPv4) bağlantılarını hemen keser; yeni bağlantıları zaten güvenlik duvarı engeller."""
    if not IS_WIN:
        return
    try:
        import psutil

        class MIB_TCPROW(ctypes.Structure):
            _fields_ = [("dwState", ctypes.c_uint32), ("dwLocalAddr", ctypes.c_uint32), ("dwLocalPort", ctypes.c_uint32),
                        ("dwRemoteAddr", ctypes.c_uint32), ("dwRemotePort", ctypes.c_uint32)]
        iphlp = ctypes.WinDLL("iphlpapi")
        want = set(ips)
        prog = os.path.normcase(program) if program else None
        for c in psutil.net_connections("tcp4"):
            if not c.raddr or c.status != psutil.CONN_ESTABLISHED:
                continue
            if want and c.raddr.ip not in want:
                continue
            if prog:
                try:
                    if os.path.normcase(psutil.Process(c.pid).exe()) != prog:
                        continue
                except Exception:
                    continue
            row = MIB_TCPROW(12,  # MIB_TCP_STATE_DELETE_TCB
                             int.from_bytes(socket.inet_aton(c.laddr.ip), "little"), socket.htons(c.laddr.port),
                             int.from_bytes(socket.inet_aton(c.raddr.ip), "little"), socket.htons(c.raddr.port))
            iphlp.SetTcpEntry(ctypes.byref(row))
    except Exception:
        log.exception("kill_connections")
