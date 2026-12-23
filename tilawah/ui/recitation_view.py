"""UI-2: the recitation screen."""

from __future__ import annotations

from typing import Optional, Sequence

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ..models import Mistake, MistakeKind, StateName, Word
from .verse_view import VerseView

MISTAKE_TEXT = {
    MistakeKind.WRONG: ("Mistake: wrong word in this verse.", "Recite the highlighted verse again."),
    MistakeKind.MISSING: ("Mistake: a word was skipped in this verse.", "Recite the highlighted verse again."),
    MistakeKind.EXTRA: ("Mistake: an extra word was heard in this verse.", "Recite the highlighted verse again."),
    MistakeKind.ORDER: ("Mistake: words are out of order in this verse.", "Recite the highlighted verse again."),
}
COMPLETED_TEXT = ("Completed", "Well done. You have recited all the selected verses.")

# (accent, border, background, title color) of the banner per kind
GOOD = ("#145A40", "#C8E6D4", "#EDF7F1", "#124A35")
BAD = ("#C62828", "#F2B8B5", "#FDF0F0", "#A61B1B")
WAIT = ("#B7791F", "#EED9A4", "#FFF8E6", "#7F5210")
DONE = ("#1E4E8C", "#BFD6F6", "#ECF4FF", "#163B6B")


