"""Show how the pronunciation rules rewrite the control phrases, and optionally speak them.

Phrases come from the language pack (`languages/<code>/samples.txt`). English words
recognized automatically are shown as ‹word›; --ipa also prints the phonemes sent to
the voice.
"""

from __future__ import annotations

import argparse
import sys

from alaud.config import load_config
from alaud.speech.factory import create_backend, create_sherpa_voice, load_english
from alaud.speech.language import LanguageError, read_phrases
from alaud.speech.pronunciation import PronunciationError, SpeechNormalizer, render
from alaud.speech.speaker import Speaker
from alaud.speech.tts import TtsError
from alaud.speech_config import current_language, speech_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the pronunciation rules.")
    parser.add_argument("--language", metavar="CODE", help="language pack (default: configured)")
    parser.add_argument("--speak", action="store_true", help="also speak each phrase")
    parser.add_argument(
        "--voice", metavar="NAME", help="voice: a model in models.toml, or model:speaker (Kokoro)"
    )
    parser.add_argument("--ipa", action="store_true", help="also print the phonemes")
    parser.add_argument("--text", action="append", help="phrase to check (instead of the samples)")
    args = parser.parse_args(argv)

    config = load_config()
    try:
        language = current_language(config, args.language)
        english = load_english(language)
        normalizer = SpeechNormalizer.load(language.path, english)
        voice = (
            create_sherpa_voice(
                speech_settings(config, args.language, args.voice), language, english
            )
            if args.ipa
            else None
        )
    except (LanguageError, PronunciationError, TtsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    speaker = (
        Speaker(create_backend(speech_settings(config, args.language, args.voice), language))
        if args.speak
        else None
    )

    phrases = args.text or read_phrases(language.samples_path)
    print(f"Language: {language.name} ({language.code})")
    try:
        for index, phrase in enumerate(phrases, start=1):
            normalized = normalizer.apply(phrase)
            print(f"\n[{index}/{len(phrases)}] {phrase}")
            print(f"  → {render(normalized)}")
            if voice is not None:
                print(f"  /{voice.phonemes(normalized)}/")
            if speaker is not None:
                speaker.speak(phrase)
                speaker.wait()
    except KeyboardInterrupt:
        if speaker is not None:
            speaker.stop()
        print("\ninterrupted", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
