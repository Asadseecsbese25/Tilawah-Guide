"""Rolling window of the most recent speech audio (default 6 s)."""

from __future__ import annotations

from collections import deque
from typing import Deque, Tuple

import numpy as np


class AudioWindow:
    def __init__(self, max_frames: int = 24, frame_ms: int = 250):
        self.max_frames = max_frames
        self.frame_ms = frame_ms
        self._frames: Deque[Tuple[np.ndarray, bool]] = deque(maxlen=max_frames)
        self.version = 0  # grows with every appended frame

    def append(self, frame: np.ndarray, voiced: bool = True) -> None:
        self._frames.append((frame, voiced))
        self.version += 1

    def clear(self) -> None:
        self._frames.clear()
        self.version += 1

    def trim_before(self, seconds: float, inclusive: bool = False) -> None:
        """Drop leading frames up to `seconds` from the start of the window."""
        if seconds <= 0 or not self._frames:
            return
        exact = seconds * 1000.0 / self.frame_ms
        drop = int(exact) if not inclusive else int(-(-exact // 1))
        if drop <= 0:
            return
        for _ in range(min(drop, len(self._frames))):
            self._frames.popleft()
        self.version += 1

    @property
    def empty(self) -> bool:
        return not self._frames

    def snapshot(self) -> np.ndarray:
        if not self._frames:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate([f for f, _ in self._frames]).astype(np.float32, copy=False)

    @property
    def duration_s(self) -> float:
        return len(self._frames) * self.frame_ms / 1000.0

    @property
    def trailing_silence_s(self) -> float:
        """Length of the quiet tail (hangover frames) at the end of the window."""
        quiet = 0
        for _, voiced in reversed(self._frames):
            if voiced:
                break
            quiet += 1
        return quiet * self.frame_ms / 1000.0
