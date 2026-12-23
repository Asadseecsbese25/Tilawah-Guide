"""SDS Appendix C.2 test cases plus edge cases for the mistake detector."""

from types import SimpleNamespace as NS

import pytest

from tilawah.matching import MistakeDetector, WordAligner
from tilawah.models import DecisionKind, MistakeKind, RecognisedWord, Word

EXPECTED = ["aaaaaa", "bbbbbb", "cccccc", "dddddd"]  # the SDS letters a b c d, as long words


def W(texts):
    return [Word(i, 1, 1, i + 1, t, t) for i, t in enumerate(texts)]


def R(texts, conf=1.0, end0=0.3, gap=0.4):
    return [RecognisedWord(t, t, i * gap, i * gap + end0, conf) for i, t in enumerate(texts)]


def det(**kw):
    return MistakeDetector(WordAligner(), kw.get("conf_min", 0.5), kw.get("persist_k", 2), 6, 12, 0.3)


def state(pos=0, words=None):
    return NS(words=words or W(EXPECTED), position=pos)


def run_twice(d, st, heard, **kw):
    """Two evaluations of the same recognised words (a difference must persist in 2)."""
    first = d.evaluate(st, heard, **kw)
    if first.kind == DecisionKind.ADVANCE:
        st.position += first.advance_by
    second = d.evaluate(st, heard, **kw)
    return first, second


def test_case_1_correct_words_advance():
    d = det()
    dec = d.evaluate(state(), R(["aaaaaa", "bbbbbb", "cccccc"]))
    assert (dec.kind, dec.advance_by) == (DecisionKind.ADVANCE, 3)


def test_case_2_wrong_word():
    d, st = det(), state()
    first, second = run_twice(d, st, R(["aaaaaa", "xxxxxx", "cccccc"]))
    assert (first.kind, first.advance_by) == (DecisionKind.ADVANCE, 1)
    assert second.kind == DecisionKind.MISTAKE
    assert (second.mistake.kind, second.mistake.e_idx, second.mistake.expected) == (MistakeKind.WRONG, 1, "bbbbbb")
    assert second.mistake.heard == "xxxxxx"


def test_case_3_missing_word():
    d, st = det(), state()
    first, second = run_twice(d, st, R(["aaaaaa", "cccccc", "dddddd"]))
    assert (first.kind, first.advance_by) == (DecisionKind.ADVANCE, 1)
    assert (second.kind, second.mistake.kind, second.mistake.e_idx) == (DecisionKind.MISTAKE, MistakeKind.MISSING, 1)


def test_case_4_extra_word():
    d, st = det(), state()
    first, second = run_twice(d, st, R(["aaaaaa", "xxxxxx", "bbbbbb"]))
    assert first.advance_by == 1
    assert (second.kind, second.mistake.kind, second.mistake.e_idx) == (DecisionKind.MISTAKE, MistakeKind.EXTRA, 1)
    assert second.mistake.expected == "bbbbbb"


def test_case_5_out_of_order():
    d, st = det(), state()
    first, second = run_twice(d, st, R(["aaaaaa", "cccccc", "bbbbbb"]))
    assert first.advance_by == 1
    assert (second.kind, second.mistake.kind, second.mistake.e_idx) == (DecisionKind.MISTAKE, MistakeKind.ORDER, 1)


def test_case_6_unfinished_last_word_is_ignored():
    d, st = det(), state()
    heard = R(["aaaaaa", "bbbbbb"], end0=0.3)
    heard[1] = RecognisedWord("bbbbbb", "bbbbbb", 1.9, 2.0, 1.0)  # ends right at the end of a 2.0 s window
    dec = d.evaluate(st, heard, window_s=2.0, trailing_silence_s=0.0)
    assert (dec.kind, dec.advance_by) == (DecisionKind.ADVANCE, 1)


def test_case_6b_the_same_word_counts_once_the_speaker_pauses():
    d, st = det(), state()
    heard = [RecognisedWord("aaaaaa", "aaaaaa", 0.0, 0.3, 1.0), RecognisedWord("bbbbbb", "bbbbbb", 1.9, 2.0, 1.0)]
    dec = d.evaluate(st, heard, window_s=2.0, trailing_silence_s=0.5)
    assert dec.advance_by == 2


def test_case_7_low_confidence_difference_is_not_a_mistake():
    d, st = det(), state()
    heard = R(["aaaaaa", "xxxxxx"])
    heard[1] = RecognisedWord("xxxxxx", "xxxxxx", 0.4, 0.7, 0.3)
    first, second = run_twice(d, st, heard)
    assert first.advance_by == 1
    assert second.kind == DecisionKind.NONE and not d.has_candidate


def test_case_8_old_confirmed_words_are_ignored():
    d, st = det(), state(pos=2)
    dec = d.evaluate(st, R(["aaaaaa", "bbbbbb"]))
    assert dec.kind == DecisionKind.NONE


