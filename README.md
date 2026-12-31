<p align="center"><img src="docs/media/logo.png" alt="" width="128"></p>

# alaud

[![ci](https://github.com/Th0mYT/alaud/actions/workflows/ci.yml/badge.svg)](https://github.com/Th0mYT/alaud/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)

**Hear what your coding agent did, in a sentence.** Dictate what's next, and read it before you send
it. Works with [Claude Code](https://docs.claude.com/en/docs/claude-code) and
[Codex](https://learn.chatgpt.com/docs/hooks), on cloud or local models. Speech recognition and
synthesis run entirely on your computer: the audio never leaves it.

<!-- demo: docs/media/demo.gif (30 s: dictate with the hotkey, review, Enter, summary read aloud) -->

## Why
- **Look away while the agent works.** You hear a one- or two-sentence summary of each reply, written
  by the model itself, instead of the whole reply read out. The full reply stays on screen.
- **Nothing is sent unread.** Hold a key and talk: the text goes to the clipboard, or into the
  prompt. alaud never presses Enter; you do.
- **Private.** Speech-to-text (Whisper via sherpa-onnx) and text-to-speech (Kokoro) run
  locally. No cloud speech service, no audio or transcripts written to disk. The text you send
  goes to the model your agent uses, as when you type.
- **Your agent stays unchanged.** alaud plugs in through two
  [hooks](https://docs.claude.com/en/docs/claude-code/hooks) that it installs and removes for you,
  always showing the diff of the settings file first. When alaud is off, the hooks exit
  silently and the agent behaves exactly as before.

## How it works
```
 you ──hold key──▶ microphone ─▶ VAD + Whisper (local) ─▶ clipboard ─▶ agent's prompt (you send it)
                                                                          │
 speaker ◀────────── Kokoro (local) ◀── alaud app (127.0.0.1 + token) ◀── Stop hook (summary line)
```
- While the voice is on, the `UserPromptSubmit` hook asks the model to end each reply with a short
  `Voice summary:` line; the `Stop` hook sends that line to the tray app, which reads it aloud.
- Several sessions at once, of one agent or both: summaries queue up, each one starts with the repository
  name, and each project can be muted from the menu.
- Dictation lands in the clipboard, or is pasted into the prompt if you hold the paste key too.
  alaud never presses Enter: you read the text and send it yourself.

## Works with
alaud talks to the agent; which model answers is up to the agent. Nothing to configure in alaud.

| You want | Run | Status |
|---|---|---|
| Claude | `claude` | used daily |
| A local model on Ollama | `ollama launch claude` ([guide](https://docs.ollama.com/integrations/claude-code)) | tried with an 8B model |
| A local model on LM Studio | `claude` with the variables below ([guide](https://lmstudio.ai/docs/integrations/claude-code)) | tried with gpt-oss-20b, which skipped the summary line |
| OpenAI | `codex` | experimental: hooks tested, not yet in a real session |
| Codex on a local model | `codex --oss` ([Ollama](https://docs.ollama.com/integrations/codex), [LM Studio](https://lmstudio.ai/docs/integrations/codex)) | experimental |

```sh
# Claude Code on LM Studio (start its server first: lms server start)
ANTHROPIC_BASE_URL=http://localhost:1234 ANTHROPIC_AUTH_TOKEN=lmstudio claude --model openai/gpt-oss-20b
```

With a local model, both the voice and the model's answers are computed on your machine. Pick one
that supports tools, with a context of 32k tokens or more (Ollama suggests 64k). If a model forgets the
summary line, alaud reads the start of the reply instead.

To leave an agent out, set it to `false` in your [configuration](#configuration):

```toml
[agents]
codex = false
```

## Install
Requires [uv](https://docs.astral.sh/uv/). On Linux also PortAudio and AppIndicator support
(Debian/Ubuntu: `sudo apt install libportaudio2 gir1.2-ayatanaappindicator3-0.1`).

```sh
uv tool install git+https://github.com/Th0mYT/alaud
alaud setup
```

`alaud setup` guides you, and asks before each step: it checks the system, downloads the voice
(~350 MB) and, if you want, dictation (~600 MB more), adds the hooks to the agents it finds (showing
the diff first) and, on macOS, creates `~/Applications/Alaud.app`. Languages:
English (default) and Italian (`alaud setup --language it`).

**Codex only:** then type `/hooks` in Codex and trust the two alaud hooks; until then it skips them.

**Start it:** open **Alaud** on macOS, run `alaud app` elsewhere. On macOS allow the microphone, and
add Alaud in System Settings → Privacy & Security → Accessibility and → Input Monitoring for the
push-to-talk shortcut. Creating Alaud.app takes a few seconds and needs the Xcode command line tools
(`xcode-select --install`); without them, `alaud app` in a terminal works too.

## Use
| | |
|---|---|
| Tray icon | voice on/off, stop speaking, start/stop dictation, push-to-talk on/off, recent summaries, per-project mute, settings |
| Push-to-talk | hold **Ctrl + Option/Alt**, speak, release: the text is copied to the clipboard (`[hotkey] push_to_talk`); switch it on or off from the menu (`[hotkey] enabled`) |
| Push-to-talk + paste | hold **right Shift** too, in the terminal: the text is also pasted into the prompt, without pressing Enter (`[hotkey] paste`) |
| `alaud say "text"` | speak a text; `command \| alaud say -` reads stdin as it arrives |
| `alaud listen` | print what you say, phrase by phrase |
| `alaud config` | show the effective configuration |
| `alaud hooks install \| uninstall` | add or remove the hooks of the agents found (diff + confirmation); `--agent codex` for one only |

## Voices
The default voices are Kokoro *heart* (English) and *nicola* (Italian), both in one model that
`alaud setup` downloads once.

**Change voice:** tray icon → Settings → Voice. It lists the downloaded voices of the current
language. To hear one first: `alaud say "Hello there" --voice kokoro-multi-lang-v1_0:af_bella`.

| Language | Voices (installed by `alaud setup`) |
|---|---|
| English | `kokoro-multi-lang-v1_0:` + `af_heart`, `af_bella`, `am_michael`, `bm_george` |
| Italian | `kokoro-multi-lang-v1_0:` + `im_nicola`, `if_sara` |

The choice is saved in your `config.toml` (see [Configuration](#configuration)), where you can also
write it by hand; restart alaud afterwards. The voice must belong to the configured language:

```toml
[language]
code = "en"

[tts]
voice = "kokoro-multi-lang-v1_0:af_bella"   # "" = the language's default voice
```

**Add a voice that is not listed:** it goes in `models.toml`, in a clone of this repository.
- *Another Kokoro voice* is already in the downloaded model: add its name and id to `speakers`, under
  the language it speaks. For example, English *emma* is id 21:
  `en = { af_heart = 3, …, bf_emma = 21 }`.
- *A Piper voice* (lighter): fill in the template in `models.toml` with the name, language, URL, size
  and SHA-256 (from the [sherpa-onnx voices](https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models)),
  and set it as `[tts] voice`. Check the license of the voice and of its dataset first: alaud lists
  none because several have unclear or research-only terms.

Then install your clone with `uv tool install --force --reinstall .`, run `alaud setup` if the voice
needs a download, restart alaud and choose the voice.

## Platforms
| | Status |
|---|---|
| macOS (Apple Silicon) | developed and used daily |
| Linux | experimental: CI only, reports welcome |
| Windows | experimental: CI only, reports welcome |

## Privacy and security
- The local server listens on `127.0.0.1` only and requires a random token, stored in a file only
  your user can read and removed when the app quits.
- Audio and transcripts are processed in memory and never saved to disk.
- Models are downloaded from the official [sherpa-onnx releases](https://github.com/k2-fsa/sherpa-onnx/releases)
  and checked against a SHA-256 in `models.toml`.

## Configuration
Defaults are in [`config.toml`](config.toml), each one commented. Your own file overrides them key
by key:

| | macOS | Windows | Linux |
|---|---|---|---|
| config (`config.toml`) | `~/Library/Application Support/alaud` | `%APPDATA%\alaud` | `~/.config/alaud` |
| models | same folder, `models/` | `%LOCALAPPDATA%\alaud\models` | `~/.local/share/alaud/models` |

From a clone the models are in `models/`, and `config.local.toml`, if present, is used instead of the
config file above.

## Upgrade
`uv tool upgrade alaud`, then quit alaud from its icon and open it again: until then the old version
keeps running.

## Uninstall
Quit alaud, then:

```sh
alaud uninstall            # hooks, Alaud.app, models and settings: asks before each step
uv tool uninstall alaud
```

Run `alaud uninstall` first: without alaud, the hooks left in the agents' settings would fail.

## Roadmap
- More agents with hooks.
- A review window (send / edit / cancel) and direct delivery to the active session.
- Standalone apps for macOS, Windows and Linux.

## Contributing
Bug reports, tests on Linux and Windows, and new language packs are especially welcome: see
[CONTRIBUTING.md](CONTRIBUTING.md). [ARCHITECTURE.md](ARCHITECTURE.md) maps the code and its two
main flows.

## License
[MIT](LICENSE). Dependencies and voice models keep their own licenses: see
[THIRD_PARTY.md](THIRD_PARTY.md).

alaud is an independent project, not affiliated with or endorsed by Anthropic or OpenAI. Product
names belong to their owners.
