"""Load and validate the configuration.

Defaults live in one file, `config.toml` (at the project root in a source checkout, in
`alaud/_data/` in an installed package). One override file changes them key by key: the file
named by `ALAUD_CONFIG`, else `config.local.toml` (source checkout only), else the user's
`config.toml` (see `alaud.paths`). Every key is typed and validated; unknown keys are errors.
"""

from __future__ import annotations

import dataclasses
import ipaddress
import os
import re
import tomllib
import typing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from alaud import paths
from alaud.adapters import ADAPTER_TYPES

DEFAULT_CONFIG_PATH = paths.resources_dir() / paths.CONFIG_FILE
LOCAL_CONFIG_PATH = paths.SOURCE_ROOT / "config.local.toml"  # source checkout only
CONFIG_ENV_VAR = "ALAUD_CONFIG"

TTS_ENGINES = frozenset({"sherpa", "say"})
PROVIDERS = frozenset({"cpu", "coreml"})
MAX_WHISPER_CHUNK_S = 30.0  # Whisper reads at most 30 s of audio at a time
LANGUAGE_CODE = re.compile(r"[a-z]{2,3}(?:[-_][A-Za-z0-9]+)*")


class ConfigError(ValueError):
    """Raised when the configuration is missing, malformed or unsafe."""


@dataclass(frozen=True)
class LanguageConfig:
    code: str


@dataclass(frozen=True)
class AudioConfig:
    sample_rate: int
    input_device: str
    output_device: str


@dataclass(frozen=True)
class VadConfig:
    model: str
    threshold: float
    min_silence_ms: int


@dataclass(frozen=True)
class SttConfig:
    model: str
    num_threads: int
    provider: str
    preload: bool
    max_chunk_s: float


@dataclass(frozen=True)
class TtsConfig:
    engine: str
    voice: str
    speed: float
    fallback_say_voice: str
    num_threads: int
    provider: str
    block_ms: int


@dataclass(frozen=True)
class SummaryConfig:
    max_chars: int
    history: int


@dataclass(frozen=True)
class ServerConfig:
    host: str
    port: int
    hook_timeout_ms: int


@dataclass(frozen=True)
class HotkeyConfig:
    push_to_talk: str
    enabled: bool
    paste: str
    sounds: bool


@dataclass(frozen=True)
class PathsConfig:
    models_dir: str
    models_manifest: str
    languages: str
    runtime_file: str


@dataclass(frozen=True)
class AdapterConfig:
    """One `[[adapters]]` entry: an LLM the app gives a voice to."""

    type: str
    name: str
    enabled: bool
    summary: bool
    # keys specific to the adapter type, checked by the adapter itself
    options: dict[str, Any] = dataclasses.field(default_factory=dict)


@dataclass(frozen=True)
class Config:
    language: LanguageConfig
    audio: AudioConfig
    vad: VadConfig
    stt: SttConfig
    tts: TtsConfig
    summary: SummaryConfig
    server: ServerConfig
    hotkey: HotkeyConfig
    paths: PathsConfig
    adapters: list[AdapterConfig]

    def adapter(self, type_: str) -> AdapterConfig | None:
        """The first enabled adapter of `type_`, if any."""
        return next((a for a in self.adapters if a.type == type_ and a.enabled), None)


def resolve_path(value: str, root: Path | None = None) -> Path:
    """Expand `~` and make relative paths relative to `root` (default: the project root in a
    source checkout, the user config folder in an installed package)."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else (root or paths.base_dir()) / path


def user_config_path() -> Path:
    """The user's own `config.toml` (overrides the defaults, key by key)."""
    return paths.user_config_dir() / paths.CONFIG_FILE


def _default_paths(config: Config) -> Config:
    """Fill the empty `[paths]` keys with this system's defaults (see `alaud.paths`)."""
    defaults = {
        "models_dir": paths.default_models_dir(),
        "models_manifest": paths.resources_dir() / "models.toml",
        "languages": paths.resources_dir() / "languages",
        "runtime_file": paths.user_state_dir() / "runtime.json",
    }
    filled = {
        name: str(default) for name, default in defaults.items() if not getattr(config.paths, name)
    }
    config = dataclasses.replace(config, paths=dataclasses.replace(config.paths, **filled))
    return config


def load_config(base: Path | None = None, override: Path | None = None) -> Config:
    """Read the defaults, apply the override file if any, validate and return the config."""
    data = _read_toml(base or DEFAULT_CONFIG_PATH)
    override_path = override or config_override_path()
    if override_path is not None:
        _merge(data, _read_toml(override_path), source=override_path)
    config: Config = _default_paths(_build(Config, data, ""))
    _validate(config)
    return config


def config_override_path() -> Path | None:
    """`ALAUD_CONFIG`, else `config.local.toml` (source checkout), else the user's config file."""
    env_value = os.environ.get(CONFIG_ENV_VAR)
    if env_value:
        return Path(env_value).expanduser()
    for candidate in (LOCAL_CONFIG_PATH, user_config_path()):
        if candidate.exists() and (candidate != LOCAL_CONFIG_PATH or not paths.installed()):
            return candidate
    return None


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML in {path}: {exc}") from exc


