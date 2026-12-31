"""OpenAI Codex. Its hooks run `python -m alaud.adapters.codex stop|prompt`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from alaud.adapters.agent import Agent
from alaud.adapters.hooks import run

AGENT = Agent(
    key="codex",
    name="Codex",
    command="codex",
    hooks_file=Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "hooks.json",
    module="alaud.adapters.codex",
    stop_output="{}",  # Codex expects JSON from a Stop hook; an empty object changes nothing
    after_install="in Codex, type /hooks and trust the two alaud hooks: until then they do not run",
)

if __name__ == "__main__":
    sys.exit(run(AGENT, sys.argv[1:]))
