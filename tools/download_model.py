#!/usr/bin/env python3
"""Download a speech model once, so the application can then run fully offline.

    python tools/download_model.py            # the default size from settings (base)
    python tools/download_model.py small      # a larger, more accurate model (slower)

The model is stored in models/faster-whisper-<size>. This is the only step
that needs the internet.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tilawah import paths  # noqa: E402


def main() -> int:
    size = sys.argv[1] if len(sys.argv) > 1 else "base"
    try:
        from faster_whisper.utils import available_models, download_model
    except ImportError:
        print("faster-whisper is not installed. Run:  pip install -r requirements.txt")
        return 1
    if size not in available_models():
        print(f"Unknown model size '{size}'. Choose one of: {', '.join(available_models())}")
        return 1
    out = paths.models_dir() / f"faster-whisper-{size}"
    out.mkdir(parents=True, exist_ok=True)
    print(f"Downloading '{size}' to {out} (needs internet, about 150 MB for base)...")
    try:
        download_model(size, output_dir=str(out))
    except Exception as exc:  # network or disk problem
        print(f"Download failed: {type(exc).__name__}: {exc}")
        return 1
    print("Done. Set \"model_size\": \"%s\" in settings.json if you chose a size other than base." % size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
