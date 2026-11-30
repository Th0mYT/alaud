from __future__ import annotations

import dataclasses
import os
from pathlib import Path

import pytest

from alaud.adapters.claude_code import on_prompt
from alaud.config import AdapterConfig, Config, load_config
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
    assert on_prompt({}, config) is None


def test_no_instruction_after_a_crash(tmp_path: Path) -> None:
    config, runtime_file = config_with_runtime(tmp_path)
    write_runtime(runtime_file, Runtime(port=1, token="t", pid=2**22 + 12345))
    assert on_prompt({}, config) is None


def test_instruction_while_the_server_runs(tmp_path: Path) -> None:
    config, runtime_file = config_with_runtime(tmp_path)
    write_runtime(runtime_file, Runtime(port=1, token="t", pid=os.getpid()))
    instruction = on_prompt({"cwd": "/x/proj"}, config)
    assert instruction is not None
    assert summary_marker(LANGUAGES, config.language.code) in instruction


def test_no_instruction_for_a_muted_project(tmp_path: Path) -> None:
    config, runtime_file = config_with_runtime(tmp_path)
    write_runtime(runtime_file, Runtime(port=1, token="t", pid=os.getpid(), muted=("proj",)))
    assert on_prompt({"cwd": "/x/proj"}, config) is None
    assert on_prompt({"cwd": "/x/other"}, config) is not None


@pytest.mark.parametrize(
    "adapters",
    [
        [],
        [AdapterConfig(type="claude_code", name="c", enabled=False, summary=True)],
        [AdapterConfig(type="claude_code", name="c", enabled=True, summary=False)],
    ],
)
def test_no_instruction_when_the_adapter_is_off_or_without_summary(
    tmp_path: Path, adapters: list[AdapterConfig]
) -> None:
    config, runtime_file = config_with_runtime(tmp_path)
    write_runtime(runtime_file, Runtime(port=1, token="t", pid=os.getpid()))
    config = dataclasses.replace(config, adapters=adapters)
    assert on_prompt({"cwd": "/x/proj"}, config) is None
