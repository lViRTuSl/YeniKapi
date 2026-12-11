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


def test_speed_card(ctl, monkeypatch):
    c, app = ctl
    from yenikapi import netpause, speedtest as spt
    monkeypatch.setattr(netpause, "pause", lambda store: False)    # gerçek güvenlik duvarına dokunma (selftest sınar)
    monkeypatch.setattr(netpause, "resume", lambda store: None)
    card = c.window.pages["home"].speed
    assert card.isVisibleTo(c.window.pages["home"]) and card.start_btn.text() == "Testi başlat"
    calls = []

    def fake_run(self):
        self.on_progress("İndirme", 512.3, 0.4)
        calls.append(self.pause(True))
        self.pause(False)
        return spt.Result("fast", 943.2, 512.8, 7, 2, "Netflix — Istanbul, TR", "Superonline", "1.2.3.4", 10**9, 5 * 10**8, False)
    monkeypatch.setattr(spt.SpeedTest, "run", fake_run)
    card.prov["fast"].click()
    pump(app)
    assert c.store.s.speed_provider == "fast"
    card.start_btn.click()
    pump(app, 1.0)
    assert card.test is None and card.res.isVisibleTo(card) and card.r_down.text() == "943.2"
    assert "Superonline" in card.r_info.text() and calls == [False]
    assert c.store.s.pause_backup is None

    def bad_run(self):
        raise RuntimeError("Fast.com sunucusu bulunamadı.")
    monkeypatch.setattr(spt.SpeedTest, "run", bad_run)
    card.start_btn.click()
    pump(app, 0.4)
    assert card.err.isVisibleTo(card) and "bulunamadı" in card.err.text()
    card.close_btn.click()
    assert card.hint.isVisibleTo(card)


def test_wheel_does_not_change_combos(ctl):
    c, app = ctl
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    c.window.go("settings")
    c.window.resize(700, 400)
    c.window.show()
    pump(app)
    sp = c.window.pages["settings"]
    before = (sp.engine.currentIndex(), sp.dns.currentIndex(), sp.theme.currentIndex(), c.store.s.engine, c.store.s.dns)
    for cb in (sp.engine, sp.dns, sp.theme, sp.preset):
        for d in (-120, 120, -120):
            ev = QWheelEvent(QPointF(5, 5), QPointF(cb.mapToGlobal(QPoint(5, 5))), QPoint(0, 0), QPoint(0, d),
                             Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
            QApplication.sendEvent(cb, ev)
        pump(app, 0.05)
    assert (sp.engine.currentIndex(), sp.dns.currentIndex(), sp.theme.currentIndex(), c.store.s.engine, c.store.s.dns) == before
    assert sp.engine.focusPolicy() == Qt.StrongFocus


def test_whatsnew_and_dark_dialogs(ctl):
    c, app = ctl
    from yenikapi import VERSION
    from yenikapi.ui.guide import _read_changelog
    from yenikapi.ui.whatsnew import pending
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QMessageBox
    c.store.update(seen_version="0.0.1")
    items = pending(c.store, _read_changelog(), False)
    from yenikapi.ui.whatsnew import vkey
    assert items and all(vkey(v) <= vkey(VERSION) for v, _ in items)   # yalnızca Android maddeli sürümler Windows'ta atlanır
    c.window.hide()
    c._whatsnew_checked = False
    c.window.show()
    pump(app, 0.8)
    dlg = getattr(c, "whatsnew", None)
    assert dlg is not None and dlg.isVisible()
    dlg.findChildren(__import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton)[-1].click()
    pump(app, 0.2)
    assert c.store.s.seen_version == VERSION and not dlg.isVisible()
    assert pending(c.store, _read_changelog(), False) == []
    # Diyaloglar seçili temada: koyu arka plan, açık temada açık
    mb = QMessageBox(c.window)
    assert mb.palette().color(QPalette.Window).name() == "#0b1220"
    c.store.update(theme="light")
    pump(app, 0.2)
    assert QMessageBox(c.window).palette().color(QPalette.Window).name() == "#f6f7fb"
