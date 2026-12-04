# Changelog

All notable changes to claude-code-mini. Versions follow [Semantic Versioning](https://semver.org/); each version is a
[GitHub release](https://github.com/imransetiadi/claude-code-mini/releases) with `claude-code-mini.py` and both
installers attached. `claude-code-mini --update` always takes the newest `main`, so fixes reach you between releases
too; `claude-code-mini --version` shows the release number and the exact file (`1.0.0 (abc1234)`).

To release: bump `VERSION` in `src/00_bootstrap.py`, add a section here, run `python tools/build.py`, merge, then push a
tag `vX.Y.Z` on `main`. The release workflow checks that the tag matches `VERSION` and publishes the release with this
section as its notes.

## [1.0.0] - 2026-12-04

The first numbered release. Everything below is in it.

### Desktop app

- A **Claude Code Mini** app icon on macOS (`~/Applications`, Launchpad, Spotlight, Dock), Linux (the app menu) and
  Windows (Start menu and desktop), installed by the installers and `--setup`. Click it, pick a project folder (or drop
  one on it on macOS), choose the terminal or the browser GUI. `--app`, `--remove-app`, `CCMINI_NO_APP=1`.

### Terminal

- A Claude Code–style terminal UI on an Anthropic API key only (never your subscription quota): live status, diffs
  with line numbers, cost per turn and per session, `--budget`.
- Type while Claude works: messages steer the running turn, commands queue. Esc stops Claude.
- Permission, plan and question prompts picked with the arrow keys; `default`, `acceptEdits`, `plan` and YOLO modes.
- `/goal`: keep working until a condition holds. Background tasks (`/tasks`, `/stop`), `/paralel`.
- `!command`, `@file` attachments, `# note` into `CLAUDE.md`, image paste, `/export`, `/rename`, `/permissions`,
  `/add-dir`, `/memory`, `/statusline`, `/vim`, terminal bell, API-limit handling (`/limit`, `--on-limit`).
- `-p` one-shot mode for scripts and CI: piped input, `--output-format json`, exit codes.

### Browser GUI (`--gui`)

- The same sessions in the browser: streaming answers, history sidebar with search/rename/delete, attachments by drag
  and drop or paste, notifications, cost dashboard, light theme and a neon dark theme.
- Several conversations in parallel, each in its own tab and optionally its own git worktree, with a shared budget.
- `--host` for access from a phone or another computer (Tailscale recommended).

### Git

- Per-turn diffs, `/diff`, `/commit`, `/pr` (and `/pr watch`), `--worktree`, project actions, edit from an earlier
  message.

### Install and upkeep

- One-command installers for macOS, Linux and Windows 11, no sudo/admin: own virtualenv, the `claude-code-mini`
  command on PATH, the API key checked with Anthropic and stored hidden.
- `--update`, an update notice, `--set-key` (rotate the key), `--doctor` (and `--doctor --bundle` for bug reports), a
  redacted log file.
- English interface by default, Bahasa Indonesia with `/language id` or `--lang id`.
- Tested on every change on macOS, Ubuntu (Python 3.10 and 3.13) and Windows Server 2025, with a local fake API: no key
  and no cost.

[1.0.0]: https://github.com/imransetiadi/claude-code-mini/releases/tag/v1.0.0
