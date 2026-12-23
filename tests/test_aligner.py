from tilawah.matching import WordAligner, levenshtein, similarity
from tilawah.models import OpKind, RecognisedWord, Word


def W(texts):
    return [Word(i, 1, 1, i + 1, t, t) for i, t in enumerate(texts)]


def R(texts, conf=1.0):
    return [RecognisedWord(t, t, i * 0.4, i * 0.4 + 0.3, conf) for i, t in enumerate(texts)]


def kinds(ops):
    return [(o.kind.value, o.e_idx, o.r_idx) for o in ops]


def test_levenshtein_and_similarity():
    assert levenshtein("", "") == 0
    assert levenshtein("abc", "") == 3
    assert levenshtein("kitten", "sitting") == 3
    assert similarity("abc", "abc") == 1.0
    assert similarity("abcdefg", "abcdefh") > 0.85  # one edit in 7 letters
    assert similarity("abcdef", "abcdeg") < 0.85  # one edit in 6 letters


def test_threshold_means_short_words_must_be_identical():
    al = WordAligner(0.85)
    assert al.is_same("ملك", "ملك")
    assert not al.is_same("ملك", "ملل")
    assert not al.is_same("عليهم", "علبهم")  # 5 letters, 1 edit
    assert al.is_same("مستقيمين", "مستقيمن")  # 8 letters, 1 edit


def test_perfect_match():
    ops = WordAligner().align(W(["a1", "b2", "c3"]), R(["a1", "b2", "c3"]))
    assert [o.kind for o in ops] == [OpKind.MATCH] * 3


def test_substitution_insertion_deletion():
    al = WordAligner()
    e = W(["alpha", "bravo", "charlie"])
    assert kinds(al.align(e, R(["alpha", "zzzzz", "charlie"]))) == [("MATCH", 0, 0), ("SUB", 1, 1), ("MATCH", 2, 2)]
    assert kinds(al.align(e, R(["alpha", "extra", "bravo", "charlie"]))) == [
        ("MATCH", 0, 0), ("INS", 1, 1), ("MATCH", 1, 2), ("MATCH", 2, 3)]
    assert kinds(al.align(e, R(["alpha", "charlie"]))) == [("MATCH", 0, 0), ("DEL", 1, None), ("MATCH", 2, 1)]


def test_trailing_expected_words_cost_nothing():
    ops = WordAligner().align(W(["alpha", "bravo", "charlie", "delta"]), R(["alpha", "bravo"]))
    assert kinds(ops) == [("MATCH", 0, 0), ("MATCH", 1, 1)]  # no DEL for charlie and delta


def test_confirmed_words_before_start_are_skipped_free():
    e = W(["alpha", "bravo", "charlie", "delta"])
    ops = WordAligner().align(e, R(["bravo", "charlie"]), start=2)
    # recognised "bravo charlie" is old audio inside the confirmed region: both match, no DEL, no INS
    assert [o.kind for o in ops] == [OpKind.MATCH, OpKind.MATCH]
    assert [o.e_idx for o in ops] == [1, 2]


def test_words_skipped_at_or_after_start_are_charged():
    e = W(["alpha", "bravo", "charlie", "delta"])
    ops = WordAligner().align(e, R(["charlie", "delta"]), start=1)
    assert kinds(ops)[0] == ("DEL", 1, None)


def test_prefers_exact_matches_when_edit_counts_tie():
    # "alpha" is already confirmed. Heard "alpha charlie": the reciter skipped bravo.
    # It is NOT "said alpha in place of bravo", although both cost one edit.
    e = W(["alpha", "bravo", "charlie", "delta"])
    ops = WordAligner().align(e, R(["alpha", "charlie"]), start=1)
    assert kinds(ops) == [("MATCH", 0, 0), ("DEL", 1, None), ("MATCH", 2, 1)]


def test_ties_prefer_the_later_copy_of_repeated_words():
    # a refrain that appears twice: R matches both copies equally; the later one wins
    e = W(["ref1", "ref2", "ref3", "mid1", "mid2", "ref1", "ref2", "ref3"])
    ops = WordAligner().align(e, R(["ref1", "ref2", "ref3"]), start=5)
    assert [o.e_idx for o in ops] == [5, 6, 7]


def test_empty_inputs():
    al = WordAligner()
    assert al.align(W(["a1"]), R([])) == []
    assert [o.kind for o in al.align([], R(["a1"]))] == [OpKind.INS]
