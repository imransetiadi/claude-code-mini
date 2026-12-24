# Developing CodeBoy

How it is built, tested and released. To use it, see the [guide](TUTORIAL.en.md).

- [How it works](#how-it-works)
- [The source](#the-source)
- [The desktop app](#the-desktop-app)
- [Tests](#tests)
- [Screenshots](#screenshots)
- [Releases](#releases)
- [Design rules](#design-rules)

## How it works

CodeBoy is a user interface and control layer on top of the Python
[`claude-agent-sdk`](https://pypi.org/project/claude-agent-sdk/), which bundles the Claude Code engine:

```text
you ─▶ CodeBoy ─▶ Claude Agent SDK ─▶ Claude Code engine ─▶ Anthropic API
       (UI, permissions,   (Python library)    (bundled with the SDK)
        status, cost)
```

It reads project-level settings only (`CLAUDE.md`, `.claude/settings.json`, `.claude/settings.local.json` and
`.claude/commands/`), unless you start it with `--user-settings`. Claude Code stores the conversations in
`~/.claude/projects/`.

The libraries are pinned to a range in `REQUIREMENTS` (`src/00_bootstrap.py`). `claude-agent-sdk` stays below 0.3,
because a new minor version of a 0.x library may change its interface: raise the upper bound together with a test run.

## The source

`claude-code-mini.py` is one file, the one that the installers and `--update` download, but it is **built** from `src/`:
numbered Python parts that are joined in order, and the GUI as plain `src/gui/page.html`, `style.css` and the numbered
JavaScript parts in `src/gui/app/`, which are inlined into the page. Edit the files in `src/`, then rebuild and commit both:

```bash
python tools/build.py           # writes claude-code-mini.py from src/
python tools/build.py --check   # what CI runs: fails when claude-code-mini.py and src/ differ
```

All parts share one namespace: a function in any part can use names from the others, as long as they exist when the code
*runs*. `00_bootstrap.py` runs before the libraries are installed, so it only uses Python's own.

| Part | Contents |
|---|---|
| `00_bootstrap.py` | `VERSION`, the languages (`T("English", "Indonesian")`), reading and writing the settings files, the launcher, `--set-key`, `--doctor` |
| `01_venvs.py` | the libraries: a virtualenv per installed version (`venv`, `venv-2`, …), made beside the one in use, tried, and switched to in one step |
| `02_update.py` | releases and their checksum: `--update`, `--rollback`, `--setup`, and what happens when one of them is cut off |
| `03_page_libs.py` | KaTeX and Mermaid: names, hashes, the download at the end of `--setup` |
| `05_desktop_app.py`, `app/` | the app icon (`.app`, `.desktop`, Start menu shortcuts) and `--app`; the icon pictures come from `tools/app_icon.py` and are embedded by the build |
| `10_core.py`, `20_input.py` | imports and constants, the update check, copying, `/goal`, background tasks; arrow-key menus and the prompt |
| `22_menu.py` | the "/" menu and `/help`: groups, and the order by how often you use each command |
| `24_ui_view.py`, `26_ui_goal.py`, `27_ui_perms.py`, `28_ui_input.py`, `30_ui.py` | the terminal UI: `class UI` in `30_ui.py` (drawing SDK messages, the toolbar, typing while Claude works), built from mixins for tool views, `/goal`, permissions and questions, and input features |
| `32_settings.py` | `--user-settings`, the memory files for `/memory`, the custom status line, vim mode |
| `40_sessions.py`, `45_turns.py`, `60_session.py` | saved conversations, turns and costs, the session loop |
| `46_extras.py` | spending limits, prompt cache savings, phone and e-mail notifications, the QR code for `--host` |
| `50_git.py`, `55_commands.py`, `56_commands_more.py` | git, `/pr`, `/paralel`, `/edit`, worktrees, project actions; the slash command registry (one `@command` handler per command) and engine options; `/language`, `/memory`, `/statusline`, `/vim` |
| `57_commands_extra.py`, `58_workflows.py` | `/budget`, `/notify`, `/search`, `/prompts`, `/mcp`, export to HTML; GitHub and GitLab, `/issue`, `/pr review`, `/queue`, `/compare` |
| `59_guard.py`, `59_guard_cloud.py` | what counts as a dangerous command: on this computer and in git; in the cloud, clusters and databases, plus the project's own list |
| `59_jcode.py`, `59_jcode_more.py` | the guard's question, `/poke`, `/btw`, statistics, `/catchup`; `/fork`, `/autoreview`, `/wrapped`, `/speak`, sleeping GUI conversations |
| `59_plan.py` | Claude's plan (its list of tasks): switches the engine's plan tools on, tells Claude when to make a plan (`PLAN_PROMPT`, added to the engine's system prompt) and follows what the tools do |
| `70_gui_head.py`, `71_gui_fonts.py`, `gui/` | the GUI's fonts, page, styles and script |
| `gui/app/` | the page's script. The parts are joined inside one function, so they share names just like the Python parts: `01_base.js` (language, requests to the server), `02_chat.js`, `03_themes.js`, `04_copy.js`, `05_sidebar.js` (history, icons), `06_attachments.js`, `07_answers.js` (streaming, formulas, diagrams, reading aloud), `07_highlight.js` (syntax colors, diff rows), `08_plan.js`, `08_steps.js` (one line per step, folding, permissions under their step), `09_events.js` (everything the server sends), `09_replay.js` (drawing a conversation again: the newest messages first, and only what was missed after a lost connection), `10_questions.js`, `11_message_box.js`, `12_changes.js`, `13_costs.js`, `13_find.js` (words in the conversation; Ctrl+F in the desktop window), `13_jump.js` (between questions), `14_conversations.js` (several at once), `15_menus.js`, `16_sheets.js` (file viewer, phone, help, MCP), `17_voice.js`, `18_backup.js`, `18_palette.js`, `18_update.js`, `19_start.js` (runs last) |
| `80_gui_steps.py` | what the page needs to show a step: the file, the change as rows, a few words about the result |
| `80_gui_render.py`, `81_gui_web.py`, `82_gui_server.py` | the GUI in Python: HTML rendering, attachments and clipboard; `WebUI` and the event stream; the HTTP server, parallel conversations and `run_gui` |
| `83_gui_extra.py`, `84_gui_preview.py` | the command palette, file viewer, discarding changes, pinned conversations, project switcher, MCP panel; formulas, Mermaid diagrams, HTML previews, Markdown and PDF files |
| `85_gui_update.py` | the update button, and the restart that hands the open conversations to the new version |
| `86_backup.py` | `--backup`, `--restore` and the same in the GUI |
| `90_main.py` | command-line options and `main()` |

A new slash command needs its description in `LOCAL_COMMANDS` (`10_core.py`), a handler with `@command("/name")`, and a
place in `MENU_ORDER` (`22_menu.py`); the unit tests check that these agree. Every text is written in English and
Indonesian.

## The desktop app

[`desktop/`](../desktop) is the app with its own window: Electron around the page that `--gui` serves. It contains no second
version of anything. At the first start it runs `claude-code-mini.py --setup`, with a Python of its own, so what it installs is
exactly what `install.sh` and `install.ps1` install: the same folders, `--update`, `--rollback` and the terminal command.

| File | Contents |
|---|---|
| `main.js`, `preload.js` | the window, its menu and dialogs; the few things a page may ask for |
| `lib/setup.js` | whether `--setup` has to run (first start, a newer version, a newer Python), unpacking Python, the API key |
| `lib/backend.js` | runs `codeboy FOLDER --gui --no-browser` on port 18765 and stops it, with everything it started |
| `lib/newer.js` | a newer window: `desktop.json` in the newest release has a number that goes up with every commit in `desktop/` |
| `lib/files.js`, `userenv.js`, `icons.js`, `text.js` | where things are; the `PATH` of the user's shell (macOS, Linux); one icon instead of two; English and Indonesian |
| `start/` | the page before the GUI is there: setting up, the API key, a folder, what went wrong |
| `electron-builder.config.js`, `installer.nsh`, `python.json` | the installers; the uninstaller's question on Windows; which Python, with its SHA-256 |

```bash
python tools/desktop.py                               # the installers for this system, in desktop/dist/ (needs Node.js)
python tools/desktop.py --prepare                     # or: start it from the source
cd desktop && npm ci && npx electron .
```

- Not in the installers: Claude's engine. Its license is "all rights reserved", so everyone gets it from Anthropic's own package
  on PyPI, as with the other installers.
- The page knows that it is in the window by `DESKTOP` (`src/gui/app/01_base.js`). In the browser that is `null`.
- `window.json` in the data folder says that the app is installed. `--setup` then adds no icon of its own.
- Raise Electron and Python now and then for their security fixes: `desktop/package.json` (then `npm install` for the lock file)
  and `desktop/python.json` (the SHA-256 is in the
  [release](https://github.com/astral-sh/python-build-standalone/releases) of python-build-standalone). The next release then
  offers the new installer to everyone who has the app.
- The installers are not signed with a certificate. With one, electron-builder signs them when its settings and secrets are in
  the workflow (`win.azureSignOptions` or `CSC_LINK`; for a Mac an Apple Developer ID and `notarize`).

## Tests

Every pull request and every push to `main` runs the tests in [GitHub Actions](../.github/workflows/tests.yml) on
Windows, Ubuntu and macOS, plus the oldest supported Python (3.10). They also run every Monday, because a new
`claude-agent-sdk` can break something without a change here.

| File | What it tests |
|---|---|
| `tests/unit.py` | functions, the git commands against throwaway repositories, `--update` and `--rollback` when a step fails, backups (also hostile ones), and `tools/release.py` |
| `tests/flows.py` | whole flows, answered as a user would: `--set-key`, `--doctor` (also the zip for a bug report), `/pr` and `/commit` against a real git remote, and the conversation loop (Claude's process dies, limits, goals, Ctrl+C, pipes, exit codes). Offline, with a home folder of its own |
| `tests/e2e.py` | the terminal in a pseudo-terminal: permission questions, menus with real key presses, typing while Claude works, `-p` and its exit codes |
| `tests/gui.py` | the GUI's server over HTTP: the event stream, changes panel, parallel conversations |
| `tests/browser.py`, `browser.js` | the GUI's page in a real browser (Playwright): sending, permission cards, the "/" menu, the history, drafts after a reload, a narrow window |
| `tests/install.py` | both installers, `--set-key`, `--update` (also from the GUI, with the restart) and `--rollback`, against a local stand-in for GitHub's releases ([`tests/fakegithub.py`](../tests/fakegithub.py), through `CCMINI_GITHUB`) |
| `tests/update.py` | updates that go wrong halfway, with real virtualenvs: no connection, a cut-off download, a full disk, a version that doesn't run, and the process killed at one moment after another, also when coming from 1.8.2. After each the command must answer a prompt |
| `tests/move.py` | moving to another computer: a real backup made here, and the ones in `tests/backups` that were made on the other systems, are restored, and the conversations go on |
| `tests/desktop.py`, `desktop.js` | the desktop app, installed from its installer and driven with Playwright: the first start, the API key, a conversation, closing it, an update and back, an older installation that goes on. In CI on Windows, both kinds of Mac and Ubuntu ([`desktop.yml`](../.github/workflows/desktop.yml)) |
| `tests/desktop_unit.js` | what `desktop/lib` decides, without the window |

The end-to-end tests run the real Claude Code engine against a small local fake of the Messages API
([`tests/fakeapi.py`](../tests/fakeapi.py)), so they need no API key and cost nothing. `install.sh` is also run on fresh
Ubuntu 22.04 and 26.04 containers without Python.

To run them yourself. They test the installed copy, so run `--setup` again after each build:

```bash
python tools/build.py && python3 claude-code-mini.py --setup
python3 -m venv .venv && .venv/bin/pip install pyte ptyprocess
.venv/bin/python tests/e2e.py
.venv/bin/python tests/gui.py
.venv/bin/python tests/move.py
.venv/bin/python tests/install.py
.venv/bin/python tests/update.py
~/.local/share/claude-code-mini/venv/bin/python tests/unit.py
~/.local/share/claude-code-mini/venv/bin/python tests/flows.py
```

The browser tests need Node.js and Playwright:

```bash
npm install -g playwright@1.63.0 && npx playwright install chromium
NODE_PATH=$(npm root -g) .venv/bin/python tests/browser.py
```

Two linters look for mistakes, not for style: `pipx run ruff check` ([`ruff.toml`](../ruff.toml)) and
`python tools/lint_js.py` (eslint with [`eslint.config.mjs`](../eslint.config.mjs), over the joined parts of the page's
script, the desktop app and the browser tests; it needs Node.js).

- The tests give the app its own home folder inside `test-out/`, so your history and conversations are left alone. To run
  several at once, give each its own folder with `CCMINI_OUT`.
- On Windows, install `pyte pywinpty` instead, and use `.venv\Scripts\python` and
  `%USERPROFILE%\.local\share\claude-code-mini\venv\Scripts\python.exe`. `tests/install.py` only runs in CI there (or with
  `--force`), because the installer writes to your user environment variables.
- Most checks read Indonesian text, so the tests set `CCMINI_LANG=id`; separate checks cover English.

## Screenshots

The GUI pictures in `docs/images/` are generated: `.venv/bin/python tests/screenshots.py` runs a scripted demo session
against the fake API and photographs it in a dark and a light theme, plus one picture of the other themes side by side.
The terminal pictures come from a real session, recorded with `tests/terminal_screenshots.py --real`, which needs an API
key and costs a few cents; only the project folder's path was replaced. When you redraw them, update the alt texts and
the numbers quoted next to them in the README and in both guides.

## Releases

Versions are [GitHub releases](https://github.com/imransetiadi/claude-code-mini/releases) with the notes from
[CHANGELOG.md](../CHANGELOG.md):

1. Bump `VERSION` in `src/00_bootstrap.py`, add a `## [X.Y.Z]` section to the changelog and rebuild.
   `python tools/release.py --check` says whether that is complete.
2. Merge into `main`.
3. Open [Actions > release](https://github.com/imransetiadi/claude-code-mini/actions/workflows/release.yml) and press
   **Run workflow** (branch `main`, nothing to fill in). This works from a phone too.

The button runs [`tools/release.py`](../tools/release.py): it waits until the tests of that commit have passed, then makes
the tag and the release in one step. Before that it builds the desktop app and tries it out on every system, about 15 minutes. When something is wrong (the version is already released, the changelog has no section
for it, `claude-code-mini.py` isn't built from `src/`, a test failed) it publishes nothing, and the page of the run says what
to do. Pushing a tag `vX.Y.Z` still works as well; that way doesn't wait for the tests.

A release has `claude-code-mini.py`, both installers, the desktop app's installers with `desktop.json`, and `SHA256SUMS`. `--update` and the installers take the newest release
and compare the file with the checksum (GitHub's own digest of the asset, or `SHA256SUMS`).

- Keep each release's tag and its files: `codeboy --rollback X.Y.Z` downloads `claude-code-mini.py` from it.
- Version 1.6.2 and older update from `main`, so what is on `main` has to work. Merge only what could be released.

## Design rules

- The GUI follows the visual rules (Part B) of [ai-design-skills](https://github.com/imransetiadi/ai-design-skills): one
  spacing and type scale, the [Geist and Geist Mono](https://github.com/vercel/geist-font) typefaces (SIL Open Font
  License 1.1, a subset served by the local server, so it works offline) and [Phosphor](https://phosphoricons.com) icons
  (MIT).
- It was audited against [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill): text contrast of at
  least 4.5:1 in every theme, a status region for screen readers, focus that moves into and back out of menus, Enter that
  is safe with Japanese, Korean and Chinese input, errors that stay until you close them, and no sideways scrolling at
  390 px.
- The page loads nothing from other sites. KaTeX and Mermaid are pinned versions that `--setup` downloads (npm, or jsDelivr
  when that can't be reached), checked against their hashes; the local server hands them out when an answer needs them.
- The logo is a kid with a cap; its eyes are a terminal prompt, `>_`. The cap is steel blue with a red brim, and the
  drawing is flat, without light effects or thin lines. [`tools/logo.py`](../tools/logo.py) draws every copy, with a
  simpler drawing up to 32 px; [`tools/app_icon.py`](../tools/app_icon.py) makes the icon files from it.
- **The name.** Up to 1.9.0 the app was called claude-code-mini. What people see says CodeBoy; what installed copies, backups and
  updates rely on keeps the old name: the folders, `claude-code-mini.py`, the `CCMINI_` variables, the marks around the
  installer's block, and this repository. The old command goes on working where it was installed, and the project file
  `.claude-code-mini.json` is still read when there is no `.codeboy.json`.
