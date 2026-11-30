from __future__ import annotations

from alaud.speech.phonemes import EspeakPhonemizer, SpeechPhonemizer
from alaud.speech.pronunciation import ENGLISH_END, ENGLISH_START


def english(word: str) -> str | None:
    return None if word == "unknown" else f"EN-{word}"


PHONEMIZER = SpeechPhonemizer(str.upper, english)


def mark(word: str) -> str:
    return f"{ENGLISH_START}{word}{ENGLISH_END}"


def test_italian_and_english_segments() -> None:
    text = f"La funzione {mark('load')} ora rifiuta, ok."
    assert PHONEMIZER(text) == "LA FUNZIONE EN-load ORA RIFIUTA, OK."


def test_punctuation_after_english_word_is_attached() -> None:
    assert PHONEMIZER(f"usa {mark('load')}.") == "USA EN-load."


def test_unknown_english_word_falls_back_to_italian() -> None:
    assert PHONEMIZER(f"il {mark('unknown')} file") == "IL UNKNOWN FILE"


def test_without_english_pronouncer_everything_is_italian() -> None:
    assert SpeechPhonemizer(str.upper)(f"usa {mark('load')}") == "USA LOAD"


def test_espeak_italian() -> None:
    ipa = EspeakPhonemizer("it")("Ho aggiornato il file")
    assert "ˈ" in ipa
    assert ipa.startswith("o ")


def clause_final(text: str) -> str:
    """Fake espeak: upper case, and the last word of the clause gets a "*" (stress)."""
    return text.upper() + "*"


def test_italian_next_to_english_keeps_sentence_context() -> None:
    phonemizer = SpeechPhonemizer(clause_final, english, filler_word="casa")
    assert phonemizer(f"risolto in {mark('speaker')} oggi") == "RISOLTO IN EN-speaker OGGI*"


def test_punctuation_blocks_the_context() -> None:
    phonemizer = SpeechPhonemizer(clause_final, english, filler_word="casa")
    assert phonemizer(f"fatto. {mark('load')} poi") == "FATTO*. EN-load POI*"


def test_no_filler_no_context() -> None:
    assert SpeechPhonemizer(clause_final, english)(f"in {mark('speaker')}") == "IN* EN-speaker"


def test_espeak_survives_a_second_phonemizer() -> None:
    """A voice reload creates a new phonemizer: espeak-ng must not be initialized twice."""
    from alaud.speech.phonemes import EspeakPhonemizer

    first = EspeakPhonemizer("it")
    before = first("casa")
    second = EspeakPhonemizer("it")
    assert second("casa") == before and first("casa") == before
