"""Read-only access to the reference text (quran_ref.db, SDS 4.3)."""

from __future__ import annotations

import hashlib
import logging
import sqlite3
from pathlib import Path
from typing import Iterable, List, Optional

from ..matching.normalizer import NORMALIZER_VERSION, normalize_word
from ..models import Surah, Word

log = logging.getLogger(__name__)


class IntegrityError(Exception):
    """The reference file is missing, damaged or has been changed."""


def compute_checksum(verses: Iterable[tuple]) -> str:
    """SHA-256 over 'surah:verse:text' lines, in surah and verse order.

    `verses` is an iterable of (surah_id, verse_no, text_uthmani).
    """
    lines = [f"{s}:{v}:{t}" for s, v, t in sorted(verses, key=lambda x: (x[0], x[1]))]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


class ReferenceRepository:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self._conn: Optional[sqlite3.Connection] = None

    # ------------------------------------------------------------ connection
    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            if not self.db_path.is_file():
                raise IntegrityError(f"reference file not found: {self.db_path.name}")
            uri = self.db_path.resolve().as_uri() + "?mode=ro"
            try:
                self._conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
            except sqlite3.Error as exc:
                raise IntegrityError(f"reference file cannot be opened: {exc}") from exc
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # --------------------------------------------------------------- queries
    def list_surahs(self) -> List[Surah]:
        try:
            rows = self._connect().execute(
                "SELECT surah_id, name_ar, name_en, verse_count FROM surah "
                "WHERE supported = 1 ORDER BY surah_id"
            ).fetchall()
        except sqlite3.Error as exc:
            raise IntegrityError(f"reference file is damaged: {exc}") from exc
        return [Surah(*r) for r in rows]

    def get_surah(self, surah_id: int) -> Surah:
        for s in self.list_surahs():
            if s.surah_id == surah_id:
                return s
        raise ValueError(f"surah {surah_id} is not supported")

    def load_words(self, surah_id: int, v_from: int, v_to: int) -> List[Word]:
        surah = self.get_surah(surah_id)
        if not (1 <= v_from <= v_to <= surah.verse_count):
            raise ValueError(
                f"verse range {v_from}-{v_to} is not valid for {surah.name_en} (1-{surah.verse_count})"
            )
        try:
            rows = self._connect().execute(
                "SELECT w.word_id, v.surah_id, v.verse_no, w.word_no, w.text_uthmani, w.text_norm "
                "FROM word AS w JOIN verse AS v ON v.verse_id = w.verse_id "
                "WHERE v.surah_id = ? AND v.verse_no BETWEEN ? AND ? "
                "ORDER BY v.verse_no, w.word_no",
                (surah_id, v_from, v_to),
            ).fetchall()
        except sqlite3.Error as exc:
            raise IntegrityError(f"reference file is damaged: {exc}") from exc
        return [Word(*r) for r in rows]

    # ------------------------------------------------------------- integrity
    def integrity_problems(self) -> List[str]:
        """Return a list of problems found (empty list = file is sound)."""
        problems: List[str] = []
        try:
            conn = self._connect()
            meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())
            surahs = conn.execute("SELECT surah_id, verse_count FROM surah").fetchall()
            verses = conn.execute(
                "SELECT surah_id, verse_no, text_uthmani FROM verse ORDER BY surah_id, verse_no"
            ).fetchall()
            words = conn.execute(
                "SELECT v.surah_id, v.verse_no, w.word_no, w.text_uthmani, w.text_norm "
                "FROM word AS w JOIN verse AS v ON v.verse_id = w.verse_id "
                "ORDER BY v.surah_id, v.verse_no, w.word_no"
            ).fetchall()
        except (sqlite3.Error, IntegrityError) as exc:
            return [f"cannot read the reference file: {exc}"]

        counts = {}
        for s, v, _ in verses:
            counts[s] = counts.get(s, 0) + 1
        for sid, expected in surahs:
            if counts.get(sid, 0) != expected:
                problems.append(f"surah {sid}: {counts.get(sid, 0)} verses stored, {expected} expected")

        stored = meta.get("checksum")
        if not stored:
            problems.append("checksum missing")
        elif compute_checksum(verses) != stored:
            problems.append("verse text does not match the stored checksum")

        # the words must be exactly the verse text split on spaces, with the right skeleton
        by_verse = {}
        for s, v, n, text, norm in words:
            by_verse.setdefault((s, v), []).append((n, text, norm))
        for s, v, text in verses:
            ws = by_verse.get((s, v), [])
            if [t for _, t, _ in ws] != text.split():
                problems.append(f"{s}:{v}: words differ from the verse text")
            if [n for n, _, _ in ws] != list(range(1, len(ws) + 1)):
                problems.append(f"{s}:{v}: word numbers are not 1..n")
            for n, t, norm in ws:
                if norm != normalize_word(t) or not norm:
                    problems.append(f"{s}:{v}:{n}: stored matching form is wrong")
        if meta.get("normalizer_version") != NORMALIZER_VERSION:
            problems.append("matching forms were built with a different normaliser version")
        return problems

    def verify_integrity(self) -> bool:
        problems = self.integrity_problems()
        for p in problems:
            log.error("integrity: %s", p)
        return not problems
