"""The runtime file: where a running server tells its clients (hooks) its port and token,
and which sources (projects) are muted."""

from __future__ import annotations

import json
import os
import secrets
import sys
from dataclasses import dataclass, field
from pathlib import Path

FILE_MODE = 0o600
DIR_MODE = 0o700
TOKEN_BYTES = 32


@dataclass(frozen=True)
class Runtime:
    port: int
    token: str
    pid: int
    muted: tuple[str, ...] = field(default=())


def new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def write_runtime(path: Path, runtime: Runtime) -> None:
    """Write the file readable only by the user (mode 600), replacing any previous one."""
    path.parent.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        data = {"port": runtime.port, "token": runtime.token, "pid": runtime.pid}
        json.dump({**data, "muted": list(runtime.muted)}, handle)
    os.chmod(tmp, FILE_MODE)
    os.replace(tmp, path)


def read_runtime(path: Path) -> Runtime | None:
    """The running server's data, or None if there is no (valid) file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        port, token, pid = data["port"], data["token"], data["pid"]
        muted = data.get("muted", [])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    if not (isinstance(port, int) and isinstance(token, str) and isinstance(pid, int)):
        return None
    if not (isinstance(muted, list) and all(isinstance(name, str) for name in muted)):
        return None
    return Runtime(port=port, token=token, pid=pid, muted=tuple(muted))


def is_alive(runtime: Runtime) -> bool:
    """Whether the server process that wrote the file still exists (a crash leaves the file)."""
    if sys.platform == "win32":  # os.kill(pid, 0) would terminate the process on Windows
        return _windows_process_alive(runtime.pid)
    try:
        os.kill(runtime.pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # exists, owned by someone else
        return True
    return True


if sys.platform == "win32":
    import ctypes

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    ERROR_ACCESS_DENIED = 5

    def _windows_process_alive(pid: int) -> bool:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            # denied: it exists but belongs to someone else (like PermissionError elsewhere)
            return bool(kernel32.GetLastError() == ERROR_ACCESS_DENIED)
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)


def remove_runtime(path: Path, pid: int) -> None:
    """Remove the file only if it still belongs to process `pid` (a newer server may own it)."""
    current = read_runtime(path)
    if current is not None and current.pid == pid:
        path.unlink(missing_ok=True)
