"""Tests for Arabic NLP normalization, digit conversion, and offset-preserving sentence splitting."""

from app.services.arabic_nlp import (
    detect_language,
    format_arabic_datetime,
    normalize_arabic_for_matching,
    normalize_digits,
    normalize_with_char_map,
    split_sentences_with_offsets,
)


def test_arabic_normalization_diacritics_tatweel_alef_digits() -> None:
    a = "أَعْلَنَتْ الهَيئَةُ ارتِفَاعَ الصَّادِرَاتِ بِنِسْبَةِ ١٥٪"
    b = "اعلنت الهيئه ارتفاع الصادرات بنسبه 15%"
    assert normalize_arabic_for_matching(a) == normalize_arabic_for_matching("اعلنت الهيئه ارتفاع الصادرات بنسبه 15%")
    assert normalize_digits("١١.٤٪ من ٣٥٠") == "11.4% من 350"
    assert normalize_arabic_for_matching("الجــــولة الأولى") == normalize_arabic_for_matching("الجولة الاولى")
    assert detect_language(a) == "ar"
    assert detect_language("Saudi non-oil exports rose 15%") == "en"
    assert b  # sanity


def test_normalize_with_char_map_preserves_original_indices() -> None:
    original = "إِنَّ الصَّادِرات ١٥%"
    norm, idx_map = normalize_with_char_map(original)
    assert len(norm) == len(idx_map)
    for orig_idx in idx_map:
        assert 0 <= orig_idx < len(original)


def test_sentence_splitting_preserves_exact_slices_and_decimals() -> None:
    text = (
        "Non-oil exports rose 11.4% in Q1 2024. "
        "Earlier estimates reported 15.0% growth!\n"
        "ارتفعت الصادرات بنسبة 11.4% في الربع الأول؟ نعم ارتفعت."
    )
    sents = split_sentences_with_offsets(text)
    assert len(sents) == 4
    for sent, start, end in sents:
        assert text[start:end] == sent
    assert "11.4%" in sents[0][0]
    assert "11.4%" in sents[2][0]


def test_arabic_datetime_formatting() -> None:
    formatted = format_arabic_datetime("2024-04-18T09:30:00Z")
    assert "أبريل" in formatted
    assert "2024" in formatted
