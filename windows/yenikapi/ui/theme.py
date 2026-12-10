TEAL = "#2DD4BF"
INDIGO = "#6366F1"
ROSE = "#F43F5E"
AMBER = "#F59E0B"

PALETTES = {
    "dark": dict(bg="#0B1220", card="#111A2E", card2="#16213A", line="#1F2A44", text="#E5E7EB", sub="#94A3B8", side="#0F182A"),
    "light": dict(bg="#F6F7FB", card="#FFFFFF", card2="#EFF2F8", line="#E2E8F0", text="#0F172A", sub="#64748B", side="#FFFFFF"),
}


def qss(name: str, base: float = 9.0) -> str:
    """base: sistem yazı boyutu (pt). Tüm boyutlar buna göre ölçeklenir; Windows 'metni büyüt' ayarına uyar."""
    p = PALETTES.get(name, PALETTES["dark"])
    b = max(base, 8.0) * 10 / 9  # Windows varsayılanı 9pt -> 10pt
    def pt(k):
        return f"{b * k:.1f}pt"
    return f"""
* {{ font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; font-size: {pt(1)}; color: {p['text']}; }}
QMainWindow, QWidget#root {{ background: {p['bg']}; }}
QWidget#side {{ background: {p['side']}; border-right: 1px solid {p['line']}; }}
QPushButton#nav {{ text-align: left; padding: 10px 14px; border: none; border-radius: 10px; background: transparent; color: {p['sub']}; font-size: {pt(1.05)}; }}
QPushButton#nav:hover {{ background: {p['card2']}; }}
QPushButton#nav:checked {{ background: {p['card2']}; color: {TEAL}; }}
QFrame#card {{ background: {p['card']}; border: 1px solid {p['line']}; border-radius: 16px; }}
QLabel#h1 {{ font-size: {pt(1.8)}; font-weight: 700; }}
QLabel#h2 {{ font-size: {pt(1.2)}; font-weight: 600; }}
QLabel#sub {{ color: {p['sub']}; }}
QLabel#big {{ font-size: {pt(2.0)}; font-weight: 700; }}
QPushButton {{ background: {p['card2']}; border: 1px solid {p['line']}; border-radius: 10px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {TEAL}; }}
QPushButton:disabled {{ color: {p['sub']}; }}
QPushButton#primary {{ background: {TEAL}; color: #042F2E; border: none; font-weight: 600; }}
QPushButton#chip {{ border-radius: 14px; padding: 5px 14px; }}
QPushButton#chip:checked {{ background: {TEAL}; color: #042F2E; border-color: {TEAL}; }}
QLineEdit, QPlainTextEdit, QComboBox {{ background: {p['card2']}; border: 1px solid {p['line']}; border-radius: 8px; padding: 6px 8px; selection-background-color: {INDIGO}; }}
QComboBox QAbstractItemView {{ background: {p['card']}; border: 1px solid {p['line']}; selection-background-color: {p['card2']}; }}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 34px; height: 18px; border-radius: 9px; background: {p['line']}; border: 2px solid {p['sub']}; }}
QCheckBox::indicator:checked {{ border-color: {TEAL}; }}
QCheckBox::indicator:checked {{ background: {TEAL}; }}
QTableWidget, QListWidget {{ background: {p['card']}; border: 1px solid {p['line']}; border-radius: 12px; gridline-color: transparent; alternate-background-color: {p['card2']}; }}
QHeaderView::section {{ background: {p['card']}; color: {p['sub']}; border: none; padding: 6px; font-weight: 600; }}
QTableWidget::item {{ padding: 4px; border: none; }}
QTableWidget::item:selected, QListWidget::item:selected {{ background: {p['card2']}; color: {p['text']}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {p['line']}; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {p['line']}; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollArea > QWidget > QScrollBar {{ background: transparent; }}
QProgressBar {{ background: {p['card2']}; border: none; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {TEAL}; border-radius: 4px; }}
QToolTip {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['line']}; }}
QMenu {{ background: {p['card']}; border: 1px solid {p['line']}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p['card2']}; }}
"""
