"""Build voices and speakers from `SpeechSettings`, the core's own settings.

The core does not read the application configuration: whoever embeds it fills
`SpeechSettings` (the app does it in `alaud.speech_config`).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from alaud.speech.english import EnglishPronouncer
from alaud.speech.language import Language
from alaud.speech.phonemes import EspeakPhonemizer, SpeechPhonemizer
from alaud.speech.pronunciation import PronunciationError, SpeechNormalizer
from alaud.speech.speaker import Backend, SayBackend, SherpaBackend, SoundDeviceOutput
from alaud.speech.tts import SherpaVoice, TtsError

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SpeechSettings:
    """How to speak; empty `voice` / `say_voice` mean "the language pack's own".
    `voice` is a folder in `models_dir`; `speaker` picks a voice inside a multi-voice model."""

    languages_dir: Path
    models_dir: Path
    engine: str
    voice: str
    say_voice: str
    speed: float
    num_threads: int
    provider: str
    block_ms: int
    output_device: str
    speaker: int = 0


def create_backend(settings: SpeechSettings, language: Language, normalize: bool = True) -> Backend:
    """Piper through sherpa-onnx when configured and available, otherwise macOS `say`.

    With `normalize` off the text goes to the voice as written (`alaud say --raw`).
    """
    if settings.engine == "sherpa":
        english = load_english(language) if normalize else None
        try:
            voice = create_sherpa_voice(settings, language, english)
        except (TtsError, ImportError, OSError) as exc:
            log.warning("voice for %s unavailable, falling back to say: %s", language.code, exc)
        else:
            output = SoundDeviceOutput(settings.output_device)
            normalizer = load_normalizer(language, english) if normalize else None
            return SherpaBackend(voice, output, settings.speed, settings.block_ms, normalizer)
    return SayBackend(settings.say_voice or language.say_voice, settings.block_ms)


def create_sherpa_voice(
    settings: SpeechSettings, language: Language, english: EnglishPronouncer | None = None
) -> SherpaVoice:
    """The Piper voice of `language`: espeak-ng for its words, CMU for English words."""
    phonemizer = SpeechPhonemizer(
        EspeakPhonemizer(language.espeak_voice),
        english.ipa if english is not None else None,
        language.filler_word,
    )
    voice_dir = settings.models_dir / (settings.voice or language.voice)
    return SherpaVoice(
        voice_dir, settings.num_threads, settings.provider, phonemizer, settings.speaker
    )


def load_english(language: Language) -> EnglishPronouncer | None:
    """English adaptation for `language`; None for English itself, or (with a warning)
    if unavailable: English words are then read with the language's own rules."""
    if not language.adapts_english:
        return None
    try:
        return EnglishPronouncer.load(language)
    except (PronunciationError, ImportError) as exc:
        log.warning("English pronunciations unavailable: %s", exc)
        return None


def load_normalizer(
    language: Language, english: EnglishPronouncer | None = None
) -> SpeechNormalizer | None:
    """The pronunciation rules of `language`, or None (with a warning) if unreadable."""
    try:
        normalizer = SpeechNormalizer.load(language.path, english)
    except PronunciationError as exc:
        log.warning("pronunciation rules unavailable: %s", exc)
        return None
    log.info("%s pronunciation: %d dictionary entries", language.code, len(normalizer.lexicon))
    return normalizer
