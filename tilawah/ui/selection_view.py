"""UI-1: the selection screen."""

from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import (
    QAbstractSpinBox, QComboBox, QFrame, QHBoxLayout, QLabel, QListView, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from ..models import SessionRequest, Surah
from .theme import EMERALD, EMERALD_HOVER, EMERALD_PRESSED

STEP_BTN = 36  # square size (px) of the emerald stepper / dropdown buttons


class SurahComboBox(QComboBox):
    """Drop-down with an emerald chevron button (matching the Start button) and a rounded popup list."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        view = QListView()
        view.setUniformItemSizes(True)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setView(view)
        self.setMaxVisibleItems(8)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # a frameless, translucent popup so the list's rounded corners show cleanly
        popup = view.window()
        popup.setWindowFlags(
            Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
        )
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._open = False

    def showPopup(self) -> None:  # noqa: N802
        self._open = True
        self.update()
        super().showPopup()

    def hidePopup(self) -> None:  # noqa: N802
        self._open = False
        self.update()
        super().hidePopup()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = float(min(STEP_BTN, self.height() - 8))
        btn = QRectF(self.width() - 5 - size, (self.height() - size) / 2.0, size, size)
        if self._open:
            color = QColor(EMERALD_PRESSED)
        elif self.underMouse():
            color = QColor(EMERALD_HOVER)
        else:
            color = QColor(EMERALD)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color if self.isEnabled() else QColor("#C9DBD2"))
        p.drawRoundedRect(btn, 8, 8)
        c = btn.center()
        dy = 2.6 if not self._open else -2.6  # chevron points down, flips up while open
        pen = QPen(QColor("#FFFFFF"), 2.3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline([QPointF(c.x() - 5.5, c.y() - dy), QPointF(c.x(), c.y() + dy), QPointF(c.x() + 5.5, c.y() - dy)])
        p.end()


class SelectionView(QWidget):
    start_requested = pyqtSignal(object)  # SessionRequest
    resume_requested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._surahs: List[Surah] = []
        self._engine_ready = False
        self._blocked = False  # set when the reference file failed its check

        arabic = QLabel("دليل التلاوة")
        arabic.setObjectName("arabicSubtitle")
        arabic.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Tilawah Guide")
        title.setObjectName("heroTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        hint = QLabel("Choose a surah and verse range, recite each verse aloud, and pause briefly to check.")
        hint.setObjectName("heroHint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)

        surah_lbl = QLabel("Surah")
        surah_lbl.setObjectName("fieldLabel")
        self.surah_box = SurahComboBox()
        self.surah_box.setAccessibleName("Surah")
        self.surah_box.setMinimumHeight(46)

        range_header = QHBoxLayout()
        range_lbl = QLabel("Verse Range")
        range_lbl.setObjectName("fieldLabel")
        self._range_badge = QLabel("")
        self._range_badge.setObjectName("rangeBadge")
        range_header.addWidget(range_lbl)
        range_header.addStretch(1)
        range_header.addWidget(self._range_badge)

        from_lbl = QLabel("From")
        from_lbl.setObjectName("fieldLabel")
        self.from_verse = QSpinBox()
        self.from_verse.setAccessibleName("From verse")
        from_box, self.from_dec, self.from_inc = self._make_stepper(self.from_verse, "from")

        to_lbl = QLabel("To")
        to_lbl.setObjectName("fieldLabel")
        self.to_verse = QSpinBox()
        self.to_verse.setAccessibleName("To verse")
        to_box, self.to_dec, self.to_inc = self._make_stepper(self.to_verse, "to")

        from_col = QVBoxLayout()
        from_col.setSpacing(5)
        from_col.addWidget(from_lbl)
        from_col.addWidget(from_box)

        to_col = QVBoxLayout()
        to_col.setSpacing(5)
        to_col.addWidget(to_lbl)
        to_col.addWidget(to_box)

        range_row = QHBoxLayout()
        range_row.setSpacing(14)
        range_row.addLayout(from_col, 1)
        range_row.addLayout(to_col, 1)

        self.start_btn = QPushButton("Start")
        self.start_btn.setObjectName("primaryBtn")
        self.start_btn.setDefault(True)
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.setMinimumHeight(44)

        self.resume_btn = QPushButton("Resume")
        self.resume_btn.setObjectName("secondaryBtn")
        self.resume_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.resume_btn.setMinimumHeight(44)
        self.resume_btn.setVisible(False)

        self.error = QLabel("")
        self.error.setObjectName("errorBanner")
        self.error.setWordWrap(True)
        self.error.setVisible(False)

        self._status_dot = QLabel("●")
        self._status_dot.setStyleSheet("color: #B7791F; font-size: 11px;")
        self.status = QLabel("")
        self.status.setObjectName("statusPill")
        self.status.setWordWrap(True)
        privacy = QLabel("100% Offline  •  No audio saved")
        privacy.setObjectName("privacyBadge")

        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        buttons.addWidget(self.start_btn, 1)
        buttons.addWidget(self.resume_btn, 1)

        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        status_row.addWidget(self._status_dot)
        status_row.addWidget(self.status)
        status_row.addStretch(1)
        status_row.addWidget(privacy)

        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(540)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(30, 26, 30, 24)
        card_layout.setSpacing(14)
        card_layout.addWidget(surah_lbl)
        card_layout.addWidget(self.surah_box)
        card_layout.addSpacing(4)
        card_layout.addLayout(range_header)
        card_layout.addLayout(range_row)
        card_layout.addSpacing(8)
        card_layout.addLayout(buttons)
        card_layout.addWidget(self.error)
        card_layout.addSpacing(4)
        card_layout.addLayout(status_row)

        center_col = QVBoxLayout()
        center_col.setSpacing(8)
        center_col.addStretch(1)
        center_col.addWidget(arabic)
        center_col.addWidget(title)
        center_col.addWidget(hint)
        center_col.addSpacing(18)
        center_col.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        center_col.addStretch(2)

        root = QHBoxLayout(self)
        root.setContentsMargins(32, 24, 32, 24)
        root.addStretch(1)
        root.addLayout(center_col)
        root.addStretch(1)

        self.surah_box.currentIndexChanged.connect(self._surah_changed)
        self.from_verse.valueChanged.connect(self._from_changed)
        self.to_verse.valueChanged.connect(self._update_range_badge)
        self.start_btn.clicked.connect(self._start)
        self.resume_btn.clicked.connect(self.resume_requested)
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            QShortcut(QKeySequence(key), self, activated=self._start)
        self._update_start_enabled()

    # ------------------------------------------------------------------- data
    def populate(self, surahs: List[Surah]) -> None:
        self._surahs = list(surahs)
        self.surah_box.blockSignals(True)
        self.surah_box.clear()
        for s in self._surahs:
            noun = "verse" if s.verse_count == 1 else "verses"
            self.surah_box.addItem(
                f"{s.surah_id}. {s.name_en}  ({s.name_ar})   ·   {s.verse_count} {noun}", s.surah_id
            )
        self.surah_box.blockSignals(False)
        self._surah_changed()

    def current_surah(self) -> Optional[Surah]:
        i = self.surah_box.currentIndex()
        return self._surahs[i] if 0 <= i < len(self._surahs) else None

    def _surah_changed(self) -> None:
        s = self.current_surah()
        if s is None:
            return
        for box in (self.from_verse, self.to_verse):
            box.blockSignals(True)
            box.setRange(1, s.verse_count)
        self.from_verse.setValue(1)
        self.to_verse.setValue(s.verse_count)
        self.from_verse.blockSignals(False)
        self.to_verse.blockSignals(False)
        self.to_verse.setMinimum(1)
        self._update_range_badge()
        self._update_start_enabled()

    def _from_changed(self, value: int) -> None:
        self.to_verse.setMinimum(value)
        self._update_range_badge()

    @staticmethod
    def _make_stepper(spin: QSpinBox, label: str):
        """A verse field flanked by emerald − / + buttons (same green as Start)."""
        spin.setObjectName("stepperInput")
        spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        spin.setAlignment(Qt.AlignmentFlag.AlignCenter)

        def button(text: str, name: str, slot) -> QPushButton:
            b = QPushButton(text)
            b.setObjectName("stepperBtn")
            b.setAccessibleName(name)
            b.setFixedSize(STEP_BTN, STEP_BTN)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # keep Enter = Start; the field itself takes the keyboard
            b.setAutoRepeat(True)  # hold to step quickly through Ar-Rahman's 78 verses
            b.setAutoRepeatDelay(350)
            b.setAutoRepeatInterval(70)
            b.clicked.connect(slot)
            return b

        dec = button("\u2212", f"Previous {label} verse", spin.stepDown)
        inc = button("+", f"Next {label} verse", spin.stepUp)
        frame = QFrame()
        frame.setObjectName("stepperBox")
        row = QHBoxLayout(frame)
        row.setContentsMargins(5, 5, 5, 5)
        row.setSpacing(6)
        row.addWidget(dec)
        row.addWidget(spin, 1)
        row.addWidget(inc)
        return frame, dec, inc

    def _update_range_badge(self) -> None:
        count = max(0, self.to_verse.value() - self.from_verse.value() + 1)
        self._range_badge.setText(f"{count} {'verse' if count == 1 else 'verses'}")
        for spin, dec, inc in ((self.from_verse, self.from_dec, self.from_inc),
                               (self.to_verse, self.to_dec, self.to_inc)):
            dec.setEnabled(spin.value() > spin.minimum())
            inc.setEnabled(spin.value() < spin.maximum())

    def read_choice(self) -> Optional[SessionRequest]:
        s = self.current_surah()
        if s is None:
            return None
        return SessionRequest(s.surah_id, self.from_verse.value(), self.to_verse.value())

    # ----------------------------------------------------------------- status
    def set_engine_status(self, text: str, ready: bool) -> None:
        self._engine_ready = ready
        self.status.setText(text)
        dot_color = "#1E7E4E" if ready else ("#C62828" if "missing" in text.lower() else "#B7791F")
        self._status_dot.setStyleSheet(f"color: {dot_color}; font-size: 11px;")
        self._update_start_enabled()

    def set_blocked(self, blocked: bool) -> None:
        self._blocked = blocked
        self._update_start_enabled()

    def set_resume(self, label: Optional[str]) -> None:
        self.resume_btn.setVisible(label is not None)
        if label:
            self.resume_btn.setText(f"Resume: {label}")
        self._update_start_enabled()

    def show_error(self, message: str) -> None:
        self.error.setText(message)
        self.error.setVisible(bool(message))

    def _update_start_enabled(self) -> None:
        ok = self._engine_ready and not self._blocked and self.current_surah() is not None
        self.start_btn.setEnabled(ok)
        self.resume_btn.setEnabled(ok)

    def _start(self) -> None:
        if not self.start_btn.isEnabled() or not self.isVisible():
            return
        req = self.read_choice()
        if req is not None:
            self.show_error("")
            self.start_requested.emit(req)
