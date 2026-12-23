"""Plain data classes and enumerations shared by all packages (SDS 4.1)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple


class StateName(str, Enum):
    IDLE = "IDLE"
    LOADING = "LOADING"
    LISTENING = "LISTENING"
    LOCKED = "LOCKED"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"


class OpKind(str, Enum):
    MATCH = "MATCH"
    SUB = "SUB"
    INS = "INS"
    DEL = "DEL"


class MistakeKind(str, Enum):
    WRONG = "WRONG"
    MISSING = "MISSING"
    EXTRA = "EXTRA"
    ORDER = "ORDER"


class DecisionKind(str, Enum):
    NONE = "NONE"
    ADVANCE = "ADVANCE"
    MISTAKE = "MISTAKE"


@dataclass(frozen=True)
class SessionRequest:
    surah_id: int
    from_verse: int
    to_verse: int


@dataclass(frozen=True)
class Surah:
    surah_id: int
    name_ar: str
    name_en: str
    verse_count: int


@dataclass(frozen=True)
class Word:
    """One word of the reference text."""

    word_id: int
    surah_id: int
    verse_no: int
    word_no: int  # 1-based inside the verse
    text: str  # shown on screen
    text_norm: str  # used for matching


@dataclass(frozen=True)
class RecognisedWord:
    """One word produced by the speech engine for the current audio window."""

    text: str
    text_norm: str
    start: float = 0.0
    end: float = 0.0
    conf: float = 1.0


@dataclass(frozen=True)
class AlignOp:
    """One step of an alignment.

    e_idx is an index into the expected slice (for INS: the index of the next
    expected word). r_idx is an index into the recognised list, or None for DEL.
    """

    kind: OpKind
    e_idx: int
    r_idx: Optional[int]


@dataclass(frozen=True)
class Mistake:
    kind: MistakeKind
    e_idx: int  # index into SessionState.words of the first faulty (expected) word
    expected: str
    heard: Optional[str] = None
    bad_indices: Tuple[int, ...] = ()  # all faulty word indices in the verse (when verse-checked)


@dataclass(frozen=True)
class Decision:
    kind: DecisionKind
    advance_by: int = 0
    mistake: Optional[Mistake] = None


NO_DECISION = Decision(DecisionKind.NONE)

# Mushaf waqf (pause) stops that split a long verse into two recitation segments:
# (surah_id, verse_no, word_no) -> stop symbol displayed after that word.
WAQF_STOPS = {
    (1, 7, 4): "ط",  # Al-Fatiha 7: pause after the first عَلَيهِم
}


def is_segment_end(words, idx: int) -> bool:
    """True if `idx` ends its recitation segment (end of verse or a waqf stop)."""
    w = words[idx]
    if idx + 1 >= len(words) or words[idx + 1].verse_no != w.verse_no:
        return True
    return (w.surah_id, w.verse_no, w.word_no) in WAQF_STOPS


def segment_span(words, pos: int) -> Optional[Tuple[int, int]]:
    """Return (start_idx, end_idx) of the verse/waqf segment containing `pos`."""
    n = len(words)
    if not words or pos < 0 or pos >= n:
        return None
    start = pos
    while start > 0 and not is_segment_end(words, start - 1):
        start -= 1
    end = pos
    while end < n and not is_segment_end(words, end):
        end += 1
    return start, min(end + 1, n)
