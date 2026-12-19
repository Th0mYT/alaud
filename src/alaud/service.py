"""The voice service: voice + local server + runtime file, switched on and off together.

Used by `alaud serve` (terminal) and by the tray app. While the service is off there is no
runtime file, so the Claude Code hooks stay silent and no summary line is requested.

Above the speech core (whose rule is "the last text wins") the service adds:
- a queue: texts are spoken one after the other, none interrupts another;
- sources (projects): with more than one, the name is spoken first; each can be muted, and the
  muted ones are listed in the runtime file so that the hooks can skip them too;
- the latest texts, kept in memory only (never written to disk), to read them again;
- the text being spoken (`current`) and a pause, used while dictating so that the microphone
  does not hear the voice.
"""

from __future__ import annotations

import collections
import logging
import os
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Protocol

from alaud.config import Config, resolve_path
from alaud.runtime import Runtime, is_alive, new_token, read_runtime, remove_runtime, write_runtime
from alaud.server import create_server
from alaud.summary import with_project

log = logging.getLogger(__name__)


class Player(Protocol):
    def speak(self, text: str) -> None: ...

    def stop(self) -> None: ...

    def wait(self, timeout: float | None = None) -> bool: ...


class ServiceError(RuntimeError):
    """Raised when the service cannot start (voice not loadable, address busy, already running)."""


@dataclass(frozen=True)
class Utterance:
    """A text to speak and its source (the project it comes from; empty if unknown)."""

    source: str
    text: str


def default_voice(config: Config) -> Player:
    """The configured voice (loads the models: may take a few seconds)."""
    from alaud.speech.factory import create_backend
    from alaud.speech.language import LanguageError
    from alaud.speech.speaker import Speaker
    from alaud.speech_config import current_language, speech_settings

    try:
        return Speaker(create_backend(speech_settings(config), current_language(config)))
    except LanguageError as exc:
        raise ServiceError(str(exc)) from exc


