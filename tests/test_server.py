from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from alaud.runtime import Runtime, read_runtime, remove_runtime, write_runtime
from alaud.server import SPEAK_PATH, create_server

TOKEN = "secret"


@pytest.fixture
def server() -> Iterator[tuple[int, list[str]]]:
    spoken: list[str] = []

    def speak(text: str, source: str) -> None:
        spoken.append(f"{source}|{text}")

    httpd = create_server("127.0.0.1", 0, TOKEN, speak)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield int(httpd.server_address[1]), spoken
    httpd.shutdown()
    httpd.server_close()


def post(port: int, body: bytes, token: str = TOKEN, path: str = SPEAK_PATH) -> int:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=body,
        headers={"Authorization": f"Bearer {token}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return exc.code


def test_speaks_the_text(server: tuple[int, list[str]]) -> None:
    port, spoken = server
    assert post(port, json.dumps({"text": "ciao"}).encode()) == 202
    assert post(port, json.dumps({"text": "ciao", "source": "proj"}).encode()) == 202
    assert spoken == ["|ciao", "proj|ciao"]


@pytest.mark.parametrize(
    ("body", "token", "path", "status"),
    [
        (b'{"text": "x"}', "wrong", SPEAK_PATH, 401),
        (b'{"text": "x"}', TOKEN, "/v1/other", 404),
        (b'{"other": "x"}', TOKEN, SPEAK_PATH, 400),
        (b'{"text": "  "}', TOKEN, SPEAK_PATH, 400),
        (b"not json", TOKEN, SPEAK_PATH, 400),
        (b'{"text": "x", "source": 1}', TOKEN, SPEAK_PATH, 400),
        (b'["x"]', TOKEN, SPEAK_PATH, 400),
    ],
)
def test_rejects_bad_requests(
    server: tuple[int, list[str]], body: bytes, token: str, path: str, status: int
) -> None:
    port, spoken = server
    assert post(port, body, token, path) == status
    assert spoken == []


def test_runtime_file_is_private_and_owned(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "runtime.json"
    write_runtime(path, Runtime(port=1234, token="t", pid=10, muted=("a",)))
    if sys.platform != "win32":  # Windows has no POSIX modes: chmod only sets read-only
        assert path.stat().st_mode & 0o777 == 0o600
    assert read_runtime(path) == Runtime(port=1234, token="t", pid=10, muted=("a",))
    remove_runtime(path, pid=11)
    assert path.exists()
    remove_runtime(path, pid=10)
    assert read_runtime(path) is None
