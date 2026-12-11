# PyInstaller: python -m PyInstaller packaging/yenikapi.spec  (windows/ klasöründen)
import os
from PySide6.QtCore import QLibraryInfo
root = os.path.abspath(".")
a = Analysis(
    [os.path.join(root, "packaging", "launcher.py")],
    pathex=[root],
    binaries=[],
    # Harici araçlar veri olarak kopyalanır (PyInstaller bunları işlemeye/çözümlemeye çalışmasın)
    datas=[(os.path.join(root, "bin", f), "bin") for f in ("ciadpi.exe", "goodbyedpi.exe", "WinDivert.dll", "WinDivert64.sys", "winws.exe", "cygwin1.dll", "discord_udp.bin")] + [(os.path.join(root, "..", "CHANGELOG.md"), ".")]
          + [(os.path.join(root, "bin", "licenses"), os.path.join("bin", "licenses"))]
          + [(os.path.join(QLibraryInfo.path(QLibraryInfo.TranslationsPath), "qtbase_tr.qm"), "tr")],
    hiddenimports=["yenikapi.app", "yenikapi.netmon", "yenikapi.probe", "yenikapi.selftest", "PySide6.QtNetwork"],
    excludes=["tkinter", "unittest", "pydoc", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtSvg",
              "PySide6.QtOpenGL", "PySide6.QtMultimedia", "PySide6.QtWebEngineCore"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="YeniKapi", console=False, uac_admin=True,
          icon=os.path.join(root, "packaging", "yenikapi.ico"), version=os.path.join(root, "packaging", "version_info.txt"),
          upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="YeniKapi", upx=False)
