"""Session controller: runs a recitation session (SDS 4.5, algorithm 1).

The controller has no dependency on the GUI. It reports to an `EventSink`
(see events.py); the Qt interface turns those events into signals.

Threads: the session runs on one worker thread, which is the only one that
changes the session state. The speech model is loaded on a separate thread at
start-up so the selection screen is usable while it loads.
"""

from __future__ import annotations

from collections import deque
import logging
import threading
import time
from typing import Callable, Deque, List, Optional

import numpy as np

from ..audio import AudioCapture, AudioCaptureError, SpeechGate
from ..config import Config
from ..data import ReferenceRepository, SettingsStore
from ..matching import VerseEvaluator, WordAligner, opening_sequence
from ..models import Decision, DecisionKind, Mistake, SessionRequest, StateName
from ..stt.base import EngineError, SpeechEngine
from .events import EventSink, NullSink
from .state import SessionState

log = logging.getLogger("tilawah.control")

INTEGRITY_MESSAGE = "The Quran text file could not be verified. Please reinstall the application."
GENERIC_MESSAGE = "Something went wrong and the session was stopped. Please press Start again."
MIC_LOST_MESSAGE = "Microphone disconnected. Reconnect it to continue."


def default_capture_factory(cfg: Config) -> AudioCapture:
    return AudioCapture(cfg.input_device, cfg.sample_rate, cfg.frame_ms)


