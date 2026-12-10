from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QConicalGradient, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QCheckBox, QFileIconProvider, QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .theme import INDIGO, TEAL


def fmt_bytes(b: float) -> str:
    b = float(b)
    for unit, div in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if b >= div:
            return f"{b / div:.2f} {unit}".replace(".", ",") if unit == "GB" else f"{b / div:.1f} {unit}".replace(".", ",")
    return f"{int(b)} B"


def fmt_speed(b: float) -> str:
    return fmt_bytes(b) + "/s"


def proto_name(p: int) -> str:
    return {6: "TCP", 17: "UDP"}.get(p, str(p))


def card(*widgets, margins=16, spacing=8) -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(margins, margins, margins, margins)
    lay.setSpacing(spacing)
    for w in widgets:
        lay.addWidget(w) if isinstance(w, QWidget) else lay.addLayout(w)
    return f


def label(text="", obj=None, wrap=False) -> QLabel:
    l = QLabel(text)
    if obj:
        l.setObjectName(obj)
    l.setWordWrap(wrap)
    return l


def app_icon(size=64, color=TEAL, on=True) -> QIcon:
    """Kemerli kapı + geçen ok logosu (tepsi ve pencere simgesi)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor("#0F766E" if on else "#475569"))
    g.setColorAt(1, QColor("#312E81" if on else "#1E293B"))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.22, size * 0.22)
    s = size / 108
    pen = QPen(QColor("white"), 5 * s, Qt.SolidLine, Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    path = QPainterPath(QPointF(38 * s, 74 * s))
    path.lineTo(38 * s, 50 * s)
    path.arcTo(QRectF(38 * s, 34 * s, 32 * s, 32 * s), 180, -180)
    path.lineTo(70 * s, 74 * s)
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#5EEAD4" if on else "#94A3B8"))
    arrow = QPainterPath(QPointF(30 * s, 60 * s))
    for x, y in ((64, 60), (57, 53), (60.5, 49.5), (73.5, 62.5), (60.5, 75.5), (57, 72), (64, 65), (30, 65)):
        arrow.lineTo(x * s, y * s)
    p.drawPath(arrow)
    p.end()
    return QIcon(pm)


_icons: dict[str, QIcon] = {}


def exe_icon(path: str) -> QIcon:
    if not path:
        return QIcon()
    ic = _icons.get(path)
    if ic is None:
        from PySide6.QtCore import QFileInfo
        ic = QFileIconProvider().icon(QFileInfo(path))
        if len(_icons) > 300:
            _icons.clear()
        _icons[path] = ic
    return ic


class PowerButton(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(220, 220)
        self.setCursor(Qt.PointingHandCursor)
        self.state = "idle"
        self.angle = 0
        self._t = QTimer(self, interval=30, timeout=self._spin)

    def set_state(self, st: str):
        self.state = st
        self._t.start() if st == "starting" else self._t.stop()
        self.update()

    def _spin(self):
        self.angle = (self.angle + 8) % 360
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(12, 12, 196, 196)
        base = self.palette().window().color()
        p.setPen(QPen(QColor(120, 130, 150, 60), 10))
        p.drawEllipse(r)
        on = self.state == "running"
        if on or self.state == "starting":
            g = QConicalGradient(r.center(), -self.angle)
            g.setColorAt(0, QColor(TEAL))
            g.setColorAt(0.5, QColor(INDIGO))
            g.setColorAt(1, QColor(TEAL))
            pen = QPen(QBrush(g), 10, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            if on:
                p.drawEllipse(r)
            else:
                p.drawArc(r, int(-self.angle * 16), 100 * 16)
        inner = QRectF(42, 42, 136, 136)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(45, 212, 191, 40) if on else QColor(120, 130, 150, 35))
        p.drawEllipse(inner)
        col = QColor(TEAL) if on else (QColor("#F43F5E") if self.state == "error" else QColor("#94A3B8"))
        p.setPen(QPen(col, 7, Qt.SolidLine, Qt.RoundCap))
        c = inner.center()
        p.drawArc(QRectF(c.x() - 32, c.y() - 30, 64, 64), 120 * 16, 300 * 16)
        p.drawLine(QPointF(c.x(), c.y() - 38), QPointF(c.x(), c.y() - 4))


class Sparkline(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(70)
        self.data: list[tuple[int, int]] = [(0, 0)] * 60

    def push(self, down, up):
        self.data = self.data[1:] + [(down, up)]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        mx = max(1024, max(max(d, u) for d, u in self.data))
        for idx, col, width in ((1, INDIGO, 2), (0, TEAL, 2.5)):
            path = QPainterPath()
            for i, v in enumerate(self.data):
                x = w * i / (len(self.data) - 1)
                y = h - 2 - (h - 4) * v[idx] / mx
                path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
            p.setPen(QPen(QColor(col), width))
            p.drawPath(path)


class BarChart(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(170)
        self.bins: list[tuple[str, int, int]] = []

    def set_bins(self, bins):
        self.bins = bins
        self.update()

    def paintEvent(self, _):
        if not self.bins:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - 18
        mx = max(1, max(r + t for _, r, t in self.bins))
        slot = w / len(self.bins)
        bw = slot * 0.62
        sub = self.palette().placeholderText().color()
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        p.setFont(f)
        step = max(1, len(self.bins) // 8)
        for i, (lab, r, t) in enumerate(self.bins):
            x = i * slot + (slot - bw) / 2
            hr, ht = h * r / mx, h * t / mx
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(INDIGO))
            p.drawRoundedRect(QRectF(x, h - hr - ht, bw, ht), 3, 3)
            p.setBrush(QColor(TEAL))
            p.drawRoundedRect(QRectF(x, h - hr, bw, hr), 3, 3)
            if i % step == 0:
                p.setPen(sub)
                p.drawText(QRectF(i * slot - 10, h + 2, slot + 20, 16), Qt.AlignHCenter, lab)


class ToggleRow(QWidget):
    """Anahtar + satır kaydıran metin (uzun etiketler pencereyi genişletmez)."""
    toggled = Signal(bool)

    def __init__(self, text: str):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        self.box = QCheckBox()
        self.box.toggled.connect(self.toggled.emit)
        self.text = QLabel(text)
        self.text.setWordWrap(True)
        self.text.setCursor(Qt.PointingHandCursor)
        self.text.mousePressEvent = lambda e: self.box.toggle()
        lay.addWidget(self.box, 0, Qt.AlignTop)
        lay.addWidget(self.text, 1)

    def setChecked(self, v):
        self.box.setChecked(v)

    def isChecked(self):
        return self.box.isChecked()