def _merge(base: dict[str, Any], override: dict[str, Any], source: Path) -> None:
    for section, values in override.items():
        if section not in base:
            raise ConfigError(f"{source}: unknown section [{section}]")
        if isinstance(base[section], list):  # [[array of tables]]: replaced as a whole
            if not isinstance(values, list):
                raise ConfigError(f"{source}: [[{section}]] must be an array of tables")
            base[section] = values
            continue
        if not isinstance(values, dict):
            raise ConfigError(f"{source}: [{section}] must be a table")
        for key, value in values.items():
            if key not in base[section]:
                raise ConfigError(f"{source}: unknown key {section}.{key}")
            base[section][key] = value


def _build(cls: type[Any], data: Any, prefix: str) -> Any:
    if not isinstance(data, dict):
        raise ConfigError(f"{prefix or 'config'} must be a table")
    hints = typing.get_type_hints(cls)
    fields = {f.name for f in dataclasses.fields(cls)}
    required = {
        f.name
        for f in dataclasses.fields(cls)
        if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING
    }
    unknown = set(data) - fields
    if unknown:
        raise ConfigError(f"unknown keys in {prefix or 'config'}: {sorted(unknown)}")
    missing = required - set(data)
    if missing:
        raise ConfigError(f"missing keys in {prefix or 'config'}: {sorted(missing)}")
    values: dict[str, Any] = {}
    for name in fields & set(data):
        key = f"{prefix}.{name}" if prefix else name
        hint = hints[name]
        item = typing.get_args(hint)[0] if typing.get_origin(hint) is list else None
        if isinstance(hint, type) and dataclasses.is_dataclass(hint):
            values[name] = _build(hint, data[name], key)
        elif isinstance(item, type) and dataclasses.is_dataclass(item):
            if not isinstance(data[name], list):
                raise ConfigError(f"{key}: expected an array of tables")
            entries = enumerate(data[name])
            values[name] = [_build(item, entry, f"{key}[{i}]") for i, entry in entries]
        else:
            values[name] = _check_type(hint, data[name], key)
    return cls(**values)


def _check_type(hint: Any, value: Any, key: str) -> Any:
    if hint is float and isinstance(value, int) and not isinstance(value, bool):
        return float(value)
    if hint is int and isinstance(value, bool):
        raise ConfigError(f"{key}: expected int, got bool")
    if typing.get_origin(hint) is dict:
        if not isinstance(value, dict):
            raise ConfigError(f"{key}: expected a table")
        return dict(value)
    if typing.get_origin(hint) is list:
        (item_type,) = typing.get_args(hint)
        if not isinstance(value, list) or not all(isinstance(v, item_type) for v in value):
            raise ConfigError(f"{key}: expected list of {item_type.__name__}")
        return list(value)
    if not isinstance(value, hint):
        raise ConfigError(f"{key}: expected {hint.__name__}, got {type(value).__name__}")
    return value


def _is_loopback(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _validate(config: Config) -> None:
    if not LANGUAGE_CODE.fullmatch(config.language.code):
        raise ConfigError(f"language.code must be a folder name, got {config.language.code!r}")
    if not _is_loopback(config.server.host):
        raise ConfigError(f"server.host must be a loopback IP address, got {config.server.host!r}")
    names = [adapter.name for adapter in config.adapters]
    for adapter in config.adapters:
        if adapter.type not in ADAPTER_TYPES:
            known = ", ".join(sorted(ADAPTER_TYPES))
            raise ConfigError(f"adapters: unknown type {adapter.type!r} (known: {known})")
        if not adapter.name or names.count(adapter.name) > 1:
            raise ConfigError(f"adapters: names must be non-empty and unique, {adapter.name!r}")
    if not 0 <= config.server.port <= 65535:
        raise ConfigError(f"server.port out of range: {config.server.port}")
    if config.tts.engine not in TTS_ENGINES:
        raise ConfigError(f"tts.engine must be one of {sorted(TTS_ENGINES)}")
    if config.tts.provider not in PROVIDERS:
        raise ConfigError(f"tts.provider must be one of {sorted(PROVIDERS)}")
    if config.tts.block_ms <= 0:
        raise ConfigError("tts.block_ms must be positive")
    if config.tts.num_threads <= 0:
        raise ConfigError("tts.num_threads must be positive")
    if config.stt.provider not in PROVIDERS:
        raise ConfigError(f"stt.provider must be one of {sorted(PROVIDERS)}")
    if config.stt.num_threads <= 0:
        raise ConfigError("stt.num_threads must be positive")
    if not 0 <= config.stt.max_chunk_s <= MAX_WHISPER_CHUNK_S:
        raise ConfigError(f"stt.max_chunk_s must be between 0 and {MAX_WHISPER_CHUNK_S}")
    if config.server.hook_timeout_ms <= 0:
        raise ConfigError("server.hook_timeout_ms must be positive")
