"""Open PortAudio streams, recovering from audio devices that changed since startup.

PortAudio reads the list of devices once, when it is initialized, and never refreshes it.
If headphones or a monitor are plugged in or out while the app runs, opening a stream can
then fail (on macOS: `Internal PortAudio error [-9986]`) until PortAudio is restarted.
`open_stream` restarts it and retries once, but only when none of our streams is open,
because restarting PortAudio closes every stream.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

_lock = threading.Lock()
_open = 0


def open_stream[T](factory: Callable[[], T]) -> T:
    """Create a stream with `factory` and start it; call `closed()` once it is closed."""
    import sounddevice

    global _open
    with _lock:
        try:
            stream = _started(factory)
        except sounddevice.PortAudioError:
            if _open:
                raise
            log.warning("cannot open the audio device, reloading the device list")
            _reload(sounddevice)
            stream = _started(factory)
        _open += 1
        return stream


def closed() -> None:
    """Record that a stream obtained from `open_stream` has been closed."""
    global _open
    with _lock:
        _open = max(0, _open - 1)


def _started[T](factory: Callable[[], T]) -> T:
    stream: Any = factory()
    try:
        stream.start()
    except BaseException:
        stream.close()
        raise
    return stream  # type: ignore[no-any-return]


def _reload(sounddevice: Any) -> None:
    sounddevice._terminate()
    sounddevice._initialize()
