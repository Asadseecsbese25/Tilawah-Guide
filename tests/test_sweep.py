"""Exhaustive check: a mistake at EVERY word of the three surahs is found at that word,
the session stays locked, unlocks when the word is repeated, and finishes.

Slices of 50 words around each position keep the run short while keeping the real
neighbouring text (including the refrain that repeats through Ar-Rahman).
"""

import pytest

from harness import simulate
from tilawah.matching import WordAligner
from tilawah.models import MistakeKind

from tilawah.matching.normalizer import normalize_word  # noqa: E402
from tilawah.stt.simulated import WRONG_WORD  # noqa: E402

KINDS = {"wrong": MistakeKind.WRONG, "missing": MistakeKind.MISSING, "extra": MistakeKind.EXTRA,
         "order": MistakeKind.ORDER}
ALIGN = WordAligner()
WRONG = normalize_word(WRONG_WORD)


def recited(sl, i, kind):
    """The skeleton words the pretend reciter says when the mistake of `kind` happens at word i."""
    n = [w.text_norm for w in sl]
    if kind == "wrong":
        return n[:i] + [WRONG] + n[i + 1:]
    if kind == "missing":
        return n[:i] + n[i + 1:]
    if kind == "extra":
        return n[:i] + [WRONG] + n[i:]
    return n[:i] + [n[i + 1], n[i]] + n[i + 2:]  # order


def explains(sl, m, said):
    """True if the reported mistake, read literally, gives exactly the words that were said."""
    n = [w.text_norm for w in sl]
    e = m.e_idx
    if m.kind == MistakeKind.WRONG:
        mine = n[:e] + [normalize_word(m.heard)] + n[e + 1:]
    elif m.kind == MistakeKind.MISSING:
        mine = n[:e] + n[e + 1:]
    elif m.kind == MistakeKind.EXTRA:
        mine = n[:e] + [normalize_word(m.heard)] + n[e:]
    else:
        mine = n[:e] + [n[e + 1], n[e]] + n[e + 2:]
    return mine == said


def first_deviation(sl, said):
    n = [w.text_norm for w in sl]
    for k, (a, b) in enumerate(zip(n, said)):
        if a != b:
            return k
    return min(len(n), len(said))


def sweep(words, kind, hold_last=False):
    failures = []
    n = len(words)
    for idx in range(n):
        lo = max(0, idx - 25)
        sl = words[lo: lo + 50]
        i = idx - lo
        if kind == "order":
            if i + 1 >= len(sl) or ALIGN.is_same(sl[i].text_norm, sl[i + 1].text_norm):
                continue
        if kind == "missing" and i >= len(sl) - 1:
            continue  # a skipped LAST word looks the same as "not said yet"
        out = simulate(sl, {i: kind}, hold_last=hold_last)
        said = recited(sl, i, kind)
        # The mistake must be found at the first word that differs, it must describe exactly what was
        # said (when neighbouring words are identical, "extra" and "skipped" can describe the same
        # recitation), and the session must unlock once and finish with every word confirmed once.
        ok = (
            out.completed
            and len(out.mistakes) == 1
            and out.mistakes[0].e_idx == first_deviation(sl, said)
            and explains(sl, out.mistakes[0], said)
            and out.unlocks == 1
            and out.confirmed == list(range(len(sl)))
        )
        if not ok:
            failures.append((idx, i, [(m.kind.value, m.e_idx) for m in out.mistakes], out.completed, out.unlocks))
    return failures


@pytest.mark.parametrize("surah_id", [1, 55, 114])
@pytest.mark.parametrize("kind", list(KINDS))
def test_every_position(surah_id, kind, surah_words):
    assert sweep(surah_words[surah_id], kind) == []


@pytest.mark.parametrize("surah_id", [1, 55, 114])
def test_correct_recitation_never_raises_a_mistake(surah_id, surah_words):
    out = simulate(surah_words[surah_id])
    assert out.completed and out.mistakes == [] and out.confirmed == list(range(len(surah_words[surah_id])))


@pytest.mark.parametrize("surah_id", [1, 55, 114])
@pytest.mark.parametrize("hold_last", [False, True])
@pytest.mark.parametrize("per_call", [1, 2, 3, 5])
def test_correct_recitation_at_any_speed_and_streaming_style(surah_id, hold_last, per_call, surah_words):
    out = simulate(surah_words[surah_id], per_call=per_call, hold_last=hold_last)
    assert out.completed and out.mistakes == []
    assert out.confirmed == list(range(len(surah_words[surah_id])))


@pytest.mark.parametrize("kind", list(KINDS))
def test_mistakes_found_while_the_last_word_is_still_forming(kind, surah_words):
    # the last recognised word is withheld until it is finished (the stable-word rule)
    words = surah_words[55][:60]
    for idx in (0, 5, 17, 30, 44):
        if kind == "order" and ALIGN.is_same(words[idx].text_norm, words[idx + 1].text_norm):
            continue
        out = simulate(words, {idx: kind}, hold_last=True)
        said = recited(words, idx, kind)
        assert out.completed and len(out.mistakes) == 1
        assert out.mistakes[0].e_idx == first_deviation(words, said) and explains(words, out.mistakes[0], said)


def refrain_indices(words):
    """Word indices of the verse that Ar-Rahman repeats (found from the text itself)."""
    from collections import Counter

    verses = {}
    for i, w in enumerate(words):
        verses.setdefault(w.verse_no, []).append(i)
    key = {v: tuple(words[i].text_norm for i in idx) for v, idx in verses.items()}
    common, times = Counter(key.values()).most_common(1)[0]
    assert times == 31 and len(common) == 4  # the refrain verse, repeated 31 times
    return [i for v, idx in verses.items() if key[v] == common for i in idx]


def test_mistake_at_every_refrain_word_of_ar_rahman(surah_words):
    words = surah_words[55]
    refrain = refrain_indices(words)
    assert len(refrain) == 31 * 4
    for kind in KINDS:
        failures = []
        for idx in refrain:  # all 124 refrain words
            lo = max(0, idx - 25)
            sl = words[lo: lo + 50]
            i = idx - lo
            if kind == "order" and (i + 1 >= len(sl) or ALIGN.is_same(sl[i].text_norm, sl[i + 1].text_norm)):
                continue
            if kind == "missing" and i >= len(sl) - 1:
                continue
            out = simulate(sl, {i: kind})
            said = recited(sl, i, kind)
            if not (out.completed and len(out.mistakes) == 1
                    and out.mistakes[0].e_idx == first_deviation(sl, said)
                    and explains(sl, out.mistakes[0], said)):
                failures.append((idx, kind, [(m.kind.value, m.e_idx) for m in out.mistakes]))
        assert failures == []


@pytest.mark.parametrize("injections", [{10: "wrong", 60: "missing", 120: "extra", 200: "order", 290: "wrong"}])
def test_whole_ar_rahman_with_five_mistakes(injections, surah_words):
    words = surah_words[55]
    out = simulate(words, injections, max_calls=4000)
    assert out.completed and out.unlocks == 5
    assert [m.e_idx for m in out.mistakes] == [10, 60, 120, 200, 290]
    assert [m.kind.value for m in out.mistakes] == ["WRONG", "MISSING", "EXTRA", "ORDER", "WRONG"]
    assert out.confirmed == list(range(len(words)))
