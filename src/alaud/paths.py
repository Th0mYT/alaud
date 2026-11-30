"""Where the app finds its files, from a source checkout or from an installed package.

- **Resources** (default `config.toml`, `models.toml`, `languages/`): the project root in a
  source checkout, `alaud/_data/` inside an installed package (copied there by the build).
- **User files**, in the standard folders of each system (no extra dependency):

  - macOS: everything in ~/Library/Application Support/<app>;
  - Windows: config in %APPDATA%\\<app>, data and state in %LOCALAPPDATA%\\<app>;
  - Linux: $XDG_CONFIG_HOME/<app> (~/.config), $XDG_DATA_HOME/<app> (~/.local/share),
    $XDG_STATE_HOME/<app> (~/.local/state).

In a source checkout the models stay in the project's `models/` folder.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR = "alaud"
LEGACY_APP_DIR = "claude-voice-local"  # name before the rename (D-030)
SOURCE_ROOT = Path(__file__).resolve().parents[2]
BUNDLED_DATA = Path(__file__).resolve().parent / "_data"
CONFIG_FILE = "config.toml"


def installed() -> bool:
    """True when running from an installed package (resources bundled in `alaud/_data`)."""
    return (BUNDLED_DATA / CONFIG_FILE).exists()


def resources_dir() -> Path:
    return BUNDLED_DATA if installed() else SOURCE_ROOT


# (Windows variable, its default under the home folder, XDG variable, XDG default) of the
# config, data and state folders
_CONFIG = ("APPDATA", "AppData/Roaming", "XDG_CONFIG_HOME", ".config")
_DATA = ("LOCALAPPDATA", "AppData/Local", "XDG_DATA_HOME", ".local/share")
_STATE = ("LOCALAPPDATA", "AppData/Local", "XDG_STATE_HOME", ".local/state")


def _home_dir(
    windows_var: str, windows_default: str, xdg_var: str, xdg_default: str, app: str = APP_DIR
) -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / app
    if sys.platform == "win32":
        base = os.environ.get(windows_var) or str(Path.home() / windows_default)
        return Path(base) / app
    base = os.environ.get(xdg_var) or str(Path.home() / xdg_default)
    return Path(base) / app


def user_config_dir() -> Path:
    return _home_dir(*_CONFIG)


def user_data_dir() -> Path:
    return _home_dir(*_DATA)


def user_state_dir() -> Path:
    return _home_dir(*_STATE)


def migrate_legacy_dirs() -> list[tuple[Path, Path]]:
    """Rename the user folders of the old name to the new one, once; returns what was moved.

    A folder is moved only when the new one does not exist yet, so nothing is ever overwritten.
    """
    moved: list[tuple[Path, Path]] = []
    for kind in (_CONFIG, _DATA, _STATE):
        old, new = _home_dir(*kind, app=LEGACY_APP_DIR), _home_dir(*kind)
        if old.is_dir() and not new.exists():
            new.parent.mkdir(parents=True, exist_ok=True)
            old.rename(new)
            moved.append((old, new))
    return moved


def base_dir() -> Path:
    """What relative paths in the configuration are relative to."""
    return user_config_dir() if installed() else SOURCE_ROOT


def default_models_dir() -> Path:
    return user_data_dir() / "models" if installed() else SOURCE_ROOT / "models"
