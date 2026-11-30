from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from alaud.config import Config, load_config
from alaud.models import ModelError
from alaud.setup import missing_specs, required_models
from alaud.speech_config import current_language, split_voice


def config_in(tmp_path: Path, engine: str = "sherpa", voice: str = "") -> Config:
    config = load_config()
    paths = dataclasses.replace(config.paths, models_dir=str(tmp_path))
    tts = dataclasses.replace(config.tts, engine=engine, voice=voice)
    return dataclasses.replace(config, paths=paths, tts=tts)


def test_voice_only_needs_the_language_voice(tmp_path: Path) -> None:
    config = config_in(tmp_path, voice="", engine="sherpa")
    language = current_language(config, "it")
    assert required_models(config, language, listen=False) == [split_voice(language.voice)[0]]


def test_listening_adds_vad_and_stt(tmp_path: Path) -> None:
    config = config_in(tmp_path, voice="", engine="sherpa")
    names = required_models(config, current_language(config, "it"), listen=True)
    assert names[1:] == [config.vad.model, config.stt.model]


def test_say_engine_needs_no_voice_model(tmp_path: Path) -> None:
    config = config_in(tmp_path, engine="say")
    assert required_models(config, current_language(config, "it"), listen=False) == []


def test_missing_models_skips_downloaded_ones(tmp_path: Path) -> None:
    config = config_in(tmp_path)
    (tmp_path / "silero-vad").mkdir()
    missing = missing_specs(config, ["silero-vad", "whisper-turbo"])
    assert [spec.name for spec in missing] == ["whisper-turbo"]
    with pytest.raises(ModelError):
        missing_specs(config, ["no-such-model"])
