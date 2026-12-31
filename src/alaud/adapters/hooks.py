"""What the agents' hooks run: the hooks' side of the app, the same for every agent.

- `UserPromptSubmit` hook, `python -m <agent's module> prompt`: prints the instruction asking
  the model to end its reply with a short summary line. The agent adds a prompt hook's output to
  the context, so it is printed only while it is useful: the app is running (runtime file
  present, its process alive), the agent is enabled, and the project is not muted.
- `Stop` hook, `python -m <agent's module> stop`: takes the summary line (or the start of the
  reply) and POSTs it to the app's local server. It does not check pid or mute itself: the
  server decides, and when the app is gone the request just fails quickly.

The hooks must never slow down nor disturb the agent: every failure (server off, bad input,
timeout) ends silently with exit code 0, and nothing is printed but `Agent.stop_output`.
"""

from __future__ import annotations

import contextlib
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any

from alaud.adapters.agent import Agent
from alaud.adapters.project import name_of
from alaud.config import Config, load_config, resolve_path
from alaud.runtime import is_alive, read_runtime
from alaud.summary import summary_instruction, summary_marker, voice_summary

SPEAK_URL = "http://127.0.0.1:{port}/v1/speak"


def project_name(payload: dict[str, Any]) -> str:
    """The session's project: the repository of its working directory (`cwd` of the hook
    input), else the directory's name."""
    cwd = payload.get("cwd")
    return name_of(Path(cwd)) if isinstance(cwd, str) and cwd else ""


def on_prompt(agent: Agent, payload: dict[str, Any], config: Config) -> str | None:
    """The instruction asking for the summary line, only while the server is running
    and the project is not muted."""
    if not getattr(config.agents, agent.key):
        return None
    runtime = read_runtime(resolve_path(config.paths.runtime_file))
    if runtime is None or not is_alive(runtime) or project_name(payload) in runtime.muted:
        return None
    return summary_instruction(resolve_path(config.paths.languages), config.language.code)


def on_stop(agent: Agent, payload: dict[str, Any], config: Config) -> None:
    """Speak the summary of the reply in `payload` if the server is running."""
    message = payload.get("last_assistant_message")
    if payload.get("stop_hook_active") or not isinstance(message, str) or not message.strip():
        return
    if not getattr(config.agents, agent.key):
        return
    runtime = read_runtime(resolve_path(config.paths.runtime_file))
    if runtime is None:
        return
    marker = summary_marker(resolve_path(config.paths.languages), config.language.code)
    text = voice_summary(message, marker, config.summary.max_chars)
    if not text:
        return
    request = urllib.request.Request(
        SPEAK_URL.format(port=runtime.port),
        data=json.dumps({"text": text, "source": project_name(payload)}).encode(),
        headers={"Authorization": f"Bearer {runtime.token}", "Content-Type": "application/json"},
        method="POST",
    )
    # a short timeout of its own: the agent would wait up to the hook's timeout
    # (`install.HOOK_TIMEOUT_S`), and the app answers at once when it is up
    with urllib.request.urlopen(request, timeout=config.server.hook_timeout_ms / 1000):
        pass


def run(agent: Agent, argv: list[str]) -> int:
    """Entry point of `agent`'s hooks."""
    with contextlib.suppress(Exception):  # the hook must stay silent whatever happens
        payload = json.load(sys.stdin)
        if isinstance(payload, dict):
            if argv == ["stop"]:
                on_stop(agent, payload, load_config())
            elif argv == ["prompt"]:
                # plain stdout of a UserPromptSubmit hook is added to the model's context
                instruction = on_prompt(agent, payload, load_config())
                if instruction:
                    print(instruction)
    if argv == ["stop"] and agent.stop_output:
        print(agent.stop_output)
    return 0
