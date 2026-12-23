"""Main window: hosts the two screens and connects them to the controller."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtWidgets import QMainWindow, QStackedWidget

from ..control import SessionController
from ..models import Mistake, SessionRequest, StateName
from .bridge import ControllerBridge
from .recitation_view import RecitationView
from .selection_view import SelectionView
from .sound import SoundPlayer

STATUS_LOADING = "Loading speech model..."
STATUS_READY = "Speech model ready"


class MainWindow(QMainWindow):
    def __init__(self, controller: SessionController, bridge: ControllerBridge, sound: SoundPlayer,
                 blocked_message: Optional[str] = None):
        super().__init__()
        self.controller = controller
        self.bridge = bridge
        self.sound = sound
        self.setWindowTitle("Tilawah Guide")
        self.resize(1024, 640)
        self.setMinimumSize(800, 500)

        self.selection = SelectionView()
        self.recitation = RecitationView()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.selection)
        self.stack.addWidget(self.recitation)
        self.setCentralWidget(self.stack)
        self._stopping = False

        try:
            self.selection.populate(controller.repo.list_surahs())
        except Exception:
            blocked_message = blocked_message or "The Quran text file could not be verified. Please reinstall the application."
        if blocked_message:
            self.selection.set_blocked(True)
            self.selection.show_error(blocked_message)
        self.selection.set_engine_status(STATUS_READY if controller.engine_ready else STATUS_LOADING,
                                         controller.engine_ready)
        self.refresh_resume()

        # screen -> controller
        self.selection.start_requested.connect(self._start)
        self.selection.resume_requested.connect(self._resume)
        self.recitation.check_clicked.connect(self.controller.check_now)
        self.recitation.stop_clicked.connect(self._leave_session)
        self.recitation.back_clicked.connect(self._leave_session)
        # controller -> screens (queued across threads)
        b = bridge
        b.sig_engine_loading.connect(lambda: self.selection.set_engine_status(STATUS_LOADING, False))
        b.sig_engine_ready.connect(lambda: self._engine_ready())
        b.sig_words.connect(self.recitation.show_words)
        b.sig_word.connect(self.recitation.on_word_confirmed)
        b.sig_mistake.connect(self._on_mistake)
        b.sig_cleared.connect(self.recitation.on_cleared)
        b.sig_level.connect(self.recitation.set_level)
        b.sig_state.connect(self._on_state)
        b.sig_error.connect(self._on_error)
        b.sig_stopped.connect(self._on_stopped)

    # ------------------------------------------------------------ navigation
    def show_selection(self) -> None:
        self.stack.setCurrentWidget(self.selection)

    def show_recitation(self) -> None:
        self.recitation.reset()
        self.stack.setCurrentWidget(self.recitation)

    def refresh_resume(self) -> None:
        req = self.controller.resume_request()
        label = None
        if req is not None:
            surah = self.controller.repo.get_surah(req.surah_id)
            label = f"{surah.name_en} {req.from_verse}"
        self.selection.set_resume(label)

    # ----------------------------------------------------------------- actions
    def _engine_ready(self) -> None:
        self.selection.set_engine_status(STATUS_READY, True)

    def _start(self, request: SessionRequest) -> None:
        self._stopping = False
        self.show_recitation()
        try:
            surah = self.controller.repo.get_surah(request.surah_id)
            self.recitation.set_session_title(surah.name_en, surah.name_ar, request.from_verse, request.to_verse)
        except Exception:
            self.recitation.set_session_title(f"Surah {request.surah_id}", "", request.from_verse, request.to_verse)
        self.controller.start(request)

    def _resume(self) -> None:
        req = self.controller.resume_request()
        if req is not None:
            self._start(req)

    def _leave_session(self) -> None:
        if self._stopping:
            return
        self._stopping = True
        self.bridge.stop_async(self.controller)

    def _on_stopped(self) -> None:
        self._stopping = False
        self.refresh_resume()
        self.show_selection()

    # ------------------------------------------------------------------ events
    def _on_mistake(self, mistake: Mistake) -> None:
        self.recitation.on_mistake(mistake)
        self.sound.play_error()

    def _on_state(self, state: StateName, info: str) -> None:
        self.recitation.on_state(state, info)
        if state == StateName.IDLE and self.stack.currentWidget() is self.recitation and not self._stopping:
            # the session ended by itself (for example a start-up error): go back to the selection screen
            self.refresh_resume()
            self.show_selection()

    def _on_error(self, message: str) -> None:
        self.selection.show_error(message)
        if self.stack.currentWidget() is self.recitation and self.controller.state_name == StateName.IDLE:
            self.refresh_resume()
            self.show_selection()
        if "speech model" in message.lower():
            self.selection.set_engine_status(message, False)

    def closeEvent(self, event) -> None:  # noqa: N802
        try:
            self.controller.shutdown()
        finally:
            super().closeEvent(event)
