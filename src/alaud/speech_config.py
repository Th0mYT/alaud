"""Wiring between the application configuration and the speech core (`alaud.speech`)."""

from __future__ import annotations

from alaud.config import Config, resolve_path
from alaud.speech.factory import SpeechSettings
from alaud.speech.language import Language, LanguageError, load_language

SPEAKER_SEPARATOR = ":"


def split_voice(name: str) -> tuple[str, str]:
    """'model:voice' → ('model', 'voice'); a plain model name has no voice part."""
    model, _, speaker = name.partition(SPEAKER_SEPARATOR)
    return model, speaker


def speaker_id(config: Config, voice: str) -> int:
    """The id of `voice` ('model:voice') in its multi-voice model, from the manifest."""
    from alaud.models import ModelError, load_manifest

    model, speaker = split_voice(voice)
    if not speaker:
        return 0
    try:
        specs = load_manifest(resolve_path(config.paths.models_manifest))
    except ModelError as exc:
        raise LanguageError(str(exc)) from exc
    for spec in specs:
        if spec.name == model:
            for voices in spec.speakers.values():
                if speaker in voices:
                    return voices[speaker]
    raise LanguageError(f"unknown voice {voice!r} (speakers in models.toml)")


def chosen_voice(config: Config, language: str | None = None, voice: str | None = None) -> str:
    """The voice asked for: `voice` if given; `[tts] voice` for the configured language; empty
    otherwise (meaning "the language pack's own"), since `[tts] voice` belongs to the
    configured language."""
    if voice is not None:
        return voice
    if language is None or language == config.language.code:
        return config.tts.voice
    return ""


def effective_voice(config: Config, language: str | None = None, voice: str | None = None) -> str:
    """The voice that will speak (`model` or `model:speaker`): `chosen_voice`, else the
    language pack's own. The one place that decides it, for speech, setup and the menu."""
    return chosen_voice(config, language, voice) or current_language(config, language).voice


def speech_settings(
    config: Config, language: str | None = None, voice: str | None = None
) -> SpeechSettings:
    """Settings for the speech core; `language` and `voice` override the configuration
    (`alaud say --language --voice`)."""
    tts = config.tts
    # resolved here, not in the speech core: a pack voice may be `model:speaker` (Kokoro), and
    # only the app knows the speaker ids (models.toml)
    name = effective_voice(config, language, voice)
    return SpeechSettings(
        languages_dir=resolve_path(config.paths.languages),
        models_dir=resolve_path(config.paths.models_dir),
        engine=tts.engine,
        voice=split_voice(name)[0],
        speaker=speaker_id(config, name),
        say_voice=tts.fallback_say_voice,
        speed=tts.speed,
        num_threads=tts.num_threads,
        provider=tts.provider,
        block_ms=tts.block_ms,
        output_device=config.audio.output_device,
    )


def current_language(config: Config, code: str | None = None) -> Language:
    """The configured language pack, or the one named by `code`."""
    return load_language(resolve_path(config.paths.languages), code or config.language.code)
