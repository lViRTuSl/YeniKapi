"""Strateji tanımları. GoodbyeDPI ön ayarları GoodbyeDPI-Turkey / SplitWire-Turkey'den,
ByeDPI ön ayarları ve tarama adayları SplitCord-Turkey'den alınmıştır (Android ile aynı)."""
from __future__ import annotations

import shlex

DEFAULT_HOSTS = [
    "discord.gg", "discord.com", "discordapp.com", "discordapp.net", "discord.media", "discordcdn.com",
    "roblox.com", "rbxcdn.com", "rbxinfra.net", "rbxtrk.com", "arkoselabs.com", "wattpad.com",
]

# DNS argümanları ön ayardan ayrı tutulur; kullanıcının DNS seçimiyle eklenir.
GDPI_PRESETS: list[tuple[str, str]] = [
    ("Standart", "-5 --set-ttl 5"),
    ("Alternatif 1", "--set-ttl 3"),
    ("Alternatif 2", "-5"),
    ("Alternatif 3", "-9"),
    ("Alternatif 4", "-6"),
    ("Alternatif 5", "-7"),
    ("Alternatif 6", "-8"),
    ("Alternatif 7", "-5 --set-ttl 3"),
    ("Alternatif 8", "-6 --set-ttl 3"),
    ("Alternatif 9", "-7 --set-ttl 3"),
    ("Alternatif 10", "-8 --set-ttl 3"),
    ("Alternatif 11", "-9 --set-ttl 3"),
    ("Alternatif 12", "-5 --set-ttl 4"),
    ("Alternatif 13", "-9 --set-ttl 4"),
    ("Alternatif 14", "-5 --set-ttl 7"),
    ("Alternatif 15", "-9 --set-ttl 7"),
]

BYEDPI_PRESETS: list[tuple[str, str]] = [
    ("Standart", "--split 1+s --disorder 3+s --tlsrec 3+s --mod-http h,d"),
    ("SplitWire ByeDPI", "--split 1 --disorder 3+s --mod-http h,d --auto torst --tlsrec 1+s"),
    ("Alternatif 1", "--disorder 3+s --tlsrec 3+s"),
    ("Alternatif 2", "--split 1+s --disorder 3+s --mod-http h,d"),
    ("Alternatif 3", "--disorder 1+s --tlsrec 1+s"),
    ("Alternatif 5", "--split 1+s --tlsrec 1+s --mod-http h,d"),
    ("Alternatif 6", "--split 1+s --tlsrec 1+s"),
    ("Sahte paket + TTL", "--fake -1 --ttl 8 --tlsrec 1+s"),
    ("OOB", "--oob 1 --tlsrec 1+s"),
]

BYEDPI_SCAN = [
    "-r 1+s",
    "-s1 -At -d2 -f-1 -r1+s -An",
    "--split 1+s --disorder 2 --auto=torst",
    "--disorder 1 --auto=torst --tlsrec 1+s",
    "--fake -1 --ttl 8",
    "--split 1 --disorder 3+s --mod-http=h,d --auto=torst --tlsrec 1+s",
    "-s1 -d1 -At -r1+s -An",
    "-s1 -At -d2 -r1+s -An",
    "--split 1+s --disorder 3+s --tlsrec 3+s",
    "--disorder 3+s --tlsrec 3+s",
    "--split 1+s --tlsrec 1+s",
    "--tlsrec 2+sm --oob -9+n --disorder -5+he --auto none",
    "--fake -5+s --fake-sni apple.com --auto none",
    "--disorder -1+s --auto none",
    "--split -2+nm --tlsrec -3+n --split -3+he --auto none",
    "--oob 7+hm --auto none",
    "--disorder 10+ne --mod-http d,r --auto none",
]

# Türk İSS'leri 53. porttaki DNS'e müdahale edebilir: önerilenler şifreli DNS ya da standart dışı port.
DNS_OPTIONS = [
    ("doh", "Şifreli DNS – DoH (önerilen)"),
    ("77.88.8.8:1253", "Yandex, özel port 1253 (GoodbyeDPI-Turkey)"),
    ("94.140.14.14:5353", "AdGuard, özel port 5353"),
    ("1.1.1.1", "Cloudflare 1.1.1.1 (port 53, İSS araya girebilir)"),
    ("8.8.8.8", "Google 8.8.8.8 (port 53, İSS araya girebilir)"),
    ("system", "Sistem DNS'i (dokunma)"),
]
DNS_V6 = {"1.1.1.1": "2606:4700:4700::1111", "8.8.8.8": "2001:4860:4860::8888", "77.88.8.8": "2a02:6b8::feed:0ff",
          "94.140.14.14": "2a10:50c0::ad1:ff", "9.9.9.9": "2620:fe::fe"}


def dns_target(dns: str) -> tuple[str, int] | None:
    """'doh' -> yerel DoH sunucusu; 'ip:port' / 'ip' -> doğrudan; 'system' -> None."""
    if not dns or dns == "system":
        return None
    if dns == "doh":
        return ("127.0.0.1", 53)
    ip, _, port = dns.partition(":")
    return ip, int(port or 53)

BYEDPI_PORT = 10880      # Android ile çakışma olmasın diye farklı
BYEDPI_TEST_PORT = 10881


def presets(engine: str):
    return GDPI_PRESETS if engine == "gdpi" else BYEDPI_PRESETS


