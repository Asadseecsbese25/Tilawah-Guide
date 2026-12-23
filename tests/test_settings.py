import json

import pytest

from tilawah.config import Config
from tilawah.data import SettingsStore


def test_defaults_when_the_file_is_missing(tmp_path):
    s = SettingsStore(tmp_path / "s.json")
    assert s.get_last_position() is None
    assert s.config() == Config()
    assert not (tmp_path / "s.json").exists()  # nothing is written until something changes


def test_last_position_round_trip(tmp_path):
    p = tmp_path / "sub" / "s.json"
    s = SettingsStore(p)
    s.set_last_position(55, 12)
    assert SettingsStore(p).get_last_position() == (55, 12)
    s.set_last_position(None, None)
    assert SettingsStore(p).get_last_position() is None
    assert [f.name for f in p.parent.iterdir()] == ["s.json"]  # no temporary files left


@pytest.mark.parametrize("raw", ["", "not json", "[1, 2]", "null", '{"hop_s": "fast"}'])
def test_garbage_falls_back_to_defaults(tmp_path, raw):
    p = tmp_path / "s.json"
    p.write_text(raw, encoding="utf-8")
    assert SettingsStore(p).config() == Config()


def test_values_are_checked_and_clamped(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({
        "hop_s": 0.0, "persist_k": 0, "conf_min": 1.5, "sim_threshold": 0.9, "lookahead": 8,
        "model_size": 5, "allow_opening_phrases": "yes", "last_surah": True, "last_verse": -1,
        "window_s": True, "unknown_key": 1, "input_device": [1],
    }), encoding="utf-8")
    s = SettingsStore(p)
    c = s.config()
    d = Config()
    assert c.hop_s == d.hop_s and c.persist_k == d.persist_k and c.conf_min == d.conf_min  # out of range
    assert c.sim_threshold == 0.9 and c.lookahead == 8                                       # valid
    assert c.model_size == d.model_size and c.allow_opening_phrases == d.allow_opening_phrases
    assert c.window_s == d.window_s and c.input_device is None
    assert s.get_last_position() is None and "unknown_key" not in s.values


def test_only_allowed_keys_are_ever_written(tmp_path):
    p = tmp_path / "s.json"
    s = SettingsStore(p)
    s.set_last_position(1, 3)
    assert set(json.loads(p.read_text(encoding="utf-8"))) == set(Config.names()) | {"last_surah", "last_verse"}


def test_config_derived_sizes():
    c = Config()
    assert c.window_frames == 24 and c.frame_samples == 4000
