"""Arayüz duman testi (ekransız): tüm sayfalar açılır, ayarlar değişir, motor hatası düzgün gösterilir."""
import os
import time
import types

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def ctl(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    import yenikapi.app as appmod
    monkeypatch.setattr(appmod, "is_admin", lambda: True)
    monkeypatch.setattr(appmod.autostart, "enable", lambda: True)
    monkeypatch.setattr(appmod.autostart, "disable", lambda: True)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    args = types.SimpleNamespace(autostart=False, after_update=False)
    c = appmod.Controller(app, args)
    yield c, app
    c._quit_now()


def pump(app, secs=0.3):
    end = time.time() + secs
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def test_pages_and_settings(ctl):
    c, app = ctl
    for k in ("home", "apps", "conns", "firewall", "settings", "guide"):
        c.window.go(k)
        for _ in range(3):
            c._tick()
        pump(app, 0.05)
    sp = c.window.pages["settings"]
    sp.engine.setCurrentIndex(1)
    pump(app)
    assert c.store.s.engine == "byedpi"
    assert sp.preset.count() == 1 + len(__import__("yenikapi.strategies", fromlist=["x"]).BYEDPI_PRESETS)
    sp.monitor.setChecked(False)
    pump(app)
    assert not c.window.buttons["conns"].isVisible() or not c.window.buttons["conns"].isVisibleTo(c.window)
    sp.usage.setChecked(False)
    pump(app)
    assert c.store.s.usage_stats is False and c.netmon is None
    sp.theme.setCurrentIndex(1)
    pump(app)
    assert c.store.s.theme == "light"
    for p in ("live", "hour", "day", "week", "month"):
        c.window.pages["apps"].set_period(p)


def test_engine_error_is_shown(ctl, tmp_path, monkeypatch):
    c, app = ctl
    import yenikapi.engine as eng
    monkeypatch.setattr(eng, "bin_dir", lambda: tmp_path / "yok")  # ikililer yokmuş gibi
    c.store.update(dns="system")  # test makinesinin DNS ayarına dokunma
    c.toggle()
    for _ in range(40):
        pump(app, 0.05)
        if c.engine.state == "error":
            break
    assert c.engine.state == "error" and "bulunamadı" in c.engine.error
    c.window.go("home")
    c.window.pages["home"].refresh()
    assert "bulunamadı" in c.window.pages["home"].status.text()
    # sistem ayarları değişmemiş olmalı
    assert c.store.s.proxy_backup is None and c.store.s.dns_backup is None


def test_scan_dialog_opens(ctl):
    c, app = ctl
    c.open_scan()
    pump(app, 0.1)
    assert c._scan_dlg.isVisible()
    c._scan_dlg.close()
