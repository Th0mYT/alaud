from __future__ import annotations

from pathlib import Path

import pytest

from alaud.speech.tts import Audio, TtsError, find_voice_files, read_symbols, read_wav, write_wav


def test_find_piper_files(tmp_path: Path) -> None:
    root = tmp_path / "vits-piper-it_IT-test"
    root.mkdir()
    (root / "it_IT-test.onnx").write_bytes(b"")
    (root / "tokens.txt").write_text("")
    files = find_voice_files(tmp_path)
    assert files.model.name == "it_IT-test.onnx"
    assert files.tokens.name == "tokens.txt"


def test_find_piper_files_incomplete(tmp_path: Path) -> None:
    (tmp_path / "model.onnx").write_bytes(b"")
    with pytest.raises(TtsError):
        find_voice_files(tmp_path)


def test_wav_roundtrip_clips_samples(tmp_path: Path) -> None:
    audio = Audio(samples=[0.0, 0.5, -0.5, 2.0, -2.0], sample_rate=8000)
    path = tmp_path / "out.wav"
    write_wav(audio, path)
    loaded = read_wav(path)
    assert loaded.sample_rate == 8000
    assert loaded.samples[1] == pytest.approx(0.5, abs=1e-4)
    assert loaded.samples[3] == pytest.approx(1.0)
    assert loaded.samples[4] == pytest.approx(-1.0)
    assert loaded.duration_s == pytest.approx(5 / 8000)


def test_read_symbols(tmp_path: Path) -> None:
    tokens = tmp_path / "tokens.txt"
    tokens.write_text("_ 0\n  3\na 14\nˈ 120\n", encoding="utf-8")
    assert read_symbols(tokens) == frozenset({"_", " ", "a", "ˈ"})
