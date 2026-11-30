"""The app's dictation flow, without microphone, models, sound or clipboard."""

from __future__ import annotations

import dataclasses
from typing import Any, cast

import pytest

from alaud import cues
from alaud.config import Config, load_config
from alaud.dictation import Dictation, DictationError
from alaud.dictation_controller import DictationController
from alaud.paste import PasteError
from alaud.service import Utterance, VoiceService
from alaud.tray_state import TrayState


class FakeService:
    """The parts of `VoiceService` the controller uses."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.paused = False
        self.running = True
        self.current: Utterance | None = None

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False


class FakeDictation:
    def __init__(self, text: str = "", error: Exception | None = None) -> None:
        self.text = text
        self.error: Exception | None = None
        self._error = error
        self.started = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> str:
        self.started = False
        self.error = self._error
        return self.text


class Harness:
    def __init__(self, dictation: FakeDictation | None = None, fail: bool = False) -> None:
        config = load_config()
        config = dataclasses.replace(config, hotkey=dataclasses.replace(config.hotkey, sounds=True))
        self.service = FakeService(config)
        self.state = TrayState()
        self.cues: list[bytes] = []
        self.copied: list[str] = []
        self.pastes = 0
        self.paste_error: Exception | None = None
        self.refreshes = 0
        self.dictation = dictation or FakeDictation()

        def make(_service: VoiceService) -> Dictation:
            if fail:
                raise DictationError("no microphone")
            return cast(Dictation, self.dictation)

        def ui(key: str, **fields: str) -> str:
            return f"{key} {fields}" if fields else key

        def refresh() -> None:
            self.refreshes += 1

        def paste() -> None:
            if self.paste_error is not None:
                raise self.paste_error
            self.pastes += 1

        self.controller = DictationController(
            cast(VoiceService, self.service),
            self.state,
            ui,
            refresh,
            make_dictation=make,
            play_cue=lambda sound, _device: self.cues.append(sound),
            copy=self.copied.append,
            paste=paste,
        )


def test_start_pauses_the_voice_and_listens() -> None:
    h = Harness()
    h.controller.start()
    assert h.state.listening and h.dictation.started
    assert h.service.paused
    assert h.cues == [cues.START]


def test_stop_copies_the_text_and_resumes() -> None:
    h = Harness(FakeDictation("run the tests"))
    h.controller.start()
    h.controller.stop()
    assert h.copied == ["run the tests"]
    assert h.pastes == 0
    assert h.state.last_dictation == "run the tests"
    assert h.state.note == "status_copied"
    assert not h.state.listening and not h.service.paused
    assert h.cues == [cues.START, cues.STOP]


def test_another_key_cancels_without_copying() -> None:
    h = Harness(FakeDictation("half a sentence"))
    h.controller.start()
    h.controller.stop(cancelled_by="ò")
    assert h.copied == []
    assert h.state.note == "status_cancelled {'pressed': 'ò'}"


def test_paste_key_pastes_the_copied_text_on_one_line() -> None:
    h = Harness(FakeDictation("run the\ntests"))
    h.controller.start()
    h.controller.stop(paste=True)
    assert h.copied == ["run the tests"]
    assert h.pastes == 1
    assert h.state.note == "status_pasted"


@pytest.mark.parametrize(("text", "cancelled_by"), [("", None), ("half", "a")])
def test_nothing_to_paste(text: str, cancelled_by: str | None) -> None:
    h = Harness(FakeDictation(text))
    h.controller.start()
    h.controller.stop(cancelled_by, paste=True)
    assert h.pastes == 0


def test_failed_paste_leaves_the_text_copied() -> None:
    h = Harness(FakeDictation("run the tests"))
    h.paste_error = PasteError("no permission")
    h.controller.start()
    h.controller.stop(paste=True)
    assert h.copied == ["run the tests"]
    assert "no permission" in h.state.note


def test_silence_copies_nothing() -> None:
    h = Harness(FakeDictation(""))
    h.controller.start()
    h.controller.stop()
    assert h.copied == []
    assert h.state.note == "status_nothing_heard"


def test_recording_error_is_shown() -> None:
    h = Harness(FakeDictation("x", error=OSError("device gone")))
    h.controller.start()
    h.controller.stop()
    assert h.copied == []
    assert h.state.note.startswith("error")


def test_models_that_fail_to_load_do_not_pause_the_voice() -> None:
    h = Harness(fail=True)
    h.controller.start()
    assert not h.state.listening and not h.service.paused
    assert "no microphone" in h.state.note
    h.controller.stop()  # nothing started: the error stays visible
    assert "no microphone" in h.state.note


def test_models_are_loaded_once() -> None:
    made: list[Any] = []
    h = Harness()
    original = h.controller._make_dictation

    def counting(service: VoiceService) -> Dictation:
        made.append(1)
        return original(service)

    h.controller._make_dictation = counting
    h.controller.start()
    h.controller.stop()
    h.controller.start()
    assert len(made) == 1


def test_key_up_without_key_down_does_nothing() -> None:
    h = Harness()
    h.controller.key_up(None)
    h.controller.shutdown()
    assert not h.dictation.started


@pytest.mark.parametrize("sounds", [True, False])
def test_cues_follow_the_setting(sounds: bool) -> None:
    h = Harness(FakeDictation("ok"))
    config = h.service.config
    h.service.config = dataclasses.replace(
        config, hotkey=dataclasses.replace(config.hotkey, sounds=sounds)
    )
    h.controller.start()
    h.controller.stop()
    assert bool(h.cues) is sounds


def test_status_line_follows_the_dictation() -> None:
    h = Harness(FakeDictation("ok"))
    service = cast(VoiceService, h.service)

    def ui(key: str) -> str:
        return key

    assert h.state.status(service, ui) == "status_on"
    h.controller.start()
    assert h.state.status(service, ui) == "status_listening"
    assert h.state.image_state(service) == "listening"
    h.controller.stop()
    assert h.state.status(service, ui) == "status_copied"
    assert h.state.image_state(service) == "on"
