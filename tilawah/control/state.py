"""Session state: owned and changed only by the worker thread (SDS 3.5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from ..models import Mistake, SessionRequest, StateName, Word, segment_span


@dataclass
class SessionState:
    name: StateName = StateName.IDLE
    words: List[Word] = field(default_factory=list)
    position: int = 0
    mistake: Optional[Mistake] = None
    resume_state: Optional[StateName] = None  # state to return to after PAUSED
    request: Optional[SessionRequest] = None
    opening_seq: Tuple[str, ...] = ()
    opening_starts: Tuple[int, ...] = ()

    @property
    def locked(self) -> bool:
        return self.name == StateName.LOCKED

    def reset(self) -> None:
        self.name = StateName.IDLE
        self.words = []
        self.position = 0
        self.mistake = None
        self.resume_state = None
        self.request = None
        self.opening_seq = ()
        self.opening_starts = ()

    def advance(self, n: int) -> int:
        """Move the position on by n words (never past the end). Returns the words actually advanced."""
        new = min(len(self.words), self.position + max(0, n))
        moved = new - self.position
        self.position = new
        return moved

    def lock(self, mistake: Mistake) -> None:
        self.name = StateName.LOCKED
        self.mistake = mistake

    def unlock(self) -> None:
        self.name = StateName.LISTENING
        self.mistake = None

    def current_verse(self) -> Optional[int]:
        """Verse that holds the next expected word (the last verse when finished)."""
        if not self.words:
            return None
        idx = min(self.position, len(self.words) - 1)
        return self.words[idx].verse_no

    def current_verse_span(self) -> Optional[Tuple[int, int]]:
        """Return (start_idx, end_idx) of the current verse/waqf segment, or None if finished."""
        return segment_span(self.words, self.position)
