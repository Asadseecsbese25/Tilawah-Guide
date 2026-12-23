from .base import EngineError, MODEL_MISSING_MESSAGE, SpeechEngine
from .faster_whisper_engine import FasterWhisperEngine, resolve_model, words_from_segments
from .simulated import DemoEngine, SpokenWordsEngine, VerseDemoEngine, make_words


def create_engine(cfg) -> SpeechEngine:
    """Engine named in the settings. Only faster-whisper is built in (SDS 3.4)."""
    return FasterWhisperEngine(cfg)


__all__ = [
    "EngineError", "MODEL_MISSING_MESSAGE", "SpeechEngine", "FasterWhisperEngine", "resolve_model",
    "words_from_segments", "SpokenWordsEngine", "DemoEngine", "VerseDemoEngine", "make_words",
    "create_engine",
]
