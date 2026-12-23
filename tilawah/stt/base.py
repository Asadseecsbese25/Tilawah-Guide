"""Speech engine interface (SDS 4.2). Engines can be swapped by configuration."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

import numpy as np

from ..models import RecognisedWord


class EngineError(Exception):
    """The speech model cannot be loaded. The message is safe to show to the user."""


MODEL_MISSING_MESSAGE = "The speech model is missing. Run the setup to download it."


class SpeechEngine(ABC):
    name = "engine"

    @property
    @abstractmethod
    def loaded(self) -> bool: ...

    @abstractmethod
    def load(self) -> None:
        """Load the model (slow, called once)."""

    @abstractmethod
    def transcribe(self, audio: np.ndarray, rate: int = 16000) -> List[RecognisedWord]:
        """Return the words heard in `audio` (mono float32 at `rate`)."""
