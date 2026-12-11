"""Güncellemeden sonraki ilk açılışta yenilikleri bir kez gösterir ("Tamam" ile kapanır)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .. import VERSION
from .theme import TEAL
from .widgets import label


def vkey(v: str) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in v.strip().lstrip("v").split("."))


def for_platform(item: str) -> str | None:
    """Yalnızca Windows'u ilgilendiren maddeler: "Android:" atlanır, "Windows:" öneki kaldırılır."""
    if item.startswith("Android:"):
        return None
    if item.startswith("Windows:"):
        t = item[len("Windows:"):].strip()
        return t[:1].upper() + t[1:]
    return item


def since(md: str, last: str, current: str) -> list[tuple[str, list[str]]]:
    """last < sürüm <= current olan girdiler (en yeni önce). last boşsa yalnızca current."""
    out: list[tuple[str, list[str]]] = []
    for line in md.splitlines():
        t = line.strip()
        if t.startswith("## "):
            out.append((t[3:].strip().lstrip("v"), []))
        elif t.startswith("- ") and out:
            it = for_platform(t[2:].strip())
            if it:
                out[-1][1].append(it)
    cur = vkey(current)
    return [(v, items) for v, items in out if items and vkey(v) <= cur
            and (vkey(v) == cur if not last else vkey(v) > vkey(last))]


def pending(store, md: str, fresh: bool) -> list[tuple[str, list[str]]]:
    last = store.s.seen_version
    if not last and fresh:
        store.update(seen_version=VERSION)   # yeni kurulum: gösterme
        return []
    if last and vkey(last) >= vkey(VERSION):
        return []
    items = since(md, last, VERSION)
    if not items:
        store.update(seen_version=VERSION)
    return items


class WhatsNewDialog(QDialog):
    def __init__(self, parent, items, on_done):
        super().__init__(parent)
        self.setWindowTitle(f"YeniKapı {VERSION} — Yenilikler")
        self.setMinimumWidth(440)
        self._done = on_done
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)
        lay.addWidget(label("Yenilikler", "h1"))
        lay.addWidget(label(f"YeniKapı {VERSION} sürümüne güncellendi.", "sub", True))
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 4, 0, 4)
        bl.setSpacing(8)
        for i, (v, lst) in enumerate(items):
            if len(items) > 1:
                h = label(f"Sürüm {v}", "h2")
                if i:
                    bl.addSpacing(6)
                bl.addWidget(h)
            for t in lst:
                row = QHBoxLayout()
                dot = QLabel("•")
                dot.setStyleSheet(f"color: {TEAL}; font-weight: 700;")
                dot.setFixedWidth(14)
                row.addWidget(dot, 0, Qt.AlignTop)
                row.addWidget(label(t, None, True), 1)
                bl.addLayout(row)
        bl.addStretch()
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QScrollArea.NoFrame)
        sc.setWidget(body)
        sc.setMaximumHeight(380)
        lay.addWidget(sc, 1)
        ok = QPushButton("Tamam")
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        lay.addWidget(ok, 0, Qt.AlignRight)

    def done(self, r):
        self._done()
        super().done(r)
