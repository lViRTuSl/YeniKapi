"""ByeDPI modunda isteğe bağlı sistem DNS'i değişikliği (etkin bağdaştırıcılar). Önceki ayar yedeklenir."""
from __future__ import annotations

import json

from .strategies import DNS_V6
from .winutil import IS_WIN, powershell

PS_GET = ("Get-NetAdapter | Where-Object {$_.Status -eq 'Up'} | ForEach-Object { "
          "$i=$_.ifIndex; $v4=(Get-DnsClientServerAddress -InterfaceIndex $i -AddressFamily IPv4).ServerAddresses; "
          "$v6=(Get-DnsClientServerAddress -InterfaceIndex $i -AddressFamily IPv6).ServerAddresses; "
          "$dhcp=(Get-NetIPInterface -InterfaceIndex $i -AddressFamily IPv4).Dhcp; "
          "$st=(Get-ItemProperty \"HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces\\$((Get-NetAdapter -InterfaceIndex $i).InterfaceGuid)\" -Name NameServer -ErrorAction SilentlyContinue).NameServer; "
          "[pscustomobject]@{i=$i; v4=@($v4); v6=@($v6); static=[string]$st} } | ConvertTo-Json -Compress")


def snapshot() -> list[dict]:
    if not IS_WIN:
        return []
    r = powershell(PS_GET)
    if r.returncode != 0 or not r.stdout.strip():
        return []
    data = json.loads(r.stdout)
    return data if isinstance(data, list) else [data]


def apply(dns: str, v6: str | None = None) -> list[dict]:
    """DNS'i uygular, geri yükleme için önceki durumu döndürür."""
    if not IS_WIN:
        return []
    before = snapshot()
    servers = [dns] + ([v6] if v6 else ([DNS_V6[dns]] if dns in DNS_V6 else []))
    for a in before:
        powershell(f"Set-DnsClientServerAddress -InterfaceIndex {int(a['i'])} -ServerAddresses @({','.join(repr(x) for x in servers)})")
    powershell("Clear-DnsClientCache")
    return before


def restore(before: list[dict]):
    for a in before or []:
        i = int(a["i"])
        static = (a.get("static") or "").replace(" ", ",").strip(",")
        if static:
            addrs = [x for x in static.split(",") if x]
            powershell(f"Set-DnsClientServerAddress -InterfaceIndex {i} -ServerAddresses @({','.join(repr(x) for x in addrs)})")
        else:
            powershell(f"Set-DnsClientServerAddress -InterfaceIndex {i} -ResetServerAddresses")
    if before:
        powershell("Clear-DnsClientCache")
