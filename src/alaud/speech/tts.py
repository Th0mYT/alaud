"""Text-to-speech engines: Piper and Kokoro voices via sherpa-onnx, and macOS `say`."""

from __future__ import annotations

import array
import subprocess
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PCM_MAX = 32767
TOKENS_FILE = "tokens.txt"
KOKORO_VOICES_FILE = "voices.bin"


class TtsError(RuntimeError):
    """Raised when a voice cannot be loaded or synthesis fails."""


@dataclass(frozen=True)
class Audio:
    samples: list[float]
    sample_rate: int

    @property
    def duration_s(self) -> float:
        return len(self.samples) / self.sample_rate if self.sample_rate else 0.0


@dataclass(frozen=True)
class VoiceFiles:
    model: Path
    tokens: Path
    #: Kokoro only: the table of voices (speaker embeddings)
    voices: Path | None = None


def find_voice_files(voice_dir: Path) -> VoiceFiles:
    """Locate the model and its phoneme table inside an extracted Piper archive."""
    models = sorted(voice_dir.rglob("*.onnx"))
    tokens = sorted(voice_dir.rglob(TOKENS_FILE))
    if len(models) != 1 or not tokens:
        raise TtsError(
            f"{voice_dir}: expected one .onnx model and {TOKENS_FILE} "
            f"(found {len(models)} models, {len(tokens)} tokens)"
        )
    voices = sorted(voice_dir.rglob(KOKORO_VOICES_FILE))
    return VoiceFiles(model=models[0], tokens=tokens[0], voices=voices[0] if voices else None)


def read_symbols(tokens: Path) -> frozenset[str]:
    """Phoneme symbols the voice knows (`tokens.txt`: one "symbol id" per line)."""
    symbols = set()
    for line in tokens.read_text(encoding="utf-8").splitlines():
        parts = line.rsplit(" ", 1)
        if len(parts) == 2 and parts[1].isdigit():
            symbols.add(parts[0] or " ")
    return frozenset(symbols)


class SherpaVoice:
    """A Piper (VITS) or Kokoro voice loaded through sherpa-onnx 2.x, fed with IPA phonemes.

    `phonemizer` turns the (normalized) text into IPA; symbols the voice does not
    know are dropped. Kokoro is recognized by its `voices.bin`; `speaker` picks one of its
    voices (Piper voices have only speaker 0).
    """

    def __init__(
        self,
        voice_dir: Path,
        num_threads: int,
        provider: str,
        phonemizer: Callable[[str], str],
        speaker: int = 0,
    ) -> None:
        import sherpa_onnx

        files = find_voice_files(voice_dir)
        if files.voices is not None:
            model = sherpa_onnx.OfflineTtsModelConfig(
                kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                    model=str(files.model), voices=str(files.voices), tokens=str(files.tokens)
                ),
                num_threads=num_threads,
                provider=provider,
            )
        else:
            model = sherpa_onnx.OfflineTtsModelConfig(
                vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                    model=str(files.model), lexicon="", tokens=str(files.tokens), data_dir=""
                ),
                num_threads=num_threads,
                provider=provider,
            )
        config = sherpa_onnx.OfflineTtsConfig(model=model, max_num_sentences=1)
        if not config.validate():
            raise TtsError(f"{voice_dir}: invalid sherpa-onnx TTS configuration")
        self._sherpa: Any = sherpa_onnx
        self._tts: Any = sherpa_onnx.OfflineTts(config)
        self._symbols = read_symbols(files.tokens)
        self._phonemizer = phonemizer
        self._speaker = speaker

    def phonemes(self, text: str) -> str:
        """The IPA actually sent to the voice for `text`."""
        return "".join(c for c in self._phonemizer(text) if c in self._symbols)

    def synthesize(self, text: str, speed: float = 1.0) -> Audio:
        codepoints = [ord(c) for c in self.phonemes(text)]
        if not codepoints:
            raise TtsError(f"no phonemes for {text!r}")
        generation = self._sherpa.GenerationConfig()
        generation.sid = self._speaker
        generation.speed = speed
        generation.phoneme_codepoints = [codepoints]
        generated = self._tts.generate("", generation)
        if not len(generated.samples):
            raise TtsError("synthesis produced no audio")
        return Audio(samples=list(generated.samples), sample_rate=int(generated.sample_rate))


def say_to_wav(text: str, voice: str, destination: Path) -> Audio:
    """Synthesize with macOS `say` into a 16-bit WAV file and return its audio.
    Used only by `scripts/compare_voices.py`."""
    command = [
        "say",
        "-v",
        voice,
        "--file-format=WAVE",
        "--data-format=LEI16@22050",
        "-o",
        str(destination),
        text,
    ]
    try:
        subprocess.run(command, check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise TtsError(f"say failed: {exc}") from exc
    return read_wav(destination)


def to_pcm16(samples: list[float]) -> bytes:
    """Convert float samples in [-1, 1] to mono 16-bit native-endian PCM, clipping overflow."""
    return array.array("h", (int(max(-1.0, min(1.0, s)) * PCM_MAX) for s in samples)).tobytes()


def write_wav(audio: Audio, destination: Path) -> None:
    """Write float samples in [-1, 1] as a mono 16-bit WAV file."""
    pcm = to_pcm16(audio.samples)
    with wave.open(str(destination), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(audio.sample_rate)
        out.writeframes(pcm)


def read_wav(source: Path) -> Audio:
    """Read a mono 16-bit WAV file as float samples."""
    with wave.open(str(source), "rb") as wav:
        if wav.getsampwidth() != 2 or wav.getnchannels() != 1:
            raise TtsError(f"{source}: expected mono 16-bit WAV")
        pcm = array.array("h", wav.readframes(wav.getnframes()))
        rate = wav.getframerate()
    return Audio(samples=[s / PCM_MAX for s in pcm], sample_rate=rate)


def play_wav(source: Path) -> None:
    """Play a WAV file with macOS `afplay`, blocking until it ends.
    Used only by `scripts/compare_voices.py`."""
    try:
        subprocess.run(["afplay", str(source)], check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise TtsError(f"afplay failed: {exc}") from exc
