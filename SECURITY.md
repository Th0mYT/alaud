# Security policy

alaud runs a local HTTP server bound to `127.0.0.1`, protected by a random token, and installs
hooks in the agents' settings (`~/.claude/settings.json`, `~/.codex/hooks.json`). If you find a way to reach the server from another machine or
user, to bypass the token, to make audio or transcripts leave the computer, or to make the hooks
run something unexpected, please report it privately.

**How to report:** use GitHub's [private vulnerability reporting](https://github.com/Th0mYT/alaud/security/advisories/new).
Please do not open a public issue for security problems.

Only the latest release is supported.
