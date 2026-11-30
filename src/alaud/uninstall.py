"""Removal (`alaud uninstall`), the mirror of `alaud setup`: each step asks first.

Only what belongs to this copy of alaud is touched: hooks and Alaud.app of another copy (for
example a source checkout) are left alone, and a source checkout keeps its own files. The
package itself is removed by the tool that installed it (`uv tool uninstall alaud`).
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable
from pathlib import Path

from alaud import macos_app, paths
from alaud.config import Config, resolve_path
from alaud.prompt import ask
from alaud.runtime import is_alive, read_runtime


def user_dirs() -> list[Path]:
    """The existing user folders of alaud, each once (on macOS they are the same folder)."""
    dirs = (paths.user_config_dir(), paths.user_data_dir(), paths.user_state_dir())
    return [path for path in dict.fromkeys(dirs) if path.is_dir()]


def remove_dir(path: Path, question: str) -> bool:
    """Remove a folder after a confirmation; True if it is gone."""
    if not ask(question):
        print("  kept")
        return False
    try:
        shutil.rmtree(path)
    except OSError as exc:
        print(f"  could not remove {path}: {exc}")
        return False
    print(f"  removed {path}")
    return True


def remove_app(target: Path, alaud: Path) -> bool:
    """Remove the app that launches `alaud`; True if it was removed."""
    plist = macos_app.read_plist(target)
    if plist.get("CFBundleIdentifier") != macos_app.BUNDLE_ID:
        print("  not installed: nothing to do")
        return False
    if plist.get(macos_app.EXECUTABLE_KEY) != str(alaud):
        print(f"  left alone: {target} starts another copy of alaud")
        return False
    return remove_dir(target, f"  delete {target}?")


def run_uninstall(
    config: Config, hooks_here: Callable[[], bool], remove_hooks: Callable[[], int]
) -> int:
    runtime = read_runtime(resolve_path(config.paths.runtime_file))
    if runtime is not None and is_alive(runtime):
        print("alaud is running: quit it first, then run this again.", file=sys.stderr)
        return 1

    print("1. Claude Code hooks")
    if not hooks_here():
        print("  none of this copy of alaud: nothing to do")
    elif remove_hooks() != 0 or hooks_here():
        print("Stopped: without alaud those hooks would fail at every prompt.", file=sys.stderr)
        return 1

    app_removed = False
    if sys.platform == "darwin":
        print("\n2. Alaud.app")
        app_removed = remove_app(macos_app.app_path(), macos_app.executable())

    print("\n3. Models and settings")
    if not paths.installed():
        print("  source checkout: its files stay where they are")
        return 0
    folders = user_dirs()
    if not folders:
        print("  none")
    for folder in folders:
        remove_dir(folder, f"  delete {folder} and everything in it?")

    print("\nLast step: `uv tool uninstall alaud`")
    if app_removed:
        print(f"Permissions (optional): `tccutil reset All {macos_app.BUNDLE_ID}`")
    return 0
