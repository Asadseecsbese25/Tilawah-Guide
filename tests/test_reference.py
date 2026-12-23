import json
import shutil
import sqlite3
from collections import Counter
from pathlib import Path

import pytest

from tilawah import paths
from tilawah.data import IntegrityError, ReferenceRepository, compute_checksum
from tilawah.matching.normalizer import normalize_word

ROOT = Path(__file__).resolve().parents[1]


def test_surahs_and_verse_counts(repo):
    got = {s.surah_id: (s.name_en, s.verse_count) for s in repo.list_surahs()}
    assert got == {1: ("Al-Fatiha", 7), 55: ("Ar-Rahman", 78), 114: ("An-Nas", 6)}


def test_integrity_is_clean(repo):
    assert repo.integrity_problems() == [] and repo.verify_integrity()


def test_known_word_counts(surah_words):
    assert len(surah_words[1]) == 29   # Al-Fatiha has 29 words
    assert len(surah_words[114]) == 20  # An-Nas has 20 words
    per_verse = Counter(w.verse_no for w in surah_words[1])
    assert [per_verse[v] for v in range(1, 8)] == [4, 4, 2, 3, 4, 3, 9]


def test_ar_rahman_refrain_repeats_31_times(surah_words):
    verses = {}
    for w in surah_words[55]:
        verses.setdefault(w.verse_no, []).append(w.text_norm)
    counts = Counter(tuple(v) for v in verses.values())
    refrain, times = counts.most_common(1)[0]
    assert times == 31 and len(refrain) == 4


def test_words_are_in_order_and_complete(surah_words):
    for sid, words in surah_words.items():
        assert [w.surah_id for w in words] == [sid] * len(words)
        keys = [(w.verse_no, w.word_no) for w in words]
        assert keys == sorted(keys) and len(set(keys)) == len(keys)
        assert all(w.word_no >= 1 for w in words)


def test_text_matches_a_second_independent_source(surah_words):
    cross = json.loads((ROOT / "data_source" / "quranenc_uthmani_subset.json").read_text(encoding="utf-8"))
    for s in cross["surahs"]:
        mine = {}
        for w in surah_words[s["id"]]:
            mine.setdefault(w.verse_no, []).append(w.text_norm)
        for v in s["verses"]:
            assert mine[v["id"]] == [normalize_word(t) for t in v["text"].split()], (s["id"], v["id"])


def test_load_words_ranges(repo):
    assert len(repo.load_words(1, 1, 1)) == 4
    w = repo.load_words(55, 3, 4)
    assert {x.verse_no for x in w} == {3, 4}
    with pytest.raises(ValueError):
        repo.load_words(1, 0, 3)
    with pytest.raises(ValueError):
        repo.load_words(1, 5, 8)
    with pytest.raises(ValueError):
        repo.load_words(1, 4, 3)
    with pytest.raises(ValueError):
        repo.load_words(2, 1, 1)  # not a supported surah


def test_database_is_read_only(repo):
    conn = repo._connect()
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("UPDATE word SET text_norm = 'x'")


def test_stored_checksum_is_recomputed(repo):
    conn = repo._connect()
    verses = conn.execute("SELECT surah_id, verse_no, text_uthmani FROM verse").fetchall()
    stored = conn.execute("SELECT value FROM meta WHERE key='checksum'").fetchone()[0]
    assert compute_checksum(verses) == stored


@pytest.fixture
def copy_db(tmp_path):
    p = tmp_path / "quran_ref.db"
    shutil.copy(paths.default_db_path(), p)
    return p


def tamper(path, sql, args=()):
    c = sqlite3.connect(path)
    c.execute(sql, args)
    c.commit()
    c.close()


@pytest.mark.parametrize("sql", [
    "UPDATE verse SET text_uthmani = text_uthmani || 'ا' WHERE verse_id = 3",   # a changed verse
    "UPDATE word SET text_norm = 'خطا' WHERE word_id = 5",                      # a wrong matching form
    "UPDATE word SET text_uthmani = 'كلمة' WHERE word_id = 7",                  # a changed word
    "DELETE FROM word WHERE word_id = 10",                                      # a missing word
    "UPDATE meta SET value = 'x' WHERE key = 'checksum'",                       # a wrong checksum
    "UPDATE surah SET verse_count = 8 WHERE surah_id = 1",                      # a wrong verse count
    "DELETE FROM meta WHERE key = 'normalizer_version'",                        # built by a different version
])
def test_any_change_is_detected(copy_db, sql):
    assert ReferenceRepository(copy_db).verify_integrity()  # starts sound
    tamper(copy_db, sql)
    r = ReferenceRepository(copy_db)
    assert r.integrity_problems() and not r.verify_integrity()
    r.close()


def test_missing_and_garbage_files(tmp_path):
    r = ReferenceRepository(tmp_path / "nothing.db")
    with pytest.raises(IntegrityError):
        r.list_surahs()
    assert not r.verify_integrity()
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"this is not a database")
    r2 = ReferenceRepository(bad)
    assert not r2.verify_integrity()
    with pytest.raises(IntegrityError):
        r2.load_words(1, 1, 1)


def test_build_is_reproducible(tmp_path):
    import subprocess
    import sys

    out = tmp_path / "again.db"
    res = subprocess.run([sys.executable, str(ROOT / "tools" / "build_reference_db.py"), "--out", str(out)],
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    a = ReferenceRepository(out)
    b = ReferenceRepository(paths.default_db_path())
    sums = [r._connect().execute("SELECT value FROM meta WHERE key='checksum'").fetchone()[0] for r in (a, b)]
    assert sums[0] == sums[1]
    a.close()
    b.close()


def test_build_stops_when_the_two_sources_disagree(tmp_path):
    import subprocess
    import sys

    cross = json.loads((ROOT / "data_source" / "quranenc_uthmani_subset.json").read_text(encoding="utf-8"))
    cross["surahs"][0]["verses"][1]["text"] = "كلمة خاطئة"
    p = tmp_path / "cross.json"
    p.write_text(json.dumps(cross, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "x.db"
    res = subprocess.run([sys.executable, str(ROOT / "tools" / "build_reference_db.py"), "--cross", str(p), "--out", str(out)],
                         capture_output=True, text=True)
    assert res.returncode == 1 and "differs from the cross-check source" in res.stdout and not out.exists()
