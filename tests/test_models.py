from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path

import pytest

from alaud.models import MARKER_FILE, ModelError, ModelSpec, download, load_manifest
from alaud.paths import SOURCE_ROOT as PROJECT_ROOT


def spec_for(source: Path, archive: str = "none", sha256: str = "") -> ModelSpec:
    return ModelSpec(
        name="test-model",
        purpose="tts",
        url=source.as_uri(),
        archive=archive,
        size_bytes=0,
        sha256=sha256,
    )


def make_tar(path: Path, members: dict[str, bytes]) -> Path:
    with tarfile.open(path, mode="w:bz2") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def test_project_manifest_is_valid() -> None:
    specs = load_manifest(PROJECT_ROOT / "models.toml")
    assert {spec.purpose for spec in specs} >= {"vad", "tts"}


def test_manifest_rejects_duplicates(tmp_path: Path) -> None:
    entry = (
        '[[model]]\nname = "a"\npurpose = "vad"\nurl = "https://x/a"\n'
        'archive = "none"\nsize_bytes = 0\nsha256 = ""\n'
    )
    manifest = tmp_path / "models.toml"
    manifest.write_text(entry * 2)
    with pytest.raises(ModelError, match="duplicate"):
        load_manifest(manifest)


def test_manifest_rejects_plain_http(tmp_path: Path) -> None:
    manifest = tmp_path / "models.toml"
    manifest.write_text(
        '[[model]]\nname = "a"\npurpose = "vad"\nurl = "http://x/a"\n'
        'archive = "none"\nsize_bytes = 0\nsha256 = ""\n'
    )
    with pytest.raises(ModelError, match="scheme"):
        load_manifest(manifest)


def test_download_single_file_and_skip(tmp_path: Path) -> None:
    source = tmp_path / "model.onnx"
    source.write_bytes(b"weights")
    digest = hashlib.sha256(b"weights").hexdigest()
    models = tmp_path / "models"

    result = download(spec_for(source, sha256=digest), models)
    assert not result.skipped
    assert (models / "test-model" / "model.onnx").read_bytes() == b"weights"
    assert (models / "test-model" / MARKER_FILE).read_text().strip() == digest

    again = download(spec_for(source, sha256=digest), models)
    assert again.skipped


def test_checksum_mismatch_leaves_nothing(tmp_path: Path) -> None:
    source = tmp_path / "model.onnx"
    source.write_bytes(b"tampered")
    models = tmp_path / "models"
    with pytest.raises(ModelError, match="checksum"):
        download(spec_for(source, sha256="0" * 64), models)
    assert list(models.iterdir()) == []


def test_download_extracts_archive(tmp_path: Path) -> None:
    archive = make_tar(
        tmp_path / "voice.tar.bz2", {"voice/model.onnx": b"x", "voice/tokens.txt": b"y"}
    )
    models = tmp_path / "models"
    result = download(spec_for(archive, archive="tar.bz2"), models)
    assert (result.path / "voice" / "model.onnx").read_bytes() == b"x"
    assert not (models / "voice.tar.bz2").exists()


def test_archive_path_traversal_rejected(tmp_path: Path) -> None:
    archive = make_tar(tmp_path / "evil.tar.bz2", {"../escape.txt": b"boom"})
    models = tmp_path / "models"
    with pytest.raises(ModelError, match="extract"):
        download(spec_for(archive, archive="tar.bz2"), models)
    assert not (tmp_path / "escape.txt").exists()
    assert list(models.iterdir()) == []


class RecordingProgress:
    def __init__(self) -> None:
        self.updates: list[tuple[int, int | None]] = []
        self.extracted = False

    def update(self, done: int, total: int | None) -> None:
        self.updates.append((done, total))

    def extracting(self) -> None:
        self.extracted = True


def test_progress_reports_bytes_and_total(tmp_path: Path) -> None:
    payload = b"z" * 600_000
    source = tmp_path / "big.onnx"
    source.write_bytes(payload)
    progress = RecordingProgress()
    download(spec_for(source), tmp_path / "models", progress=progress)
    assert progress.updates[0] == (0, len(payload))
    assert progress.updates[-1] == (len(payload), len(payload))
    assert [done for done, _ in progress.updates] == sorted(done for done, _ in progress.updates)
    assert not progress.extracted


def test_progress_signals_extraction(tmp_path: Path) -> None:
    archive = make_tar(tmp_path / "voice.tar.bz2", {"voice/model.onnx": b"x"})
    progress = RecordingProgress()
    download(spec_for(archive, archive="tar.bz2"), tmp_path / "models", progress=progress)
    assert progress.extracted
