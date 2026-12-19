"""Global push-to-talk shortcut: hold it to listen, release it to stop.

The shortcut is a combination such as `ctrl+alt` (Control and Option/Alt held together, left or
right) or a single key such as `f5`. It is watched in every app through `pynput` (macOS,
Windows, Linux on X11). On macOS the app that launched `alaud` needs the Accessibility and Input
Monitoring permissions (pynput checks `AXIsProcessTrusted`; Alaud.app gets its own). Another key
pressed while the shortcut is held cancels the dictation instead of copying it; the paste key
does not cancel: it asks to paste the text too.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable, Sequence
from typing import Any

# generic modifier names: either side of the keyboard
_SIDES = {
    "ctrl": ("ctrl", "ctrl_l", "ctrl_r"),
    "alt": ("alt", "alt_l", "alt_r", "alt_gr"),
    "shift": ("shift", "shift_l", "shift_r"),
    "cmd": ("cmd", "cmd_l", "cmd_r"),
}


class HotkeyError(RuntimeError):
    """Raised when the push-to-talk shortcut cannot be watched."""


class HoldTracker:
    """Turns key events into one `on_hold()` and one `on_release(cancelled_by, paste)` per hold.

    `parts` are the keys of the shortcut; each part is a group of equivalent keys (left or
    right Control). The hold starts when the last part goes down and ends when any part goes
    up; auto-repeat presses are ignored. A key outside the shortcut pressed during the hold
    cancels it (`cancelled_by` is its name, None when the hold was not cancelled); keys pressed
    before the shortcut is complete do not count. `paste` is True if the paste key was down at
    any time during the hold.
    """

    def __init__(
        self,
        parts: Sequence[Sequence[Any]],
        on_hold: Callable[[], None],
        on_release: Callable[[str | None, bool], None],
        paste_key: Any = None,
    ) -> None:
        self._parts = [tuple(part) for part in parts]
        self._paste_key = paste_key
        self._on_hold = on_hold
        self._on_release = on_release
        self._lock = threading.Lock()
        self._down: set[int] = set()  # indexes of the parts now down
        self._held = False
        self._cancelled_by: str | None = None
        self._paste_down = False
        self._paste = False

    def _part(self, key: Any) -> int | None:
        return next((i for i, part in enumerate(self._parts) if key in part), None)

    def press(self, key: Any, name: str = "?") -> None:
        with self._lock:
            if self._paste_key is not None and key == self._paste_key:
                self._paste_down = self._paste = True  # before or after the shortcut
                return
            part = self._part(key)
            if part is None:
                if self._held and self._cancelled_by is None:
                    self._cancelled_by = name
                return
            self._down.add(part)
            if self._held or len(self._down) < len(self._parts):
                return  # auto-repeat, or the shortcut is not complete yet
            self._held, self._cancelled_by = True, None
            self._paste = self._paste_down
        self._on_hold()

    def release(self, key: Any) -> None:
        with self._lock:
            if self._paste_key is not None and key == self._paste_key:
                self._paste_down = False
                return
            part = self._part(key)
            if part is None:
                return
            self._down.discard(part)
            if not self._held:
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


def parse_combo(text: str) -> list[tuple[Any, ...]]:
    """The parts of a shortcut such as `ctrl+alt`: one group of equivalent pynput keys per
    name (`ctrl` = left or right Control; `alt_r` = right Option/Alt only)."""
    names = [name.strip() for name in text.split("+")]
    if not all(names):
        raise HotkeyError(f"invalid shortcut: {text!r} ([hotkey])")
    keyboard = _keyboard()
    parts = []
    for name in names:
        sides = [side for side in _SIDES.get(name, ()) if side in keyboard.Key.__members__]
        parts.append(tuple(keyboard.Key[side] for side in sides) or (parse_key(name),))
    return parts


def shortcut_label(text: str) -> str:
    """`ctrl+alt` → `Ctrl+Option` on macOS, `Ctrl+Alt` elsewhere; other names as written."""
    names = {"ctrl": "Ctrl", "alt": "Option" if sys.platform == "darwin" else "Alt"}
    names |= {"shift": "Shift", "cmd": "Cmd" if sys.platform == "darwin" else "Win"}
    return "+".join(names.get(name.strip(), name.strip()) for name in text.split("+"))


class PushToTalk:
    """Watches the shortcut (and the paste key, if any) in the background; callbacks run on the
    listener's thread and must return quickly."""

    def __init__(
        self,
        shortcut: str,
        paste_key: str,
        on_hold: Callable[[], None],
        on_release: Callable[[str | None, bool], None],
    ) -> None:
        parts = parse_combo(shortcut)
        paste = parse_key(paste_key) if paste_key else None
        if paste is not None and any(paste in part for part in parts):
            raise HotkeyError("the paste key is part of push_to_talk ([hotkey])")
        self._tracker = HoldTracker(parts, on_hold, on_release, paste)
        self._listener: Any = None

    @property
    def trusted(self) -> bool:
        """False when the system refuses to report keys (macOS: Accessibility)."""
        return bool(getattr(self._listener, "IS_TRUSTED", True))

    def start(self) -> None:
        keyboard = _keyboard()
        self._listener = keyboard.Listener(
            on_press=lambda key: self._tracker.press(key, str(key)),
            on_release=self._tracker.release,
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
    """The macOS permissions the shortcut needs and this process lacks (empty elsewhere).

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
