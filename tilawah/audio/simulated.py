"""A microphone stand-in for tests and demo mode (no sound card needed)."""

from __future__ import annotations

import threading
import time
from typing import Optional

import numpy as np

from .capture import NO_MIC_MESSAGE, AudioCaptureError


class SimulatedCapture:
    """Delivers alternating speech and pause frames at `interval_s` pace.

    `unplug()` and `replug()` mimic a lost microphone.
    """

    def __init__(self, sample_rate: int = 16000, frame_ms: int = 250, interval_s: float = 0.0,
                 amplitude: float = 0.1, no_device: bool = False,
                 speech_frames: int = 4, pause_frames: int = 7):
        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.interval_s = interval_s
        self.amplitude = amplitude
        self.no_device = no_device
        self.speech_frames = max(1, speech_frames)
        self.pause_frames = max(0, pause_frames)
        self._started = False
        self._unplugged = False
        self._lock = threading.Lock()
        n = round(sample_rate * frame_ms / 1000)
        t = np.arange(n, dtype=np.float32) / sample_rate
        self._frame = (amplitude * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)
        self._quiet = np.zeros(n, dtype=np.float32)
        self.frames_given = 0
        self.starts = 0

    def start(self, device=None) -> None:
        if self.no_device or self._unplugged:
            raise AudioCaptureError(NO_MIC_MESSAGE)
        self._started = True
        self.starts += 1

    def stop(self) -> None:
        self._started = False

    def get_frame(self, timeout: float = 0.5) -> Optional[np.ndarray]:
        if not self._started or self._unplugged:
            time.sleep(min(timeout, 0.01))
            return None
        time.sleep(self.interval_s if self.interval_s > 0 else 0.0005)
        cycle = self.speech_frames + self.pause_frames
        is_loud = (self.frames_given % cycle) < self.speech_frames
        self.frames_given += 1
        return self._frame.copy() if is_loud else self._quiet.copy()

    def level(self) -> float:
        return min(1.0, self.amplitude * 8.0) if self._started and not self._unplugged else 0.0

    def failed(self) -> bool:
        return self._started and self._unplugged

    def unplug(self) -> None:
        self._unplugged = True

    def replug(self) -> None:
        self._unplugged = False

    @property
    def running(self) -> bool:
        return self._started and not self._unplugged
