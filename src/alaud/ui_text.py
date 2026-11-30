"""Texts of the tray menu, from the `[ui]` section of the language packs (D-015, D-032).

English (`languages/en`) is the base: a pack that lacks a key falls back to the English text.
Not part of the speech core (D-016): the app reads these, the voice never does.
"""

from __future__ import annotations

from pathlib import Path

from alaud.speech.language import LanguageError, read_pack

SECTION = "ui"
BASE_LANGUAGE = "en"


class UiText:
    """`text(code, key, **fields)`: the menu text `key` in language `code`, formatted."""

    def __init__(self, languages_dir: Path) -> None:
        self._dir = languages_dir
        self._packs: dict[str, dict[str, str]] = {}

    def _pack(self, code: str) -> dict[str, str]:
        if code not in self._packs:
            try:
                data = read_pack(self._dir, code)
            except LanguageError:
                data = {}
            section = data.get(SECTION, {})
            self._packs[code] = {
                str(key): str(value) for key, value in section.items() if isinstance(value, str)
            }
        return self._packs[code]

    def __call__(self, code: str, key: str, **fields: str) -> str:
        template = self._pack(code).get(key) or self._pack(BASE_LANGUAGE).get(key) or key
        return template.format(**fields) if fields else template
