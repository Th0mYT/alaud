"""The paste shortcut: errors become PasteError, nothing is really sent."""

from __future__ import annotations

import pytest

from alaud import paste


@pytest.mark.parametrize(("platform", "shift"), [("win32", False), ("linux", True)])
def test_shortcut_by_platform(monkeypatch: pytest.MonkeyPatch, platform: str, shift: bool) -> None:
    sent: list[bool] = []
    monkeypatch.setattr(paste, "_paste_ctrl_v", lambda with_shift: sent.append(with_shift))
    paste.paste(platform)
    assert sent == [shift]


def test_macos_uses_its_own_shortcut(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    monkeypatch.setattr(paste, "_paste_mac", lambda: sent.append("cmd+v"))
    paste.paste("darwin")
    assert sent == ["cmd+v"]


def test_failures_are_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail() -> None:
        raise ImportError("no Quartz")

    monkeypatch.setattr(paste, "_paste_mac", fail)
    with pytest.raises(paste.PasteError, match="no Quartz"):
        paste.paste("darwin")
