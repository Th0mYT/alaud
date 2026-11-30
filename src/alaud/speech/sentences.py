"""Split text into sentences, also while it is still arriving (LLM streaming)."""

from __future__ import annotations

import queue
import re
import threading

SENTENCE_BREAK = re.compile(r"(?<=[.!?;:])\s+|\n+")


def split_sentences(text: str) -> list[str]:
    """Split text into sentences so playback can start before the whole text is synthesized."""
    return [part.strip() for part in SENTENCE_BREAK.split(text) if part.strip()]


class SentenceSplitter:
    """Incremental `split_sentences`: a sentence is complete once a break follows it."""

    def __init__(self) -> None:
        self._pending = ""

    def feed(self, chunk: str) -> list[str]:
        """Add text; return the sentences it completes."""
        self._pending += chunk
        breaks = list(SENTENCE_BREAK.finditer(self._pending))
        if not breaks:
            return []
        end = breaks[-1].end()
        complete, self._pending = self._pending[:end], self._pending[end:]
        return split_sentences(complete)

    def flush(self) -> list[str]:
        """The text still pending, now that no more will come."""
        rest, self._pending = self._pending, ""
        return split_sentences(rest)


class Sentences:
    """The sentences of one utterance, available as soon as they are complete.

    The writer calls `feed()` any number of times, then `end()`; the speaking thread
    reads with `next()`.
    """

    def __init__(self) -> None:
        self._splitter = SentenceSplitter()
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._lock = threading.Lock()
        self._ended = False

    @classmethod
    def of(cls, text: str) -> Sentences:
        """A complete text."""
        sentences = cls()
        sentences.feed(text)
        sentences.end()
        return sentences

    def feed(self, chunk: str) -> None:
        with self._lock:
            if self._ended:
                raise ValueError("text fed after end()")
            for sentence in self._splitter.feed(chunk):
                self._queue.put(sentence)

    def end(self) -> None:
        """No more text: the pending part becomes the last sentence. Idempotent."""
        with self._lock:
            if self._ended:
                return
            self._ended = True
            for sentence in self._splitter.flush():
                self._queue.put(sentence)
            self._queue.put(None)

    def next(self, stop: threading.Event, poll_s: float) -> str | None:
        """The next sentence, waiting for it; None at the end or as soon as `stop` is set."""
        while not stop.is_set():
            try:
                return self._queue.get(timeout=poll_s)
            except queue.Empty:
                continue
        return None
