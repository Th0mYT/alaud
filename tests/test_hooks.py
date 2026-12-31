from __future__ import annotations

import dataclasses
import io
import json
import os
from pathlib import Path

import pytest

from alaud.adapters.agent import Agent
from alaud.adapters.agents import AGENTS
from alaud.adapters.claude_code import AGENT as CLAUDE
from alaud.adapters.codex import AGENT as CODEX
from alaud.adapters.hooks import on_prompt, run
from alaud.config import AgentsConfig, Config, load_config
from alaud.runtime import Runtime, write_runtime
from alaud.summary import plain_text, shorten, summary_instruction, summary_marker, voice_summary

MARKER = "Riassunto vocale:"
LANGUAGES = Path(__file__).resolve().parents[1] / "languages"


def test_summary_line_wins() -> None:
    message = (
        "Ho cambiato `config.py`.\n\n```py\nx = 1\n```\n\nRiassunto vocale: fatto, test verdi."
    )
    assert voice_summary(message, MARKER, 400) == "fatto, test verdi."


def test_summary_line_in_bold_is_found() -> None:
    message = "Testo.\n\n**Riassunto vocale:** ho aggiunto il server."
    assert voice_summary(message, MARKER, 400) == "ho aggiunto il server."


def test_without_summary_line_reads_the_prose() -> None:
    message = (
        "## Fatto\n\n"
        "- Ho aggiunto **due** test in `tests/test_vad.py`\n"
        "- Vedi [la guida](https://example.com/x)\n\n"
        "```sh\nuv run pytest\n```\n\n"
        "| a | b |\n|---|---|\n\n"
        "Fine."
    )
    expected = "Fatto. Ho aggiunto due test in tests/test_vad.py. Vedi la guida. Fine."
    assert voice_summary(message, MARKER, 400) == expected


def test_heading_numbers_are_not_read() -> None:
    message = "#### 1. Fix the sum\n\nRemove it.\n\n#### 2. Guard the input"
    assert plain_text(message) == "Fix the sum. Remove it. Guard the input."


def test_snake_case_is_kept() -> None:
    assert plain_text("Rinomina load_config in read_config") == (
        "Rinomina load_config in read_config."
    )


@pytest.mark.parametrize(
    ("text", "limit", "expected"),
    [
        ("Breve.", 100, "Breve."),
        ("Prima frase. Seconda frase lunga.", 20, "Prima frase."),
        ("una frase senza punti molto lunga", 15, "una frase…"),
    ],
)
def test_shorten(text: str, limit: int, expected: str) -> None:
    assert shorten(text, limit) == expected


def test_markers_of_the_language_packs() -> None:
    assert summary_marker(LANGUAGES, "it") == MARKER
    assert summary_marker(LANGUAGES, "en") == "Voice summary:"


@pytest.mark.parametrize("code", ["it", "en"])
def test_instruction_quotes_the_marker(code: str) -> None:
    assert summary_marker(LANGUAGES, code) in summary_instruction(LANGUAGES, code)


def config_with_runtime(tmp_path: Path) -> tuple[Config, Path]:
    runtime_file = tmp_path / "runtime.json"
    config = load_config()
    paths = dataclasses.replace(config.paths, runtime_file=str(runtime_file))
    return dataclasses.replace(config, paths=paths), runtime_file


def test_no_instruction_without_server(tmp_path: Path) -> None:
    config, _ = config_with_runtime(tmp_path)
    assert on_prompt(CLAUDE, {}, config) is None


def test_no_instruction_after_a_crash(tmp_path: Path) -> None:
    config, runtime_file = config_with_runtime(tmp_path)
    write_runtime(runtime_file, Runtime(port=1, token="t", pid=2**22 + 12345))
    assert on_prompt(CLAUDE, {}, config) is None


def test_instruction_while_the_server_runs(tmp_path: Path) -> None:
    config, runtime_file = config_with_runtime(tmp_path)
    write_runtime(runtime_file, Runtime(port=1, token="t", pid=os.getpid()))
    instruction = on_prompt(CLAUDE, {"cwd": "/x/proj"}, config)
    assert instruction is not None
    assert summary_marker(LANGUAGES, config.language.code) in instruction


def test_no_instruction_for_a_muted_project(tmp_path: Path) -> None:
    config, runtime_file = config_with_runtime(tmp_path)
    write_runtime(runtime_file, Runtime(port=1, token="t", pid=os.getpid(), muted=("proj",)))
    assert on_prompt(CLAUDE, {"cwd": "/x/proj"}, config) is None
    assert on_prompt(CLAUDE, {"cwd": "/x/other"}, config) is not None


def test_only_enabled_agents_get_the_instruction(tmp_path: Path) -> None:
    config, runtime_file = config_with_runtime(tmp_path)
    write_runtime(runtime_file, Runtime(port=1, token="t", pid=os.getpid()))
    config = dataclasses.replace(config, agents=AgentsConfig(claude_code=False, codex=True))
    assert on_prompt(CLAUDE, {"cwd": "/x/proj"}, config) is None
    assert on_prompt(CODEX, {"cwd": "/x/proj"}, config) is not None


def test_every_agent_has_its_switch() -> None:
    assert {agent.key for agent in AGENTS} == {f.name for f in dataclasses.fields(AgentsConfig)}


@pytest.mark.parametrize(("agent", "expected"), [(CLAUDE, ""), (CODEX, "{}\n")])
@pytest.mark.parametrize("stdin", ["not json", json.dumps({"last_assistant_message": "Done."})])
def test_stop_prints_only_what_the_agent_wants(
    agent: Agent,
    expected: str,
    stdin: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    override = tmp_path / "config.toml"
    override.write_text(f"[paths]\nruntime_file = '{tmp_path / 'none.json'}'\n", encoding="utf-8")
    monkeypatch.setenv("ALAUD_CONFIG", str(override))
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    assert run(agent, ["stop"]) == 0
    assert capsys.readouterr().out == expected
