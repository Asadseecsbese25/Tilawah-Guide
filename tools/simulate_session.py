#!/usr/bin/env python3
"""Run a whole session without a microphone or a model (a pretend reciter).

    python tools/simulate_session.py --surah 55 --mistake wrong --at 10

Prints the events the interface would receive. Useful to check the matching
logic and the progress lock on any surah.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tilawah import paths  # noqa: E402
from tilawah.audio import SimulatedCapture  # noqa: E402
from tilawah.control import RecordingSink, SessionController  # noqa: E402
from tilawah.data import ReferenceRepository, SettingsStore  # noqa: E402
from tilawah.models import SessionRequest  # noqa: E402
from tilawah.stt import VerseDemoEngine  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--surah", type=int, default=1, choices=[1, 55, 114])
    ap.add_argument("--from-verse", type=int, default=1)
    ap.add_argument("--to-verse", type=int, default=0, help="0 = end of the surah")
    ap.add_argument("--mistake", choices=["none", "wrong", "missing", "extra", "order"], default="wrong")
    ap.add_argument("--at", type=int, default=4, help="index of the word where the mistake happens")
    ap.add_argument("--timeout", type=float, default=60.0)
    args = ap.parse_args()

    repo = ReferenceRepository(paths.default_db_path())
    surah = repo.get_surah(args.surah)
    to_verse = args.to_verse or surah.verse_count
    with tempfile.TemporaryDirectory() as tmp:
        settings = SettingsStore(Path(tmp) / "settings.json")
        settings.values["hop_s"] = 0.1
        sink = RecordingSink()
        holder = {}
        injections = {} if args.mistake == "none" else {args.at: args.mistake}
        engine = VerseDemoEngine(lambda: holder["c"], injections)
        ctrl = SessionController(
            repo, settings, engine, sink,
            capture_factory=lambda c: SimulatedCapture(c.sample_rate, c.frame_ms, interval_s=0.02),
        )
        holder["c"] = ctrl
        done = __import__("threading").Event()
        orig = sink.session_completed
        sink.session_completed = lambda: (orig(), done.set())
        ctrl.preload_engine()
        ctrl.start(SessionRequest(args.surah, args.from_verse, to_verse))
        ok = done.wait(args.timeout)
        ctrl.stop()
    words = 0
    for e in sink.events:
        if e[0] == "word":
            words += 1
        elif e[0] == "mistake":
            m = e[1]
            print(f"  after {words} words confirmed: MISTAKE {m.kind.value} at word {m.e_idx} (expected '{m.expected}')")
        elif e[0] == "cleared":
            print("  lock released")
        elif e[0] == "state":
            print(f"  state: {e[1].value}")
        elif e[0] == "error":
            print(f"  ERROR: {e[1]}")
    print(f"{'Completed' if ok else 'Did not complete'}: {words} words confirmed.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
