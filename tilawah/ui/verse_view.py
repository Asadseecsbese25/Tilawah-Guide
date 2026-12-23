"""Draws the verse words right to left, each in its own box (SDS 5.1)."""

from __future__ import annotations

from enum import Enum
from typing import List, Optional, Sequence

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from ..models import WAQF_STOPS, Word, segment_span

ARABIC_FONT_FAMILIES = [
    "Amiri Quran", "KFGQPC Uthmanic Script HAFS", "Scheherazade New", "Traditional Arabic",
    "Noto Naskh Arabic", "Segoe UI", "Arial", "DejaVu Sans",
]
GREEN = QColor("#156B45")       # contrast on mint fill: > 6 : 1
GREEN_BG = QColor("#ECF7F0")
GREEN_BORDER = QColor("#248A5A")
RED = QColor("#C62828")         # contrast on rose fill: > 5.3 : 1
RED_BG = QColor("#FDF0F0")
NEXT_INK = QColor("#14281E")
NEXT_BG = QColor("#FFF9EB")
NEXT_BORDER = QColor("#145A40")
GREY = QColor("#6E6A61")        # upcoming muted charcoal
GOLD = QColor("#9A742C")        # verse markers and waqf ط
GOLD_BG = QColor("#FBF5E6")
GOLD_RING = QColor("#C8A96B")
LIGHT = QColor("#E8E2D5")
PAPER = QColor("#FFFDF8")


class WordStyle(Enum):
    UPCOMING = "upcoming"
    NEXT = "next"
    CORRECT = "correct"
    ERROR = "error"


def arabic_digits(n: int) -> str:
    return str(n).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))


