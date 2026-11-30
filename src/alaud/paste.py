"""Paste the clipboard into the active window, as the paste shortcut would (D-037).

Only the paste shortcut is sent, never Enter: the prompt box the text lands in is where the user
reviews it. macOS: Cmd+V through Quartz (needs Accessibility, like the push-to-talk key);
Windows: Ctrl+V; Linux: Ctrl+Shift+V, the shortcut of terminals. Windows and Linux are not tried
on real machines yet.
"""

from __future__ import annotations

import sys
from typing import Any

MAC_KEY_V = 9  # position of V on ANSI/ISO keyboards (kVK_ANSI_V)


class PasteError(RuntimeError):
    """Raised when the paste shortcut cannot be sent."""


def paste(platform: str = sys.platform) -> None:
    try:
        if platform == "darwin":
            _paste_mac()
        else:
            _paste_ctrl_v(with_shift=platform != "win32")
    except Exception as exc:  # missing package, no display, or refused by the system
        raise PasteError(f"cannot paste: {exc}") from exc


def _paste_mac() -> None:
    # Quartz, not pynput's Controller: that one reads the keyboard layout, which macOS allows
    # only on the main thread, and this runs on the dictation worker
    import HIServices
    import Quartz

    if not HIServices.AXIsProcessTrusted():  # the event would be dropped silently
        raise PasteError("Accessibility permission missing")
    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, MAC_KEY_V, down)
        # exactly Cmd, whatever modifiers are still held
        Quartz.CGEventSetFlags(event, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def _paste_ctrl_v(with_shift: bool) -> None:
    from pynput import keyboard

    controller: Any = keyboard.Controller()
    modifiers = [keyboard.Key.ctrl, *([keyboard.Key.shift] if with_shift else [])]
    with controller.pressed(*modifiers):
        controller.tap("v")
