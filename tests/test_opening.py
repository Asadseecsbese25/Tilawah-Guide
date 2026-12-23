import pytest

from harness import simulate
from tilawah.matching import MistakeDetector, WordAligner, opening_sequence, strip_opening
from tilawah.matching.normalizer import normalize_word
from tilawah.models import DecisionKind, MistakeKind, RecognisedWord
from tilawah.stt import DemoEngine

ISTIADHA = "أَعُوذُ بِاللَّهِ مِنَ الشَّيْطَانِ الرَّجِيمِ"
BASMALA = "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ"
SAME = WordAligner().is_same


def R(text):
    return [RecognisedWord(t, normalize_word(t), i * 0.4, i * 0.4 + 0.3, 1.0) for i, t in enumerate(text.split())]


class WithPrefix(DemoEngine):
    """A reciter who says some words first (for example, the opening phrases)."""

    def __init__(self, getter, prefix, **kw):
        super().__init__(getter, {}, **kw)
        self.prefix = prefix.split()

    def transcribe(self, audio, rate=16000):
        st = self._get().state
        if id(st.words) != self._words_id:
            self._words_id, self._cursor = id(st.words), 0
            self._tokens = [(t, normalize_word(t)) for t in self.prefix]
            self._used, self._locked_seen = set(), False
        return super().transcribe(audio, rate)


def run(words, prefix, opening):
    return simulate(words, engine_factory=lambda g: WithPrefix(g, prefix, per_call=2, window_words=40), opening=opening)


def test_sequences():
    assert opening_sequence(55, 1) != ((), ())
    assert opening_sequence(55, 1)[1][0] == 0 and len(opening_sequence(55, 1)[1]) == 2
    seq114, starts114 = opening_sequence(114, 1)
    assert len(seq114) == 9 and starts114 == (0, 5)  # 5 words of isti'adha + 4 of the basmala
    seq1, starts1 = opening_sequence(1, 1)
    assert len(seq1) == 5 and starts1 == (0,)  # Al-Fatiha: the basmala is verse 1, so only the isti'adha
    assert opening_sequence(55, 2) == ((), ()) and opening_sequence(55, 1, enabled=False) == ((), ())


@pytest.mark.parametrize("surah_id", [55, 114])
@pytest.mark.parametrize("prefix", [
    ISTIADHA + " " + BASMALA,
    BASMALA,
    ISTIADHA,
    "مِنَ الشَّيْطَانِ الرَّجِيمِ " + BASMALA,   # the start was cut off
    "اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ",            # most of the basmala
])
def test_opening_phrases_are_not_mistakes(surah_id, prefix, surah_words):
    words = surah_words[surah_id][:30]
    out = run(words, prefix, opening_sequence(surah_id, 1))
    assert out.completed and out.mistakes == [] and out.confirmed == list(range(len(words)))


def test_fatiha_allows_istiadha_but_verse_one_is_the_basmala(surah_words):
    out = run(surah_words[1], ISTIADHA, opening_sequence(1, 1))
    assert out.completed and out.mistakes == []


def test_without_the_feature_an_opening_phrase_is_flagged(surah_words):
    out = run(surah_words[55][:30], BASMALA, ((), ()))
    assert out.mistakes and out.mistakes[0].kind == MistakeKind.EXTRA


def test_the_first_word_of_ar_rahman_is_not_taken_for_part_of_the_basmala(surah_words):
    # verse 1 is "ar-Rahman", which is also the third word of the basmala
    out = simulate(surah_words[55][:20], opening=opening_sequence(55, 1))
    assert out.completed and out.mistakes == []
    seq, starts = opening_sequence(55, 1)
    assert strip_opening(R("الرحمن علم القرآن"), seq, starts, SAME)[0].text_norm == normalize_word("الرحمن")


def test_strip_only_removes_leading_run():
    seq, starts = opening_sequence(114, 1)
    assert [w.text_norm for w in strip_opening(R(BASMALA + " قل أعوذ برب الناس"), seq, starts, SAME)] == [
        normalize_word(t) for t in "قل أعوذ برب الناس".split()]
    # a basmala word in the middle of the recitation is left alone
    assert len(strip_opening(R("قل أعوذ بسم"), seq, starts, SAME)) == 3
    assert strip_opening([], seq, starts, SAME) == []
    assert len(strip_opening(R("قل"), (), (), SAME)) == 1


def test_phrases_apply_only_before_the_first_word_is_confirmed(surah_words):
    words = surah_words[114]
    det = MistakeDetector()

    class St:
        pass

    st = St()
    st.words, st.position = words, 1
    st.opening_seq, st.opening_starts = opening_sequence(114, 1)
    # at position 1 a basmala is an extra word, not an opening
    d1 = det.evaluate(st, R(BASMALA))
    d2 = det.evaluate(st, R(BASMALA))
    assert DecisionKind.MISTAKE in (d1.kind, d2.kind)
