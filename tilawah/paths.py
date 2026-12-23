"""Locations of the application files."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def app_root() -> Path:
    """Folder that holds `assets/` and `models/` (the project folder)."""
    override = os.environ.get("TILAWAH_HOME")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1]


def assets_dir() -> Path:
    return app_root() / "assets"


def models_dir() -> Path:
    return app_root() / "models"


def default_db_path() -> Path:
    return assets_dir() / "quran_ref.db"


def default_error_sound() -> Path:
    return assets_dir() / "error.wav"


def user_data_dir() -> Path:
    """Per-user folder for settings and the log file (no admin rights needed)."""
    override = os.environ.get("TILAWAH_DATA")
    if override:
        return Path(override)
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "TilawahGuide"


def default_settings_path() -> Path:
    return user_data_dir() / "settings.json"


def log_path() -> Path:
    return user_data_dir() / "tilawah.log"
