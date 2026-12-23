"""Events sent from the session controller to the interface (SDS 4.2)."""

from __future__ import annotations

from typing import List, Protocol, Sequence, Tuple

from ..models import Mistake, StateName, Word


class EventSink(Protocol):
    def state_changed(self, state: StateName, info: str = "") -> None: ...
    def words_loaded(self, words: Sequence[Word]) -> None: ...
    def word_confirmed(self, idx: int) -> None: ...
    def mistake_confirmed(self, mistake: Mistake) -> None: ...
    def mistake_cleared(self) -> None: ...
    def level_changed(self, level: float) -> None: ...
    def session_completed(self) -> None: ...
    def error_raised(self, message: str) -> None: ...
    def engine_loading(self) -> None: ...
    def engine_ready(self) -> None: ...


class NullSink:
    def state_changed(self, state, info=""): pass
    def words_loaded(self, words): pass
    def word_confirmed(self, idx): pass
    def mistake_confirmed(self, mistake): pass
    def mistake_cleared(self): pass
    def level_changed(self, level): pass
    def session_completed(self): pass
    def error_raised(self, message): pass
    def engine_loading(self): pass
    def engine_ready(self): pass


class RecordingSink(NullSink):
    """Keeps every event as a tuple; used by the tests and the simulator."""

    def __init__(self) -> None:
        self.events: List[Tuple] = []

    def state_changed(self, state, info=""):
        self.events.append(("state", state, info))

    def words_loaded(self, words):
        self.events.append(("words", len(words)))

    def word_confirmed(self, idx):
        self.events.append(("word", idx))

    def mistake_confirmed(self, mistake):
        self.events.append(("mistake", mistake))

    def mistake_cleared(self):
        self.events.append(("cleared",))

    def session_completed(self):
        self.events.append(("completed",))

    def error_raised(self, message):
        self.events.append(("error", message))

    def engine_loading(self):
        self.events.append(("engine_loading",))

    def engine_ready(self):
        self.events.append(("engine_ready",))

    # helpers
    def of(self, kind: str) -> List[Tuple]:
        return [e for e in self.events if e[0] == kind]

    def states(self) -> List[StateName]:
        return [e[1] for e in self.events if e[0] == "state"]
