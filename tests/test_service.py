from __future__ import annotations

import dataclasses
import json
import os
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from alaud.config import load_config
from alaud.runtime import Runtime, read_runtime, write_runtime
from alaud.server import SPEAK_PATH
from alaud.service import ServiceError, VoiceService


class FakeVoice:
    """Records what it is asked to say; each text "plays" until `finish()` or `stop()`."""

    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.stops = 0
        self._done = threading.Event()
        self._done.set()

    def speak(self, text: str) -> None:
        self._done.clear()
        self.spoken.append(text)

    def stop(self) -> None:
        self.stops += 1
        self._done.set()

    def wait(self, timeout: float | None = None) -> bool:
        return self._done.wait(timeout)

    def finish(self) -> None:
        self._done.set()


def eventually(condition: object, seconds: float = 2.0) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if callable(condition) and condition():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met in time")


def make_service(tmp_path: Path) -> tuple[VoiceService, FakeVoice, list[int]]:
    config = load_config()
    english = dataclasses.replace(config.language, code="en")  # whatever the local config says
    config = dataclasses.replace(config, language=english)
    paths = dataclasses.replace(config.paths, runtime_file=str(tmp_path / "runtime.json"))
    voice = FakeVoice()
    loads: list[int] = []

    def factory() -> FakeVoice:
        loads.append(1)
        return voice

    return VoiceService(dataclasses.replace(config, paths=paths), factory), voice, loads


