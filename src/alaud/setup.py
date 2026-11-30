"""First configuration (`alaud setup`): check the environment, download the models, install hooks.

Nothing is written without asking: models are downloaded after a confirmation, the Claude Code
hooks go through the usual diff + confirmation of `alaud hooks install`, and on macOS Alaud.app is
created after a confirmation. `--yes` answers yes to the downloads only (the rest always asks).
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from alaud import macos_app, paths
from alaud.adapters import CLAUDE_CODE
from alaud.config import Config, config_override_path, resolve_path, user_config_path
from alaud.models import ModelError, ModelSpec, download, load_manifest
from alaud.progress import TerminalProgress, format_bytes
from alaud.prompt import ask
from alaud.speech.language import Language
from alaud.speech_config import effective_voice, split_voice

OK = "ok"
WARN = "!!"
MISSING = "--"
CLAUDE_HOME = Path.home() / ".claude"
# package name on Debian/Ubuntu; to be checked on other distributions
APPINDICATOR_FIX = (
    "install AppIndicator support, e.g. `sudo apt install gir1.2-ayatanaappindicator3-0.1`"
)


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # OK, WARN or MISSING
    detail: str
    fix: str = ""


def _audio_device(kind: str, configured: str) -> Check:
    name = f"audio {kind}"
    try:
        import sounddevice

        device = sounddevice.query_devices(configured or None, kind=kind)
    except OSError as exc:  # PortAudio library missing (Linux)
        return Check(name, MISSING, str(exc), _portaudio_fix())
    except Exception as exc:  # no such device
        return Check(name, MISSING, str(exc), f"check [audio] {kind}_device in config.toml")
    return Check(name, OK, str(device["name"]))


def _portaudio_fix() -> str:
    if sys.platform.startswith("linux"):
        return "install PortAudio, e.g. `sudo apt install libportaudio2` (Debian/Ubuntu)"
    return "reinstall the app: the sounddevice package ships PortAudio on macOS and Windows"


def _espeak() -> Check:
    try:
        import espeakng_loader

        library = Path(espeakng_loader.get_library_path())
    except Exception as exc:
        return Check("espeak-ng", MISSING, str(exc), "reinstall the app (espeakng-loader)")
    if not library.exists():
        return Check("espeak-ng", MISSING, f"{library} not found", "reinstall the app")
    return Check("espeak-ng", OK, library.name)


def _tray() -> Check:
    try:
        import pystray
    except Exception as exc:
        return Check("tray icon", MISSING, str(exc), APPINDICATOR_FIX)
    backend = pystray.Icon.__module__.rsplit("_", 1)[-1]
    if backend == "xorg":  # no real menus with the plain X11 backend
        return Check("tray icon", WARN, "basic X11 backend: menus may not work", APPINDICATOR_FIX)
    return Check("tray icon", OK, f"backend {backend}")


def _microphone_note() -> Check:
    if sys.platform == "darwin":
        detail = "macOS asks for permission on first use (System Settings › Privacy › Microphone)"
        return Check("microphone permission", WARN, detail, "allow it for the app or terminal")
    return Check("microphone permission", OK, "no system prompt expected")


def _user_config() -> Check:
    override = config_override_path()
    if override is not None:
        return Check("config override", OK, str(override))
    detail = f"defaults only; to change them create {user_config_path()}"
    return Check("config override", OK, detail)


def claude_code_present() -> bool:
    return shutil.which("claude") is not None or CLAUDE_HOME.is_dir()


def check_environment(config: Config, listen: bool) -> list[Check]:
    checks = [
        Check("python", OK, sys.version.split()[0]),
        Check("install", OK, "installed package" if paths.installed() else "source checkout"),
        _user_config(),
        _audio_device("output", config.audio.output_device),
        _espeak(),
        _tray(),
    ]
    if listen:
        checks += [_audio_device("input", config.audio.input_device), _microphone_note()]
    if config.adapter(CLAUDE_CODE) is not None:
        found = claude_code_present()
        checks.append(
            Check(
                "Claude Code",
                OK if found else WARN,
                "found" if found else "not found (`claude` command or ~/.claude)",
                "" if found else "install Claude Code, or disable the adapter in config.toml",
            )
        )
    return checks


def required_models(config: Config, language: Language, listen: bool) -> list[str]:
    """Model names needed: the voice of the language (unless `say`), plus VAD and STT to listen."""
    names = []
    if config.tts.engine == "sherpa":
        names.append(split_voice(effective_voice(config, language.code))[0])
    if listen:
        names += [config.vad.model, config.stt.model]
    return [name for name in names if name]


def missing_specs(config: Config, names: list[str]) -> list[ModelSpec]:
    """The specs of `names` not downloaded yet; unknown names raise ModelError."""
    specs = {spec.name: spec for spec in load_manifest(resolve_path(config.paths.models_manifest))}
    unknown = [name for name in names if name not in specs]
    if unknown:
        raise ModelError(f"models not in the manifest: {unknown}")
    models_dir = resolve_path(config.paths.models_dir)
    return [specs[name] for name in names if not (models_dir / name).exists()]


def print_checks(checks: list[Check]) -> bool:
    """Print one line per check (and its fix); True if nothing is missing."""
    for check in checks:
        print(f"  [{check.status}] {check.name:22} {check.detail}")
        if check.fix:
            print(f"       {'':22} → {check.fix}")
    return all(check.status != MISSING for check in checks)


def download_models(config: Config, specs: list[ModelSpec]) -> bool:
    models_dir = resolve_path(config.paths.models_dir)
    ok = True
    for index, spec in enumerate(specs, start=1):
        progress = TerminalProgress(f"[{index}/{len(specs)}] {spec.name}")
        try:
            download(spec, models_dir, progress=progress)
        except ModelError as exc:
            progress.fail(str(exc))
            ok = False
            continue
        progress.finish("downloaded")
    return ok


def wants_listening(config: Config, listen: bool, assume_yes: bool) -> bool:
    """Whether to set up dictation too: asked for, already downloaded, or answered yes."""
    if listen or not missing_specs(config, [config.vad.model, config.stt.model]):
        return True
    return not assume_yes and ask("Also set up dictation (speech recognition, ~600 MB)?")


def run_setup(
    config: Config,
    language: Language,
    listen: bool,
    assume_yes: bool,
    install_hooks: Callable[[], int],
) -> int:
    try:
        listen = wants_listening(config, listen, assume_yes)
    except ModelError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print("\n1. Environment")
    environment_ok = print_checks(check_environment(config, listen))

    print("\n2. Models")
    names = required_models(config, language, listen)
    try:
        missing = missing_specs(config, names)
    except ModelError as exc:
        print(f"  error: {exc}", file=sys.stderr)
        return 1
    models_dir = resolve_path(config.paths.models_dir)
    models_ok = True
    if not missing:
        print(f"  all present in {models_dir}: {', '.join(names) or 'none needed'}")
    else:
        total = sum(spec.size_bytes for spec in missing)
        size = format_bytes(total) if all(spec.size_bytes for spec in missing) else "size unknown"
        listed = ", ".join(spec.name for spec in missing)
        print(f"  to download into {models_dir}: {listed} ({size})")
        if ask("  download them now?", assume_yes):
            models_ok = download_models(config, missing)
        else:
            models_ok = False
            print("  skipped: run `alaud setup` again when ready")

    print("\n3. Claude Code")
    if config.adapter(CLAUDE_CODE) is None:
        print("  adapter disabled in config.toml: nothing to do")
    elif not claude_code_present():
        print("  not found: install Claude Code, then run `alaud setup` or `alaud hooks install`")
    else:
        install_hooks()

    start = "start the voice with `alaud app`"
    if sys.platform == "darwin":
        print("\n4. Alaud.app")
        target = macos_app.app_path()
        if macos_app.offer(target, macos_app.executable()):
            start = f"open Alaud ({target})"

    print()
    if environment_ok and models_ok:
        print(f"Ready: {start}.")
        return 0
    print("Not ready yet: fix the items above and run `alaud setup` again.")
    return 1
