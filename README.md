<p align="center">
  <img src="docs/images/logo.svg" width="120" height="120" alt="claude-code-mini logo: an atom with three orbits, a nucleus and three electrons, on a dark rounded tile">
</p>

# claude-code-mini

[![tests](https://github.com/imransetiadi/claude-code-mini/actions/workflows/tests.yml/badge.svg)](https://github.com/imransetiadi/claude-code-mini/actions/workflows/tests.yml)

A Claude Code–style coding assistant for your terminal, or your browser, that runs on an **Anthropic API key**
through the [Claude Agent SDK](https://pypi.org/project/claude-agent-sdk/). It is a single Python file that runs on
macOS, Linux and Windows 11, installs without sudo or admin rights, and its interface is in **Bahasa Indonesia**.

> Unofficial community project, not affiliated with or endorsed by Anthropic. "Claude" and "Claude Code" are
> trademarks of Anthropic.

<img src="docs/images/terminal-session.svg" width="100%" alt="Terminal screenshot of a claude-code-mini session: Claude asks permission to run the tests, sees test_bagi fail, fixes kalkulator.py with a line-numbered diff, runs the tests again, and reports 5 steps, 6.7 seconds and a cost of $0.0298, followed by '1 file berubah'.">

*A real session with Claude Sonnet. Asked (in Indonesian) to run the tests and fix whatever fails, Claude asks
before running the test command (picked with the arrow-key menu), sees `test_bagi` fail, finds that `bagi` ("divide")
multiplies, fixes it, and runs the tests again. The last line sums up which files the turn changed. Every part of the screen is explained in [Your first session](#your-first-session).*

## Contents

- [Features](#features)
- [Install in one command](#install-in-one-command) (macOS, Linux, Windows 11)
- [Step-by-step setup](#step-by-step-setup), by hand:
  [1 requirements](#step-1-check-the-requirements) ·
  [2 Python and Git](#step-2-install-python-and-git) ·
  [3 API key](#step-3-create-an-anthropic-api-key) ·
  [4 install](#step-4-download-and-install) ·
  [5 PATH](#step-5-put-the-command-on-your-path) ·
  [6 save the key](#step-6-save-your-api-key) ·
  [7 check](#step-7-check-that-it-works)
- [Your first session](#your-first-session), with screenshots
- [The browser GUI](#the-browser-gui), with screenshots ·
  [parallel conversations](#parallel-conversations)
- [Everyday use](#everyday-use) ·
  [Git: review, commit, pull request](#git-review-commit-pull-request)
- [What the Indonesian labels mean](#what-the-indonesian-labels-mean)
- [Changing your API key](#changing-your-api-key) (rotate)
- [Update and uninstall](#update-and-uninstall)
- [Troubleshooting](#troubleshooting)
- [Full tutorial](#full-tutorial) · [How it works](#how-it-works) · [Tests](#tests) · [Notes](#notes) ·
  [License](#license)

## Features

- **Claude Code look and feel**: see which files Claude reads, line-numbered diffs of its edits, the commands it
  runs, its todo list and its sub-agents, plus live token, cost and context usage.
- **Claude Code permission prompts**: `1` yes · `2` yes, and don't ask again (saved to
  `.claude/settings.local.json`) · `3` no, and tell Claude what to do instead. Pick with ↑/↓ and Enter, or type the
  number.
- **Permission modes**: `default`, `acceptEdits` and `plan` (cycle with Shift+Tab), a plan approval panel, and
  `--yolo` for sandboxes.
- **Terminal or browser**: the same assistant runs in the terminal or, with `--gui`, as a local web app in your
  browser (chat bubbles, tool cards with diffs, permission buttons), with no extra dependencies.
- **Type while Claude works**: the prompt never locks. A message you send mid-turn is read by Claude as soon as
  the tool call that is running finishes (steering, like Claude Code); commands queue until the turn ends.
- **Background agents and commands you can watch**: live progress under the prompt, `/tasks` and `/stop`, and
  Claude automatically follows up when they finish.
- **`/goal`**: Claude keeps working until a condition you define is met (built on Claude Code's own `/goal`).
- **Review, commit and open PRs from the chat** (ideas adopted from [T3 Code](https://github.com/pingdotgg/t3code)):
  every turn that changes files ends with `📝 N file berubah +12 −4`; `/diff turn` shows exactly what that turn
  changed, `/diff` everything not yet committed and `/diff branch` the whole branch. `/commit` commits with a message
  Claude writes from the diff (you approve or edit it), and `/pr` pushes and opens a GitHub pull request. The GUI has
  a **Changes** panel with per-file diffs (click a line number to reference it in your message), Commit and PR
  buttons, and the branch shown in the top bar; the terminal toolbar shows `⎇ branch ±files ↑ahead`.
- **Parallel conversations in the GUI**: start a new chat, or open an old one, while Claude is still working on
  another; nothing is stopped. Each conversation runs its own Claude process. The sidebar's **Sedang berjalan**
  ("running") list shows them all with their state (working, waiting for you, ready), the History button shows how
  many are open, and you get a notification when one finishes or needs permission. Up to 8 at once. Two
  conversations in the same folder can edit the same files, so give them separate tasks or use `--worktree`.
- **Edit an earlier message**: `/edit` (or ✎ under your message in the GUI) takes the conversation, and optionally
  the files, back to before that message and puts it in the message box to change and resend; the original
  conversation stays in the history as it was.
- **Watch a pull request's CI**: `/pr watch` checks the PR every 30 seconds; when a check fails, Claude gets the
  failure log and is asked to fix it and push (up to 3 times), and you get a notification when it is green.
- **Hit a rate limit? Continue when it resets**: when a turn stops on an API limit (429 rate limit, your monthly
  usage limit, or an overloaded server), you choose: continue automatically when the limit resets, always do that,
  or continue yourself (you get a bell/notification at reset time). A countdown shows in the bottom bar. Set the
  default with `/limit otomatis|manual|tanya` (remembered) or `--on-limit`; `-p --on-limit otomatis` waits and
  resumes on its own, handy for long unattended jobs.
- **Cost dashboard** in the GUI: click the cost in the bottom bar (or type `/cost`) for today / 7 / 30 days, a daily
  chart, and the split per model and per project folder.
- **Use the GUI from your phone**: `--gui --host tailscale` (or a LAN address) makes it reachable from other
  devices, still behind the random token.
- **Worktrees**: `claude-code-mini --worktree my-feature` works on its own branch in a separate git worktree, so your
  main checkout stays untouched.
- **Project actions**: put setup, dev and test commands in `.claude-code-mini.json` (T3 Code's `t3.json` is read
  too) and run them with `/run test` or the GUI's ▶ Aksi menu; setup actions can run automatically for new worktrees.
- **Big pastes become files**: pasting 32 KB or more of text (a log, a dump) attaches it as a `.txt` file instead of
  flooding the message box.
- **Session control**: `/rewind` file changes, continue old conversations with `/resume` or `-c`, automatic
  reconnect after a crash.
- **Copy answers and commands**: every code block in Claude's answers gets a number (`📋 /copy 2` in the terminal,
  a copy button in the GUI). `/copy` copies the last answer and `/copy 2` that code block, also over SSH.
- **A GUI that feels like a chat app**: a "neon space" dark theme (a starry deep-navy background with glowing neon-blue accents), plus a flat light theme or following your system, built on the visual rules of [ai-design-skills](https://github.com/imransetiadi/ai-design-skills): the Geist typeface, Phosphor icons, one spacing and type scale; answers
  stream in as Claude writes them; a history sidebar lists the conversations in the project folder, grouped by day,
  with search, rename and delete; attach files and images with 📎, drag and drop, or paste, with previews in the
  chat; a soft chime and a browser notification when Claude finishes or needs your permission while you are in
  another tab.
- **Paste images anywhere**: in the terminal, Ctrl+V turns the screenshot on your clipboard into an attachment
  (`[Gambar #1]`), and an image file dragged into the terminal is attached too; in the GUI, paste or drop works
  wherever the cursor is.
- **Claude asks when it needs you**: multiple-choice questions from Claude (Claude Code's `AskUserQuestion`)
  appear as a menu in the terminal and as cards in the GUI: choose with ↑/↓ and Enter (Space ticks options in
  multi-select questions), type a number, or write your own answer.
- **Effort on the fly**: change how hard Claude thinks mid-session with `/effort high` or the GUI's Effort menu.
- **Export**: `/export` saves the conversation as a Markdown file.
- **Know what you spend**: live cost per turn and session, and `/cost` adds today, the last 7 and the last 30 days,
  per model. The model menu shows each model's price.
- **Self-check**: `claude-code-mini --doctor` checks the whole installation (version, libraries, the command, PATH,
  your API key, the connection) and says how to fix what is wrong. `--doctor --bundle` also zips its output and the
  event log (no message content, API keys masked) for a bug report.
- **Memory you can see**: `/memory` lists the `CLAUDE.md` files Claude reads for this folder; `/memory edit` opens one
  in your editor and Claude rereads it when it changed.
- **Make the terminal yours**: `/statusline <command>` adds your own status line (the command gets the session as
  JSON, like Claude Code's `statusLine`), and `/vim` turns on vim keys in the message field. Both are remembered.
- **Your `~/.claude` setup, when you want it**: by default only project settings are loaded; `--user-settings` also
  loads your user-level skills, agents, commands, hooks, MCP servers and `~/.claude/CLAUDE.md`.
- **Input shortcuts**: `!command` runs a shell command and hands the output to Claude, `@path` attaches files or
  folders, `# note` saves a note to `CLAUDE.md`.
- **Scriptable**: `-p` one-shot mode with meaningful exit codes for scripts and CI; pipe input into it
  (`git diff | claude-code-mini -p "review"`) and get the result as JSON with `--output-format json`.
- **Billing safety**: it refuses to run unless it is authenticated with `ANTHROPIC_API_KEY`, so it never draws on a
  Claude Pro/Max subscription. An optional `--budget` caps what a session can spend.
- **One-command install** on macOS, Linux and Windows 11: the installer sets up Python if needed, asks for your API
  key, checks it with Anthropic, and saves it. `claude-code-mini --update` fetches the newest version later, and the
  app tells you when one is out.
- **Key rotation**: `claude-code-mini --set-key` swaps in a new API key after checking it with Anthropic;
  terminals that are already open switch to the new key too.

## Install in one command

The installer does everything for you and asks for your API key at the end, so the only thing to prepare is the
key itself ([how to create one](#step-3-create-an-anthropic-api-key)).

On **macOS and Linux**, in a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh | bash
```

On **Windows 11**, in **PowerShell**: press the Windows key, type `PowerShell` (or `Terminal`), press Enter, then
run:

```powershell
irm https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.ps1 | iex
```

> **Windows: PowerShell only.** `irm` and `iex` are PowerShell commands, so in a bash terminal on Windows (the local
> terminal of MobaXterm, Git Bash, Cygwin) this line fails with `irm: command not found`. Afterwards, run
> claude-code-mini in Windows Terminal (PowerShell, or Git Bash inside Windows Terminal), not in MobaXterm's local
> terminal or the separate Git Bash window: those are not Windows consoles. In WSL, use the macOS/Linux line
> instead: it installs the Linux version inside WSL.

When it asks `Tempel API key` ("paste the API key"), paste your key and press Enter. Nothing appears while you
paste, so the key never shows on screen. Then go to a project folder and start it:

- macOS and Linux: open a new terminal first (or run the `source …` command the installer prints), then run
  `claude-code-mini`.
- Windows: in the same window, run `claude-code-mini`.

Use `claude-code-mini --gui` for [the browser version](#the-browser-gui). Your first session is explained step by
step in [Your first session](#your-first-session).

What the installer does:

1. **Finds Python 3.10 or newer.** If there is none, it asks, then installs one: with Homebrew on macOS, `apt-get`
   on Ubuntu/Debian (with sudo), winget on Windows, or [uv](https://docs.astral.sh/uv/) into your home folder
   without sudo when none of those is available. On Windows it also offers Git for Windows, because Claude Code
   runs its commands through Git Bash.
2. **Downloads `claude-code-mini.py` and runs `--setup`**, which creates the private virtualenv and the
   `claude-code-mini` command ([step 4](#step-4-download-and-install) explains what that does). A download that is
   cut short never replaces a working installation.
3. **Puts `~/.local/bin` on your PATH.** On macOS and Linux it adds a small block, marked
   `# >>> claude-code-mini >>>`, to the end of `~/.zshrc`, `~/.bashrc` or `~/.bash_profile`. On Windows it adds
   the folder to your user PATH.
4. **Asks for your API key and checks it** with a free request to Anthropic. A key that Anthropic rejects is asked
   for again, up to three times, and an empty answer skips this step. The key is saved in
   `~/.config/claude-code-mini/api_key`, readable only by your account and loaded by that same block; on Windows,
   as the user environment variable `ANTHROPIC_API_KEY`.

To update to the latest version, run `claude-code-mini --update`, or the same command again: a saved key is not
asked for again. To replace the key, run `claude-code-mini --set-key` (see
[Changing your API key](#changing-your-api-key)). Without a terminal (CI, Docker) the installer asks nothing,
installs what it needs, and skips the API key.

| Installer line | Meaning |
|---|---|
| `Pasang Python 3.13 lewat …? [Y/n]` | Install Python 3.13 with …? Enter means yes. |
| `Mengunduh claude-code-mini.py (main) …` | Downloading claude-code-mini.py from the `main` branch. |
| `Tempel API key (tidak tampil di layar; Enter kosong = lewati)` | Paste the API key (not shown on screen; an empty Enter skips it). |
| `Key diterima Anthropic` / `Key ditolak Anthropic (401)` | Anthropic accepted / rejected the key. |
| `Itu bukan API key Anthropic (harus diawali sk-ant-)` | That isn't an Anthropic API key (it must start with `sk-ant-`). |
| `claude-code-mini siap dipakai` | claude-code-mini is ready to use. |

Prefer to read a script before running it? Download it first, read it, then run it:

```bash
curl -fsSLO https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh
```

```bash
bash install.sh
```

On Windows: `irm https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.ps1 -OutFile install.ps1`,
then `powershell -ExecutionPolicy Bypass -File install.ps1`.

## Step-by-step setup

Prefer to install by hand, or want to know exactly what the installer does? The whole setup takes about ten minutes
on a fresh computer. Each step has instructions for **macOS**, **Ubuntu/Debian** and **Windows 11**: follow only the
ones for your system.

### Step 1: Check the requirements

| You need | Notes |
|---|---|
| macOS, Linux or Windows 11 | Daily use on macOS and Ubuntu 26.04; automated tests on Windows, Ubuntu and macOS ([Tests](#tests)). |
| Python 3.10 or newer | Installed in step 2. claude-code-mini puts its own libraries in a private virtualenv. |
| git | Installed in step 2. Used to download the code and to update it. |
| An Anthropic API key with credit | Created in step 3. Usage is billed per token to the account that owns the key. |
| Internet access | To `api.anthropic.com`, and to PyPI during installation. |

You don't need Node.js or the official Claude Code: the Claude Code engine is bundled with the `claude-agent-sdk`
Python package that step 4 installs. You don't need sudo or admin rights either, except to install Python itself
with `apt` on Linux.

### Step 2: Install Python and Git

**macOS.** The Python that ships with macOS (3.9) is too old. Install a newer Python, and git, with
[Homebrew](https://brew.sh):

```bash
brew install python git
```

```bash
python3 --version
```

It must print 3.10 or newer. If it still prints 3.9, use Homebrew's Python by its full path in step 4:
`/opt/homebrew/bin/python3` (Apple Silicon) or `/usr/local/bin/python3` (Intel).

**Ubuntu / Debian.** Ubuntu 22.04 and Debian 12 or newer ship a recent enough Python:

```bash
sudo apt update && sudo apt install -y python3 python3-venv git
```

`python3-venv` is required: without it, step 4 cannot create the virtualenv.

**Windows 11.** Open **Terminal** from the Start menu (Windows Terminal, which starts PowerShell) and install Python
and Git:

```powershell
winget install -e --id Python.Python.3.13
```

```powershell
winget install -e --id Git.Git
```

Close the terminal and open a new one, so that `py` and `git` are found, then check that `py --version` prints 3.10
or newer.

- Use `py` (the Python launcher), not `python`: on a Windows without Python, `python` opens the Microsoft Store.
- Install Git for Windows even if you never use git yourself: Claude runs its commands through Git Bash when it
  finds it. Without it, Claude uses PowerShell, and its activity lines read `PowerShell(…)` instead of `Bash(…)`.
- **Windows on ARM** (e.g. Snapdragon laptops): `claude-agent-sdk` only bundles the Claude Code engine for x64.
  Install the x64 build of Python, or install the engine with `irm https://claude.ai/install.ps1 | iex`. Step 4
  tells you when the engine is missing.

### Step 3: Create an Anthropic API key

1. Open the [Claude Console](https://platform.claude.com) and sign in, or sign up.
2. Add credit in the Console's billing settings. The API is pay-as-you-go, billed per token: the first turn in the
   screenshot above cost $0.0298 with Sonnet.
3. Open the [API keys](https://platform.claude.com/settings/keys) page, create a key (name it, for example,
   `claude-code-mini`) and copy it. It starts with `sk-ant-` and is shown only once, so keep the page open until
   you have saved it in step 6.

> **Treat the key like a password.** Anyone who has it can spend your credit. Never commit it to git, and never
> paste it into a chat, an issue or a screenshot. If it leaks, delete it in the Console and create a new one.

claude-code-mini only works with an API key. It refuses to start without `ANTHROPIC_API_KEY`, and if the Claude
Code engine reports any other login (such as a Claude Pro/Max subscription), it stops immediately, so your
subscription is never used.

### Step 4: Download and install

Choose where to keep the source code (your home folder is fine) and run, on **macOS and Linux**:

```bash
git clone https://github.com/imransetiadi/claude-code-mini.git
cd claude-code-mini
python3 claude-code-mini.py --setup
```

On **Windows 11**, in PowerShell:

```powershell
git clone https://github.com/imransetiadi/claude-code-mini.git
cd claude-code-mini
py claude-code-mini.py --setup
```

`--setup` does everything in one go:

1. It creates a private virtualenv in `~/.local/share/claude-code-mini/venv` (on Windows, `~` is
   `%USERPROFILE%`, for example `C:\Users\budi`).
2. It installs `claude-agent-sdk`, which bundles the Claude Code engine, plus `rich` and `prompt_toolkit`.
3. It copies the script to `~/.local/share/claude-code-mini/` and creates the `claude-code-mini` command in
   `~/.local/bin` (`claude-code-mini.exe` on Windows).
4. It checks your `PATH` and your API key, and prints the exact command for anything still missing. On Windows it
   also checks the Claude Code engine and Git Bash.

Its messages are in Indonesian. On a fresh Ubuntu machine the output looks like this:

```text
→ Membuat virtualenv di /home/dev/.local/share/claude-code-mini/venv …
→ Memasang claude-agent-sdk>=0.2.178, rich>=13, prompt_toolkit>=3.0.40 …
✓ Library terpasang (/home/dev/.local/share/claude-code-mini/venv)
✓ Perintah claude-code-mini dibuat (/home/dev/.local/bin/claude-code-mini → /home/dev/.local/share/claude-code-mini/claude-code-mini.py)
! ~/.local/bin belum ada di PATH. Jalankan ini (sekali saja):
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
! ANTHROPIC_API_KEY belum di-set. Simpan sekali dengan (key tidak tampil di layar):
    /home/dev/.local/bin/claude-code-mini --set-key

Coba: claude-code-mini /path/ke/repo
Versi baru (setelah git pull / edit claude-code-mini.py) dipasang dengan: python3 /home/dev/claude-code-mini/claude-code-mini.py --setup
```

| Line | Meaning |
|---|---|
| `→ Membuat virtualenv …`, `→ Memasang …` | Creating the virtualenv, installing the libraries. |
| `✓ Library terpasang` | The libraries are installed. |
| `✓ Perintah claude-code-mini dibuat` | The `claude-code-mini` command was created. |
| `! ~/.local/bin belum ada di PATH. Jalankan ini (sekali saja):` | `~/.local/bin` is not on your PATH yet; run this, once. See [step 5](#step-5-put-the-command-on-your-path). |
| `! ANTHROPIC_API_KEY belum di-set. Simpan sekali dengan (key tidak tampil di layar):` | The API key is not set; save it once with this command (the key is not shown on screen). See [step 6](#step-6-save-your-api-key). |
| `Coba: …` | "Try: …", how to start it. |
| `Versi baru (…) dipasang dengan: …` | After a `git pull` or an edit, this command installs the new version. |

`✓` means done, `!` means something is left for you to do, and `✗` means an error (see
[Troubleshooting](#troubleshooting)). On Windows there are two more lines: `✓ Mesin Claude Code: claude.exe bawaan
claude-agent-sdk` ("Claude Code engine: the claude.exe bundled with claude-agent-sdk") and `✓ Git Bash: C:\Program
Files\Git\bin\bash.exe (Claude menjalankan command lewat Bash)` ("Claude runs commands through Bash").

The `claude-code-mini` command runs the installed copy, not the file in your clone. After a `git pull`, run
`--setup` again (see [Update and uninstall](#update-and-uninstall)).

### Step 5: Put the command on your PATH

Skip this step if `--setup` printed no PATH line. Otherwise run the command for your system, once.

**macOS** (zsh, the default shell):

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

**Linux** (bash):

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
```

**Windows** (PowerShell). This adds `%USERPROFILE%\.local\bin` to your user PATH, for this window and every new
one:

```powershell
$p = [Environment]::GetEnvironmentVariable("Path", "User"); [Environment]::SetEnvironmentVariable("Path", "$p;$HOME\.local\bin", "User"); $env:Path += ";$HOME\.local\bin"
```

### Step 6: Save your API key

Run this on any system:

```bash
claude-code-mini --set-key
```

Paste the key when it asks `Tempel API key baru` ("paste the new API key") and press Enter. Nothing appears while
you paste: the key is read without echo, so it never shows on screen or in your shell history. claude-code-mini
checks it with a free request to Anthropic (`✓ Key diterima Anthropic`, "key accepted") and saves it:

- on macOS and Linux in `~/.config/claude-code-mini/api_key`, a file only your account can read. claude-code-mini
  reads it by itself whenever `ANTHROPIC_API_KEY` isn't set.
- on Windows as the user environment variable `ANTHROPIC_API_KEY`.

The key is stored as plain text, like any environment variable, so don't share or commit that file. To replace the
key later, see [Changing your API key](#changing-your-api-key).

### Step 7: Check that it works

```bash
claude-code-mini --help
```

It prints `usage: claude-code-mini …`. Then send one real request with the cheapest model to check the key end to
end:

```bash
claude-code-mini -p "Reply with one word: hello" --model haiku
```

Claude's answer appears, followed by a `✓ Selesai` ("done") line with the cost of the request. If you get an error
instead, see [Troubleshooting](#troubleshooting). You're ready.

## Your first session

Open a terminal in a project folder and start claude-code-mini there. That folder becomes Claude's workspace:
Claude may read anything inside it, and it asks before touching anything outside it.

```bash
cd ~/projects/my-app
claude-code-mini
```

You can also run `claude-code-mini ~/projects/my-app` from anywhere (on Windows, for example,
`claude-code-mini C:\projects\my-app`). Without `--model`, the model is Opus (`claude-opus-5-5`), the most capable
one; the screenshots below use `--model sonnet`, which is cheaper.

They come from a tiny Python project with a bug: `kalkulator.py` ("calculator") has a function `bagi` ("divide")
that multiplies instead of dividing, and `test_kalkulator.py` tests it. Type what you want in plain words and press
Enter. Any language works; the prompts here are in Indonesian, like the interface.

### 1. Ask, and answer permission questions

<img src="docs/images/terminal-permission.svg" width="100%" alt="claude-code-mini in a terminal: the startup banner, the message 'jalankan test-nya dengan python3 -m unittest -v, lalu perbaiki kalau ada yang gagal', the connected line, and the permission panel 'Claude minta izin' for a Bash command with the choices 1, 2 and 3.">

1. **The banner** shows the project folder (📂), the model and permission mode (🤖), and the shortcuts: `?` help,
   `!` shell command, `@` attach a file, `#` save a note, Esc stops Claude.
2. **`›` is your message.** Here: "run the tests with python3 -m unittest -v, then fix whatever fails".
3. **`✓ Terhubung`** ("connected") names the model and the mode, and `auth: ANTHROPIC_API_KEY` confirms that your
   API key is being used.
4. **Each action is an activity line**: `● Bash(…)` runs a command, `● Read(…)` reads a file, `● Update(…)` edits
   one, and so on.
5. **`🔐 Claude minta izin`** ("Claude asks for permission") appears before Claude runs a command. Move the `❯`
   marker with ↑/↓ and press Enter, or type a number and press Enter (Enter alone means `1`; Esc or Ctrl+C
   cancels):
   - `1 Ya`: yes, this once.
   - `2 Ya, dan jangan tanya lagi untuk Bash(python3 -m unittest -v)`: yes, and don't ask again for this command.
     The rule is saved in `.claude/settings.local.json` in your project.
   - `3 Tidak, dan beri tahu Claude harus bagaimana`: no, and tell Claude what to do instead. You are asked for the
     instruction next.

### 2. Watch Claude work

<img src="docs/images/terminal-result.svg" width="100%" alt="The rest of the turn: the rule is added, the tests run and test_bagi fails, Claude reads kalkulator.py, an Update with a line-numbered diff replaces 'return a * b' with 'return a / b', the tests pass, Claude explains the fix, the Selesai line shows 5 steps, 6.7 seconds, 493 tokens and $0.0298, the '1 file berubah' line follows, and the toolbar shows mode, model, context, cost and the git branch.">

1. **`Pilih [1/2/3, Enter=1] › 2`**: the answer was `2`, so `✓ Aturan ditambahkan` ("rule added"): from now on
   Claude may run this test command without asking.
2. **The output of each command** appears under it, after `⎿`. Long output is cut short on screen (`… +13 baris`,
   "13 more lines"), but Claude receives all of it. Here, `test_bagi` fails.
3. **Edits are shown as diffs.** Claude read `kalkulator.py` and fixed it: `● Update(kalkulator.py)` shows the
   changed lines with their line numbers (`Ditambah 1 baris, dihapus 1 baris`, "1 line added, 1 removed") and
   `Tersimpan` ("saved"). Edits inside the project are applied without asking, because the starting permission
   mode is `acceptEdits`. You still see every change, and `/rewind` undoes them.
4. **Claude checks its work.** It ran the tests again, without asking this time, and they pass. Then it explains:
   "One test failed: test_bagi. The cause is that bagi in kalkulator.py:10 uses a * b (multiplication), not
   division. I changed it to a / b, and now all three tests pass."
5. **`✓ Selesai`** ("done") sums up the turn: 5 steps (`langkah`), 6.7 seconds (`detik`), 493 output tokens, the
   cost of this turn (`biaya`) and of the whole session so far (`total sesi`).
6. **The toolbar** under the empty prompt shows the permission mode (`⏵⏵ auto-terima edit`, "accept edits
   automatically", which Shift+Tab changes), the model, how full the context window is (`konteks 2%`), the session
   cost, and `? untuk bantuan` ("? for help").

### 3. Type while Claude works

<img src="docs/images/terminal-typing.svg" width="100%" alt="Claude is working on the next request (Read test_kalkulator.py). The prompt is still usable, the spinner line shows a heart and 'Merenung… (1s · ↓ 16 token · esc untuk berhenti)', and a follow-up waits under it: 'dibaca Claude setelah langkah ini: pakai assertRaises ya'.">

The prompt never locks. In this screenshot Claude is working on the next request, "add a test for division by
zero, then run all the tests", and a follow-up, "pakai assertRaises ya" ("use assertRaises"), has just been sent:

1. **The prompt stays at the bottom** with the hint `ketik pesan susulan… Enter = kirim (dibaca Claude setelah
   langkah ini) · Esc = hentikan`: "type a follow-up… Enter = send (Claude reads it after this step) · Esc = stop".
2. **The spinner line** shows that Claude is working: a red heartbeat trace (`─╱╲╱─`, like a heart
   monitor) and a word such as `Merenung…` ("pondering"; the word changes), for how long, and the tokens so far. The
   GUI shows the same red trace.
   Esc or Ctrl+C stops the turn; the conversation is kept.
3. **`⏳ dibaca Claude setelah langkah ini: …`** ("Claude reads it after this step"): a plain message is sent to
   Claude right away and read as soon as the running tool call finishes, so you can correct course without
   stopping Claude.
4. **Commands wait their turn.** `/commands`, `!command` and `# note` typed now run after the turn ends, shown as
   `⏳ setelah giliran selesai: …` ("after the turn ends"). Press ↑ in the empty prompt to take a queued entry back.

Claude read the follow-up after its next step and replied that its new test already used `assertRaises`. All three
tests passed, and the session cost $0.0410 in total.

### 4. Quit, and continue later

Press **Ctrl+D**, type `/exit`, or press **Ctrl+C** twice. claude-code-mini prints the total cost and the command
that continues this conversation ("Total cost · Continue later with:"):

```text
Total biaya: $0.0410 · Lanjutkan nanti dengan:
  claude-code-mini /home/dev/proyek/kalkulator --resume a1530349-b521-4b7a-995a-1e2efcdec637
```

You don't have to keep that ID: `claude-code-mini -c` continues the last conversation in the current folder,
`claude-code-mini -r` lets you pick an older one from a list, and `/resume` does the same inside a session.

## The browser GUI

Prefer a window to a terminal? Start it with `--gui` in your project folder:

```bash
claude-code-mini --gui
```

claude-code-mini starts a small server on your own computer (`127.0.0.1`) and opens the interface in your browser,
as an app window when Edge or Chrome is installed. The terminal stays open and shows the address ("The browser is
open. Keep this terminal open; Ctrl+C, or /exit in the GUI, stops it."):

```text
⚛ claude-code-mini GUI · 📂 /home/dev/proyek/kalkulator
  http://127.0.0.1:8765/?t=…
  Browser sudah dibuka. Biarkan terminal ini terbuka; Ctrl+C (atau /exit di GUI) untuk berhenti.
```

Everything works as in the terminal; only the presentation differs. The GUI has a flat dark theme by default (Geist type, Phosphor icons, no gradients or glow),
with a light variant. The moon/sun button in the top bar switches between dark, light and "follow my system", and
your choice is remembered. The screenshots below show the dark theme, or the light one when GitHub is in light mode.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/gui-permission-dark.png">
  <img src="docs/images/gui-permission.png" width="100%" alt="The GUI asking for permission: the top bar with the sidebar button, the folder, the git branch, the theme button and the ⋯ menu; on the left the history sidebar 'Riwayat obrolan' with a search box and the conversation under 'Hari ini'; a Bash tool card with the command python3 -m unittest -v; a permission card with the buttons 1 Ya, 2 Ya dan jangan tanya lagi, and 3 Tidak; above the message box, the status line with a Stop button; at the bottom, one button summarizing the model and permission mode (it opens the Mode, Model and Effort selectors), the cost and the connection status.">
</picture>

*The same first request in the GUI, waiting for permission.*

1. **Top bar**: the sidebar button (shows or hides the history; a number on it counts the open conversations), the
   project folder, the git branch (`main · 3 berubah`: 3 files changed; it opens the **Perubahan** panel, see
   [Git](#git-review-commit-pull-request)), the theme button, and the **⋯** menu with **Percakapan baru** ("new
   conversation"; while Claude is still working it opens a [parallel conversation](#parallel-conversations) instead of
   stopping anything), **Rewind** (undo file changes), **Bantuan** ("help") and **Keluar** ("quit", asks first). A new
   conversation starts with four starter prompts you can click (explain the project, find bugs, write tests,
   summarize recent changes). Finished tool steps collapse into one line (`3 langkah · Update ×2 · Bash`); click it to
   see the details. Failed or running steps stay open.
2. **History sidebar** (`Riwayat obrolan`): the conversations in the project folder, newest first, with the open one
   marked. Click one to continue it, or **+ Baru** to start a new one. Each switch opens a clean page: a new
   conversation starts empty, and a continued one shows its own messages, answers and tool cards from the start,
   under its title. Reloading the page shows only the open conversation. The search box above the list filters it
   by title, and pointing at a conversation shows ✎ (rename) and 🗑 (delete, after a confirmation; the open
   conversation can't be deleted). To hide the sidebar, use the panel button at the top left, the ‹ button next to
   **+ Baru**, or Ctrl+B (⌘B on a Mac); the choice is remembered. In a narrow window the sidebar slides in over the
   page.
3. **The conversation**: your messages are bubbles on the right, and each tool call is a card (here `Bash` with its
   command).
4. **Permission questions are cards with buttons.** Click one, press `1`, `2` or `3`, or move with ↑/↓ and press
   Enter. Choosing `3` ("Tidak", "no") opens a field for what Claude should do instead. While a question waits, the
   tab title shows 🔐.
5. **Above the message box**: what Claude is doing, for how long, and a **■ Stop** button (Esc does the same).
6. **Bottom bar**: the permission mode, model and effort selectors, the session cost (the context usage joins it
   after the first answer), and the connection status (`terhubung`, "connected"). A new effort applies from Claude's
   next request on, without restarting anything.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/gui-typing-dark.png">
  <img src="docs/images/gui-typing.png" width="100%" alt="The GUI while Claude works on the second request, with the history sidebar on the left: the answered permission card, Claude's Markdown answer with a list, a code block with a copy button and a copy button under the answer, the Selesai line with the cost, the next request as a bubble, a Read card, and above the message box the status line with a Stop button plus the waiting follow-up 'dibaca Claude setelah langkah ini: pakai assertRaises ya'.">
</picture>

*The first turn finished; Claude is working on the second request, and a follow-up is waiting.*

1. **Tool cards** show diffs in color with line numbers, and command output under the command (see the last
   screenshot). Long output is cut short, and **Lihat output lengkap** ("show full output") opens the rest.
2. **Claude's answers are rendered as Markdown** and stream in while Claude writes them (a blinking caret marks
   the end); each Claude turn starts with a "Claude" label, and `✓ Selesai` sums up each turn, as in the terminal.
   **Ulangi** ("retry") under the latest answer sends your last request again; when a turn stops on an error, a
   **Kirim ulang pesan terakhir** button offers the same.
3. **Copy buttons.** Every code block in an answer has a copy button in its top-right corner (tooltip
   `Salin kode · /copy 2`), every answer has one underneath (`Salin jawaban`), and a command card (`Bash`) shows one
   when you point at it. The copied code has no Enter at the end, so pasting it into a terminal doesn't run it yet.
4. **The message box stays usable** while Claude works, with the same rules as in the terminal: the follow-up waits
   above the box (`⏳ dibaca Claude setelah langkah ini`) until Claude reads it after the current step.
5. **Attachments.** Click 📎 left of the message box, drag files onto the page, or paste an image or a screenshot
   with Ctrl+V; pasting works wherever the cursor is, not only in the message box. Each file shows as a chip above
   the box (× removes it); images get a thumbnail. When you send, the files are saved under
   `~/.local/share/claude-code-mini/uploads/` (up to 25 MB each, cleaned up after 14 days) and Claude reads them
   with its `Read` tool, which handles images, PDFs and text. Your bubble shows the images themselves; click one to
   enlarge it.
6. **Claude's questions.** When Claude asks a multiple-choice question, it appears as a card: click an option
   (press its number, or move with ↑/↓ and press Enter or Space), tick several where the card says `boleh pilih lebih dari satu` ("pick more than one"),
   or type your own answer under `Lainnya` ("other"). Then click **Kirim jawaban** ("send answer"); a single
   question with one choice is sent as soon as you click. **Biarkan Claude memutuskan** ("let Claude decide") hands
   the choice back to Claude.
7. **Notifications.** The 🔔 button in the bottom bar turns on a soft chime plus a browser notification
   (`✓ Claude selesai`, `🔐 Claude minta izin`) for when Claude finishes or asks for permission while you are in
   another tab or window. The browser asks for permission the first time you send a message; click 🔔 to turn it
   off.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/gui-session-dark.png">
  <img src="docs/images/gui-session.png" width="100%" alt="The end of the GUI session, with the history sidebar on the left: an Update card with a colored, line-numbered diff adding the division-by-zero check to kalkulator.py, the follow-up 'pakai assertRaises ya' as a bubble, an Update card adding test_bagi_dengan_nol with assertRaises, the Bash card with four passing tests and 'Lihat output lengkap', Claude's answer, and the Selesai line with the turn cost and the session total; the bottom bar shows konteks 2% and the session cost.">
</picture>

*The end of the session: the follow-up appears where Claude read it, followed by Claude's answer and the totals.*

Keys in the GUI:

| Key | What it does |
|---|---|
| Enter / Shift+Enter | Send / new line |
| Esc | Stop Claude (same as the Stop button) |
| Shift+Tab | Switch the permission mode |
| Tab | Pick the `/command` or `@path` suggestion shown while typing |
| ↑ in the empty message box | Bring back the last message you sent |
| Ctrl+B (⌘B on a Mac) | Show or hide the history sidebar |
| Ctrl+Shift+G (⌘⇧G on a Mac) | Show or hide the **Perubahan** (changes) panel |
| Ctrl+V with an image or file copied | Attach it (anywhere on the page) |
| Ctrl+Shift+V | Paste a long text inline instead of attaching it as a `.txt` file (pastes of 32 KB or more become files) |
| 1 / 2 / 3 | Answer the permission question on screen, or pick an option in Claude's question card |
| ↑ / ↓, then Enter or Space | Move between the options of a permission or question card and pick one |
| ↑ / ↓ in the **Aksi** menu, Esc | Move between project actions; Esc closes the menu and returns to the button |

Everything else, such as `!command`, `@file`, `# note`, `/goal`, `/tasks`, `/model` or `/copy 2`, is typed into the
message box as in the terminal. Conversations from the GUI and the terminal are stored in the same place, so you can
continue them either way. To stop, choose **⋯ → Keluar**, type `/exit`, or press Ctrl+C in the terminal. Reloading the
page or opening a second tab does not interrupt anything.

### Parallel conversations

The GUI can run several conversations at once, each with its own Claude process. While Claude is working (or a
background task is running), **+ Baru** asks where to open a new conversation next to it: **Di folder yang sama**
("in the same folder") or **Di worktree terpisah** ("in a separate worktree", its own folder and `ccm/paralel-…`
branch, so the two can't overwrite each other's files). Clicking an old conversation in the history opens it next to
the running one, instead of asking to stop it. When nothing is running, both behave as
before and simply switch.

The sidebar then shows **Sedang berjalan** ("running") above the history, with each open conversation and its state:
a blue pulsing dot while Claude works (`sedang bekerja`), amber when it waits for you (`menunggu jawabanmu`), grey
when it is ready (`siap`), plus background tasks and cost. Click one to switch; ✕ closes it (its Claude process
stops, the conversation stays in the history). The sidebar button shows how many are open and turns amber when
another conversation waits for you, and a toast (plus a notification when 🔔 is on) tells you when another
conversation finishes or asks for permission. Each conversation keeps its own model, mode, effort and unsent text.

Up to 8 conversations can be open. `--budget` caps the **total** of all of them (closed ones included): the bottom
bar shows `this conversation · semua $…` ("all"), and once the total is used up, running turns stop and new messages
are refused. `/exit`, **⋯ → Keluar** or Ctrl+C in the terminal closes all of them, and the terminal prints how to continue
each one.
In the terminal, `/paralel <task>` runs another task at the same time as a background `claude-code-mini -p` run
(add `--worktree` for its own folder and branch). The toolbar shows `⧉ 1 paralel` while it runs and tells you when it
is done; `/paralel` lists the runs, `/paralel 2` shows a result and the `--resume` command to continue that
conversation interactively, and `/paralel stop 2` stops one. Nobody can answer permission prompts in the
background, so it runs in `acceptEdits` (file edits allowed; commands only if your rules allow them). Its cost shows
in the cost dashboard and `/cost`, not in the session total in the toolbar.

> **Security.** By default the GUI server only accepts connections from the same computer, and every request must
> carry the random token printed in the terminal (the `?t=…` part of the address), so other web pages cannot drive
> it. Don't share the full address.

Use `--port 9000` for another port (the default is 8765; if it is taken, the next free one is used). On a server,
run `claude-code-mini --gui --no-browser`, connect with `ssh -L 8765:127.0.0.1:8765 user@server` from your own
computer, and open the printed address in your browser.

**From your phone or another computer.** Add `--host`:

- `--host tailscale`: reachable over [Tailscale](https://tailscale.com) (encrypted, only your own devices). The
  recommended way.
- `--host 192.168.1.5` (this computer's LAN address) or `--host 0.0.0.0` (every network): reachable on the local
  network, over plain HTTP, so only on a network you trust.

The terminal then prints an address for other devices (`Dari HP / komputer lain`), still with the token: open it on
the phone. Anyone with that address can drive Claude on this computer, including running commands, so don't share
it, and don't combine it with `--yolo`. Requests whose host name isn't this computer's (DNS rebinding) are refused;
add a Tailscale MagicDNS name with `--allow-host name.tailnet.ts.net` if you want to use it.

**Editing an earlier message.** Point at one of your messages and click ✎ (or type `/edit`). Choose whether the
files go back too; the conversation then continues from just before that message, which is back in the message
box to change and send. The original conversation stays in the history as it was (this is a new branch of it).

**Cost dashboard.** Click the cost in the bottom bar (or type `/cost`): today, 7 and 30 days and the number of
turns, a daily chart (point at or Tab to a day for its cost and turns), and the split per model and per project
folder, with a table view. It reads the local cost log on this computer, so the official bill is still the
Anthropic console.

## Everyday use

### Starting it

| Command | What it does |
|---|---|
| `claude-code-mini` | Start in the current folder |
| `claude-code-mini ~/projects/my-app` | Start in another folder |
| `claude-code-mini --model sonnet` | Pick a model: `opus` (the default), `sonnet`, `haiku`, `fable`, or a full model ID |
| `claude-code-mini --budget 5` | Stop once the session has cost $5 |
| `claude-code-mini --on-limit otomatis` | On an API limit, wait for the reset and continue automatically (`manual`, `tanya` = ask, the default) |
| `claude-code-mini --mode plan` | Plan first; Claude changes nothing until you approve the plan |
| `claude-code-mini -c` | Continue the last conversation in this folder |
| `claude-code-mini -r` | Pick an older conversation to continue |
| `claude-code-mini -p "explain this repo"` | One-shot: answer, then exit (for scripts and CI) |
| `claude-code-mini -p "/goal all tests pass (pytest -q exits 0), at most 20 turns"` | Keep working until the condition is met |
| `claude-code-mini --gui` | The same, in your browser |
| `claude-code-mini --worktree my-feature` | Work in a separate git worktree on branch `ccm/my-feature` (the same name later continues it) |
| `claude-code-mini --help` | All options |

### Inside a session

| Key or command | What it does |
|---|---|
| `?` or `/help` | Show help |
| `!git status` | Run a shell command; its output goes to Claude with your next message |
| `@src/app.py` | Attach a file or folder (Tab completes paths); an image or PDF is handed to Claude to read |
| Ctrl+V (Alt+V in Windows Terminal) | Paste the image on your clipboard as an attachment, shown as `[Gambar #1]` in your message. Without an image it pastes the clipboard text |
| Drag an image or PDF into the terminal | Attach it (delete the `[Gambar #1]` text to drop it again) |
| `# always use pytest` | Save a note to `CLAUDE.md` (project memory) |
| Shift+Tab | Cycle the permission mode: default → acceptEdits → plan |
| Enter while Claude works | Send a follow-up message mid-turn; Claude reads it after the current step. Commands wait until the turn ends |
| Esc or Ctrl+C | Stop Claude while it is working |
| `\` at the end of a line, then Enter | New line (multi-line message) |
| ↑ / ↓ | Your earlier messages |
| `/tasks`, `/stop 2` | Watch or stop background agents and commands |
| `/goal <condition>` | Keep working until the condition is met (`/goal` shows status, `/goal clear` cancels) |
| `/copy`, `/copy 2` | Copy Claude's last answer, or code block 2 (see [Copying answers and commands](#copying-answers-and-commands)) |
| `/export`, `/export notes.md` | Save this conversation as a Markdown file in the project folder |
| `/effort high` | Change how hard Claude thinks from the next request on: `low`, `medium`, `high`, `xhigh`, `max`, or `auto` (the model's default) |
| `/rewind` | Restore files to how they were before an earlier prompt |
| `/diff`, `/diff turn`, `/diff branch`, `/diff stat` | Show changes: not yet committed, made by the last turn, the whole branch, or only the file list (add file names to narrow it) |
| `/edit` | Pick an earlier message: the conversation (and, if you want, the files) goes back to before it, and the message is put back to edit and resend. The original stays in the history |
| `/pr watch`, `/pr watch 12`, `/pr watch stop` | Watch the CI of this branch's (or PR 12's) pull request; on a failure Claude gets the log and fixes it (up to 3 times) |
| `/paralel <task>`, `/paralel --worktree <task>`, `/paralel`, `/paralel 2` | Run another task in the background at the same time (optionally in its own worktree), list the runs, show a result |
| `/commit`, `/commit <message>` | Commit all changes; without a message Claude (Haiku) writes one from the diff for you to approve or edit |
| `/pr` | Commit what is left, push, and open a GitHub pull request with a title and description Claude writes (needs `gh`) |
| `/run`, `/run test` | List or run the project actions from `.claude-code-mini.json` / `t3.json`; the output goes to Claude |
| `/limit`, `/limit otomatis`, `/limit manual`, `/limit tanya`, `/limit batal`, `/limit sekarang` | What happens on an API limit: continue automatically at reset, continue yourself, or ask each time (remembered); stop waiting; or try again now |
| `/worktree`, `/worktree remove <name>`, `/worktree prune` | List the repo's worktrees, remove one (its branch is kept), or clean up records of deleted folders |
| `/resume`, `/clear` | Switch to an older conversation (`/resume ID` goes straight to one), or start a fresh one |
| `/model`, `/mode`, `/status`, `/cost`, `/context` | Model (with a list of models and prices), permission mode, session info, cost (this session, today, 7 and 30 days), context usage |
| `/mcp` | The MCP servers of this project (from `.mcp.json`) and their status |
| `/permissions`, `/permissions hapus 2` | The saved permission rules, numbered; revoke rule 2 ("hapus" = remove) and Claude is asked again |
| `/add-dir ../shared-lib` | Let Claude work in another folder too, until claude-code-mini is closed |
| `/rename Fix login` | Rename this conversation (the name shown by `/resume` and in the GUI sidebar) |
| `/memory`, `/memory edit`, `/memory add <note>` | The memory files (`CLAUDE.md`) Claude reads; open one in your editor; add a note |
| `/statusline <command>`, `/statusline off` | Your own status line under the prompt: the first line of a command's output, which gets the session info as JSON on stdin |
| `/vim`, `/vim off` | Vim keys in the message field (`-- INSERT --` / `-- NORMAL --` in the toolbar) |
| Ctrl+D, `/exit` (or Ctrl+C twice) | Quit |

Other Claude Code commands, such as `/compact` and `/init`, and your own `.claude/commands/*.md` are passed through
to Claude Code.

**When Claude asks you something.** Sometimes Claude needs a decision only you can make, such as which database to
use. It then shows a question with numbered options (`❓ Claude bertanya`, "Claude asks"). Move the `❯` marker with
↑/↓ and press Enter; when the question allows more than one answer, Space ticks options (`[x]`) and Enter sends
them. Typing works too: a number, several numbers like `1,3`, or your own answer. Esc or Ctrl+C cancels. Set
`CCMINI_NO_ARROWS=1` for the plain typed prompt. In `-p` mode, with nobody to ask, Claude is told to choose itself and say what it assumed.

**A bell when Claude needs you.** When a turn has run for at least 30 seconds, the terminal beeps once when Claude
finishes or asks a question, in case you switched to another window. Set `CCMINI_NO_BELL=1` to turn it off.

**Pasting images.** Take a screenshot to the clipboard (macOS: Ctrl+⌘+Shift+4; Windows: Win+Shift+S), then press
Ctrl+V at the prompt (Alt+V in Windows Terminal, where Ctrl+V belongs to the terminal). The image is saved as an
attachment and `[Gambar #1]` ("image #1") appears in your message; type your question around it and press Enter.
Dragging an image file into the terminal does the same. Over SSH the server cannot see your computer's clipboard:
use `@path` for a file on the server, or the GUI through an SSH tunnel. On Linux this needs `wl-paste` or `xclip`.

### Git: review, commit, pull request

claude-code-mini keeps track of what each turn changed. Before a turn it takes a snapshot of the folder with git (a
temporary index, so your staging area and history are never touched; files in `.gitignore` are skipped), and after the
turn it compares. When something changed you see a line like:

```
📝 2 file berubah +6 −1 · kalkulator.py, test_kalkulator.py · /diff turn untuk detail · /commit untuk commit
```

- `/diff turn` shows the diff of that turn only, even if the folder already had other uncommitted edits.
- `/diff` shows everything not committed yet, `/diff branch` everything since the branch left `main`/`master`.
  Add file names to narrow it (`/diff turn src/app.py`) or `stat` for the file list only.
- `/commit` stages everything (`git add -A`) and commits. Without a message, a small, cheap model (Haiku) writes one
  from the diff in the style of your recent commits; you approve it (Enter), edit it (`e`) or cancel (`n`). Its cost
  shows up in `/cost`.
- `/pr` commits what is left, creates a branch `ccm/<title>` if you are on `main`, pushes it, and opens a pull request
  with `gh pr create`. Claude writes the title and description and you approve them before anything is pushed. Local
  `main` is then reset to `origin/main` (its commits moved to the new branch), and when the branch already has an open
  pull request, `/pr` just pushes the new commits to it.

In the GUI, the ⎇ button in the top bar (Ctrl+Shift+G) opens the **Changes** panel with the three views, a diff per
file, and Commit, Buat PR and "Review oleh Claude" buttons. Click a line number in a diff to put a reference such as
`` `src/app.py:42` `` in your message, then tell Claude what to do with that line. Each turn that changed files also
gets a card with **Lihat perubahan** and **Commit**.

If a snapshot takes more than 3 seconds (a huge folder that is not in `.gitignore`), the per-turn summary turns itself
off for that session; `/diff` keeps working. Set `CCMINI_NO_TURN_DIFF=1` to turn it off entirely.

**Worktrees.** `claude-code-mini --worktree my-feature` creates a git worktree under
`~/.local/share/claude-code-mini/worktrees/` on a new branch `ccm/my-feature` and starts the session there. Your
main checkout is not touched, so you can run two sessions on the same repo side by side. Running the same command
again continues that worktree. When you are done, `/pr` opens a pull request from it, or merge the branch yourself.
`/worktree` lists the repo's worktrees with their branch and state, `/worktree remove <name>` removes one (asking first
when it has uncommitted changes; the branch is kept), and `/worktree prune` cleans up records of deleted folders.

**Project actions.** Put the commands you run often in `.claude-code-mini.json` at the root of the repo:

```json
{
  "scripts": [
    { "name": "Setup", "command": "pip install -r requirements.txt", "runOnWorktreeCreate": true },
    { "name": "Test", "command": "pytest -q" },
    { "name": "Lint", "command": "ruff check ." }
  ]
}
```

`/run` lists them and `/run test` (or `/run 2`) runs one; like `!command`, the output goes to Claude with your next
message. In the GUI they are in the ▶ Aksi menu. Actions with `"runOnWorktreeCreate": true` run once when
`--worktree` creates a new worktree. A `t3.json` from T3 Code uses the same format and is read when there is no
`.claude-code-mini.json`.

### Copying answers and commands

Selecting a command with the mouse often picks up the padding and broken lines of the screen. Instead, every code
block in Claude's answers gets a number, shown under it in the terminal as a dim `📋 /copy 2`:

- `/copy 2` copies code block 2, exactly as Claude wrote it.
- `/copy` copies Claude's whole last answer (as Markdown).

Both work while Claude is still working, and the numbers stay the same for the whole session, even after `/clear`.
On your own computer the text goes straight to the clipboard: `pbcopy` on macOS, the Windows clipboard, or
`wl-copy`, `xclip` or `xsel` on Linux. Over SSH it is sent to your terminal as an OSC 52 sequence, which many
terminals turn into a copy (for example Windows Terminal, kitty, WezTerm, and iTerm2 once clipboard access is allowed
in its settings). Whether that worked can't be checked, so the text is then also printed plainly between two lines,
ready to select with the mouse.

In the GUI, use the copy buttons on code blocks, answers and command cards, or type `/copy` or `/copy 2` in the
message box.

### Permission modes

| Mode | Toolbar | What Claude may do without asking |
|---|---|---|
| `default` | `? tanya dulu sebelum edit & command` ("ask before edits and commands") | Only read |
| `acceptEdits` (the starting mode) | `⏵⏵ auto-terima edit` ("accept edits automatically") | Read, and edit files in the project |
| `plan` | `⏸ plan mode` | Only read and plan. You then approve the plan with `1` (start, accepting edits), `2` (start, asking before each edit) or `3` (keep planning) |
| `bypassPermissions` (`--yolo`) | `⚠ YOLO: tanpa izin` ("no permission") | Everything. Use it only in a disposable sandbox |

Shift+Tab cycles through the first three; `--mode` picks the starting mode. Commands you allowed with `2` are
remembered per project in `.claude/settings.local.json`.

### Scripts and CI

`-p` runs one prompt and exits. A permission question it cannot ask (no terminal) counts as "no".

Piped input is sent after the prompt, and `--output-format json` prints one JSON object on stdout (the answer,
cost, session ID, exit code and, on failure, the reason) while Claude's activity goes to stderr:

```bash
git diff | claude-code-mini . -p "review these changes"
cat task.txt | claude-code-mini . -p -
claude-code-mini . -p "summarize the README" --output-format json | jq -r .result
```

Exit codes:

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Error, budget exhausted, a permission prompt with no terminal to answer it, missing API key, the engine failed to start, or a background task that was still running when the wait ran out |
| `3` | A `/goal` is unfinished, was refused, or was dropped after an error |
| `130` | Interrupted with Ctrl+C |

If Claude starts background tasks, `-p` waits for them (and for Claude's follow-up) before it exits, for at most
30 minutes; set `CCMINI_BG_TIMEOUT` (seconds, `0` = no limit) to change that. An empty `-p ""` is an error.

## What the Indonesian labels mean

| On screen | Meaning |
|---|---|
| `Terhubung` · `terhubung` | Connected |
| `Claude minta izin` | Claude asks for permission |
| `Ya` · `Tidak` | Yes · No |
| `jangan tanya lagi untuk …` | Don't ask again for … |
| `beri tahu Claude harus bagaimana` | Tell Claude what to do instead |
| `Pilih [1/2/3, Enter=1]` | Choose (Enter = 1) |
| `Aturan ditambahkan` | Rule added |
| `Membaca 16 baris` | Read 16 lines |
| `Ditambah 1 baris, dihapus 1 baris` | 1 line added, 1 removed |
| `Tersimpan` | Saved |
| `… +13 baris` | 13 more lines (hidden on screen; Claude gets them) |
| `Berpikir…`, `Menyusun…`, `Menimbang…` | Claude is working ("thinking", "composing", "weighing"; the word changes) |
| `esc untuk berhenti` | Esc to stop |
| `ketik pesan susulan…` | Type a follow-up message… |
| `dibaca Claude setelah langkah ini` | Claude reads it after this step |
| `setelah giliran selesai` | After the turn ends |
| `Dihentikan oleh user` | Stopped by you |
| `Kena limit` · `reset 14:05` · `lanjut otomatis` | Hit an API limit · resets at 14:05 · continues automatically |
| `Selesai · 5 langkah · 6.7 detik · ↓ 493 token · biaya · total sesi` | Done · 5 steps · 6.7 seconds · 493 output tokens · cost of this turn · session total |
| `auto-terima edit` | Accept edits automatically |
| `konteks 2%` | 2% of the context window used |
| `? untuk bantuan` | ? for help |
| `Total biaya · Lanjutkan nanti dengan:` | Total cost · Continue later with: |
| `Percakapan baru` · `Bantuan` · `Keluar` · `Kirim` | New conversation · Help · Quit · Send (GUI buttons) |
| `Apa yang mau dikerjakan?` | What do you want to work on? (GUI start page) |
| `Hari ini` · `Kemarin` · `7 hari terakhir` · `Lebih lama` | Today · Yesterday · Last 7 days · Older (history groups) |
| `Tema: gelap` · `terang` · `ikuti sistem` | Theme: dark · light · follow the system |
| `📝 2 file berubah` · `/diff turn untuk detail` | 2 files changed · details with /diff turn |
| `Perubahan` · `Giliran terakhir` · `Belum masuk commit` · `Branch` | Changes · Last turn · Not committed yet · Whole branch (GUI panel) |
| `Lihat perubahan` · `Buat PR` · `Review oleh Claude` | View changes · Create PR · Review by Claude |
| `Pesan commit` · `Ubah teksnya…` · `Batal` | Commit message · Edit the text… · Cancel |
| `▶ Aksi` · `Aksi proyek` | Actions · Project actions (`/run`) |
| `Sedang berjalan` · `sedang bekerja` · `menunggu jawabanmu` · `siap` | Running · working · waiting for you · ready (parallel conversations) |
| `↑↓ pindah · Enter pilih` · `spasi centang` | ↑↓ move · Enter picks · Space ticks |
| `Langsung ke kolom pesan` | Skip to the message box (keyboard link) |
| `tempelan-1.txt` · `[Lampiran #1]` | Pasted text saved as a file · attachment #1 |
| `[Gambar #1]` · `ditempel dari clipboard` | [Image #1] · pasted from the clipboard |
| `Semua beres.` · `masalah perlu diperbaiki` | All good. · problems to fix (`--doctor`) |
| `Lihat output lengkap` | Show full output |
| `Salin kode` · `Salin jawaban` · `Salin command` · `Disalin` | Copy code · Copy answer · Copy command · Copied (GUI) |
| `Riwayat obrolan` · `Cari percakapan…` · `Tidak ada percakapan yang cocok` | Chat history (GUI sidebar) · Search conversations… · No matching conversation |
| `Ganti nama` · `Hapus` | Rename · Delete (GUI sidebar) |
| `Lampirkan file` · `Lampiran dari user (baca dengan tool Read)` | Attach a file · Attachments from the user (read them with the Read tool) |
| `Claude selesai` · `Claude minta izin` | Claude is done · Claude asks for permission (GUI notifications) |
| `❓ Claude bertanya` · `Jawab` · `Lainnya` | Claude asks · Answer · Other (your own answer) |
| `Kirim jawaban` · `Biarkan Claude memutuskan` | Send answer · Let Claude decide (GUI) |
| `Effort diganti ke high` · `bawaan model` | Effort changed to high · the model's default |
| `Percakapan disimpan ke …` | The conversation was saved to … (`/export`) |
| `Versi baru claude-code-mini tersedia. Update dengan: claude-code-mini --update` | A new version is out; update with `claude-code-mini --update` |
| `clipboard tidak tersedia di sini, blok teks di bawah ini dengan mouse` | No clipboard here; select the text below with the mouse |

## Changing your API key

To replace your API key, for example to rotate it or after it leaked, create a new key on the
[API keys](https://platform.claude.com/settings/keys) page and run:

```bash
claude-code-mini --set-key
```

```text
API key sekarang: sk-ant-…a1b2 (~/.config/claude-code-mini/api_key)
Buat key baru di https://platform.claude.com/settings/keys (awalnya sk-ant-…).
Tempel API key baru (tidak tampil di layar; Enter kosong = batal):
→ Mengecek key ke Anthropic …
✓ Key diterima Anthropic
✓ API key baru disimpan: sk-ant-…c3d4 (~/.config/claude-code-mini/api_key)
  claude-code-mini langsung memakai key baru, juga di terminal yang sudah terbuka.
  claude-code-mini (atau GUI) yang sedang jalan masih memakai key lama sampai ditutup dan dibuka lagi.
  Sudah dicoba dan jalan? Hapus key lama (sk-ant-…a1b2) di https://platform.claude.com/settings/keys
```

Keys are only ever shown masked: the `sk-ant-` prefix and the last 4 characters, enough to recognize them on the API
keys page. What happens:

1. The new key is checked with Anthropic first. A key that Anthropic rejects (`Key ditolak Anthropic (401)`) is not
   saved, and the old one stays in use. An empty Enter cancels.
2. The new key replaces the old one where the installer saved it: `~/.config/claude-code-mini/api_key` on macOS
   and Linux, the user environment variable `ANTHROPIC_API_KEY` on Windows.
3. Terminals that are already open still carry the old key in their environment. claude-code-mini notices that it
   is a replaced key (it remembers a SHA-256 fingerprint of old keys, never the keys themselves) and uses the new
   one, so you don't have to open new terminals. A claude-code-mini that is running, including the GUI, keeps the
   old key until you restart it.
4. If your `~/.zshrc` or `~/.bashrc` still has a hand-written `export ANTHROPIC_API_KEY=…` line (from an older
   manual install), it offers to replace that line with one that loads the saved key, so other programs get the new
   key too.

Once the new key works, delete the old key on the [API keys](https://platform.claude.com/settings/keys) page.

For scripts, `--set-key` reads the key from its input when it isn't run in a terminal, for example
`claude-code-mini --set-key < new-key.txt`.

## Update and uninstall

To update to the newest version, run:

```bash
claude-code-mini --update
```

It downloads the latest `claude-code-mini.py` from GitHub into the install folder, then updates the libraries
(including the Claude Code engine) as `--setup` does. On Windows, close the other claude-code-mini windows first.
You don't have to remember to check: about twice a day the app looks at GitHub in the background, and when a newer
version is out it says so when it starts (`⬆ Versi baru claude-code-mini tersedia. Update dengan:  claude-code-mini
--update`) and in a strip at the top of the GUI, with a button that copies the command. Set
`CCMINI_NO_UPDATE_CHECK=1` to turn the check off.

Running the [installer command](#install-in-one-command) again works too.

Installed by hand from a clone? `--update` updates the installed command but not your clone. To keep both in step,
run these in the folder you cloned instead. On macOS and Linux:

```bash
git pull && python3 claude-code-mini.py --setup
```

On Windows (close any other claude-code-mini windows first, because Windows cannot replace files that are in use):

```powershell
git pull; py claude-code-mini.py --setup
```

`claude-code-mini --setup` on its own only updates the libraries, for example to get the newest Claude Code engine
bundled with `claude-agent-sdk`.

To uninstall on macOS and Linux:

```bash
rm -f ~/.local/bin/claude-code-mini ~/.claude-code-mini_history
rm -rf ~/.local/share/claude-code-mini ~/.config/claude-code-mini
```

On Windows:

```powershell
Remove-Item "$HOME\.local\bin\claude-code-mini.exe*", "$HOME\.claude-code-mini_history" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$HOME\.local\share\claude-code-mini"
```

Then remove what still points to it:

- macOS and Linux: the block from `# >>> claude-code-mini >>>` to `# <<< claude-code-mini <<<` in `~/.zshrc`,
  `~/.bashrc` or `~/.bash_profile` (after a manual install: the `ANTHROPIC_API_KEY` and PATH lines you added).
- Windows: the API key, with `[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", $null, "User")`.

Delete the cloned folder too, if you made one. Conversations are stored in `~/.claude/projects/`, shared with the
official Claude Code; delete them by hand if you want to.

## Troubleshooting

Start with the self-check. It verifies the version, the libraries, the Claude Code engine, the command and your
PATH, the API key (with a free request to Anthropic) and Git, and prints the fix next to anything that is wrong:

```bash
claude-code-mini --doctor
```

```text
⚛ claude-code-mini --doctor
✓ Versi      5d6dbc3 (~/.local/share/claude-code-mini/claude-code-mini.py) · sama dengan GitHub
✓ Sistem     Darwin 25.6.0 · arm64 · Python 3.13.5 (…/venv/bin/python)
✓ Library    claude-agent-sdk 0.2.189 · rich 15.0.0 · prompt_toolkit 3.0.53
✓ Mesin      Claude Code 2.1.332 (bawaan claude-agent-sdk)
✓ Perintah   ~/.local/bin/claude-code-mini (ada di PATH)
✓ API key    sk-ant-…a1b2 (tersimpan) · diterima Anthropic
✓ Git        terpasang

✓ Semua beres.
```

`✓` is fine, `!` is a warning, `✗` needs fixing; the line after `→` is the command to run. When you ask someone for
help, send them this output (the key is masked). `claude-code-mini --version` prints the versions on one line.

For a bug report, `claude-code-mini --doctor --bundle` also saves that output, the event log
(`~/.local/share/claude-code-mini/logs/`: start, connection, errors, turn results; never your messages) and your
`prefs.json` to a zip file in the current folder, with API keys masked and your home folder written as `~`.

| Symptom | Cause and fix |
|---|---|
| `claude-code-mini: command not found`, or on Windows `The term 'claude-code-mini' is not recognized…` | The terminal was opened before the installation: open a new one, or run `source ~/.zshrc` (or `~/.bashrc`). After a manual install, `~/.local/bin` may not be on your PATH yet ([step 5](#step-5-put-the-command-on-your-path)). |
| Installer: `Key ditolak Anthropic (401)` ("Anthropic rejected the key") | The key is mistyped, was deleted, or belongs to another workspace. Create a new one ([step 3](#step-3-create-an-anthropic-api-key)) and paste it again. |
| Installer: `Key belum bisa dicek` ("the key couldn't be checked yet") | The installer couldn't reach `api.anthropic.com` (no internet, a proxy or a firewall). The key is saved anyway; check your connection before starting. |
| `Jalankan installer ini dengan bash` ("run this installer with bash") | The script was piped into `sh`. Use `… \| bash`, exactly as shown. |
| Windows: `running scripts is disabled on this system` | That happens when you run the downloaded `install.ps1` file directly. Use the `irm … \| iex` line, or `powershell -ExecutionPolicy Bypass -File install.ps1`. |
| `ANTHROPIC_API_KEY belum di-set.` ("not set") | No key is saved yet. Save one with `claude-code-mini --set-key` ([step 6](#step-6-save-your-api-key)). |
| An error about an invalid API key | The key is mistyped or was deleted. Create a new one ([step 3](#step-3-create-an-anthropic-api-key)) and save it with `claude-code-mini --set-key`. |
| An error saying your credit balance is too low | Add credit in the Claude Console's billing settings. |
| `✗ Dihentikan: Claude memakai auth '…', bukan ANTHROPIC_API_KEY.` ("stopped: Claude uses auth '…', not ANTHROPIC_API_KEY") | The engine is logged in another way, so claude-code-mini stops on purpose to keep your subscription out of it. Make sure `ANTHROPIC_API_KEY` is set in this terminal. |
| `✗ Butuh Python 3.10 atau lebih baru` ("needs Python 3.10 or newer") | Install a newer Python ([step 2](#step-2-install-python-and-git)) and run `--setup` with it. |
| `✗ Gagal membuat virtualenv` ("failed to create the virtualenv"), or an error about `ensurepip` | Ubuntu/Debian: `sudo apt install -y python3-venv`, then run `--setup` again. |
| `✗ pip install gagal` ("pip install failed") | Check your internet or proxy access to PyPI, then run `--setup` again. On Windows with `Access is denied`: close other claude-code-mini windows first. |
| `✗ Mesin Claude Code gagal start` ("the Claude Code engine failed to start") | Check access to `api.anthropic.com` and that the key is valid, then update with `--setup`. The engine's own message is printed above. |
| `⚠ Rate limit: …` | Your account's API rate limit was reached. Wait a moment, or check your limits in the Claude Console. |
| `python` opens the Microsoft Store (Windows) | Use `py`, and install Python if needed ([step 2](#step-2-install-python-and-git)). |
| Codes like `←[32m`, or a broken-looking prompt (Windows) | Run it in Windows Terminal, not in the local terminal of MobaXterm or the separate Git Bash (mintty) window. |
| Windows: `irm: command not found` and `iex: command not found` | The Windows line was typed into a bash terminal (MobaXterm, Git Bash, Cygwin). Open PowerShell (Windows key, type `PowerShell`) and run it there. The macOS/Linux line, run in such a terminal, says the same. |
| Activity lines show `PowerShell(…)` instead of `Bash(…)` (Windows) | Git for Windows is not installed: `winget install -e --id Git.Git`, then open a new terminal. |
| Alt+Enter doesn't add a new line | End the line with `\` and press Enter. (In Windows Terminal, Alt+Enter switches to full screen.) |

The [full tutorial](docs/TUTORIAL.en.md#18-troubleshooting) lists more cases.

## Full tutorial

The complete guide covers everything above in more depth, plus background agents, `/goal`, plan mode, CI usage,
per-project configuration, running on a server over SSH, and every option, command and key:

- **[English](docs/TUTORIAL.en.md)**
- **[Bahasa Indonesia](docs/TUTORIAL.md)**

## How it works

claude-code-mini is a UI and control layer on top of the Python
[`claude-agent-sdk`](https://pypi.org/project/claude-agent-sdk/), which bundles the Claude Code engine:

```text
you ─▶ claude-code-mini ─▶ Claude Agent SDK ─▶ Claude Code engine ─▶ Anthropic API
       (UI, permissions,   (Python library)    (bundled with the SDK)
        status, cost)
```

It only reads project-level settings (`CLAUDE.md`, `.claude/settings.json`, `.claude/settings.local.json` and
`.claude/commands/`). Claude Code stores the conversations in `~/.claude/projects/`.

Used on macOS and Ubuntu 26.04 (Python 3.13 and 3.14) with claude-agent-sdk 0.2.178 and 0.2.179 (Claude Code engine
2.1.318 and 2.1.319). The automated tests also run on Windows Server 2025, which shares its build with Windows 11
24H2 (see [Tests](#tests)).

## Developing

`claude-code-mini.py` is still one file, the one the installer and `--update` download, but it is **built** from
`src/`: numbered Python parts that are joined in order, and the GUI as plain `src/gui/page.html`, `style.css` and
`app.js` that are inlined into the page string. Edit the files in `src/`, then rebuild and commit both:

```bash
python tools/build.py           # writes claude-code-mini.py from src/
python tools/build.py --check   # what CI runs: fails when claude-code-mini.py and src/ differ
```

| Part | Contents |
|---|---|
| `00_bootstrap.py` | installing dependencies, `--setup`, `--update`, `--set-key`, `--doctor` |
| `10_core.py`, `20_input.py` | imports and constants, update check, copying, `/goal`, background tasks; arrow-key menus and the prompt |
| `24_ui_view.py`, `26_ui_goal.py`, `27_ui_perms.py`, `28_ui_input.py`, `30_ui.py` | the terminal UI: `class UI` in `30_ui.py` (rendering SDK messages, toolbar, typing while Claude works) built from mixins for tool views, `/goal`, permissions and questions, and input features |
| `32_settings.py` | `--user-settings`, the memory files for `/memory`, the custom status line, vim mode |
| `40_sessions.py`, `45_turns.py`, `60_session.py` | saved conversations, turns and costs, the session loop |
| `50_git.py`, `55_commands.py`, `56_commands_more.py` | git, `/pr`, `/paralel`, `/edit`, worktrees, project actions; the slash command registry (one `@command` handler per command) and engine options; `/memory`, `/statusline`, `/vim` |
| `70_gui_head.py`, `71_gui_fonts.py`, `gui/` | the GUI's fonts, page, styles and script |
| `80_gui_render.py`, `81_gui_web.py`, `82_gui_server.py` | the GUI in Python: HTML rendering, attachments and clipboard; `WebUI` and the event stream; the HTTP server, parallel conversations and `run_gui` |
| `90_main.py` | command-line options and `main()` |

## Tests

Every push to `main` and every pull request runs the tests in GitHub Actions on Windows, Ubuntu and macOS, plus the
oldest supported Python (3.10) on Ubuntu ([workflow](.github/workflows/tests.yml)). The end-to-end tests run the real
Claude Code engine against a small local fake of the Messages API ([`tests/fakeapi.py`](tests/fakeapi.py)), so they
need no API key and cost nothing. They cover `--setup`, `-p` mode and its exit codes, the interactive UI in a
pseudo-terminal (permission prompts, arrow-key menus with real ↑/↓ key presses, typing while Claude works, Esc,
Shift+Tab, `!command`, `@file` and `/paralel`), and the
GUI over HTTP, including the per-turn changes panel and parallel conversations. Unit tests cover the git commands
(`/diff`, `/commit`, `/run`, `--worktree`) against throwaway repositories. On Windows they also check a run without Git Bash.

The installers are tested the same way. `install.sh` and `install.ps1` run in a pseudo-terminal, where the test
types text that isn't a key, a key the fake API rejects, and then a valid one. The test then runs the installed
command with only what the installer saved, and runs the README one-liner (`curl … | bash` or `irm … | iex`) as an
update. `install.sh` is also run on fresh Ubuntu 22.04 and 26.04 containers that have no Python: as root it installs
Python with `apt-get`, and as a user without sudo with uv.

To run them yourself, after `--setup`:

```bash
python3 -m venv .venv && .venv/bin/pip install pyte ptyprocess
.venv/bin/python tests/e2e.py
.venv/bin/python tests/gui.py
.venv/bin/python tests/install.py
~/.local/share/claude-code-mini/venv/bin/python tests/unit.py
```

On Windows, install `pyte pywinpty` instead, and use `.venv\Scripts\python` and
`%USERPROFILE%\.local\share\claude-code-mini\venv\Scripts\python.exe`. The tests give the app its own `HOME` inside
`test-out/`, so your prompt history and conversations are left alone. On Windows, `tests/install.py` only runs in CI
(or with `--force`), because the installer writes to your user environment variables.

The GUI screenshots in this README are generated, not taken by hand: `.venv/bin/python tests/screenshots.py` runs a
scripted demo session against the fake API (no API key) and photographs it with headless Chrome in both themes.

## Notes

- API usage is billed to the Anthropic account that owns the key. Use `--budget` to cap a session.
- `--yolo` lets Claude run any command without asking. Use it only in a disposable sandbox.
- The terminal screenshots in this README come from a real session with Claude Sonnet, recorded with
  `tests/terminal_screenshots.py --real` (it costs a few cents); only the project folder's path was replaced with a
  generic one. The GUI screenshots show a scripted demo session (`tests/screenshots.py`, no API key).
- Use of Claude is subject to [Anthropic's terms](https://www.anthropic.com/legal/commercial-terms).
- The logo is an atom drawn for this project: three orbits, one nucleus and three electrons in a 120° rotational
  symmetry, flat and two-tone like the rest of the GUI. It is the app icon ([`docs/images/logo.svg`](docs/images/logo.svg)),
  the mark in the GUI's top bar and start page, and `⚛` in the terminal banner (`✻` still marks what Claude itself
  is doing, such as `✻ Berpikir…`).
- The GUI was audited against [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)'s
  priority rules: text contrast of at least 4.5:1 in both themes, a screen-reader status region that announces when
  Claude finishes or asks for permission, the conversation as a `log`, `/command` and `@file` suggestions as a
  listbox, focus that moves into and back out of menus and the image preview, IME-safe Enter (Japanese, Korean and
  Chinese input), errors that stay until you close them, SVG icons instead of emoji, readable line length, tabular
  numbers, every Claude turn labelled "Claude" with an **Ulangi** ("retry") button, and a layout without sideways
  scrolling at 390 px.
- The GUI follows the visual rules (Part B) of
  [ai-design-skills](https://github.com/imransetiadi/ai-design-skills). It embeds the
  [Geist and Geist Mono](https://github.com/vercel/geist-font) typefaces (SIL Open Font License 1.1, subset to
  Latin and UI symbols and served by the local GUI server, so it works offline) and icons from
  [Phosphor](https://phosphoricons.com) (MIT).

## License

Licensed under the [Apache License 2.0](LICENSE). Copyright 2026 Imran Setiadi.
