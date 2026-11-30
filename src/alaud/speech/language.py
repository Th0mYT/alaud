"""Language packs: everything that depends on the language of the voice (D-015).

English is the core language of the project: the technical vocabulary of Claude Code is
English everywhere, and `languages/core.toml` holds the English rules shared by every
pack. A pack (`languages/<code>/language.toml`) says how a voice in one language reads
text, English terms included. Packs today: `en` (the default) and `it`.

Besides what the speech core reads, a pack has sections the app reads with `read_pack`:
`[summary]` (`alaud.summary`) and `[ui]` (`alaud.ui_text`).
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LANGUAGE_FILE = "language.toml"
SAMPLES_FILE = "samples.txt"
DICTATION_FILE = "dictation.txt"
CORE_FILE = "core.toml"
REQUIRED_KEYS = (
    "name",
    "code",
    "espeak_voice",
    "voice",
    "say_voice",
    "filler_word",
)


class LanguageError(ValueError):
    """Raised when a language pack is missing or malformed."""


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    espeak_voice: str
    voice: str
    say_voice: str
    filler_word: str
    path: Path
    core_path: Path
    adapts_english: bool

    @property
    def samples_path(self) -> Path:
        return self.path.parent / SAMPLES_FILE

    @property
    def dictation_path(self) -> Path:
        """Phrases to read aloud when comparing speech-to-text models."""
        return self.path.parent / DICTATION_FILE


def available_languages(languages_dir: Path) -> list[str]:
    return sorted(p.parent.name for p in languages_dir.glob(f"*/{LANGUAGE_FILE}"))


def read_phrases(path: Path) -> list[str]:
    """The phrases of a `samples.txt` / `dictation.txt` file: one per line, `#` for comments."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def read_pack(languages_dir: Path, code: str) -> dict[str, Any]:
    """The whole `languages/<code>/language.toml`, as parsed TOML."""
    path = languages_dir / code / LANGUAGE_FILE
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except FileNotFoundError as exc:
        known = ", ".join(available_languages(languages_dir)) or "none"
        raise LanguageError(f"no language pack {code!r} (available: {known})") from exc
    except tomllib.TOMLDecodeError as exc:
        raise LanguageError(f"invalid TOML in {path}: {exc}") from exc


def load_language(languages_dir: Path, code: str) -> Language:
    """Read `languages/<code>/language.toml`; English adaptation is on if it has [english]."""
    path = languages_dir / code / LANGUAGE_FILE
    data = read_pack(languages_dir, code)
    section = data.get("language")
    if not isinstance(section, dict):
        raise LanguageError(f"{path}: missing [language] section")
    values = {key: section.get(key) for key in REQUIRED_KEYS}
    invalid = [key for key, value in values.items() if not isinstance(value, str) or not value]
    if invalid:
        raise LanguageError(f"{path}: [language] needs non-empty strings for {invalid}")
    if values["code"] != code:
        raise LanguageError(f"{path}: code {values['code']!r} does not match folder {code!r}")
    core_path = languages_dir / CORE_FILE
    if not core_path.exists():
        raise LanguageError(f"missing English core rules: {core_path}")
    return Language(
        code=code,
        name=str(values["name"]),
        espeak_voice=str(values["espeak_voice"]),
        voice=str(values["voice"]),
        say_voice=str(values["say_voice"]),
        filler_word=str(values["filler_word"]),
        path=path,
        core_path=core_path,
        adapts_english="english" in data,
    )
