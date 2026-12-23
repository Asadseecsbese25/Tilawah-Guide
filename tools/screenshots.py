#!/usr/bin/env python3
"""Save screenshots of the screens (demo mode, no microphone needed): docs/screens/*.png"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if sys.platform != "win32":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("TILAWAH_DATA", tempfile.mkdtemp())

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from tilawah import paths  # noqa: E402
from tilawah.ui.app import build_controller  # noqa: E402
from tilawah.ui.bridge import ControllerBridge  # noqa: E402
from tilawah.ui.main_window import MainWindow  # noqa: E402
from tilawah.ui.sound import SoundPlayer  # noqa: E402
from tilawah.ui.theme import apply_theme  # noqa: E402
from tilawah.ui.verse_view import WordStyle  # noqa: E402

OUT = ROOT / "docs" / "screens"


def pump(app, cond, timeout=40.0):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    apply_theme(app)
    with tempfile.TemporaryDirectory() as tmp:
        args = SimpleNamespace(settings=Path(tmp) / "s.json", db=None, demo=True)
        bridge = ControllerBridge()
        ctrl = build_controller(args, bridge)
        ctrl.settings.values["hop_s"] = 0.25
        win = MainWindow(ctrl, bridge, SoundPlayer(paths.default_error_sound()))
        win.setWindowTitle("Tilawah Guide")
        win.resize(1024, 640)
        win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        win.show()
        ctrl.preload_engine()
        pump(app, lambda: ctrl.engine_ready)
        app.processEvents()
        win.grab().save(str(OUT / "1_selection.png"))

        # the surah drop-down while open (the popup is its own window, so paste it onto the screen)
        box = win.selection.surah_box
        box.showPopup()
        app.processEvents()
        time.sleep(0.2)
        app.processEvents()
        shot = win.grab()
        popup = box.view().window()
        from PyQt6.QtGui import QPainter  # noqa: E402

        painter = QPainter(shot)
        painter.drawPixmap(win.mapFromGlobal(popup.mapToGlobal(popup.rect().topLeft())), popup.grab())
        painter.end()
        shot.save(str(OUT / "7_surah_dropdown.png"))
        box.hidePopup()
        app.processEvents()

        win.selection.surah_box.setCurrentIndex(0)
        QTest.mouseClick(win.selection.start_btn, Qt.MouseButton.LeftButton)
        vv = win.recitation.verse_view
        pump(app, lambda: sum(vv.style_of(i) == WordStyle.CORRECT for i in range(len(vv._words))) >= 3)
        win.grab().save(str(OUT / "2_listening.png"))
        pump(app, lambda: vv.error_index() is not None)
        time.sleep(0.2)
        app.processEvents()
        win.grab().save(str(OUT / "3_mistake_locked.png"))
        pump(app, lambda: "Completed" in win.recitation.banner.text())
        app.processEvents()
        win.grab().save(str(OUT / "4_completed.png"))
        QTest.mouseClick(win.recitation.back_btn, Qt.MouseButton.LeftButton)
        pump(app, lambda: win.stack.currentWidget() is win.selection)
        win.grab().save(str(OUT / "5_selection_with_resume.png"))

        win.selection.surah_box.setCurrentIndex(1)
        QTest.mouseClick(win.selection.start_btn, Qt.MouseButton.LeftButton)
        pump(app, lambda: sum(vv.style_of(i) == WordStyle.CORRECT for i in range(len(vv._words))) >= 60)
        win.grab().save(str(OUT / "6_ar_rahman.png"))
        ctrl.shutdown()
        win.close()
    print("saved to", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
