"""Speech to text with sherpa-onnx offline recognizers: Whisper or NeMo Parakeet (transducer)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOKENS_PATTERN = "*tokens.txt"
INT8_MARK = ".int8."
WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")


class SttError(RuntimeError):
    """Raised when a speech-to-text model cannot be found or loaded."""


@dataclass(frozen=True)
class SttFiles:
    """The files of an extracted model; a joiner means a transducer (Parakeet), none Whisper."""

    encoder: Path
    decoder: Path
    joiner: Path | None
    tokens: Path

    @property
    def kind(self) -> str:
        return "transducer" if self.joiner is not None else "whisper"


def _pick(model_dir: Path, role: str) -> Path | None:
    """The `role` model file, preferring the int8 version (faster on CPU)."""
    found = sorted(model_dir.rglob(f"*{role}*.onnx"))
    int8 = [path for path in found if INT8_MARK in path.name]
    chosen = int8 or found
    if len(chosen) > 1:
        raise SttError(f"{model_dir}: more than one {role} model: {[p.name for p in chosen]}")
    return chosen[0] if chosen else None


def find_stt_files(model_dir: Path) -> SttFiles:
    encoder, decoder, joiner = (_pick(model_dir, role) for role in ("encoder", "decoder", "joiner"))
    tokens = sorted(model_dir.rglob(TOKENS_PATTERN))
    if encoder is None or decoder is None or len(tokens) != 1:
        raise SttError(f"{model_dir}: expected encoder, decoder and one tokens file")
    return SttFiles(encoder=encoder, decoder=decoder, joiner=joiner, tokens=tokens[0])


class Transcriber:
    """One loaded recognizer; `language` is used by Whisper (Parakeet detects it)."""

    def __init__(self, model_dir: Path, language: str, num_threads: int, provider: str) -> None:
        import sherpa_onnx

        files = find_stt_files(model_dir)
        self.kind = files.kind
        recognizer = sherpa_onnx.OfflineRecognizer
        if files.joiner is not None:
            self._recognizer: Any = recognizer.from_transducer(
                encoder=str(files.encoder),
                decoder=str(files.decoder),
                joiner=str(files.joiner),
                tokens=str(files.tokens),
                num_threads=num_threads,
                provider=provider,
                model_type="nemo_transducer",
            )
        else:
            self._recognizer = recognizer.from_whisper(
                encoder=str(files.encoder),
                decoder=str(files.decoder),
                tokens=str(files.tokens),
                language=language,
                task="transcribe",
                num_threads=num_threads,
                provider=provider,
            )

    def transcribe(self, samples: Sequence[float], sample_rate: int) -> str:
        stream = self._recognizer.create_stream()
        stream.accept_waveform(sample_rate, list(samples))
        self._recognizer.decode_stream(stream)
        return str(stream.result.text).strip()


def words(text: str) -> list[str]:
    """Lowercase words, without punctuation (config.toml → config, toml)."""
    return WORD.findall(text.lower())


def word_errors(reference: str, hypothesis: str) -> tuple[int, int]:
    """(substitutions + insertions + deletions, words in the reference): the word error rate
    of `scripts/compare_stt.py` is the first divided by the second."""
    ref, hyp = words(reference), words(hypothesis)
    previous = list(range(len(hyp) + 1))
    for i, ref_word in enumerate(ref, 1):
        current = [i]
        for j, hyp_word in enumerate(hyp, 1):
            current.append(
                min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ref_word != hyp_word))
            )
        previous = current
    return previous[-1], len(ref)
