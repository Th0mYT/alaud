from __future__ import annotations

import dataclasses

from alaud.config import load_config
from alaud.paths import SOURCE_ROOT as PROJECT_ROOT
from alaud.speech_config import chosen_voice, current_language, speaker_id, speech_settings


def test_speech_settings_from_config() -> None:
    config = load_config()
    settings = speech_settings(config)
    assert settings.languages_dir == PROJECT_ROOT / config.paths.languages
    assert settings.models_dir.is_absolute()
    assert settings.engine == config.tts.engine
    assert settings.say_voice == config.tts.fallback_say_voice


def test_current_language_defaults_to_config() -> None:
    config = load_config()
    assert current_language(config).code == config.language.code
    assert current_language(config, "en").code == "en"


def test_multi_voice_model_name_gives_folder_and_speaker() -> None:
    import dataclasses

    from alaud.config import load_config
    from alaud.speech.language import LanguageError
    from alaud.speech_config import speech_settings, split_voice

    assert split_voice("kokoro-multi-lang-v1_0:im_nicola") == (
        "kokoro-multi-lang-v1_0",
        "im_nicola",
    )
    assert split_voice("piper-it-name-medium") == ("piper-it-name-medium", "")
    config = load_config()
    tts = dataclasses.replace(config.tts, voice="kokoro-multi-lang-v1_0:im_nicola")
    settings = speech_settings(dataclasses.replace(config, tts=tts))
    assert settings.voice == "kokoro-multi-lang-v1_0" and settings.speaker == 36
    tts = dataclasses.replace(config.tts, voice="kokoro-multi-lang-v1_0:nobody")
    try:
        speech_settings(dataclasses.replace(config, tts=tts))
    except LanguageError:
        pass
    else:
        raise AssertionError("unknown voice accepted")


def test_other_language_uses_its_own_voice() -> None:
    config = load_config()
    config = dataclasses.replace(
        config,
        language=dataclasses.replace(config.language, code="it"),
        tts=dataclasses.replace(config.tts, voice="piper-it-name-medium"),
    )
    assert chosen_voice(config) == "piper-it-name-medium"
    assert chosen_voice(config, "it") == "piper-it-name-medium"
    assert chosen_voice(config, "en") == ""  # the English pack's voice, not the Italian one
    assert chosen_voice(config, "en", "kokoro-multi-lang-v1_0:af_heart").endswith("af_heart")


def test_english_kokoro_voices_have_ids() -> None:
    config = load_config()
    assert speaker_id(config, "kokoro-multi-lang-v1_0:af_heart") == 3
    assert speaker_id(config, "kokoro-multi-lang-v1_0:bm_george") == 26
