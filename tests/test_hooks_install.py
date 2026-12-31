from __future__ import annotations

from typing import Any

import pytest

from alaud.adapters import claude_code, codex
from alaud.adapters.install import EVENTS, hook_command, with_ours, without_ours

CLAUDE = claude_code.AGENT
CODEX = codex.AGENT

PYTHON = "/venv/bin/python"
OTHER = {"type": "command", "command": "afplay done.aiff"}
OTHER_PROMPT = {"type": "command", "command": "echo hello"}


def handlers(settings: dict[str, Any], event: str) -> list[str]:
    groups = settings.get("hooks", {}).get(event, [])
    return [handler["command"] for group in groups for handler in group["hooks"]]


def test_hook_command() -> None:
    assert (
        hook_command(CLAUDE, "stop", PYTHON)
        == "/venv/bin/python -m alaud.adapters.claude_code stop"
    )


def test_install_adds_both_events_and_keeps_the_rest() -> None:
    settings = {"model": "x", "hooks": {"Stop": [{"hooks": [OTHER]}]}}
    installed = with_ours(CLAUDE, settings, PYTHON)
    assert installed["model"] == "x"
    assert handlers(installed, "Stop") == ["afplay done.aiff", hook_command(CLAUDE, "stop", PYTHON)]
    assert handlers(installed, "UserPromptSubmit") == [hook_command(CLAUDE, "prompt", PYTHON)]
    assert settings == {"model": "x", "hooks": {"Stop": [{"hooks": [OTHER]}]}}


def test_install_twice_adds_one_hook_per_event() -> None:
    twice = with_ours(CLAUDE, with_ours(CLAUDE, {}, PYTHON), PYTHON)
    for event, argument in EVENTS.items():
        assert handlers(twice, event) == [hook_command(CLAUDE, argument, PYTHON)]


def test_uninstall_restores_the_original() -> None:
    original = {
        "model": "x",
        "hooks": {"Stop": [{"hooks": [OTHER]}], "UserPromptSubmit": [{"hooks": [OTHER_PROMPT]}]},
    }
    assert without_ours(CLAUDE, with_ours(CLAUDE, original, PYTHON)) == original
    assert without_ours(CLAUDE, with_ours(CLAUDE, {}, PYTHON)) == {}


def test_uninstall_removes_an_old_stop_only_install() -> None:
    old = {
        "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": hook_command(CLAUDE, "stop")}]}]
        }
    }
    assert without_ours(CLAUDE, old) == {}


@pytest.mark.parametrize("module", ["cvl.claude_code", "cvl.adapters.claude_code"])
def test_install_replaces_legacy_commands(module: str) -> None:
    legacy = {"type": "command", "command": f"{PYTHON} -m {module} stop"}
    installed = with_ours(CLAUDE, {"hooks": {"Stop": [{"hooks": [legacy]}]}}, PYTHON)
    assert handlers(installed, "Stop") == [hook_command(CLAUDE, "stop", PYTHON)]


def test_codex_hooks_are_its_own() -> None:
    installed = with_ours(CODEX, {}, PYTHON)
    assert handlers(installed, "Stop") == [f"{PYTHON} -m alaud.adapters.codex stop"]
    assert without_ours(CLAUDE, installed) == installed
    assert without_ours(CODEX, installed) == {}
