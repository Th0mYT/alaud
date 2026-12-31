"""Claude Code. Its hooks run `python -m alaud.adapters.claude_code stop|prompt`."""

from __future__ import annotations

import sys
from pathlib import Path

from alaud.adapters.agent import Agent
from alaud.adapters.hooks import run

AGENT = Agent(
    key="claude_code",
    name="Claude Code",
    command="claude",
    hooks_file=Path.home() / ".claude" / "settings.json",
    module="alaud.adapters.claude_code",
    legacy_modules=("cvl.adapters.claude_code", "cvl.claude_code"),
)

if __name__ == "__main__":
    sys.exit(run(AGENT, sys.argv[1:]))
