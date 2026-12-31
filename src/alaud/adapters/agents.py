"""The agents alaud knows."""

from __future__ import annotations

from alaud.adapters import claude_code, codex
from alaud.adapters.agent import Agent
from alaud.config import Config

AGENTS: tuple[Agent, ...] = (claude_code.AGENT, codex.AGENT)


def enabled_agents(config: Config) -> list[Agent]:
    """The agents switched on in `[agents]`."""
    return [agent for agent in AGENTS if getattr(config.agents, agent.key)]
