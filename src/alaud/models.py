"""Model manifest parsing, verified download and safe extraction."""

from __future__ import annotations

import hashlib
import shutil
import tarfile
import tempfile
import tomllib
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

ARCHIVE_TYPES = frozenset({"none", "tar.bz2"})
PURPOSES = frozenset({"vad", "stt", "tts"})
URL_SCHEMES = frozenset({"https", "file"})
CHUNK_SIZE = 1 << 18
DOWNLOAD_TIMEOUT_S = 60.0
MARKER_FILE = ".sha256"


class ModelError(RuntimeError):
    """Raised when the manifest is invalid or a download cannot be verified."""


@dataclass(frozen=True)
class ModelSpec:
    name: str
    purpose: str
    url: str
    archive: str
    size_bytes: int
    sha256: str
    language: str = ""
    #: multi-voice models: language → voice name → speaker id in the model
    speakers: dict[str, dict[str, int]] = field(default_factory=dict)


@dataclass(frozen=True)
class DownloadResult:
    path: Path
    sha256: str
    skipped: bool


def load_manifest(path: Path) -> list[ModelSpec]:
    """Parse and validate the `[[model]]` entries of the manifest."""
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (FileNotFoundError, tomllib.TOMLDecodeError) as exc:
        raise ModelError(f"cannot read manifest {path}: {exc}") from exc
    entries = data.get("model", [])
    if not isinstance(entries, list):
        raise ModelError(f"{path}: 'model' must be an array of tables")
    specs: list[ModelSpec] = []
    for entry in entries:
        try:
            spec = ModelSpec(**entry)
        except TypeError as exc:
            raise ModelError(f"{path}: invalid model entry {entry!r}: {exc}") from exc
        _validate_spec(spec)
        specs.append(spec)
    names = [spec.name for spec in specs]
    duplicates = {name for name in names if names.count(name) > 1}
    if duplicates:
        raise ModelError(f"{path}: duplicate model names {sorted(duplicates)}")
    return specs


def _validate_spec(spec: ModelSpec) -> None:
    if not spec.name or "/" in spec.name or spec.name.startswith("."):
        raise ModelError(f"invalid model name {spec.name!r}")
    if spec.purpose not in PURPOSES:
        raise ModelError(f"{spec.name}: purpose must be one of {sorted(PURPOSES)}")
    if spec.archive not in ARCHIVE_TYPES:
        raise ModelError(f"{spec.name}: archive must be one of {sorted(ARCHIVE_TYPES)}")
    if urlsplit(spec.url).scheme not in URL_SCHEMES:
        raise ModelError(f"{spec.name}: url scheme must be one of {sorted(URL_SCHEMES)}")
    if spec.sha256 and len(spec.sha256) != 64:
        raise ModelError(f"{spec.name}: sha256 must be 64 hex characters")
    for language, voices in spec.speakers.items():
        if not isinstance(voices, dict) or not all(
            isinstance(name, str) and isinstance(sid, int) for name, sid in voices.items()
        ):
            raise ModelError(f"{spec.name}: speakers.{language} must map voice names to ids")


class Progress(Protocol):
    """Receives download and extraction events; implemented by the user interface."""

    def update(self, done: int, total: int | None) -> None:
        """Called after each chunk with bytes received and the expected size, if known."""

    def extracting(self) -> None:
        """Called once the download is verified and extraction starts."""


def download(
    spec: ModelSpec,
    models_dir: Path,
    force: bool = False,
    progress: Progress | None = None,
) -> DownloadResult:
    """Download, verify and install one model into `models_dir/<name>/`.

    Skips models already installed with a matching checksum unless `force` is set.
    Nothing is left in `models_dir` when verification or extraction fails.
    """
    target = models_dir / spec.name
    marker = target / MARKER_FILE
    if target.exists() and marker.exists() and not force:
        installed = marker.read_text().strip()
        if not spec.sha256 or installed == spec.sha256:
            return DownloadResult(path=target, sha256=installed, skipped=True)

    models_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=models_dir, prefix=f".{spec.name}-") as tmp:
        staging = Path(tmp)
        part = staging / "download.part"
        digest = _fetch(spec.url, part, spec.size_bytes or None, progress)
        if spec.sha256 and digest != spec.sha256:
            raise ModelError(
                f"{spec.name}: checksum mismatch (expected {spec.sha256}, got {digest})"
            )
        content = staging / "content"
        content.mkdir()
        if spec.archive == "tar.bz2":
            if progress is not None:
                progress.extracting()
            _extract_tar(part, content)
        else:
            part.rename(content / Path(urlsplit(spec.url).path).name)
        (content / MARKER_FILE).write_text(digest + "\n")
        if target.exists():
            shutil.rmtree(target)
        content.rename(target)
    return DownloadResult(path=target, sha256=digest, skipped=False)


def _fetch(
    url: str, destination: Path, expected_size: int | None, progress: Progress | None
) -> str:
    digest = hashlib.sha256()
    done = 0
    try:
        with (
            urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_S) as response,
            destination.open("wb") as out,
        ):
            total = _content_length(response.headers.get("Content-Length")) or expected_size
            if progress is not None:
                progress.update(done, total)
            while chunk := response.read(CHUNK_SIZE):
                digest.update(chunk)
                out.write(chunk)
                done += len(chunk)
                if progress is not None:
                    progress.update(done, total)
    except OSError as exc:
        raise ModelError(f"download failed for {url}: {exc}") from exc
    return digest.hexdigest()


def _content_length(header: str | None) -> int | None:
    if header is None or not header.isdigit():
        return None
    return int(header) or None


def _extract_tar(archive: Path, destination: Path) -> None:
    try:
        with tarfile.open(archive, mode="r:bz2") as tar:
            tar.extractall(destination, filter="data")
    except (tarfile.TarError, OSError) as exc:
        raise ModelError(f"cannot extract {archive.name}: {exc}") from exc
