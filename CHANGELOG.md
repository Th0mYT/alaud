# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [semantic versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-31
### Changed
- `[agents]` replaces `[[adapters]]` in the configuration: one switch per coding agent
  (`claude_code = true`, `codex = true`). If your own config file has an `[[adapters]]` list, replace it.
  Claude Code hooks already installed keep working.
- Push-to-talk is now **Ctrl + Option/Alt** held together (either side), no longer right Option alone,
  which also types symbols such as @ on some keyboards. `[hotkey] push_to_talk` accepts combinations
  joined by `+` (`ctrl+alt`, `ctrl_r+shift_r`…) as well as a single key.

### Added
- Codex (experimental): `alaud setup` and `alaud hooks install` offer the hooks to every agent they
  find; `--agent` picks one. In Codex, trust them with `/hooks`.
- README: how to use alaud with local models on Ollama and LM Studio.
- Menu switch to turn the push-to-talk shortcut on or off (`[hotkey] enabled`, saved in your config);
  "Start listening" in the menu works either way.

### Fixed
- Without a summary line, the numbers of numbered headings are no longer read aloud.

### Removed
- The optional Piper voices (*lessac*, *paola*, *riccardo*): the licenses of their datasets are unclear
  or research-only. Piper models are still supported for voices you add yourself. If one of them is
  your `[tts] voice`, choose another in Settings → Voice before running `alaud setup` again.

## [0.1.0] - 2026-11-30
First public release.

### Added
- Spoken summary of Claude Code replies through the `Stop` and `UserPromptSubmit` hooks, installed
  and removed with `alaud hooks install|uninstall` (diff and confirmation first).
- Tray icon (`alaud app`): voice on/off, stop speaking, recent summaries, per-project mute, language,
  voice and speed settings.
- Right Shift held with the push-to-talk key also pastes the text (Enter is never pressed).
- With several projects, each summary starts with the repository name.
- Push-to-talk dictation (right Option/Alt) and dictation from the menu, copied to the clipboard,
  with start and end tones.
- Local speech recognition (Whisper turbo, Silero VAD) and synthesis (Piper, Kokoro) through
  sherpa-onnx; English (default, Kokoro *heart*) and Italian (Kokoro *nicola*) language packs.
- `alaud say --voice` to try any voice; `alaud setup`, `alaud say`, `alaud listen`, `alaud serve`, `alaud config`.
- `alaud uninstall` undoes the setup, asking before each step.
- `alaud setup` does the whole installation; on macOS it also creates `Alaud.app`, a launcher with
  its own macOS permissions and the alaud icon.
- Tray menu in the voice's language (English, Italian), from the language packs.
- Logo; the tray icon shows a moving wave while models load or speech is transcribed.

### Changed
- Code organised for readers: `ARCHITECTURE.md` code map; dictation flow in its own tested
  module; clearer names; unused settings and the unimplemented debug mode removed.
- Renamed from `claude-voice-local` / `cvl` to `alaud`. User folders are moved on the first run
  and `alaud hooks install` replaces the old hooks.

[0.2.0]: https://github.com/Th0mYT/alaud/releases/tag/v0.2.0
[0.1.0]: https://github.com/Th0mYT/alaud/releases/tag/v0.1.0
