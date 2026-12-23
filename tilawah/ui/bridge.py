"""Turns controller events (worker thread) into Qt signals (GUI thread)."""

from __future__ import annotations

import threading

from PyQt6.QtCore import QObject, pyqtSignal

from ..models import Mistake, StateName


class ControllerBridge(QObject):
    sig_state = pyqtSignal(object, str)
    sig_words = pyqtSignal(object)
    sig_word = pyqtSignal(int)
    sig_mistake = pyqtSignal(object)
    sig_cleared = pyqtSignal()
    sig_level = pyqtSignal(float)
    sig_completed = pyqtSignal()
    sig_error = pyqtSignal(str)
    sig_engine_loading = pyqtSignal()
    sig_engine_ready = pyqtSignal()
    sig_stopped = pyqtSignal()

    # --- EventSink methods (called from the worker threads) -----------------
    def state_changed(self, state: StateName, info: str = "") -> None:
        self.sig_state.emit(state, info)

    def words_loaded(self, words) -> None:
        self.sig_words.emit(list(words))

    def word_confirmed(self, idx: int) -> None:
        self.sig_word.emit(idx)

    def mistake_confirmed(self, mistake: Mistake) -> None:
        self.sig_mistake.emit(mistake)

    def mistake_cleared(self) -> None:
        self.sig_cleared.emit()

    def level_changed(self, level: float) -> None:
        self.sig_level.emit(level)

    def session_completed(self) -> None:
        self.sig_completed.emit()

    def error_raised(self, message: str) -> None:
        self.sig_error.emit(message)

    def engine_loading(self) -> None:
        self.sig_engine_loading.emit()

    def engine_ready(self) -> None:
        self.sig_engine_ready.emit()

    # --- used by the GUI ------------------------------------------------------
    def stop_async(self, controller) -> None:
        """Stop the session without freezing the window; emits sig_stopped when done."""

        def work() -> None:
            try:
                controller.stop()
            finally:
                self.sig_stopped.emit()

        threading.Thread(target=work, name="stopper", daemon=True).start()
