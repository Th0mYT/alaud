"""Dictation: microphone → VAD → STT, phrase by phrase, in memory only (never to disk).

Used by `alaud listen` (phrases printed) and by the tray app (phrases joined and copied to the
clipboard, D-025). With `max_chunk_s` the speech segments are transcribed together, up to that
length, so Whisper sees whole sentences: better words and punctuation than short fragments.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

from alaud.config import Config, resolve_path
from alaud.speech_config import current_language

READ_INTERVAL_S = 0.1
GAP_S = 0.3  # silence put back between joined segments, so pauses still sound like pauses


class DictationError(RuntimeError):
    """Raised when listening cannot start (models missing or not loadable)."""


class Segments(Protocol):
    def feed(self, samples: Sequence[float]) -> list[list[float]]: ...
    def flush(self) -> list[list[float]]: ...


class Transcribe(Protocol):
    def transcribe(self, samples: Sequence[float], sample_rate: int) -> str: ...


class Source(Protocol):
    def __enter__(self) -> Source: ...
    def __exit__(self, *exc: object) -> None: ...
    def read(self, timeout: float) -> list[float]: ...


def missing_listen_models(config: Config) -> list[str]:
    """Names of the listening models not downloaded yet (empty: listening can start)."""
    if not config.stt.model:
        return ["[stt] model"]
    models_dir = resolve_path(config.paths.models_dir)
    return [
        name for name in (config.vad.model, config.stt.model) if not (models_dir / name).exists()
    ]


def load_models(config: Config, language_code: str | None = None) -> tuple[Segments, Transcribe]:
    """The configured VAD and STT models (loading takes a second or two)."""
    from alaud.speech.language import LanguageError
    from alaud.stt import SttError, Transcriber
    from alaud.vad import VadError, create_segmenter

    if missing := missing_listen_models(config):
        raise DictationError(f"not downloaded: {', '.join(missing)} (alaud setup --listen)")
    models_dir: Path = resolve_path(config.paths.models_dir)
    try:
        language = current_language(config, language_code)
        segmenter = create_segmenter(
            models_dir / config.vad.model,
            config.audio.sample_rate,
            config.vad.threshold,
            config.vad.min_silence_ms,
        )
        transcriber = Transcriber(
            models_dir / config.stt.model,
            language.code,
            config.stt.num_threads,
            config.stt.provider,
        )
    except (LanguageError, VadError, SttError) as exc:
        raise DictationError(str(exc)) from exc
    return segmenter, transcriber


class Dictation:
    """`start()` listens in a thread; `stop()` ends it and returns the phrases heard."""

    def __init__(
        self,
        segmenter: Segments,
        transcriber: Transcribe,
        sample_rate: int,
        source: Callable[[], Source],
        max_chunk_s: float = 0.0,
    ) -> None:
        """`max_chunk_s` 0: each segment alone; above 0: segments joined up to that length."""
        self._segmenter = segmenter
        self._transcriber = transcriber
        self._sample_rate = sample_rate
        self._source = source
        self._max_samples = int(max_chunk_s * sample_rate)
        self._gap = [0.0] * int(GAP_S * sample_rate)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._phrases: list[str] = []
        self.error: Exception | None = None

    @property
    def listening(self) -> bool:
        return self._thread is not None

    def start(self, on_phrase: Callable[[str], None] | None = None) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._phrases = []
        self.error = None
        self._thread = threading.Thread(
            target=self._run, args=(on_phrase,), name="dictation", daemon=True
        )
        self._thread.start()

    def stop(self) -> str:
        """Stop listening; the phrases heard, joined by spaces."""
        thread, self._thread = self._thread, None
        if thread is not None:
            self._stop.set()
            thread.join()
        return " ".join(self._phrases)

    def _run(self, on_phrase: Callable[[str], None] | None) -> None:
        pending: list[float] = []

        def transcribe(samples: list[float]) -> None:
            if text := self._transcriber.transcribe(samples, self._sample_rate):
                self._phrases.append(text)
                if on_phrase is not None:
                    on_phrase(text)

        def add(segments: list[list[float]]) -> None:
            nonlocal pending
            for samples in segments:
                if not self._max_samples:
                    transcribe(samples)
                    continue
                joined = [*pending, *self._gap, *samples] if pending else samples
                if pending and len(joined) > self._max_samples:
                    transcribe(pending)  # full: this segment starts the next chunk
                    joined = samples
                pending = joined

        try:
            with self._source() as source:
                while not self._stop.is_set():
                    add(self._segmenter.feed(source.read(READ_INTERVAL_S)))
            add(self._segmenter.flush())
            if pending:
                transcribe(pending)
        except Exception as exc:  # reported to the caller through `error`
            self.error = exc


def create_dictation(
    config: Config, language_code: str | None = None, max_chunk_s: float = 0.0
) -> Dictation:
    """A dictation on the configured microphone and models (`max_chunk_s`: see `Dictation`)."""
    from alaud.audio import Microphone

    segmenter, transcriber = load_models(config, language_code)
    rate, device = config.audio.sample_rate, config.audio.input_device
    return Dictation(segmenter, transcriber, rate, lambda: Microphone(rate, device), max_chunk_s)
