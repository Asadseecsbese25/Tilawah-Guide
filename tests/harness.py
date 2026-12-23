"""Runs the real detector against a pretend reciter, without threads or audio."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Dict, List, Optional, Sequence

import numpy as np

from tilawah.control.state import SessionState
from tilawah.matching import MistakeDetector, WordAligner
from tilawah.models import DecisionKind, Mistake, StateName, Word
from tilawah.stt import DemoEngine


@dataclass
class Outcome:
    completed: bool = False
    confirmed: List[int] = field(default_factory=list)  # word indices in the order confirmed
    mistakes: List[Mistake] = field(default_factory=list)
    unlocks: int = 0
    calls: int = 0
    state: Optional[SessionState] = None


def simulate(
    words: Sequence[Word],
    injections: Optional[Dict[int, str]] = None,
    window_words: int = 14,
    per_call: int = 2,
    persist_k: int = 2,
    hold_last: bool = False,
    max_calls: int = 2000,
    conf: float = 1.0,
    opening=((), ()),
    engine_factory=None,
    cfg: Optional[dict] = None,
) -> Outcome:
    cfg = cfg or {}
    st = SessionState(name=StateName.LISTENING, words=list(words), position=0,
                      opening_seq=opening[0], opening_starts=opening[1])
    holder = SimpleNamespace(state=st)
    engine = (engine_factory or (lambda g: DemoEngine(g, injections or {}, per_call, window_words, conf)))(lambda: holder)
    det = MistakeDetector(WordAligner(cfg.get("sim", 0.85)), cfg.get("conf_min", 0.5), persist_k,
                          cfg.get("lookahead", 6), cfg.get("lookback", 12), 0.3)
    out = Outcome(state=st)
    audio = np.zeros(6 * 16000, dtype=np.float32)
    for _ in range(max_calls):
        out.calls += 1
        heard = engine.transcribe(audio, 16000)
        finished_speaking = getattr(engine, "_cursor", 0) >= len(words)
        if hold_last and heard and not finished_speaking:
            heard = heard[:-1]
        d = det.evaluate(st, heard, window_s=6.0, trailing_silence_s=0.0)
        if d.kind == DecisionKind.ADVANCE:
            if st.name == StateName.LOCKED:
                st.unlock()
                det.reset()
                out.unlocks += 1
            old = st.position
            st.advance(d.advance_by)
            out.confirmed.extend(range(old, st.position))
            if st.position >= len(words):
                out.completed = True
                break
        elif d.kind == DecisionKind.MISTAKE and st.name == StateName.LISTENING:
            st.lock(d.mistake)
            det.reset()
            out.mistakes.append(d.mistake)
    return out
