"""The whole session controller on its worker thread, with a pretend reciter and microphone."""

import shutil
import sqlite3
import threading
import time

import pytest

from tilawah import paths
from tilawah.audio import NO_MIC_MESSAGE, SimulatedCapture
from tilawah.control import INTEGRITY_MESSAGE, RecordingSink, SessionController
from tilawah.data import ReferenceRepository, SettingsStore
from tilawah.models import MistakeKind, SessionRequest, StateName
from tilawah.stt import EngineError, SpeechEngine, VerseDemoEngine
from tilawah.stt.base import MODEL_MISSING_MESSAGE

TIMEOUT = 30.0


class Rig:
    def __init__(self, tmp_path, injections=None, repo=None, engine=None, capture=None, **settings):
        self.sink = RecordingSink()
        self.done = threading.Event()
        orig = self.sink.session_completed
        self.sink.session_completed = lambda: (orig(), self.done.set())
        self.settings = SettingsStore(tmp_path / "settings.json")
        self.settings.values.update({"hop_s": 0.05, **settings})
        self.repo = repo or ReferenceRepository(paths.default_db_path())
        self.capture = capture or SimulatedCapture(interval_s=0.002)
        holder = {}
        self.engine = engine or VerseDemoEngine(lambda: holder["c"], injections if injections is not None else {})
        self.ctrl = SessionController(self.repo, self.settings, self.engine, self.sink,
                                      capture_factory=lambda cfg: self.capture)
        holder["c"] = self.ctrl

    def wait(self, predicate, timeout=TIMEOUT):
        end = time.time() + timeout
        while time.time() < end:
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def run(self, request):
        self.ctrl.preload_engine()
        self.ctrl.start(request)
        return self.done.wait(TIMEOUT)


@pytest.fixture
def rig(tmp_path):
    made = []

    def make(**kw):
        r = Rig(tmp_path, **kw)
        made.append(r)
        return r

    yield make
    for r in made:
        r.ctrl.stop()


def test_correct_recitation_of_al_fatiha(rig):
    r = rig()
    assert r.run(SessionRequest(1, 1, 7))
    words = [e[1] for e in r.sink.of("word")]
    assert words == list(range(29))                      # every word confirmed once, in order
    assert r.sink.of("mistake") == [] and r.sink.of("error") == []
    states = r.sink.states()
    assert states[0] == StateName.LOADING and states[1] == StateName.LISTENING and states[-1] == StateName.COMPLETED
    assert r.ctrl.state_name == StateName.COMPLETED
    r.ctrl.stop()
    assert r.ctrl.state_name == StateName.IDLE and r.sink.states()[-1] == StateName.IDLE


@pytest.mark.parametrize("kind", ["wrong", "missing", "extra", "order"])
def test_progress_is_locked_until_the_word_is_repeated(rig, kind):
    r = rig(injections={9: kind})
    assert r.run(SessionRequest(114, 1, 6))
    ev = r.sink.events
    mistakes = r.sink.of("mistake")
    assert len(mistakes) == 1 and mistakes[0][1].e_idx == 9
    assert mistakes[0][1].kind == {"wrong": MistakeKind.WRONG, "missing": MistakeKind.MISSING,
                                   "extra": MistakeKind.EXTRA, "order": MistakeKind.ORDER}[kind]
    m_at = ev.index(mistakes[0])
    before = [e[1] for e in ev[:m_at] if e[0] == "word"]
    after = [e[1] for e in ev[m_at:] if e[0] == "word"]
    # Word 9 is inside verse 4 (words 8..10): verses 1..3 (0..7) confirmed before lock; 8..19 after
    assert before == list(range(8))
    assert after == list(range(8, 20))
    cleared_at = ev.index(("cleared",))
    first_after = next(i for i, e in enumerate(ev[m_at:], m_at) if e[0] == "word")
    assert m_at < cleared_at < first_after               # lock -> release -> progress
    assert StateName.LOCKED in r.sink.states()


def test_two_mistakes_in_one_session(rig):
    r = rig(injections={3: "wrong", 15: "missing"})
    assert r.run(SessionRequest(55, 1, 8))
    assert [m[1].e_idx for m in r.sink.of("mistake")] == [3, 15]
    assert len(r.sink.of("cleared")) == 2


def test_last_verse_is_saved_when_the_session_is_stopped(rig, tmp_path):
    r = rig()
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(55, 1, 78))
    assert r.wait(lambda: len(r.sink.of("word")) >= 40)
    r.ctrl.stop()
    assert r.ctrl.state_name == StateName.IDLE
    saved = SettingsStore(tmp_path / "settings.json").get_last_position()
    assert saved is not None and saved[0] == 55 and 2 <= saved[1] <= 78
    req = r.ctrl.resume_request()
    assert (req.surah_id, req.from_verse, req.to_verse) == (55, saved[1], 78)


def test_resume_starts_from_the_saved_verse(rig):
    r = rig()
    r.settings.set_last_position(55, 40)
    req = r.ctrl.resume_request()
    assert req == SessionRequest(55, 40, 78)
    assert r.run(req)
    first_word = r.ctrl.state.words[0]
    assert first_word.verse_no == 40 and len(r.sink.of("word")) == len(r.ctrl.state.words)


