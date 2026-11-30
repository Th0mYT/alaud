from __future__ import annotations

import dataclasses
import queue
from collections.abc import Sequence
from pathlib import Path

import pytest

from alaud.config import load_config
from alaud.dictation import Dictation, DictationError, load_models, missing_listen_models


class FakeSource:
    """Hands out queued chunks; each chunk is one "phrase" for the fake segmenter."""

    def __init__(self, chunks: list[list[float]]) -> None:
        self.chunks: queue.Queue[list[float]] = queue.Queue()
        for chunk in chunks:
            self.chunks.put(chunk)
        self.closed = False

    def __enter__(self) -> FakeSource:
        return self

    def __exit__(self, *exc: object) -> None:
        self.closed = True

    def read(self, timeout: float) -> list[float]:
        try:
            return self.chunks.get(timeout=timeout)
        except queue.Empty:
            return []


class FakeSegmenter:
    def feed(self, samples: Sequence[float]) -> list[list[float]]:
        return [list(samples)] if samples else []

    def flush(self) -> list[list[float]]:
        return [[9.0]]


class FakeTranscriber:
    words = {1.0: "uno", 2.0: "due", 9.0: "fine", 0.0: ""}

    def transcribe(self, samples: Sequence[float], sample_rate: int) -> str:
        return self.words[samples[0]]


def test_phrases_are_joined_and_reported() -> None:
    source = FakeSource([[1.0], [0.0], [2.0]])
    dictation = Dictation(FakeSegmenter(), FakeTranscriber(), 16000, lambda: source)
    heard: list[str] = []
    dictation.start(heard.append)
    assert dictation.listening
    while not source.chunks.empty():
        pass
    text = dictation.stop()
    assert text == "uno due fine"  # empty transcriptions skipped, flush included
    assert heard == ["uno", "due", "fine"]
    assert source.closed and not dictation.listening and dictation.error is None


def test_source_error_is_kept() -> None:
    def broken() -> FakeSource:
        raise OSError("no microphone")

    dictation = Dictation(FakeSegmenter(), FakeTranscriber(), 16000, broken)
    dictation.start()
    assert dictation.stop() == ""
    assert isinstance(dictation.error, OSError)


def test_missing_models_are_named(tmp_path: Path) -> None:
    config = load_config()
    config = dataclasses.replace(
        config, paths=dataclasses.replace(config.paths, models_dir=str(tmp_path))
    )
    assert missing_listen_models(config) == [config.vad.model, config.stt.model]
    with pytest.raises(DictationError, match="alaud setup --listen"):
        load_models(config)


class RecordingTranscriber:
    """Remembers what it was given; the text says how many samples it got."""

    def __init__(self) -> None:
        self.calls: list[list[float]] = []

    def transcribe(self, samples: Sequence[float], sample_rate: int) -> str:
        self.calls.append(list(samples))
        return f"n{len(samples)}"


class SilentFlush(FakeSegmenter):
    def flush(self) -> list[list[float]]:
        return []


def run(dictation: Dictation, source: FakeSource) -> str:
    dictation.start()
    while not source.chunks.empty():
        pass
    return dictation.stop()


def test_segments_are_joined_with_a_gap() -> None:
    source = FakeSource([[1.0] * 10, [2.0] * 10])
    transcriber = RecordingTranscriber()
    # 10 Hz: the 0.3 s gap is 3 samples, a 5 s chunk 50 samples
    dictation = Dictation(SilentFlush(), transcriber, 10, lambda: source, max_chunk_s=5)
    assert run(dictation, source) == "n23"
    assert transcriber.calls == [[1.0] * 10 + [0.0] * 3 + [2.0] * 10]


def test_a_full_chunk_is_transcribed_on_its_own() -> None:
    source = FakeSource([[1.0] * 10, [2.0] * 10, [3.0] * 10])
    transcriber = RecordingTranscriber()
    dictation = Dictation(SilentFlush(), transcriber, 10, lambda: source, max_chunk_s=2.5)
    assert run(dictation, source) == "n23 n10"
    assert [call[0] for call in transcriber.calls] == [1.0, 3.0]


def test_zero_keeps_one_segment_per_transcription() -> None:
    source = FakeSource([[1.0] * 10, [2.0] * 10])
    transcriber = RecordingTranscriber()
    dictation = Dictation(SilentFlush(), transcriber, 10, lambda: source)
    assert run(dictation, source) == "n10 n10"
