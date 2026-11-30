"""Dictation cue sounds."""

from __future__ import annotations

import array

from alaud import cues


def test_tone_length_and_fade() -> None:
    samples = array.array("h", cues.tone(660, 990, ms=100, rate=10000))
    assert len(samples) == 1000
    assert samples[0] == 0 and abs(samples[-1]) < 50
    assert max(abs(s) for s in samples) <= int(32767 * cues.VOLUME)


def test_start_and_stop_differ() -> None:
    assert cues.START != cues.STOP
