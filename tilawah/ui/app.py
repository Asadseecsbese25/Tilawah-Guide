"""Application start-up."""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import List, Optional

from .. import __version__, paths
from ..control import INTEGRITY_MESSAGE, SessionController
from ..data import ReferenceRepository, SettingsStore


def setup_logging(level: int = logging.INFO) -> None:
    """Log to a local file. Events and timings only: never audio or recognised text (NFR-5.1)."""
    try:
        paths.user_data_dir().mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = logging.handlers.RotatingFileHandler(
            paths.log_path(), maxBytes=500_000, backupCount=2, encoding="utf-8"
        )
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(handler)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="tilawah", description="Tilawah Guide: Quran recitation checker")
    ap.add_argument("--settings", type=Path, default=None, help="path of settings.json")
    ap.add_argument("--db", type=Path, default=None, help="path of quran_ref.db")
    ap.add_argument("--debug", action="store_true", help="log more detail (still no audio or text)")
    ap.add_argument("--demo", action="store_true",
                    help="demo mode: a simulated reciter and microphone (no model, no sound card)")
    ap.add_argument("--version", action="version", version=f"Tilawah Guide {__version__}")
    return ap.parse_args(argv)


def build_controller(args, sink):
    from ..stt import VerseDemoEngine, create_engine

    settings = SettingsStore(args.settings or paths.default_settings_path())
    repo = ReferenceRepository(args.db or paths.default_db_path())
    if getattr(args, "demo", False):
        from ..audio import SimulatedCapture

        holder = {}
        engine = VerseDemoEngine(lambda: holder["c"], {5: "wrong"})
        controller = SessionController(
            repo, settings, engine, sink,
            capture_factory=lambda c: SimulatedCapture(c.sample_rate, c.frame_ms, interval_s=c.frame_ms / 1000.0),
        )
        holder["c"] = controller
        return controller
    engine = create_engine(settings.config())
    return SessionController(repo, settings, engine, sink)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    setup_logging(logging.DEBUG if args.debug else logging.INFO)

    from PyQt6.QtWidgets import QApplication

    from .bridge import ControllerBridge
    from .main_window import MainWindow
    from .sound import SoundPlayer
    from .theme import apply_theme

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Tilawah Guide")
    apply_theme(app)

    bridge = ControllerBridge()
    controller = build_controller(args, bridge)
    blocked = None if controller.repo.verify_integrity() else INTEGRITY_MESSAGE
    window = MainWindow(controller, bridge, SoundPlayer(paths.default_error_sound()), blocked)
    if args.demo:
        window.setWindowTitle("Tilawah Guide (demo mode: simulated reciter)")
    window.show()
    controller.preload_engine()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
