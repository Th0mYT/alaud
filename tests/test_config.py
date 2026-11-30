from __future__ import annotations

from pathlib import Path

import pytest

from alaud.config import ConfigError, load_config, resolve_path


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults_load(tmp_path: Path) -> None:
    empty = write(tmp_path / "empty.toml", "")
    config = load_config(override=empty)
    assert config.server.host == "127.0.0.1"
    assert config.language.code == "en"


def test_override_replaces_single_keys(tmp_path: Path) -> None:
    override = write(tmp_path / "local.toml", "[tts]\nspeed = 1\n[server]\nport = 8765\n")
    config = load_config(override=override)
    assert config.tts.speed == 1.0
    assert isinstance(config.tts.speed, float)
    assert config.server.port == 8765
    assert config.tts.engine == "sherpa"


def test_env_var_selects_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    override = write(tmp_path / "env.toml", "[stt]\nnum_threads = 2\n")
    monkeypatch.setenv("ALAUD_CONFIG", str(override))
    assert load_config().stt.num_threads == 2


@pytest.mark.parametrize(
    "text",
    [
        "[nope]\nx = 1\n",
        "[server]\nnope = 1\n",
        '[server]\nport = "80"\n',
        "[hotkey]\nsounds = 1\n",
        "[server]\nport = true\n",
        "[language]\ncode = 1\n",
        "[stt]\nmax_chunk_s = 31\n",
        "[stt]\nmax_chunk_s = -1\n",
        '[stt]\npreload = "yes"\n',
    ],
)
def test_invalid_override_rejected(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        load_config(override=write(tmp_path / "bad.toml", text))


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.10", "localhost", "example.com"])
def test_non_loopback_server_rejected(tmp_path: Path, host: str) -> None:
    override = write(tmp_path / "host.toml", f'[server]\nhost = "{host}"\n')
    with pytest.raises(ConfigError, match="loopback"):
        load_config(override=override)


def test_missing_override_file_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(override=tmp_path / "missing.toml")


def test_resolve_path(tmp_path: Path) -> None:
    assert resolve_path("models", root=tmp_path) == tmp_path / "models"
    absolute = tmp_path / "abs" / "x"  # absolute on every system (a drive letter on Windows)
    assert resolve_path(str(absolute), root=Path("elsewhere")) == absolute
    assert resolve_path("~/x", root=tmp_path) == Path.home() / "x"


@pytest.mark.parametrize("code", ["../it", "it/x", "", "IT"])
def test_invalid_language_code_rejected(tmp_path: Path, code: str) -> None:
    override = write(tmp_path / "lang.toml", f'[language]\ncode = "{code}"\n')
    with pytest.raises(ConfigError, match="language.code"):
        load_config(override=override)


def test_default_adapter_is_claude_code(tmp_path: Path) -> None:
    config = load_config(override=write(tmp_path / "empty.toml", ""))
    adapter = config.adapter("claude_code")
    assert adapter is not None and adapter.summary and adapter.options == {}


def test_override_replaces_the_adapter_list(tmp_path: Path) -> None:
    text = '[[adapters]]\ntype = "claude_code"\nname = "CC"\nenabled = false\nsummary = true\n'
    config = load_config(override=write(tmp_path / "local.toml", text))
    assert [a.name for a in config.adapters] == ["CC"]
    assert config.adapter("claude_code") is None


@pytest.mark.parametrize(
    "text",
    [
        '[[adapters]]\ntype = "nope"\nname = "x"\nenabled = true\nsummary = true\n',
        '[[adapters]]\ntype = "claude_code"\nname = "x"\nenabled = true\n',
        '[adapters]\ntype = "claude_code"\n',
    ],
)
def test_bad_adapters_are_rejected(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        load_config(override=write(tmp_path / "local.toml", text))
