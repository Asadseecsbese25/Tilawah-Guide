"""Optional opening phrases that reciters say before a surah.

Reciters often begin with the isti'adha ("A'udhu billahi min ash-shaytan
ir-rajim") and, for every surah except Al-Fatiha, with the basmala. Neither is
a numbered verse of the surah (the basmala is verse 1 only in Al-Fatiha), so
they must not be flagged as "extra words" at the very start of a session.
"""

from __future__ import annotations

from typing import Callable, List, Sequence, Tuple

from ..models import RecognisedWord
from .normalizer import split_normalized

ISTIADHA = split_normalized("أَعُوذُ بِاللَّهِ مِنَ الشَّيْطَانِ الرَّجِيمِ")
BASMALA = split_normalized("بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ")


def opening_sequence(surah_id: int, from_verse: int, enabled: bool = True) -> Tuple[Tuple[str, ...], Tuple[int, ...]]:
    """Return (words, start offsets) of the optional opening for this session.

    A run of recognised words is treated as opening phrase if it matches the
    sequence from one of the start offsets. Offset 0 is the isti'adha; the
    second offset is the start of the basmala (when the surah has a separate
    basmala). Other offsets are allowed only for runs of 3 or more words.
    """
    if not enabled or from_verse != 1:
        return (), ()
    if surah_id == 1:  # the basmala is verse 1 itself
        return tuple(ISTIADHA), (0,)
    seq = tuple(ISTIADHA + BASMALA)
    return seq, (0, len(ISTIADHA))


def strip_opening(
    recognised: Sequence[RecognisedWord],
    seq: Sequence[str],
    starts: Sequence[int],
    is_same: Callable[[str, str], bool],
) -> List[RecognisedWord]:
    """Remove the longest run of leading recognised words that matches the opening."""
    if not seq or not recognised:
        return list(recognised)
    best = 0
    for s0 in range(len(seq)):
        need = 1 if s0 in starts else 3
        k = 0
        while (
            k < len(recognised)
            and s0 + k < len(seq)
            and is_same(seq[s0 + k], recognised[k].text_norm)
        ):
            k += 1
        if k >= need and k > best:
            best = k
    return list(recognised[best:])
