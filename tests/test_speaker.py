from __future__ import annotations

import threading
import time
from collections.abc import Callable

import pytest

from alaud.speech.sentences import Sentences, SentenceSplitter, split_sentences
from alaud.speech.speaker import SayBackend, SherpaBackend, Speaker
from alaud.speech.tts import Audio, TtsError

RATE = 1000
BLOCK_MS = 10


class FakeVoice:
    """One second of silence per sentence; fails on sentences containing 'boom'."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def synthesize(self, text: str, speed: float = 1.0) -> Audio:
        self.calls.append(text)
        if "boom" in text:
            raise TtsError("cannot synthesize")
        return Audio(samples=[0.0] * RATE, sample_rate=RATE)


class FakeOutput:
    """Records PCM; each write takes the real duration of its block when `realtime` is set."""

    def __init__(self, realtime: bool = False) -> None:
        self.realtime = realtime
        self.rate = 0
        self.written = 0
        self.finished = False
        self.aborted = False

    def start(self, sample_rate: int) -> None:
        self.rate = sample_rate

    def write(self, pcm: bytes) -> None:
        self.written += len(pcm)
        if self.realtime:
            time.sleep(len(pcm) / 2 / self.rate)

    def finish(self) -> None:
        self.finished = True

    def abort(self) -> None:
        self.aborted = True


def wait_until(condition: Callable[[], bool], timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return False


def test_split_sentences() -> None:
    text = "Ho finito. Tutti i test passano!\nVuoi il commit? Sì: lo faccio; subito"
    assert split_sentences(text) == [
        "Ho finito.",
        "Tutti i test passano!",
        "Vuoi il commit?",
        "Sì:",
        "lo faccio;",
        "subito",
    ]
    assert split_sentences("  \n ") == []


def test_splitter_waits_for_a_break_after_the_sentence() -> None:
    splitter = SentenceSplitter()
    assert splitter.feed("Ho modificato config") == []
    assert splitter.feed(".toml e") == []
    assert splitter.feed(" i test. Poi") == ["Ho modificato config.toml e i test."]
    assert splitter.feed(" il commit") == []
    assert splitter.flush() == ["Poi il commit"]
    assert splitter.flush() == []


def test_chunked_text_splits_like_whole_text() -> None:
    text = "Uno. Due!\nTre? Quattro: cinque; sei"
    splitter = SentenceSplitter()
    pieces = [s for i in range(0, len(text), 3) for s in splitter.feed(text[i : i + 3])]
    assert [*pieces, *splitter.flush()] == split_sentences(text)


def test_feed_after_end_is_an_error() -> None:
    sentences = Sentences.of("Fine.")
    sentences.end()
    with pytest.raises(ValueError):
        sentences.feed("Altro.")


def test_plays_every_sentence_then_finishes() -> None:
    voice, output = FakeVoice(), FakeOutput()
    backend = SherpaBackend(voice, output, speed=1.0, block_ms=BLOCK_MS)
    backend.run(Sentences.of("Uno. Due. Tre."), threading.Event())
    assert voice.calls == ["Uno.", "Due.", "Tre."]
    assert output.rate == RATE
    assert output.written == 3 * RATE * 2
    assert output.finished and not output.aborted


def test_failed_sentence_is_skipped() -> None:
    output = FakeOutput()
    SherpaBackend(FakeVoice(), output, speed=1.0, block_ms=BLOCK_MS).run(
        Sentences.of("Uno. boom. Tre."), threading.Event()
    )
    assert output.written == 2 * RATE * 2


def test_stream_speaks_each_sentence_as_it_completes() -> None:
    voice, output = FakeVoice(), FakeOutput()
    speaker = Speaker(SherpaBackend(voice, output, speed=1.0, block_ms=BLOCK_MS))
    stream = speaker.stream()
    stream.feed("Ho finito il primo passo. Ora")
    assert wait_until(lambda: voice.calls == ["Ho finito il primo passo."])
    assert speaker.speaking
    stream.feed(" lancio i test")
    stream.end()
    assert speaker.wait(timeout=2.0)
    assert voice.calls == ["Ho finito il primo passo.", "Ora lancio i test"]
    assert output.finished


def test_stop_interrupts_within_a_few_blocks() -> None:
    output = FakeOutput(realtime=True)
    speaker = Speaker(SherpaBackend(FakeVoice(), output, speed=1.0, block_ms=BLOCK_MS))
    speaker.speak("Uno. Due. Tre. Quattro.")
    time.sleep(0.3)
    assert speaker.speaking
    started = time.monotonic()
    speaker.stop()
    assert time.monotonic() - started < 0.1
    assert not speaker.speaking
    assert output.aborted and not output.finished
    assert output.written < 4 * RATE * 2


def test_stop_ends_a_stream_still_waiting_for_text() -> None:
    speaker = Speaker(SherpaBackend(FakeVoice(), FakeOutput(), speed=1.0, block_ms=BLOCK_MS))
    speaker.stream().feed("Testo senza fine")
    time.sleep(0.05)
    speaker.stop()
    assert not speaker.speaking


def test_speak_replaces_current_utterance() -> None:
    first, second = FakeOutput(realtime=True), FakeOutput(realtime=True)
    outputs = iter([first, second])

    class SwitchingBackend:
        def run(self, sentences: Sentences, stop: threading.Event) -> None:
            SherpaBackend(FakeVoice(), next(outputs), 1.0, BLOCK_MS).run(sentences, stop)

    speaker = Speaker(SwitchingBackend())
    speaker.speak("Uno. Due. Tre.")
    time.sleep(0.1)
    speaker.speak("Nuovo.")
    assert first.aborted
    # one second of fake audio in 10 ms sleeps: a loaded machine (CI) stretches the sleeps
    assert speaker.wait(timeout=10.0)
    assert second.finished


def test_say_backend_terminates_on_stop() -> None:
    backend = SayBackend("Alice", poll_ms=BLOCK_MS, command=lambda _voice: ["sleep", "5"])
    speaker = Speaker(backend)
    speaker.speak("testo")
    time.sleep(0.1)
    started = time.monotonic()
    speaker.stop()
    assert time.monotonic() - started < 0.5


@pytest.mark.parametrize("text", ["", "   "])
def test_empty_text_does_nothing(text: str) -> None:
    output = FakeOutput()
    SherpaBackend(FakeVoice(), output, speed=1.0, block_ms=BLOCK_MS).run(
        Sentences.of(text), threading.Event()
    )
    assert output.rate == 0 and not output.finished
