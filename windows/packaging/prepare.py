"""Derleme öncesi hazırlık: _version.py, version_info.txt ve bin/ (GoodbyeDPI resmi sürümü, SHA-256 doğrulamalı).
Kullanım: python packaging/prepare.py <ciadpi.exe yolu>"""
import hashlib
import io
import pathlib
import shutil
import sys
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
VERSION = (ROOT.parent / "VERSION").read_text().strip()
GDPI_URL = "https://github.com/ValdikSS/GoodbyeDPI/releases/download/0.2.3rc3/goodbyedpi-0.2.3rc3-2.zip"
GDPI_SHA = "37f96b32d050dadcc930a639eba68e1ccd57ed5c04a5f77dfca908f01905a4c5"

(ROOT / "yenikapi" / "_version.py").write_text(f'VERSION = "{VERSION}"\n')
a, b, c = (int(x) for x in VERSION.split("."))
(ROOT / "packaging" / "version_info.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({a}, {b}, {c}, 0), prodvers=({a}, {b}, {c}, 0)),
  kids=[StringFileInfo([StringTable('041F04B0', [StringStruct('CompanyName', 'ViRTuS'),
    StringStruct('FileDescription', 'YeniKapı DPI aşım aracı'), StringStruct('FileVersion', '{VERSION}'),
    StringStruct('ProductName', 'YeniKapı'), StringStruct('ProductVersion', '{VERSION}'),
    StringStruct('OriginalFilename', 'YeniKapi.exe'), StringStruct('LegalCopyright', 'MIT')])]),
    VarFileInfo([VarStruct('Translation', [1055, 1200])])])
""", encoding="utf-8")

bin_dir = ROOT / "bin"
(bin_dir / "licenses").mkdir(parents=True, exist_ok=True)
data = urllib.request.urlopen(GDPI_URL, timeout=60).read()
got = hashlib.sha256(data).hexdigest()
if got != GDPI_SHA:
    sys.exit(f"GoodbyeDPI arşivi doğrulanamadı: {got}")
with zipfile.ZipFile(io.BytesIO(data)) as z:
    for n in z.namelist():
        base = n.split("/")
        if len(base) == 3 and base[1] == "x86_64" and base[2]:
            (bin_dir / base[2]).write_bytes(z.read(n))
        elif len(base) == 3 and base[1] == "licenses" and base[2]:
            (bin_dir / "licenses" / base[2]).write_bytes(z.read(n))
# Discord ses (UDP) için zapret winws.exe — WinDivert, GoodbyeDPI'ninki paylaşılır (tek sürücü)
ZAPRET_URL = "https://github.com/Flowseal/zapret-discord-youtube/releases/download/1.10.2/zapret-discord-youtube-1.10.2.zip"
ZAPRET_SHA = "5eaac9fb2e4b1abd693487452a3ff3f4dfe9578a45f9ddddfa4bc1f5a6bb62d5"
data = urllib.request.urlopen(ZAPRET_URL, timeout=60).read()
got = hashlib.sha256(data).hexdigest()
if got != ZAPRET_SHA:
    sys.exit(f"zapret arşivi doğrulanamadı: {got}")
with zipfile.ZipFile(io.BytesIO(data)) as z:
    pick = {"bin/winws.exe": "winws.exe", "bin/cygwin1.dll": "cygwin1.dll", "bin/ACTIVE_DISCORD_UDP.bin": "discord_udp.bin",
            "LICENSE.txt": "licenses/LICENSE-zapret.txt", "LICENSE": "licenses/LICENSE-zapret.txt"}
    for n in z.namelist():
        rel = n.split("/", 1)[1] if "/" in n else n
        if rel in pick:
            (bin_dir / pick[rel]).write_bytes(z.read(n))
for f in ("winws.exe", "cygwin1.dll", "discord_udp.bin"):
    if not (bin_dir / f).exists():
        sys.exit(f"zapret arşivinde {f} yok")
if len(sys.argv) > 1:
    shutil.copy(sys.argv[1], bin_dir / "ciadpi.exe")
    shutil.copy(ROOT.parent / "android/app/src/main/cpp/byedpi/LICENSE", bin_dir / "licenses" / "LICENSE-byedpi.txt")
print("hazır:", sorted(p.name for p in bin_dir.iterdir()))
