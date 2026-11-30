"""Compare the TTS voices of a language: same phrases, each voice, played in turn.

Voices are the downloaded ones of `models.toml` for the language (Piper models, and each
Kokoro voice listed under `speakers`); on macOS, `say` with the language's fallback voice is
added as a reference. Playback uses macOS `afplay`; elsewhere use --no-play and --keep.
Audio is written to a temporary directory and deleted at the end, unless --keep is given.
"""

from __future__ import annotations

import argparse
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from alaud.config import Config, load_config
from alaud.settings import downloaded_voices
from alaud.speech.factory import create_sherpa_voice, load_english, load_normalizer
from alaud.speech.language import Language, LanguageError, read_phrases
from alaud.speech.tts import Audio, TtsError, play_wav, say_to_wav, write_wav
from alaud.speech_config import current_language, speech_settings

Synthesizer = Callable[[str, Path], Audio]


@dataclass
class Engine:
    label: str
    synthesize: Synthesizer
    load_s: float = 0.0
    rtfs: list[float] = field(default_factory=list)
    synth_times: list[float] = field(default_factory=list)


def sherpa_engine(name: str, config: Config, language: Language) -> Engine:
    """A voice (`model` or `model:speaker`) with the same pronunciation pipeline the app uses."""
    started = time.monotonic()
    english = load_english(language)
    normalizer = load_normalizer(language, english)
    settings = speech_settings(config, language.code, name)
    voice = create_sherpa_voice(settings, language, english)
    load_s = time.monotonic() - started

    def synthesize(text: str, destination: Path) -> Audio:
        spoken = normalizer.apply(text) if normalizer is not None else text
        audio = voice.synthesize(spoken, speed=settings.speed)
        write_wav(audio, destination)
        return audio

    return Engine(label=name, synthesize=synthesize, load_s=load_s)


def say_engine(voice: str) -> Engine:
    def synthesize(text: str, destination: Path) -> Audio:
        return say_to_wav(text, voice, destination)

    return Engine(label=f"say-{voice}", synthesize=synthesize)


def build_engines(config: Config, language: Language, only: list[str] | None) -> list[Engine]:
    """Every downloaded voice of the language (Kokoro voices one by one), plus macOS `say`."""
    engines: list[Engine] = []
    for name in downloaded_voices(config, language.code):
        if only and name not in only:
            continue
        try:
            engines.append(sherpa_engine(name, config, language))
        except (TtsError, LanguageError) as exc:
            print(f"skip {name}: {exc}", file=sys.stderr)
    say_voice = config.tts.fallback_say_voice or language.say_voice
    say_label = f"say-{say_voice}"
    if sys.platform == "darwin" and (not only or say_label in only):
        engines.append(say_engine(say_voice))
    return engines


def run(engines: list[Engine], phrases: list[str], workdir: Path, play: bool) -> None:
    for p_index, phrase in enumerate(phrases, start=1):
        print(f"\n[{p_index}/{len(phrases)}] «{phrase}»")
        for e_index, engine in enumerate(engines, start=1):
            destination = workdir / f"{p_index:02d}-{e_index:02d}-{engine.label}.wav"
            started = time.monotonic()
            try:
                audio = engine.synthesize(phrase, destination)
            except TtsError as exc:
                print(f"  ✗ {engine.label}: {exc}")
                continue
            synth_s = time.monotonic() - started
            rtf = synth_s / audio.duration_s if audio.duration_s else 0.0
            engine.synth_times.append(synth_s)
            engine.rtfs.append(rtf)
            print(
                f"  ▶ {engine.label:28} synthesis {synth_s:5.2f}s  "
                f"audio {audio.duration_s:5.2f}s  RTF {rtf:.3f}"
            )
            if play:
                play_wav(destination)


def print_summary(engines: list[Engine]) -> None:
    print("\nSummary (RTF < 1 = faster than real time)")
    width = max([len("voice")] + [len(engine.label) for engine in engines])
    print(f"  {'voice':{width}} {'load':>7} {'avg synth':>10} {'avg RTF':>8}")
    for engine in engines:
        if not engine.rtfs:
            continue
        print(
            f"  {engine.label:{width}} {engine.load_s:6.2f}s "
            f"{statistics.mean(engine.synth_times):9.2f}s {statistics.mean(engine.rtfs):8.3f}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare the TTS voices of a language.")
    parser.add_argument("--language", metavar="CODE", help="language pack (default: configured)")
    parser.add_argument("--voices", action="append", metavar="NAME", help="only these voices")
    parser.add_argument("--text", action="append", help="phrase to read (instead of the samples)")
    parser.add_argument("--no-play", action="store_true", help="measure only, do not play")
    parser.add_argument("--keep", type=Path, metavar="DIR", help="keep the WAV files in DIR")
    args = parser.parse_args(argv)

    config = load_config()
    try:
        language = current_language(config, args.language)
    except LanguageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    engines = build_engines(config, language, args.voices)
    if not engines:
        print("error: no voices available", file=sys.stderr)
        return 1
    phrases = args.text or read_phrases(language.samples_path)
    print("Voices: " + ", ".join(engine.label for engine in engines))

    try:
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            run(engines, phrases, args.keep, play=not args.no_play)
        else:
            with tempfile.TemporaryDirectory(prefix="alaud-voices-") as tmp:
                run(engines, phrases, Path(tmp), play=not args.no_play)
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
    print_summary(engines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
