"""Short sounds that mark the start and end of a dictation (generated, never read from disk).

A rising tone means the microphone is open (speak now); a falling one means it closed.
"""

from __future__ import annotations

import array
import math

from alaud.speech.speaker import SoundDeviceOutput

RATE = 24000
VOLUME = 0.2
DURATION_MS = 90
FADE_MS = 15


def tone(start_hz: float, end_hz: float, ms: int = DURATION_MS, rate: int = RATE) -> bytes:
    """A sine sweep from `start_hz` to `end_hz`, with a fade in and out, as 16-bit PCM."""
    count = rate * ms // 1000
    fade = max(1, rate * FADE_MS // 1000)
    samples = array.array("h")
    phase = 0.0
    for i in range(count):
        freq = start_hz + (end_hz - start_hz) * i / max(1, count - 1)
        phase += 2 * math.pi * freq / rate
        envelope = min(1.0, i / fade, (count - 1 - i) / fade)
        samples.append(int(32767 * VOLUME * envelope * math.sin(phase)))
    return samples.tobytes()


START = tone(660, 990)
STOP = tone(990, 660)


def play(pcm: bytes, device: str = "") -> None:
    """Play `pcm` and wait for the end (about a tenth of a second)."""
    output = SoundDeviceOutput(device)
    output.start(RATE)
    try:
        output.write(pcm)
    finally:
        output.finish()
