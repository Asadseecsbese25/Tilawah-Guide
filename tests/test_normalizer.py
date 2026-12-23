import pytest

from tilawah.matching.normalizer import normalize, normalize_word, split_normalized

# (Uthmani text as stored, ordinary modern spelling a speech engine writes)
SPELLINGS = [
    ("مٰلِكِ", "مالك"), ("العٰلَمينَ", "العالمين"), ("الرَّحمٰنِ", "الرحمن"), ("القُرءانَ", "القرآن"),
    ("الإِنسٰنَ", "الإنسان"), ("الشَّيطٰنِ", "الشيطان"), ("الضّالّينَ", "الضالين"), ("الصِّرٰطَ", "الصراط"),
    ("اللَّهِ", "الله"), ("الدّينِ", "الدين"), ("المُستَقيمَ", "المستقيم"), ("أَنعَمتَ", "أنعمت"),
    ("الجَنَّةِ", "الجنة"), ("الوَسواسِ", "الوسواس"), ("الخَنّاسِ", "الخناس"), ("الناسِ", "الناس"),
    ("شَيءٍ", "شيء"), ("السَّماءَ", "السماء"), ("الأَرضَ", "الأرض"), ("الميزانَ", "الميزان"),
    ("رَبِّكُما", "ربكما"), ("تُكَذِّبانِ", "تكذبان"), ("ءالاءِ", "آلاء"),
]


@pytest.mark.parametrize("uthmani,plain", SPELLINGS)
def test_uthmani_and_plain_spelling_agree(uthmani, plain):
    assert normalize_word(uthmani) == normalize_word(plain) != ""


def test_removes_marks_and_unifies_letters():
    assert normalize_word("بِسْمِ") == "بسم"
    assert normalize_word("ٱلرَّحْمَٰنِ") == normalize_word("الرحمن")
    assert normalize_word("مُؤْمِنُونَ") == "مومنون"  # hamza on waw -> waw
    assert normalize_word("رئيس") == "رييس"  # hamza on yeh -> yeh (the yeh stays, the hamza goes)
    assert normalize_word("عَلَى") == "عل" + "ي"  # alef maqsura -> yeh


def test_alef_maqsura_teh_marbuta_and_persian_letters():
    assert normalize_word("هدى") == normalize_word("هدي")
    assert normalize_word("رحمة") == normalize_word("رحمه")
    assert normalize_word("کتاب") == normalize_word("كتاب")  # Farsi kaf
    assert normalize_word("علی") == normalize_word("علي")  # Farsi yeh


def test_drops_punctuation_digits_latin_and_directional_marks():
    assert normalize_word("«بسم»،") == "بسم"
    assert normalize_word("١٢٣") == ""
    assert normalize_word("abc") == ""
    assert normalize_word("\u200fبسم\u200e") == "بسم"


def test_phrase_helpers():
    assert normalize("بِسْمِ  اللَّهِ، الرَّحْمَٰنِ") == "بسم لله لرحمن"
    assert split_normalized("ا ء بسم") == ["بسم"]  # alef and hamza alone vanish


def test_every_reference_word_has_a_skeleton(surah_words):
    for words in surah_words.values():
        for w in words:
            assert w.text_norm and w.text_norm == normalize_word(w.text)
