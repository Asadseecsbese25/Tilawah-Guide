#!/usr/bin/env python3
"""Check that everything needed is in place.  Run it before the first start.

    python tools/check_setup.py              # packages, reference text, microphone list
    python tools/check_setup.py --mic        # also record 3 s and show the level
    python tools/check_setup.py --model      # also load the speech model and test it

With --mic --model the words heard in the 3 s recording are printed here, on
your screen only; nothing is saved.
"""

from __future__ import annotations

import argparse
import importlib
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tilawah import paths  # noqa: E402

OK, BAD = "[ok]  ", "[FAIL]"


def check_packages() -> bool:
    good = True
    print(f"Python {sys.version.split()[0]}")
    if sys.version_info < (3, 10):
        print(BAD, "Python 3.10 or later is needed")
        good = False
    for mod in ("numpy", "PyQt6.QtWidgets", "sounddevice", "faster_whisper"):
        try:
            importlib.import_module(mod)
            print(OK, mod)
        except Exception as exc:
            print(BAD, mod, "->", f"{type(exc).__name__}: {exc}")
            good = False
    return good


def check_reference() -> bool:
    from tilawah.data import ReferenceRepository

    repo = ReferenceRepository(paths.default_db_path())
    problems = repo.integrity_problems()
    if problems:
        print(BAD, "reference text:", "; ".join(problems))
        return False
    surahs = ", ".join(f"{s.name_en} ({s.verse_count})" for s in repo.list_surahs())
    print(OK, "reference text verified:", surahs)
    return True


def check_audio(record: bool) -> bool:
    try:
        import sounddevice as sd

        devices = [d for d in sd.query_devices() if d["max_input_channels"] > 0]
    except Exception as exc:
        print(BAD, "audio:", f"{type(exc).__name__}: {exc}")
        return False
    if not devices:
        print(BAD, "no microphone found")
        return False
    print(OK, "microphones:", "; ".join(d["name"] for d in devices))
    if record:
        import numpy as np

        from tilawah.audio import rms

        print("      Recording 3 s: speak now...")
        data = sd.rec(int(3 * 16000), samplerate=16000, channels=1, dtype="float32")
        sd.wait()
        data = data[:, 0]
        frames = [data[i:i + 4000] for i in range(0, len(data) - 3999, 4000)]
        levels = [rms(f) for f in frames]
        print("      level per 0.25 s:", " ".join(f"{v:.3f}" for v in levels))
        print("      speech-gate threshold is 0.008: frames above it count as speech.")
        check_audio.recording = data.astype(np.float32)
    return True


def check_model(use_recording: bool) -> bool:
    from tilawah.stt import create_engine
    from tilawah.data import SettingsStore

    cfg = SettingsStore(paths.default_settings_path()).config()
    engine = create_engine(cfg)
    print("      Loading the speech model (the first time this downloads it; needs internet)...")
    t0 = time.time()
    try:
        engine.load()
    except Exception as exc:
        print(BAD, "speech model:", exc)
        return False
    print(OK, f"speech model loaded in {time.time() - t0:.1f} s")
    rec = getattr(check_audio, "recording", None)
    if use_recording and rec is not None:
        t0 = time.time()
        words = engine.transcribe(rec, 16000)
        print(f"      transcribed 3 s in {time.time() - t0:.2f} s (target: under 0.6 s for a 6 s window)")
        for w in words:
            print(f"      {w.text}   conf {w.conf:.2f}")
        if not words:
            print("      (no words heard)")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mic", action="store_true")
    ap.add_argument("--model", action="store_true")
    args = ap.parse_args()
    results = [check_packages(), check_reference(), check_audio(args.mic)]
    if args.model:
        results.append(check_model(args.mic))
    print("\nAll checks passed." if all(results) else "\nSome checks failed (see above).")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
