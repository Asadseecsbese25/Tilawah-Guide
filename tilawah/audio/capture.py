"""Microphone capture with sounddevice (PortAudio)."""

from __future__ import annotations

import logging
import queue
import threading
from typing import Optional, Union

import numpy as np

from .gate import rms

log = logging.getLogger(__name__)

NO_MIC_MESSAGE = "No microphone found. Connect one and press Start again."
MIC_BUSY_MESSAGE = (
    "The microphone could not be opened. Close other programs that use it and press Start again."
)


class AudioCaptureError(Exception):
    """The microphone cannot be opened. The message is safe to show to the user."""


class AudioCapture:
    def __init__(
        self,
        device: Optional[Union[int, str]] = None,
        sample_rate: int = 16000,
        frame_ms: int = 250,
        queue_size: int = 40,
    ):
        self.device = device
        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.queue_size = queue_size
        self._q: "queue.Queue[np.ndarray]" = queue.Queue(maxsize=queue_size)
        self._stream = None
        self._level = 0.0
        self._started = False
        self._lock = threading.Lock()

    # ----------------------------------------------------------------- control
    def start(self, device: Optional[Union[int, str]] = None) -> None:
        if device is not None:
            self.device = device
        try:
            import sounddevice as sd
        except (ImportError, OSError) as exc:  # PortAudio library missing
            raise AudioCaptureError(
                "The audio library could not be loaded. Please reinstall the application."
            ) from exc
        self.stop()
        self._q = queue.Queue(maxsize=self.queue_size)
        self._level = 0.0
        frame_samples = round(self.sample_rate * self.frame_ms / 1000)
        try:
            dev = self.device if self.device not in ("", None) else None
            sd.query_devices(dev, "input")  # raises if there is no usable input device
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=frame_samples,
                device=dev,
                callback=self._callback,
            )
            self._stream.start()
        except (sd.PortAudioError, ValueError, OSError) as exc:
            self._stream = None
            log.warning("microphone could not be opened (%s)", type(exc).__name__)
            raise AudioCaptureError(NO_MIC_MESSAGE if not self._any_input_device(sd) else MIC_BUSY_MESSAGE) from exc
        self._started = True

    @staticmethod
    def _any_input_device(sd) -> bool:
        try:
            return any(d["max_input_channels"] > 0 for d in sd.query_devices())
        except Exception:
            return False

    def stop(self) -> None:
        self._started = False
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:  # device already gone
                pass

    # ---------------------------------------------------------------- callback
    def _callback(self, indata, frames, time_info, status) -> None:  # runs in the audio thread
        frame = np.array(indata[:, 0], dtype=np.float32, copy=True)
        self._level = min(1.0, rms(frame) * 8.0)
        try:
            self._q.put_nowait(frame)
        except queue.Full:  # drop the oldest frame so memory cannot grow (NFR-4.1)
            try:
                self._q.get_nowait()
            except queue.Empty:
                pass
            try:
                self._q.put_nowait(frame)
            except queue.Full:
                pass

    # ------------------------------------------------------------------- reads
    def get_frame(self, timeout: float = 0.5) -> Optional[np.ndarray]:
        try:
            return self._q.get(timeout=timeout)
        except queue.Empty:
            return None

    def drain_frames(self) -> list[np.ndarray]:
        """Return all frames currently queued without blocking."""
        frames: list[np.ndarray] = []
        while True:
            try:
                frames.append(self._q.get_nowait())
            except queue.Empty:
                break
        return frames

    def level(self) -> float:
        return self._level

    def failed(self) -> bool:
        """True if the stream was started and has stopped by itself (device unplugged)."""
        if not self._started:
            return False
        stream = self._stream
        if stream is None:
            return True
        try:
            return not stream.active
        except Exception:
            return True

    @property
    def running(self) -> bool:
        return self._started and not self.failed()
