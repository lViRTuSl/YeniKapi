import argparse
import logging
import logging.handlers
import sys

from .paths import data_dir


def main():
    ap = argparse.ArgumentParser(prog="YeniKapi")
    ap.add_argument("--autostart", action="store_true")
    ap.add_argument("--after-update", action="store_true")
    ap.add_argument("--cleanup", action="store_true", help="Kaldırma: sistem ayarlarını geri yükle, görevi sil")
    ap.add_argument("--selftest", action="store_true")
    args, _ = ap.parse_known_args()

    h = logging.handlers.RotatingFileHandler(data_dir() / "yenikapi.log", maxBytes=512 * 1024, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[h], format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.selftest:
        from .selftest import run
        sys.exit(run())
    if args.cleanup:
        from . import autostart
        from .config import Store
        from .engine import cleanup_system
        cleanup_system(Store())
        autostart.disable()
        from . import firewall
        firewall.remove_all()
        import psutil
        from .paths import bin_dir
        own = str(bin_dir()).lower()
        for p in psutil.process_iter(["name", "exe"]):
            try:
                if (p.info["name"] or "").lower() in ("goodbyedpi.exe", "ciadpi.exe") and (p.info["exe"] or "").lower().startswith(own):
                    p.kill()
            except Exception:
                pass
        sys.exit(0)

    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication

    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setApplicationName("YeniKapı")
    from .ui.theme import install_translator
    install_translator(app)   # Evet/Hayır/Tamam gibi standart düğmeler Türkçe
    app.setQuitOnLastWindowClosed(False)

    # Tek örnek: ikinci açılış var olan pencereyi öne getirir
    name = "YeniKapi.single"
    sock = QLocalSocket()
    sock.connectToServer(name)
    if sock.waitForConnected(300):
        sock.write(b"show" if not args.autostart else b"noop")
        sock.waitForBytesWritten(300)
        sys.exit(0)
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.listen(name)

    from .app import Controller
    ctl = Controller(app, args)

    def on_conn():
        c = server.nextPendingConnection()
        if c and c.waitForReadyRead(300) and bytes(c.readAll()) == b"show":
            ctl.show_window()
    server.newConnection.connect(on_conn)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
