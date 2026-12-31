# Architecture

A map of the code for anyone who wants to read or change it. It describes what exists today;
planned work is listed at the end.

## The big picture

alaud has two jobs, both running entirely on your computer:

1. **Reply → speech.** The coding agent's hooks send a short summary of each reply to the alaud app,
   which reads it aloud.
2. **Speech → text.** You hold a key and speak; alaud transcribes it and copies the text to the
   clipboard (pasted too, if the paste key is held); you send it to the agent yourself.

```
        Claude Code or Codex                                  alaud app (alaud app / alaud serve)
  ┌──────────────────────────────────┐                ┌───────────────────────────────────────────┐
  │ UserPromptSubmit hook ─ prints   │                │ server.py   127.0.0.1, bearer token        │
  │   "end with a Voice summary line"│                │    │                                       │
  │ Stop hook ─ POST /v1/speak ──────┼───────────────▶│ service.py  queue · projects · mute · pause│
  └──────────────────────────────────┘  runtime.json  │    │                                       │
                                        (port, token) │ speech/     text → phonemes → audio        │
                                                      │                                            │
  you ── hold key ── microphone ─────────────────────▶│ dictation_controller.py → clipboard        │
                                                      └───────────────────────────────────────────┘
```

## Layers

From the bottom up; each layer only imports the ones below it.

| Layer | Modules | Knows about |
|---|---|---|
| Speech core | `speech/` | text, language packs, audio. Nothing about Claude, the server or the app's config (a test, `test_speech_boundary.py`, enforces it) |
| Glue | `speech_config.py` | turns `config.toml` into the core's `SpeechSettings`; decides which voice speaks |
| Services | `service.py`, `server.py`, `runtime.py`, `dictation.py`, `dictation_controller.py` | the running app: what is spoken, when, and what is heard |
| Front ends | `cli.py`, `tray.py` | commands and the tray menu |
| Adapters | `adapters/` | the only code that knows about coding agents (Claude Code, Codex) and their hooks |

## Modules

**Configuration and files**
- `config.py` — loads `config.toml` plus one override file into typed, validated dataclasses.
- `paths.py` — where things are: bundled resources vs. a source checkout, per-OS user folders.
- `settings.py` — quick settings from the tray (language, voice, speed), saved to the user's file.
- `models.py`, `progress.py` — the model manifest (`models.toml`), downloads with checksum.
- `setup.py`, `prompt.py` — `alaud setup`: checks, downloads, hooks; yes/no questions.
- `uninstall.py` — `alaud uninstall`: undoes the setup of this copy of alaud, asking first.
- `macos_app.py` — Alaud.app, the macOS launcher that `alaud setup` creates.

**Speech out** (`speech/`)
- `language.py` — language packs (`languages/<code>/language.toml`).
- `pronunciation.py` — normalizes text for speaking: symbols, acronyms, file names, versions.
- `english.py` — English words inside another language, via the CMU dictionary.
- `phonemes.py` — espeak-ng phonemes (IPA) for the voice's language.
- `tts.py` — sherpa-onnx voices (Piper and Kokoro) that take phonemes and return audio.
- `sentences.py` — splits text, also as it streams in, into sentences.
- `speaker.py` — speaks on a background thread; a new text interrupts the current one.
- `portaudio.py` — reopens the audio device list when the output device changed.
- `factory.py` — builds a speaker from `SpeechSettings`.
- `cues.py` (outside the core) — the short tones that mark the microphone opening and closing.

**Speech in**
- `audio.py` — microphone input, in memory only.
- `vad.py` — voice activity detection (Silero): cuts the stream into spoken segments.
- `stt.py` — speech recognition (Whisper turbo by default).
- `dictation.py` — microphone → VAD → STT on a thread; returns the text.
- `dictation_controller.py` — the app's dictation flow (below).
- `hotkey.py` — the push-to-talk key (pynput) and the macOS permission check.
- `clipboard.py` — copies text with the system's own command.
- `paste.py` — sends the paste shortcut to the active window (never Enter).

**Integration**
- `server.py` — the local HTTP endpoint `POST /v1/speak`.
- `runtime.py` — `runtime.json`: port, token, pid and muted projects of the running app.
- `service.py` — `VoiceService`: starts and stops voice, server and runtime file together; queue.
- `summary.py` — picks the text to speak from a reply: the summary line, or its plain start.
- `adapters/agent.py` — `Agent`: what alaud needs to know about a coding agent;
  `claude_code.py` and `codex.py` describe one each, `agents.py` lists them.
- `adapters/hooks.py` — what the two hooks run, the same for every agent; `install.py` adds and
  removes them in the agent's JSON file.

