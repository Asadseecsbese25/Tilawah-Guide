"""The short sound that plays when a mistake is confirmed."""

from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QApplication

log = logging.getLogger(__name__)


class SoundPlayer:
    def __init__(self, wav_path: Path):
        self._effect = None
        try:
            from PyQt6.QtMultimedia import QSoundEffect

            if Path(wav_path).is_file():
                self._effect = QSoundEffect()
                self._effect.setSource(QUrl.fromLocalFile(str(Path(wav_path).resolve())))
                self._effect.setVolume(0.8)
        except Exception as exc:  # multimedia not available: fall back to the system beep
            log.warning("sound effect unavailable (%s)", type(exc).__name__)
            self._effect = None

    def play_error(self) -> None:
        if self._effect is not None:
            self._effect.play()
        else:
            QApplication.beep()
