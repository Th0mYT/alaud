from __future__ import annotations

import tomllib
from pathlib import Path

from alaud.paths import SOURCE_ROOT as PROJECT_ROOT
from alaud.ui_text import BASE_LANGUAGE, SECTION, UiText

LANGUAGES = PROJECT_ROOT / "languages"


def _keys(code: str) -> set[str]:
    with (LANGUAGES / code / "language.toml").open("rb") as handle:
        return set(tomllib.load(handle)[SECTION])


def test_every_pack_translates_only_known_keys() -> None:
    base = _keys(BASE_LANGUAGE)
    for pack in LANGUAGES.iterdir():
        if (pack / "language.toml").exists():
            assert _keys(pack.name) <= base, pack.name


def test_italian_is_complete() -> None:
    assert _keys("it") == _keys(BASE_LANGUAGE)


def test_text_in_language_with_fields() -> None:
    text = UiText(LANGUAGES)
    assert text("it", "quit") == "Esci"
    assert text("en", "quit") == "Quit"
    assert text("it", "error", error="boom") == "Errore: boom"


def test_missing_key_or_pack_falls_back_to_english(tmp_path: Path) -> None:
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / "language.toml").write_text('[ui]\nquit = "Quit"\n', encoding="utf-8")
    (tmp_path / "xx").mkdir()
    (tmp_path / "xx" / "language.toml").write_text("[ui]\n", encoding="utf-8")
    text = UiText(tmp_path)
    assert text("xx", "quit") == "Quit"
    assert text("zz", "quit") == "Quit"
    assert text("xx", "unknown") == "unknown"