class VerseView(QWidget):
    current_rect_changed = pyqtSignal(QRectF)

    PAD_X, PAD_Y, GAP_X, GAP_Y, MARGIN = 14, 8, 10, 14, 22

    def __init__(self, parent: Optional[QWidget] = None, point_size: int = 26):
        super().__init__(parent)
        self._font = QFont()
        self._font.setFamilies(ARABIC_FONT_FAMILIES)
        self._font.setPointSize(point_size)
        self._bold = QFont(self._font)
        self._bold.setBold(True)
        self._waqf_font = QFont(self._font)
        self._waqf_font.setPointSize(max(12, round(point_size * 0.65)))
        self._waqf_font.setBold(True)
        self._mark_font = QFont(self._font)
        self._mark_font.setPointSize(max(13, round(point_size * 0.62)))
        self._mark_font.setBold(True)
        self._words: List[Word] = []
        self._styles: List[WordStyle] = []
        self._items: List[tuple] = []  # ("word", idx, text) or ("mark", None, text)
        self._rects: List[QRectF] = []
        self._word_rect = {}
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setAccessibleName("Verse text")

    # ------------------------------------------------------------------ data
    def set_words(self, words: Sequence[Word]) -> None:
        self._words = list(words)
        self._styles = [WordStyle.UPCOMING] * len(self._words)
        if self._words:
            self._highlight_verse_of(0)
        self._build_items()
        self._relayout()
        self.update()

    def _highlight_verse_of(self, idx: int) -> None:
        span = segment_span(self._words, idx)
        if span is None:
            return
        start, end = span
        for i in range(start, end):
            if self._styles[i] == WordStyle.UPCOMING:
                self._styles[i] = WordStyle.NEXT

    def clear(self) -> None:
        self.set_words([])

    def style_of(self, idx: int) -> WordStyle:
        return self._styles[idx]

    def set_style(self, idx: int, style: WordStyle) -> None:
        if 0 <= idx < len(self._styles) and self._styles[idx] != style:
            self._styles[idx] = style
            self.update()

    def mark_correct(self, idx: int) -> None:
        self.set_style(idx, WordStyle.CORRECT)
        nxt = idx + 1
        if nxt < len(self._styles) and self._styles[nxt] == WordStyle.UPCOMING:
            self._highlight_verse_of(nxt)
            self.update()
            self._announce(nxt)

    def mark_error(self, idx: int) -> None:
        self.mark_errors([idx])

    def mark_errors(self, indices: Sequence[int]) -> None:
        self.clear_all_errors()
        first = None
        for idx in indices:
            if 0 <= idx < len(self._styles):
                self._styles[idx] = WordStyle.ERROR
                if first is None:
                    first = idx
        self.update()
        if first is not None:
            self._announce(first)

    def clear_error(self, idx: int) -> None:
        if 0 <= idx < len(self._styles) and self._styles[idx] == WordStyle.ERROR:
            self.set_style(idx, WordStyle.NEXT)

    def clear_all_errors(self) -> None:
        changed = False
        for i, s in enumerate(self._styles):
            if s == WordStyle.ERROR:
                self._styles[i] = WordStyle.NEXT
                changed = True
        if changed:
            self.update()

    def error_index(self) -> Optional[int]:
        for i, s in enumerate(self._styles):
            if s == WordStyle.ERROR:
                return i
        return None

    def word_rect(self, idx: int) -> Optional[QRectF]:
        return self._word_rect.get(idx)

    def _announce(self, idx: int) -> None:
        r = self._word_rect.get(idx)
        if r is not None:
            self.current_rect_changed.emit(r)

    # ---------------------------------------------------------------- layout
    def _marker_text(self, verse_no: int) -> str:
        return arabic_digits(verse_no)

    def _build_items(self) -> None:
        self._items = []
        for i, w in enumerate(self._words):
            self._items.append(("word", i, w.text))
            waqf = WAQF_STOPS.get((w.surah_id, w.verse_no, w.word_no))
            last_in_verse = i + 1 == len(self._words) or self._words[i + 1].verse_no != w.verse_no
            if waqf and not last_in_verse:
                self._items.append(("waqf", None, waqf))
            if last_in_verse:
                self._items.append(("mark", None, self._marker_text(w.verse_no)))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self) -> None:
        fm = QFontMetricsF(self._font)
        fmb = QFontMetricsF(self._bold)
        fmw = QFontMetricsF(self._waqf_font)
        fmm = QFontMetricsF(self._mark_font)
        line_h = fm.height() + 2 * self.PAD_Y
        right = self.width() - self.MARGIN
        x, y = right, float(self.MARGIN)
        self._rects = []
        self._word_rect = {}
        for kind, idx, text in self._items:
            width = max(fm.horizontalAdvance(text), fmb.horizontalAdvance(text)) + 2 * self.PAD_X
            if kind == "mark":
                width = max(38.0, fmm.horizontalAdvance(text) + 20.0)
            elif kind == "waqf":
                width = fmw.horizontalAdvance(text) + self.PAD_X
            if x - width < self.MARGIN and x < right:
                x = right
                y += line_h + self.GAP_Y
            rect = QRectF(x - width, y, width, line_h)
            self._rects.append(rect)
            if kind == "word":
                self._word_rect[idx] = rect
            x -= width + self.GAP_X
        total = y + line_h + self.MARGIN
        if int(total) != self.minimumHeight():
            self.setMinimumHeight(int(total))

    def sizeHint(self):  # noqa: N802
        from PyQt6.QtCore import QSize

        return QSize(600, max(120, self.minimumHeight()))

    # ----------------------------------------------------------------- paint
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.fillRect(self.rect(), PAPER)
        for (kind, idx, text), rect in zip(self._items, self._rects):
            if kind == "mark":
                d = min(rect.width(), rect.height()) - 10.0
                d = max(32.0, min(d, 40.0))
                cx, cy = rect.center().x(), rect.center().y()
                medallion = QRectF(cx - d / 2, cy - d / 2, d, d)
                p.setBrush(GOLD_BG)
                p.setPen(QPen(GOLD_RING, 1.8))
                p.drawEllipse(medallion)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(GOLD_RING, 0.9))
                p.drawEllipse(medallion.adjusted(3.0, 3.0, -3.0, -3.0))
                p.setFont(self._mark_font)
                p.setPen(GOLD)
                p.drawText(medallion, int(Qt.AlignmentFlag.AlignCenter), text)
                continue
            if kind == "waqf":
                p.setFont(self._waqf_font)
                p.setPen(GOLD)
                p.drawText(rect, int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop), text)
                continue
            style = self._styles[idx]
            font, border, color, bg, width = self._font, LIGHT, GREY, None, 1.0
            if style == WordStyle.CORRECT:
                border, color, bg, width = GREEN_BORDER, GREEN, GREEN_BG, 1.4
            elif style == WordStyle.NEXT:
                font, border, color, bg, width = self._bold, NEXT_BORDER, NEXT_INK, NEXT_BG, 2.2
            elif style == WordStyle.ERROR:
                font, border, color, bg, width = self._bold, RED, RED, RED_BG, 2.4
            p.setFont(font)
            p.setPen(QPen(border, width))
            p.setBrush(bg if bg is not None else Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 10, 10)
            p.setPen(color)
            p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
            if style == WordStyle.ERROR:  # underline: colour is never the only cue (NFR-3.4)
                fm = QFontMetricsF(font)
                tw = fm.horizontalAdvance(text)
                y = rect.bottom() - self.PAD_Y + 2
                cx = rect.center().x()
                p.setPen(QPen(RED, 2.5))
                p.drawLine(int(cx - tw / 2), int(y), int(cx + tw / 2), int(y))
        p.end()
