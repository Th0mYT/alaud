"""Voice activity detection: splits a continuous sample stream into spoken segments (Silero)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

MS_PER_S = 1000


class VadError(RuntimeError):
    """Raised when the VAD model cannot be found."""


class Detector(Protocol):
    """The subset of sherpa_onnx.VoiceActivityDetector used here."""

    def accept_waveform(self, samples: list[float]) -> None: ...
    def empty(self) -> bool: ...
    def pop(self) -> None: ...
    def flush(self) -> None: ...

    @property
    def front(self) -> Any: ...


class Segmenter:
    """Feed samples as they arrive; get back each segment once it is followed by silence."""

    def __init__(self, detector: Detector) -> None:
        self._detector = detector

    def feed(self, samples: Sequence[float]) -> list[list[float]]:
        if samples:
            self._detector.accept_waveform(list(samples))
        return self._drain()

    def flush(self) -> list[list[float]]:
        """End of stream: the segment still in progress, if any."""
        self._detector.flush()
        return self._drain()

    def _drain(self) -> list[list[float]]:
        segments = []
        while not self._detector.empty():
            segments.append(list(self._detector.front.samples))
            self._detector.pop()
        return segments


def find_vad_model(model_dir: Path) -> Path:
    found = sorted(model_dir.glob("*.onnx"))
    if len(found) != 1:
        raise VadError(f"{model_dir}: expected one .onnx VAD model, found {len(found)}")
    return found[0]


def create_segmenter(
    model_dir: Path, sample_rate: int, threshold: float, min_silence_ms: int
) -> Segmenter:
    import sherpa_onnx

    config = sherpa_onnx.VadModelConfig()
    config.silero_vad.model = str(find_vad_model(model_dir))
    config.silero_vad.threshold = threshold
    config.silero_vad.min_silence_duration = min_silence_ms / MS_PER_S
    config.sample_rate = sample_rate
    return Segmenter(sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=60))
