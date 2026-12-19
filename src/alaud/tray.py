"""Tray icon (`alaud app`): control the voice without a terminal.

`pystray` puts one icon in the menu bar (macOS), the notification area (Windows) or the system
tray (Linux). The app drives a `VoiceService` (server, runtime file and hooks are shared with
`alaud serve`) and a `DictationController` (menu item and push-to-talk shortcut → clipboard,
pasted only if the paste key is held; the shortcut is switched on and off from the menu). What
the menu shows lives in `TrayState`; menu texts come from the `[ui]` section of the language
pack (`alaud.ui_text`).

Threads: pystray runs the UI on the main thread (AppKit on macOS: UI changes go through
`on_ui_thread`); `setup` runs once in its own thread; push-to-talk callbacks come from the
pynput listener and go to the dictation worker; the loading animation has its own short-lived
thread. `refresh()` may be called from any of them.
"""

from __future__ import annotations

import functools
import logging
import sys
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

import pystray

from alaud import settings
from alaud.config import ConfigError, resolve_path
from alaud.dictation_controller import DictationController
from alaud.hotkey import HotkeyError, PushToTalk, missing_permissions, shortcut_label
from alaud.service import ServiceError, Utterance, VoiceService
from alaud.speech.language import LanguageError
from alaud.tray_icons import STATES, glyph, loading_frames
from alaud.tray_state import TrayState
from alaud.ui_text import UiText

log = logging.getLogger(__name__)

APP_NAME = "Alaud"
LABEL_CHARS = 60
FRAME_S = 0.12  # loading animation: one frame every FRAME_S seconds


