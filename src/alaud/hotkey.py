"""Global push-to-talk key: hold it to listen, release it to stop (D-027).

The key is watched in every app through `pynput` (macOS, Windows, Linux on X11). On macOS
the app that launched `alaud` needs the Accessibility and Input Monitoring permissions
(pynput checks `AXIsProcessTrusted`; Alaud.app gets its own, D-029). A key used in a
combination while held (on an Italian Mac, right Option + ò types @) cancels the dictation
instead of copying it; the paste key (D-037) does not cancel: it asks to paste the text too.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from typing import Any


class HotkeyError(RuntimeError):
    """Raised when the push-to-talk key cannot be watched."""


class HoldTracker:
    """Turns key events into one `on_hold()` and one `on_release(cancelled_by, paste)` per hold.

    Auto-repeat presses of the held key are ignored; any other key pressed while it is
    held cancels the hold: `cancelled_by` is its name, None when the hold was not cancelled.
    `paste` is True if the paste key was down at any time during the hold.
    """

    def __init__(
        self, on_hold: Callable[[], None], on_release: Callable[[str | None, bool], None]
    ) -> None:
        self._on_hold = on_hold
        self._on_release = on_release
        self._lock = threading.Lock()
        self._held = False
        self._cancelled_by: str | None = None
        self._paste_down = False
        self._paste = False

    def press(self, is_target: bool, name: str = "?", is_paste: bool = False) -> None:
        with self._lock:
            if is_paste:  # before or after the target, in any order
                self._paste_down = self._paste = True
                return
            if is_target:
                if self._held:
                    return  # auto-repeat
                self._held, self._cancelled_by = True, None
                self._paste = self._paste_down
            else:
                if self._held and self._cancelled_by is None:
                    self._cancelled_by = name
                return
        self._on_hold()

    def release(self, is_target: bool, is_paste: bool = False) -> None:
        with self._lock:
            if is_paste:
                self._paste_down = False
                return
            if not (is_target and self._held):
                return
            self._held = False
            cancelled_by, paste = self._cancelled_by, self._paste
        self._on_release(cancelled_by, paste)


def parse_key(name: str) -> Any:
    """The pynput key for a name such as `alt_r`, `f5` or a single character."""
    keyboard = _keyboard()
    try:
        return keyboard.Key[name]
    except KeyError:
        if len(name) == 1:
            return keyboard.KeyCode.from_char(name)
    raise HotkeyError(f"unknown key: {name!r} ([hotkey])")


class PushToTalk:
    """Watches the key (and the paste key, if any) in the background; callbacks run on the
    listener's thread and must return quickly."""

    def __init__(
        self,
        key: str,
        paste_key: str,
        on_hold: Callable[[], None],
        on_release: Callable[[str | None, bool], None],
    ) -> None:
        self._target = parse_key(key)
        self._paste = parse_key(paste_key) if paste_key else None
        if self._paste == self._target:
            raise HotkeyError("push_to_talk and paste are the same key ([hotkey])")
        self._tracker = HoldTracker(on_hold, on_release)
        self._listener: Any = None

    @property
    def trusted(self) -> bool:
        """False when the system refuses to report keys (macOS: Accessibility)."""
        return bool(getattr(self._listener, "IS_TRUSTED", True))

    def start(self) -> None:
        keyboard = _keyboard()
        self._listener = keyboard.Listener(
            on_press=lambda key: self._tracker.press(
                key == self._target, str(key), key == self._paste
            ),
            on_release=lambda key: self._tracker.release(key == self._target, key == self._paste),
        )
        self._listener.start()
        self._listener.wait()

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None


# keys of the permission names in the language packs (`[ui]`)
ACCESSIBILITY = "accessibility"
INPUT_MONITORING = "input_monitoring"


def missing_permissions(ask: bool = True) -> list[str]:
    """The macOS permissions the key needs and this process lacks (empty elsewhere).

    With `ask`, the system is asked for each missing one: macOS shows its dialog and lists
    the app (Alaud, or the terminal) in System Settings, ready to be switched on.
    """
    if sys.platform != "darwin":
        return []
    try:
        import HIServices
        import Quartz
    except ImportError:
        return []
    missing = []
    if not HIServices.AXIsProcessTrusted():
        missing.append(ACCESSIBILITY)
        if ask:
            HIServices.AXIsProcessTrustedWithOptions({HIServices.kAXTrustedCheckOptionPrompt: True})
    if not Quartz.CGPreflightListenEventAccess():
        missing.append(INPUT_MONITORING)
        if ask:
            Quartz.CGRequestListenEventAccess()
    return missing


def _keyboard() -> Any:
    try:
        from pynput import keyboard
    except ImportError as exc:  # missing package, or no display on Linux
        raise HotkeyError(f"cannot watch the keyboard: {exc}") from exc
    return keyboard
