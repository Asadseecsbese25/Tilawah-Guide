import types

import numpy as np
import pytest

from tilawah.config import Config
from tilawah.stt import (MODEL_MISSING_MESSAGE, EngineError, FasterWhisperEngine, SpokenWordsEngine,
                         create_engine, resolve_model, words_from_segments)

fw = pytest.importorskip("faster_whisper")
from faster_whisper.transcribe import Segment, Word  # noqa: E402


def seg(words, no_speech=0.0, logprob=-0.2):
    return Segment(id=1, seek=0, start=0.0, end=3.0, text=" ".join(w[0] for w in words), tokens=[],
                   avg_logprob=logprob, compression_ratio=1.0, no_speech_prob=no_speech,
                   words=[Word(start=s, end=e, word=t, probability=p) for t, s, e, p in words],
                   temperature=0.0)


def test_words_from_segments_with_real_faster_whisper_types():
    out = words_from_segments(iter([seg([(" الْحَمْدُ", 0.1, 0.5, 0.9), (" لِلَّهِ", 0.5, 0.9, 0.8)])]))
    assert [w.text for w in out] == ["الْحَمْدُ", "لِلَّهِ"]
    assert [w.text_norm for w in out] == ["لحمد", "لله"]
    assert out[0].start == pytest.approx(0.1) and out[1].end == pytest.approx(0.9)
    assert [w.conf for w in out] == [0.9, 0.8]


def test_words_without_letters_are_dropped_and_multi_word_tokens_split():
    out = words_from_segments([seg([(" ...", 0, 0.2, 0.9), (" 123", 0.2, 0.4, 0.9), (" بسم الله", 0.4, 1.0, 0.7)])])
    assert [w.text for w in out] == ["بسم", "الله"]
    assert out[0].end == pytest.approx(0.7) and out[1].start == pytest.approx(0.7)


def test_segments_that_whisper_itself_doubts_are_dropped():
    junk = seg([(" شكرا", 0, 1, 0.9)], no_speech=0.9, logprob=-1.5)
    fine = seg([(" بسم", 0, 1, 0.9)], no_speech=0.9, logprob=-0.3)  # quiet but confident: kept
    assert [w.text for w in words_from_segments([junk, fine])] == ["بسم"]
    assert words_from_segments([types.SimpleNamespace(words=None)]) == []


def test_resolve_model(tmp_path, monkeypatch):
    monkeypatch.setenv("TILAWAH_HOME", str(tmp_path))
    assert resolve_model(Config(model_size="small")) == "small"             # download on first use
    (tmp_path / "models" / "faster-whisper-small").mkdir(parents=True)
    assert resolve_model(Config(model_size="small")) == str(tmp_path / "models" / "faster-whisper-small")
    mine = tmp_path / "my-model"
    mine.mkdir()
    assert resolve_model(Config(model_path=str(mine))) == str(mine)
    with pytest.raises(EngineError) as e:
        resolve_model(Config(model_path=str(tmp_path / "missing")))
    assert str(e.value) == MODEL_MISSING_MESSAGE


class FakeModel:
    last = None

    def __init__(self, target, **kw):
        FakeModel.last = (target, kw)
        self.calls = []

    def transcribe(self, audio, **kw):
        self.calls.append((audio, kw))
        return iter([seg([(" بسم", 0.0, 0.4, 0.95)])]), None


def test_engine_calls_faster_whisper_the_documented_way(monkeypatch):
    monkeypatch.setattr(fw, "WhisperModel", FakeModel)
    eng = FasterWhisperEngine(Config(model_size="base", compute_type="int8", cpu_threads=2))
    assert not eng.loaded
    eng.load()
    assert eng.loaded
    target, kw = FakeModel.last
    assert kw == {"device": "cpu", "compute_type": "int8", "cpu_threads": 2}
    out = eng.transcribe(np.zeros(16000 * 2, dtype=np.float32), 16000)
    audio, call = eng._model.calls[-1]
    assert call["language"] == "ar" and call["word_timestamps"] is True
    assert call["condition_on_previous_text"] is False and call["vad_filter"] is True
    assert call["without_timestamps"] is True
    assert "initial_prompt" not in call and "hotwords" not in call   # the expected text is never fed to the model
    assert audio.dtype == np.float32 and [w.text for w in out] == ["بسم"]


def test_engine_single_pass_stops_after_first_segment(monkeypatch):
    yielded = []

    class MultiSegModel(FakeModel):
        def transcribe(self, audio, **kw):
            def gen():
                yielded.append(1)
                yield seg([(" بسم", 0.0, 0.4, 0.95)])
                yielded.append(2)
                yield seg([(" في", 0.5, 0.8, 0.7)])
            return gen(), None

    monkeypatch.setattr(fw, "WhisperModel", MultiSegModel)
    eng = FasterWhisperEngine(Config())
    eng.load()
    yielded.clear()
    out = eng.transcribe(np.zeros(16000 * 4, dtype=np.float32), 16000)
    assert yielded == [1]
    assert [w.text for w in out] == ["بسم"]


def test_engine_rejects_short_audio_and_wrong_rate(monkeypatch):
    monkeypatch.setattr(fw, "WhisperModel", FakeModel)
    eng = FasterWhisperEngine(Config())
    with pytest.raises(EngineError):
        eng.transcribe(np.zeros(16000, dtype=np.float32))  # not loaded
    eng.load()
    n_calls = len(eng._model.calls)
    assert eng.transcribe(np.zeros(1000, dtype=np.float32), 16000) == []  # under 0.3 s: not worth a call
    assert len(eng._model.calls) == n_calls
    with pytest.raises(ValueError):
        eng.transcribe(np.zeros(44100, dtype=np.float32), 44100)


def test_engine_load_failure_gives_the_friendly_message(monkeypatch):
    def boom(*a, **k):
        raise OSError("no network")

    monkeypatch.setattr(fw, "WhisperModel", boom)
    with pytest.raises(EngineError) as e:
        FasterWhisperEngine(Config()).load()
    assert str(e.value) == MODEL_MISSING_MESSAGE


def test_factory_and_scripted_engine():
    assert isinstance(create_engine(Config()), FasterWhisperEngine)
    e = SpokenWordsEngine(["كلمة", "اخرى", "ثالثة"], per_call=2)
    first = e.transcribe(np.zeros(16000 * 6, dtype=np.float32))
    assert [w.text for w in first] == ["كلمة", "اخرى"]
    assert first[-1].end == pytest.approx(5.5)  # ends 0.5 s before the end of a 6 s window
