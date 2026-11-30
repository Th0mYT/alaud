"""Compare speech-to-text models on phrases read aloud at the microphone.

For each phrase of `languages/<code>/dictation.txt` (or `--text`): press Enter, read it,
press Enter again; every downloaded STT model of `models.toml` transcribes the same
recording (with `--providers cpu coreml`, once per execution provider). Prints the raw text
(punctuation included: the WER ignores it), time and word error rate (WER), then a summary.
Audio stays in memory.
Run: uv run scripts/compare_stt.py [--language CODE] [--models NAME ...]
     [--providers cpu coreml] [--text "phrase"]
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field

from alaud.audio import Recorder
from alaud.config import PROVIDERS, load_config, resolve_path
from alaud.models import load_manifest
from alaud.speech.language import LanguageError, read_phrases
from alaud.speech_config import current_language
from alaud.stt import SttError, Transcriber, word_errors


@dataclass
class Score:
    errors: int = 0
    words: int = 0
    seconds: float = 0.0
    audio_seconds: float = 0.0
    texts: list[str] = field(default_factory=list)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare speech-to-text models at the mic.")
    parser.add_argument("--language", metavar="CODE", help="language pack (default: configured)")
    parser.add_argument("--models", nargs="+", metavar="NAME", help="STT models to compare")
    parser.add_argument(
        "--providers",
        nargs="+",
        choices=sorted(PROVIDERS),
        metavar="NAME",
        help="execution providers to compare: cpu, coreml (default: configured)",
    )
    parser.add_argument("--text", help="a single phrase instead of the pack's dictation.txt")
    args = parser.parse_args()

    config = load_config()
    try:
        language = current_language(config, args.language)
    except LanguageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    models_dir = resolve_path(config.paths.models_dir)
    specs = load_manifest(resolve_path(config.paths.models_manifest))
    names = args.models or [s.name for s in specs if s.purpose == "stt"]
    providers = args.providers or [config.stt.provider]

    transcribers: dict[str, Transcriber] = {}
    for name in names:
        model_dir = models_dir / name
        if not model_dir.exists():
            print(f"skip {name}: not downloaded (scripts/download_models.py --only {name})")
            continue
        for provider in providers:
            label = f"{name}@{provider}" if len(providers) > 1 else name
            started = time.monotonic()
            try:
                transcribers[label] = Transcriber(
                    model_dir, language.code, config.stt.num_threads, provider
                )
            except (SttError, ImportError, OSError, RuntimeError) as exc:
                print(f"skip {label}: {exc}")
                continue
            kind = transcribers[label].kind
            print(f"loaded {label} ({kind}) in {time.monotonic() - started:.1f} s")
    if not transcribers:
        print("error: no STT model available", file=sys.stderr)
        return 1

    phrases = [args.text] if args.text else read_phrases(language.dictation_path)
    recorder = Recorder(config.audio.sample_rate, config.audio.input_device)
    scores = {name: Score() for name in transcribers}
    width = max(len(name) for name in transcribers)
    try:
        for index, phrase in enumerate(phrases, 1):
            print(f"\n[{index}/{len(phrases)}] {phrase}")
            input("  Enter to start recording...")
            recorder.start()
            input("  recording, Enter to stop...")
            samples = recorder.stop()
            duration = len(samples) / recorder.sample_rate
            for name, transcriber in transcribers.items():
                started = time.monotonic()
                text = transcriber.transcribe(samples, recorder.sample_rate)
                elapsed = time.monotonic() - started
                errors, count = word_errors(phrase, text)
                score = scores[name]
                score.errors += errors
                score.words += count
                score.seconds += elapsed
                score.audio_seconds += duration
                rate = errors / count if count else 0.0
                print(f"  {name:{width}}  {elapsed * 1000:6.0f} ms  WER {rate:4.0%}  {text}")
    except (KeyboardInterrupt, EOFError):
        print("\ninterrupted")

    print("\nsummary (WER over all words; RTF = transcription time / audio time)")
    for name, score in scores.items():
        if not score.words:
            continue
        wer = score.errors / score.words
        rtf = score.seconds / score.audio_seconds if score.audio_seconds else 0.0
        print(f"  {name:{width}}  WER {wer:5.1%}  RTF {rtf:.3f}  total {score.seconds:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