alaud never talks to a model: the agent does, whether the model is in the cloud or local. To add an
agent with compatible hooks: a module with its `Agent`, a line in `agents.py`, a key in `[agents]`
(`config.toml` and `AgentsConfig`).

**User interface**
- `cli.py` — the `alaud` command.
- `tray.py` — the tray icon and menu; `tray_state.py` — what it shows;
  `tray_icons.py` — the monochrome icons; `ui_text.py` — menu texts from the language pack;
  `logo.py` — the logo, drawn in code.

## Flow 1: a reply is read aloud

1. **Prompt.** The agent (here Claude Code) runs the `UserPromptSubmit` hook:
   `python -m alaud.adapters.claude_code prompt`. If the app is running (`runtime.json` exists
   and its pid is alive) and the project is not muted, it prints the language pack's
   `[summary] instruction`; the agent adds it to the context, so the model ends its reply with a
   line such as `Voice summary: …`. When the app is off nothing is printed: the agent behaves as
   if alaud did not exist.
2. **Stop.** At the end of the reply, the `Stop` hook (`… claude_code stop`) receives the reply
   on stdin. `summary.voice_summary` takes the summary line, or failing that the start of the
   reply as plain prose, and the hook POSTs it with the project name to
   `127.0.0.1:<port>/v1/speak`, with the token from `runtime.json`.
3. **Queue.** `server.py` checks the token and calls `VoiceService.submit`. Muted projects are
   dropped; the text joins the recent list and the queue. One queue thread speaks the texts in
   order, saying the project name first when more than one is active.
4. **Speech.** `Speaker.speak` → `Sentences` → `SpeechNormalizer` (symbols, names, versions) →
   phonemes (espeak-ng for the language, CMU for English words) → sherpa-onnx → PortAudio.

The hooks never disturb the agent: every failure exits with code 0 and prints nothing (Codex
always gets the empty JSON object it expects from a `Stop` hook), and the
request to the app times out after `[server] hook_timeout_ms`.

## Flow 2: push-to-talk to clipboard

1. The pynput listener sees the key go down and calls `DictationController.key_down`.
2. On the controller's single worker thread: load the listening models (once), pause the speech
   queue so the microphone does not hear the voice, play the start tone, start `Dictation`.
3. `Dictation` reads the microphone, cuts it with the VAD, and transcribes segments joined up to
   `[stt] max_chunk_s` for context.
4. Key up → `stop` on the same worker: transcribe the last words, stop tone, resume the queue,
   copy the text and, if the paste key was held too, send the paste shortcut to the active window
   (never Enter). Any other key pressed while holding cancels instead of copying.

The single worker keeps the steps in order: a key released while the models are still loading
stops the dictation right after it starts.

## Threads

| Thread | Does |
|---|---|
| main (UI) | pystray / AppKit event loop; UI changes from other threads go through `tray.on_ui_thread` |
| tray setup | starts the voice and preloads the listening models once the icon is shown |
| server + one per request | `POST /v1/speak` → `VoiceService.submit` |
| service queue | speaks queued texts; waits while dictation pauses it |
| speaker | synthesis and playback of the current text |
| dictation worker + dictation | the dictation steps; microphone reading and transcription |
| pynput listener | key events → controller |
| loading animation | cycles the loading icon while something loads |

`VoiceService`'s docstring lists which lock guards what.

## State on disk

- `config.toml` (defaults, shipped) and one override: `ALAUD_CONFIG`, else `config.local.toml`
  (source checkout), else the user's `config.toml`. `alaud config` prints which one is used.
- `runtime.json` (user state folder, mode 600): written when the app starts, removed when it
  stops. The hooks read it to find the app; a dead pid means the app is gone.
- Models in the user data folder (or `./models` in a source checkout).
- Nothing else: audio and transcripts stay in memory.

## Where to change what

| To… | Look at |
|---|---|
| add a language | `languages/<code>/` (see CONTRIBUTING.md) |
| add a voice or model | `models.toml` (URL, size, SHA-256; `speakers` for multi-voice models) |
| fix how something is pronounced | the language pack's `[words]`, `[symbols]`, `[letters]`; `speech/pronunciation.py` |
| change a menu text | `[ui]` in the language packs |
| add a coding agent | a module in `adapters/`, its line in `adapters/agents.py`, its key in `[agents]` |
| add a setting | `config.toml` (with a comment) and the dataclass in `config.py` |

## Planned, not built yet

- A review window (send / edit / cancel) and direct delivery to the active session.
- Cleanup of dictated text with a local LLM (Ollama).
- Standalone apps (no Python install needed).
