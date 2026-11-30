from __future__ import annotations

import subprocess
from typing import Any

import pytest

from alaud import clipboard


def fake_tools(
    monkeypatch: pytest.MonkeyPatch, available: set[str]
) -> list[tuple[list[str], bytes]]:
    calls: list[tuple[list[str], bytes]] = []
    monkeypatch.setattr(
        "alaud.clipboard.shutil.which", lambda name: f"/bin/{name}" if name in available else None
    )

    def run(command: list[str], input: bytes, **_: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append((command, input))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr("alaud.clipboard.subprocess.run", run)
    return calls


def test_macos_uses_pbcopy(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_tools(monkeypatch, {"pbcopy"})
    clipboard.copy("però", "darwin")
    assert calls == [(["pbcopy"], "però".encode())]


def test_windows_clip_gets_utf16(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_tools(monkeypatch, {"clip"})
    clipboard.copy("però", "win32")
    assert calls == [(["clip"], "però".encode("utf-16-le"))]


def test_linux_falls_back_to_xclip(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_tools(monkeypatch, {"xclip"})
    clipboard.copy("ciao", "linux")
    assert calls == [(["xclip", "-selection", "clipboard"], b"ciao")]


def test_no_command_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_tools(monkeypatch, set())
    with pytest.raises(clipboard.ClipboardError, match="no clipboard command"):
        clipboard.copy("ciao", "linux")


def test_failing_command_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("alaud.clipboard.shutil.which", lambda name: f"/bin/{name}")

    def run(command: list[str], **_: Any) -> None:
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr("alaud.clipboard.subprocess.run", run)
    with pytest.raises(clipboard.ClipboardError, match="pbcopy"):
        clipboard.copy("ciao", "darwin")
