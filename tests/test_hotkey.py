"""Push-to-talk: key events become one hold and one release."""

from __future__ import annotations

import pytest

from alaud.hotkey import HoldTracker, HotkeyError

CTRL = ("ctrl", "ctrl_l", "ctrl_r")
ALT = ("alt", "alt_l", "alt_r")


def tracker(parts: list[tuple[str, ...]] | None = None) -> tuple[HoldTracker, list[str]]:
    events: list[str] = []
    return (
        HoldTracker(
            parts or [("f5",)],
            lambda: events.append("hold"),
            lambda cancelled, paste: events.append(
                "cancel" if cancelled else "paste" if paste else "release"
            ),
            paste_key="shift_r",
        ),
        events,
    )


def test_hold_and_release() -> None:
    keys, events = tracker()
    keys.press("f5")
    keys.release("f5")
    assert events == ["hold", "release"]


def test_auto_repeat_is_ignored() -> None:
    keys, events = tracker()
    for _ in range(5):
        keys.press("f5")
    keys.release("f5")
    assert events == ["hold", "release"]


def test_other_key_while_held_cancels() -> None:
    keys, events = tracker()
    keys.press("f5")
    keys.press("a")
    keys.release("a")
    keys.release("f5")
    assert events == ["hold", "cancel"]


def test_other_keys_alone_do_nothing() -> None:
    keys, events = tracker()
    keys.press("a")
    keys.release("a")
    keys.release("f5")
    assert events == []


def test_next_hold_starts_clean() -> None:
    keys, events = tracker()
    keys.press("f5")
    keys.press("a")
    keys.release("f5")
    keys.press("f5")
    keys.release("f5")
    assert events == ["hold", "cancel", "hold", "release"]


def test_cancel_reports_the_first_other_key() -> None:
    seen: list[str | None] = []
    keys = HoldTracker([("f5",)], lambda: None, lambda cancelled, _paste: seen.append(cancelled))
    keys.press("f5")
    keys.press("o", "'ò'")
    keys.press("shift", "Key.shift")
    keys.release("f5")
    keys.press("f5")
    keys.release("f5")
    assert seen == ["'ò'", None]


def test_paste_key_while_held_asks_to_paste() -> None:
    keys, events = tracker()
    keys.press("f5")
    keys.press("shift_r")
    keys.release("shift_r")
    keys.release("f5")
    assert events == ["hold", "paste"]


def test_paste_key_may_come_first() -> None:
    keys, events = tracker()
    keys.press("shift_r")
    keys.press("f5")
    keys.release("f5")
    keys.release("shift_r")
    assert events == ["hold", "paste"]


def test_paste_is_forgotten_by_the_next_hold() -> None:
    keys, events = tracker()
    keys.press("shift_r")  # typing a capital letter before
    keys.release("shift_r")
    keys.press("f5")
    keys.release("f5")
    assert events == ["hold", "release"]


def test_other_key_cancels_the_paste_too() -> None:
    keys, events = tracker()
    keys.press("f5")
    keys.press("shift_r")
    keys.press("a", "'a'")
    keys.release("f5")
    assert events == ["hold", "cancel"]


# combinations


@pytest.mark.parametrize("order", [("ctrl_l", "alt_r"), ("alt_l", "ctrl_r")])
def test_combination_in_any_order_and_side(order: tuple[str, str]) -> None:
    keys, events = tracker([CTRL, ALT])
    keys.press(order[0])
    assert events == []
    keys.press(order[1])
    keys.release(order[0])
    keys.release(order[1])
    assert events == ["hold", "release"]


def test_releasing_any_part_ends_the_hold() -> None:
    keys, events = tracker([CTRL, ALT])
    keys.press("ctrl")
    keys.press("alt")
    keys.release("alt")
    assert events == ["hold", "release"]
    keys.release("ctrl")
    assert events == ["hold", "release"]


def test_part_of_the_combination_alone_does_nothing() -> None:
    keys, events = tracker([CTRL, ALT])
    keys.press("alt_r")
    keys.press("o", "'ò'")  # right Option + ò → @
    keys.release("o")
    keys.release("alt_r")
    keys.press("ctrl")
    keys.press("c")  # Ctrl+C
    keys.release("c")
    keys.release("ctrl")
    assert events == []


def test_keys_pressed_before_the_combination_do_not_cancel() -> None:
    keys, events = tracker([CTRL, ALT])
    keys.press("ctrl")
    keys.press("c")
    keys.press("alt")
    keys.release("alt")
    assert events == ["hold", "release"]


def test_combination_can_start_again_after_a_part_is_pressed_again() -> None:
    keys, events = tracker([CTRL, ALT])
    keys.press("ctrl")
    keys.press("alt")
    keys.release("alt")
    keys.press("alt")  # Control still down
    keys.release("alt")
    keys.release("ctrl")
    assert events == ["hold", "release", "hold", "release"]


def test_combination_with_paste() -> None:
    keys, events = tracker([CTRL, ALT])
    keys.press("ctrl")
    keys.press("alt")
    keys.press("shift_r")
    keys.release("ctrl")
    assert events == ["hold", "paste"]


# parsing (needs pynput, which needs a display on Linux)


def keyboard_or_skip() -> object:
    try:
        from pynput import keyboard
    except Exception as exc:
        pytest.skip(f"pynput unavailable: {exc}")
    return keyboard


def test_parse_combo_generic_and_specific_names() -> None:
    from alaud.hotkey import parse_combo

    keyboard: object = keyboard_or_skip()
    key = keyboard.Key  # type: ignore[attr-defined]
    ctrl, alt_r = parse_combo("ctrl + alt_r")
    assert key.ctrl_l in ctrl and key.ctrl_r in ctrl
    assert alt_r == (key.alt_r,)


@pytest.mark.parametrize("text", ["", "ctrl+", "ctrl+nonsense"])
def test_parse_combo_rejects_bad_shortcuts(text: str) -> None:
    from alaud.hotkey import parse_combo

    keyboard_or_skip()
    with pytest.raises(HotkeyError):
        parse_combo(text)


def test_paste_key_inside_the_shortcut_is_refused() -> None:
    from alaud.hotkey import PushToTalk

    keyboard_or_skip()
    with pytest.raises(HotkeyError):
        PushToTalk("ctrl+shift", "shift_r", lambda: None, lambda _c, _p: None)


def test_shortcut_label(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    from alaud.hotkey import shortcut_label

    monkeypatch.setattr(sys, "platform", "darwin")
    assert shortcut_label("ctrl+alt") == "Ctrl+Option"
    monkeypatch.setattr(sys, "platform", "linux")
    assert shortcut_label("ctrl + alt") == "Ctrl+Alt"
    assert shortcut_label("f5") == "f5"
