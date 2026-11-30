"""What the tray shows besides the voice service itself: the status line and the icon state.

Plain data, changed from worker threads and read by the menu; no toolkit code, so it can be
tested without a display.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from alaud.dictation import Dictation
from alaud.service import VoiceService


@dataclass
class TrayState:
    loading: bool = False  # the voice is loading (start or settings change)
    listen_loading: bool = False  # the listening models are loading
    note: str = ""  # last outcome or error, shown until the next action
    dictation: Dictation | None = None  # loaded listening models, kept between dictations
    listening: bool = False
    transcribing: bool = False  # listening stopped, the last words are being transcribed
    last_dictation: str = ""

    def status(self, service: VoiceService, ui: Callable[[str], str]) -> str:
        """The status line; `ui(key)` gives the menu text `key` in the current language."""
        if self.listen_loading:
            return ui("status_listen_loading")
        if self.transcribing:
            return ui("status_transcribing")
        if self.listening:
            return ui("status_listening")
        if self.loading:
            return ui("status_loading")
        current = service.current
        if current is not None:
            reading = ui("status_reading")
            return f"{reading}: {current.source}" if current.source else reading
        if self.note:
            return self.note
        return ui("status_on" if service.running else "status_off")

    def image_state(self, service: VoiceService) -> str:
        """One of `tray_icons.STATES`: "loading" is animated by the tray."""
        if self.transcribing:
            return "loading"
        if self.listening:
            return "listening"
        if self.loading or self.listen_loading:
            return "loading"
        return "on" if service.running else "off"