def scan_candidates(engine: str, banned) -> list[str]:
    base = [a for _, a in GDPI_PRESETS] if engine == "gdpi" else [a for _, a in BYEDPI_PRESETS] + BYEDPI_SCAN
    out = []
    for a in base:
        if a not in out and a not in banned:
            out.append(a)
    return out


def desync_args(s) -> str:
    if s.use_custom and s.custom_args.strip():
        return s.custom_args.strip()
    pre, auto = (s.gdpi_preset, s.gdpi_auto) if s.engine == "gdpi" else (s.byedpi_preset, s.byedpi_auto)
    if pre == "auto":
        return auto or presets(s.engine)[0][1]
    for name, args in presets(s.engine):
        if name == pre:
            return args
    return presets(s.engine)[0][1]


def display_name(s) -> str:
    if s.use_custom and s.custom_args.strip():
        return "Özel"
    pre = s.gdpi_preset if s.engine == "gdpi" else s.byedpi_preset
    eng = "GoodbyeDPI" if s.engine == "gdpi" else "ByeDPI"
    return f"{eng} • {'Otomatik' if pre == 'auto' else pre}"


def host_list(s) -> list[str]:
    out = []
    for line in s.hosts.splitlines():
        h = line.strip().lower()
        if h and not h.startswith("#") and h not in out:
            out.append(h)
    return out


def tokenize(a: str) -> list[str]:
    return shlex.split(a, posix=True)


YANDEX_1253 = "77.88.8.8:1253"


def gdpi_args(s, desync: str | None = None, blacklist_path: str | None = None, doh_fallback: bool = False) -> list[str]:
    """DoH modunda GoodbyeDPI DNS'e dokunmaz (sistem DNS'i yerel sunucuya ayarlanır): WinDivert
    DNS'i loopback'e yönlendiremiyor. doh_fallback=True: Yandex 1253 yönlendirmesi (kanıtlanmış yol)."""
    a = tokenize(desync if desync is not None else desync_args(s))
    dns = s.dns
    if dns == "doh":
        if not doh_fallback:
            dns = "system"
        else:
            dns = YANDEX_1253
    t = dns_target(dns)
    if t:
        ip, port = t
        a += ["--dns-addr", ip, "--dns-port", str(port)]
        v6 = DNS_V6.get(ip)
        if v6:
            a += ["--dnsv6-addr", v6, "--dnsv6-port", str(port)]
    if s.host_mode == "list" and blacklist_path:
        a += ["--blacklist", blacklist_path]
    return a


def byedpi_args(s, port: int = BYEDPI_PORT, desync: str | None = None) -> list[str]:
    return ["-i", "127.0.0.1", "-p", str(port)] + tokenize(desync if desync is not None else desync_args(s))


def pac_script(hosts: list[str] | None, port: int = BYEDPI_PORT) -> str:
    """hosts=None: tüm trafik proxy'den; liste: yalnızca o alan adları (ve alt alanları)."""
    proxy = f"SOCKS5 127.0.0.1:{port}; SOCKS 127.0.0.1:{port}; DIRECT"
    head = "function FindProxyForURL(url, host) {\n  host = host.toLowerCase();\n"
    # Yerel adresler doğrudan; isInNet yalnızca IP yazılmışsa çağrılır (DNS sorgusu yapmasın diye)
    local = ('  if (isPlainHostName(host) || shExpMatch(host, "*.local") || host == "localhost") return "DIRECT";\n'
             '  if (/^\\d+\\.\\d+\\.\\d+\\.\\d+$/.test(host) && (isInNet(host, "10.0.0.0", "255.0.0.0") ||\n'
             '      isInNet(host, "172.16.0.0", "255.240.0.0") || isInNet(host, "192.168.0.0", "255.255.0.0") ||\n'
             '      isInNet(host, "127.0.0.0", "255.0.0.0") || isInNet(host, "169.254.0.0", "255.255.0.0"))) return "DIRECT";\n')
    if hosts is None:
        return head + local + f'  return "{proxy}";\n}}\n'
    conds = " ||\n      ".join(f'host == "{h}" || dnsDomainIs(host, ".{h}")' for h in hosts) or "false"
    return head + f'  if ({conds}) return "{proxy}";\n  return "DIRECT";\n}}\n'


def parse_version(v: str) -> tuple[int, ...]:
    v = v.strip().lstrip("vV").split("-")[0]
    try:
        return tuple(int(x) for x in v.split("."))
    except ValueError:
        return (0,)


# Discord sesli kanal: GoodbyeDPI/ByeDPI UDP'ye dokunmaz. winws (zapret) yalnızca Discord/STUN
# olarak tanınan UDP paketlerinden önce sahte paket gönderir; diğer trafiğe dokunmaz.
VOICE_UDP_PORTS = "19294-19344,50000-65535"


def winws_voice_args(bin_path: str) -> list[str]:
    import os
    fake = os.path.join(bin_path, "discord_udp.bin")
    return [f"--wf-udp={VOICE_UDP_PORTS}", f"--filter-udp={VOICE_UDP_PORTS}", "--filter-l7=discord,stun",
            "--dpi-desync=fake", f"--dpi-desync-fake-discord={fake}", f"--dpi-desync-fake-stun={fake}",
            "--dpi-desync-repeats=6"]
