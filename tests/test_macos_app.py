"""The Alaud.app launcher (D-029): Info.plist and C source, without compiling."""

from __future__ import annotations

import plistlib
import sys
from pathlib import Path

import pytest

from alaud import macos_app as app

ALAUD = Path("/Users/x/my tools/bin/alaud")


def test_info_plist_is_menu_bar_app_with_microphone_reason() -> None:
    plist = app.info_plist("1.2.3", ALAUD)
    assert plist["CFBundleIdentifier"] == "io.github.th0myt.alaud"
    assert plist["CFBundleExecutable"] == "Alaud"
    assert plist["LSUIElement"] is True
    assert plist["NSMicrophoneUsageDescription"]
    assert plist["CFBundleShortVersionString"] == "1.2.3"


def test_c_string_escapes_quotes_and_backslashes() -> None:
    assert app.c_string('a"b\\c') == '"a\\"b\\\\c"'


@pytest.mark.skipif(sys.platform == "win32", reason="the launcher is built on macOS, POSIX paths")
def test_launcher_spawns_alaud_app_as_child() -> None:
    source = app.launcher_source(ALAUD)
    assert '"/Users/x/my tools/bin/alaud"' in source
    assert "posix_spawn(" in source
    assert "exec" not in source  # the app must stay the parent
    assert "@ALAUD_BIN@" not in source


def test_iconset_has_every_size(tmp_path: Path) -> None:
    folder = tmp_path / "AppIcon.iconset"
    app.write_iconset(folder)
    files = {path.name for path in folder.iterdir()}
    assert files == {name for name, _ in app.ICON_SIZES}
    assert len(files) == 10
    assert app.info_plist("1.0", ALAUD)["CFBundleIconFile"] == app.ICON_NAME


def fake_bundle(target: Path, alaud: Path, identifier: str = app.BUNDLE_ID) -> None:
    (target / "Contents").mkdir(parents=True)
    plist = {**app.info_plist("1.0", alaud), "CFBundleIdentifier": identifier}
    (target / "Contents" / "Info.plist").write_bytes(plistlib.dumps(plist))


@pytest.fixture
def alaud(tmp_path: Path) -> Path:
    path = tmp_path / "bin" / "alaud"
    path.parent.mkdir()
    path.touch()
    return path


@pytest.fixture
def installs(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Answers yes, with a compiler, and records the builds instead of doing them."""
    done: list[Path] = []
    monkeypatch.setattr(app, "ask", lambda question: True)
    monkeypatch.setattr(app, "has_compiler", lambda: True)
    monkeypatch.setattr(app, "install", lambda target, alaud: done.append(target))
    return done


def test_offer_creates_the_app(tmp_path: Path, alaud: Path, installs: list[Path]) -> None:
    target = tmp_path / "Alaud.app"
    assert app.offer(target, alaud)
    assert installs == [target]


def test_offer_keeps_an_app_for_the_same_alaud(
    tmp_path: Path, alaud: Path, installs: list[Path]
) -> None:
    target = tmp_path / "Alaud.app"
    fake_bundle(target, alaud)
    assert app.offer(target, alaud)
    assert installs == []


def test_offer_replaces_an_app_for_another_alaud(
    tmp_path: Path, alaud: Path, installs: list[Path]
) -> None:
    target = tmp_path / "Alaud.app"
    fake_bundle(target, tmp_path / "old" / "alaud")
    assert app.offer(target, alaud)
    assert installs == [target]


def test_offer_never_replaces_a_foreign_app(
    tmp_path: Path, alaud: Path, installs: list[Path]
) -> None:
    target = tmp_path / "Alaud.app"
    fake_bundle(target, alaud, identifier="com.example.other")
    assert not app.offer(target, alaud)
    assert installs == []


def test_offer_needs_a_confirmation_and_a_compiler(
    tmp_path: Path, alaud: Path, installs: list[Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "Alaud.app"
    monkeypatch.setattr(app, "ask", lambda question: False)
    assert not app.offer(target, alaud)
    monkeypatch.setattr(app, "ask", lambda question: True)
    monkeypatch.setattr(app, "has_compiler", lambda: False)
    assert not app.offer(target, alaud)
    assert installs == []
