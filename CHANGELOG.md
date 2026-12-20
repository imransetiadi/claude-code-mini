# Changelog

All notable changes to claude-code-mini. Versions follow [Semantic Versioning](https://semver.org/); each version is a
[GitHub release](https://github.com/imransetiadi/claude-code-mini/releases) with `claude-code-mini.py` and both
installers attached. `claude-code-mini --update` always takes the newest `main`, so fixes reach you between releases
too; `claude-code-mini --version` shows the release number and the exact file (`1.0.0 (abc1234)`).

To release: bump `VERSION` in `src/00_bootstrap.py`, add a section here, run `python tools/build.py`, merge, then push a
tag `vX.Y.Z` on `main`. The release workflow checks that the tag matches `VERSION` and publishes the release with this
section as its notes.

## [Unreleased]

The result of a full audit of the app (features, design, UI/UX, behaviour, security, accessibility), plus new themes.

### Themes

- The GUI's theme button now opens a **theme menu** with seven themes instead of cycling through three: **Neon
  space** (the default), **Midnight** (flat near-black, no glow or motion), **Synthwave** (purple with pink neon),
  **Aurora** (dark teal with green neon), **High contrast** (black, white and yellow, thicker focus ring), **Light**
  and **Paper** (warm cream). **Match the system** follows the computer's light or dark setting with the light and
  dark theme picked last. Every theme keeps text contrast at 4.5:1 or better, and the choice is applied before the
  page paints (no flash).

### Fixed

- `--budget`, `--port` and `--buffer-mb` refuse values that make no sense (`--budget 0`, `-1` or `nan`,
  `--port 99999`, `--buffer-mb 0`) with a clear message. Before, they ended in a Python traceback, a misleading
  "the Claude Code engine failed to start", or (`--budget 0`) silently meant "no budget".
- GUI: a message or a button action the server refuses (for example when the budget is used up) is no longer dropped
  silently. The typed text and its attachments come back into the message box with the reason shown.
- GUI: the `/` menu lists every command (it stopped after the first 60 alphabetically, hiding e.g. `/usage` and
  `/vim`), and no longer offers the engine's internal `/__…` commands; neither do Tab completion and `/help` in the
  terminal.
- GUI: a tab whose server has stopped no longer keeps polling it.
- GUI on phones: the changes card no longer wraps its buttons awkwardly, long command names in the `/` menu stay on
  one line, tapping outside the changes panel closes it, and small icon buttons have a larger touch area.

### Security

- The GUI page's scripts now run only with a per-response nonce (`script-src 'nonce-…'` instead of
  `'unsafe-inline'`), so markup that might slip into the page cannot run a script or an inline event handler. Added
  `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy` and `Permissions-Policy`, and dropped the `Server`
  header.
- Attachments, pasted screenshots and logs are kept in folders only you can read (`0700`), and the prompt history
  file is `0600`. Before, other accounts on a shared Linux computer could read them.

### Accessibility

- Text that failed WCAG AA contrast is fixed (dimmed text, the Copy and Retry buttons and diff line numbers in the
  light theme; the `Esc` hint on the Stop button in the dark theme).
- The message box no longer carries an ARIA attribute that isn't allowed on it, the message area and the status bar
  are named landmarks, and screen readers are told once when suggestions open. axe-core reports no violations in any
  theme.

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