def test_case_9_unlock_by_reciting_the_faulty_word():
    d, st = det(), state(pos=1)  # locked at "bbbbbb"
    dec = d.evaluate(st, R(["bbbbbb", "cccccc"]))
    assert (dec.kind, dec.advance_by) == (DecisionKind.ADVANCE, 2)


def test_case_10_later_words_alone_do_not_unlock():
    d, st = det(), state(pos=1)
    first, second = run_twice(d, st, R(["cccccc", "dddddd"]))
    assert first.kind == DecisionKind.NONE
    assert second.kind == DecisionKind.MISTAKE and second.mistake.kind == MistakeKind.MISSING  # ignored while locked
    assert st.position == 1


def test_unlock_by_restarting_the_verse():
    words = W(["w1w1w1", "w2w2w2", "w3w3w3", "w4w4w4", "w5w5w5"])
    d, st = det(), NS(words=words, position=3)  # locked at w4
    dec = d.evaluate(st, R(["w1w1w1", "w2w2w2", "w3w3w3", "w4w4w4"]))
    assert (dec.kind, dec.advance_by) == (DecisionKind.ADVANCE, 1)


def test_a_difference_must_persist_before_it_locks():
    d, st = det(), state()
    one = d.evaluate(st, R(["aaaaaa", "xxxxxx"]))
    assert one.kind == DecisionKind.ADVANCE and d.has_candidate
    st.position = 1
    fixed = d.evaluate(st, R(["aaaaaa", "bbbbbb"]))  # the next window shows the right word: no mistake
    assert fixed.kind == DecisionKind.ADVANCE and not d.has_candidate


def test_persist_k_one_locks_immediately():
    d, st = det(persist_k=1), state(pos=1)
    dec = d.evaluate(st, R(["xxxxxx"]))
    assert dec.kind == DecisionKind.MISTAKE


def test_trailing_gap_is_not_a_missing_word():
    d, st = det(), state()
    assert d.evaluate(st, R(["aaaaaa", "bbbbbb"])).advance_by == 2
    st.position = 2
    assert d.evaluate(st, R(["aaaaaa", "bbbbbb"])).kind == DecisionKind.NONE  # cccccc simply not spoken yet


def test_end_of_range_returns_nothing():
    st = state(pos=4)
    assert det().evaluate(st, R(["aaaaaa"])).kind == DecisionKind.NONE


def test_swapped_identical_words_are_not_an_order_mistake():
    words = W(["same00", "same00", "other0"])
    d = det()
    dec = d.evaluate(NS(words=words, position=0), R(["same00", "same00", "other0"]))
    assert dec.advance_by == 3


def test_extra_word_at_the_very_start():
    d, st = det(), state()
    first = d.evaluate(st, R(["xxxxxx", "aaaaaa"]))
    second = d.evaluate(st, R(["xxxxxx", "aaaaaa"]))
    assert first.kind == DecisionKind.ADVANCE or first.kind == DecisionKind.NONE
    assert second.kind in (DecisionKind.MISTAKE, DecisionKind.ADVANCE)


@pytest.mark.parametrize("conf", [0.0, 0.49])
def test_unsure_words_never_lock(conf):
    d, st = det(), state()
    for _ in range(5):
        dec = d.evaluate(st, R(["xxxxxx"], conf=conf))
        assert dec.kind != DecisionKind.MISTAKE


def test_locked_unlocks_immediately_after_stray_leading_word():
    d = det()
    st = NS(words=W(EXPECTED), position=1, locked=True)
    dec = d.evaluate(st, R(["xxxxxx", "bbbbbb", "cccccc"]))
    assert (dec.kind, dec.advance_by) == (DecisionKind.ADVANCE, 2)


def test_locked_repeated_correction_consumes_through_last_repeat():
    d = det()
    st = NS(words=W(EXPECTED), position=1, locked=True)
    heard = R(["xxxxxx", "bbbbbb", "bbbbbb"])
    dec = d.evaluate(st, heard)
    assert (dec.kind, dec.advance_by) == (DecisionKind.ADVANCE, 1)
    assert d.last_consumed_end_s == pytest.approx(heard[2].end)
    assert d.last_consumed_inclusive is True


def test_locked_preserves_unfinished_next_word_when_trimming():
    d = det()
    st = NS(words=W(EXPECTED), position=1, locked=True)
    heard = [
        RecognisedWord("xxxxxx", "xxxxxx", 0.0, 0.3, 1.0),
        RecognisedWord("bbbbbb", "bbbbbb", 0.4, 0.9, 1.0),
        RecognisedWord("cccccc", "cccccc", 0.95, 1.9, 1.0),  # unfinished at 2.0s window edge
    ]
    dec = d.evaluate(st, heard, window_s=2.0, trailing_silence_s=0.0)
    assert (dec.kind, dec.advance_by) == (DecisionKind.ADVANCE, 1)
    assert d.last_consumed_end_s == pytest.approx(0.9)
    assert d.last_consumed_inclusive is False


