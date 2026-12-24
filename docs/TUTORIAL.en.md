# CodeBoy: The Complete Tutorial

**English** · [Bahasa Indonesia](TUTORIAL.md)

This guide takes you from zero to the advanced features: background agents, `/goal`, and one-shot mode for scripts
and CI. The examples come from real sessions on macOS and Ubuntu 26.04. Windows 11 users: see sections 2.3 and
3.5.

> **About the language:** the app's interface is in English by default, and the screen examples in this tutorial
> show it that way. Prefer Bahasa Indonesia? See [section 3.6](#36-language).

> In a hurry? Sections 2–4 are enough to get started (about 10 minutes). Read the rest as you go.

## Contents

1. [Getting to know it](#1-getting-to-know-it)
2. [Prerequisites](#2-prerequisites)
3. [Installation](#3-installation)
   - [3.6 Language](#36-language)
   - [3.7 The desktop app](#37-the-desktop-app-a-clickable-icon)
   - [3.8 The app with its own window](#38-the-app-with-its-own-window)
4. [Your first session](#4-your-first-session)
5. [Reading the screen](#5-reading-the-screen)
6. [Permissions and permission modes](#6-permissions-and-permission-modes)
7. [Typing messages](#7-typing-messages)
8. [Controlling Claude while it works](#8-controlling-claude-while-it-works)
9. [Managing conversations](#9-managing-conversations)
10. [Models, effort, and cost](#10-models-effort-and-cost)
11. [Background agents and commands](#11-background-agents-and-commands)
12. [/goal: keep working until it's done](#12-goal-keep-working-until-its-done)
13. [One-shot mode (-p) for scripts and CI](#13-one-shot-mode--p-for-scripts-and-ci)
14. [Claude Code built-in and custom commands](#14-claude-code-built-in-and-custom-commands)
15. [Per-project configuration](#15-per-project-configuration)
16. [Using it on an Ubuntu server over SSH](#16-using-it-on-an-ubuntu-server-over-ssh)
17. [Updating and uninstalling](#17-updating-and-uninstalling)
18. [Troubleshooting](#18-troubleshooting)
19. [FAQ](#19-faq)
20. [Git: changes, commits, pull requests, worktrees](#20-git-changes-commits-pull-requests-worktrees)
21. [Parallel conversations (GUI and terminal)](#21-parallel-conversations-gui-and-terminal)
22. [More tools: budgets, notifications, search, issues, queue](#22-more-tools-budgets-notifications-search-issues-queue)
23. [Appendix](#23-appendix)

---

## 1. Getting to know it

**CodeBoy** is a coding assistant for your terminal, your browser or its own window. It runs the Claude Code engine (through the
[Claude Agent SDK](https://pypi.org/project/claude-agent-sdk/)), with a few differences:

- **It always uses an API key** (`ANTHROPIC_API_KEY`), so you pay per use through the Claude Console. If the Claude
  engine turns out to be using another login (for example a Claude Pro/Max subscription), CodeBoy stops
  immediately so the usage is never billed to a subscription.
- **The interface speaks two languages.** English by default; switch to Bahasa Indonesia with `/language id`
  (once; it is remembered, for the terminal and the GUI separately). See [section 3.6](#36-language).
- **It is a single Python file.** Its libraries go into a private virtualenv, with no sudo and no global pip.

> **You knew it as claude-code-mini?** That was its name up to version 1.9.0. An update brings the new name and changes nothing
> else: your conversations, API key and settings stay where they are, in folders that keep the old name, and the
> `claude-code-mini` command goes on working next to `codeboy`.

Inside it, Claude can do what it does in Claude Code: read and edit files (with line-numbered diffs), run commands,
keep a todo list, use sub-agents, run agents and commands in the background, plan mode, `/goal`, `/rewind`, and
continue old conversations. Tokens, cost, and context usage are always visible.

How the pieces fit:

```text
you ─▶ CodeBoy ─▶ Claude Agent SDK ─▶ Claude Code engine ─▶ Anthropic API
       (UI, permissions,   (Python library)    (bundled with the SDK)
        status, cost)
```

## 2. Prerequisites

| Requirement | Notes |
|---|---|
| Operating system | macOS, Linux or Windows 11 (tested on macOS, Ubuntu 26.04 and Windows) |
| Python | 3.10 or newer |
| git | to get the code and to update |
| Anthropic API key | from the Claude Console (section 2.4) |
| Internet | to `api.anthropic.com`, and to PyPI during installation |

### 2.1 macOS

The Python that ships with macOS (`/usr/bin/python3`) is version 3.9, which is too old. Install a newer Python
with [Homebrew](https://brew.sh):

```bash
brew install python git
python3 --version   # must be 3.10 or newer
```

If `python3 --version` still reports 3.9, call Homebrew's Python directly: `/opt/homebrew/bin/python3` (Apple
Silicon) or `/usr/local/bin/python3` (Intel).

### 2.2 Ubuntu / Debian

```bash
sudo apt update && sudo apt install -y python3 python3-venv git
```

`python3-venv` is required on Ubuntu; without it, creating the virtualenv fails. `tmux` is optional but useful on
servers (section 16).

### 2.3 Windows 11

Open **Windows Terminal** (the default terminal on Windows 11) and install Python and Git with `winget`:

```powershell
winget install -e --id Python.Python.3.13
winget install -e --id Git.Git
```

Close and reopen Windows Terminal so that `py` and `git` are found, then check:

```powershell
py --version    # must be 3.10 or newer
git --version
```

- **Git for Windows is strongly recommended.** The Claude Code engine runs commands through Git Bash when it finds
  it. Without Git, Claude uses PowerShell, and the activity lines read `● PowerShell(…)` instead of `● Bash(…)`.
- Use the `py` command (the Python Launcher), not `python`: on a Windows without Python, `python` opens the
  Microsoft Store.
- **Windows on ARM** (e.g. Snapdragon laptops): the `claude-agent-sdk` package only bundles the Claude Code engine
  for x64. Install the x64 build of Python, or install the engine yourself with
  `irm https://claude.ai/install.ps1 | iex`. `--setup` tells you when the engine is missing.

### 2.4 Creating an API key

1. Open the [Claude Console](https://platform.claude.com) (the old address `console.anthropic.com` redirects
   there) and sign in or sign up.
2. Add credits or set up billing. The API is billed per token.
3. Open the [API keys](https://platform.claude.com/settings/keys) page, create a new key, and copy it (it starts
   with `sk-ant-`). The key is shown only once.

> Treat the API key like a password: never commit it to git, and never paste it into a chat, an issue, or a
> screenshot.

## 3. Installation

### 3.0 The fastest way: the one-command installer

The installer sets everything up and asks for your API key at the end. Have your API key ready
([section 2.4](#24-creating-an-api-key)), then run this one line. On macOS and Linux (in a terminal):

```bash
curl -fsSL https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh | bash
```

On Windows 11, in **PowerShell** (press the Windows key, type `PowerShell` or `Terminal`, and press Enter):

```powershell
irm https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.ps1 | iex
```

> **On Windows, PowerShell only.** `irm` and `iex` are PowerShell commands; in a bash terminal on Windows (the local
> terminal of MobaXterm, Git Bash, Cygwin) this line fails with `irm: command not found`. Afterwards, run
> codeboy in Windows Terminal (PowerShell, or Git Bash inside Windows Terminal), not in MobaXterm's local
> terminal or the separate Git Bash window. In WSL, use the macOS/Linux line: it installs the Linux version inside
> WSL.

When `Paste your API key` appears, paste your key and press Enter. The key is not shown on screen. The installer
checks it with Anthropic through a free request; a rejected key (`Key rejected by Anthropic (401)`) is asked for
again, up to three times, and an empty Enter skips this step. Once `codeboy is ready.` appears, open a new
terminal (on Windows, the same window is fine), go to a project folder, and run `codeboy`. Continue with
[section 4](#4-your-first-session).

The installer speaks English. For Indonesian installer messages (and an Indonesian CodeBoy afterwards), see
[section 3.6](#36-language).

What the installer does:

1. It looks for Python 3.10+. If there is none, it asks, then installs one with Homebrew (macOS), `apt-get`
   (Ubuntu/Debian, with sudo), winget (Windows), or [uv](https://docs.astral.sh/uv/) into your home folder without
   sudo. On Windows it also offers Git for Windows (see [section 2.3](#23-windows-11)).
2. It downloads `claude-code-mini.py` and runs `--setup`, as in [section 3.1](#31-get-the-code-and-install). A
   download that is cut short never replaces a working installation.
3. It puts `~/.local/bin` on your PATH: with a small block marked `# >>> claude-code-mini >>>` at the end of
   `~/.zshrc`, `~/.bashrc` or `~/.bash_profile`; on Windows, in your user PATH.
4. It saves the API key in `~/.config/claude-code-mini/api_key`, which only your account can read and which that
   block loads. On Windows, it is saved as the user environment variable `ANTHROPIC_API_KEY`.

To update to the latest version, run `codeboy --update`, or the same command again; a saved key is not
asked for again. To replace the key: `codeboy --set-key` (section 17.1). Without a terminal (CI, Docker),
the installer asks nothing and skips the API key.

Want to read the script first? Download it with `curl -fsSLO https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh`,
read it, then run `bash install.sh`. The manual steps below still work, and they explain what the installer does.

> On Windows 11, skip 3.1–3.4 and follow [section 3.5](#35-windows-11).

### 3.1 Get the code and install

```bash
git clone https://github.com/imransetiadi/claude-code-mini.git
cd claude-code-mini
python3 claude-code-mini.py --setup
```

`--setup` does everything in one go:

1. Creates a virtualenv in `~/.local/share/claude-code-mini/venv`.
2. Installs `claude-agent-sdk` (which bundles the Claude Code engine), `rich`, and `prompt_toolkit` (plus
   `gnureadline` on macOS when a ready-made package exists for your Python; it is optional).
3. Copies the script to `~/.local/share/claude-code-mini/claude-code-mini.py`.
4. Creates the `~/.local/bin/codeboy` command.
5. Checks your PATH and API key. If something is still missing, it prints the command that fixes it.

Example output on a clean Ubuntu 26.04 machine:

```text
→ Creating a virtualenv at /home/dev/.local/share/claude-code-mini/venv …
→ Installing claude-agent-sdk>=0.2.178,<0.3, rich>=13,<16, prompt_toolkit>=3.0.40,<4 …
✓ Libraries installed (/home/dev/.local/share/claude-code-mini/venv)
✓ Created the codeboy command (/home/dev/.local/bin/codeboy → /home/dev/.local/share/claude-code-mini/claude-code-mini.py)
! ~/.local/bin isn't on your PATH yet. Run this (just once):
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
! ANTHROPIC_API_KEY isn't set. Save it once with (the key stays hidden):
    /home/dev/.local/bin/codeboy --set-key

Try: codeboy /path/to/repo
Install a new version (after git pull / editing claude-code-mini.py) with: python3 /home/dev/claude-code-mini/claude-code-mini.py --setup
```

`✓` means done, `!` means something is left for you to do (the command to run is under it), and `✗` means an error.

### 3.2 Add `~/.local/bin` to your PATH (if asked)

Run the command that `--setup` printed. For macOS (zsh):

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

For Ubuntu (bash):

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
```

### 3.3 Store your API key (once)

```bash
codeboy --set-key
```

Paste your key when it asks `Paste the new API key` and press Enter. The key is not shown on
screen and doesn't end up in your shell history. CodeBoy checks it with Anthropic first (free), then saves
it in `~/.config/claude-code-mini/api_key`, which only your account can read. CodeBoy reads that file by
itself whenever `ANTHROPIC_API_KEY` isn't set, so there is nothing to add to `~/.zshrc` or `~/.bashrc`. To replace
the key later, see section 17.1.

### 3.4 Check the installation

```bash
codeboy --help
```

If you see `usage: CodeBoy …`, the installation is done. To test the key as well, send one request with
the cheapest model:

```bash
codeboy -p "Reply with one word: hello" --model haiku
```

> **Without `--setup`?** You can also run `python3 claude-code-mini.py` directly. If the libraries are missing, it
> offers to install them (`Install automatically to …? [Y/n]`). Only `--setup` creates
> the `codeboy` command, though.

> The `codeboy` command runs a **copy** of the script in `~/.local/share/claude-code-mini/`. After a
> `git pull` or after editing the file in your clone, run `python3 claude-code-mini.py --setup` again (section 17).

### 3.5 Windows 11

Run everything below in PowerShell, in Windows Terminal:

```powershell
git clone https://github.com/imransetiadi/claude-code-mini.git
cd claude-code-mini
py claude-code-mini.py --setup
```

`--setup` does the same as in section 3.1, in Windows locations: the libraries and the copy of the script go to
`%USERPROFILE%\.local\share\claude-code-mini`, and the `codeboy.exe` command to `%USERPROFILE%\.local\bin`.
Setup also checks the Claude Code engine and Git Bash, and prints the commands for what is still missing. Run them, once.
The first adds `.local\bin` to your user PATH:

```powershell
$p = [Environment]::GetEnvironmentVariable("Path", "User"); [Environment]::SetEnvironmentVariable("Path", "$p;$HOME\.local\bin", "User"); $env:Path += ";$HOME\.local\bin"
```

The second stores your API key as a user environment variable. The key is not shown on screen and is checked with
Anthropic first:

```powershell
codeboy --set-key
```

Both take effect in that window and in every terminal you open afterwards. Check the install:

```powershell
codeboy --help
```

Everything else works as on macOS and Linux. What is different on Windows:

| Topic | On Windows |
|---|---|
| Terminal | Use Windows Terminal, with PowerShell, Command Prompt or Git Bash. The separate Git Bash window (mintty) and MobaXterm's local terminal are not supported because they are not Windows consoles; open Git Bash inside Windows Terminal instead. |
| Commands Claude runs | Through Git Bash when Git for Windows is installed. Without Git, through PowerShell: the activity lines read `● PowerShell(…)`, and permission rules are saved as `PowerShell(…)`. At startup a note says `Commands run through PowerShell`. |
| `!command` | Runs in PowerShell (`pwsh` if installed, otherwise the built-in Windows PowerShell). |
| New line | Windows Terminal uses Alt+Enter for full screen. End the line with `\` and press Enter. |
| Project folder | `codeboy C:\projects\app`, or `codeboy .` from inside the folder. |
| Sleep | While CodeBoy runs, Windows is kept from going to sleep (the screen may still turn off), as on macOS (section 8.3). |

### 3.6 Language

The interface is in English by default. Every text in the terminal and the GUI is also available in Bahasa
Indonesia:

| How | Example | Applies |
|---|---|---|
| In a session | `/language id` (back: `/language en`); aliases `/bahasa` and `/lang` | immediately, and remembered for where you typed it: the terminal or the GUI |
| GUI | the **Language / Bahasa** menu in the footer settings panel (the chip at the bottom that opens Mode / Model / Effort) | every open conversation tab at once, remembered for the GUI |
| Command-line option | `codeboy --lang id` (or `--lang en`) | this run only |
| Environment variable | `export CCMINI_LANG=id` | while the variable is set |
| Installer | `CCMINI_LANG=id` with the installer command (below) | installer messages, and saved as your choice for the terminal and the GUI |

**The terminal and the GUI each remember their own language**, so the terminal can stay in English while the GUI is in
Indonesian. Up to version 2.0.0 they shared one choice; after that update a choice you made before goes on in the GUI, and the terminal
starts in English until you type `/language id` there once.

`/language` on its own shows both languages to pick from. Accepted names: `en`, `english`, `inggris`, `id`, `indonesia`,
`indonesian`, `bahasa`. The choice is saved in `~/.config/claude-code-mini/config.json`: `{"language": "id"}` for the GUI,
`{"terminal_language": "id"}` for the terminal
(Windows: `%USERPROFILE%\.config\claude-code-mini\config.json`). When several are set, the first one wins:
`--lang`, then `CCMINI_LANG`, then `config.json`, then English.

The installers speak English by default. Run them with `CCMINI_LANG=id` for Indonesian messages; that also saves
Indonesian as the language of the terminal and the GUI. On macOS and Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh | CCMINI_LANG=id bash
```

On Windows, in PowerShell:

```powershell
$env:CCMINI_LANG = "id"; irm https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.ps1 | iex
```

The interface language doesn't change Claude's language: Claude answers in whatever language you write in.

### 3.7 The desktop app: a clickable icon

The installer (and every `--setup`) also adds a **CodeBoy** app icon, so you can start CodeBoy
without typing a command:

| System | Where the icon is | Clicking it |
|---|---|---|
| macOS | `~/Applications/CodeBoy.app`: Launchpad, Spotlight, and you can keep it in the Dock | Pick a project folder, then **Terminal** or **GUI (browser)**; Terminal opens with CodeBoy running. You can also drop a folder on the icon |
| Linux (GNOME, KDE, …) | The app menu (`~/.local/share/applications/codeboy.desktop`) | A folder picker (zenity / kdialog), then CodeBoy in your terminal. Right-click the icon for **Open in the browser (GUI)** |
| Windows | Start menu (**CodeBoy** and **CodeBoy (GUI)**) and the desktop | A folder picker, then CodeBoy in a terminal window |

The last folder is remembered for next time. If no API key is saved yet, the app asks for it (hidden, as with
`--set-key`) and carries on. If something goes wrong, the window stays open until you press Enter.

The icon runs `codeboy --app`, which you can type yourself too: `--app` without a folder opens the folder
picker, `--app ~/projects/my-app` starts right there. On Linux the icon is only added on a desktop, not on a server
over SSH. Skip it with `CCMINI_NO_APP=1`, remove it with `codeboy --remove-app` (the command stays).
`codeboy --doctor` shows whether it's installed.

The first time on macOS, the system asks whether **CodeBoy** may control **Terminal**: click **OK**, since
that is how the app opens Terminal.

### 3.8 The app with its own window

If you'd rather not use a terminal at all, download the app instead of running the installer. It is the GUI of
[section 4.1](#41-or-use-the-gui-in-your-browser) in a window of its own, with its own icon.

| Your computer | File | Installing it |
|---|---|---|
| Windows 10 or 11 (64-bit) | [codeboy-windows.exe](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-windows.exe) | Double-click. It installs for your account only, without admin rights, and opens by itself |
| Mac with Apple silicon (M1 or newer) | [codeboy-mac-arm64.dmg](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-mac-arm64.dmg) | Open the file, drag **CodeBoy** to **Applications**, and open it there |
| Mac with Intel | [codeboy-mac-x64.dmg](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-mac-x64.dmg) | The same |
| Ubuntu, Debian (64-bit) | [codeboy-ubuntu.deb](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-ubuntu.deb) | `sudo apt install ./codeboy-ubuntu.deb`, then open it from the app menu |
| Other Linux (64-bit) | [codeboy-linux.AppImage](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-linux.AppImage) | `chmod +x codeboy-linux.AppImage`, then double-click it. It adds itself to the app menu |

**Your system warns about it.** The app isn't signed with a paid certificate, so the system doesn't know who made it:

- **Windows** shows "Windows protected your PC": click **More info**, then **Run anyway**. If **Smart App Control** is on (some
  new Windows 11 computers), it blocks unsigned apps without that choice; use the installer in
  [section 3.0](#30-the-fastest-way-the-one-command-installer) there.
- **macOS** says the app can't be checked: click **Done**, then **Open Anyway** in **System Settings > Privacy & Security**.
  This is needed once.

To check a download yourself, compare its SHA-256 with `SHA256SUMS` in the
[release](https://github.com/imransetiadi/claude-code-mini/releases/latest).

**The first start** takes a few minutes: it downloads Claude's engine and the other libraries (about 160 MB) from the Python
Package Index, because the engine is Anthropic's and its license doesn't let others pass it on. It needs about 1 GB of disk space. Then it asks for
your API key, which it checks with Anthropic, and for a project folder. After that it opens your last project right away.

**In the window** a right click copies and pastes, copies a picture, and opens or copies a link. Ctrl+F (⌘F on a Mac) finds words in the
conversation, and Ctrl with + or - makes everything larger or smaller. If the page stops responding, the app offers to load it
again; Claude goes on working meanwhile.

**It is the same CodeBoy.** The app installs the `codeboy` command too, in the same place as the installer. Do you
have it already? Then the app goes on with your settings, API key and conversations, and the clickable icon of section 3.7 makes
way for this one. You can use the terminal and the app side by side.

What the window adds to the page:

- **⋯ > This app**: which version you have, a new API key, going back to the version before, and the log;
- **Switch project** has a **Choose a folder…** button; a folder dropped on the app's icon, or given on the command line, opens too;
- closing the window stops everything. When Claude is still working, it asks first;
- there is no voice input: the microphone button says how your system types what you say (Windows: **Windows+H**, Mac: the
  dictation key).

**Updates** work with the button in the page, as in [section 17](#17-updating-and-uninstalling), and so does going back. The program
around it (the window, and the Python that comes with it) changes less often; when it does, the app offers to download the new
installer, checks its SHA-256, and opens it.

**Uninstalling.** Windows: **Settings > Apps**. It asks whether the engine and libraries (about 700 MB) should go too. Mac: put the
app in the Trash. Ubuntu: `sudo apt remove codeboy`. AppImage: delete the file. On a Mac and on Linux the engine and
libraries stay in `~/.local/share/claude-code-mini`; section 17 says how to delete those. Your settings, API key and
conversations are never deleted by uninstalling.

## 4. Your first session

Go to a project folder and start it:

```bash
cd ~/projects/calculator
CodeBoy
```

You can also run `codeboy ~/projects/calculator` from anywhere. That folder becomes Claude's workspace:
Claude may read anything inside it, and it asks before reading or changing anything outside it. Without `--model`, the
model is Opus; the pictures below use `--model sonnet`, which is cheaper.

They come from a real session in a tiny Python project with a bug: `calculator.py` has a function `divide` that
multiplies, and `test_calculator.py` tests it. Type what you want in plain words, in any language; Claude answers in the
language you write in.

<img src="images/terminal-permission.svg" width="100%" alt="CodeBoy in a terminal: the startup banner, the message 'run the tests with python3 -m unittest -v, then fix anything that fails', the Connected line, and the permission panel 'Claude needs your permission' for a Bash command with the choices 1, 2 and 3.">

1. **The banner** shows the project folder (📂), the model and permission mode (🤖), and the shortcuts.
2. **`›` is your message**, and `✓ Connected` confirms the model, the mode, and that your API key is being used.
3. **`🔐 Claude needs your permission`** appears before Claude runs a command. Move the `❯` marker with ↑/↓ and press
   Enter, or type a number. `2` means "yes, and don't ask again for this command"; the rule is saved in
   `.claude/settings.local.json`.

<img src="images/terminal-result.svg" width="100%" alt="The rest of the turn: the rule is added, the tests run and test_divide fails, Claude greps for def divide, an Update with a line-numbered diff replaces 'return a * b' with 'return a / b', the tests pass, Claude explains the fix, the Done line shows 5 steps, 15.3 seconds, 454 tokens and $0.0297, the '1 file changed' line follows, and the toolbar shows mode, model, context, cost and the git branch.">

4. **The output of each command** appears under it, after `⎿`. Here, `test_divide` fails.
5. **Edits are shown as diffs.** The starting mode is `acceptEdits`, so edits inside the project are applied right away.
   You still see every change, and `/rewind` undoes them.
6. **Claude checks its work**: it runs the tests again, without asking this time, and they pass.
7. **`✓ Done`** sums up the turn: steps, duration, tokens, the cost of this turn and of the session. The `📝` line under
   it lists the files the turn changed (section 20).

To quit, press **Ctrl+D**, type `/exit`, or press **Ctrl+C twice**. CodeBoy then shows the total cost and
the command to continue this conversation later:

```text
Total cost: $0.0410 · Continue later with:
  codeboy /home/dev/projects/calculator --resume a1530349-b521-4b7a-995a-1e2efcdec637
```

### 4.1 Or use the GUI in your browser

If you prefer a window to a terminal, start it with `--gui`:

```bash
codeboy ~/projects/calculator --gui
```

CodeBoy starts a small server on your own computer (`127.0.0.1`) and opens the interface in your browser.
If Edge or Chrome is installed, it opens as an app window without an address bar; otherwise in your default
browser. The terminal stays open and shows the address:

```text
>_ CodeBoy GUI · 📂 /home/dev/projects/calculator
  http://127.0.0.1:8765/?t=…
  The browser is open. Keep this terminal open; Ctrl+C (or /exit in the GUI) to stop.
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/gui-permission-dark.png">
  <img src="images/gui-permission.png" width="100%" alt="The GUI asking for permission: the top bar with the project folder and the git branch, the chat history on the left, Claude's steps with the edit of test_calculator.py in color, the step 'Running python3 -m unittest -v' with the card 'Claude needs your permission' and its three numbered buttons under it, Claude's plan ('1 of 2, Running all tests') and a status line with a Stop button above the message box, and the model, mode and cost at the bottom.">
</picture>

Everything works as in the terminal; only the presentation differs:

- **Theme.** The default is a "neon space" dark theme: a starry deep-navy background with a faint nebula and neon-blue
  accents that glow on the main buttons, the message field in use and active choices (Geist type, Phosphor icons); a
  flat light variant is there too. The stars drift very slowly and stay still when your system asks for reduced
  motion. The
  moon/sun button in the top bar opens the theme menu: **Neon space** (the default), **Midnight** (flat near-black,
  nothing glowing or moving), **Synthwave** (purple with pink neon), **Aurora** (dark teal with green neon),
  **High contrast** (black, white and yellow, with a thicker focus ring), **Light**, **Paper** (warm cream), and
  **Match the system**, which follows your computer's light or dark setting with the light and dark theme you picked
  last. ↑ and ↓ move through the menu, Enter previews a theme, Esc closes it; the choice is remembered.
- **Start page.** A new conversation opens with the last three conversations of this project (**Continue a
  conversation**; click one to carry on) and what is not committed yet, with **View changes** and **Commit**. Below them
  are four starter prompts (explain the project, find bugs, write tests, summarize changes); the text lands in the
  message box, where you can edit it first.
- **Conversation.** Your messages appear as bubbles, and Claude's answers are rendered as Markdown (headings, lists,
  tables, code blocks with syntax colors) that streams in while Claude writes it. When you have scrolled up, the arrow
  button at the bottom right takes you to the newest message.
- **Jumping between questions.** While you scroll through a long answer, your question stays at the top as one line. Click
  it to go back to that question; its arrows, or Alt+↑ and Alt+↓, go to the question before and after it.
- **Claude's steps.** Each step is one line in plain words: `Read prices.py 24 lines`, `Edited coupons.py +2 −1`,
  `Ran python3 -m unittest OK`. While Claude works the lines come in one by one, and an edit shows its diff (syntax
  colors, line numbers, the changed words marked). Afterwards they fold into one sentence, such as `Read 3 files, edited
  2 files`; click it to open them again. Click a line for its output or diff, and a `Read` line to open that file. A step
  that failed stays in sight.
- **Claude's plan.** For work with three or more parts Claude keeps a list of tasks by itself and ticks them off one by
  one. It is shown above the message box: `2 of 4`, a progress line, and the part being worked on. Click it to see the
  whole list. A finished plan goes away with your next message. Questions and small changes stay without a plan; write
  "make a plan first, then do it" if you want one anyway.
- **Permissions and plan approvals.** A permission question (section 6) appears right under the step that needs it, with
  its command or change; a plan approval works the same way. Once answered, the card shrinks to one line. Click
  a button or press 1/2/3. Choosing "No" opens a field to tell Claude what to do instead. The tab title turns into
  🔐 while a question is waiting.
- **While Claude works.** The line above the message box says what is being done (`Running python3 -m unittest`) and for
  how long, with a **■ Stop** button. The message box stays usable, with the same rules as section 7.4: plain messages are read
  after the current step, `/commands` and `!command` queue, and the queue is shown above the message box.
- **Buttons under an answer.** **Copy**, **Listen** (reads it aloud with the browser's voice; `/speak on` reads every
  answer), and **Retry** under the latest one, which sends your last request again. Every code block has a copy button in
  its corner, and a command's line shows one when you point at it. Copied code has no Enter at the end, so it
  doesn't run as soon as you paste it into a terminal.
- **Files the turn changed.** A card such as `1 file changed +3 −0 test_calculator.py`, with **View changes** (the
  **Changes** panel, section 20) and **Commit**.
- **History sidebar** (`Chat history`). On the left: the conversations in the project folder, one line each,
  newest first and grouped by day, with the open one marked. Click one to continue it, or **+ New** for a new one. Each switch opens a clean page: a new
  conversation starts empty, and a continued one shows its own messages, answers and steps from the start, under
  its title. The newest 60 are listed; scroll down, or click **Show older conversations**, for the rest. The
  `Search conversations…` box finds any of them by title and, from three letters on, by what was said (section 22). Point at a conversation (on a touch screen:
  tap **⋯** in its line) to show a star (pin it to the top), ✎ (rename; Enter saves, Esc cancels) and 🗑 (delete for good,
  after a confirmation; the open conversation can't be deleted). To hide the sidebar, use the panel button at the top
  left, the ‹ button next to **+ New**, or Ctrl+B (⌘B on a Mac); the choice is remembered. In a narrow window the
  sidebar slides in over the page.
- **Text you haven't sent yet** stays with its conversation: it is still there after you switch to another one, reload
  the page or close the browser.
- **Attachments.** Click 📎 left of the message box, drag files onto the page, or paste an image or screenshot with
  Ctrl+V (wherever the cursor is, not only in the message box). Each file shows as a chip above the message box
  (× removes it), images with a thumbnail. When you send, the files are saved under
  `~/.local/share/claude-code-mini/uploads/` (up to 25 MB each, deleted after 14 days) and Claude reads them with
  its `Read` tool, which handles images, PDFs and text. Your bubble shows the images; click one to enlarge it.
  (For files already in the project folder, `@path` is still handier, section 7.2.)
- **Notifications.** The 🔔 button in the bottom bar turns on a soft chime plus a browser notification
  (`✓ Claude is done`; `🔐 Claude needs permission`) when Claude finishes or asks for permission while you are in
  another tab or window. The browser asks for notification permission the
  first time you send a message; click 🔔 again to turn it off.
- **Claude's questions.** When Claude needs a decision, the question appears as a card: click an option (or press
  its number), tick several where it says `pick one or more`, or type your own answer under `Other`, then click
  **Send answer**. A single question with one choice is sent as soon as you click. **Let Claude decide** hands the
  choice back to Claude (section 6.7).
- **New version.** When a new version is released, a strip at the top of the page says so, with an **Update now** button
  (section 17). To look for one yourself: **⋯ > Check for updates**.
- **Bottom bar.** One button summarizing the model and permission mode (e.g. `Sonnet 5.6 · auto-accept edits`); click
  it to change the permission mode, model, effort and language (sections 10 and 3.6). Next to it: context usage,
  cost, goal, and background tasks.
- **Top bar.** The sidebar button (show or hide the history), the project folder, the git branch
  (`main · 3 changed`), the theme button, and the **⋯** menu with **New conversation** (`/clear`), **Rewind**,
  **Find in this conversation**, **Help** and **Quit**.
- **Find in this conversation.** **⋯ > Find in this conversation** marks every place where your words occur and jumps from one
  to the next with Enter (Shift+Enter goes back). In the app with its own window Ctrl+F opens it too; in a browser Ctrl+F is
  the browser's own search.
- **Help.** **⋯ > Help** or `/help` opens a window with every key and command and a search box. Click a command to put it in the
  message box.
- **`!command`.** A command started with `!` shows as running above the message box and can be stopped with
  **■ Stop** or Esc.

| Key | What it does |
|---|---|
| Enter / Shift+Enter | send / new line |
| Esc | stop Claude (same as the Stop button) |
| Shift+Tab | switch the permission mode |
| Tab | pick the `/command` or `@path` suggestion shown while typing |
| ↑ (empty box) | the last message you sent |
| Alt+↑ / Alt+↓ | jump to your previous / next question in the conversation |
| Ctrl+B (⌘B on a Mac) | show or hide the history sidebar |
| Ctrl+K (⌘K on a Mac) | open the command palette (section 22) |
| Ctrl+Shift+G (⌘⇧G on a Mac) | show or hide the **Changes** panel (section 20) |
| Ctrl+V (an image or file on the clipboard) | attach it, wherever the cursor is |
| Ctrl+Shift+V | paste a long text as text; otherwise a paste of 32 KB or more becomes a `.txt` attachment |
| 1 / 2 / 3, or ↑ / ↓ then Enter | answer the permission question on screen, or pick an option in Claude's question card |

All other commands and shortcuts (`!command`, `@file`, `# note`, `/goal`, `/tasks`, `/model`, …) are typed into the
message box, as in the terminal. Conversations from the GUI and the terminal are stored in the same place, so you can
continue them either way (`--resume`, `-c`, or the history sidebar).

<img src="images/gui-themes.png" width="100%" alt="Six small screenshots of the same permission card, each in another theme: Neon space (deep navy with blue glow), Midnight (flat near-black), Synthwave (purple with pink neon), Aurora (dark teal with green neon), High contrast (black with white borders and yellow accents) and Paper (cream with brown text).">

To stop, choose **⋯ → Quit**, type `/exit`, or press **Ctrl+C** in its terminal. The app closes at once, also while Claude
is working: the command it is running and its background tasks stop too, and a message Claude hadn't read yet goes back to
the message box. Reloading the page or opening another tab does not interrupt anything: the running conversation shows up
again right away.

> **Security.** By default the GUI server only accepts connections from the same computer (see section 16.2 for
> phones), and every request must carry the random token printed in the terminal (the `?t=…` part of the address). Other web pages you open cannot send
> commands to Claude through it. Don't share the full address.

Extra options: `--port 9000` uses another port (default `8765`; if it is taken, the next free one is used), and
`--no-browser` does not open a browser. For a server over SSH, see section 16.1.

## 5. Reading the screen

### 5.1 Activity lines

| On screen | Meaning |
|---|---|
| `● Read(calculator.py)` | Claude reads a file |
| `● Bash(python3 -m unittest -v)` | Claude runs a command |
| `● Update(calculator.py)` + diff | Claude edits a file (`-` removed, `+` added, with line numbers) |
| `● Write(…)` | Claude creates or overwrites a file |
| `● Plan(1/3 · ☒ …)` | Claude updates its plan (a list of tasks) |
| `⎿ …` | the result of the tool above; long results are trimmed (`… +27 lines`) |
| an indented purple `●` | activity of a sub-agent |

### 5.2 The spinner while Claude works

While Claude works, the prompt stays at the bottom and remains usable (section 7.4). Claude's output is printed
above it, and the working status is shown in the toolbar, right under the prompt:

```text
› type a follow-up… Enter = send (Claude reads it after this step) · Esc = stop
  ⏵⏵ auto-accept edits (shift+tab)  ·  sonnet-5-6 · context 12% · $0.0379
  ─╱╲╱─ Tinkering… Bash (12s · ↓ 1.2k tokens · esc to interrupt)
```

The first line is the prompt with a dim hint; the hint disappears as soon as you type. The third line is the spinner:
the verb rotates (Thinking, Tinkering, Brewing, Coding, …), followed by the tool that is running, how long the turn
has taken, output tokens, and a reminder that **Esc** stops Claude (`esc to interrupt`). When a sub-agent is working,
its progress (tool count, tokens, latest activity) is shown too. In `-p` mode (no prompt) the same spinner is shown
as the last line of the screen.

### 5.3 The toolbar under the prompt

```text
  ⏵⏵ auto-accept edits (shift+tab)  ·  sonnet-5-6 · context 12% · $0.0379 · ? for help
```

From left to right: the permission mode (switch with Shift+Tab), the model, context usage, and the total cost of the
session. When a goal is active or tasks run in the background, you also see items like
`🎯 goal · 2m 10s · 3 checks (/goal)` and `⧗ 1 background (/tasks)`, plus one progress line per background task.
While Claude works, the spinner line (5.2) follows, and so do any messages that are waiting (7.4):

```text
  ⏳ read by Claude after this step: also add a test for division
  ⏳ after the turn ends: /clear  (↑ on an empty prompt = take back)
```

The toolbar refreshes every second while Claude is idle and several times per second while it works, even while you
type.

**Your own status line.** `/statusline <command>` adds a line under the toolbar with the output of a command (its
first line), refreshed every few seconds. The command gets the session info as JSON on stdin, in the same format as
Claude Code's `statusLine`: `model.id`, `model.display_name`, `cwd`, `session_id`, `cost.total_cost_usd`,
`context_window.used_percentage`, plus `permission_mode` and `effort`. An example with `jq`:

```text
› /statusline jq -r '"\(.model.display_name) · $\(.cost.total_cost_usd)"'
✓ Status line set: … (saved; shows below the prompt, refreshed every few seconds)
```

`/statusline` alone shows the one
in use (and its error, if the command fails); `/statusline off` turns it off. The choice is remembered. With
`--user-settings` (section 15) the `statusLine` in `~/.claude/settings.json` is used too. A `statusLine` in a
project's settings files is deliberately **not** used, so a repository someone else wrote can't run commands on
your computer. The status line shows in the terminal only.

**Vim mode.** `/vim` turns vim-style keys in the message field on (or off); the choice is remembered. The toolbar
shows `-- INSERT --` or `-- NORMAL --`. In vim mode, Esc in INSERT switches to NORMAL (it does not stop Claude); Esc
in NORMAL, or Ctrl+C, stops Claude as usual.

### 5.4 End-of-turn status

| Line | Meaning |
|---|---|
| `✓ Done · 5 steps · 15.3s · ↑ 41.2k · ↓ 454 tokens · cost: $0.0297 · session total: $0.0297` | the turn finished normally: steps, duration, tokens read (↑) and written (↓), cost, session total |
| `⏹ Interrupted by user · type new instructions, or 'continue'` | you pressed Esc or Ctrl+C |
| `⏹ Interrupted by user · moving on to the follow-up message` | you pressed Esc while a follow-up message was still unread; Claude goes straight on to that message (see 7.4) |
| `✗ Stopped: budget limit $5 reached.` | the `--budget` limit was reached |
| `✗ Stopped: The $5 limit for today is used up …` | a `/budget` limit was reached during the turn (section 22) |
| `✗ Stopped (…)` | the turn ended with an error; for API errors the next line, after `→`, says what to do |
| `⚠ Can't reach the Claude API · trying again in 12s (6 of 10)` | your internet connection dropped (or the API is overloaded, limits requests or has an error): Claude tries again by itself for a few minutes; Esc to stop |
| `🔄 Reconnecting (1/3)…` | the Claude engine crashed or the connection dropped; it is reconnecting automatically |

## 6. Permissions and permission modes

### 6.1 What needs permission?

| Kind of tool | Behavior |
|---|---|
| Reading and searching files in the project folder (`Read`, `Glob`, `Grep`), `WebSearch`, Claude's plan | always run without asking |
| Reading files outside the project folder (your SSH keys, another project) | asked; answer `2` or use `/add-dir <folder>` to allow a folder for this session |
| Opening a web page: `WebFetch` | asked per website; answer `2` to allow that website from then on |
| File edits: `Edit`, `Write`, … | applied right away in `acceptEdits` mode (the starting mode); asked in `default` mode |
| `Bash` and other tools | asked, unless already allowed |
| `AskUserQuestion` (Claude's multiple-choice questions) | always asked of you (section 6.7) |

### 6.2 The permission panel

```text
╭─ 🔐 Claude needs your permission ──────╮
│ Bash                                   │
│ python3 -m unittest -v 2>&1 | tail -40 │
╰────────────────────────────────────────╯
❯ 1 Yes
  2 Yes, and don't ask again for Bash(python3 -m unittest -v) (saved in .claude/settings.local.json)
  3 No, and tell Claude what to do differently
Choose [1/2/3, Enter=1] ›   (↑↓ select · Enter send · or type)
```

Move the `❯` marker with ↑/↓ and press Enter, or type the number.

| Answer | Effect |
|---|---|
| `1` or Enter | allow this once |
| `2` | allow, and save the rule suggested by Claude Code to the project's `.claude/settings.local.json` (it keeps applying in that project). If there is no suggested rule, the tool stays allowed until you close CodeBoy. |
| `3` | deny, then (optionally) type an instruction for Claude, e.g. "just use pytest -q" |
| Ctrl+C | cancel: the request is denied and the turn stops |

Careful: pressing Enter without a number means **Yes**.

When the request comes from a sub-agent or a background agent, the panel title names it, for example
`Agent #2 “find uses of function X” (background) · Claude needs your permission`.

### 6.3 Permission modes

| Mode | Toolbar label | Behavior |
|---|---|---|
| `default` | `? ask before edits & commands` | file edits and commands are asked |
| `acceptEdits` (**starting mode**) | `⏵⏵ auto-accept edits` | file edits are applied right away; commands are still asked |
| `plan` | `⏸ plan mode` | Claude only investigates and writes a plan; nothing changes until you approve it |
| `bypassPermissions` (`--yolo`) | `⚠ YOLO: no permission checks` | every tool runs without asking |
| `dontAsk` | `dontAsk` | never asks: anything not already allowed is denied |
| `auto` | `⏵ auto mode` | permission decisions go to Claude Code's automatic checker (a newer feature; depends on the Claude Code version) |

How to switch modes:

- **Shift+Tab** at the prompt cycles `default → acceptEdits → plan → default`. Whatever you are typing is kept.
- `/mode <name>`, for example `/mode plan`. `/mode` on its own lists the modes to pick from (↑/↓ and Enter).
- At startup: `--mode plan`, or `--yolo` (same as `--mode bypassPermissions`).

The next start uses the mode you last chose with Shift+Tab, `/mode` or the GUI, but only `default`, `acceptEdits` and
`auto` are remembered. `-p` and `--queue` always start in `acceptEdits` unless you pass `--mode`.

### 6.4 Plan mode

Plan mode suits bigger changes: Claude investigates first, then presents a plan for you to approve.

```text
╭─ 📋 Claude's plan ─────────────────────╮
│ 1. Add an export_csv() function …      │
│ 2. …                                   │
╰────────────────────────────────────────╯
  1 Yes, start and auto-accept edits
  2 Yes, but ask before each edit
  3 No, keep planning
Approve the plan? [1/2/3, Enter=1] ›
```

`1` runs the plan in `acceptEdits` mode, `2` in `default` mode. `3` asks what should change, and Claude revises the
plan.

Example: `codeboy ~/project --mode plan`, then type something like "design a feature that exports the
report to CSV".

### 6.5 YOLO mode

`--yolo` lets every tool run without asking, including `rm`, `git push`, and the like. Only the commands the guard
catches still wait for your yes (section 6.8). Use it only in a disposable container/VM, or in a repository that is safe
to reset.

Claude Code refuses YOLO mode when run as root/sudo. Run it as a normal user. For disposable containers/VMs only,
there is a shortcut: `IS_SANDBOX=1 codeboy . --yolo`.

### 6.6 Viewing and revoking permissions

- `/allow` lists the tools allowed automatically, the permissions granted this session, and the rules saved in
  `.claude/settings*.json`.
- `/allow reset` clears this session's permissions (the rule files are not changed).
- `/permissions` lists the saved permission rules, numbered, with the file each comes from. `/permissions remove 2`
  revokes rule 2 from its file; Claude is asked again from the next message on.

```text
› /permissions
Permission rules saved in this project:
   1. Bash(npm test)  allowed without asking · .claude/settings.local.json (this computer only)
   2. WebFetch(domain:docs.python.org)  allowed without asking · .claude/settings.json (checked into git, …)
Remove a rule: /permissions remove <number>
```

- `/add-dir ../shared-lib` lets Claude work in another folder too, until CodeBoy is closed. In
  `acceptEdits` mode, edits there are applied right away, as in the project folder.

### 6.7 When Claude asks you (multiple choice)

Sometimes Claude needs a decision only you can make, such as which database to use. It then asks with numbered
options:

```text
● Question(Which database should we use?)
╭─ ❓ Claude asks · Database ─────────────────────────────────────╮
│ Which database should we use?                                   │
╰─────────────────────────────────────────────────────────────────╯
  1. Postgres  good for many users
❯ 2. SQLite  one file, no server
  3. Other  type your own answer
Answer [1-3, Enter=1, or just type your answer] › 2
  → SQLite
```

- Move the `❯` marker with ↑/↓ and press Enter, or type the number and press Enter (Enter alone picks 1).
- Where it says `several allowed`, Space ticks options (`[x]`) and Enter sends them; or type several numbers at once, for example `1,3`.
- Want something else? Just type your own answer (or pick `Other`).
- Ctrl+C cancels the question and stops Claude.
- In `-p` mode without a terminal nobody can answer, so Claude is told to choose itself and state its assumption.

In the GUI the question appears as a card with buttons (section 4.1).

### 6.8 The guard for dangerous commands

Some commands destroy work and can't be undone. CodeBoy shows them on a red card and waits for your yes, in
every permission mode, `auto` and `--yolo` included, and also when a saved rule would allow them:

- **On this computer:** `rm -rf ~`, `mkfs`, `curl … | sh`, and the like.
- **In git:** `git reset --hard`, `git push --force`, `git clean -f`, …
- **In the cloud and in clusters:** `terraform destroy`, `kubectl delete namespace`, `helm uninstall`, deleting buckets,
  databases or whole projects with `aws`, `gcloud`, `az` and similar tools.
- **In databases:** `DROP TABLE`, `prisma migrate reset`, `redis-cli flushall`, …

Without anyone to ask (`-p` in a script) such a command is blocked, and Claude is told why. The guard is a list, not a
sandbox: it doesn't know every way to do damage.

**Your project's own list.** Add commands that your team wants to be asked about to `.codeboy.json` in the
project folder. `*` stands for anything, and `why` finishes the sentence "This command …":

```json
{ "guard": [ "./deploy.sh prod", { "command": "npm run release*", "why": "publishes the package for everyone" } ] }
```

The list can only add commands to ask about, so a repository can't use it to switch the guard off. `/guard` shows the
state and the project's list. `/guard off` turns the guard off and is remembered; `--no-guard` or `CCMINI_GUARD=off` does
it for one run.

## 7. Typing messages

| Type | What it does |
|---|---|
| Enter | send the message |
| `\` at the end of a line, then Enter, or Alt+Enter | new line (multi-line message) |
| ↑ / ↓ | message history (stored in `~/.claude-code-mini_history`) |
| `/` | open the menu with commands; Tab picks one (see below) |
| Tab | complete `/commands` and `@paths` |
| Ctrl+V (Windows Terminal: Alt+V) | paste the clipboard image as an attachment (section 7.2) |
| `?` | same as `/help` |
| `!command` | run a shell command yourself |
| `@path` | attach a file or folder |
| `# note` | save a note to `CLAUDE.md` |

Pasted multi-line text becomes a single message automatically. In the macOS Terminal, Alt (Option)+Enter only works
after you enable "Use Option as Meta key" (in iTerm2: Option key → Esc+). Otherwise, use `\` and then Enter. In
Windows Terminal, Alt+Enter toggles full screen, so use `\` and then Enter.

**The "/" menu** is grouped by what you want to do: conversation, changes and Git, models and cost, and so on. The commands
you use most come first. Type a few letters to filter it: names that start with them come first, then names that contain
them. `/new` works for `/clear`.

### 7.1 `!command`: run a command yourself

```text
› !git status --short
! git status --short
  ⎿ M calculator.py
  (the output will be sent to Claude with your next message)
› summarize these changes and suggest a commit message
```

- It runs in the project folder with your shell (`$SHELL`; on Windows: PowerShell), with a 10-minute time limit.
- The screen shows at most 30 lines of output; Claude receives up to the last 30,000 characters, together with your
  next message (that is what the grey line says).
- No permission is needed, because you typed it yourself.

### 7.2 `@path`: attach a file or folder

```text
› explain the main flow in @src/app.py and @src/utils/
  ⎿ Attaching @src/app.py (120 lines)
  ⎿ Attaching the listing of @src/utils/ (5 items)
```

- A file's content is attached, up to 200 KB; the rest is cut off. Binary files are
  skipped.
- Images and PDFs (`@design.png`, `@report.pdf`) are handed to Claude as attachments: Claude reads them itself
  with its `Read` tool.
- For a folder, its listing is attached (without `.git`, `node_modules`, `__pycache__`).
- Tab completes paths. For paths with spaces, write `\ `, e.g. `@final\ report.md`.

#### Pasting images: Ctrl+V or drag a file

```text
📎 [Image #1] pasted from the clipboard (182 KB) · delete it from your message to cancel
› [Image #1] why does this page look broken?
  ⎿ Attaching tempel-104512.png
```

- Take a screenshot to the clipboard (macOS: Ctrl+⌘+Shift+4; Windows: Win+Shift+S), then press **Ctrl+V** at the
  prompt. In Windows Terminal, Ctrl+V belongs to the terminal itself, so use **Alt+V**.
- The image is saved as an attachment and `[Image #1]` appears in your message. Type your question around it and
  press Enter. Delete the `[Image #1]` text to drop the attachment.
- **Drag an image or PDF file into the terminal window**: its path turns into an attachment (`[Image #2]`).
- With no image on the clipboard, Ctrl+V pastes the text as usual.
- Over SSH the server cannot see your computer's clipboard: use `@path` for a file on the server, or the GUI
  through an SSH tunnel (section 16.1). On Linux this needs `wl-paste` (Wayland) or `xclip` (X11).

### 7.3 `# note`: project memory

```text
› # always run the tests with python3 -m unittest
✓ Saved to project memory (CLAUDE.md)
```

The note is appended as a `- …` bullet to `CLAUDE.md` (created if missing). Claude reads
this file in every session and is told about the new note right away. Lines starting with `##` are not treated as
notes.

`/memory` lists every memory file Claude reads for this folder (the project's `CLAUDE.md` and those of its parent
folders, `CLAUDE.local.md`, and your user memory `~/.claude/CLAUDE.md`, which is only loaded with
`--user-settings`):

```text
› /memory
Memory Claude reads in this folder:
   1. ~/.claude/CLAUDE.md  user memory (all projects) · 12 lines · not loaded (enable with --user-settings)
   2. CLAUDE.md  project memory (checked into git) · 8 lines
Open in editor: /memory edit [number] · add a note: /memory add <note> (or # note)
```

`/memory edit` opens the
project's `CLAUDE.md` in your editor (`$VISUAL`/`$EDITOR`, otherwise nano/vim, Notepad on Windows); `/memory edit 1`,
`/memory edit local` (`CLAUDE.local.md`) or `/memory edit user` open another file. When the content changed, Claude
is told and rereads the file with your next message. In the GUI the file opens in the computer's default text
editor.

### 7.4 Typing while Claude works

<img src="images/terminal-typing.svg" width="100%" alt="Claude is working on the next request. The prompt is still usable, the spinner line shows 'Tinkering… (2s · ↓ 16 tokens · esc to interrupt)', and a follow-up waits under it: 'read by Claude after this step: use assertRaises please'.">

The chat field is never locked. While Claude works, the prompt stays at the bottom of the screen, and whatever you
type there is handled the way Claude Code handles it:

**Plain messages are sent right away.** Press Enter and your message is forwarded to Claude immediately; Claude
reads it as soon as the step (tool call) that is running finishes, and adjusts its work without starting over.
This is how you correct course ("don't touch the config file", "use pytest, not unittest") or add a request while
Claude is still busy with the first one. Until Claude has read it, the message is shown in the toolbar:

```text
  ⏳ read by Claude after this step: use pytest, not unittest
```

Once Claude reads it, the message is printed in the
transcript as `› use pytest, not unittest`, at the exact point where Claude received it, and Claude carries on
with the new instruction. If the turn ends before the message is read (for example because Claude was only writing
its answer, with no tool running), the message automatically becomes the next turn: the spinner keeps going, and
you will see two `✓ Done` lines, one per turn. Pending `@file` attachments and `!command` output are sent along
as usual, and a follow-up message is also a `/rewind` point.

**Commands wait for the turn to end.** `/commands` (such as `/clear`, `/goal`, `/compact`), `!command` and
`# note` are not run in the middle of a turn. They queue, appear in the toolbar as
`⏳ after the turn ends: /clear`, and run in order once the turn is over,
printed as `› /clear` as if you had just typed them. Once something is queued, plain messages you type after it
queue behind it too, so the order stays the order you typed. Queued something by mistake? Press **↑** in the empty
field to pull the last queued entry back into the prompt, then edit or delete it.

**Some commands run immediately**, because they only read something or change a setting: `/tasks`, `/stop`, `/help` (or
`?`), `/status`, `/cost`, `/wrapped`, `/copy`, `/mode`, `/allow`, `/guard`, `/limit`, `/poke`, `/autoreview`, `/speak`,
`/btw` and `/catchup`. Their output is printed above the prompt, and Claude keeps working.

**Everything else works as usual.** Text you have not sent yet is never lost: permission questions (section 6)
appear above the prompt and your draft comes back once you have answered, and the same happens while the queue is
processed. Esc stops the turn; if a follow-up message is still unread, Claude goes straight on to it
(`⏹ Interrupted by user · moving on to the follow-up message`). Ctrl+D while Claude works asks first, because quitting
would stop the turn.

### 7.5 Copying answers and commands (`/copy`)

Selecting a command in the terminal with the mouse often picks up the padding and broken lines of the screen. So
every code block in Claude's answers gets a number, shown dimly under it:

```text
 python3 -m unittest -v
  📋 /copy 2
```

- `/copy 2` copies code block 2, exactly as Claude wrote it.
- `/copy` copies Claude's whole last answer (as Markdown).

Both work while Claude is still working, and the numbers stay the same for the whole session, even after `/clear`. On
your own computer the text goes straight to the clipboard (`✓ Code block 2 copied to the clipboard`): through
`pbcopy` on macOS, the Windows clipboard, or `wl-copy`, `xclip` or `xsel` on Linux. Over SSH it is sent to your
terminal as an OSC 52 escape sequence, which many terminals turn into a copy (for example Windows Terminal, kitty,
WezTerm, and iTerm2 once clipboard access is allowed in its settings). Whether that worked can't be checked, so the
text is then also printed plainly between two lines, ready to select with the mouse. In the GUI, use the copy buttons
or type `/copy` in the message box.

## 8. Controlling Claude while it works

| Key or command | Effect |
|---|---|
| Enter (while Claude works) | send a follow-up message: Claude reads it after the step that is running finishes; `/commands`, `!command` and `# note` queue until the turn ends (7.4) |
| Esc or Ctrl+C (while Claude works) | stop the current turn. The context is kept; type a new instruction or `continue`. |
| ↑ (in the empty field, with a queue) | take the last queued entry back into the prompt |
| Ctrl+C twice within 2 seconds (at the prompt) | quit |
| Ctrl+D (at the prompt) | quit; while Claude works it asks first |
| `/rewind` | restore files to how they were before an earlier prompt |

### 8.1 `/rewind`

```text
› /rewind
Restore files to how they were before the prompt:
   1 add input validation
   2 run the tests, then fix whatever fails
Choose (↑↓ then Enter, or a number · Esc to cancel) › 1
✓ Files restored to how they were before: add input validation
```

- The list holds up to the last 10 prompts of this conversation; number 1 is the most recent.
- Only changes made through Claude's editing tools (`Edit`, `Write`, …) are restored. The effects of Bash commands
  (e.g. `rm`, `git commit`, `npm install`) are **not** undone; use git for those.
- Claude is told that you rewound, so it is not confused by your next message.

### 8.2 Automatic recovery

If the Claude engine crashes or the connection drops, CodeBoy reconnects by itself (up to 3 times in a row)
and continues the same conversation:

```text
🔄 Reconnecting (1/3)… the conversation continues, context is kept.
The last task was interrupted. Type 'continue' to carry on, or give other instructions.
```

### 8.3 Keeping the computer awake

On macOS and Windows, the computer is kept from sleeping while CodeBoy runs (on macOS like
`caffeinate -i`; on Windows the screen may still turn off), so long jobs are not cut off. This stops automatically
when you quit. To turn it off, set the environment variable `CCMINI_NO_CAFFEINATE=1`, for example
`CCMINI_NO_CAFFEINATE=1 codeboy` (in PowerShell: `$env:CCMINI_NO_CAFFEINATE = 1`, then
`codeboy`).

### 8.4 A bell when Claude needs you

When a turn has run for at least 30 seconds, the terminal beeps once when Claude finishes or asks something
(permission, a plan, or a multiple-choice question), in case you are in another window. Turn it off with
`CCMINI_NO_BELL=1`. In the GUI, use the 🔔 button (section 4.1).

### 8.5 Hitting an API limit: continue automatically or yourself

When a turn stops on an API limit, such as a rate limit (429), the monthly usage limit set in the Console ("You will
regain access on …"), or an overloaded server (529), CodeBoy works out when the limit resets and asks:

```text
✗ Stopped (hit a usage limit)
⏸ Hit the API rate limit · resets around 14:05:30 (in 58s)
How should we continue?
❯ 1 Continue automatically when the limit resets (14:05:30)
  2 Always continue automatically after a limit (don't ask again)
  3 I'll continue myself later (notify me at reset)
```

- **Automatic**: the toolbar counts down (`⏸ limit · auto-continue in 52s`). At reset, CodeBoy sends
  `continue` itself and Claude carries on. Sending any other message before then cancels it. After 5
  automatic continues in a row that still hit the limit, the next one is left to you so it does not loop forever.
- **Manual**: you are told when the limit resets (terminal bell, or a notification in the GUI); type `continue`.

In the GUI the question is a choice card and the countdown shows in the bottom bar.

| Command | What it does |
|---|---|
| `/limit` | show the current choice and whether it is waiting |
| `/limit auto` / `manual` / `ask` | the default on a limit: automatic, manual, or ask (saved in `~/.config/claude-code-mini/prefs.json`) |
| `/limit cancel` | stop waiting |
| `/limit now` | try to continue right now |

`/limit` works at any time, also while waiting (for example to switch from manual to automatic). The default can
also come from `--on-limit auto|manual|ask` or the `CCMINI_ON_LIMIT` environment variable. In `-p` mode,
`--on-limit auto` waits for the reset and continues by itself (at most 5 times); without it, the reset time and
the `--resume` command to continue are printed.

"Resets around" means that the API didn't say when: limits per minute are over after about a minute. When a spending limit
from the Console is used up, the exact time is shown, often the first of next month, and the line after `→` says where to
raise it if you don't want to wait:

| What is used up | Where to raise it |
|---|---|
| your organization's own spending limit | [Spend limits](https://platform.claude.com/spending/spend-limits) |
| the spending limit of the key's workspace | [Workspaces](https://platform.claude.com/settings/workspaces) |
| the monthly maximum of your usage tier | [Rate limits](https://platform.claude.com/spending/rate-limits) |

Note: an empty credit balance ("credit balance is too low") is not a limit with a reset time. Top up in the Console.

### 8.6 Side questions, nudges, and catching up

- **`/btw <question>`** asks something on the side while Claude keeps working, for example
  `/btw what does parse_limit do?`. The answer comes from a separate process that knows the conversation but can only read
  files. It appears in its own panel and stays out of the conversation.
- **A nudge when Claude stops halfway.** When a turn ends with items on Claude's todo list still open, Claude is asked to
  continue them: at most twice per message, and not when it asked you a question or while a goal or a background task is
  running. `/poke off` turns this off.
- **`/catchup`** tells you what happened while you were looking elsewhere: in the GUI, the state, last answer and edited
  files of every other conversation; in the terminal, the background tasks and `/paralel` runs that finished.

## 9. Managing conversations

Claude Code saves every conversation automatically, per folder, in `~/.claude/projects/`.

| How | What it does |
|---|---|
| `codeboy -c` | continue the last conversation in this folder |
| `codeboy -r` | pick from a list of older conversations |
| `codeboy --resume <ID>` | continue a specific conversation (the ID is shown when you quit) |
| `/resume` | switch to an older conversation without quitting |
| `/clear` (or `/new`) | start a new conversation (the old context is dropped) |
| `/fork` | carry on in a copy of this conversation and try another direction; the original stays in the history |
| `/compact [instructions]` | summarize the conversation to free up context (a Claude Code command) |
| `/context` | show context usage, broken down by category |
| `/export` / `/export notes.md` | save this conversation as a Markdown file in the project folder |

Example list from `/resume` or `-r` (with how long ago and the git branch):

```text
Earlier conversations in this folder:
   1  5 minutes ago  run the tests, then fix whatever fails ⎇ main
   2    2 hours ago  add a CSV export feature ⎇ feature/csv
Choose (↑↓ then Enter, or a number · Esc to cancel) ›
```

The list shows the 20 newest, or the 200 newest when you can move through it with ↑/↓. `/search` finds older ones by
what was said in them (section 22), and `/resume ID` opens any of them.

When a conversation is continued, its last few messages are shown as a reminder. Claude Code's auto-compact stays
on: when the context is nearly full, the conversation is summarized automatically.

**Edit an earlier message (`/edit`).** Pick one of your messages (in the GUI: point at it and click ✎). Choose
whether the files go back too; the conversation then continues from just before that message, which is back in
the message box to change and send again. The original conversation stays in the history as it was (this is a new
branch of it).

## 10. Models, effort, and cost

| Alias | Model |
|---|---|
| `opus` (default) | `claude-opus-5-6` |
| `sonnet` | `claude-sonnet-5-6` |
| `haiku` | `claude-haiku-5-5` |
| `fable` | `claude-fable-5-2` |
| `opus-5.5` | `claude-opus-5-5` (previous version) |
| `sonnet-5.5` | `claude-sonnet-5-5` (previous version) |

This list is refreshed from the Claude Code engine every time it connects, so an alias always points to the newest
model known to the engine or to CodeBoy. Any other version can be typed as you say it: `/model opus 5.5`,
`--model sonnet-5.5`.

**Opus 5.6 needs 30-day data retention.** If your organization has zero data retention, Anthropic refuses it with an
error; use `opus-5.5`, which costs the same, or let an admin switch [data
retention](https://platform.claude.com/data-controls/retention) on for a workspace. Opus 5.6 and Sonnet 5.6 also use `medium` effort when you don't choose
one (Sonnet 5.5 used `high`): raise it with `/effort high` for difficult work.

- At startup: `codeboy --model sonnet` (or the full ID of any other model).
- During a session: `/model` lists the models with their prices to pick from (↑/↓ and Enter), `/model haiku`
  switches. In the GUI: the **Model** menu in the bottom bar, with the price per million tokens.
- `--effort low|medium|high|xhigh|max` sets how hard Claude thinks (`auto`: the model's own setting). Higher is
  more thorough, but slower and more expensive.
- Mid-session: `/effort` lists the levels to pick from, `/effort high` changes it from the next request on (no restart),
  and `/effort auto` goes back to the model's default. In the GUI: the **Effort** menu in the bottom bar.
- The model and effort you choose with `/model`, `/effort` or the GUI menus are also used the next time you start.
  `--model` and `--effort` win for that one run, and `-p` and `--queue` always use the defaults.
- `--budget 5` caps this session's cost at $5. When it is reached, Claude stops with
  `✗ Stopped: budget limit $5 reached.`
- `/cost` shows this session's total, then a summary from the record on your computer: today, the last 7 and the
  last 30 days, and per model. The record is `~/.local/share/claude-code-mini/usage.jsonl` (time, cost, tokens, model
  and folder; no conversation content).
- `/wrapped` shows your usage at a glance: turns, spend, busiest day, longest streak, favourite model and project
  (`/wrapped year`, `/wrapped all`; add `save` for a Markdown file).
- `/status` summarizes the session: folder, model, mode, auth source, session ID,
  Claude Code version, background tasks, goal, and cost.

**When the cache went cold.** Anthropic keeps the context of a conversation in a cache for about 5 minutes, which makes the
next message much cheaper. When you come back later than that, the whole context is read at full price again;
CodeBoy then says so, with the number of tokens and the extra cost. `CCMINI_NO_CACHE_NOTICE=1` hides the notice.

Saving money:

- Use `haiku` for light tasks (short explanations, renames) and `sonnet`/`opus` for heavy work.
- `/clear` when you switch topics, `/compact` when a conversation gets long.
- Attach only the files you need.
- Always set `--budget` for long or unattended jobs.

**Cost dashboard (GUI).** Click the cost in the bottom bar (or type `/cost`): today, 7 and 30 days and the number of
turns, a daily chart (point at or Tab to a day for its numbers), and the split per model and per project folder, with
a table view. It also shows your daily and monthly limits and what the prompt cache saved. It reads the local
`usage.jsonl`; the official bill is still the Anthropic console.

## 11. Background agents and commands

Claude can run long commands (dev servers, builds, test suites) or sub-agents in the background while it keeps
helping you. Just ask, for example:

- "run npm run dev in the background, then check that the home page loads"
- "use a background agent to find every use of the calculate_tax function; meanwhile, explain the folder structure"

While tasks run, the toolbar looks roughly like this:

```text
  ⏵⏵ auto-accept edits (shift+tab)  ·  opus-5-6 · context 9% · $0.0412  ·  ⧗ 2 background (/tasks)
  ⧗ #1 Run the dev server · bash · 1m 05s · ⎿ ready on http://localhost:3000
  ⧗ #2 Find uses of calculate_tax · agent · 40s · 12 tools · 8.1k tokens · Grep(calculate_tax)
```

- Progress is shown live under the prompt and refreshes every second, even while you type. For a command you see its
  last output line; for an agent, its latest activity.
- The agents' activity log is printed above the prompt. `/tasks log` turns it off or on.
- When a task finishes, CodeBoy announces it and Claude **automatically follows up on the result**
  (`✓ Auto-response done`). Esc stops that automatic response.
- Permission requests from background agents appear above the prompt, with the agent's name.

| Command | What it does |
|---|---|
| `/tasks` | list all agents and background tasks (running and finished) |
| `/tasks 2` | details of task #2: the task, latest activity, and the last output (command) or report (agent) |
| `/tasks log` | turn the on-screen activity log on or off |
| `/stop 2` | stop task #2 (`/kill 2` works too) |
| `/stop all` | stop every background task |

Background tasks stop when the Claude process is closed (`/exit`, `/clear`, `/resume`); CodeBoy asks you
first. In `-p` mode, CodeBoy waits for all background tasks (and Claude's follow-up on their results) to
finish before it exits.

## 12. /goal: keep working until it's done

`/goal` makes Claude keep working until a condition you define is met. It uses Claude Code's own `/goal`: every time
Claude is about to stop, an evaluator (a small model) reads the conversation and judges whether the condition is
met. If it is not, Claude keeps working in the same turn.

Example:

```text
› /goal all tests pass (python3 -m unittest exits 0) and git status is clean, at most 20 turns
🎯 Goal set: all tests pass (python3 -m unittest exits 0) and git status is clean, at most 20 turns
   Claude starts working on it right away. Each time it wants to stop, a checker (a small model, billed per check) …
   …
🎯 Goal check #1 · not met yet · git status still shows uncommitted changes
   …
🎯 Goal ended: all tests pass (…) · 1 check · 1m 12s · cost $0.0831
   the checker judged the condition met — or impossible to reach; see Claude's last answer above.
```

`Goal set` is followed by a short explanation the first time. `Goal check #1 · not met yet` is followed by the
evaluator's reason. `Goal ended` shows checks, duration, and cost.

| Command | What it does |
|---|---|
| `/goal <condition>` | set a goal (replacing the previous one) and start right away |
| `/goal` | status: condition, duration, number of checks, the last check's reason, cost since the goal was set |
| `/goal clear` | cancel the goal (also: `stop`, `off`, `reset`, `none`, `cancel`, `batal`, `hapus`) |

Good to know:

- While a goal is active, the toolbar shows `🎯 goal · 2m 10s · 3 checks` (with `⏸` when paused), and `/status` has a
  Goal row.
- The goal stays active across your next messages, until the evaluator judges it done or you cancel it.
- **Esc** only pauses the goal (`⏸ Goal paused · stopped by user`). Send any
  message (e.g. `continue`) to resume.
- If Claude is judged not done several times in a row without using any tool, the turn is ended forcibly and the
  goal is paused. This usually means the condition cannot be proven from the conversation, or Claude needs input
  from you. The limit is Claude Code's default (8) and can be changed with `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`.
- `🎯 Goal ended` is deliberately neutral: Claude Code does not say whether the condition was **met** or the
  evaluator judged it **impossible**. Read Claude's last answer to be sure.
- Continuing a conversation (`--resume`, `-c`) also restores an unfinished goal; `/clear` cancels it.
- In `plan` mode Claude cannot edit files, so a goal that needs file changes can never be met (CodeBoy warns
  you). In `default`/`acceptEdits` mode, commands that are not allowed yet are still asked; answer `2` (don't ask
  again), or use `--yolo` in a sandbox if you want to leave it running unattended.
- Each check is one small API call: cheap, but counted. The number of checks appears in the turn statistics
  (`🎯 N checks`).

Writing good conditions:

| ✅ Good | ❌ Not so good |
|---|---|
| `pytest -q exits 0 and git status is clean, at most 20 turns` | `the code is tidy` |
| `curl -s localhost:8000/health returns {"ok":true}, at most 15 turns` | `the server runs fine` |
| `docs/API.md exists and covers every endpoint in app/routes.py` | `the docs are complete` |

Two principles: (1) the condition can be proven from output visible in the conversation, because the evaluator
does not run anything itself; (2) set a turn limit, because there is none by default.

## 13. One-shot mode (-p) for scripts and CI

```bash
codeboy ~/project -p "explain this repo's architecture in 10 points" > summary.txt
codeboy . --model haiku -p "find forgotten TODOs and list them"
codeboy . --budget 3 -p "/goal all tests pass (pytest -q exits 0), at most 20 turns"
```

- The banner is not shown; Claude's activity and answer are printed as plain text.
- Prompts that start with `/` are sent as they are, e.g. `-p "/compact"` or `-p "/goal …"`.
- **Piped input** is sent after the prompt (up to 1 million characters), e.g.
  `git diff | codeboy . -p "review these changes"` or `codeboy . -p "why did it fail?" < build.log`.
  Use `-p -` when the whole prompt comes from the pipe: `cat task.txt | codeboy . -p -`.
- **`--output-format json`** prints one JSON object on stdout, while Claude's activity still shows on stderr. Handy
  for scripts and CI:

  ```bash
  codeboy . -p "summarize the README" --output-format json > result.json
  ```

  ```json
  {"type": "result", "is_error": false, "exit_code": 0, "result": "…Claude's answer…",
   "session_id": "9f09…", "model": "claude-sonnet-5-6", "num_turns": 1, "duration_ms": 4210,
   "cost_usd": 0.0123, "usage": {"input_tokens": 1200, "output_tokens": 310, …}, "error": null}
  ```

  On failure, `is_error` is `true`, `exit_code` matches the process exit code, and `error` says why (for example a
  permission question that cannot be asked without a terminal). Get the answer with `jq -r .result result.json`.
- CodeBoy waits for background tasks to finish before it exits, for at most 30 minutes (change it with
  `CCMINI_BG_TIMEOUT`, in seconds; `0` = no limit). If the wait runs out, the exit code is 1.
- If a goal is unfinished, it prints the command to continue: `codeboy <folder> --resume <ID>`. Continue
  interactively, or keep it unattended with `codeboy <folder> --resume <ID> -p "continue"`.

Exit codes:

| Code | Meaning |
|---|---|
| `0` | success |
| `1` | failure: an error, the budget ran out, a permission prompt with no terminal to answer it, a missing API key, or the Claude engine failed to start |
| `3` | a `/goal` is unfinished, was refused, or was dropped after an error |
| `130` | interrupted with Ctrl+C in a terminal |

In a script:

```bash
if codeboy . --budget 2 -p "/goal pytest -q exits 0, at most 15 turns"; then
  echo "done"
else
  echo "not done (exit $?)"
fi
```

About permissions: in `-p` mode, permission prompts still appear when there is a terminal. In CI or cron (no
terminal), they are denied automatically (`✗ Bash permission denied: no terminal to answer.`), the turn stops, and
the exit code is 1. Prepare permission rules in `.claude/settings.json` (section 15), or run in a disposable
container with `--yolo`.

## 14. Claude Code built-in and custom commands

The commands handled by CodeBoy itself are listed in appendix B. Any other command Claude Code knows is
passed through as is, for example:

- `/compact [instructions]` to summarize the conversation.
- `/init` to create a `CLAUDE.md` based on the project.

The full list (it depends on your Claude Code version and your project) is in `/help`, under "Claude Code / project
commands", and appears when you press Tab after `/`.

### Custom commands

Create a Markdown file in the project's `.claude/commands/`. The file name becomes the command name:

```bash
mkdir -p .claude/commands
cat > .claude/commands/release.md <<'EOF'
Prepare release $ARGUMENTS:
1. Update CHANGELOG.md from the commits since the last tag.
2. Bump the version in pyproject.toml.
3. Run the tests; stop if anything fails.
EOF
```

Then type `/release 1.4.0` in CodeBoy. `$ARGUMENTS` is replaced with the text after the command name.

## 15. Per-project configuration

By default CodeBoy reads **project-level** settings only:

| File | Purpose |
|---|---|
| `CLAUDE.md` | standing instructions for Claude: how to run tests, code style, things to avoid. Create it with `/init`, add to it with `# note`. |
| `.claude/settings.json` | shared permission rules (fine to commit) |
| `.claude/settings.local.json` | personal permission rules; answers of "2 (don't ask again)" are saved here. Best added to `.gitignore`. |
| `.claude/commands/*.md` | custom commands (section 14) |
| `.codeboy.json` | project actions for `/run` (section 20), ready-made prompts (section 22), and commands the guard asks about (section 6.8). A project that only has `.claude-code-mini.json`, the name up to version 1.9.0, works too |

User-level settings (`~/.claude/settings.json`, `~/.claude/CLAUDE.md`, and the skills, agents, commands and
plugins in `~/.claude/`) are not used, so hooks or plugins from a regular Claude Code installation don't run (and
spend API money) by accident. To use them, start with `--user-settings` (or set `CCMINI_USER_SETTINGS=1`). `/status`
shows which settings are loaded. The API-key safeguard still applies: if user settings make Claude use another
login, CodeBoy stops (section 18).

Example `.claude/settings.json`:

```json
{
  "permissions": {
    "allow": ["Bash(npm test:*)", "Bash(npm run lint)", "Bash(git status)", "Bash(git diff:*)"],
    "deny": ["Bash(git push:*)", "Read(./.env)"]
  }
}
```

## 16. Using it on an Ubuntu server over SSH

```bash
ssh -i key.pem ubuntu@SERVER-ADDRESS
sudo apt update && sudo apt install -y python3 python3-venv git tmux
git clone https://github.com/imransetiadi/claude-code-mini.git
python3 claude-code-mini/claude-code-mini.py --setup
```

Then store your API key (section 3.3, bash version) and, if asked, add `~/.local/bin` to your PATH.

Use **tmux** so your work survives a dropped SSH connection:

```bash
tmux new -s ccm              # open a tmux session named ccm
codeboy ~/project   # work as usual
# detach: press Ctrl+B, then D (CodeBoy keeps running on the server)
tmux attach -t ccm           # reattach later
```

Tips:

- Don't run it as root. Claude Code refuses YOLO mode for root (except with `IS_SANDBOX=1` in a disposable
  container/VM).
- Want to run it straight from your laptop without opening a shell, like `ssh server 'CodeBoy … -p …'`?
  Ubuntu's default `~/.bashrc` returns early for non-interactive shells, so a PATH line near the bottom is never
  read. Use the full path: `ssh server '~/.local/bin/codeboy … -p …'`. A key saved with `--set-key` (or
  the installer) is still found, because CodeBoy reads it from `~/.config/claude-code-mini/api_key` by
  itself.

### 16.1 The GUI on a server through an SSH tunnel

The GUI also works for CodeBoy running on a server. On the server (preferably inside tmux):

```bash
codeboy ~/project --gui --no-browser
```

Then, on your laptop, forward the port over SSH and open the address printed on the server (including `?t=…`) in
your laptop's browser:

```bash
ssh -i key.pem -L 8765:127.0.0.1:8765 ubuntu@SERVER-ADDRESS
```

If the server uses another port (it is part of the printed address), replace both `8765`s with it. The GUI server
still only listens on the server's `127.0.0.1`, so it is not exposed to the internet; you reach it only through your
SSH tunnel.

### 16.2 The GUI from your phone or another computer (`--host`)

- `--host tailscale`: reachable over [Tailscale](https://tailscale.com) (encrypted, only your own devices). The
  recommended way.
- `--host 192.168.1.5` (this computer's LAN address) or `--host 0.0.0.0` (every network): reachable on the local
  network over plain HTTP, so only on a network you trust.

The terminal then prints an address for other devices (`From a phone / another computer:`), still with the token:
open it on the phone. Anyone with that address can drive Claude on this computer, including running commands, so
don't share it, and don't combine it with `--yolo`. Host names other than this computer's are refused (DNS rebinding
protection); add a Tailscale MagicDNS name with `--allow-host name.tailnet.ts.net` to use it.

The address is also shown as a QR code to scan with your phone, in the terminal (`CCMINI_NO_QR=1` hides it) and under
**⋯ → Open on your phone**. On the computer itself the window opens as usual.

If the page doesn't open on the phone: check that the phone is on the same Wi-Fi (or that Tailscale is on). On Windows,
when the firewall asks about Python the first time, choose **Allow** for private networks.

What is different on a phone:

- **Enter on the on-screen keyboard** starts a new line; the arrow button sends the message.
- **The screen turning off, or a change of network,** doesn't stop Claude. When you open the page again it reconnects by
  itself and shows what happened in the meantime.
- **The microphone button is hidden** on an `http://` address with an IP number, because browsers only allow the
  microphone on `https` or `localhost`. Use the microphone key of the phone's keyboard.
- **Notifications** while the page isn't open: set them up with `/notify` (section 22), for example through the ntfy app.

## 17. Updating and uninstalling

Updating to the newest version takes one command:

```bash
codeboy --update
```

It downloads `claude-code-mini.py` from the newest [release](https://github.com/imransetiadi/claude-code-mini/releases) on
GitHub and installs it with its libraries (including the Claude Code engine) next to the version you have. Windows of
CodeBoy that are open can stay open, but they keep using the old version until you close and reopen them.

**If something goes wrong halfway**, you keep the version you had. The new version is first installed beside it, then really
started once, and only then does the `codeboy` command switch to it, in a single step. So when the connection drops,
the disk is full, a library can't be installed, the new version doesn't run on your computer, or the computer is switched off
in the middle, the command still starts the old version. `--update` ends with what happened, for example:

```text
✗ Version 1.9.1 wasn't installed: the disk is full (212 MB free; it needs about 1 GB for a moment). Nothing was changed: you still have version 1.9.0.
```

When the update was cut off without a chance to say so (the terminal was closed, the power went out), CodeBoy tells
you the next time you start it. What the unfinished update left is cleaned up by itself; just run `--update` again.

For a moment an update needs about 1 GB of free disk space. Afterwards the version before it stays, for `--rollback`; files
that are the same in both take up space only once.

Before anything is replaced, the file has to match the SHA-256 checksum that GitHub has for that release. That catches a
download that was cut off or changed on the way. It doesn't protect against someone who can publish releases in this
repository, because the checksum comes from the same place. The installers check the file in the same way.

**In the GUI**, the strip at the top of the page (or **⋯ > Check for updates**) does the same with a button. You can keep
working while it installs. Then choose **Restart now**, or **Restart when Claude is done**: the app starts again on the same
address, the page reloads by itself, and your open conversations and unsent text come back. If you restart while Claude is
working, that answer and the command it is running stop; the conversation comes back, and a message Claude hadn't read yet is
in the message box, ready to send again. A new version that
doesn't start is not switched to. When an update fails, the strip says why, and you keep working in the version you have.

**Going back.** Every update keeps the version it replaces, with its libraries, so going back takes a moment and needs no
internet. If the new one gives you trouble:

```bash
codeboy --rollback          # the version you had before the update
codeboy --rollback 1.5.0    # or one specific release
```

Running `--rollback` again returns to the newer version. Your conversations, settings and API key are not touched.
`codeboy --doctor` shows which version is kept. When no other version is kept, `--rollback` says so and changes
nothing; name the version you want, as in the second line.

You don't have to check by hand: about twice a day CodeBoy looks at GitHub in the background. When a newer
version is out, it prints `⬆ A new version of CodeBoy is available. Update with:  codeboy --update`
when it starts, and the GUI shows the strip at the top of the page. Turn the check off with `CCMINI_NO_UPDATE_CHECK=1`.

Running the installer command again ([section 3.0](#30-the-fastest-way-the-one-command-installer)) works too.

If you installed by hand from a `git clone`, `--update` updates the installed command but not your clone. To keep
both in step, update from the clone instead:

```bash
cd ~/claude-code-mini     # the folder you cloned
git pull
python3 claude-code-mini.py --setup
```

To update only the libraries (e.g. `claude-agent-sdk`, which brings a newer Claude Code engine):

```bash
codeboy --setup
```

To uninstall the app with its own window, see [section 3.8](#38-the-app-with-its-own-window). For the rest, remove the app icon
first (section 3.7), then the files:

```bash
codeboy --remove-app
rm -f ~/.local/bin/codeboy ~/.local/bin/claude-code-mini ~/.claude-code-mini_history
rm -rf ~/.local/share/claude-code-mini ~/.config/claude-code-mini
```

Also delete the installer's block, from `# >>> claude-code-mini >>>` to `# <<< claude-code-mini <<<` (or the
`export ANTHROPIC_API_KEY=…`/PATH lines you added yourself), in `~/.zshrc`, `~/.bashrc` or `~/.bash_profile`, and the
cloned folder if there is one. Conversation history lives in `~/.claude/projects/` (shared with the official Claude
Code); delete it by hand if needed.

On Windows (PowerShell), to update:

```powershell
cd ~\claude-code-mini; git pull; py claude-code-mini.py --setup
codeboy --setup    # libraries only
```

Other CodeBoy windows can stay open while you update. To uninstall, close them first:

```powershell
codeboy --remove-app
Remove-Item "$HOME\.local\bin\codeboy.exe*", "$HOME\.local\bin\claude-code-mini.exe*", "$HOME\.claude-code-mini_history" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$HOME\.local\share\claude-code-mini"
[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", $null, "User")    # if you no longer need the key
```

### 17.1 Changing your API key (rotate)

Want to replace your API key, for example to rotate it regularly or because the old one leaked? Create a new key on
the [API keys](https://platform.claude.com/settings/keys) page, then run:

```bash
codeboy --set-key
```

```text
Current API key: sk-ant-…a1b2 (~/.config/claude-code-mini/api_key)
Create a new key at https://platform.claude.com/settings/keys (it starts with sk-ant-…).
Paste the new API key (hidden; empty Enter = cancel):
→ Checking the key with Anthropic …
✓ Key accepted by Anthropic
✓ New API key saved: sk-ant-…c3d4 (~/.config/claude-code-mini/api_key)
  CodeBoy uses the new key right away, also in terminals that are already open.
  A CodeBoy (or GUI) that is already running keeps the old key until you close and reopen it.
  Tried it and it works? Delete the old key (sk-ant-…a1b2) at https://platform.claude.com/settings/keys
```

Keys are only ever shown masked: the `sk-ant-` prefix and the last 4 characters. What happens:

1. The new key is checked with Anthropic first. A rejected key (`Key rejected by Anthropic (401)`) is not saved, and the
   old one stays in use. An empty Enter cancels.
2. The new key replaces the old one in the same place: `~/.config/claude-code-mini/api_key` on macOS and Linux, the
   user environment variable `ANTHROPIC_API_KEY` on Windows.
3. Terminals that are already open still carry the old key in their environment. CodeBoy recognizes it as
   a replaced key (it only remembers its SHA-256 fingerprint, never the key) and uses the new one, so you don't have
   to open new terminals. A CodeBoy that is running, the GUI included, keeps the old key until restarted.
4. If `~/.zshrc` or `~/.bashrc` still has a hand-written `export ANTHROPIC_API_KEY=…` line (from the older manual
   install), it offers to replace that line with one that loads the saved key, so other programs get the new key
   too.

Once the new key works, delete the old one on the [API keys](https://platform.claude.com/settings/keys) page. For
scripts: without a terminal, `--set-key` reads the key from its input, for example
`codeboy --set-key < new-key.txt`.

### 17.2 Back up, or move to another computer

```bash
codeboy --backup                 # a file in your home folder
codeboy --backup ~/usb/          # or in this folder, or under this name
```

This saves your settings, saved prompts, cost record and conversations in one file,
`codeboy-backup-DATE.zip`. In the GUI it is under **⋯ > Back up and restore**, where you can also choose which
projects' conversations go in.

**What isn't in it**, because the file would then work like a password:

- your API key. On the other computer, save it with `codeboy --set-key` (section 17.1);
- the phone notification address (`/notify`);
- MCP servers: they are in each project's `.mcp.json`, often with a token.

Keys and tokens inside conversations are taken out as well when they have a known form (Anthropic, OpenAI, GitHub, GitLab,
Slack, AWS, Google, npm, Telegram, private keys), and CodeBoy says how many. It can't recognize every secret, and
conversations hold what you typed and parts of your files, so keep the backup to yourself. Your project files, attachments
and the file versions for `/rewind` are not in it either.

On the other computer, install CodeBoy and restore the file:

```bash
codeboy --restore ~/Downloads/codeboy-backup-2026-12-22-1800.zip
```

It first shows what is in the file and asks. **Nothing that is there already is deleted or replaced:**

- a conversation that is already there is skipped, or gets the messages it lacks. When both sides went on in their own way,
  the backup's becomes a second conversation with "(backup)" in its title;
- a setting that is different there stays, unless you choose the backup's. Settings that make Claude ask less
  (`/guard off`, auto mode) or that run a command (`/statusline`) are each asked about;
- a saved prompt with the same name comes beside yours.

Restore only files you made yourself: Claude reads a restored conversation when you continue it. Close conversations that
are open in another window first.

**From Windows to a Mac or Linux, or the other way around.** That works with the same file: folders are rewritten the way the
new computer writes them, and Claude is told about the new folder and system when you continue a conversation. A
`/statusline` command from another system is marked as such, because it may not work there.

**Where the projects go.** Conversations belong to a folder. A project in your home folder is looked for at the same place in
the new home folder. One from somewhere else, such as `D:\work\shop` on a computer without a `D:` drive, goes to its own name in
the home folder (`~/shop`), or to `~/work/shop` when two projects have the same name. Conversations from a worktree (section 20)
go to the project itself. Is a project somewhere else? The GUI has a box for each one; in the terminal, say it with `--map`, as
often as needed:

```bash
codeboy --restore backup.zip --map "C:\Users\dana\code=/home/dana/projects"
```

A folder above the projects is enough, and an empty new folder (`--map "/old/app="`) leaves that project out.

A project folder that isn't there yet is no problem: its conversations are kept, and they show up once you copy or clone the
project to that folder and open it. The folders that are still missing are listed at the end. If you put the project somewhere
else after all, restore the same file again with that folder; what is there already is not doubled.

## 18. Troubleshooting

Start with the self-check. It verifies the version, the libraries, the Claude Code engine, the command and your
PATH, the API key (with one free request to Anthropic) and Git, and prints the fix next to anything that is wrong:

```bash
codeboy --doctor
```

```text
>_ codeboy --doctor
✓ Version    1.6.0 (5d6dbc3, ~/.local/share/claude-code-mini/claude-code-mini.py) · same as GitHub
✓ System     Darwin 25.6.0 · arm64 · Python 3.13.5 (…/venv/bin/python)
✓ Libraries  claude-agent-sdk 0.2.201 · rich 15.0.0 · prompt_toolkit 3.0.53
✓ Previous   1.5.0, claude-agent-sdk 0.2.189 is kept (codeboy --rollback goes back to it)
✓ Engine     Claude Code 2.1.354 (bundled with claude-agent-sdk)
✓ Command    ~/.local/bin/codeboy (on PATH)
✓ App icon   ~/Applications/CodeBoy.app
✓ API key    sk-ant-…a1b2 (saved) · accepted by Anthropic
✓ Git        installed
✓ Log        ~/.local/share/claude-code-mini/logs/claude-code-mini.log · 12 KB

✓ All good.
```

`✓` is fine, `!` is a warning, `✗` needs fixing; the
line after `→` is the command to run. When you ask someone for help, send them this output (the key is masked).
`codeboy --version` prints the versions on one line.

**Logs and a bundle for bug reports.** CodeBoy records the important events (start, connecting to the
engine, errors, the result of every turn, limits) in `~/.local/share/claude-code-mini/logs/claude-code-mini.log` (up
to 1 MB, plus 3 older files). Your messages are not logged, API keys are masked and your home folder is written as
`~`. `codeboy --doctor --bundle` runs the check above and saves its output, the logs and `prefs.json` to one
zip file in the current folder, ready to attach to a bug report. Turn logging off with `CCMINI_NO_LOG=1`.

| Symptom | Cause and fix |
|---|---|
| `ANTHROPIC_API_KEY is not set.` | No key is saved yet. Save one with `codeboy --set-key` (section 3.3). |
| `✗ Stopped: Claude is using auth '…', not ANTHROPIC_API_KEY.` | The Claude engine is using another login, so CodeBoy stops on purpose to avoid drawing on a subscription. Make sure `ANTHROPIC_API_KEY` is exported in the same terminal. |
| `✗ Requires Python 3.10 or newer` | Install a newer Python (sections 2.1–2.3), then run `--setup` with it. |
| `✗ Couldn't create the virtualenv`, or an error about `ensurepip` | Ubuntu/Debian: `sudo apt install -y python3-venv`, then repeat `--setup`. |
| `✗ pip install failed` | Check your internet/proxy access to PyPI, then repeat `--setup`. |
| `codeboy: command not found` | `~/.local/bin` is not on your PATH (section 3.2), or open a new terminal. |
| Installer: `Key rejected by Anthropic (401)` | The key is mistyped, was deleted, or belongs to another workspace. Create a new one (section 2.4) and paste it again. |
| An invalid or deleted API key | Create a new key (section 2.4) and save it with `codeboy --set-key` (section 17.1). |
| Installer: `Could not check the key` | The installer couldn't reach `api.anthropic.com`. The key is saved anyway; check your internet, proxy or firewall. |
| Windows: `running scripts is disabled on this system` | You ran the downloaded `install.ps1` file directly. Use the `irm … \| iex` line, or `powershell -ExecutionPolicy Bypass -File install.ps1`. |
| `Claude Code binary not found.` | The library install is incomplete. Run `python3 claude-code-mini.py --setup`. |
| `✗ The Claude Code engine failed to start` | Check internet/proxy access to `api.anthropic.com` and that the API key is valid, then update with `--setup`. Details from the engine appear above this message. |
| `Tool output is too large for the buffer (64 MB)` | Start with `--buffer-mb 128`, or ask Claude to read files in parts. |
| `✗ Stopped (API error)` | The line after `→` says what to do: save a working key, [add credit or check your payment](https://platform.claude.com/settings/billing), pick another model with `/model`, or check your connection with `codeboy --doctor`. The line that starts with `⚠ API error:` has the API's own words. |
| `⚠ Rate limit: …`, or `API limit reached. How should we continue?` | Your account's API limit was reached. Continue automatically when it resets, or later yourself (section 8.5), and check your limits in the Claude Console. |
| GUI: `This conversation stopped: …` | Only this conversation stopped. Fix what the message says (for example, put the project folder back) and press **Try again**. |
| `⚠ … was damaged` when it starts | A settings file (`prefs.json` or `config.json`) couldn't be read, for example after a power cut. It is kept next to the new one as `….damaged-….json`: copy what you still need from it, then delete it. |
| Something broke after an update | `codeboy --rollback` goes back to the version you had (section 17). |
| `Claude Code refuses YOLO mode when run as root/sudo` | Run as a normal user. In disposable containers/VMs only: `IS_SANDBOX=1`. |
| Alt+Enter doesn't add a new line (macOS) | Enable "Use Option as Meta key" in Terminal, or end the line with `\`. |
| Alt+Enter switches to full screen (Windows Terminal) | That is a Windows Terminal key. End the line with `\` and press Enter. |
| `python` opens the Microsoft Store (Windows) | Python is not installed, or use `py`. Install it with `winget install -e --id Python.Python.3.13`. |
| `The term 'codeboy' is not recognized…` (Windows) | `%USERPROFILE%\.local\bin` is not on your PATH (section 3.5), or open a new terminal. |
| `✗ pip install failed` with `Access is denied` / WinError 5 or 32 (Windows) | Another CodeBoy window is still using the library files. Close it, then repeat `--setup`. |
| Odd codes like `←[32m` appear, or the prompt looks broken (Windows) | Run it in Windows Terminal, not in the mintty Git Bash window or MobaXterm's local terminal. |
| Windows: `irm: command not found` and `iex: command not found` | The Windows installer line was typed into a bash terminal (MobaXterm, Git Bash, Cygwin). Open PowerShell (Windows key, type `PowerShell`) and run it there. |
| Activity lines show `PowerShell(…)` instead of `Bash(…)` (Windows) | Git for Windows is not installed: `winget install -e --id Git.Git`, then open a new terminal. If Git lives somewhere unusual, set `CLAUDE_CODE_GIT_BASH_PATH` to its `bash.exe`. |
| `The Claude Code engine (claude.exe) wasn't installed` (Windows ARM64) | Use the x64 build of Python, or `irm https://claude.ai/install.ps1 \| iex`, then repeat `--setup`. |

## 19. FAQ

**How much does it cost?**
It depends on the model and the length of the work; Anthropic bills per token. The cost per turn and the session
total are always visible (in the toolbar, on the `✓ Done` line, and via `/cost`). The example in section 4
(Sonnet, 5 steps) cost about $0.03. Cap it with `--budget`.

**Does it use my Claude Pro/Max subscription quota?**
No. CodeBoy only runs with `ANTHROPIC_API_KEY`; if it detects any other login source, it stops.

**Is there a GUI?**
Yes: `codeboy --gui` opens the interface in your browser, with the same features as the terminal version (section 4.1).

**How is it different from the official Claude Code?**
The engine is the same. CodeBoy adds an English or Indonesian interface, live cost and token info,
background-task monitoring in the toolbar, and the API key safeguard. On the other hand, a few things are not
available: IDE integration and subscription login. Your user-level settings are only loaded with `--user-settings`
(section 15).

**Does it work on Windows?**
Yes, on Windows 11 (sections 2.3 and 3.5). Git for Windows is recommended so that Claude can use Bash. WSL (Ubuntu)
works too; follow the Ubuntu steps there.

**Where are conversations stored?**
In `~/.claude/projects/`, in Claude Code's format. Your typing history is in `~/.claude-code-mini_history`.

## 20. Git: changes, commits, pull requests, worktrees

CodeBoy records what each turn changed (with git, without touching your staging area or history; files in
`.gitignore` are skipped). When files changed, the turn ends with a line like:

```text
📝 2 file(s) changed +6 −1 · calculator.py, test_calculator.py · /diff turn for details · /commit to commit
```

| Command | What it does |
|---|---|
| `/diff turn` | the last turn's diff only |
| `/diff` | everything not committed yet |
| `/diff branch` | the whole branch compared to main/master |
| `/diff stat`, `/diff turn app.py` | only the file list / only some files |
| `/commit` | commit all changes; Claude (Haiku) writes the message from the diff, you approve it (↑↓ + Enter), edit it, or cancel |
| `/commit <message>` | commit right away with that message |
| `/pr` | commit what is left, create a `ccm/<title>` branch when on main, push, and run `gh pr create` with a title and description from Claude (needs a signed-in `gh`) |

After `/pr` creates a branch from main, **local main is reset to `origin/main`** (the commits now live on the new
branch), so your next `git pull` stays clean. When the branch **already has an open pull request**, `/pr` just pushes
the new commits to it.

In a huge folder where this takes more than 3 seconds, the line after each turn turns itself off for that session; `/diff`
keeps working. `CCMINI_NO_TURN_DIFF=1` turns it off for good.

**A second pair of eyes (`/autoreview`).** After each turn that changes files, a second, cheaper model (Haiku) reads the
diff in the background and lists real bugs it sees, or says it found none. `/autoreview on` is remembered,
`/autoreview now` reviews the last turn once. It costs a little per turn, so it is off by default.

**Watch CI (`/pr watch`).** Checks this branch's pull request (or `/pr watch 12` for PR 12) every 30 seconds. When a
check fails, Claude gets the failure log and is asked to fix it and push to the same branch (up to 3 times, once per
commit). When everything is green you get a notification. The CI state shows in the toolbar; `/pr watch stop` stops
watching.

**Worktrees.** `codeboy --worktree login-fix` creates a separate working copy under
`~/.local/share/claude-code-mini/worktrees/` on branch `ccm/login-fix` and starts the session there; your main checkout
is not touched. Running the same command again continues that worktree.

| Command | What it does |
|---|---|
| `/worktree` | list this repo's worktrees: main and the ones CodeBoy made (name, branch, clean or ±files) |
| `/worktree remove <name>` | remove a worktree; if it has uncommitted changes you are asked first. Its branch is kept |
| `/worktree remove <name> --force` | remove without asking |
| `/worktree prune` | clean up records of worktrees whose folder is gone |

A session can't remove the worktree it is running in.

**Project actions.** Keep the commands you run often in `.codeboy.json` (T3 Code's `t3.json` format is read
too):

```json
{ "scripts": [
  { "name": "Setup", "command": "pip install -r requirements.txt", "runOnWorktreeCreate": true },
  { "name": "Test", "command": "pytest -q" } ] }
```

`/run` lists them, `/run test` or `/run 2` runs one (its output goes to Claude). Actions with `runOnWorktreeCreate` run
once when a new worktree is created, after you have confirmed them (section 22). In the GUI they are in the **▶ Actions** menu, and changes are in the **Changes**
panel (the branch button in the top bar, or Ctrl+Shift+G).

## 21. Parallel conversations (GUI and terminal)

The GUI can run several conversations at once, each with its own Claude process. While Claude is working, **+ New**
doesn't stop it; it asks where to open the new conversation instead:

- **In the same folder**: quick; fine for questions or tasks that don't touch the same files.
- **In a separate worktree**: the new conversation gets its own folder and branch (`ccm/paralel-…`), so the two
  can't overwrite each other's files. Merge it later with `/pr` or `git merge`, then remove it with
  `/worktree remove`.

Clicking an old conversation in the history while Claude works also opens it alongside. The **Running** list in the
sidebar shows every open conversation and its state (working, waiting for you, ready, plus its worktree name), and
the number on the sidebar button counts them. ✕ closes one (its process stops, the conversation stays in the
history). Up to 8 at once.

**In the terminal:** `/paralel <task>` (alias `/parallel`) runs another task at the same time as a background
`codeboy -p` run (add `--worktree` for its own folder and branch). The toolbar shows `⧉ 1 parallel` while it
runs and tells you when it is done; `/paralel` lists the runs, `/paralel 2` shows a result and the `--resume` command
to continue that conversation interactively, and `/paralel stop 2` stops one. Nobody can answer permission prompts in
the background, so it runs in `acceptEdits` (file edits allowed; commands only if your rules allow them). Its cost
shows in the cost dashboard and `/cost`, not in the session total in the toolbar.

**When one of them fails** (its folder was moved, or its Claude process keeps stopping), only that conversation stops: it
says why and shows a **Try again** button, and the others keep working. Its unsent message goes back to the message box.

**They don't trip over each other.** When one conversation changes a file that another open one has read, the other shows a
notice, and Claude there is told to read the file again with your next message.

**Idle conversations sleep.** After 30 minutes without work, a conversation stops its Claude process to free memory. It
wakes up, with everything it knew, when you send the next message (a few seconds). `CCMINI_HIBERNATE_MIN` sets the
minutes; `0` turns it off.

**The budget covers all of them.** `--budget 5` in the GUI caps the *total* of all conversations, including closed
ones. The bottom bar shows `this conversation's cost · all $…`. Once the total is used up, running turns are
stopped and new messages are refused.

## 22. More tools: budgets, notifications, search, issues, queue

**Spending limits per day and month.** `--budget` caps one session; `/budget` caps the days and months across every
session on this computer:

```text
/budget day 5        at most $5 per day
/budget month 50     at most $50 per calendar month
/budget              show what is set and how much is used
/budget day off      remove a limit
```

You get a warning at 80%. At 100% the turn that is running stops after its current step (background agents too), and
new messages are refused until the next day or month, or until you raise the limit; what you typed is put back in the
message box. The step that crosses the limit is still paid for, so the total can end up slightly above it. Amounts come
from the local cost record, so they are an estimate, and your official bill is in the Anthropic Console. `CCMINI_BUDGET_DAY` and
`CCMINI_BUDGET_MONTH` set the same limits from the environment, handy for scripts and CI.

**Notifications on your phone.** `/notify` sends a short message when Claude finishes a long turn, needs your answer,
or a spending limit is reached:

```text
/notify ntfy:my-secret-topic                    the free ntfy app (subscribe to the same topic on your phone)
/notify telegram:<bot token>/<chat id>          a Telegram bot
/notify https://hooks.slack.com/services/...    Slack, Discord, or any webhook URL (it gets JSON)
/notify email:you@example.com                   e-mail, through the server in CCMINI_SMTP_URL
/notify test                                    send one now
/notify off
```

The message holds only the project folder's name, how long the turn took and what it cost: never your prompts or
Claude's answers. The address is a secret (anyone who knows an ntfy topic can read it), so it is stored in a file
only you can read and is masked in `--doctor --bundle`. `CCMINI_NOTIFY_URL` sets it from the environment and
`CCMINI_NO_NOTIFY=1` turns it off.

E-mail needs a mail server, given in the environment so the password stays out of codeboy's files:
`CCMINI_SMTP_URL=smtps://you%40gmail.com:app-password@smtp.gmail.com:465` (or `smtp://…:587`, which must offer STARTTLS
before the password is sent). `CCMINI_SMTP_FROM` sets the sender; by default it is the user name.

**Find an old conversation by what was said.** `/search login bug` lists the conversations in this folder that
contain all those words, with the matching line; `/search --all login bug` looks in every project folder. Pick one
with `/resume`. In the GUI, type three or more letters in the sidebar's search box: matches inside messages appear
under **In messages**.

**Saved prompts.** `/prompts` lists ready-made prompts, `/prompts 2` (or its name) sends one, and
`/prompts save review: Review the last change for bugs and edge cases` keeps your own (`/prompts remove review`
deletes it). A project can ship its own in `.codeboy.json`:

```json
{ "prompts": [ { "name": "Release notes", "prompt": "Write release notes from the commits since the last tag.",
                 "description": "from git log" } ] }
```

In the GUI the first four appear on the start page next to the built-in ideas, and all of them in the command
palette.

**Work on an issue, review a pull request.** With the GitHub CLI (`gh`) signed in:

| Command | What it does |
|---|---|
| `/issue` | List the open issues |
| `/issue 12` | Create the branch `ccm/issue-12-<title>` (when you are on the main branch) and hand the issue, with its comments, to Claude as the task. A later `/pr` adds `Closes #12` |
| `/pr review 34` | Claude reviews pull request 34 (description, diff, comments) and reports what it finds. Without a number: this branch's pull request |
| `/pr review post` | Post that review as a comment on the pull request, after you approve the text |

**GitLab.** When the `origin` remote points at GitLab, `/pr`, `/pr watch`, `/pr review` and `/issue` use the GitLab
CLI (`glab`) and merge requests instead. `CCMINI_FORGE=gitlab` (or `github`) forces the choice, for a self-hosted
server whose address doesn't contain "gitlab". GitLab support is tested against a stand-in for `glab`, not against a
real GitLab server, so please report anything that behaves differently.

**A queue of tasks that runs unattended.** Tasks run one after another in the background, each as its own Claude
process, while you keep working:

```text
/queue add update the dependencies and run the tests
/queue add write tests for the parser
/queue load tasks.txt        one task per line; blank lines and # comments are skipped
/queue run                   start (add --worktree to give every task its own worktree)
/queue                       what is waiting, running, and done, with the cost of each
/queue stop · /queue clear
```

Without a session at all: `codeboy --queue tasks.txt` runs every line as a `-p` run and exits with code 0
when all of them succeeded. Queued tasks can't ask you anything, so they run in `acceptEdits` mode unless you pass
another `--mode`; daily and monthly limits still apply.

**Compare two models on one task.** `/compare sonnet opus fix the flaky login test` runs the task twice, each model
in its own worktree. `/compare` shows both results side by side (time, cost, files changed), `/compare diff 2` shows
what the second one changed, and `/compare pick 2` brings that version into your folder. You pay for both runs.

**MCP servers.** `/mcp` shows the project's servers and their status.
`/mcp add docs https://example.com/mcp` or `/mcp add files npx -y @modelcontextprotocol/server-filesystem .` writes
one to `.mcp.json` (it is loaded from the next conversation on), `/mcp remove docs` deletes it, and `/mcp off docs`,
`/mcp on docs` and `/mcp reconnect docs` act on a running server right away.

**Export as a web page.** `/export notes.html` saves the conversation as one self-contained HTML file that opens in
any browser and prints well; `/export notes.md` stays Markdown.

**Setup commands are confirmed first.** Actions with `"runOnWorktreeCreate": true` come from a file in the
repository, so before they run in a new worktree you are shown the commands and asked: run and don't ask again for
this repository, run this time only, or don't run. You are asked again when the commands change. Without anyone to
ask (`-p`, `--queue`) they are not run. `CCMINI_TRUST_SETUP=1` skips the question, for automation in repositories you
trust.

**The cost record stays small.** `usage.jsonl` is trimmed automatically once it passes 2 MB: entries older than 400
days go first. It also records token counts, so `/cost` and the GUI dashboard show how much of your input was read from
the prompt cache and roughly what that saved.

**More in the GUI.**

- **Command palette**: Ctrl+K (⌘K on a Mac) opens a search box over everything: actions, slash commands,
  conversations, saved prompts, project actions, themes. **Open a file…**, **Switch project…** and **Work on an
  issue…** continue in the same box. It is also under **⋯**.
- **Accept or discard changes**: in the **Changes** panel every file has a tick box, an eye (open the file) and a
  discard button, and every part of a diff (hunk) has its own **Discard**. **Commit** commits only the ticked files.
  Discarding puts the file back as it was and can't be undone; it works in **Last turn** and **Uncommitted**.
- **File viewer**: click a file name in Claude's answer (such as `src/app.py:42`) to read the file with line
  numbers, scrolled to that line. Click a line number to reference it in your message. Only files inside the project
  folder open.
- **Markdown and PDF files**: a `.md` file opens rendered, with a button for its source; a `.pdf` opens in the browser's
  own viewer.
- **Formulas, diagrams and HTML previews**: `$E=mc^2$` and `$$…$$` in an answer are drawn as formulas, a ` ```mermaid `
  block as a diagram, and a ` ```html ` block gets a **Preview** button that shows the page in a sealed frame without
  network access. The formula and diagram libraries (KaTeX and Mermaid) are downloaded once, when you install or update,
  so this works without internet. If that download failed, the GUI tries again when an answer needs them, and shows the code
  until then.
- **Line numbers from the keyboard**: in a diff or the file viewer, Tab to a line number, move with ↑/↓ (Page
  Up/Down, Home, End), and press Enter to reference that line.
- **Voice input**: the microphone button dictates into the message box, in the interface language. It uses the
  browser's own speech recognition (Chrome, Edge, Safari), which may send the audio to the browser maker's servers
  (Chrome sends it to Google), and it needs `localhost` or https. The button is hidden where the browser has none.
- **Switch project, pin conversations**: **⋯ → Switch project** opens a new conversation in another folder you used
  before (or a path you type) without stopping the others. The star on a conversation in the sidebar pins it to the
  top.
- **MCP servers** and **Open on your phone** under **⋯**: add, switch off or remove MCP servers; and with `--host`,
  a QR code of the address to scan with your phone. The same QR code is printed in the terminal at start
  (`CCMINI_NO_QR=1` turns that off).

---

## 23. Appendix

### A. Command-line options

```text
usage: codeboy [-h] [--model MODEL]
                        [--mode {default,acceptEdits,plan,auto,bypassPermissions,dontAsk}]
                        [--effort {low,medium,high,xhigh,max,auto}] [--budget BUDGET]
                        [--on-limit {auto,manual,ask}] [--lang {en,id}] [--yolo]
                        [--no-guard] [-c] [-r [SESSION_ID]] [-p PROMPT] [--queue FILE]
                        [--output-format {text,json}] [--buffer-mb BUFFER_MB] [--setup]
                        [--update] [--rollback [VERSION]] [--backup [FILE]]
                        [--restore FILE] [--map OLD=NEW] [--set-key] [--doctor]
                        [--bundle] [--user-settings] [--version] [--app] [--remove-app]
                        [--gui] [--port PORT] [--no-browser] [--host ADDRESS]
                        [--allow-host NAME] [-w [NAME]]
                        [repo]
```

| Option | What it does |
|---|---|
| `repo` | the project folder (default: the current folder) |
| `--model MODEL` | a model or the alias `opus`/`sonnet`/`haiku`/`fable`, or an older version such as `opus-5.5` (default: your last choice, at first `claude-opus-5-6`) |
| `--mode MODE` | the starting permission mode (default: your last choice, at first `acceptEdits`) |
| `--effort LEVEL` | `low`, `medium`, `high`, `xhigh`, `max`, or `auto` for the model's own (default: your last choice, at first `auto`) |
| `--budget USD` | cost limit, e.g. `5` (in the GUI: the total of all conversations, section 21) |
| `--on-limit auto\|manual\|ask` | on an API limit: continue automatically at reset, manually, or ask (section 8.5) |
| `--lang en\|id` | the interface language for this run (section 3.6) |
| `--yolo` | every tool without asking (`bypassPermissions`), except what the guard catches |
| `--no-guard` | don't ask before dangerous commands, for this run (section 6.8) |
| `-c`, `--continue` | continue the last conversation |
| `-r`, `--resume [ID]` | continue an older conversation (without an ID: pick from a list) |
| `-p`, `--print PROMPT` | one-shot, then exit (exit codes in section 13); `-p -` = prompt from the pipe |
| `--output-format json` | `-p` mode: the result as one JSON object on stdout (section 13) |
| `--buffer-mb MB` | the tool-output size limit (default: 64) |
| `--setup` | install/update the libraries and the `codeboy` command |
| `--update` | install the newest release from GitHub, then update the libraries (section 17) |
| `--rollback [VERSION]` | go back to the version from before the last update, or to one release (section 17) |
| `--backup [FILE]` | save settings, saved prompts and conversations in one file, without the API key (section 17.2) |
| `--restore FILE` | put a backup back, also on another computer; shows what is in it and asks first (section 17.2) |
| `--map OLD=NEW` | with `--restore`: conversations of the folder OLD belong to the folder NEW here (section 17.2) |
| `--set-key` | save or replace the API key; checked with Anthropic first, never shown on screen (section 17.1) |
| `--doctor` | check the installation end to end and show how to fix what is wrong (section 18) |
| `--doctor --bundle` | the same, then save its output and the logs to a zip file for a bug report (section 18) |
| `--user-settings` | also load your user settings from `~/.claude` (skills, agents, commands, hooks, MCP, `CLAUDE.md`; section 15) |
| `--version` | the versions of CodeBoy, the SDK and Claude Code |
| `--gui` | open the GUI in your browser (section 4.1) |
| `--app` | pick the folder in a window first; what the app icon runs (section 3.7) |
| `--remove-app` | remove the app icon (section 3.7) |
| `--port PORT` | GUI port (default: 8765; if it is taken, the next free one is used) |
| `--no-browser` | GUI: don't open a browser (e.g. on a server, section 16.1) |
| `--host ADDRESS` | GUI: reachable from a phone/other computer: `tailscale`, an IP, or `0.0.0.0` (section 16.2) |
| `--allow-host NAME` | GUI with `--host`: an extra accepted host name |
| `-w`, `--worktree [NAME]` | work in a separate git worktree on branch `ccm/NAME` (section 20) |
| `--queue FILE` | run every line of FILE as its own one-shot task, one after another (section 22) |

### B. In-session commands

| Command | What it does |
|---|---|
| `/help [command\|keys]` (or `?`) | every command and key; `/help diff` explains one command, `/help keys` only the keys |
| `/status` | session info: model, mode, folder, session ID, auth, Claude Code version, background tasks, goal, cost |
| `/cost` | the session's total cost, plus today / 7 days / 30 days |
| `/context` | context window usage |
| `/model [alias or ID]` | pick a model from the list with prices, or switch right away |
| `/effort [level]` | pick or change the effort: low, medium, high, xhigh, max, auto (section 10) |
| `/export [file]` | save the conversation as a Markdown file, or as a web page when the name ends in `.html` (sections 9 and 22) |
| `/mode [name]` | pick or switch the permission mode |
| `/allow` / `/allow reset` | show permissions / clear this session's permissions |
| `/permissions` / `/permissions remove N` | saved permission rules, numbered / revoke rule N (section 6.6) |
| `/add-dir [folder]` | let Claude work in another folder too, until the session closes (section 6.6) |
| `/rename [title]` | show or change this conversation's name |
| `/language [en\|id]` (alias `/bahasa`, `/lang`) | pick or switch the interface language; remembered for the terminal and the GUI separately (section 3.6) |
| `/memory` / `/memory edit [N]` / `/memory add <note>` | the memory files Claude reads / open one in your editor / add a note (section 7.3) |
| `/statusline [command\|off]` | your own status line under the prompt (section 5.3) |
| `/vim [on\|off]` | vim mode in the message field (section 5.3) |
| `/tasks` / `/tasks <no>` / `/tasks log` | list background tasks / details / log on-off |
| `/stop <no>` / `/stop all` | stop background tasks (alias `/kill`) |
| `/goal [condition]` / `/goal clear` | set a goal or show its status / cancel the goal |
| `/copy` / `/copy N` | copy Claude's last answer / code block N (section 7.5) |
| `/resume` / `/resume ID` | continue an older conversation in this folder / go straight to conversation ID |
| `/rewind` | restore files to how they were before an earlier prompt |
| `/edit` | edit an earlier message: the conversation (and files) go back to before it (section 9) |
| `/pr watch [number\|stop]` | watch a pull request's CI; on failure Claude fixes it (section 20) |
| `/diff [turn\|branch\|stat] [file]` | show changes (section 20) |
| `/commit [message]` | commit all changes; without a message Claude writes it |
| `/pr` | push + GitHub pull request (needs `gh`) |
| `/run [name\|number]` | list / run project actions |
| `/worktree [remove <name>\|prune]` | list / remove / clean up worktrees |
| `/limit [auto\|manual\|ask\|cancel\|now]` | what happens on an API limit (section 8.5) |
| `/paralel <task>` / `/paralel` / `/paralel 2` | another task in the background / list / result (alias `/parallel`; section 21) |
| `/budget [day\|month <amount\|off>]` | daily and monthly spending limits (section 22) |
| `/notify [<address>\|test\|off]` | notifications on your phone (section 22) |
| `/search [--all] <words>` | find earlier conversations by what was said (section 22) |
| `/prompts [name\|number]` / `/prompts save <name>: <text>` | ready-made prompts (section 22) |
| `/issue [number]` | open issues / work on one in its own branch (section 22) |
| `/pr review [number]` / `/pr review post` | Claude reviews a pull request / post the review (section 22) |
| `/queue [add <task>\|load <file>\|run\|stop\|clear]` | tasks run one after another in the background (section 22) |
| `/compare <model> <model> <task>` / `/compare diff <n>` / `/compare pick <n>` | one task, two models (section 22) |
| `/mcp [add\|remove\|on\|off\|reconnect] …` | MCP servers and their status (section 22) |
| `/clear` (alias `/new`) | start a new conversation |
| `/fork` | carry on in a copy of this conversation (section 9) |
| `/btw <question>` | a side question while Claude keeps working (section 8.6) |
| `/catchup` | what happened elsewhere since you last looked (section 8.6) |
| `/poke [on\|off]` | nudge Claude when it stops with todos unfinished (section 8.6) |
| `/guard [on\|off]` | ask before dangerous commands (section 6.8) |
| `/autoreview [on\|off\|now]` | a second model reviews each turn's changes (section 20) |
| `/wrapped [year\|all] [save]` | your usage at a glance (section 10) |
| `/speak [on\|off]` | GUI: read every answer aloud |
| `/exit` (or `/quit`) | quit |

### C. Keys

| Key | What it does |
|---|---|
| Enter | send the message; while Claude works = follow-up message (read after the current step), `/commands` and `!command` queue |
| `\` + Enter, Alt+Enter | new line (Windows Terminal: `\` + Enter only) |
| Tab | complete `/commands` and `@paths` |
| Ctrl+V (Windows Terminal: Alt+V) | paste the clipboard image as an attachment (section 7.2) |
| ↑ / ↓ | message history; ↑ in the empty field with a queue = take the queued entry back |
| Shift+Tab | switch the permission mode |
| ↑ / ↓ then Enter | in permission, plan and question prompts: move between options and pick one; Space ticks in multi-select |
| Esc | stop Claude, or close the completion menu |
| Ctrl+C | stop Claude; at the prompt press it twice to quit; in a question = cancel |
| Ctrl+D | quit (while Claude works: asks first) |
| Esc (vim mode) | in INSERT: switch to NORMAL; in NORMAL: stop Claude (section 5.3) |

### D. Files and folders

| Location | Contents |
|---|---|
| `~/.local/bin/codeboy` | the launcher command |
| `~/.local/share/claude-code-mini/claude-code-mini.py` | the copy of the script that actually runs |
| `~/.local/share/claude-code-mini/venv/`, `venv-2/`, … | libraries: claude-agent-sdk (with the Claude Code engine), rich, prompt_toolkit. One folder for the installed version, one for the version before it |
| `~/.local/share/claude-code-mini/venvs.json` | which of those folders belongs to which version |
| `~/.local/share/claude-code-mini/uploads/` | attachments from the GUI (deleted after 14 days) |
| `~/.local/share/claude-code-mini/update-check.json` | the result of the last version check |
| `~/.local/share/claude-code-mini/update.log`, `update.lock` | what the last update from the GUI printed; keeps two updates from running at once |
| `~/.local/share/claude-code-mini/lib/` | KaTeX and Mermaid, for formulas and diagrams without internet |
| `~/.local/share/claude-code-mini/backup-tmp/` | backups on their way to or from the browser (deleted after a day) |
| `~/.local/share/claude-code-mini/previous/` | the version before the last update, for `--rollback` (section 17) |
| `~/.local/share/claude-code-mini/usage.jsonl` | cost per turn for `/cost` (time, cost, tokens, model, folder) |
| `~/.local/share/claude-code-mini/logs/` | event log (no message content; API keys masked) for tracking down problems (section 18) |
| `~/.config/claude-code-mini/config.json` | your interface languages, for the terminal and the GUI (section 3.6) |
| `~/.config/claude-code-mini/prefs.json` | remembered choices: model, effort, mode, `/limit`, `/budget`, `/notify`, `/prompts`, `/guard`, `/statusline`, pinned conversations, … (readable only by your account) |
| `~/.local/share/claude-code-mini/worktrees/` | worktrees from `--worktree` and parallel conversations (section 20) |
| `<project>/.codeboy.json` | the project's actions, prompts and guard list (section 15) |
| `~/.config/claude-code-mini/api_key` | the API key (macOS/Linux; readable only by your account) |
| `~/.config/claude-code-mini/rotated_keys` | SHA-256 fingerprints of replaced keys (not the keys) |
| `~/.claude-code-mini_history` | your typing history |
| `~/.claude/projects/` | conversations (Claude Code format) |
| `<project>/CLAUDE.md`, `<project>/.claude/` | project settings (section 15) |

If `XDG_DATA_HOME` is set, the data folder moves to `$XDG_DATA_HOME/codeboy`. On Windows, `~` is
`%USERPROFILE%` (e.g. `C:\Users\budi`) and the command is `codeboy.exe`.

### E. Environment variables

| Variable | What it does |
|---|---|
| `ANTHROPIC_API_KEY` | the API key (required) |
| `CCMINI_LANG=id` | the interface language (`en` or `id`); the installers read it too (section 3.6) |
| `CCMINI_NO_APP=1` | `--setup` / the installer don't add the app icon (section 3.7); on Windows, `CCMINI_NO_DESKTOP_ICON=1` only leaves out the one on the desktop |
| `CCMINI_PROGRESS`, `CCMINI_WINDOW_PID` | set by the app with its own window (section 3.8): show the download's progress, and close when that window is gone |
| `CCMINI_NO_CAFFEINATE=1` | macOS/Windows: don't keep the computer awake |
| `CCMINI_NO_BELL=1` | don't ring the terminal bell when Claude finishes or asks (section 8.4) |
| `CCMINI_ON_LIMIT=auto` | the default on an API limit: `auto`, `manual`, or `ask` (section 8.5) |
| `CCMINI_BG_TIMEOUT` | `-p` mode: how long to wait for background tasks, in seconds (default 1800; `0` = no limit) |
| `CCMINI_NO_UPDATE_CHECK=1` | don't check GitHub for a new version (section 17) |
| `CCMINI_USER_SETTINGS=1` | same as `--user-settings`: also load the settings in `~/.claude` (section 15) |
| `CCMINI_NO_LOG=1` | don't write the log file (section 18); `CCMINI_LOG_DIR` moves its folder |
| `CLAUDE_CODE_GIT_BASH_PATH` | Windows: where `bash.exe` is, if Git for Windows is installed in an unusual place |
| `IS_SANDBOX=1` | allow YOLO mode as root (disposable containers/VMs only) |
| `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP` | the limit on consecutive `/goal` rejections (Claude Code default: 8) |
| `XDG_DATA_HOME` | where the data folder lives (default: `~/.local/share`) |
| `CCMINI_GUARD=off` | don't ask before dangerous commands (section 6.8) |
| `CCMINI_AUTOREVIEW=on` | review every turn's changes, or never with `off`, whatever `/autoreview` says (section 20) |
| `CCMINI_NO_CACHE_NOTICE=1` | don't say when the prompt cache went cold (section 10) |
| `CCMINI_HIBERNATE_MIN=30` | GUI: minutes until an idle conversation sleeps; `0` = never (section 21) |
| `CCMINI_LIMIT_WAIT=60` | seconds to wait after a rate limit that doesn't say when it resets (section 8.5) |
| `CCMINI_CLIPBOARD=osc52` | copy through the terminal instead of the system clipboard; `none` = only print the text (section 7.5) |
| `CLAUDE_CODE_ENABLE_TODO_TOOLS=0` | don't offer Claude the tools for its plan (the list of tasks). The Claude Code engine itself switches them off for current models; CodeBoy switches them on and tells Claude when a plan is useful (not with `-p`) |
| `CCMINI_NO_ARROWS=1` | use the plain typed prompt instead of arrow-key menus |
| `CCMINI_NO_TURN_DIFF=1` | turn off the per-turn change summary (section 20) |
| `CCMINI_BUDGET_DAY`, `CCMINI_BUDGET_MONTH` | daily and monthly spending limits in dollars (section 22) |
| `CCMINI_NOTIFY_URL` | where phone notifications go; `CCMINI_NO_NOTIFY=1` turns them off (section 22) |
| `CCMINI_SMTP_URL`, `CCMINI_SMTP_FROM` | the mail server and sender for notifications by e-mail (section 22) |
| `CCMINI_FORGE=gitlab` | use GitLab (`glab`) or `github` (`gh`) for `/pr` and `/issue`, whatever the remote looks like |
| `CCMINI_TRUST_SETUP=1` | run `runOnWorktreeCreate` commands without asking (section 22) |
| `CCMINI_NO_QR=1` | don't print the QR code in the terminal with `--gui --host` |

For the installer and `--update`:

| Variable | What it does |
|---|---|
| `CCMINI_REF` | a release to install, such as `v1.7.0` (default: the newest one). A branch or commit, such as `main`, also works; there is no checksum for those |
| `CCMINI_REPO` | the GitHub repository to download from, for a fork (default: `imransetiadi/claude-code-mini`) |
| `CCMINI_GITHUB` | another server with the same addresses as github.com, such as a mirror in your company; its API is expected under `/api` |
| `CCMINI_PYTHON` | installer only: the Python to use (full path), instead of looking for one |
| `CCMINI_NEW_KEY=1` | installer only: ask for an API key even if one is saved |
| `CCMINI_SOURCE` | installer only: install this local `claude-code-mini.py` instead of downloading it |

## License

CodeBoy is licensed under the [Apache License 2.0](../LICENSE).
