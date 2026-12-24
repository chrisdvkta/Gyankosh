import unicodedata

import pytest

from learnlib import languages, text

BOTH = ("en", "ne")


def test_clean_removes_what_postgres_and_readers_cannot_use():
    assert text.clean("a\x00b\u200b c\u00a0 d\r\n\r\n\r\n\r\ne \ud800\ufeff") == "ab c d\n\ne"
    assert text.clean("e\u0301") == "é"
    assert text.clean("ﬁne ﬂow") == "fine flow"


def test_clean_keeps_joiners_that_change_nepali_letters():
    assert "\u200d" in text.clean("गर्\u200dयो")


def test_words_do_not_split_nepali_at_vowel_signs():
    assert list(text.words("विद्यार्थीहरूले पानी, पिए।")) == ["विद्यार्थीहरूले", "पानी", "पिए"]


def test_digits_of_both_scripts_match():
    assert list(text.words("२०७२ सालमा 2072")) == ["2072", "सालमा", "2072"]


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("किताबहरूलाई", "किताब"),
        ("नेपालको", "नेपालमा"),
        ("पानी", "पानि"),  # a common spelling variation
        ("Plants", "plant"),
        ("गर्\u200dयो", "गर्यो"),
    ],
)
def test_inflected_forms_become_the_same_keyword(one, other):
    assert text.keywords(one, BOTH) == text.keywords(other, BOTH)


def test_short_words_are_not_stemmed_away():
    assert text.keywords("आमा का की gas", BOTH) == ["आमा", "का", "कि", "gas"]


def test_sentences():
    assert text.sentences("यो पहिलो हो। यो दोस्रो हो।तेस्रो? Yes. No!") == [
        "यो पहिलो हो।", "यो दोस्रो हो।", "तेस्रो?", "Yes.", "No!",
    ]  # fmt: skip
    assert text.sentences("Dr. Rai saw Fig. 3 at 5.5 m. Then e.g. This ended.") == [
        "Dr. Rai saw Fig. 3 at 5.5 m.", "Then e.g. This ended.",
    ]  # fmt: skip
    assert text.sentences("डा. राम आए। वि.सं. २०७२ मा।") == ["डा. राम आए।", "वि.सं. २०७२ मा।"]
    assert text.sentences("  ") == []


def test_no_text_is_lost_between_sentences():
    source = 'He said "Go." Then (yes) he left… "ठीक छ।" भने। End'
    assert "".join(text.sentences(source)).replace(" ", "") == source.replace(" ", "")


def test_cuts_never_separate_a_letter_from_its_signs():
    word = "क्षेत्रीय"
    for position in range(len(word)):
        cut = text.safe_cut(word, position)
        if cut:
            assert not unicodedata.category(word[cut]).startswith("M")
            assert word[cut - 1] != "्"
    for limit in range(5, 40):
        assert len(text.truncate("प्रकाश संश्लेषणको प्रक्रिया पातमा हुन्छ", limit)) <= limit


def test_truncate():
    assert text.truncate("short", 10) == "short"
    assert text.truncate("one two three four", 12) == "one two…"


def test_tsvector_literal_escapes():
    assert text.tsvector_literal(["a", "it's", "a", "b\\c"]) == r"'a':1,3 'it''s':2 'b\\c':4"


def test_language_detection():
    assert languages.detect("What is प्रकाश संश्लेषण in biology and chemistry?", BOTH) == "en"
    assert languages.detect("photosynthesis भनेको के हो बताउनुहोस्", BOTH) == "ne"
    assert languages.detect("123 !?", BOTH) is None
    assert languages.detect("text", ["ne"]) is None


def test_every_language_file_is_complete():
    for code in languages.available():
        language = languages.load(code)
        assert language.code == code
        assert set(language.messages) == {"empty_library", "no_match", "model"}
    assert "No" in languages.load("en").abbreviations  # YAML would read a bare No as false
    with pytest.raises(ValueError, match="unknown language"):
        languages.load("../../etc/passwd")


def test_legacy_font_text_is_recognised():
    preeti = "g]kfn ;/sf/ lzIff dGqfno kf7\\oqmd ljsf; s]Gb| ;fgf]l7dL eQmk'/ lj1fg sIff & ljBfyL{ k':ts k|sfzg"
    assert text.looks_like_legacy_font(preeti)
    english = "The force on an object equals its mass times acceleration, and it's measured in newtons (N) and/or kN."
    assert not text.looks_like_legacy_font(english)
    code = (
        "for (i = 0; i < n; i++) { a[i] = b[i] + c; } The loop above is run n times and it is a good example of this."
    )
    assert not text.looks_like_legacy_font(code)
    assert not text.looks_like_legacy_font("नेपाल सरकार " * 20)


def test_broken_share():
    assert text.broken_share("abc\ufffd") == 0.25
    assert text.broken_share(" ") == 0


def test_analyzer_key_follows_the_rules_not_the_order_of_use():
    assert text.analyzer_key(["en", "ne"]) == text.analyzer_key(["en", "ne"])
    assert text.analyzer_key(["en"]) != text.analyzer_key(["en", "ne"])
