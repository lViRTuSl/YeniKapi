from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget, QProgressBar, QHeaderView, QAbstractItemView)

from .firewall_page import FirewallPage
from .guide import GuidePage
from .pages import AppsPage, ConnsPage, HomePage, SettingsPage
from .widgets import app_icon, label

NAV = [("home", "  Kalkan"), ("apps", "  Uygulamalar"), ("conns", "  Bağlantılar"), ("firewall", "  Güvenlik duvarı"), ("settings", "  Ayarlar"), ("guide", "  Kılavuz")]


class MainWindow(QMainWindow):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.setWindowTitle("YeniKapı")
        self.setWindowIcon(app_icon(256))
        self.resize(1060, 700)
        # En küçük boyut yazı ölçeğiyle büyür, ama ekrandan büyük olmaz
        from PySide6.QtGui import QGuiApplication
        k = max(1.0, self.font().pointSizeF() / 9.0)
        scr = QGuiApplication.primaryScreen().availableGeometry() if QGuiApplication.primaryScreen() else None
        mw, mh = int(760 * k), int(520 * k)
        if scr:
            mw, mh = min(mw, int(scr.width() * 0.95)), min(mh, int(scr.height() * 0.9))
        self.setMinimumSize(mw, mh)
        self.resize(max(mw, 1060), max(mh, 700))
        root = QWidget(objectName="root")
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        side = QWidget(objectName="side")
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 18, 12, 18)
        logo = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(app_icon(36).pixmap(36, 36))
        logo.addWidget(ic)
        logo.addWidget(label("YeniKapı", "h2"))
        logo.addStretch()
        sl.addLayout(logo)
        sl.addSpacing(16)
        self.stack = QStackedWidget()
        self.pages = {"home": HomePage(ctl), "apps": AppsPage(ctl), "conns": ConnsPage(ctl), "settings": SettingsPage(ctl), "firewall": FirewallPage(ctl), "guide": GuidePage(ctl)}
        self.buttons = {}
        for key, text in NAV:
            b = QPushButton(text, objectName="nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.go(k))
            sl.addWidget(b)
            self.buttons[key] = b
            self.stack.addWidget(self.pages[key])
        sl.addStretch()
        self.foot = label("", "sub", True)
        sl.addWidget(self.foot)
        # Kenar çubuğu en uzun menü yazısına göre genişler (yazı ölçeği büyükse kırpılmaz)
        side.setMinimumWidth(max(180, max(b.sizeHint().width() for b in self.buttons.values()) + 24))
        side.setMaximumWidth(side.minimumWidth() + 40)
        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.current = "home"
        self.go("home")

    def go(self, key):
        if not self.buttons[key].isVisible():
            key = "home"
        self.current = key
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        self.stack.setCurrentWidget(self.pages[key])
        self.ctl.refresh_page()

    def apply_visibility(self, s):
        self.buttons["apps"].setVisible(s.usage_stats or s.monitor)
        self.buttons["conns"].setVisible(s.monitor)
        if not self.buttons[self.current].isVisible():
            self.go("home")

    def showEvent(self, e):
        super().showEvent(e)
        self.ctl.on_window_shown()

    def closeEvent(self, e):
        # Pencereyi kapatmak uygulamayı kapatmaz; tepsiye küçülür
        e.ignore()
        self.hide()
        self.ctl.on_hidden()

    def changeEvent(self, e):
        super().changeEvent(e)
        if self.isMinimized():
            self.ctl.on_hidden()


class ScanDialog(QDialog):
    step = Signal(int, int, object)
    done = Signal(object)

    def __init__(self, parent, ctl):
        super().__init__(parent)
        self.ctl = ctl
        self.setWindowTitle("Strateji taraması")
        self.resize(640, 460)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Motor geçici olarak durdurulur; her strateji gerçek bir discord.com bağlantısıyla denenir. "
                            "İlk çalışan (Hızlı) ya da en hızlısı (Tümü) kaydedilir.", "sub", True))
        from .flow import FlowLayout
        row = FlowLayout()
        self.quick = QPushButton("Hızlı tarama", objectName="primary")
        self.full = QPushButton("Tümünü test et")
        self.cancel = QPushButton("Durdur")
        self.cancel.setEnabled(False)
        for b in (self.quick, self.full, self.cancel):
            row.addWidget(b)
        lay.addLayout(row)
        self.bar = QProgressBar()
        self.status = label("", "sub", True)
        lay.addWidget(self.bar)
        lay.addWidget(self.status)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["", "Argümanlar", "Sonuç"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        lay.addWidget(self.table, 1)
        self.quick.clicked.connect(lambda: self._start(False))
        self.full.clicked.connect(lambda: self._start(True))
        self.cancel.clicked.connect(ctl.cancel_scan)
        self.step.connect(self._on_step)
        self.done.connect(self._on_done)

    def _start(self, all_):
        self.table.setRowCount(0)
        self.bar.setValue(0)
        self.status.setText("Başlatılıyor…")
        for b in (self.quick, self.full):
            b.setEnabled(False)
        self.cancel.setEnabled(True)
        self.ctl.run_scan(all_, self.step.emit, self.done.emit)

    def _on_step(self, i, n, r):
        a, ok, sec, msg = r
        self.bar.setMaximum(max(n, 1))
        self.bar.setValue(i)
        self.status.setText(f"Deneniyor {i}/{n}")
        if not a:
            self.status.setText(msg)
            return
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem("✓" if ok else "✗"))
        self.table.setItem(row, 1, QTableWidgetItem(a))
        self.table.setItem(row, 2, QTableWidgetItem(f"{int(sec * 1000)} ms" if ok else msg))

    def _on_done(self, found):
        for b in (self.quick, self.full):
            b.setEnabled(True)
        self.cancel.setEnabled(False)
        self.status.setText(f"Bulundu ve uygulandı: {found}" if found else "Çalışan strateji bulunamadı. DNS'i veya motoru değiştirip tekrar deneyin.")

    def closeEvent(self, e):
        if self.ctl.scanning:
            self.ctl.cancel_scan()
        super().closeEvent(e)
