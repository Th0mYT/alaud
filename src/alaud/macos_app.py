"""Alaud.app: a small macOS launcher for `alaud app`, created by `alaud setup` (D-029, D-035).

The bundle holds a tiny C program that starts the installed `alaud app` as a child process and
waits for it. Staying the parent keeps the app as the "responsible process", so macOS grants
Microphone, Accessibility and Input Monitoring to Alaud instead of to Python or to the terminal.
The Python code stays where it is installed: upgrades apply on the next start, without
rebuilding. Rebuilding changes the ad hoc signature, and macOS asks for the permissions again.
"""

from __future__ import annotations

import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from alaud import __version__
from alaud.logo import logo
from alaud.prompt import ask

APP_NAME = "Alaud"
ICON_NAME = "AppIcon"
# iconset entries: (file name, pixels), as `iconutil` expects them
ICON_SIZES = [
    (f"icon_{points}x{points}{suffix}.png", points * scale)
    for points in (16, 32, 128, 256, 512)
    for scale, suffix in ((1, ""), (2, "@2x"))
]
BUNDLE_ID = "io.github.th0myt.alaud"
EXECUTABLE_KEY = "AlaudExecutable"  # Info.plist: the `alaud` the bundle launches
MICROPHONE_REASON = (
    "Alaud listens to the microphone only while you dictate; the audio stays on this computer "
    "and is not saved."
)

LAUNCHER_C = r"""// Alaud launcher: runs `alaud app` as a child process and waits for it (D-029).
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;

static const char *ALAUD_BIN = @ALAUD_BIN@;
static volatile pid_t child = 0;

static void forward(int sig) {
    if (child > 0) kill(child, sig);
}

int main(void) {
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_addopen(&actions, STDIN_FILENO, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&actions, STDOUT_FILENO, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&actions, STDERR_FILENO, "/dev/null", O_WRONLY, 0);

    signal(SIGTERM, forward);
    signal(SIGINT, forward);
    signal(SIGHUP, forward);

    char *argv[] = {(char *)ALAUD_BIN, "app", NULL};
    pid_t pid;
    int err = posix_spawn(&pid, ALAUD_BIN, &actions, NULL, argv, environ);
    posix_spawn_file_actions_destroy(&actions);
    if (err != 0) {
        fprintf(stderr, "alaud: cannot start %s (error %d)\n", ALAUD_BIN, err);
        return 1;
    }
    child = pid;

    int status = 0;
    while (waitpid(pid, &status, 0) < 0) {
        /* interrupted by a forwarded signal: keep waiting */
    }
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    return 128 + WTERMSIG(status);
}
"""

PERMISSION_STEPS = """\
  To finish:
    1. Quit any other `alaud app`, then open Alaud (Spotlight) and allow the microphone.
    2. System Settings > Privacy & Security > Accessibility and > Input Monitoring:
       add {app} with "+" and switch it on.
    3. Quit Alaud from its icon and open it again."""


def executable() -> Path:
    """The `alaud` command of the environment running this code (uv tool or source checkout)."""
    return Path(sys.executable).parent / "alaud"  # not resolved: upgrades keep this path


def app_path() -> Path:
    return Path.home() / "Applications" / f"{APP_NAME}.app"


def c_string(text: str) -> str:
    """`text` as a C string literal."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def launcher_source(alaud: Path) -> str:
    """The C source of the launcher for an `alaud` command."""
    return LAUNCHER_C.replace("@ALAUD_BIN@", c_string(str(alaud)))


def info_plist(version: str, alaud: Path) -> dict[str, Any]:
    return {
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": APP_NAME,
        "CFBundleIconFile": ICON_NAME,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSMinimumSystemVersion": "12.0",
        "LSUIElement": True,  # menu bar only, no Dock icon
        "NSMicrophoneUsageDescription": MICROPHONE_REASON,
        EXECUTABLE_KEY: str(alaud),
    }


def run(command: list[str]) -> None:
    subprocess.run(command, check=True)


def write_iconset(folder: Path) -> None:
    """The logo at every size of a macOS iconset (`folder` must end in `.iconset`)."""
    folder.mkdir(parents=True)
    for name, pixels in ICON_SIZES:
        logo(pixels).save(folder / name)


def build(bundle: Path, alaud: Path) -> None:
    """Write, compile and sign the launcher bundle at `bundle` (which must not exist)."""
    macos = bundle / "Contents" / "MacOS"
    macos.mkdir(parents=True)
    resources = bundle / "Contents" / "Resources"
    resources.mkdir()
    iconset = bundle.parent / f"{ICON_NAME}.iconset"
    write_iconset(iconset)
    run(["iconutil", "-c", "icns", "-o", str(resources / f"{ICON_NAME}.icns"), str(iconset)])
    with (bundle / "Contents" / "Info.plist").open("wb") as f:
        plistlib.dump(info_plist(__version__, alaud), f)
    source = bundle.parent / "launcher.c"
    source.write_text(launcher_source(alaud), encoding="utf-8")
    run(["xcrun", "clang", "-O2", "-Wall", "-o", str(macos / APP_NAME), str(source)])
    run(["codesign", "--force", "--sign", "-", "--identifier", BUNDLE_ID, str(bundle)])


def read_plist(bundle: Path) -> dict[str, Any]:
    """The bundle's Info.plist; empty if it is missing or unreadable."""
    try:
        with (bundle / "Contents" / "Info.plist").open("rb") as f:
            data = plistlib.load(f)
    except (OSError, ValueError, plistlib.InvalidFileException):
        return {}
    return data if isinstance(data, dict) else {}


def has_compiler() -> bool:
    """Whether the Xcode command line tools are there (`xcrun` alone is always present)."""
    try:
        return subprocess.run(["xcode-select", "-p"], capture_output=True).returncode == 0
    except OSError:
        return False


def install(target: Path, alaud: Path) -> None:
    """Build the bundle in a temporary folder, then move it to `target`, replacing it."""
    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp) / f"{APP_NAME}.app"
        build(bundle, alaud)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(bundle), target)


def offer(target: Path, alaud: Path) -> bool:
    """Create the app after a confirmation; True if it is there and launches `alaud`."""
    if not alaud.exists():
        print(f"  skipped: {alaud} not found")
        return False
    question = f"  create {target} (menu bar app with its own permissions)?"
    if target.exists():
        plist = read_plist(target)
        if plist.get("CFBundleIdentifier") != BUNDLE_ID:
            print(f"  skipped: {target} exists and is not this app")
            return False
        if plist.get(EXECUTABLE_KEY) == str(alaud):
            print(f"  {target} is already there")
            return True
        question = f"  {target} starts another copy of alaud: replace it (permissions again)?"
    if not has_compiler():
        print("  needs the Xcode command line tools: run `xcode-select --install`, then")
        print("  `alaud setup` again (or use `alaud app` from the terminal)")
        return False
    if not ask(question):
        return False
    try:
        install(target, alaud)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"  could not create it: {exc}")
        return False
    print(f"  created {target}")
    print(PERMISSION_STEPS.format(app=target))
    return True