class VoiceService:
    """Switches the voice, the local server and the runtime file on and off together, and
    speaks what the server receives, one text after the other.

    Threads: the server's request threads call `submit`; one queue thread (`_speak_queue`)
    speaks; the UI (tray or terminal) calls everything else.
    Synchronisation:
    - `_lock` (re-entrant) guards server, runtime file, projects and recent texts;
    - `_speak_lock` with `_epoch` makes `stop_speaking` drop what was queued before it, even a
      text the queue thread has just taken;
    - `_resumed` is the pause used while dictating: the queue thread waits on it.
    `current` and `on_change` are set and called from the queue thread.
    """

    def __init__(self, config: Config, voice_factory: Callable[[], Player] | None = None) -> None:
        self._config = config
        self._voice_factory = voice_factory or (lambda: default_voice(self._config))
        self._voice: Player | None = None
        self._server: ThreadingHTTPServer | None = None
        self._threads: list[threading.Thread] = []
        self._lock = threading.RLock()
        self._queue: queue.Queue[tuple[int, Utterance] | None] = queue.Queue()
        self._runtime: Runtime | None = None
        self._projects: dict[str, bool] = {}  # name → enabled, in order of appearance
        self._recent: collections.deque[Utterance] = collections.deque(
            maxlen=config.summary.history
        )
        # each queued text carries the epoch; stop_speaking() bumps it, so texts queued
        # before it are dropped even if the queue thread already took them
        self._speak_lock = threading.Lock()
        self._epoch = 0
        self._resumed = threading.Event()
        self._resumed.set()
        #: the text being spoken, if any
        self.current: Utterance | None = None
        self.runtime_path: Path = resolve_path(config.paths.runtime_file)
        self.port: int | None = None
        #: called (on a service thread) when projects or recent summaries change
        self.on_change: Callable[[], None] | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    @property
    def config(self) -> Config:
        return self._config

    def start(self) -> None:
        """Load the voice (first time only), bind the server, publish the runtime file."""
        with self._lock:
            if self._server is not None:
                return
            other = read_runtime(self.runtime_path)
            if other is not None and other.pid != os.getpid() and is_alive(other):
                raise ServiceError(f"another voice server is running (pid {other.pid})")
            if self._voice is None:
                self._voice = self._voice_factory()
            host, token = self._config.server.host, new_token()
            try:
                server = create_server(host, self._config.server.port, token, self.submit)
            except OSError as exc:
                address = f"{host}:{self._config.server.port}"
                raise ServiceError(f"cannot listen on {address}: {exc}") from exc
            self.port = int(server.server_address[1])
            self._queue = queue.Queue()
            self._threads = [
                threading.Thread(target=server.serve_forever, name="server", daemon=True),
                threading.Thread(
                    target=self._speak_queue,
                    args=(self._voice, self._queue),
                    name="queue",
                    daemon=True,
                ),
            ]
            for thread in self._threads:
                thread.start()
            self._server = server
            self._runtime = Runtime(port=self.port, token=token, pid=os.getpid())
            self._publish()
            log.info("voice on: http://%s:%d", host, self.port)

    def stop(self) -> None:
        """Remove the runtime file, close the server, empty the queue, interrupt the voice.
        Safe to repeat."""
        with self._lock:
            server, self._server = self._server, None
            if server is None:
                return
            remove_runtime(self.runtime_path, os.getpid())
            self._runtime = None
            server.shutdown()
            server.server_close()
            self.stop_speaking()
            self._resumed.set()  # a paused queue thread must see the end
            self._queue.put(None)  # ends the queue thread
            for thread in self._threads:
                thread.join()
            self._threads = []
            self.port = None
            log.info("voice off")

    def stop_speaking(self) -> None:
        """Drop the texts waiting in the queue and interrupt the one being spoken."""
        with self._speak_lock:
            self._epoch += 1
            while True:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break
            if self._voice is not None:
                self._voice.stop()

    def reload(self, config: Config) -> None:
        """Apply a new configuration (language, voice, speed): the voice is loaded again.
        The service is switched off and, if it was on, on again (may raise ServiceError)."""
        with self._lock:
            was_running = self.running
            self.stop()
            self._config = config
            self._voice = None
            if was_running:
                self.start()

    def replace_config(self, config: Config) -> None:
        """Apply a new configuration that does not touch the voice or the server (e.g. the
        push-to-talk switch): nothing is stopped or loaded again."""
        with self._lock:
            self._config = config

    def pause(self) -> None:
        """Interrupt the text being spoken and hold the queue until `resume()`; texts that
        arrive meanwhile wait their turn."""
        with self._speak_lock:
            self._resumed.clear()
            if self._voice is not None:
                self._voice.stop()

    def resume(self) -> None:
        self._resumed.set()

    @property
    def paused(self) -> bool:
        return not self._resumed.is_set()

    def submit(self, text: str, source: str = "") -> None:
        """Queue `text` from `source` (the server calls this); muted sources are ignored."""
        with self._lock:
            if source and source not in self._projects:
                self._projects[source] = True
            if source and not self._projects[source]:
                return
            summary = Utterance(source=source, text=text)
            self._recent.appendleft(summary)
        self._enqueue(summary)
        self._changed()

    def repeat(self, summary: Utterance) -> None:
        """Read a recent summary again (queued like a new one)."""
        self._enqueue(summary)

    def _enqueue(self, summary: Utterance) -> None:
        with self._speak_lock:
            self._queue.put((self._epoch, summary))

    def projects(self) -> list[tuple[str, bool]]:
        with self._lock:
            return list(self._projects.items())

    def recent(self) -> list[Utterance]:
        with self._lock:
            return list(self._recent)

    def set_enabled(self, source: str, enabled: bool) -> None:
        """Mute or unmute a source; the hooks see it through the runtime file."""
        with self._lock:
            self._projects[source] = enabled
            self._publish()
        self._changed()

    def _publish(self) -> None:
        if self._runtime is None:
            return
        muted = tuple(name for name, enabled in self._projects.items() if not enabled)
        self._runtime = Runtime(
            port=self._runtime.port, token=self._runtime.token, pid=self._runtime.pid, muted=muted
        )
        write_runtime(self.runtime_path, self._runtime)

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    def _spoken(self, summary: Utterance) -> str:
        """The text to say: the project's name first, when another project could be speaking."""
        others = any(
            enabled and name != summary.source for name, enabled in list(self._projects.items())
        )
        if not (summary.source and others):
            return summary.text
        languages = resolve_path(self._config.paths.languages)
        code = self._config.language.code
        return with_project(languages, code, summary.source, summary.text)

    def _start_speaking(self, voice: Player, epoch: int, summary: Utterance) -> bool:
        """Wait while paused, then speak `summary`; False if it was dropped meanwhile."""
        while True:
            self._resumed.wait()
            with self._speak_lock:
                if not self._resumed.is_set():  # paused between the wait and the lock
                    continue
                if epoch != self._epoch:  # queued before an interruption
                    return False
                self.current = summary
                voice.speak(self._spoken(summary))
                return True

    def _speak_queue(self, voice: Player, texts: queue.Queue[tuple[int, Utterance] | None]) -> None:
        """One text at a time: speak, wait for the end, next."""
        while (item := texts.get()) is not None:
            epoch, summary = item
            if not self._start_speaking(voice, epoch, summary):
                continue
            self._changed()
            voice.wait()
            self.current = None
            self._changed()
