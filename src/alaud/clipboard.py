"""Copy text to the system clipboard with the system's own commands (no extra dependencies).

macOS: `pbcopy`; Windows: `clip` (UTF-16LE); Linux: `wl-copy` (Wayland), else `xclip`.
Tested on macOS; the Windows and Linux commands are not tried on real machines yet.
"""

from __future__ import annotations

import shutil
import subprocess
import sys

TIMEOUT_S = 5


class ClipboardError(RuntimeError):
    """Raised when no clipboard command is available or the copy fails."""


def commands(platform: str = sys.platform) -> list[tuple[list[str], str]]:
    """Candidate commands for `platform`, in order of preference, with the text encoding."""
    if platform == "darwin":
        return [(["pbcopy"], "utf-8")]
    if platform == "win32":
        return [(["clip"], "utf-16-le")]
    return [
        (["wl-copy"], "utf-8"),
        (["xclip", "-selection", "clipboard"], "utf-8"),
        (["xsel", "--clipboard", "--input"], "utf-8"),
    ]


def copy(text: str, platform: str = sys.platform) -> None:
    for command, encoding in commands(platform):
        if shutil.which(command[0]) is None:
            continue
        try:
            subprocess.run(command, input=text.encode(encoding), check=True, timeout=TIMEOUT_S)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ClipboardError(f"{command[0]}: {exc}") from exc
        return
    names = ", ".join(command[0] for command, _ in commands(platform))
    raise ClipboardError(f"no clipboard command found (tried {names})")
