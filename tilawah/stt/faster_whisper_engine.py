"""Whisper through faster-whisper (CTranslate2), running on the CPU."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List

import numpy as np

from .. import paths
from ..config import Config
from ..matching.normalizer import normalize_word
from ..models import RecognisedWord
from .base import MODEL_MISSING_MESSAGE, EngineError, SpeechEngine

log = logging.getLogger(__name__)

MIN_AUDIO_S = 0.3
MAX_SINGLE_PASS_S = 30.0
# Whisper sometimes invents words for noise; segments that it itself rates as
# probably-not-speech and unlikely are dropped.
NO_SPEECH_PROB_LIMIT = 0.6
AVG_LOGPROB_LIMIT = -1.0
# Gentle Silero VAD settings: skip silence/noise quickly without clipping soft
# elongated Quranic endings (madd).
VAD_PARAMETERS = {"threshold": 0.25, "speech_pad_ms": 400, "min_silence_duration_ms": 500}


def resolve_model(cfg: Config) -> str:
    """Folder of a local model if there is one, otherwise the model name."""
    if cfg.model_path:
        p = Path(cfg.model_path)
        if not p.is_absolute():
            p = paths.app_root() / p
        if not p.is_dir():
            raise EngineError(MODEL_MISSING_MESSAGE)
        return str(p)
    local = paths.models_dir() / f"faster-whisper-{cfg.model_size}"
    if local.is_dir():
        return str(local)
    return cfg.model_size  # faster-whisper fetches it once (needs internet that one time)


class FasterWhisperEngine(SpeechEngine):
    name = "faster-whisper"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._model = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise EngineError("faster-whisper is not installed. Run the setup again.") from exc
        target = resolve_model(self.cfg)
        try:
            self._model = WhisperModel(
                target,
                device="cpu",
                compute_type=self.cfg.compute_type,
                cpu_threads=self.cfg.cpu_threads,
            )
        except Exception as exc:  # download failed, files missing or damaged
            log.error("speech model could not be loaded (%s)", type(exc).__name__)
            raise EngineError(MODEL_MISSING_MESSAGE) from exc
        # warm-up so the first real call is not slow
        try:
            self.transcribe(np.zeros(int(self.cfg.sample_rate * 0.5), dtype=np.float32), self.cfg.sample_rate)
        except Exception:
            pass

    def transcribe(self, audio: np.ndarray, rate: int = 16000) -> List[RecognisedWord]:
        if self._model is None:
            raise EngineError(MODEL_MISSING_MESSAGE)
        if rate != 16000:
            raise ValueError("the speech model needs 16 kHz audio")
        if audio.size < MIN_AUDIO_S * rate:
            return []
        single_pass = audio.size <= MAX_SINGLE_PASS_S * rate
        segments, _info = self._model.transcribe(
            audio.astype(np.float32, copy=False),
            language=self.cfg.language,
            task="transcribe",
            beam_size=self.cfg.beam_size,
            temperature=0.0,
            condition_on_previous_text=False,  # no carry-over: nothing nudges the model toward the expected text
            word_timestamps=True,
            without_timestamps=single_pass,
            vad_filter=True,
            vad_parameters=VAD_PARAMETERS,
        )
        if single_pass:
            # All audio fits in one 30 s Whisper window. Stopping after the first
            # segment prevents faster-whisper from launching redundant seek passes
            # over trailing silence (which fine-tunes without timestamp tokens do).
            first = next(segments, None)
            close = getattr(segments, "close", None)
            if close is not None:
                close()
            return words_from_segments([first] if first is not None else [])
        return words_from_segments(segments)


def words_from_segments(segments) -> List[RecognisedWord]:
    """Convert faster-whisper segments into RecognisedWord objects."""
    out: List[RecognisedWord] = []
    for seg in segments:
        if getattr(seg, "no_speech_prob", 0.0) > NO_SPEECH_PROB_LIMIT and getattr(
            seg, "avg_logprob", 0.0
        ) < AVG_LOGPROB_LIMIT:
            continue
        for w in getattr(seg, "words", None) or []:
            parts = w.word.split()
            if not parts:
                continue
            step = (w.end - w.start) / len(parts)
            for k, part in enumerate(parts):
                norm = normalize_word(part)
                if not norm:
                    continue
                out.append(
                    RecognisedWord(
                        text=part,
                        text_norm=norm,
                        start=float(w.start + k * step),
                        end=float(w.start + (k + 1) * step),
                        conf=float(w.probability),
                    )
                )
    return out
