"""Tuning constants (SDS 4.5). All values can be changed in settings.json."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Dict, Optional, Union


@dataclass
class Config:
    # speech model
    model_size: str = "base"
    model_path: str = ""  # folder of a converted model; "" = models/faster-whisper-<size> if present
    compute_type: str = "int8"
    language: str = "ar"
    cpu_threads: int = 0  # 0 = library default
    beam_size: int = 1
    # audio
    input_device: Optional[Union[int, str]] = None
    sample_rate: int = 16000
    frame_ms: int = 250
    window_s: float = 6.0
    hop_s: float = 0.5
    stable_gap_s: float = 0.3
    gate_threshold: float = 0.008  # RMS level (0..1) that counts as speech
    gate_hangover_ms: int = 500
    verse_pause_s: float = 1.5  # seconds of silence after speech before checking the verse
    max_verse_s: float = 25.0  # safety ceiling for a single verse utterance
    # matching
    lookback: int = 12
    lookahead: int = 6
    sim_threshold: float = 0.75
    verse_sim_threshold: float = 0.83  # whole-verse consonant similarity fallback
    conf_min: float = 0.5
    persist_k: int = 2
    allow_opening_phrases: bool = True

    @property
    def window_frames(self) -> int:
        return max(1, round(self.window_s * 1000 / self.frame_ms))

    @property
    def frame_samples(self) -> int:
        return max(1, round(self.sample_rate * self.frame_ms / 1000))

    @classmethod
    def names(cls) -> set:
        return {f.name for f in fields(cls)}

    def to_dict(self) -> Dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self)}
