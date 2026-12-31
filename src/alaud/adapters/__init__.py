"""Adapters: the coding agents alaud gives a voice to.

alaud talks to the agent (Claude Code, Codex), never to the model behind it: the agent can use a
cloud model or a local one (Ollama, LM Studio) and nothing changes here.

An agent is described by one small module holding an `Agent`; `hooks.py` is what every agent's
hooks run and `install.py` adds and removes them. `agents.py` lists the known agents.
"""
