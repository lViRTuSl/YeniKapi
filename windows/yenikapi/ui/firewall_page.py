"""Güvenlik duvarı sayfası ve sağ tık menüleri."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QMenu, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import firewall
from .widgets import card, exe_icon, label


class FwBus(QObject):
    """Arka plan işlerinin sonuçlarını GUI iş parçacığına taşır."""
    rules = Signal(list)
    message = Signal(str, bool)


class Firewall:
    def __init__(self, ctl):
        self.ctl = ctl
        self.bus = FwBus()
        self.bus.message.connect(self._msg)
        self.busy = False

    def _msg(self, text, ok):
        self.ctl.tray.showMessage("YeniKapı", text, 1 if ok else 2, 5000)

    def _bg(self, fn, done_msg=None):
        def run():
            self.busy = True
            try:
                fn()
                if done_msg:
                    self.bus.message.emit(done_msg, True)
            except Exception as e:
                self.bus.message.emit(f"Güvenlik duvarı: {e}", False)
            finally:
                self.busy = False
                self.bus.rules.emit(firewall.list_rules())
        threading.Thread(target=run, daemon=True).start()

    def refresh(self):
        self._bg(lambda: None)

    def block(self, program=None, target=None):
        what = " → ".join(x for x in (program and program.split("\\")[-1], target) if x)
        self._bg(lambda: firewall.add(program, target), f"Engellendi: {what}")

    def remove(self, name):
        self._bg(lambda: firewall.remove(name), "Kural kaldırıldı")

    def remove_all(self):
        self._bg(firewall.remove_all, "Tüm kurallar kaldırıldı")

    def refresh_domains(self):
        self._bg(firewall.refresh_domains, "Alan adı kuralları güncellendi")

    # ---- sağ tık menüleri ----
    def app_menu(self, parent, pos, app: str, path: str):
        m = QMenu(parent)
        a = m.addAction(f"{app} — internetini engelle")
        a.setEnabled(bool(path))
        if not path:
            a.setText(f"{app} — yol bilinmiyor, engellenemez")
        if m.exec(parent.viewport().mapToGlobal(pos)) == a and path:
            self.block(program=path)

    def conn_menu(self, parent, pos, app: str, path: str, target: str):
        m = QMenu(parent)
        a1 = m.addAction(f"{target} adresini tüm uygulamalar için engelle")
        a2 = m.addAction(f"{target} adresini yalnızca {app} için engelle")
        a3 = m.addAction(f"{app} — internetini tamamen engelle")
        a2.setEnabled(bool(path))
        a3.setEnabled(bool(path))
        r = m.exec(parent.viewport().mapToGlobal(pos))
        if r == a1:
            self.block(target=target)
        elif r == a2:
            self.block(program=path, target=target)
        elif r == a3:
            self.block(program=path)


class FirewallPage(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.fw: Firewall = ctl.firewall
        self.fw.bus.rules.connect(self._fill)
        from .pages import scroll
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        root = QVBoxLayout(inner)
        outer.addWidget(scroll(inner))
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        root.addWidget(label("Güvenlik duvarı", "h1"))
        root.addWidget(label("Uygulamaların ya da adreslerin internet bağlantısını engelle. Kurallar Windows Güvenlik Duvarı'na eklenir, "
                             "YeniKapı kapalıyken de geçerlidir; kaldırırken silinir. Bağlantılar ve Uygulamalar sayfalarında sağ tıklayarak da engelleyebilirsin.",
                             "sub", True))
        from .flow import FlowLayout
        row = FlowLayout()
        b1 = QPushButton("Uygulama engelle…", objectName="primary")
        b1.clicked.connect(self._pick_app)
        b2 = QPushButton("Adres engelle…")
        b2.clicked.connect(self._pick_addr)
        b3 = QPushButton("Alan adı IP'lerini yenile")
        b3.clicked.connect(self.fw.refresh_domains)
        b4 = QPushButton("Tümünü kaldır")
        b4.clicked.connect(self._remove_all)
        for b in (b1, b2, b3, b4):
            row.addWidget(b)
        root.addLayout(row)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Kural", "Engellenen adresler", ""])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setShowGrid(False)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.setMinimumHeight(260)
        root.addWidget(self.table, 1)
        self.empty = label("Henüz kural yok.", "sub")
        root.addWidget(self.empty)
        self._loaded = False

    def refresh(self):
        if not self._loaded:
            self._loaded = True
            self.fw.refresh()

    def _fill(self, rules):
        self.table.setRowCount(len(rules))
        self.empty.setVisible(not rules)
        for i, r in enumerate(rules):
            it = QTableWidgetItem((r.get("display") or "").replace("YeniKapı: ", ""))
            if r.get("program"):
                it.setIcon(exe_icon(r["program"]))
                it.setToolTip(r["program"])
            self.table.setItem(i, 0, it)
            rem = r.get("remote") or "Tüm adresler"
            x = QTableWidgetItem(rem if len(rem) < 80 else rem[:77] + "…")
            x.setToolTip(rem)
            self.table.setItem(i, 1, x)
            b = QPushButton("Kaldır")
            b.clicked.connect(lambda _=False, n=r["name"]: self.fw.remove(n))
            self.table.setCellWidget(i, 2, b)

    def _pick_app(self):
        path, _ = QFileDialog.getOpenFileName(self, "Engellenecek uygulama", "C:\\Program Files", "Uygulamalar (*.exe)")
        if path:
            self.fw.block(program=path.replace("/", "\\"))

    def _pick_addr(self):
        t, ok = QInputDialog.getText(self, "Adres engelle", "Alan adı (ör. ornek.com) veya IP adresi — tüm uygulamalar için:")
        if ok and t.strip():
            self.fw.block(target=t.strip().lower())

    def _remove_all(self):
        if QMessageBox.question(self, "YeniKapı", "YeniKapı'nın eklediği tüm güvenlik duvarı kuralları kaldırılsın mı?") == QMessageBox.Yes:
            self.fw.remove_all()