def speak(runtime: Runtime, text: str) -> int:
    request = urllib.request.Request(
        f"http://127.0.0.1:{runtime.port}{SPEAK_PATH}",
        data=json.dumps({"text": text}).encode(),
        headers={"Authorization": f"Bearer {runtime.token}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return int(response.status)


def test_start_publishes_runtime_and_serves(tmp_path: Path) -> None:
    service, voice, _ = make_service(tmp_path)
    service.start()
    try:
        runtime = read_runtime(service.runtime_path)
        assert runtime is not None and runtime.port == service.port
        assert speak(runtime, "ciao") == 202
        eventually(lambda: voice.spoken == ["ciao"])
    finally:
        service.stop()
    assert not service.running
    assert not service.runtime_path.exists()


def test_toggle_twice_loads_the_voice_once(tmp_path: Path) -> None:
    service, voice, loads = make_service(tmp_path)
    for _ in range(2):
        service.start()
        service.start()  # no effect while running
        service.stop()
        service.stop()  # no effect while stopped
    assert loads == [1]
    assert voice.stops >= 2


def test_refuses_to_start_beside_another_server(tmp_path: Path) -> None:
    service, _, _ = make_service(tmp_path)
    # our parent process (pytest's launcher) is alive on every system
    write_runtime(service.runtime_path, Runtime(port=1, token="t", pid=os.getppid()))
    with pytest.raises(ServiceError, match="another voice server"):
        service.start()
    assert not service.running


def test_starts_over_a_stale_runtime_file(tmp_path: Path) -> None:
    service, _, _ = make_service(tmp_path)
    write_runtime(service.runtime_path, Runtime(port=1, token="t", pid=2**22 + 12345))
    service.start()
    try:
        assert service.running
    finally:
        service.stop()


def test_queue_speaks_in_order_and_names_every_project_when_they_are_many(tmp_path: Path) -> None:
    service, voice, _ = make_service(tmp_path)
    service.start()
    try:
        service.submit("uno", "alfa")
        eventually(lambda: voice.spoken == ["uno"])  # only one project so far
        service.submit("due", "alfa")
        service.submit("tre", "beta")
        service.submit("quattro", "beta")
        for count in (2, 3, 4):
            voice.finish()
            eventually(lambda count=count: len(voice.spoken) == count)
        assert voice.spoken[1:] == [
            "Project alfa. due",
            "Project beta. tre",
            "Project beta. quattro",
        ]
    finally:
        service.stop()


def test_a_muted_project_does_not_count_as_another_one(tmp_path: Path) -> None:
    service, voice, _ = make_service(tmp_path)
    service.start()
    try:
        service.set_enabled("beta", False)
        service.submit("uno", "alfa")
        eventually(lambda: voice.spoken == ["uno"])
    finally:
        service.stop()


def test_stop_speaking_empties_the_queue(tmp_path: Path) -> None:
    service, voice, _ = make_service(tmp_path)
    service.start()
    try:
        service.submit("uno", "alfa")
        eventually(lambda: len(voice.spoken) == 1)
        service.submit("due", "alfa")
        service.stop_speaking()
        time.sleep(0.1)
        assert voice.spoken == ["uno"]
        service.submit("tre", "alfa")  # a text after the interruption is spoken
        eventually(lambda: voice.spoken == ["uno", "tre"])
    finally:
        service.stop()


def test_muted_project_is_silent_and_published(tmp_path: Path) -> None:
    service, voice, _ = make_service(tmp_path)
    changes: list[int] = []
    service.on_change = lambda: changes.append(1)
    service.start()
    try:
        service.submit("uno", "alfa")
        service.set_enabled("alfa", False)
        runtime = read_runtime(service.runtime_path)
        assert runtime is not None and runtime.muted == ("alfa",)
        service.submit("due", "alfa")
        assert service.projects() == [("alfa", False)]
        assert [summary.text for summary in service.recent()] == ["uno"]
        assert changes
    finally:
        service.stop()


def test_recent_keeps_the_latest_first(tmp_path: Path) -> None:
    service, _, _ = make_service(tmp_path)
    for number in range(15):
        service.submit(str(number), "alfa")
    texts = [summary.text for summary in service.recent()]
    assert texts[0] == "14"
    assert len(texts) == 10  # [summary] history


def test_current_is_the_text_being_spoken(tmp_path: Path) -> None:
    service, voice, _ = make_service(tmp_path)
    changes: list[int] = []
    service.on_change = lambda: changes.append(1)
    service.start()
    try:
        assert service.current is None
        service.submit("uno", "alfa")
        eventually(lambda: service.current is not None and service.current.text == "uno")
        voice.finish()
        eventually(lambda: service.current is None)
        assert len(changes) >= 3  # submitted, started, finished
    finally:
        service.stop()


def test_pause_holds_the_queue_until_resume(tmp_path: Path) -> None:
    service, voice, _ = make_service(tmp_path)
    service.start()
    try:
        service.submit("uno")
        eventually(lambda: voice.spoken == ["uno"])
        stops = voice.stops
        service.pause()
        assert service.paused and voice.stops == stops + 1  # the text being spoken stops
        service.submit("due")
        time.sleep(0.1)
        assert voice.spoken == ["uno"]
        service.resume()
        eventually(lambda: voice.spoken == ["uno", "due"])
    finally:
        service.stop()


def test_stop_while_paused_ends_cleanly(tmp_path: Path) -> None:
    service, _, _ = make_service(tmp_path)
    service.start()
    service.pause()
    service.submit("uno")
    service.stop()  # must not hang on the paused queue thread
    assert not service.running and not service.paused


def test_reload_loads_the_voice_again_and_keeps_it_on(tmp_path: Path) -> None:
    service, _, loads = make_service(tmp_path)
    service.start()
    try:
        config = dataclasses.replace(
            service.config, tts=dataclasses.replace(service.config.tts, speed=1.25)
        )
        service.reload(config)
        assert service.running and loads == [1, 1]
        assert service.config.tts.speed == 1.25
    finally:
        service.stop()
    service.reload(service.config)  # off: stays off, loads nothing
    assert not service.running and loads == [1, 1]


def test_replace_config_keeps_the_voice_running(tmp_path: Path) -> None:
    service, _, loads = make_service(tmp_path)
    service.start()
    try:
        hotkey = dataclasses.replace(service.config.hotkey, enabled=False)
        service.replace_config(dataclasses.replace(service.config, hotkey=hotkey))
        assert service.running and loads == [1]
        assert not service.config.hotkey.enabled
    finally:
        service.stop()