class RecitationView(QWidget):
    stop_clicked = pyqtSignal()
    back_clicked = pyqtSignal()
    check_clicked = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._last_mistake: Optional[Mistake] = None
        self._total_words = 0
        self._confirmed_count = 0

        # Header bar: surah title + live session progress
        self._surah_en = QLabel("")
        self._surah_en.setObjectName("surahHeading")
        self._surah_ar = QLabel("")
        self._surah_ar.setObjectName("surahArabicHeading")
        self._progress_lbl = QLabel("")
        self._progress_lbl.setObjectName("progressLabel")
        self._progress_bar = QProgressBar()
        self._progress_bar.setObjectName("sessionBar")
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedSize(160, 7)

        prog_col = QVBoxLayout()
        prog_col.setSpacing(4)
        prog_col.addWidget(self._progress_lbl, 0, Qt.AlignmentFlag.AlignRight)
        prog_col.addWidget(self._progress_bar, 0, Qt.AlignmentFlag.AlignRight)

        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(self._surah_en)
        header.addWidget(self._surah_ar)
        header.addStretch(1)
        header.addLayout(prog_col)

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setTextFormat(Qt.TextFormat.RichText)
        self.banner.setAccessibleName("Status")

        self.verse_view = VerseView()
        self.scroll = QScrollArea()
        self.scroll.setObjectName("mushafScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.verse_view)

        # Bottom control dock
        mic_label = QLabel("Mic")
        mic_label.setObjectName("fieldLabel")
        self.mic = QProgressBar()
        self.mic.setObjectName("micBar")
        self.mic.setRange(0, 100)
        self.mic.setTextVisible(False)
        self.mic.setFixedHeight(10)
        self.mic.setAccessibleName("Microphone level")

        self.check_btn = QPushButton("Check Verse (Space)")
        self.check_btn.setObjectName("primaryBtn")
        self.check_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("dangerBtn")
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn = QPushButton("Back")
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        dock = QFrame()
        dock.setObjectName("dock")
        dock_row = QHBoxLayout(dock)
        dock_row.setContentsMargins(16, 12, 16, 12)
        dock_row.setSpacing(12)
        dock_row.addWidget(mic_label)
        dock_row.addWidget(self.mic, 1)
        dock_row.addSpacing(8)
        dock_row.addWidget(self.check_btn)
        dock_row.addWidget(self.stop_btn)
        dock_row.addWidget(self.back_btn)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        root.addLayout(header)
        root.addWidget(self.banner)
        root.addWidget(self.scroll, 1)
        root.addWidget(dock)

        self.check_btn.clicked.connect(self.check_clicked)
        self.stop_btn.clicked.connect(self.stop_clicked)
        self.back_btn.clicked.connect(self.back_clicked)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, activated=self.check_clicked.emit)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.stop_clicked.emit)
        QShortcut(QKeySequence(Qt.Key.Key_Backspace), self, activated=self.back_clicked.emit)
        self.verse_view.current_rect_changed.connect(self._scroll_to)
        self.reset()

    # ------------------------------------------------------------- appearance
    def _set_banner(self, title: str, detail: str, colors) -> None:
        accent, border, bg, title_fg = colors
        self.banner.setStyleSheet(
            f"QLabel {{ border: 1.5px solid {border}; "
            f"background: {bg}; border-radius: 11px; padding: 11px 16px; color: #1A1F1C; }}"
        )
        detail_html = f"<div style='font-size:12px; color:#4A524D; margin-top:3px;'>{detail}</div>" if detail else ""
        self.banner.setText(
            f"<div style='font-size:15px; color:{title_fg};'><b><span style='color:{accent};'>●</span>&nbsp;&nbsp;{title}</b></div>{detail_html}"
        )

    def _scroll_to(self, rect) -> None:
        self.scroll.ensureVisible(int(rect.center().x()), int(rect.center().y()), 40, 80)

    def _update_progress(self) -> None:
        if self._total_words <= 0:
            self._progress_lbl.setText("")
            self._progress_bar.setValue(0)
            return
        pct = int(round(100 * self._confirmed_count / self._total_words))
        self._progress_lbl.setText(f"{self._confirmed_count} / {self._total_words} words")
        self._progress_bar.setValue(min(100, pct))

    # ------------------------------------------------------------------- API
    def set_session_title(self, name_en: str, name_ar: str, from_verse: int, to_verse: int) -> None:
        self._surah_en.setText(f"{name_en}  ({from_verse}–{to_verse})")
        self._surah_ar.setText(name_ar)

    def reset(self) -> None:
        self._last_mistake = None
        self._total_words = 0
        self._confirmed_count = 0
        self._update_progress()
        self.verse_view.clear()
        self.mic.setValue(0)
        self._set_banner("Loading...", "Preparing the verses and the microphone", WAIT)

    def show_words(self, words: Sequence[Word]) -> None:
        self._total_words = len(words)
        self._confirmed_count = 0
        self._update_progress()
        self.verse_view.set_words(words)

    def on_word_confirmed(self, idx: int) -> None:
        self.verse_view.mark_correct(idx)
        self._confirmed_count = min(self._total_words, self._confirmed_count + 1)
        self._update_progress()

    def on_mistake(self, mistake: Mistake) -> None:
        self._last_mistake = mistake
        title, detail = MISTAKE_TEXT[mistake.kind]
        indices = mistake.bad_indices if mistake.bad_indices else (mistake.e_idx,)
        self.verse_view.mark_errors(indices)
        self._set_banner(title, detail, BAD)

    def on_cleared(self) -> None:
        self._last_mistake = None
        self.verse_view.clear_all_errors()

    def set_level(self, level: float) -> None:
        self.mic.setValue(int(max(0.0, min(1.0, level)) * 100))

    def on_state(self, state: StateName, info: str = "") -> None:
        if info == "checking":
            self._set_banner("Checking verse...", "Evaluating your recitation", WAIT)
            return
        if state == StateName.LISTENING:
            self._set_banner("Listening", "Recite the highlighted verse, then pause briefly (or press Space)", GOOD)
        elif state == StateName.LOADING:
            self._set_banner("Loading...", "Preparing the verses and the microphone", WAIT)
        elif state == StateName.PAUSED:
            self._set_banner("Paused", info or "Microphone disconnected. Reconnect it to continue.", WAIT)
        elif state == StateName.COMPLETED:
            self._set_banner(*COMPLETED_TEXT, DONE)
            self.mic.setValue(0)
        elif state == StateName.LOCKED and self._last_mistake is not None:
            title, detail = MISTAKE_TEXT[self._last_mistake.kind]
            self._set_banner(title, detail, BAD)
