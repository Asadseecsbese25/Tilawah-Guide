"""Engines that need no model: used by the tests and by tools/simulate_session.py."""

from __future__ import annotations

from typing import Callable, List, Optional, Sequence

import numpy as np

from ..matching.normalizer import normalize_word
from ..models import RecognisedWord
from .base import SpeechEngine


def make_words(texts: Sequence[str], conf: float = 1.0, gap: float = 0.4, t0: float = 0.0) -> List[RecognisedWord]:
    """Recognised words spaced `gap` seconds apart (each lasts gap - 0.1 s)."""
    out = []
    for i, t in enumerate(texts):
        s = t0 + i * gap
        out.append(RecognisedWord(t, normalize_word(t), s, s + max(0.05, gap - 0.1), conf))
    return out


class SpokenWordsEngine(SpeechEngine):
    """Pretends to hear a reciter.

    `spoken` is the list of words the reciter says (in order). Every call to
    `transcribe` "hears" `per_call` more words and returns the most recent
    `window_words` of them, as a sliding audio window would, timed so that the
    last word ends 0.5 s before the end of the audio it was given. When all
    words have been heard it keeps returning the same result.
    """

    name = "simulated"

    def __init__(self, spoken: Sequence[str], per_call: int = 2, window_words: int = 14, conf: float = 1.0,
                 on_exhausted: Optional[Callable[[], None]] = None):
        self.spoken = list(spoken)
        self.per_call = per_call
        self.window_words = window_words
        self.conf = conf
        self.heard = 0
        self.calls = 0
        self.on_exhausted = on_exhausted
        self._loaded = True

    @property
    def loaded(self) -> bool:
        return self._loaded

    def load(self) -> None:
        self._loaded = True

    def append(self, words: Sequence[str]) -> None:
        """The reciter says more words (for example, a correction)."""
        self.spoken.extend(words)

    def transcribe(self, audio: np.ndarray, rate: int = 16000) -> List[RecognisedWord]:
        self.calls += 1
        self.heard = min(len(self.spoken), self.heard + self.per_call)
        if self.heard >= len(self.spoken) and self.on_exhausted:
            self.on_exhausted()
        window = self.spoken[max(0, self.heard - self.window_words): self.heard]
        # the last word ends 0.5 s before the end of the audio, so it counts as finished
        gap = 0.4
        duration = audio.size / float(rate) if rate else 0.0
        t0 = duration - 0.5 - (len(window) - 1) * gap - (gap - 0.1)
        return make_words(window, self.conf, gap=gap, t0=t0)


WRONG_WORD = "كلمة"  # a word that appears in none of the supported surahs