def test_resume_ignores_a_bad_saved_position(rig):
    r = rig()
    for pos in [(2, 1), (55, 99), (1, 0)]:
        r.settings.values["last_surah"], r.settings.values["last_verse"] = pos
        assert r.ctrl.resume_request() is None
    r.settings.values["last_surah"] = r.settings.values["last_verse"] = None
    assert r.ctrl.resume_request() is None


def test_completing_saves_the_last_verse(rig, tmp_path):
    r = rig()
    assert r.run(SessionRequest(1, 1, 7))
    assert r.wait(lambda: SettingsStore(tmp_path / "settings.json").get_last_position() == (1, 7), 5)


def test_a_range_inside_the_surah_works_and_has_no_opening_phrases(rig):
    r = rig()
    assert r.run(SessionRequest(55, 3, 4))
    expected = r.repo.load_words(55, 3, 4)
    assert r.ctrl.state.opening_seq == ()
    assert [w.word_id for w in r.ctrl.state.words] == [w.word_id for w in expected]
    assert {w.verse_no for w in r.ctrl.state.words} == {3, 4}
    assert [e[1] for e in r.sink.of("word")] == list(range(len(expected)))


def test_no_microphone_gives_a_message_and_returns_to_idle(rig):
    r = rig(capture=SimulatedCapture(no_device=True))
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(1, 1, 7))
    assert r.wait(lambda: r.sink.of("error"))
    assert r.sink.of("error")[0][1] == NO_MIC_MESSAGE
    assert r.wait(lambda: r.ctrl.state_name == StateName.IDLE, 5)
    assert r.sink.of("word") == []


def test_a_changed_reference_file_stops_the_session(rig, tmp_path):
    bad = tmp_path / "bad.db"
    shutil.copy(paths.default_db_path(), bad)
    c = sqlite3.connect(bad)
    c.execute("UPDATE word SET text_uthmani = 'كلمة' WHERE word_id = 3")
    c.commit()
    c.close()
    r = rig(repo=ReferenceRepository(bad))
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(1, 1, 7))
    assert r.wait(lambda: r.sink.of("error"))
    assert r.sink.of("error")[0][1] == INTEGRITY_MESSAGE
    assert r.sink.of("words") == [] and r.ctrl.state_name == StateName.IDLE


def test_a_bad_verse_range_is_reported(rig):
    r = rig()
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(1, 5, 9))
    assert r.wait(lambda: r.sink.of("error"))
    assert "not valid" in r.sink.of("error")[0][1]
    assert r.wait(lambda: r.ctrl.state_name == StateName.IDLE, 5)


class BrokenEngine(SpeechEngine):
    def __init__(self):
        self._loaded = False
        self.loads = 0

    @property
    def loaded(self):
        return self._loaded

    def load(self):
        self.loads += 1
        raise EngineError(MODEL_MISSING_MESSAGE)

    def transcribe(self, audio, rate=16000):
        raise AssertionError("never called")


def test_a_missing_speech_model_is_reported_and_can_be_retried(rig):
    eng = BrokenEngine()
    r = rig(engine=eng)
    r.ctrl.preload_engine()
    assert r.wait(lambda: r.sink.of("error"))
    assert r.sink.of("error")[0][1] == MODEL_MISSING_MESSAGE and not r.ctrl.engine_ready
    r.ctrl.start(SessionRequest(1, 1, 7))
    assert r.wait(lambda: r.sink.states().count(StateName.IDLE) >= 1 and eng.loads >= 2)
    assert r.wait(lambda: r.ctrl.state_name == StateName.IDLE, 5)
    assert r.sink.of("words") == []


class FlakyEngine(VerseDemoEngine):
    """Fails on every 5th call: the controller must skip that verse and carry on (NFR-4.3)."""

    def transcribe(self, audio, rate=16000):
        n = self.calls + 1
        if n % 5 == 0:
            self.calls += 1
            raise RuntimeError("model hiccup")
        return super().transcribe(audio, rate)


def test_a_failed_recognition_is_skipped(rig):
    holder = {}
    eng = FlakyEngine(lambda: holder["c"], {})
    r = rig(engine=eng)
    holder["c"] = r.ctrl
    assert r.run(SessionRequest(1, 1, 7))
    assert [e[1] for e in r.sink.of("word")] == list(range(29)) and r.sink.of("error") == []


def test_microphone_unplugged_pauses_and_replugged_resumes(rig):
    cap = SimulatedCapture(interval_s=0.005)
    r = rig(capture=cap)
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(55, 1, 5))
    assert r.wait(lambda: len(r.sink.of("word")) >= 6)
    cap.unplug()
    assert r.wait(lambda: StateName.PAUSED in r.sink.states())
    frozen = len(r.sink.of("word"))
    time.sleep(0.4)
    assert len(r.sink.of("word")) == frozen             # nothing moves while the microphone is missing
    cap.replug()
    assert r.done.wait(TIMEOUT)
    states = r.sink.states()
    assert states.index(StateName.PAUSED) < len(states) - 1 and StateName.LISTENING in states[states.index(StateName.PAUSED):]
    assert [e[1] for e in r.sink.of("word")] == list(range(len(r.ctrl.state.words)))


