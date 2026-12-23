import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("TILAWAH_DATA", tempfile.mkdtemp(prefix="tilawah-test-"))

import pytest  # noqa: E402

from tilawah import paths  # noqa: E402
from tilawah.data import ReferenceRepository  # noqa: E402


@pytest.fixture(scope="session")
def repo():
    r = ReferenceRepository(paths.default_db_path())
    yield r
    r.close()


@pytest.fixture(scope="session")
def surah_words(repo):
    """All words of each supported surah: {surah_id: [Word, ...]}."""
    return {s.surah_id: repo.load_words(s.surah_id, 1, s.verse_count) for s in repo.list_surahs()}
