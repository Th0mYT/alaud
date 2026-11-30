from __future__ import annotations

from pathlib import Path

import pytest

from alaud.stt import SttError, find_stt_files, word_errors, words


def touch(root: Path, *names: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name in names:
        (root / name).write_bytes(b"")


def test_finds_transducer_preferring_int8(tmp_path: Path) -> None:
    touch(
        tmp_path / "parakeet",
        "encoder.int8.onnx",
        "encoder.onnx",
        "decoder.int8.onnx",
        "joiner.int8.onnx",
        "tokens.txt",
    )
    files = find_stt_files(tmp_path)
    assert files.kind == "transducer"
    assert files.encoder.name == "encoder.int8.onnx"
    assert files.joiner is not None and files.joiner.name == "joiner.int8.onnx"


def test_finds_whisper(tmp_path: Path) -> None:
    touch(tmp_path, "turbo-encoder.onnx", "turbo-decoder.onnx", "turbo-tokens.txt")
    files = find_stt_files(tmp_path)
    assert files.kind == "whisper"
    assert files.tokens.name == "turbo-tokens.txt"


def test_incomplete_model_is_an_error(tmp_path: Path) -> None:
    touch(tmp_path, "encoder.onnx", "tokens.txt")
    with pytest.raises(SttError):
        find_stt_files(tmp_path)


def test_words_ignore_case_and_punctuation() -> None:
    expected = ["apri", "config", "toml", "poi", "l'endpoint"]
    assert words("Apri config.toml, poi l'endpoint!") == expected


@pytest.mark.parametrize(
    ("hypothesis", "errors"),
    [
        ("Fai il commit delle modifiche.", 0),
        ("fai il comit delle modifiche", 1),
        ("fai commit delle modifiche", 1),
        ("fai il commit delle tue modifiche", 1),
        ("", 5),
    ],
)
def test_word_errors(hypothesis: str, errors: int) -> None:
    assert word_errors("Fai il commit delle modifiche.", hypothesis) == (errors, 5)
