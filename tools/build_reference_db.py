#!/usr/bin/env python3
"""Build assets/quran_ref.db from the Tanzil Uthmani text (SDS 4.3).

    python tools/build_reference_db.py

The input is data_source/tanzil_uthmani_min_subset.json (surahs 1, 55 and 114,
copied unchanged from the Tanzil text). As a second check, every verse is
compared (as a consonant skeleton and by word count) with the independent text
in data_source/quranenc_uthmani_subset.json. The build stops on any difference.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tilawah.data.reference import compute_checksum  # noqa: E402
from tilawah.matching.normalizer import NORMALIZER_VERSION, normalize_word  # noqa: E402

SCHEMA = """
CREATE TABLE surah (
    surah_id    INTEGER PRIMARY KEY,
    name_ar     TEXT NOT NULL,
    name_en     TEXT NOT NULL,
    verse_count INTEGER NOT NULL,
    supported   INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE verse (
    verse_id     INTEGER PRIMARY KEY,
    surah_id     INTEGER NOT NULL REFERENCES surah (surah_id),
    verse_no     INTEGER NOT NULL,
    text_uthmani TEXT NOT NULL,
    UNIQUE (surah_id, verse_no)
);
CREATE TABLE word (
    word_id      INTEGER PRIMARY KEY,
    verse_id     INTEGER NOT NULL REFERENCES verse (verse_id),
    word_no      INTEGER NOT NULL,
    text_uthmani TEXT NOT NULL,
    text_norm    TEXT NOT NULL,
    UNIQUE (verse_id, word_no)
);
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# Expected sizes, known independently of the data files.
EXPECTED_VERSES = {1: 7, 55: 78, 114: 6}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=str(ROOT / "data_source" / "tanzil_uthmani_min_subset.json"))
    ap.add_argument("--cross", default=str(ROOT / "data_source" / "quranenc_uthmani_subset.json"))
    ap.add_argument("--out", default=str(ROOT / "assets" / "quran_ref.db"))
    args = ap.parse_args()

    src = json.loads(Path(args.source).read_text(encoding="utf-8"))
    cross = json.loads(Path(args.cross).read_text(encoding="utf-8"))
    cross_by_surah = {s["id"]: {v["id"]: v["text"] for v in s["verses"]} for s in cross["surahs"]}

    errors = []
    verses_for_checksum = []
    for s in src["surahs"]:
        sid = s["id"]
        if len(s["ayat"]) != s["numberOfAyahs"] or len(s["ayat"]) != EXPECTED_VERSES.get(sid):
            errors.append(f"surah {sid}: wrong number of verses ({len(s['ayat'])})")
        other = cross_by_surah.get(sid, {})
        if set(other) != {a["id"] for a in s["ayat"]}:
            errors.append(f"surah {sid}: cross-check source has different verses")
        for a in s["ayat"]:
            text = a["text"]
            verses_for_checksum.append((sid, a["id"], text))
            other_text = other.get(a["id"], "")
            same_skeleton = [normalize_word(w) for w in text.split()] == [
                normalize_word(w) for w in other_text.split()
            ]
            if not same_skeleton:
                errors.append(f"{sid}:{a['id']}: differs from the cross-check source")
            for w in text.split():
                if not normalize_word(w):
                    errors.append(f"{sid}:{a['id']}: word with no letters: {w!r}")
    if errors:
        print("BUILD STOPPED:")
        for e in errors:
            print(" -", e)
        return 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    conn = sqlite3.connect(out)
    conn.executescript(SCHEMA)
    verse_id = word_id = 0
    for s in src["surahs"]:
        conn.execute(
            "INSERT INTO surah (surah_id, name_ar, name_en, verse_count, supported) VALUES (?,?,?,?,1)",
            (s["id"], s["name"], s["englishName"], len(s["ayat"])),
        )
        for a in s["ayat"]:
            verse_id += 1
            conn.execute(
                "INSERT INTO verse (verse_id, surah_id, verse_no, text_uthmani) VALUES (?,?,?,?)",
                (verse_id, s["id"], a["id"], a["text"]),
            )
            for n, w in enumerate(a["text"].split(), start=1):
                word_id += 1
                conn.execute(
                    "INSERT INTO word (word_id, verse_id, word_no, text_uthmani, text_norm) VALUES (?,?,?,?,?)",
                    (word_id, verse_id, n, w, normalize_word(w)),
                )
    meta = {
        "source": src["source"],
        "source_version": src["version"],
        "license": src["license"],
        "copyright": src["copyright"],
        "checksum": compute_checksum(verses_for_checksum),
        "normalizer_version": NORMALIZER_VERSION,
        "cross_checked_with": cross["source"],
    }
    conn.executemany("INSERT INTO meta (key, value) VALUES (?,?)", list(meta.items()))
    conn.commit()
    conn.close()
    print(f"Built {out}: {verse_id} verses, {word_id} words, checksum {meta['checksum'][:16]}...")
    return 0


if __name__ == "__main__":
    sys.exit(main())
