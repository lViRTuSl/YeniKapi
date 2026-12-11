"""Fare tekerleği yalnızca sayfayı kaydırır: üzerinden geçilen açılır menü, sayı kutusu ya da kaydırıcının
değeri tıklanmadan değişmez. Tekerlek olayı en yakın kaydırma alanına aktarılır."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractScrollArea, QAbstractSlider, QAbstractSpinBox, QApplication, QComboBox, QScrollBar

_GUARDED = (QComboBox, QAbstractSpinBox, QAbstractSlider)


class NoWheel(QObject):
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Wheel and isinstance(obj, _GUARDED) and not isinstance(obj, QScrollBar):
            w = obj.parentWidget()
            while w is not None and not isinstance(w, QAbstractScrollArea):
                w = w.parentWidget()
            if w is not None:
                bar = w.horizontalScrollBar() if ev.angleDelta().x() and not ev.angleDelta().y() else w.verticalScrollBar()
                QApplication.sendEvent(bar, ev)
            return True
        return False


def install(app) -> NoWheel:
    f = NoWheel(app)
    app.installEventFilter(f)
    return f


def guard_focus(root):
    """Odak yalnızca tıklama/klavye ile alınsın (varsayılan WheelFocus yerine)."""
    for cls in _GUARDED:
        for w in root.findChildren(cls):
            if not isinstance(w, QScrollBar):
                w.setFocusPolicy(Qt.StrongFocus)
