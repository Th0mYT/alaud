from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from alaud.vad import Segmenter, VadError, find_vad_model


@dataclass
class Segment:
    samples: list[float]


class FakeDetector:
    """Closes a segment at every 0.0 sample (silence); flush closes the one in progress."""

    def __init__(self) -> None:
        self.current: list[float] = []
        self.queue: list[Segment] = []

    def accept_waveform(self, samples: list[float]) -> None:
        for sample in samples:
            if sample == 0.0:
                self.flush()
            else:
                self.current.append(sample)

    def flush(self) -> None:
        if self.current:
            self.queue.append(Segment(self.current))
            self.current = []

    def empty(self) -> bool:
        return not self.queue

    def pop(self) -> None:
        self.queue.pop(0)

    @property
    def front(self) -> Segment:
        return self.queue[0]


def test_segments_come_out_once_followed_by_silence() -> None:
    segmenter = Segmenter(FakeDetector())
    assert segmenter.feed([0.1, 0.2]) == []
    assert segmenter.feed([0.3, 0.0, 0.4, 0.0, 0.5]) == [[0.1, 0.2, 0.3], [0.4]]
    assert segmenter.feed([]) == []
    assert segmenter.flush() == [[0.5]]
    assert segmenter.flush() == []


def test_finds_the_single_onnx_model(tmp_path: Path) -> None:
    (tmp_path / "silero_vad.onnx").write_bytes(b"")
    assert find_vad_model(tmp_path).name == "silero_vad.onnx"


def test_missing_model_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(VadError):
        find_vad_model(tmp_path)
