from __future__ import annotations

import tomllib

import pytest

from alaud.paths import SOURCE_ROOT as PROJECT_ROOT
from alaud.speech.english import EnglishPronouncer, EnglishRules
from alaud.speech.language import load_language

IT_PACK = PROJECT_ROOT / "languages" / "it" / "language.toml"
CORE = PROJECT_ROOT / "languages" / "core.toml"

PRONUNCIATIONS = {
    "load": [["L", "OW1", "D"]],
    "commit": [["K", "AH0", "M", "IH1", "T"]],
    "create": [["K", "R", "IY0", "EY1", "T"]],
    "speaker": [["S", "P", "IY1", "K", "ER0"]],
    "stop": [["S", "T", "AA1", "P"]],
    "start": [["S", "T", "AA1", "R", "T"]],
    "normalize": [["N", "AO1", "R", "M", "AH0", "L", "AY2", "Z"]],
    "come": [["K", "AH1", "M"]],
    "file": [["F", "AY1", "L"]],
}
# zipf frequencies measured with wordfreq (probe of 2026-11-01)
ZIPF = {
    ("load", "en"): 4.58,
    ("load", "it"): 2.70,
    ("come", "en"): 5.78,
    ("come", "it"): 6.67,
    ("file", "en"): 4.75,
    ("file", "it"): 4.69,
    ("stop", "en"): 5.52,
    ("stop", "it"): 4.38,
}


@pytest.fixture(scope="module")
def pronouncer() -> EnglishPronouncer:
    rules = EnglishRules.load(IT_PACK, CORE)
    return EnglishPronouncer(rules, PRONUNCIATIONS, lambda w, lang: ZIPF.get((w, lang), 0.0), "it")


@pytest.mark.parametrize(
    ("word", "ipa"),
    [
        ("load", "lˈɔud"),
        ("commit", "komˈit"),
        ("create", "kriˈeit"),
        ("speaker", "spˈiker"),
        ("stop", "stˈɔp"),
        ("start", "stˈart"),
        ("Load", "lˈɔud"),
    ],
)
def test_ipa(pronouncer: EnglishPronouncer, word: str, ipa: str) -> None:
    assert pronouncer.ipa(word) == ipa


def test_missing_word_rebuilt_from_base_and_suffix(pronouncer: EnglishPronouncer) -> None:
    assert pronouncer.arpabet("normalizer") == [*PRONUNCIATIONS["normalize"][0], "ER0"]
    assert pronouncer.ipa("normalizer") == "nˈɔrmalaizer"


def test_unknown_word(pronouncer: EnglishPronouncer) -> None:
    assert pronouncer.ipa("xyzzyq") is None
    assert not pronouncer.is_english("xyzzyq", identifier=True)


@pytest.mark.parametrize(
    ("word", "identifier", "expected"),
    [
        ("load", True, True),
        ("load", False, True),
        ("come", True, True),
        ("come", False, False),
        ("file", False, False),
        ("stop", False, True),
    ],
)
def test_is_english(
    pronouncer: EnglishPronouncer, word: str, identifier: bool, expected: bool
) -> None:
    assert pronouncer.is_english(word, identifier) is expected


def test_real_cmu_dictionary() -> None:
    pronouncer = EnglishPronouncer.load(load_language(PROJECT_ROOT / "languages", "it"))
    for word in ("load", "create", "speaker", "normalizer", "commit"):
        assert pronouncer.ipa(word), word
    assert pronouncer.is_english("load", identifier=False)
    assert not pronouncer.is_english("come", identifier=False)


def test_compound_word() -> None:
    rules = EnglishRules.load(IT_PACK, CORE)
    words = {"back": [["B", "AE1", "K"]], "end": [["EH1", "N", "D"]]}
    compound = EnglishPronouncer(rules, words, lambda w, lang: 0.0, "it")
    assert compound.arpabet("backend") == ["B", "AE1", "K", "EH2", "N", "D"]
    assert compound.ipa("backend") == "bˈɛkɛnd"


def test_every_english_directive_is_in_cmu() -> None:
    """Dictionary entries marked "@en" must be pronounceable, or they would be read as Italian."""
    with IT_PACK.open("rb") as handle:
        words = tomllib.load(handle)["words"]
    pronouncer = EnglishPronouncer.load(load_language(PROJECT_ROOT / "languages", "it"))
    missing = [
        word
        for phrase, value in words.items()
        if value == "@en"
        for word in phrase.split()
        if pronouncer.ipa(word) is None
    ]
    assert missing == []