def test_stop_while_paused(rig):
    cap = SimulatedCapture(interval_s=0.005)
    r = rig(capture=cap)
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(55, 1, 5))
    assert r.wait(lambda: len(r.sink.of("word")) >= 3)
    cap.unplug()
    assert r.wait(lambda: StateName.PAUSED in r.sink.states())
    t0 = time.time()
    r.ctrl.stop()
    assert time.time() - t0 < 5 and r.ctrl.state_name == StateName.IDLE


def test_stop_while_locked_keeps_the_position_at_the_faulty_word(rig, tmp_path):
    class Stuck(VerseDemoEngine):  # never corrects itself
        def transcribe(self, audio, rate=16000):
            if self._get().state.name == StateName.LOCKED:
                return []
            return super().transcribe(audio, rate)

    holder = {}
    r = rig(engine=Stuck(lambda: holder["c"], {6: "wrong"}))
    holder["c"] = r.ctrl
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(1, 1, 7))
    assert r.wait(lambda: r.sink.of("mistake"))
    time.sleep(0.3)
    assert max(e[1] for e in r.sink.of("word")) == 3      # verse 1 (0..3) confirmed; verse 2 (4..7) locked
    r.ctrl.stop()
    saved = SettingsStore(tmp_path / "settings.json").get_last_position()
    faulty_verse = r.repo.load_words(1, 1, 7)[6].verse_no   # the verse the session was locked at
    assert saved == (1, faulty_verse)


def test_a_second_start_while_running_is_ignored(rig):
    r = rig()
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(55, 1, 20))
    assert r.wait(lambda: len(r.sink.of("word")) >= 2)
    assert r.ctrl.state.request == SessionRequest(55, 1, 20)
    r.ctrl.start(SessionRequest(1, 1, 7))   # ignored: a session is already running
    assert r.ctrl.state.request == SessionRequest(55, 1, 20)
    r.ctrl.stop()
    assert len(r.sink.of("words")) == 1


def test_start_again_after_completion_and_after_stop(rig):
    r = rig()
    assert r.run(SessionRequest(1, 1, 2))
    r.ctrl.stop()
    r.done.clear()
    r.sink.events.clear()
    assert r.run(SessionRequest(114, 1, 6))
    assert [e[1] for e in r.sink.of("word")] == list(range(20))


def test_a_faulty_listener_does_not_stop_the_session(rig):
    r = rig()
    r.sink.word_confirmed = lambda idx: (_ for _ in ()).throw(RuntimeError("listener bug"))
    assert r.run(SessionRequest(1, 1, 3))
    assert r.ctrl.state_name == StateName.COMPLETED


def test_nothing_but_events_and_counts_are_logged(rig, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    r = rig(injections={4: "wrong"})
    assert r.run(SessionRequest(1, 1, 7))
    r.ctrl.stop()  # joins the worker thread, so every log line has been written
    text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "locked: WRONG at word 4" in text and "session completed" in text
    assert not any(ch in text for ch in "ابتثجحخدذرزسشصضطظعغفقكلمنهوي")  # no Arabic text in the log


def test_loop_drains_queued_frames_so_slow_stt_does_not_lag(rig):
    import numpy as np

    class BurstCapture(SimulatedCapture):
        def __init__(self):
            super().__init__(interval_s=0.001, speech_frames=2, pause_frames=4)
            # 4 loud frames + 4 quiet frames queued at once (2.0s total)
            self._burst = [np.full(4000, 0.1, dtype=np.float32) for _ in range(4)] + [
                np.zeros(4000, dtype=np.float32) for _ in range(4)
            ]

        def drain_frames(self):
            out, self._burst = self._burst, []
            return out

    seen_durations = []

    class InspectEngine(SpeechEngine):
        loaded = True

        def load(self):
            pass

        def transcribe(self, audio, rate=16000):
            seen_durations.append(audio.size / rate)
            return []

    r = rig(capture=BurstCapture(), engine=InspectEngine(), verse_pause_s=1.0)
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(1, 1, 1))
    assert r.wait(lambda: len(seen_durations) >= 1, 5)
    r.ctrl.stop()
    # First frame + 8 drained frames = 9 * 0.25s = 2.25s evaluated in the very first pass
    assert seen_durations[0] >= 2.0


def test_manual_check_now_evaluates_verse_without_waiting_for_pause(rig):
    # Capture emits continuous loud frames with no pause; check_now() forces evaluation
    cap = SimulatedCapture(interval_s=0.002, speech_frames=100, pause_frames=0)
    r = rig(capture=cap, verse_pause_s=5.0)
    r.ctrl.preload_engine()
    r.ctrl.start(SessionRequest(1, 1, 1))
    assert r.wait(lambda: cap.frames_given >= 3, 5)
    r.ctrl.check_now()
    assert r.done.wait(5)
    assert [e[1] for e in r.sink.of("word")] == [0, 1, 2, 3]
