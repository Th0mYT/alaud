"""Command line entry point: `alaud`."""

from __future__ import annotations

import argparse
import codecs
import dataclasses
import json
import logging
import os
import sys
import threading

from alaud import __version__, paths
from alaud.adapters import claude_code_hooks as hooks
from alaud.config import (
    Config,
    ConfigError,
    config_override_path,
    load_config,
    user_config_path,
)
from alaud.dictation import DictationError, create_dictation
from alaud.prompt import ask
from alaud.server import SPEAK_PATH
from alaud.service import ServiceError, VoiceService
from alaud.speech.factory import create_backend
from alaud.speech.language import LanguageError
from alaud.speech.sentences import Sentences
from alaud.speech.speaker import Speaker
from alaud.speech_config import current_language, speech_settings

POLL_INTERVAL_S = 0.1
STDIN = "-"
STDIN_CHUNK = 4096


def cmd_config(config: Config, args: argparse.Namespace) -> int:
    override = config_override_path()
    print(f"your config file: {override or user_config_path()}", file=sys.stderr)
    print(json.dumps(dataclasses.asdict(config), indent=2, ensure_ascii=False))
    return 0


def feed_stdin(stream: Sentences) -> None:
    """Pass standard input to `stream` as it arrives (e.g. an LLM writing to a pipe)."""
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    while chunk := os.read(sys.stdin.fileno(), STDIN_CHUNK):
        stream.feed(decoder.decode(chunk))
    stream.feed(decoder.decode(b"", final=True))
    stream.end()


