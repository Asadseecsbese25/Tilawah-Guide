#!/usr/bin/env python3
"""Write assets/error.wav: a short, soft two-tone alert (0.35 s, 16-bit mono)."""

import math
import struct
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets" / "error.wav"
    rate = 22050
    tones = [(440.0, 0.16), (330.0, 0.19)]
    frames = bytearray()
    for freq, length in tones:
        n = int(rate * length)
        for i in range(n):
            env = min(1.0, i / (0.01 * rate), (n - i) / (0.03 * rate))  # fade in and out: no clicks
            v = 0.45 * env * math.sin(2 * math.pi * freq * i / rate)
            frames += struct.pack("<h", int(v * 32767))
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
