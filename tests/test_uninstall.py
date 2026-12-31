"""`alaud uninstall`: what it removes, what it leaves alone."""

from __future__ import annotations

import dataclasses
import os
import plistlib
from pathlib import Path

import pytest

from alaud import macos_app, paths, uninstall
from alaud.adapters import install as hooks
from alaud.adapters.claude_code import AGENT as CLAUDE
from alaud.config import Config, load_config
from alaud.runtime import Runtime, write_runtime


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Config:
    """An installed alaud whose user folder is in `tmp_path`, with every question answered yes."""
    home = tmp_path / "user"
    (home / "models").mkdir(parents=True)
    for name in ("user_config_dir", "user_data_dir", "user_state_dir"):
        monkeypatch.setattr(paths, name, lambda: home)
    monkeypatch.setattr(paths, "installed", lambda: True)
    monkeypatch.setattr(macos_app, "app_path", lambda: tmp_path / "Alaud.app")
    monkeypatch.setattr(uninstall, "ask", lambda question: True)
    config = load_config()
    runtime_file = str(tmp_path / "runtime.json")
    return dataclasses.replace(
        config, paths=dataclasses.replace(config.paths, runtime_file=runtime_file)
    )


def no_hooks() -> bool:
    return False


def must_not_run() -> int:
    raise AssertionError("hooks must not be touched")


def app_for(target: Path, alaud: Path) -> None:
    (target / "Contents").mkdir(parents=True)
    plist = macos_app.info_plist("1.0", alaud)
    (target / "Contents" / "Info.plist").write_bytes(plistlib.dumps(plist))


def test_user_folder_is_listed_once_and_removed(config: Config, tmp_path: Path) -> None:
    assert uninstall.user_dirs() == [tmp_path / "user"]
    assert uninstall.run_uninstall(config, no_hooks, must_not_run) == 0
    assert not (tmp_path / "user").exists()


def test_nothing_is_removed_without_a_confirmation(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(uninstall, "ask", lambda question: False)
    assert uninstall.run_uninstall(config, no_hooks, must_not_run) == 0
    assert (tmp_path / "user" / "models").is_dir()


def test_source_checkout_keeps_the_user_files(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "installed", lambda: False)
    assert uninstall.run_uninstall(config, no_hooks, must_not_run) == 0
    assert (tmp_path / "user").is_dir()


def test_stops_if_the_hooks_stay(config: Config, tmp_path: Path) -> None:
    assert uninstall.run_uninstall(config, lambda: True, lambda: 0) == 1
    assert (tmp_path / "user").is_dir()


def test_refuses_while_alaud_is_running(config: Config, tmp_path: Path) -> None:
    write_runtime(
        Path(config.paths.runtime_file), Runtime(port=1, token="t", pid=os.getpid(), muted=())
    )
    assert uninstall.run_uninstall(config, no_hooks, must_not_run) == 1
    assert (tmp_path / "user").is_dir()


def test_removes_only_the_app_of_this_copy(config: Config, tmp_path: Path) -> None:
    target, mine, other = tmp_path / "Alaud.app", tmp_path / "a" / "alaud", tmp_path / "b" / "alaud"
    app_for(target, other)
    assert not uninstall.remove_app(target, mine)
    assert target.exists()
    assert uninstall.remove_app(target, other)
    assert not target.exists()


def test_hooks_of_another_copy_are_not_ours_to_remove() -> None:
    settings = hooks.with_ours(CLAUDE, {}, python="/a/bin/python")
    assert hooks.has_hooks_of(CLAUDE, settings, python="/a/bin/python")
    assert not hooks.has_hooks_of(CLAUDE, settings, python="/b/bin/python")
    assert not hooks.has_hooks_of(CLAUDE, {}, python="/a/bin/python")
