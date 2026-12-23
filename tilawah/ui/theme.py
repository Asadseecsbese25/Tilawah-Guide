"""Shared Mushaf-inspired light theme (warm parchment, deep emerald, antique gold)."""

from __future__ import annotations

from PyQt6.QtGui import QColor, QPalette

# Palette constants shared between QSS and custom QPainter widgets
BG_WINDOW = "#F6F4EE"
BG_CARD = "#FFFDF8"
BORDER_SUBTLE = "#E4DDD0"
BORDER_STRONG = "#D1C8B8"
TEXT_PRIMARY = "#1A1F1C"
TEXT_MUTED = "#5F6661"
EMERALD = "#145A40"
EMERALD_HOVER = "#1A6E4F"
EMERALD_PRESSED = "#0F4631"
EMERALD_SOFT = "#ECF7F0"
GOLD = "#9A742C"
CRIMSON = "#C62828"

APP_STYLESHEET = f"""
QMainWindow, QWidget {{
    background-color: {BG_WINDOW};
    color: {TEXT_PRIMARY};
    font-family: "Segoe UI";
    font-size: 13px;
}}

QFrame#card, QFrame#dock {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 14px;
}}

QLabel {{
    background: transparent;
}}

QLabel#arabicSubtitle {{
    color: {GOLD};
    font-size: 22px;
    font-weight: 600;
}}

QLabel#heroTitle {{
    color: {TEXT_PRIMARY};
    font-size: 28px;
    font-weight: 700;
}}

QLabel#heroHint {{
    color: {TEXT_MUTED};
    font-size: 13px;
}}

QLabel#fieldLabel {{
    color: {TEXT_MUTED};
    font-size: 12px;
    font-weight: 600;
}}

QLabel#rangeBadge {{
    background-color: {EMERALD_SOFT};
    color: {EMERALD};
    border: 1px solid #C8E6D4;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel#surahHeading {{
    color: {TEXT_PRIMARY};
    font-size: 18px;
    font-weight: 700;
}}

QLabel#surahArabicHeading {{
    color: {GOLD};
    font-size: 22px;
    font-weight: 600;
}}

QLabel#progressLabel {{
    color: {TEXT_MUTED};
    font-size: 12px;
    font-weight: 600;
}}

QLabel#statusPill {{
    color: {TEXT_MUTED};
    font-size: 12px;
    font-weight: 500;
}}

QLabel#privacyBadge {{
    color: {TEXT_MUTED};
    font-size: 11px;
}}

QLabel#errorBanner {{
    background-color: #FDF0F0;
    color: #B71C1C;
    border: 1.5px solid #E8A5A5;
    border-radius: 9px;
    padding: 9px 13px;
    font-weight: 600;
}}

QComboBox {{
    background-color: #FFFFFF;
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 10px;
    padding: 4px 52px 4px 14px;
    min-height: 34px;
    font-size: 14px;
    font-weight: 600;
}}

QComboBox:hover {{
    border-color: {EMERALD};
}}

QComboBox:focus, QComboBox:on {{
    border: 2px solid {EMERALD};
    padding: 3px 51px 3px 13px;
}}

QComboBox::drop-down {{
    border: none;
    width: 44px;
}}

QComboBox::down-arrow {{
    image: none;
    width: 0px;
    height: 0px;
}}

QComboBoxPrivateContainer {{
    background: transparent;
    border: none;
}}

QComboBox QAbstractItemView {{
    background-color: #FFFFFF;
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 12px;
    padding: 6px;
    outline: 0;
    font-size: 14px;
}}

QComboBox QAbstractItemView::item {{
    min-height: 38px;
    padding: 2px 12px;
    border-radius: 8px;
    margin: 1px 0px;
}}

QComboBox QAbstractItemView::item:hover {{
    background-color: {EMERALD_SOFT};
    color: {EMERALD};
}}

QComboBox QAbstractItemView::item:selected {{
    background-color: {EMERALD};
    color: #FFFFFF;
}}

QFrame#stepperBox {{
    background-color: #FFFFFF;
    border: 1px solid {BORDER_STRONG};
    border-radius: 10px;
}}

QFrame#stepperBox:hover {{
    border-color: {EMERALD};
}}

QSpinBox#stepperInput {{
    background: transparent;
    border: none;
    color: {TEXT_PRIMARY};
    font-size: 17px;
    font-weight: 700;
    padding: 0px;
    min-height: 32px;
}}

QPushButton#stepperBtn {{
    background-color: {EMERALD};
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    font-size: 18px;
    font-weight: 700;
    padding: 0px;
    min-height: 0px;
}}

QPushButton#stepperBtn:hover {{
    background-color: {EMERALD_HOVER};
}}

QPushButton#stepperBtn:pressed {{
    background-color: {EMERALD_PRESSED};
}}

QPushButton#stepperBtn:disabled {{
    background-color: #C9DBD2;
    color: #F4F8F6;
}}

QPushButton {{
    background-color: #FFFFFF;
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 9px;
    padding: 8px 18px;
    font-size: 13px;
    font-weight: 600;
    min-height: 22px;
}}

QPushButton:hover {{
    background-color: #F3EFE6;
    border-color: #B8AE9B;
}}

QPushButton:pressed {{
    background-color: #EAE4D7;
}}

QPushButton:disabled {{
    background-color: #EFECE4;
    color: #9A968E;
    border-color: #E2DDD2;
}}

QPushButton#primaryBtn {{
    background-color: {EMERALD};
    color: #FFFFFF;
    border: 1px solid {EMERALD};
}}

QPushButton#primaryBtn:hover {{
    background-color: {EMERALD_HOVER};
    border-color: {EMERALD_HOVER};
}}

QPushButton#primaryBtn:pressed {{
    background-color: {EMERALD_PRESSED};
}}

QPushButton#primaryBtn:disabled {{
    background-color: #A7BFB5;
    border-color: #A7BFB5;
    color: #F5F7F6;
}}

QPushButton#secondaryBtn {{
    background-color: {EMERALD_SOFT};
    color: {EMERALD};
    border: 1px solid #B7DEC8;
}}

QPushButton#secondaryBtn:hover {{
    background-color: #DDF1E5;
    border-color: {EMERALD};
}}

QPushButton#dangerBtn {{
    background-color: #FFFFFF;
    color: #B71C1C;
    border: 1px solid #EBC4C4;
}}

QPushButton#dangerBtn:hover {{
    background-color: #FDF0F0;
    border-color: {CRIMSON};
}}

QScrollArea#mushafScroll {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 14px;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 6px 2px;
}}

QScrollBar::handle:vertical {{
    background: #D5CEBF;
    border-radius: 5px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: #B9B09E;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QProgressBar#micBar {{
    background-color: #ECE7DC;
    border: none;
    border-radius: 5px;
}}

QProgressBar#micBar::chunk {{
    background-color: #1E7E4E;
    border-radius: 5px;
}}

QProgressBar#sessionBar {{
    background-color: #EAE4D8;
    border: none;
    border-radius: 4px;
}}

QProgressBar#sessionBar::chunk {{
    background-color: {EMERALD};
    border-radius: 4px;
}}
"""


def apply_theme(app) -> None:
    """Apply the Fusion base + warm parchment & emerald theme to a QApplication."""
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(BG_WINDOW))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.Text, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Button, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(EMERALD))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(TEXT_MUTED))
    app.setPalette(pal)
    app.setStyleSheet(APP_STYLESHEET)
