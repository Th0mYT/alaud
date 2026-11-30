"""Microphone capture into memory (never to disk), mono float samples."""

from __future__ import annotations

import array
import queue
import threading
from typing import Any

from alaud.speech import portaudio

MONO = 1


class Recorder:
    """Records the microphone between `start()` and `stop()`.
    Used only by `scripts/compare_stt.py`; the app reads the microphone with `Microphone`."""

    def __init__(self, sample_rate: int, device: str) -> None:
        self.sample_rate = sample_rate
        self._device = device or None
        self._stream: Any = None
        self._chunks: list[bytes] = []
        self._lock = threading.Lock()

    def start(self) -> None:
        import sounddevice

        self._chunks = []
        # RawInputStream hands over plain buffers; InputStream would require numpy.
        self._stream = portaudio.open_stream(
            lambda: sounddevice.RawInputStream(
                samplerate=self.sample_rate,
                channels=MONO,
                dtype="float32",
                device=self._device,
                callback=self._callback,
            )
        )

    def stop(self) -> list[float]:
        """Stop recording and return the samples."""
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
            portaudio.closed()
        samples = array.array("f")
        with self._lock:
            for chunk in self._chunks:
                samples.frombytes(chunk)
            self._chunks = []
        return samples.tolist()

    def _callback(self, indata: Any, frames: int, time: Any, status: Any) -> None:
        with self._lock:
            self._chunks.append(bytes(indata))


class Microphone:
    """Continuous microphone capture: `read()` returns the samples captured since the last call.

    The audio callback only queues raw bytes; any slow work (VAD, STT) runs in the reader's thread.
    """

    def __init__(self, sample_rate: int, device: str) -> None:
        self.sample_rate = sample_rate
        self._device = device or None
        self._stream: Any = None
        self._queue: queue.Queue[bytes] = queue.Queue()

    def __enter__(self) -> Microphone:
        import sounddevice

        self._stream = portaudio.open_stream(
            lambda: sounddevice.RawInputStream(
                samplerate=self.sample_rate,
                channels=MONO,
                dtype="float32",
                device=self._device,
                callback=self._callback,
            )
        )
        return self

    def __exit__(self, *exc: object) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
            portaudio.closed()

    def read(self, timeout: float) -> list[float]:
        """Samples queued so far, waiting up to `timeout` seconds for the first chunk."""
        samples = array.array("f")
        try:
            samples.frombytes(self._queue.get(timeout=timeout))
            while True:
                samples.frombytes(self._queue.get_nowait())
        except queue.Empty:
            pass
        return samples.tolist()

    def _callback(self, indata: Any, frames: int, time: Any, status: Any) -> None:
        self._queue.put(bytes(indata))
