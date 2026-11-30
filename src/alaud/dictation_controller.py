"""Dictation in the app: from the menu or the push-to-talk key to the clipboard.

Start: load the listening models (once), pause the voice so the microphone does not hear it,
play the start tone, listen. Stop: transcribe the last words, play the stop tone, resume the
voice, copy the text to the clipboard and, if the paste key was held too, paste it into the
active window (never Enter: the prompt box is the review step, D-037). The outcome is written in
the shared `TrayState`, and `refresh` tells the tray to redraw.

Every step runs on one worker thread, in order: a key released while the models are still
loading stops the dictation right after it starts, instead of racing it.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from alaud import clipboard, cues
from alaud import paste as pasting
from alaud.dictation import Dictation, DictationError, create_dictation, missing_listen_models
from alaud.service import VoiceService
from alaud.tray_state import TrayState

log = logging.getLogger(__name__)


class DictationController:
    def __init__(
        self,
        service: VoiceService,
        state: TrayState,
        ui: Callable[..., str],
        refresh: Callable[[], None],
        *,
        make_dictation: Callable[[VoiceService], Dictation] | None = None,
        play_cue: Callable[[bytes, str], None] = cues.play,
        copy: Callable[[str], None] = clipboard.copy,
        paste: Callable[[], None] = pasting.paste,
    ) -> None:
        self._service = service
        self._state = state
        self._ui = ui
        self._refresh = refresh
        self._make_dictation = make_dictation or _default_dictation
        self._play_cue = play_cue
        self._copy = copy
        self._paste = paste
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="dictation")
        self._held = threading.Event()  # the push-to-talk key is down and started a dictation

    # what the menu asks

    def models_missing(self) -> bool:
        return bool(missing_listen_models(self._service.config))

    def can_listen(self) -> bool:
        if self._state.listen_loading:
            return False
        return self._state.listening or not self.models_missing()

    # actions, queued on the worker

    def toggle(self) -> None:
        """Menu item: start listening, or stop and copy."""
        if self._state.listening:
            self._worker.submit(self.stop)
        else:
            self._worker.submit(self.start)

    def key_down(self) -> None:
        """Push-to-talk key pressed (called on the keyboard listener's thread)."""
        if self._state.listening or self._state.listen_loading:
            return  # already listening from the menu: the key does not take it over
        self._held.set()
        self._worker.submit(self.start)

    def key_up(self, cancelled_by: str | None, paste: bool = False) -> None:
        """Push-to-talk key released; `cancelled_by` names another key pressed meanwhile,
        `paste` tells whether the paste key was held too."""
        if self._held.is_set():
            self._held.clear()
            self._worker.submit(self.stop, cancelled_by, paste)

    def preload(self) -> None:
        """Load the models in the background, so the first dictation starts at once."""
        if self._service.config.stt.preload and not self.models_missing():
            self._worker.submit(self.load)

    def reset(self) -> None:
        """Drop the loaded models after a settings change (another language may need others)."""
        self._state.dictation = None
        self.preload()

    def copy_again(self) -> None:
        self._copy_text(self._state.last_dictation)
        self._refresh()

    def shutdown(self) -> None:
        if self._state.dictation is not None:
            self._state.dictation.stop()
        self._worker.shutdown(wait=False)

    # steps, run on the worker (public for tests)

    def load(self) -> None:
        """Load the listening models (a second or two), unless already loaded."""
        state = self._state
        if state.dictation is not None:
            return
        state.listen_loading = True
        self._refresh()
        try:
            state.dictation = self._make_dictation(self._service)
        except DictationError as exc:
            state.note = self._ui("error", error=str(exc))
        state.listen_loading = False
        self._refresh()

    def start(self) -> None:
        state = self._state
        state.note = ""
        self.load()
        if state.dictation is not None:
            self._service.pause()  # the microphone must not hear the voice
            self._cue(cues.START)  # before the microphone opens, so it does not hear the tone
            state.dictation.start()
            state.listening = True
        self._refresh()

    def stop(self, cancelled_by: str | None = None, paste: bool = False) -> None:
        state = self._state
        if not state.listening:
            return  # listening never started (e.g. models missing): keep the error shown
        dictation = state.dictation
        state.transcribing = True
        self._refresh()
        text = dictation.stop() if dictation is not None else ""
        self._cue(cues.STOP)
        state.listening = state.transcribing = False
        self._service.resume()
        if dictation is not None and dictation.error is not None:
            state.note = self._ui("error", error=str(dictation.error))
        elif cancelled_by is not None:
            state.note = self._ui("status_cancelled", pressed=cancelled_by)
        elif text:
            state.last_dictation = text
            if self._copy_text(text) and paste:
                self._paste_text()
        else:
            state.note = self._ui("status_nothing_heard")
        self._refresh()

    def _copy_text(self, text: str) -> bool:
        """Copy `text` on one line: pasted in a terminal, a line break could send it."""
        try:
            self._copy(" ".join(text.split()))
        except clipboard.ClipboardError as exc:
            self._state.note = self._ui("error", error=str(exc))
            return False
        self._state.note = self._ui("status_copied")
        return True

    def _paste_text(self) -> None:
        """Paste what was just copied; on failure it stays in the clipboard."""
        try:
            self._paste()
        except pasting.PasteError as exc:
            self._state.note = self._ui("error", error=str(exc))
            return
        self._state.note = self._ui("status_pasted")

    def _cue(self, sound: bytes) -> None:
        config = self._service.config
        if not config.hotkey.sounds:
            return
        try:
            self._play_cue(sound, config.audio.output_device)
        except Exception as exc:  # a missing sound must never stop the dictation
            log.warning("cannot play the dictation cue: %s", exc)


def _default_dictation(service: VoiceService) -> Dictation:
    config = service.config
    return create_dictation(config, max_chunk_s=config.stt.max_chunk_s)
