"""Speak text aloud in the background, with immediate interruption.

`Speaker` runs one utterance at a time on a worker thread. The last text wins (D-016):
a new `speak()` or `stream()`, or a `stop()`, interrupts the current utterance. Text
can arrive whole or piece by piece; each sentence is spoken as soon as it is complete.
Audio is never written to disk.
"""

from __future__ import annotations

import contextlib
import logging
import queue
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

from alaud.speech import portaudio
from alaud.speech.sentences import Sentences
from alaud.speech.tts import Audio, TtsError, to_pcm16

log = logging.getLogger(__name__)

SYNTH_QUEUE_SIZE = 2
BYTES_PER_FRAME = 2


class TextNormalizer(Protocol):
    def apply(self, text: str) -> str: ...


class Synthesizer(Protocol):
    def synthesize(self, text: str, speed: float = 1.0) -> Audio: ...


class AudioOutput(Protocol):
    """A mono 16-bit PCM output used only from the speaking thread."""

    def start(self, sample_rate: int) -> None: ...

    def write(self, pcm: bytes) -> None:
        """Queue PCM for playback, blocking while the device buffer is full."""

    def finish(self) -> None:
        """Play what is buffered, then close."""

    def abort(self) -> None:
        """Drop what is buffered and close immediately."""


class Backend(Protocol):
    def run(self, sentences: Sentences, stop: threading.Event) -> None:
        """Speak the sentences as they arrive, returning early as soon as `stop` is set."""


class SoundDeviceOutput:
    """Speaker output through PortAudio (`sounddevice`)."""

    def __init__(self, device: str) -> None:
        self._device = device or None
        self._stream: Any = None

    def start(self, sample_rate: int) -> None:
        import sounddevice

        self._stream = portaudio.open_stream(
            lambda: sounddevice.RawOutputStream(
                samplerate=sample_rate, channels=1, dtype="int16", device=self._device
            )
        )

    def write(self, pcm: bytes) -> None:
        self._stream.write(pcm)

    def finish(self) -> None:
        self._close(drain=True)

    def abort(self) -> None:
        self._close(drain=False)

    def _close(self, drain: bool) -> None:
        if self._stream is None:
            return
        if drain:
            self._stream.stop()
        else:
            self._stream.abort()
        self._stream.close()
        self._stream = None
        portaudio.closed()


class SherpaBackend:
    """Synthesizes sentence by sentence while the previous sentence plays."""

    def __init__(
        self,
        voice: Synthesizer,
        output: AudioOutput,
        speed: float,
        block_ms: int,
        normalizer: TextNormalizer | None = None,
    ) -> None:
        self._voice = voice
        self._output = output
        self._speed = speed
        self._block_s = block_ms / 1000
        self._synth_lock = threading.Lock()
        self._normalizer = normalizer

    def run(self, sentences: Sentences, stop: threading.Event) -> None:
        started = time.monotonic()
        done = threading.Event()
        pending: queue.Queue[Audio | None] = queue.Queue(maxsize=SYNTH_QUEUE_SIZE)
        producer = threading.Thread(
            target=self._produce, args=(sentences, pending, stop, done), daemon=True
        )
        producer.start()
        opened = False
        try:
            while not stop.is_set():
                try:
                    audio = pending.get(timeout=self._block_s)
                except queue.Empty:
                    continue
                if audio is None:
                    break
                if not opened:
                    self._output.start(audio.sample_rate)
                    opened = True
                    log.info("first audio after %.0f ms", (time.monotonic() - started) * 1000)
                self._play(audio, stop)
        finally:
            done.set()
            if opened:
                if stop.is_set():
                    self._output.abort()
                else:
                    self._output.finish()

    def _produce(
        self,
        sentences: Sentences,
        pending: queue.Queue[Audio | None],
        stop: threading.Event,
        done: threading.Event,
    ) -> None:
        while True:
            sentence = sentences.next(stop, self._block_s)
            audio = None if sentence is None else self._synthesize(sentence)
            if sentence is not None and audio is None:
                continue
            while True:
                if stop.is_set() or done.is_set():
                    return
                try:
                    pending.put(audio, timeout=self._block_s)
                    break
                except queue.Full:
                    continue
            if audio is None:
                return

    def _synthesize(self, sentence: str) -> Audio | None:
        """Audio of one sentence, or None (skipped) if there is nothing to say or it fails."""
        if self._normalizer is not None:
            sentence = self._normalizer.apply(sentence).strip()
        if not sentence:
            return None
        try:
            with self._synth_lock:
                return self._voice.synthesize(sentence, speed=self._speed)
        except TtsError as exc:
            log.warning("skipping sentence: %s", exc)
            return None

    def _play(self, audio: Audio, stop: threading.Event) -> None:
        pcm = to_pcm16(audio.samples)
        block = max(1, int(audio.sample_rate * self._block_s)) * BYTES_PER_FRAME
        for offset in range(0, len(pcm), block):
            if stop.is_set():
                return
            self._output.write(pcm[offset : offset + block])


def say_command(voice: str) -> list[str]:
    """macOS `say` reading the text from stdin (so text cannot be parsed as options)."""
    return ["say", "-v", voice, "-f", "-"]


class SayBackend:
    """Fallback on macOS `say`, one process per sentence; stopping terminates it."""

    def __init__(
        self, voice: str, poll_ms: int, command: Callable[[str], list[str]] = say_command
    ) -> None:
        self._voice = voice
        self._poll_s = poll_ms / 1000
        self._command = command

    def run(self, sentences: Sentences, stop: threading.Event) -> None:
        while (sentence := sentences.next(stop, self._poll_s)) is not None:
            self._say(sentence, stop)

    def _say(self, text: str, stop: threading.Event) -> None:
        try:
            process = subprocess.Popen(
                self._command(self._voice),
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise TtsError(f"cannot start say: {exc}") from exc
        try:
            if process.stdin is not None:
                with contextlib.suppress(BrokenPipeError):
                    process.stdin.write(text.encode("utf-8"))
                    process.stdin.close()
            while process.poll() is None:
                if stop.wait(self._poll_s):
                    process.terminate()
                    break
        finally:
            process.wait()


class Speaker:
    """Speaks one utterance at a time on a background thread; a new one interrupts it.

    Layers on top (the app's queue, `alaud.service`) call `speak()` and block on `wait()`.
    """

    def __init__(self, backend: Backend) -> None:
        self._backend = backend
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    @property
    def speaking(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    def speak(self, text: str) -> None:
        """Interrupt the current utterance, if any, and start speaking `text`."""
        sentences = self.stream()
        sentences.feed(text)
        sentences.end()

    def stream(self) -> Sentences:
        """Interrupt the current utterance and start one whose text arrives in pieces:
        call `feed()` on the result as text comes, then `end()`."""
        sentences = Sentences()
        with self._lock:
            self._stop_locked()
            self._stop = threading.Event()
            self._thread = threading.Thread(
                target=self._run, args=(sentences, self._stop), name="speaker", daemon=True
            )
            self._thread.start()
        return sentences

    def stop(self) -> None:
        """Stop speaking now; returns once the audio has stopped."""
        with self._lock:
            self._stop_locked()

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for the current utterance to end; True if nothing is playing anymore."""
        thread = self._thread
        if thread is None:
            return True
        thread.join(timeout)
        return not thread.is_alive()

    def _stop_locked(self) -> None:
        if self._thread is None:
            return
        self._stop.set()
        self._thread.join()
        self._thread = None

    def _run(self, sentences: Sentences, stop: threading.Event) -> None:
        try:
            self._backend.run(sentences, stop)
        except Exception:
            log.exception("speaking failed")
