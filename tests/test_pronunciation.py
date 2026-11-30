from __future__ import annotations

import string
import threading
import tomllib
from pathlib import Path

import pytest

from alaud.paths import SOURCE_ROOT as PROJECT_ROOT
from alaud.speech.pronunciation import (
    Lexicon,
    PronunciationError,
    SpeechNormalizer,
    SpokenWords,
    render,
)
from alaud.speech.sentences import Sentences
from alaud.speech.speaker import SherpaBackend
from alaud.speech.tts import Audio

LETTERS = {c: c.lower() for c in string.ascii_uppercase} | {"H": "acca", "P": "pi", "T": "ti"}
SPOKEN = SpokenWords(dot="punto", version="versione", max_spelled_length=5)
IT_PACK = PROJECT_ROOT / "languages" / "it" / "language.toml"


def normalizer(
    words: dict[str, str] | None = None, symbols: dict[str, str] | None = None
) -> SpeechNormalizer:
    return SpeechNormalizer(Lexicon(words or {}), LETTERS, symbols or {}, SPOKEN)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ho salvato il file.", "Ho salvato il fail."),
        ("File e FILE", "fail e fail"),
        ("filename e profile restano", "filename e profile restano"),
        ("Apro una pull request", "Apro una pul ricuèst"),
        ("una pull\n request", "una pul ricuèst"),
        ("faccio pull", "faccio pul"),
        ("L'API di GitHub", "L'a pi ì di ghit hab"),
        ("le api e github", "le api e github"),
    ],
)
def test_lexicon(text: str, expected: str) -> None:
    lexicon = Lexicon(
        {
            "file": "fail",
            "pull": "pul",
            "pull request": "pul ricuèst",
            "API": "a pi ì",
            "GitHub": "ghit hab",
        }
    )
    assert lexicon.apply(text) == expected


def test_lexicon_replacement_is_not_rewritten() -> None:
    assert Lexicon({"a": "b", "b": "c"}).apply("a b") == "b c"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("il server HTTP", "il server acca ti ti pi"),
        ("la funzione load_config", "la funzione load config"),
        ("il modulo claude-voice-local", "il modulo claude voice local"),
        ("la classe PiperBackend", "la classe Piper Backend"),
        ("il file config.toml", "il file config punto toml"),
        ("versione 1.13.8", "versione 1 punto 13 punto 8"),
        ("Claude Code v2.1.314", "Claude Code versione 2 punto 1 punto 314"),
        ("1.000 righe", "1.000 righe"),
        ("il file md e ts", "il file m d e ti s"),
        ("sha256", "sha 256"),
        ("perché più così", "perché più così"),
        ("Ho finito. Tutto bene!", "Ho finito. Tutto bene!"),
    ],
)
def test_technical_tokens(text: str, expected: str) -> None:
    assert normalizer().apply(text) == expected


def test_dictionary_wins_over_rules() -> None:
    rules = normalizer({"API": "a pi ì", "config": "cònfig", "toml": "tòml", "OK": "o chèi"})
    assert rules.apply("API OK") == "a pi ì o chèi"
    assert rules.apply("load_config") == "load cònfig"
    assert rules.apply("config.toml") == "cònfig punto tòml"


def test_symbols_and_spacing() -> None:
    rules = normalizer(symbols={"%": " per cento", "->": ", ", "`": ""})
    assert rules.apply("al 100% , poi `a` -> b") == "al 100 per cento, poi a, b"


def test_project_file_loads_and_reads_control_phrases() -> None:
    rules = SpeechNormalizer.load(IT_PACK)
    assert rules.apply("il file") == "il fail"
    assert rules.apply("HTTP") == "acca ti ti pi"
    assert rules.apply("README.md") == "rid mi punto èmme di"
    assert rules.apply("100%") == "100 per cento"


def test_project_values_are_not_keys() -> None:
    """A respelling must not contain another dictionary key, or rules could chain."""
    with IT_PACK.open("rb") as handle:
        words: dict[str, str] = tomllib.load(handle)["words"]
    keys = {key.lower() for key in words}
    for key, value in words.items():
        others = keys - {key.lower()}
        assert not others.intersection(value.lower().split()), (key, value)


@pytest.mark.parametrize(
    "text",
    [
        '[words]\n"x" = 1\n',
        '[words]\n"x" = ""\n',
        "words = 3\n",
        '[letters]\nA = "a"\n[spoken]\ndot = "p"\nversion = "v"\nmax_spelled_length = 5\n',
    ],
)
def test_invalid_file_rejected(tmp_path: Path, text: str) -> None:
    path = tmp_path / "p.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(PronunciationError):
        SpeechNormalizer.load(path)


def test_backend_normalizes_before_synthesis() -> None:
    spoken: list[str] = []

    class RecordingVoice:
        def synthesize(self, text: str, speed: float = 1.0) -> Audio:
            spoken.append(text)
            return Audio(samples=[0.0] * 10, sample_rate=1000)

    class NullOutput:
        def start(self, sample_rate: int) -> None: ...

        def write(self, pcm: bytes) -> None: ...

        def finish(self) -> None: ...

        def abort(self) -> None: ...

    backend = SherpaBackend(RecordingVoice(), NullOutput(), 1.0, 10, normalizer({"file": "fail"}))
    backend.run(Sentences.of("Ho salvato il file."), threading.Event())
    assert spoken == ["Ho salvato il fail."]


class FakeEnglish:
    """English = in this set; in prose only the words in `prose`."""

    def __init__(self, words: set[str], prose: set[str]) -> None:
        self.words, self.prose = words, prose

    def is_english(self, word: str, identifier: bool) -> bool:
        word = word.lower()
        return word in self.words and (identifier or word in self.prose)


def english_normalizer(words: dict[str, str] | None = None) -> SpeechNormalizer:
    detector = FakeEnglish({"load", "create", "backend", "bag", "come"}, prose={"load", "bag"})
    return SpeechNormalizer(Lexicon(words or {}), LETTERS, {}, SPOKEN, detector)


def test_english_words_are_marked() -> None:
    rules = english_normalizer()
    assert render(rules.apply("load_config")) == "‹load› config"
    assert render(rules.apply("create_backend")) == "‹create› ‹backend›"
    assert render(rules.apply("PiperBackend")) == "Piper ‹Backend›"
    assert render(rules.apply("fai il load")) == "fai il ‹load›"
    assert render(rules.apply("come stai")) == "come stai"


def test_respellings_are_never_reprocessed() -> None:
    rules = english_normalizer({"bug": "bag", "pull request": "pul ricuèst"})
    assert render(rules.apply("un bug")) == "un bag"
    assert render(rules.apply("la pull request")) == "la pul ricuèst"


def test_english_directive() -> None:
    rules = english_normalizer({"branch": "@en", "pull request": "@en", "Backend": "@en"})
    assert render(rules.apply("il branch")) == "il ‹branch›"
    assert render(rules.apply("la pull request")) == "la ‹pull› ‹request›"
    assert render(rules.apply("PiperBackend")) == "Piper ‹Backend›"


def test_elisions_stay_italian() -> None:
    rules = english_normalizer()
    assert render(rules.apply("all'endpoint e dell'API")) == "all'endpoint e dell'a pi i"
    assert render(rules.apply("il load")) == "il ‹load›"
