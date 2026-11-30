from __future__ import annotations

from pathlib import Path

import pytest

from alaud import paths
from alaud.config import load_config


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("darwin", Path.home() / "Library" / "Application Support" / paths.APP_DIR),
        ("linux", Path("/xdg/config") / paths.APP_DIR),
        ("win32", Path("/appdata") / paths.APP_DIR),
    ],
)
def test_user_config_dir_per_system(
    monkeypatch: pytest.MonkeyPatch, platform: str, expected: Path
) -> None:
    monkeypatch.setattr("sys.platform", platform)
    monkeypatch.setenv("XDG_CONFIG_HOME", "/xdg/config")
    monkeypatch.setenv("APPDATA", "/appdata")
    assert paths.user_config_dir() == expected


def test_linux_defaults_without_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.platform", "linux")
    for var in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(var, raising=False)
    assert paths.user_data_dir() == Path.home() / ".local/share" / paths.APP_DIR
    assert paths.user_state_dir() == Path.home() / ".local/state" / paths.APP_DIR


def test_source_checkout_keeps_project_files(tmp_path: Path) -> None:
    empty = tmp_path / "empty.toml"
    empty.write_text("", encoding="utf-8")
    config = load_config(override=empty)
    assert not paths.installed()
    assert Path(config.paths.models_dir) == paths.SOURCE_ROOT / "models"
    assert Path(config.paths.languages) == paths.SOURCE_ROOT / "languages"
    assert Path(config.paths.runtime_file) == paths.user_state_dir() / "runtime.json"


def test_explicit_paths_are_kept(tmp_path: Path) -> None:
    override = tmp_path / "local.toml"
    override.write_text('[paths]\nmodels_dir = "/m"\n', encoding="utf-8")
    assert load_config(override=override).paths.models_dir == "/m"


def test_legacy_dirs_are_moved_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("sys.platform", "linux")
    for var, sub in (("XDG_CONFIG_HOME", "c"), ("XDG_DATA_HOME", "d"), ("XDG_STATE_HOME", "s")):
        monkeypatch.setenv(var, str(tmp_path / sub))
    old_config = tmp_path / "c" / paths.LEGACY_APP_DIR
    old_config.mkdir(parents=True)
    (old_config / "config.toml").write_text("x", encoding="utf-8")
    (tmp_path / "s" / paths.APP_DIR).mkdir(parents=True)  # new folder already there: kept
    (tmp_path / "s" / paths.LEGACY_APP_DIR).mkdir(parents=True)

    moved = paths.migrate_legacy_dirs()

    assert moved == [(old_config, paths.user_config_dir())]
    assert (paths.user_config_dir() / "config.toml").read_text(encoding="utf-8") == "x"
    assert (tmp_path / "s" / paths.LEGACY_APP_DIR).exists()
    assert paths.migrate_legacy_dirs() == []


def test_windows_data_falls_back_to_local_appdata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.platform", "win32")
    for var in ("APPDATA", "LOCALAPPDATA"):
        monkeypatch.delenv(var, raising=False)
    assert paths.user_config_dir() == Path.home() / "AppData/Roaming" / paths.APP_DIR
    assert paths.user_data_dir() == Path.home() / "AppData/Local" / paths.APP_DIR
