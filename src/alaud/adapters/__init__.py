"""Adapters: how the app talks to each LLM (D-023).

An adapter says where the replies to read come from and, later, where the dictated text goes.
Each `[[adapters]]` entry of `config.toml` names its `type`; the types known so far:
- `claude_code`: Claude Code through its hooks (`alaud.adapters.claude_code`).
"""

from __future__ import annotations

CLAUDE_CODE = "claude_code"
ADAPTER_TYPES = frozenset({CLAUDE_CODE})
