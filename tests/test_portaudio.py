"""Opening streams recovers from a stale PortAudio device list."""

from __future__ import annotations

import sys
import types
from collections.abc import Callable, Iterator

import pytest

from alaud.speech import portaudio


class PortAudioError(Exception):
    pass


class FakeStream:
    def __init__(self, fail_start: bool = False) -> None:
        self.fail_start = fail_start
        self.started = False
        self.closed = False

    def start(self) -> None:
        if self.fail_start:
            raise PortAudioError("start failed")
        self.started = True

    def close(self) -> None:
        self.closed = True


class FakeSoundDevice(types.ModuleType):
    PortAudioError = PortAudioError

    def __init__(self) -> None:
        super().__init__("sounddevice")
        self.reloads = 0

    def _terminate(self) -> None:
        self.reloads += 1

    def _initialize(self) -> None:
        pass


@pytest.fixture
def sd(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeSoundDevice]:
    fake = FakeSoundDevice()
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    monkeypatch.setattr(portaudio, "_open", 0)
    yield fake


def failing(times: int) -> tuple[list[FakeStream], Callable[[], FakeStream]]:
    made: list[FakeStream] = []

    def factory() -> FakeStream:
        if len(made) < times:
            made.append(FakeStream())
            raise PortAudioError("Internal PortAudio error [-9986]")
        stream = FakeStream()
        made.append(stream)
        return stream

    return made, factory


def test_opens_and_starts_without_reload(sd: FakeSoundDevice) -> None:
    made, factory = failing(0)
    stream = portaudio.open_stream(factory)
    assert stream.started
    assert sd.reloads == 0


def test_reloads_once_and_retries(sd: FakeSoundDevice) -> None:
    made, factory = failing(1)
    stream = portaudio.open_stream(factory)
    assert stream is made[-1] and stream.started
    assert sd.reloads == 1


def test_gives_up_after_one_retry(sd: FakeSoundDevice) -> None:
    _, factory = failing(2)
    with pytest.raises(PortAudioError):
        portaudio.open_stream(factory)
    assert sd.reloads == 1


def test_no_reload_while_another_stream_is_open(sd: FakeSoundDevice) -> None:
    portaudio.open_stream(lambda: FakeStream())
    _, factory = failing(1)
    with pytest.raises(PortAudioError):
        portaudio.open_stream(factory)
    assert sd.reloads == 0

    portaudio.closed()
    _, factory = failing(1)
    portaudio.open_stream(factory)
    assert sd.reloads == 1


def test_stream_that_fails_to_start_is_closed(sd: FakeSoundDevice) -> None:
    made: list[FakeStream] = []

    def factory() -> FakeStream:
        stream = FakeStream(fail_start=not made)
        made.append(stream)
        return stream

    stream = portaudio.open_stream(factory)
    assert made[0].closed and not made[0].started
    assert stream is made[1] and stream.started
    assert sd.reloads == 1