def test_locked_does_not_falsely_unlock_on_earlier_identical_word():
    words = W(["بسم", "لله", "لرحمن", "لرحيم", "لحمد", "لله", "رب"])
    d = det()
    st = NS(words=words, position=5, locked=True)  # locked on the second "لله"
    assert d.evaluate(st, R(["بسم", "لله"])).kind == DecisionKind.NONE
    dec = d.evaluate(st, R(["لحمد", "لله", "رب"]))
    assert (dec.kind, dec.advance_by) == (DecisionKind.ADVANCE, 2)


def test_locked_does_not_unlock_on_later_words_alone():
    d = det()
    st = NS(words=W(EXPECTED), position=1, locked=True)
    assert d.evaluate(st, R(["cccccc", "dddddd"])).kind == DecisionKind.NONE


def test_verse_evaluator_accepts_full_verse_and_catches_trailing_missing():
    from tilawah.matching import VerseEvaluator

    ev = VerseEvaluator(WordAligner(0.75))
    words = [
        Word(0, 1, 1, 1, "بِسمِ", "بسم"),
        Word(1, 1, 1, 2, "اللَّهِ", "لله"),
        Word(2, 1, 1, 3, "الرَّحمٰنِ", "لرحمن"),
        Word(3, 1, 1, 4, "الرَّحيمِ", "لرحيم"),
        Word(4, 1, 2, 1, "الحَمدُ", "لحمد"),
        Word(5, 1, 2, 2, "لِلَّهِ", "لله"),
    ]
    st = NS(words=words, position=0)
    # Full verse passes
    d_ok = ev.evaluate_verse(st, R(["بسم", "لله", "لرحمن", "لرحيم"]))
    assert (d_ok.kind, d_ok.advance_by) == (DecisionKind.ADVANCE, 4)

    # Space-merged words pass via whole-verse consonant similarity
    d_merge = ev.evaluate_verse(st, R(["بسملله", "لرحمن", "لرحيم"]))
    assert (d_merge.kind, d_merge.advance_by) == (DecisionKind.ADVANCE, 4)

    # Skipping the last two words of the verse is caught as MISSING with both bad_indices
    d_miss = ev.evaluate_verse(st, R(["بسم", "لله"]))
    assert d_miss.kind == DecisionKind.MISTAKE
    assert d_miss.mistake.kind == MistakeKind.MISSING
    assert d_miss.mistake.e_idx == 2
    assert d_miss.mistake.bad_indices == (2, 3)

    # Wrong word in verse is caught even on a short 2-word verse
    d_wrong = ev.evaluate_verse(NS(words=words, position=4), R(["لحمد", "ملك"]))
    assert d_wrong.kind == DecisionKind.MISTAKE
    assert d_wrong.mistake.kind == MistakeKind.WRONG
    assert d_wrong.mistake.e_idx == 5

    # Reciting two verses in one breath advances across both verses
    d_two = ev.evaluate_verse(st, R(["بسم", "لله", "لرحمن", "لرحيم", "لحمد", "لله"]))
    assert (d_two.kind, d_two.advance_by) == (DecisionKind.ADVANCE, 6)


def test_al_fatiha_verse_7_splits_at_waqf_tah(surah_words):
    from tilawah.matching import VerseEvaluator
    from tilawah.models import segment_span

    words = surah_words[1]  # Al-Fatiha (29 words; verse 7 is indices 20..28)
    assert segment_span(words, 20) == (20, 24)  # صرط الذين أنعمت عليهم (ط)
    assert segment_span(words, 24) == (24, 29)  # غير المغضوب عليهم ولا الضالين

    ev = VerseEvaluator(WordAligner(0.75), verse_sim_threshold=0.83)
    part1 = [w.text_norm for w in words[20:24]]
    part2 = [w.text_norm for w in words[24:29]]

    # Pausing at ط advances the first 4 words cleanly
    d1 = ev.evaluate_verse(NS(words=words, position=20), R(part1))
    assert (d1.kind, d1.advance_by) == (DecisionKind.ADVANCE, 4)

    # Then reciting part 2 finishes the remaining 5 words
    d2 = ev.evaluate_verse(NS(words=words, position=24), R(part2))
    assert (d2.kind, d2.advance_by) == (DecisionKind.ADVANCE, 5)

    # Reciting all 9 words of verse 7 in one breath also passes cleanly
    d_all = ev.evaluate_verse(NS(words=words, position=20), R(part1 + part2))
    assert (d_all.kind, d_all.advance_by) == (DecisionKind.ADVANCE, 9)