class SessionController:
    def __init__(
        self,
        repo: ReferenceRepository,
        settings: SettingsStore,
        engine: SpeechEngine,
        sink: Optional[EventSink] = None,
        capture_factory: Callable[[Config], object] = default_capture_factory,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.repo = repo
        self.settings = settings
        self.engine = engine
        self.sink: EventSink = sink or NullSink()
        self.capture_factory = capture_factory
        self.clock = clock

        self.state = SessionState()
        self._stop = threading.Event()
        self._check_now = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._engine_ready = threading.Event()
        self._engine_error: Optional[str] = None
        self._preload_thread: Optional[threading.Thread] = None
        self._preload_guard = threading.Lock()

    # ------------------------------------------------------------- reporting
    def _emit(self, name: str, *args) -> None:
        try:
            getattr(self.sink, name)(*args)
        except Exception:  # a faulty listener must not stop the session
            log.exception("event listener failed: %s", name)

    def _set_state(self, name: StateName, info: str = "") -> None:
        self.state.name = name
        self._emit("state_changed", name, info)

    @property
    def state_name(self) -> StateName:
        return self.state.name

    @property
    def engine_ready(self) -> bool:
        return self._engine_ready.is_set()

    # ---------------------------------------------------------------- engine
    def preload_engine(self) -> None:
        """Load the speech model on a background thread (once)."""
        with self._preload_guard:
            if self._preload_thread is not None or self._engine_ready.is_set():
                return
            self._preload_thread = threading.Thread(target=self._preload, name="model-loader", daemon=True)
            self._preload_thread.start()

    def _preload(self) -> None:
        self._emit("engine_loading")
        try:
            if not self.engine.loaded:
                self.engine.load()
            self._engine_error = None
            self._engine_ready.set()
            self._emit("engine_ready")
        except EngineError as exc:
            self._engine_error = str(exc)
            self._emit("error_raised", str(exc))
        except Exception:
            log.exception("speech model failed to load")
            self._engine_error = "The speech model is missing. Run the setup to download it."
            self._emit("error_raised", self._engine_error)
        finally:
            self._preload_thread = None

    # ----------------------------------------------------------------- start
    def start(self, request: SessionRequest) -> None:
        if self._thread is not None and self._thread.is_alive():
            return  # a session is already running
        self.state.reset()
        self._stop.clear()
        self._check_now.clear()
        self.state.request = request
        self._set_state(StateName.LOADING)
        if not self._engine_ready.is_set() and self._preload_thread is None:
            self.preload_engine()
        self._thread = threading.Thread(target=self._run, args=(request,), name="session-worker", daemon=True)
        self._thread.start()

    def check_now(self) -> None:
        """Ask the worker to evaluate the current verse utterance immediately."""
        self._check_now.set()

    def stop(self, timeout: float = 8.0) -> None:
        """Stop the session (or leave the completed screen) and return to IDLE."""
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout)
        self._thread = None
        if self.state.name != StateName.IDLE:
            self.state.reset()
            self._emit("state_changed", StateName.IDLE, "")

    def shutdown(self) -> None:
        self.stop()

    def resume_request(self) -> Optional[SessionRequest]:
        """Request that continues from the saved verse to the end of that surah."""
        pos = self.settings.get_last_position()
        if pos is None:
            return None
        surah_id, verse = pos
        try:
            surah = self.repo.get_surah(surah_id)
        except (ValueError, Exception):
            return None
        if not 1 <= verse <= surah.verse_count:
            return None
        return SessionRequest(surah_id, verse, surah.verse_count)

    # ------------------------------------------------------------ the session
    def _run(self, request: SessionRequest) -> None:
        capture = None
        st = self.state
        try:
            cfg = self.settings.config()
            if not self.repo.verify_integrity():
                self._fail(INTEGRITY_MESSAGE)
                return
            try:
                words = self.repo.load_words(request.surah_id, request.from_verse, request.to_verse)
            except ValueError as exc:
                self._fail(str(exc))
                return
            if not self._wait_for_engine():
                if not self._stop.is_set():
                    self._fail(self._engine_error or "The speech model is missing. Run the setup to download it.")
                return
            capture = self.capture_factory(cfg)
            try:
                capture.start()
            except AudioCaptureError as exc:
                self._fail(str(exc))
                return

            st.words = words
            st.position = 0
            st.mistake = None
            seq, starts = opening_sequence(request.surah_id, request.from_verse, cfg.allow_opening_phrases)
            st.opening_seq, st.opening_starts = seq, starts
            self._emit("words_loaded", words)
            self._set_state(StateName.LISTENING)
            log.info("session started: surah %s verses %s-%s (%d words)",
                     request.surah_id, request.from_verse, request.to_verse, len(words))
            self._loop(st, capture, cfg)
        except Exception:
            log.exception("session crashed")
            self._fail(GENERIC_MESSAGE)
        finally:
            if capture is not None:
                try:
                    capture.stop()
                except Exception:
                    pass
            self._save_resume()
            if st.name not in (StateName.COMPLETED, StateName.IDLE) and not self._stop.is_set():
                # the loop ended without stop or completion (should not happen); leave cleanly
                self.state.reset()
                self._emit("state_changed", StateName.IDLE, "")
            log.info("session ended")

    def _wait_for_engine(self) -> bool:
        while not self._stop.is_set():
            if self._engine_ready.wait(0.1):
                return True
            if self._engine_error is not None and self._preload_thread is None:
                return False
        return False

    def _fail(self, message: str) -> None:
        log.warning("session failed: %s", message)
        self.state.reset()  # first, so the interface already sees IDLE when it gets the message
        self._emit("error_raised", message)
        self._emit("state_changed", StateName.IDLE, "")

    def _save_resume(self) -> None:
        st = self.state
        if st.request is None or not st.words:
            return
        verse = st.current_verse()
        if verse is None:
            return
        try:
            self.settings.set_last_position(st.request.surah_id, verse)
        except OSError:
            log.warning("could not save the last position")

    # ------------------------------------------------------------------ loop
    def _loop(self, st: SessionState, cap, cfg: Config) -> None:
        gate = SpeechGate(cfg.gate_threshold, cfg.gate_hangover_ms, cfg.frame_ms)
        evaluator = VerseEvaluator(
            WordAligner(cfg.sim_threshold), cfg.conf_min, cfg.verse_sim_threshold
        )
        frame_s = cfg.frame_ms / 1000.0
        min_voiced_s = max(0.25, frame_s)
        pre_roll: Deque[np.ndarray] = deque(maxlen=max(1, round(0.5 / frame_s)))
        utterance: List[np.ndarray] = []
        recording = False
        voiced_s = 0.0
        silence_s = 0.0

        while not self._stop.is_set():
            if cap.failed():
                if not self._pause_until_mic_returns(st, cap, gate):
                    return
                utterance.clear()
                pre_roll.clear()
                recording = False
                voiced_s = silence_s = 0.0
                self._check_now.clear()
                continue

            frame = cap.get_frame(timeout=0.15)
            frames = [frame] if frame is not None else []
            drain = getattr(cap, "drain_frames", None)
            if drain is not None:
                frames.extend(drain())
            if frames:
                self._emit("level_changed", cap.level())
                for f in frames:
                    gate.is_speech(f)
                    if not recording:
                        if gate.voiced:
                            recording = True
                            utterance.extend(pre_roll)
                            utterance.append(f)
                            pre_roll.clear()
                            voiced_s = frame_s
                            silence_s = 0.0
                        else:
                            pre_roll.append(f)
                    else:
                        utterance.append(f)
                        if gate.voiced:
                            voiced_s += frame_s
                            silence_s = 0.0
                        else:
                            silence_s += frame_s

            if not recording:
                self._check_now.clear()
                continue

            utterance_s = len(utterance) * frame_s
            manual = self._check_now.is_set()
            auto_done = voiced_s >= min_voiced_s and silence_s >= cfg.verse_pause_s
            hit_cap = utterance_s >= cfg.max_verse_s
            if not (manual or auto_done or hit_cap):
                continue

            self._check_now.clear()
            audio = np.concatenate(utterance).astype(np.float32, copy=False)
            utterance.clear()
            pre_roll.clear()
            recording = False
            voiced_s = silence_s = 0.0
            gate.reset()

            self._emit("state_changed", st.name, "checking")
            try:
                heard = self.engine.transcribe(audio, cfg.sample_rate)
            except Exception:  # skip this utterance and keep listening (NFR-4.3)
                log.exception("speech recognition failed for one verse; skipped")
                self._emit("state_changed", st.name, "")
                continue

            decision = evaluator.evaluate_verse(st, heard)
            log.debug("verse %.2fs words=%d decision=%s", utterance_s, len(heard), decision.kind.value)
            self._apply(decision, st, cap)
            if st.name == StateName.COMPLETED:
                return

    def _apply(self, d: Decision, st: SessionState, cap) -> None:
        if d.kind == DecisionKind.ADVANCE:
            if st.name == StateName.LOCKED:
                st.unlock()
                self._emit("mistake_cleared")
                log.info("lock released")
            old = st.position
            st.advance(d.advance_by)
            for idx in range(old, st.position):
                self._emit("word_confirmed", idx)
            if st.position >= len(st.words):
                self._set_state(StateName.COMPLETED)
                self._emit("session_completed")
                log.info("session completed")
            else:
                self._set_state(StateName.LISTENING, "")
        elif d.kind == DecisionKind.MISTAKE and d.mistake is not None:
            self._lock(st, d.mistake, cap)
        else:
            # Noise or opening phrase only: clear "checking" indicator without changing state
            self._emit("state_changed", st.name, "")

    def _lock(self, st: SessionState, mistake: Mistake, cap) -> None:
        st.lock(mistake)
        drain = getattr(cap, "drain_frames", None)
        if drain is not None:
            drain()
        log.info("locked: %s at word %d", mistake.kind.value, mistake.e_idx)
        self._emit("mistake_confirmed", mistake)
        self._emit("state_changed", StateName.LOCKED, mistake.kind.value)

    def _pause_until_mic_returns(self, st, cap, gate) -> bool:
        """PAUSED state (SDS 4.4). Returns False if the user stopped meanwhile."""
        previous = st.name
        st.resume_state = previous
        self._set_state(StateName.PAUSED, MIC_LOST_MESSAGE)
        log.warning("microphone lost; session paused")
        while not self._stop.is_set():
            if self._stop.wait(0.5):
                break
            try:
                cap.start()
            except AudioCaptureError:
                continue
            if not cap.failed():
                gate.reset()
                self._set_state(previous)
                log.info("microphone back; session resumed")
                return True
        return False