def cmd_say(config: Config, args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        language = current_language(config, args.language)
        settings = speech_settings(config, args.language, args.voice)
    except LanguageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    speaker = Speaker(create_backend(settings, language, normalize=not args.raw))
    try:
        if args.text == [STDIN]:
            feed_stdin(speaker.stream())
        else:
            speaker.speak(" ".join(args.text))
        if args.stop_after is not None:
            if not speaker.wait(args.stop_after):
                speaker.stop()
                print("stopped", file=sys.stderr)
        else:
            while not speaker.wait(POLL_INTERVAL_S):
                pass
    except KeyboardInterrupt:
        speaker.stop()
        print("\nstopped", file=sys.stderr)
    return 0


def cmd_listen(config: Config, args: argparse.Namespace) -> int:
    try:
        dictation = create_dictation(config, args.language)
    except DictationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    code = args.language or config.language.code
    print(f"listening with {config.stt.model} ({code}); Ctrl-C stops", file=sys.stderr)
    dictation.start(lambda text: print(text, flush=True))
    idle = threading.Event()
    try:
        while dictation.error is None:
            idle.wait(POLL_INTERVAL_S)
    except KeyboardInterrupt:
        print("stopped", file=sys.stderr)
    dictation.stop()
    if dictation.error is not None:
        print(f"error: {dictation.error}", file=sys.stderr)
        return 1
    return 0


def cmd_serve(config: Config, args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    service = VoiceService(config)
    try:
        service.start()
    except ServiceError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"listening on http://{config.server.host}:{service.port}{SPEAK_PATH}; Ctrl-C stops")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\nstopped", file=sys.stderr)
    finally:
        service.stop()
    return 0


def cmd_app(config: Config, args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    from alaud.tray import run_app  # GUI libraries: imported only here

    return run_app(VoiceService(config))


def cmd_hooks(config: Config, args: argparse.Namespace) -> int:
    return update_hooks(args.action)


def update_hooks(action: str) -> int:
    """Install or uninstall the Claude Code hooks, after showing the diff and asking."""
    path = hooks.SETTINGS_PATH
    try:
        settings = hooks.load_settings(path)
        change = hooks.with_ours if action == "install" else hooks.without_ours
        updated = change(settings)
    except hooks.HooksError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    before = hooks.dump(settings) if path.exists() else ""
    after = hooks.dump(updated)
    if before == after or (not path.exists() and not updated):
        print(f"nothing to change in {path}")
        return 0
    print(hooks.diff(path, before, after))
    if action == "install" and updated.get("disableAllHooks") is True:
        print(f'warning: "disableAllHooks": true in {path}: Claude Code will not run these hooks')
    if not ask(f"write {path}?"):
        print("cancelled, nothing written")
        return 0
    hooks.write_settings(path, after)
    print(f"written {path}")
    return 0


def cmd_uninstall(config: Config, args: argparse.Namespace) -> int:
    from alaud.uninstall import run_uninstall

    def hooks_here() -> bool:
        return hooks.has_hooks_of(hooks.load_settings(hooks.SETTINGS_PATH))

    try:
        return run_uninstall(config, hooks_here, lambda: update_hooks("uninstall"))
    except hooks.HooksError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def cmd_setup(config: Config, args: argparse.Namespace) -> int:
    from alaud.setup import run_setup

    code = args.language or config.language.code
    try:
        language = current_language(config, code)
    except LanguageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if code != config.language.code:
        path = user_config_path()
        if path.exists():
            print(f"to make {code!r} the default, set [language] code = {code!r} in {path}")
        else:
            content = f'[language]\ncode = "{code}"\n'
            print(f"{path} would be created with:\n{content}")
            if ask(f"create {path}?"):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
                config = load_config()

    return run_setup(config, language, args.listen, args.yes, lambda: update_hooks("install"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="alaud", description="Local voice for Claude Code.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("config", help="print the effective configuration")
    say = commands.add_parser("say", help="speak a text with the configured voice (Ctrl-C stops)")
    say.add_argument("text", nargs="+", help="text to speak, or - to read stdin as it arrives")
    say.add_argument("--stop-after", type=float, metavar="SECONDS", help="interrupt after SECONDS")
    say.add_argument("--raw", action="store_true", help="ignore the pronunciation rules")
    say.add_argument("--language", metavar="CODE", help="language pack (default: configured)")
    say.add_argument(
        "--voice", metavar="NAME", help="voice: a model in models.toml, or model:speaker (Kokoro)"
    )
    listen = commands.add_parser(
        "listen", help="print what is said at the microphone, phrase by phrase (Ctrl-C stops)"
    )
    listen.add_argument("--language", metavar="CODE", help="language pack (default: configured)")
    commands.add_parser(
        "serve", help="speak what Claude Code sends (POST /v1/speak, 127.0.0.1); Ctrl-C stops"
    )
    commands.add_parser("app", help="tray icon: switch the voice on and off, stop speaking")
    setup = commands.add_parser(
        "setup", help="first configuration: environment, models, hooks, Alaud.app on macOS"
    )
    setup.add_argument("--listen", action="store_true", help="set up dictation without asking")
    setup.add_argument("--language", metavar="CODE", help="language pack (default: configured)")
    setup.add_argument("--yes", action="store_true", help="download without asking")
    commands.add_parser("uninstall", help="undo setup: hooks, Alaud.app, models, settings")
    hooks_parser = commands.add_parser(
        "hooks",
        help="add or remove the Stop and UserPromptSubmit hooks in ~/.claude/settings.json "
        "(shows the diff)",
    )
    hooks_parser.add_argument("action", choices=["install", "uninstall"])
    args = parser.parse_args(argv)

    handlers = {
        "config": cmd_config,
        "say": cmd_say,
        "listen": cmd_listen,
        "serve": cmd_serve,
        "app": cmd_app,
        "setup": cmd_setup,
        "uninstall": cmd_uninstall,
        "hooks": cmd_hooks,
    }
    if args.command not in handlers:
        parser.print_help()
        return 0
    for old, new in paths.migrate_legacy_dirs():
        print(f"moved {old} to {new}", file=sys.stderr)
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return handlers[args.command](config, args)


if __name__ == "__main__":
    sys.exit(main())
