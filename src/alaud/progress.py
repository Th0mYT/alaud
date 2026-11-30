"""Single-line terminal progress bar for downloads (models), with size, speed and ETA."""

from __future__ import annotations

import shutil
import sys
import time
from typing import TextIO

REFRESH_INTERVAL_S = 0.1
BAR_MIN_WIDTH = 10
BAR_MAX_WIDTH = 40
CLEAR_LINE = "\r\x1b[K"


def format_bytes(count: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if count < 1024 or unit == "GB":
            return f"{count:.0f} {unit}" if unit == "B" else f"{count:.1f} {unit}"
        count /= 1024
    raise AssertionError("unreachable")


def format_duration(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m{seconds:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}m"


class TerminalProgress:
    """Single-line progress bar with percentage, size, speed and ETA.

    On a terminal the line is redrawn in place; otherwise only the final line is printed.
    """

    def __init__(self, label: str, stream: TextIO = sys.stderr) -> None:
        self.label = label
        self.stream = stream
        self.interactive = stream.isatty()
        self.started = time.monotonic()
        self.last_draw = 0.0
        self.done = 0
        self.total: int | None = None

    def update(self, done: int, total: int | None) -> None:
        self.done, self.total = done, total
        now = time.monotonic()
        finished = total is not None and done >= total
        if self.interactive and (finished or now - self.last_draw >= REFRESH_INTERVAL_S):
            self.last_draw = now
            self._draw(self._line(now))

    def extracting(self) -> None:
        if self.interactive:
            self._draw(f"{self.label}  extracting…")

    def finish(self, message: str, stats: bool = True) -> None:
        elapsed = format_duration(time.monotonic() - self.started)
        size = format_bytes(self.done)
        line = f"✓ {self.label}  {message}" + (f" ({size} in {elapsed})" if stats else "")
        self.stream.write((CLEAR_LINE if self.interactive else "") + line + "\n")
        self.stream.flush()

    def fail(self, message: str) -> None:
        prefix = CLEAR_LINE if self.interactive else ""
        self.stream.write(f"{prefix}✗ {self.label}  {message}\n")
        self.stream.flush()

    def _line(self, now: float) -> str:
        elapsed = max(now - self.started, 1e-6)
        speed = self.done / elapsed
        rate = f"{format_bytes(speed)}/s"
        if not self.total:
            return f"{self.label}  {format_bytes(self.done)}  {rate}"
        fraction = min(self.done / self.total, 1.0)
        remaining = (self.total - self.done) / speed if speed > 0 else 0.0
        stats = (
            f"{fraction:4.0%}  {format_bytes(self.done)}/{format_bytes(self.total)}"
            f"  {rate}  ETA {format_duration(remaining)}"
        )
        columns = shutil.get_terminal_size().columns
        width = columns - len(self.label) - len(stats) - 6
        width = max(BAR_MIN_WIDTH, min(BAR_MAX_WIDTH, width))
        filled = int(fraction * width)
        bar = "█" * filled + "░" * (width - filled)
        return f"{self.label}  {bar}  {stats}"

    def _draw(self, line: str) -> None:
        self.stream.write(CLEAR_LINE + line)
        self.stream.flush()
