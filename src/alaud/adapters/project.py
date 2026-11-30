"""The name of the project a session works on, from its working directory.

The repository name of the `origin` remote, else the repository's folder, else the directory
itself. Reads `.git/config` directly: hooks must be quick, so no `git` process is started.
"""

from __future__ import annotations

import re
from pathlib import Path

ORIGIN_URL = re.compile(r'^\[remote "origin"\][^\[]*?^\s*url\s*=\s*(\S+)', re.MULTILINE)


def repository_root(cwd: Path) -> Path | None:
    """The nearest folder from `cwd` up that holds `.git` (a file in a worktree)."""
    return next((folder for folder in (cwd, *cwd.parents) if (folder / ".git").exists()), None)


def origin_name(root: Path) -> str:
    """'alaud' from the origin URL https://github.com/Th0mYT/alaud.git; empty if unknown."""
    try:
        match = ORIGIN_URL.search((root / ".git" / "config").read_text(encoding="utf-8"))
    except (OSError, ValueError):  # no config, or `.git` is a file (worktree, submodule)
        return ""
    if match is None:
        return ""
    return re.split(r"[/:\\]", match[1].rstrip("/"))[-1].removesuffix(".git")


def name_of(cwd: Path) -> str:
    root = repository_root(cwd)
    if root is None:
        return cwd.name
    return origin_name(root) or root.name
