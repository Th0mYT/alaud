from __future__ import annotations

from pathlib import Path

import pytest

from alaud.models import load_manifest
from alaud.paths import SOURCE_ROOT as PROJECT_ROOT
from alaud.speech.language import (
    CORE_FILE,
    LANGUAGE_FILE,
    Language,
    LanguageError,
    available_languages,
    load_language,
)
from alaud.speech.pronunciation import SpeechNormalizer

LANGUAGES = PROJECT_ROOT / "languages"
PACKS = available_languages(LANGUAGES)


def test_packs_available() -> None:
    assert PACKS == ["en", "it"]


@pytest.fixture(params=PACKS)
def language(request: pytest.FixtureRequest) -> Language:
    code: str = request.param
    return load_language(LANGUAGES, code)


def test_pack_is_complete(language: Language) -> None:
    assert language.samples_path.read_text(encoding="utf-8").strip()
    assert language.dictation_path.read_text(encoding="utf-8").strip()
    SpeechNormalizer.load(language.path)


def test_pack_voice_is_in_the_manifest(language: Language) -> None:
    """A Piper model of the pack's language, or `model:speaker` listed for that language."""
    specs = {spec.name: spec for spec in load_manifest(PROJECT_ROOT / "models.toml")}
    model, _, speaker = language.voice.partition(":")
    spec = specs[model]
    if speaker:
        assert speaker in spec.speakers.get(language.code, {})
    else:
        assert spec.language == language.code


def test_every_tts_model_has_a_pack() -> None:
    for spec in load_manifest(PROJECT_ROOT / "models.toml"):
        if spec.purpose == "tts":
            languages = set(spec.speakers) if spec.speakers else {spec.language}
            assert languages and languages <= set(PACKS), spec.name


@pytest.mark.parametrize(
    ("code", "adapts", "http"),
    [("it", True, "acca ti ti pi"), ("en", False, "aitch tee tee pee")],
)
def test_pack_specifics(code: str, adapts: bool, http: str) -> None:
    language = load_language(LANGUAGES, code)
    assert language.adapts_english is adapts
    assert SpeechNormalizer.load(language.path).apply("HTTP") == http


def test_unknown_pack_lists_available() -> None:
    with pytest.raises(LanguageError, match="available: en, it"):
        load_language(LANGUAGES, "xx")


def write_pack(root: Path, folder: str, code: str) -> None:
    (root / folder).mkdir(parents=True)
    (root / CORE_FILE).write_text("", encoding="utf-8")
    (root / folder / LANGUAGE_FILE).write_text(
        "[language]\n"
        f'name = "X"\ncode = "{code}"\nespeak_voice = "x"\nvoice = "v"\n'
        'say_voice = "s"\nfiller_word = "f"\n',
        encoding="utf-8",
    )


def test_code_must_match_folder(tmp_path: Path) -> None:
    write_pack(tmp_path, "yy", "xx")
    with pytest.raises(LanguageError, match="does not match"):
        load_language(tmp_path, "yy")


def test_minimal_pack(tmp_path: Path) -> None:
    write_pack(tmp_path, "xx", "xx")
    language = load_language(tmp_path, "xx")
    assert language.filler_word == "f"
    assert not language.adapts_english