class DemoEngine(SpeechEngine):
    """A pretend reciter for demo mode, the simulator and the tests.

    It reads the words of the running session aloud, `per_call` words per
    call. `injections` maps a word index to the mistake the reciter makes
    there, once: "wrong", "missing", "extra" or "order". When the session
    locks, the reciter starts again from the faulty word, as a real learner
    would. No model and no microphone are used.
    """

    name = "demo"

    def __init__(self, controller_getter: Callable[[], object], injections: Optional[dict] = None,
                 per_call: int = 2, window_words: int = 12, conf: float = 1.0):
        self._get = controller_getter
        self.injections = dict(injections if injections is not None else {4: "wrong"})
        self.per_call = per_call
        self.window_words = window_words
        self.conf = conf
        self._words_id = None
        self._cursor = 0
        self._tokens: List[tuple] = []  # (text, text_norm)
        self._used: set = set()
        self._locked_seen = False
        self.calls = 0

    @property
    def loaded(self) -> bool:
        return True

    def load(self) -> None:
        return None

    def _say(self, text: str, norm: str) -> None:
        self._tokens.append((text, norm))

    def transcribe(self, audio: np.ndarray, rate: int = 16000) -> List[RecognisedWord]:
        self.calls += 1
        st = self._get().state
        words = st.words
        if not words:
            return []
        if id(words) != self._words_id:
            self._words_id, self._cursor, self._tokens = id(words), 0, []
            self._used, self._locked_seen = set(), False
        if st.name.value == "LOCKED" and st.mistake is not None:
            if not self._locked_seen:  # start again from the faulty word
                self._locked_seen = True
                self._cursor = st.mistake.e_idx
                self._tokens = []
        else:
            self._locked_seen = False
        spoken = 0
        while spoken < self.per_call and self._cursor < len(words):
            i = self._cursor
            w = words[i]
            kind = self.injections.get(i) if i not in self._used else None
            if kind:
                self._used.add(i)
            if kind == "wrong":
                self._say(WRONG_WORD, normalize_word(WRONG_WORD))
                self._cursor += 1
            elif kind == "missing":
                self._cursor += 1  # says nothing for this word
                spoken -= 1  # the skipped word takes no time
            elif kind == "extra":
                self._say(WRONG_WORD, normalize_word(WRONG_WORD))
                self._say(w.text, w.text_norm)
                self._cursor += 1
            elif kind == "order" and i + 1 < len(words):
                self._say(words[i + 1].text, words[i + 1].text_norm)
                self._say(w.text, w.text_norm)
                self._cursor += 2
            else:
                self._say(w.text, w.text_norm)
                self._cursor += 1
            spoken += 1
        tail = self._tokens[-self.window_words:]
        duration = audio.size / float(rate) if rate else 0.0
        gap = 0.4
        t0 = duration - 0.5 - (len(tail) - 1) * gap - (gap - 0.1)
        return [
            RecognisedWord(t, n, t0 + k * gap, t0 + k * gap + (gap - 0.1), self.conf)
            for k, (t, n) in enumerate(tail)
        ]


class VerseDemoEngine(SpeechEngine):
    """A pretend reciter for verse-by-verse demo mode, the simulator, and tests.

    Each `transcribe` call recites the current verse in full. If any word index
    in that verse is in `injections`, that mistake happens once; when the verse
    locks, the next call recites the verse cleanly to unlock it.
    """

    name = "demo"

    def __init__(self, controller_getter: Callable[[], object], injections: Optional[dict] = None,
                 conf: float = 1.0):
        self._get = controller_getter
        self.injections = dict(injections if injections is not None else {5: "wrong"})
        self.conf = conf
        self._words_id = None
        self._used: set = set()
        self.calls = 0

    @property
    def loaded(self) -> bool:
        return True

    def load(self) -> None:
        return None

    def transcribe(self, audio: np.ndarray, rate: int = 16000) -> List[RecognisedWord]:
        self.calls += 1
        st = self._get().state
        words = st.words
        if not words:
            return []
        if id(words) != self._words_id:
            self._words_id = id(words)
            self._used = set()

        span = st.current_verse_span()
        if span is None:
            return []
        v_start, v_end = span
        verse_words = words[v_start:v_end]

        tokens: List[tuple] = []
        if st.name.value == "LOCKED":
            for w in verse_words:
                tokens.append((w.text, w.text_norm))
        else:
            i = v_start
            while i < v_end:
                w = words[i]
                kind = self.injections.get(i) if i not in self._used else None
                if kind:
                    self._used.add(i)
                if kind == "wrong":
                    tokens.append((WRONG_WORD, normalize_word(WRONG_WORD)))
                    i += 1
                elif kind == "missing":
                    i += 1
                elif kind == "extra":
                    tokens.append((WRONG_WORD, normalize_word(WRONG_WORD)))
                    tokens.append((w.text, w.text_norm))
                    i += 1
                elif kind == "order" and i + 1 < v_end:
                    tokens.append((words[i + 1].text, words[i + 1].text_norm))
                    tokens.append((w.text, w.text_norm))
                    i += 2
                else:
                    tokens.append((w.text, w.text_norm))
                    i += 1

        gap = 0.4
        return [
            RecognisedWord(t, n, k * gap, k * gap + (gap - 0.1), self.conf)
            for k, (t, n) in enumerate(tokens)
        ]
