"""What alaud needs to know about a coding agent that has hooks."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Agent:
    """A coding agent with `UserPromptSubmit` and `Stop` hooks in a JSON file."""

    #: key in the `[agents]` section of `config.toml`
    key: str
    name: str
    #: its command, looked up in PATH to tell whether it is installed
    command: str
    #: the JSON file that holds its hooks
    hooks_file: Path
    #: the module its hooks run (`python -m <module> stop|prompt`)
    module: str
    #: modules of older versions, replaced when the hooks are installed again
    legacy_modules: tuple[str, ...] = ()
    #: what a `Stop` hook must print, if the agent wants an answer
    stop_output: str = ""
    #: what the user still has to do after installing the hooks
    after_install: str = ""

    def present(self) -> bool:
        return shutil.which(self.command) is not None or self.hooks_file.parent.is_dir()