def shorten(text: str, limit: int = LABEL_CHARS) -> str:
    """`text` cut to a menu-friendly length."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def recent_label(summary: Utterance) -> str:
    """'project: text' cut to a menu-friendly length."""
    return shorten(f"{summary.source}: {summary.text}" if summary.source else summary.text)


def on_ui_thread(action: Callable[[], None]) -> None:
    """Run `action` where the toolkit allows UI changes: AppKit only on the main thread."""
    if sys.platform == "darwin":
        from PyObjCTools import AppHelper

        AppHelper.callAfter(action)
    else:
        action()


def hide_from_dock() -> None:
    """macOS: icon in the menu bar only, no Dock icon (pystray does not do it)."""
    if sys.platform == "darwin":
        import AppKit

        AppKit.NSApplication.sharedApplication().setActivationPolicy_(
            AppKit.NSApplicationActivationPolicyAccessory
        )


class TrayIcon(pystray.Icon):  # type: ignore[misc]
    """On macOS the image is a template, coloured by the system for the light or dark menu bar.
    pystray has no option for it: this relies on its internal `_assert_image`."""

    def _assert_image(self) -> None:
        super()._assert_image()
        if sys.platform == "darwin" and self._icon_image is not None:
            self._icon_image.setTemplate_(True)
            self._status_item.button().setImage_(self._icon_image)


def run_app(service: VoiceService) -> int:
    """Show the icon and run until Quit; the voice starts at once."""
    images = {state: glyph(state) for state in STATES}
    frames = loading_frames()
    state = TrayState()
    animating = threading.Event()
    texts = UiText(resolve_path(service.config.paths.languages))
    icon: Any = None  # the pystray icon, created below once the menu exists

    def ui(key: str, **fields: str) -> str:
        """Menu text `key` in the current language (it follows a language change at once)."""
        return texts(service.config.language.code, key, **fields)

    def label(key: str) -> Callable[[Any], str]:
        return lambda _: ui(key)

    def error(exc: object) -> str:
        return ui("error", error=str(exc))

    # icon and status line

    def animate() -> None:
        """Cycles the loading frames while something loads, then shows the final image."""
        frame = 0
        while state.image_state(service) == "loading":
            image = frames[frame % len(frames)]

            def show(image: Any = image) -> None:
                icon.icon = image

            on_ui_thread(show)
            frame += 1
            time.sleep(FRAME_S)
        animating.clear()
        refresh()  # restarts the animation if loading began again meanwhile

    def refresh() -> None:
        """Redraw icon, tooltip and menu from `state`; callable from any thread."""
        image_state = state.image_state(service)
        image, title = images[image_state], f"{APP_NAME}: {state.status(service, ui)}"
        if image_state == "loading" and not animating.is_set():
            animating.set()
            threading.Thread(target=animate, daemon=True).start()

        def update() -> None:
            if image_state != "loading":  # while loading, the animation sets the image
                icon.icon = image
            icon.title = title
            icon.update_menu()

        on_ui_thread(update)

    def in_background(work: Callable[[], None]) -> None:
        threading.Thread(target=work, daemon=True).start()

    dictation = DictationController(service, state, ui, refresh)

    # voice

    def switch_on() -> None:
        """Runs off the UI thread: the first start loads the voice models (a few seconds)."""
        state.loading, state.note = True, ""
        refresh()
        try:
            service.start()
        except ServiceError as exc:
            state.note = error(exc)
        state.loading = False
        refresh()

    # menu callbacks: pystray passes (icon, item) and counts every positional parameter, so
    # extra arguments are bound with functools.partial, not closure defaults

    def toggle(_icon: Any, _item: Any) -> None:
        if service.running:
            service.stop()
            state.note = ""
            refresh()
        else:
            in_background(switch_on)

    def stop_speaking(_icon: Any, _item: Any) -> None:
        service.stop_speaking()

    def set_project(name: str, enabled: bool, _icon: Any, _item: Any) -> None:
        service.set_enabled(name, enabled)

    def repeat(utterance: Utterance, _icon: Any, _item: Any) -> None:
        service.repeat(utterance)

    def toggle_listening(_icon: Any, _item: Any) -> None:
        dictation.toggle()

    def copy_again(_icon: Any, _item: Any) -> None:
        dictation.copy_again()

    def listen_label(_: Any) -> str:
        if state.listening:
            return ui("listen_stop")
        return ui("listen_missing" if dictation.models_missing() else "listen")

    def choose(changes: list[settings.Setting], _icon: Any, _item: Any) -> None:
        """Save a quick setting, then reload the voice and the listening models."""

        def work() -> None:
            state.loading, state.note = True, ""
            refresh()
            try:
                service.reload(settings.save(changes))
                dictation.reset()
            except (ConfigError, ServiceError, OSError) as exc:
                state.note = error(exc)
            state.loading = False
            refresh()

        in_background(work)

    def radio(text: str, changes: list[settings.Setting], chosen: bool) -> Any:
        return pystray.MenuItem(
            text, functools.partial(choose, changes), checked=lambda _: chosen, radio=True
        )

    def none_item() -> Any:
        return pystray.MenuItem(label("none"), None, enabled=False)

    # submenus, rebuilt each time they open

    def language_items() -> Iterator[Any]:
        config = service.config
        found = settings.languages(config)
        if not found:
            yield none_item()
        for code, name in found:
            yield radio(name, settings.language_changes(code), code == config.language.code)

    def voice_items() -> Iterator[Any]:
        config = service.config
        code = config.language.code
        try:
            current = settings.current_voice(config)
        except LanguageError:
            current = ""
        found = settings.downloaded_voices(config, code)
        if not found:
            yield none_item()
        for name in found:
            change = [settings.Setting("tts", "voice", name)]
            yield radio(settings.voice_label(name, code), change, name == current)

    def speed_items() -> Iterator[Any]:
        speed = service.config.tts.speed
        for value in settings.SPEEDS:
            change = [settings.Setting("tts", "speed", value)]
            yield radio(f"{value:g}×", change, value == speed)

    def project_items() -> Iterator[Any]:
        """One item per project seen so far, ticked when its voice is on."""
        projects = service.projects()
        if not projects:
            yield none_item()
        for name, enabled in projects:
            flip = functools.partial(set_project, name, not enabled)
            yield pystray.MenuItem(name, flip, checked=lambda _, enabled=enabled: enabled)

    def recent_items() -> Iterator[Any]:
        """The latest summaries, newest first; a click reads one again."""
        recent = service.recent()
        if not recent:
            yield none_item()
        for utterance in recent:
            yield pystray.MenuItem(recent_label(utterance), functools.partial(repeat, utterance))

    def dictation_items() -> Iterator[Any]:
        """The last dictation; a click copies it again."""
        if not state.last_dictation:
            yield none_item()
        else:
            yield pystray.MenuItem(shorten(state.last_dictation), copy_again)

    # push-to-talk

    push_to_talk: PushToTalk | None = None
    key_lock = threading.Lock()  # the menu switch and shutdown may race

    def watch_key() -> str:
        """Start watching the shortcut, if set and switched on; the returned note says why it
        will not work, if so."""
        nonlocal push_to_talk
        hotkey = service.config.hotkey
        if not hotkey.push_to_talk or not hotkey.enabled or push_to_talk is not None:
            return ""
        try:
            watcher = PushToTalk(
                hotkey.push_to_talk, hotkey.paste, dictation.key_down, dictation.key_up
            )
            watcher.start()
        except HotkeyError as exc:
            return error(exc)
        push_to_talk = watcher
        missing = missing_permissions()
        if missing or not watcher.trusted:
            names = ui("and").join(ui(name) for name in missing) or ui("accessibility")
            return ui("status_no_keyboard", missing=names)
        return ""

    def unwatch_key() -> None:
        nonlocal push_to_talk
        if push_to_talk is not None:
            push_to_talk.stop()
            push_to_talk = None

    def toggle_key(_icon: Any, _item: Any) -> None:
        """Menu switch: save `[hotkey] enabled`, then start or stop watching the keyboard."""

        def work() -> None:
            enabled = not service.config.hotkey.enabled
            change = [settings.Setting("hotkey", "enabled", enabled)]
            with key_lock:
                try:
                    service.replace_config(settings.save(change))
                except (ConfigError, OSError) as exc:
                    state.note = error(exc)
                else:
                    if enabled:
                        state.note = watch_key()
                    else:
                        unwatch_key()
                        dictation.key_up(None)  # switched off while held: no release will come
                        state.note = ""
            refresh()

        in_background(work)

    def key_label(_: Any) -> str:
        return ui("push_to_talk", keys=shortcut_label(service.config.hotkey.push_to_talk))

    # lifecycle

    def shutdown() -> None:
        """Stop everything; called by Quit and again on the way out (it is idempotent)."""
        with key_lock:
            unwatch_key()
        dictation.shutdown()
        service.stop()

    def quit_app(icon: Any, _item: Any) -> None:
        shutdown()
        icon.stop()

    def setup(icon: Any) -> None:
        """Runs once in its own thread when the icon is shown."""
        icon.visible = True
        switch_on()
        dictation.preload()
        if key_note and not state.note:
            state.note = key_note
            refresh()

    menu = pystray.Menu(
        pystray.MenuItem(lambda _: state.status(service, ui), None, enabled=False),
        pystray.MenuItem(label("voice"), toggle, checked=lambda _: service.running),
        pystray.MenuItem(listen_label, toggle_listening, enabled=lambda _: dictation.can_listen()),
        pystray.MenuItem(
            key_label,
            toggle_key,
            checked=lambda _: service.config.hotkey.enabled,
            enabled=lambda _: bool(service.config.hotkey.push_to_talk),
        ),
        pystray.MenuItem(
            label("stop_speaking"), stop_speaking, enabled=lambda _: service.current is not None
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(label("projects"), pystray.Menu(project_items)),
        pystray.MenuItem(label("recent"), pystray.Menu(recent_items)),
        pystray.MenuItem(label("dictation"), pystray.Menu(dictation_items)),
        pystray.MenuItem(
            label("settings"),
            pystray.Menu(
                pystray.MenuItem(label("language"), pystray.Menu(language_items)),
                pystray.MenuItem(label("tts_voice"), pystray.Menu(voice_items)),
                pystray.MenuItem(label("speed"), pystray.Menu(speed_items)),
            ),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(label("quit"), quit_app),
    )
    icon = TrayIcon("alaud", images["off"], f"{APP_NAME}: {ui('status_off')}", menu)
    service.on_change = refresh
    key_note = watch_key()  # after the icon exists: key events redraw it
    hide_from_dock()
    try:
        icon.run(setup=setup)  # blocks; setup runs in its own thread
    finally:
        shutdown()  # also on Ctrl-C in the terminal that launched the app
    return 0
