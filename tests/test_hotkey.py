"""Push-to-talk: key events become one hold and one release."""

from __future__ import annotations

from alaud.hotkey import HoldTracker


def tracker() -> tuple[HoldTracker, list[str]]:
    events: list[str] = []
    return (
        HoldTracker(
            lambda: events.append("hold"),
            lambda cancelled, paste: events.append(
                "cancel" if cancelled else "paste" if paste else "release"
            ),
        ),
        events,
    )


def test_hold_and_release() -> None:
    keys, events = tracker()
    keys.press(True)
    keys.release(True)
    assert events == ["hold", "release"]


def test_auto_repeat_is_ignored() -> None:
    keys, events = tracker()
    for _ in range(5):
        keys.press(True)
    keys.release(True)
    assert events == ["hold", "release"]


def test_other_key_while_held_cancels() -> None:
    keys, events = tracker()
    keys.press(True)
    keys.press(False)  # right Option + ò → @
    keys.release(False)
    keys.release(True)
    assert events == ["hold", "cancel"]


def test_other_keys_alone_do_nothing() -> None:
    keys, events = tracker()
    keys.press(False)
    keys.release(False)
    keys.release(True)
    assert events == []


def test_next_hold_starts_clean() -> None:
    keys, events = tracker()
    keys.press(True)
    keys.press(False)
    keys.release(True)
    keys.press(True)
    keys.release(True)
    assert events == ["hold", "cancel", "hold", "release"]


def test_cancel_reports_the_first_other_key() -> None:
    seen: list[str | None] = []
    keys = HoldTracker(lambda: None, lambda cancelled, _paste: seen.append(cancelled))
    keys.press(True)
    keys.press(False, "'ò'")
    keys.press(False, "Key.shift")
    keys.release(True)
    keys.press(True)
    keys.release(True)
    assert seen == ["'ò'", None]


def test_paste_key_while_held_asks_to_paste() -> None:
    keys, events = tracker()
    keys.press(True)
    keys.press(False, is_paste=True)
    keys.release(False, is_paste=True)
    keys.release(True)
    assert events == ["hold", "paste"]


def test_paste_key_may_come_first() -> None:
    keys, events = tracker()
    keys.press(False, is_paste=True)
    keys.press(True)
    keys.release(True)
    keys.release(False, is_paste=True)
    assert events == ["hold", "paste"]


def test_paste_is_forgotten_by_the_next_hold() -> None:
    keys, events = tracker()
    keys.press(False, is_paste=True)  # typing a capital letter before
    keys.release(False, is_paste=True)
    keys.press(True)
    keys.release(True)
    assert events == ["hold", "release"]


def test_other_key_cancels_the_paste_too() -> None:
    keys, events = tracker()
    keys.press(True)
    keys.press(False, is_paste=True)
    keys.press(False, "'a'")
    keys.release(True)
    assert events == ["hold", "cancel"]
