# Contributing to alaud

Thanks for your interest! Bug reports, tests on Linux and Windows, and new language packs help the
most. Start with [ARCHITECTURE.md](ARCHITECTURE.md): it maps the modules, the two main flows and
the threads.

## Development setup
```sh
git clone https://github.com/Th0mYT/alaud && cd alaud
uv sync
uv run scripts/download_models.py --only kokoro-multi-lang-v1_0   # into ./models (not versioned); --list shows all
uv run alaud say "hello" --language en
```
From a clone, personal overrides go in `config.local.toml` (git-ignored); defaults and their
documentation are in `config.toml`.

## Checks
Every change must pass, as the CI does on macOS, Linux and Windows:
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

## Conventions
- Type hints everywhere; `mypy --strict`; small modules with one responsibility each.
- No fixed values in the code: settings go in `config.toml`, with a commented default.
- `src/alaud/speech/` is an independent speech core: it imports nothing else from `alaud` and knows
  nothing about Claude (enforced by `tests/test_speech_boundary.py`).
- Anything specific to one coding agent lives in `src/alaud/adapters/`.
- Anything that depends on the spoken language lives in `languages/<code>/`, not in the code.
- Cross-platform: no macOS-only library or command without a Windows and Linux alternative.
- Privacy: no audio or transcript may be written to disk, and no network call may carry audio.
- Commit messages: English, imperative mood (`Add …`, `Fix …`).

## Adding a language
Copy `languages/en/` to `languages/<code>/` and adapt:
- `language.toml`: espeak-ng voice, default voice model, the summary marker and instruction,
  spoken words for symbols and letters;
- `samples.txt`: sentences to check pronunciation (`uv run scripts/check_pronunciation.py --language <code> --speak`);
- `dictation.txt`: sentences to compare speech recognition models (`uv run scripts/compare_stt.py --language <code>`).

Add the voice model to `models.toml` (URL, size, SHA-256) and open a pull request with what you
listened to and checked.

## Reporting bugs
Open an issue with your OS and version, `alaud --version`, the command you ran and its output.
Never attach audio recordings or anything that contains private information.
