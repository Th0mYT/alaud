"""Install and remove the Claude Code adapter's hooks in `~/.claude/settings.json`.

Only entries whose command runs `alaud.adapters.claude_code` (or the legacy `cvl.…` modules)
are touched; everything else in the file is kept. The caller shows the diff and asks for
confirmation before anything is written.
"""

from __future__ import annotations

import difflib
import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any

SETTINGS_PATH = Path.home() / ".claude" / "settings.json"
MODULE = "alaud.adapters.claude_code"
LEGACY_MODULES = ("cvl.adapters.claude_code", "cvl.claude_code")  # before the rename
# hook event → argument of `python -m alaud.adapters.claude_code`
EVENTS = {"Stop": "stop", "UserPromptSubmit": "prompt"}
# how long Claude Code lets the hook process run; the request to the app inside it has its own,
# much shorter timeout (`[server] hook_timeout_ms`)
HOOK_TIMEOUT_S = 5


class HooksError(ValueError):
    """Raised when the settings file cannot be read safely."""


def hook_command(argument: str, python: str = sys.executable) -> str:
    """A hook command: this project's Python running the adapter with `argument`."""
    return f"{shlex.quote(python)} -m {MODULE} {argument}"


def is_ours(handler: Any) -> bool:
    command = str(handler.get("command", "")) if isinstance(handler, dict) else ""
    return any(module in command for module in (MODULE, *LEGACY_MODULES))


def load_settings(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise HooksError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise HooksError(f"{path}: expected a JSON object")
    return data


def without_ours(settings: dict[str, Any]) -> dict[str, Any]:
    """A copy of `settings` with our hook handlers removed, and groups left empty dropped."""
    result: dict[str, Any] = json.loads(json.dumps(settings))
    hooks = result.get("hooks")
    if not isinstance(hooks, dict):
        return result
    for event in EVENTS:
        if not isinstance(hooks.get(event), list):
            continue
        groups = []
        for group in hooks[event]:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                kept = [handler for handler in group["hooks"] if not is_ours(handler)]
                if not kept:
                    continue
                group = {**group, "hooks": kept}
            groups.append(group)
        if groups:
            hooks[event] = groups
        else:
            del hooks[event]
    if not hooks:
        del result["hooks"]
    return result


def with_ours(settings: dict[str, Any], python: str = sys.executable) -> dict[str, Any]:
    """A copy of `settings` with one handler of ours for each event in `EVENTS`."""
    result = without_ours(settings)
    hooks = result.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise HooksError('"hooks" in the settings is not an object')
    for event, argument in EVENTS.items():
        handler = {
            "type": "command",
            "command": hook_command(argument, python),
            "timeout": HOOK_TIMEOUT_S,
        }
        hooks.setdefault(event, []).append({"hooks": [handler]})
    return result


def has_hooks_of(settings: dict[str, Any], python: str = sys.executable) -> bool:
    """Whether the settings hold a hook that runs `python` (this copy of alaud by default)."""
    commands = {hook_command(argument, python) for argument in EVENTS.values()}
    configured = settings.get("hooks")
    if not isinstance(configured, dict):
        return False
    return any(
        isinstance(handler, dict) and handler.get("command") in commands
        for event in EVENTS
        for group in configured.get(event) or []
        if isinstance(group, dict)
        for handler in group.get("hooks") or []
    )


def dump(settings: dict[str, Any]) -> str:
    return json.dumps(settings, indent=2, ensure_ascii=False) + "\n"


def diff(path: Path, before: str, after: str) -> str:
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"{path} (now)",
        tofile=f"{path} (after)",
    )
    return "".join(lines)


def write_settings(path: Path, text: str) -> None:
    """Replace the file atomically, keeping its permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.alaud-tmp")
    tmp.write_text(text, encoding="utf-8")
    if path.exists():
        os.chmod(tmp, path.stat().st_mode & 0o777)
    os.replace(tmp, path)
