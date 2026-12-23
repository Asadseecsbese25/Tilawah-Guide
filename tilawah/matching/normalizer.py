"""Text normalisation shared by the reference text and the recognised text.

The speech engine writes ordinary modern Arabic spelling, while the reference
text is the Uthmani script. The two differ in vowel marks, in dagger alef and
in a few words where one spelling has an alef and the other does not (for
example the Uthmani "الرحمٰن" against the plain "الرحمن", or "مٰلك" against
"مالك"). To compare them fairly, both sides are reduced to a consonant
"skeleton": marks removed, letter variants unified, and alef and hamza dropped.

The same function is used on both sides (SRS FR-3.2).
"""

from __future__ import annotations

import re
import unicodedata
from typing import List

NORMALIZER_VERSION = "2"

# Characters that are removed outright.
_REMOVE_RANGES = (
    (0x0610, 0x061A),  # Arabic small high signs
    (0x064B, 0x065F),  # harakat, shadda, sukun, maddah, hamza above/below
    (0x0670, 0x0670),  # superscript (dagger) alef
    (0x06D6, 0x06DC),  # Quranic annotation signs
    (0x06DF, 0x06E8),  # more Quranic annotation signs (small waw, yeh, ...)
    (0x06EA, 0x06ED),
    (0x0640, 0x0640),  # tatweel
    (0x200B, 0x200F),  # zero width and direction marks
    (0x202A, 0x202E),
    (0x2066, 0x2069),
    (0x061C, 0x061C),
    (0xFEFF, 0xFEFF),
)

# Letters that are unified to a single letter.
_MAP = {
    "ى": "ي",  # alef maqsura -> yeh
    "ی": "ي",  # Farsi yeh -> yeh
    "ې": "ي",
    "ئ": "ي",  # hamza on yeh -> yeh
    "ة": "ه",  # teh marbuta -> heh
    "ۀ": "ه",
    "ؤ": "و",  # hamza on waw -> waw
    "ک": "ك",  # Farsi kaf -> kaf
    "ڪ": "ك",
}

# Alef forms and the stand-alone hamza are dropped (see module docstring).
_DROP_LETTERS = set("اأإآٱءٲٳ")

_ARABIC_LETTER = re.compile(r"[\u0621-\u064A\u066E-\u06D3\u06FA-\u06FF]")


def _removed(code: int) -> bool:
    for lo, hi in _REMOVE_RANGES:
        if lo <= code <= hi:
            return True
    return False


def normalize_word(text: str) -> str:
    """Return the consonant skeleton of one word ("" if nothing is left)."""
    out: List[str] = []
    for ch in unicodedata.normalize("NFC", text):
        if _removed(ord(ch)):
            continue
        ch = _MAP.get(ch, ch)
        if ch in _DROP_LETTERS:
            continue
        if _ARABIC_LETTER.match(ch):
            out.append(ch)
    return "".join(out)


def normalize(text: str) -> str:
    """Normalise a phrase: words separated by single spaces, empty words dropped."""
    return " ".join(w for w in (normalize_word(t) for t in text.split()) if w)


def split_normalized(text: str) -> List[str]:
    """Normalise a phrase and return its non-empty words."""
    return [w for w in (normalize_word(t) for t in text.split()) if w]
