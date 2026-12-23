"""Speech gate: tells speech frames from silence with a simple energy check."""

from __future__ import annotations

import numpy as np


def rms(frame: np.ndarray) -> float:
    if frame.size == 0:
        return 0.0
    f = frame.astype(np.float64, copy=False)
    return float(np.sqrt(np.mean(f * f)))


class SpeechGate:
    """`is_speech` is True for loud frames and for `hangover_ms` after the last loud frame.

    The hangover keeps the short silence after the last word inside the audio
    window, which tells the matcher that the last word is finished.
    """

    def __init__(self, energy_threshold: float = 0.008, hangover_ms: int = 500, frame_ms: int = 250):
        self.energy_threshold = energy_threshold
        self.hangover_frames = max(0, round(hangover_ms / max(1, frame_ms)))
        self._hang = 0
        self.voiced = False  # True if the last frame itself was loud

    def reset(self) -> None:
        self._hang = 0
        self.voiced = False

    def is_speech(self, frame: np.ndarray) -> bool:
        if rms(frame) >= self.energy_threshold:
            self.voiced = True
            self._hang = self.hangover_frames
            return True
        self.voiced = False
        if self._hang > 0:
            self._hang -= 1
            return True
        return False
