"""settings.json: the last surah and verse reached, and the tuning constants.

Nothing else is stored (no audio, no recognised text, no mistake history:
SRS FR-7.5). The file is written to a temporary file and then renamed so a
crash cannot leave a broken file (SDS 7.3).
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from ..config import Config

log = logging.getLogger(__name__)

# (type, minimum, maximum) for numeric keys; None means "no limit".
_LIMITS: Dict[str, Tuple[type, Optional[float], Optional[float]]] = {
    "cpu_threads": (int, 0, 64),
    "beam_size": (int, 1, 10),
    "sample_rate": (int, 8000, 48000),
    "frame_ms": (int, 50, 1000),
    "window_s": (float, 1.0, 30.0),
    "hop_s": (float, 0.1, 5.0),
    "stable_gap_s": (float, 0.0, 3.0),
    "gate_threshold": (float, 0.0005, 0.5),
    "gate_hangover_ms": (int, 0, 3000),
    "verse_pause_s": (float, 0.2, 5.0),
    "max_verse_s": (float, 5.0, 30.0),
    "lookback": (int, 0, 100),
    "lookahead": (int, 1, 100),
    "sim_threshold": (float, 0.5, 1.0),
    "verse_sim_threshold": (float, 0.7, 1.0),
    "conf_min": (float, 0.0, 1.0),
    "persist_k": (int, 1, 10),
}
_STRINGS = ("model_size", "model_path", "compute_type", "language")


class SettingsStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.values: Dict[str, Any] = {}
        self.load()

    # ------------------------------------------------------------------ load
    def load(self) -> None:
        defaults = Config().to_dict()
        defaults.update({"last_surah": None, "last_verse": None})
        values = dict(defaults)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("settings file is not a JSON object")
        except FileNotFoundError:
            raw = {}
        except (OSError, ValueError) as exc:  # includes JSON errors
            log.warning("settings file unreadable (%s); using defaults", type(exc).__name__)
            raw = {}
        for key, value in raw.items():
            if key in defaults:
                values[key] = self._clean(key, value, defaults[key])
        self.values = values

    @staticmethod
    def _clean(key: str, value: Any, default: Any) -> Any:
        if key in _LIMITS:
            typ, lo, hi = _LIMITS[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return default
            value = typ(value)
            if lo is not None and value < lo:
                return default
            if hi is not None and value > hi:
                return default
            return value
        if key in _STRINGS:
            return value if isinstance(value, str) else default
        if key == "allow_opening_phrases":
            return value if isinstance(value, bool) else default
        if key == "input_device":
            if value is None or (isinstance(value, (int, str)) and not isinstance(value, bool)):
                return value
            return default
        if key in ("last_surah", "last_verse"):
            if value is None or (isinstance(value, int) and not isinstance(value, bool) and value >= 1):
                return value
            return default
        return default

    # ---------------------------------------------------------------- config
    def config(self) -> Config:
        names = Config.names()
        return Config(**{k: v for k, v in self.values.items() if k in names})

    # ---------------------------------------------------------------- resume
    def get_last_position(self) -> Optional[Tuple[int, int]]:
        s, v = self.values.get("last_surah"), self.values.get("last_verse")
        if s is None or v is None:
            return None
        return int(s), int(v)

    def set_last_position(self, surah_id: Optional[int], verse_no: Optional[int]) -> None:
        self.values["last_surah"] = surah_id
        self.values["last_verse"] = verse_no
        self.save()

    # ------------------------------------------------------------------ save
    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix="settings-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.values, fh, ensure_ascii=False, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
