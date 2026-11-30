"""Quick settings chosen from the tray (language, voice, speed) and saved in the override file.

The override file is edited line by line, so that the user's comments and layout stay as they
are (D-025): a key is replaced inside its section, otherwise added to the section, otherwise
the section is added at the end. The result is validated by loading the configuration again;
if it is invalid, the previous text is put back.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from alaud.config import (
    Config,
    ConfigError,
    config_override_path,
    load_config,
    resolve_path,
    user_config_path,
)
from alaud.models import ModelError, load_manifest

SPEEDS = (0.8, 0.9, 1.0, 1.1, 1.25)
TTS_PURPOSE = "tts"

Value = str | float | int | bool

_HEADER = re.compile(r"^\s*\[\s*([A-Za-z0-9_.-]+)\s*\]\s*(?:#.*)?$")
_ANY_HEADER = re.compile(r"^\s*\[")


@dataclass(frozen=True)
class Setting:
    section: str
    key: str
    value: Value


def toml_value(value: Value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)  # a valid TOML basic string
    return repr(value)


def _indent(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def set_value(text: str, setting: Setting) -> str:
    """`text` (TOML) with `setting` applied, comments and layout kept."""
    lines = text.splitlines()
    line = f"{setting.key} = {toml_value(setting.value)}"
    key = re.compile(rf"^(\s*){re.escape(setting.key)}\s*=")
    start = next(
        (i for i, row in enumerate(lines) if (m := _HEADER.match(row)) and m[1] == setting.section),
        None,
    )
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [f"[{setting.section}]", line]
        return "\n".join(lines) + "\n"
    end = next((i for i in range(start + 1, len(lines)) if _ANY_HEADER.match(lines[i])), len(lines))
    indent = _indent(lines[start])
    for i in range(start + 1, end):
        if m := key.match(lines[i]):
            lines[i] = m[1] + line
            return "\n".join(lines) + "\n"
        if lines[i].strip() and not lines[i].lstrip().startswith("#"):
            indent = _indent(lines[i])
    last = max((i for i in range(start, end) if lines[i].strip()), default=start)
    lines.insert(last + 1, indent + line)
    return "\n".join(lines) + "\n"


def settings_path() -> Path:
    """Where quick settings are saved: the active override file, else the user's config."""
    return config_override_path() or user_config_path()


def save(changes: Sequence[Setting], path: Path | None = None) -> Config:
    """Write `changes` to the override file and return the new configuration.
    Raises ConfigError (file left as it was) if the result is not valid."""
    path = path or settings_path()
    before = path.read_text(encoding="utf-8") if path.exists() else None
    text = before or ""
    for change in changes:
        text = set_value(text, change)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    try:
        return load_config(override=path)
    except ConfigError:
        if before is None:
            path.unlink()
        else:
            path.write_text(before, encoding="utf-8")
        raise


def downloaded_voices(config: Config, language: str) -> list[str]:
    """Voices of `language` whose model folder is in the models directory: single-voice
    models by name, voices of multi-voice models as 'model:voice'."""
    models_dir = resolve_path(config.paths.models_dir)
    try:
        specs = load_manifest(resolve_path(config.paths.models_manifest))
    except ModelError:
        return []
    voices = []
    for spec in specs:
        if spec.purpose != TTS_PURPOSE or not (models_dir / spec.name).exists():
            continue
        if spec.language == language:
            voices.append(spec.name)
        voices += [f"{spec.name}:{name}" for name in spec.speakers.get(language, {})]
    return voices


def languages(config: Config) -> list[tuple[str, str]]:
    """(code, name) of the language packs that have at least one downloaded voice."""
    from alaud.speech.language import LanguageError, available_languages, load_language

    languages_dir = resolve_path(config.paths.languages)
    found = []
    for code in available_languages(languages_dir):
        if not downloaded_voices(config, code):
            continue
        try:
            found.append((code, load_language(languages_dir, code).name))
        except LanguageError:
            continue
    return found


def current_voice(config: Config) -> str:
    """The voice in use: `[tts] voice`, else the language pack's."""
    from alaud.speech_config import effective_voice

    return effective_voice(config)


def voice_label(name: str, language: str) -> str:
    """'piper-it-paola-medium' → 'paola-medium (Piper)';
    'kokoro-multi-lang-v1_0:im_nicola' → 'nicola (Kokoro)'."""
    from alaud.speech_config import split_voice

    model, speaker = split_voice(name)
    if speaker:
        family = model.split("-", 1)[0].capitalize()
        return f"{speaker.split('_', 1)[-1]} ({family})"
    prefix = f"piper-{language}-"
    if name.startswith(prefix):
        return f"{name[len(prefix) :]} (Piper)"
    return name


def language_changes(code: str) -> list[Setting]:
    """Changing language also returns to that language's own voice."""
    return [Setting("language", "code", code), Setting("tts", "voice", "")]
