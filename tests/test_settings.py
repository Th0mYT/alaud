from __future__ import annotations

import dataclasses
import tomllib
from pathlib import Path

import pytest

from alaud import settings
from alaud.config import ConfigError, load_config
from alaud.settings import Setting, set_value

LOCAL = """# my settings
  [stt]
  provider = "coreml"   # faster

  [vad]
  min_silence_ms = 400
"""


def test_replaces_a_key_in_its_section_keeping_comments() -> None:
    text = set_value(LOCAL, Setting("stt", "provider", "cpu"))
    assert text == LOCAL.replace('"coreml"   # faster', '"cpu"')


def test_adds_a_key_to_its_section_with_the_same_indent() -> None:
    text = set_value(LOCAL, Setting("stt", "num_threads", 2))
    assert '  provider = "coreml"   # faster\n  num_threads = 2\n\n  [vad]' in text
    assert tomllib.loads(text)["stt"] == {"provider": "coreml", "num_threads": 2}


def test_adds_a_missing_section_at_the_end() -> None:
    text = set_value(LOCAL, Setting("tts", "speed", 1.25))
    assert text.startswith(LOCAL)
    assert tomllib.loads(text)["tts"] == {"speed": 1.25}


def test_empty_file_and_value_types() -> None:
    text = set_value("", Setting("tts", "voice", 'a "b"'))
    text = set_value(text, Setting("debug", "enabled", False))
    assert tomllib.loads(text) == {"tts": {"voice": 'a "b"'}, "debug": {"enabled": False}}


def test_array_of_tables_ends_a_section() -> None:
    text = set_value(
        '[tts]\nspeed = 1.0\n\n[[adapters]]\nname = "x"\n', Setting("tts", "voice", "v")
    )
    assert tomllib.loads(text)["tts"] == {"speed": 1.0, "voice": "v"}
    assert tomllib.loads(text)["adapters"] == [{"name": "x"}]


def test_save_writes_and_validates(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    config = settings.save([*settings.language_changes("en"), Setting("tts", "speed", 0.9)], path)
    assert config.language.code == "en" and config.tts.voice == "" and config.tts.speed == 0.9


def test_save_restores_the_file_when_invalid(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(LOCAL, encoding="utf-8")
    with pytest.raises(ConfigError):
        settings.save([Setting("tts", "engine", "nonsense")], path)
    assert path.read_text(encoding="utf-8") == LOCAL


def test_save_removes_a_new_file_when_invalid(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    with pytest.raises(ConfigError):
        settings.save([Setting("tts", "engine", "nonsense")], path)
    assert not path.exists()


def test_voices_and_languages_follow_the_downloads(tmp_path: Path) -> None:
    config = load_config()
    config = dataclasses.replace(
        config, paths=dataclasses.replace(config.paths, models_dir=str(tmp_path))
    )
    assert settings.downloaded_voices(config, "it") == []
    assert settings.languages(config) == []
    (tmp_path / "whisper-turbo").mkdir()  # not a voice
    assert settings.downloaded_voices(config, "it") == []
    (tmp_path / "kokoro-multi-lang-v1_0").mkdir()
    assert settings.downloaded_voices(config, "it") == [
        "kokoro-multi-lang-v1_0:im_nicola",
        "kokoro-multi-lang-v1_0:if_sara",
    ]
    assert settings.downloaded_voices(config, "en") == [
        "kokoro-multi-lang-v1_0:af_heart",
        "kokoro-multi-lang-v1_0:af_bella",
        "kokoro-multi-lang-v1_0:am_michael",
        "kokoro-multi-lang-v1_0:bm_george",
    ]


def test_single_voice_model_is_listed_for_its_language(tmp_path: Path) -> None:
    manifest = tmp_path / "models.toml"
    manifest.write_text(
        '[[model]]\nname = "piper-it-name-medium"\npurpose = "tts"\n'
        'url = "https://example.com/voice.tar.bz2"\narchive = "tar.bz2"\n'
        'size_bytes = 0\nsha256 = ""\nlanguage = "it"\n',
        encoding="utf-8",
    )
    config = load_config()
    paths = dataclasses.replace(
        config.paths, models_dir=str(tmp_path), models_manifest=str(manifest)
    )
    config = dataclasses.replace(config, paths=paths)
    (tmp_path / "piper-it-name-medium").mkdir()
    assert settings.downloaded_voices(config, "it") == ["piper-it-name-medium"]
    assert settings.downloaded_voices(config, "en") == []
    assert settings.languages(config) == [("it", "Italiano")]


def test_voice_label() -> None:
    assert settings.voice_label("piper-it-name-medium", "it") == "name-medium (Piper)"
    assert settings.voice_label("kokoro-multi-lang-v1_0:im_nicola", "it") == "nicola (Kokoro)"
    assert settings.voice_label("other", "it") == "other"


def test_save_the_push_to_talk_switch(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    assert not settings.save([Setting("hotkey", "enabled", False)], path).hotkey.enabled
    assert "enabled = false" in path.read_text(encoding="utf-8")
    assert settings.save([Setting("hotkey", "enabled", True)], path).hotkey.enabled
