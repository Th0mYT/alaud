from __future__ import annotations

from typing import Any

import pytest

from alaud.adapters.claude_code_hooks import EVENTS, hook_command, with_ours, without_ours

PYTHON = "/venv/bin/python"
OTHER = {"type": "command", "command": "afplay done.aiff"}
OTHER_PROMPT = {"type": "command", "command": "echo hello"}


def handlers(settings: dict[str, Any], event: str) -> list[str]:
    groups = settings.get("hooks", {}).get(event, [])
    return [handler["command"] for group in groups for handler in group["hooks"]]


def test_hook_command() -> None:
    assert hook_command("stop", PYTHON) == "/venv/bin/python -m alaud.adapters.claude_code stop"


def test_install_adds_both_events_and_keeps_the_rest() -> None:
    settings = {"model": "x", "hooks": {"Stop": [{"hooks": [OTHER]}]}}
    installed = with_ours(settings, PYTHON)
    assert installed["model"] == "x"
    assert handlers(installed, "Stop") == ["afplay done.aiff", hook_command("stop", PYTHON)]
    assert handlers(installed, "UserPromptSubmit") == [hook_command("prompt", PYTHON)]
    assert settings == {"model": "x", "hooks": {"Stop": [{"hooks": [OTHER]}]}}


def test_install_twice_adds_one_hook_per_event() -> None:
    twice = with_ours(with_ours({}, PYTHON), PYTHON)
    for event, argument in EVENTS.items():
        assert handlers(twice, event) == [hook_command(argument, PYTHON)]


def test_uninstall_restores_the_original() -> None:
    original = {
        "model": "x",
        "hooks": {"Stop": [{"hooks": [OTHER]}], "UserPromptSubmit": [{"hooks": [OTHER_PROMPT]}]},
    }
    assert without_ours(with_ours(original, PYTHON)) == original
    assert without_ours(with_ours({}, PYTHON)) == {}


def test_uninstall_removes_an_old_stop_only_install() -> None:
    old = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": hook_command("stop")}]}]}}
    assert without_ours(old) == {}


@pytest.mark.parametrize("module", ["cvl.claude_code", "cvl.adapters.claude_code"])
def test_install_replaces_legacy_commands(module: str) -> None:
    legacy = {"type": "command", "command": f"{PYTHON} -m {module} stop"}
    installed = with_ours({"hooks": {"Stop": [{"hooks": [legacy]}]}}, PYTHON)
    assert handlers(installed, "Stop") == [hook_command("stop", PYTHON)]
