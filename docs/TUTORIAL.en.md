# claude-code-mini: The Complete Tutorial

**English** · [Bahasa Indonesia](TUTORIAL.md)

This guide takes you from zero to the advanced features: background agents, `/goal`, and one-shot mode for scripts
and CI. The examples come from real sessions on macOS and Ubuntu 26.04. Windows 11 users: see sections 2.3 and
3.5.

> **About the language:** the app's interface is in Bahasa Indonesia. Screen examples are shown exactly as they
> appear, and the important messages are translated in the text or in the tables.

> In a hurry? Sections 2–4 are enough to get started (about 10 minutes). Read the rest as you go.

## Contents

1. [Getting to know it](#1-getting-to-know-it)
2. [Prerequisites](#2-prerequisites)
3. [Installation](#3-installation)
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
22. [Appendix](#22-appendix)

---

## 1. Getting to know it

**claude-code-mini** is a terminal coding assistant that runs the Claude Code engine (through the
[Claude Agent SDK](https://pypi.org/project/claude-agent-sdk/)), with a few differences:

- **It always uses an API key** (`ANTHROPIC_API_KEY`), so you pay per use through the Claude Console. If the Claude
  engine turns out to be using another login (for example a Claude Pro/Max subscription), claude-code-mini stops
  immediately so the usage is never billed to a subscription.
- **The interface is in Bahasa Indonesia.**
- **It is a single Python file.** Its libraries go into a private virtualenv, with no sudo and no global pip.

Inside it, Claude can do what it does in Claude Code: read and edit files (with line-numbered diffs), run commands,
keep a todo list, use sub-agents, run agents and commands in the background, plan mode, `/goal`, `/rewind`, and
continue old conversations. Tokens, cost, and context usage are always visible.

How the pieces fit:

```text
you ─▶ claude-code-mini ─▶ Claude Agent SDK ─▶ Claude Code engine ─▶ Anthropic API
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
> claude-code-mini in Windows Terminal (PowerShell, or Git Bash inside Windows Terminal), not in MobaXterm's local
> terminal or the separate Git Bash window. In WSL, use the macOS/Linux line: it installs the Linux version inside
> WSL.

When `Tempel API key` ("paste the API key") appears, paste your key and press Enter. The key is not shown on screen.
The installer checks it with Anthropic through a free request; a rejected key (`Key ditolak Anthropic (401)`) is
asked for again, up to three times, and an empty Enter skips this step. Once `claude-code-mini siap dipakai`
("claude-code-mini is ready to use") appears, open a new terminal (on Windows, the same window is fine), go to a
project folder, and run `claude-code-mini`. Continue with [section 4](#4-your-first-session).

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

To update to the latest version, run `claude-code-mini --update`, or the same command again; a saved key is not
asked for again. To replace the key: `claude-code-mini --set-key` (section 17.1). Without a terminal (CI, Docker),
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
4. Creates the `~/.local/bin/claude-code-mini` command.
5. Checks your PATH and API key. If something is still missing, it prints the command that fixes it.

Example output on a clean Ubuntu 26.04 machine:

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

In English: it created the virtualenv, installed the libraries, and created the `claude-code-mini` command. Then
it warns that `~/.local/bin` is not on your PATH yet and that `ANTHROPIC_API_KEY` is not set, and shows the command
to run for each ("run this once"; "the key is not shown on screen"). The last lines say "try:
`claude-code-mini /path/to/repo`" and that new versions (after `git pull` or editing the file) are installed by
running `--setup` again.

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
claude-code-mini --set-key
```

Paste your key when it asks `Tempel API key baru` ("paste the new API key") and press Enter. The key is not shown on
screen and doesn't end up in your shell history. claude-code-mini checks it with Anthropic first (free), then saves
it in `~/.config/claude-code-mini/api_key`, which only your account can read. claude-code-mini reads that file by
itself whenever `ANTHROPIC_API_KEY` isn't set, so there is nothing to add to `~/.zshrc` or `~/.bashrc`. To replace
the key later, see section 17.1.

### 3.4 Check the installation

```bash
claude-code-mini --help
```

If you see `usage: claude-code-mini …`, the installation is done. To test the key as well, send one request with
the cheapest model:

```bash
claude-code-mini -p "Reply with one word: hello" --model haiku
```

> **Without `--setup`?** You can also run `python3 claude-code-mini.py` directly. If the libraries are missing, it
> offers to install them (`Pasang otomatis ke …? [Y/n]`, "install automatically into …?"). Only `--setup` creates
> the `claude-code-mini` command, though.

> The `claude-code-mini` command runs a **copy** of the script in `~/.local/share/claude-code-mini/`. After a
> `git pull` or after editing the file in your clone, run `python3 claude-code-mini.py --setup` again (section 17).

### 3.5 Windows 11

Run everything below in PowerShell, in Windows Terminal:

```powershell
git clone https://github.com/imransetiadi/claude-code-mini.git
cd claude-code-mini
py claude-code-mini.py --setup
```

`--setup` does the same as in section 3.1, in Windows locations: the libraries and the copy of the script go to
`%USERPROFILE%\.local\share\claude-code-mini`, and the `claude-code-mini.exe` command to `%USERPROFILE%\.local\bin`.
The command is an `.exe` (not a `.cmd`), so Ctrl+C never brings up "Terminate batch job". Setup also checks the
Claude Code engine and Git Bash. Example output on a fresh Windows:

```text
→ Membuat virtualenv di C:\Users\budi\.local\share\claude-code-mini\venv …
→ Memasang claude-agent-sdk>=0.2.178, rich>=13, prompt_toolkit>=3.0.40 …
✓ Library terpasang (C:\Users\budi\.local\share\claude-code-mini\venv)
✓ Perintah claude-code-mini dibuat (C:\Users\budi\.local\bin\claude-code-mini.exe → C:\Users\budi\.local\share\claude-code-mini\claude-code-mini.py)
✓ Mesin Claude Code: claude.exe bawaan claude-agent-sdk
✓ Git Bash: C:\Program Files\Git\bin\bash.exe (Claude menjalankan command lewat Bash)
! C:\Users\budi\.local\bin belum ada di PATH. Jalankan ini di PowerShell (sekali saja):
    $p = [Environment]::GetEnvironmentVariable("Path", "User"); [Environment]::SetEnvironmentVariable("Path", "$p;$HOME\.local\bin", "User"); $env:Path += ";$HOME\.local\bin"
! ANTHROPIC_API_KEY belum di-set. Simpan sekali dengan (key tidak tampil di layar):
    C:\Users\budi\.local\bin\claude-code-mini.exe --set-key

Coba: claude-code-mini C:\path\ke\repo
Versi baru (setelah git pull / edit claude-code-mini.py) dipasang dengan: py C:\Users\budi\claude-code-mini\claude-code-mini.py --setup
```

`Mesin Claude Code: claude.exe bawaan claude-agent-sdk` means "Claude Code engine: the claude.exe bundled with
claude-agent-sdk", and the Git Bash line means "Claude runs commands through Bash". Then run the printed commands,
once. The first adds `.local\bin` to your user PATH:

```powershell
$p = [Environment]::GetEnvironmentVariable("Path", "User"); [Environment]::SetEnvironmentVariable("Path", "$p;$HOME\.local\bin", "User"); $env:Path += ";$HOME\.local\bin"
```

The second stores your API key as a user environment variable. The key is not shown on screen and is checked with
Anthropic first:

```powershell
claude-code-mini --set-key
```

Both take effect in that window and in every terminal you open afterwards. Check the install:

```powershell
claude-code-mini --help
```

Everything else works as on macOS and Linux. What is different on Windows:

| Topic | On Windows |
|---|---|
| Terminal | Use Windows Terminal, with PowerShell, Command Prompt or Git Bash. The separate Git Bash window (mintty) and MobaXterm's local terminal are not supported because they are not Windows consoles; open Git Bash inside Windows Terminal instead. |
| Commands Claude runs | Through Git Bash when Git for Windows is installed. Without Git, through PowerShell: the activity lines read `● PowerShell(…)`, and permission rules are saved as `PowerShell(…)`. At startup a note says `Command dijalankan lewat PowerShell` ("commands run through PowerShell"). |
| `!command` | Runs in PowerShell (`pwsh` if installed, otherwise the built-in Windows PowerShell). |
| New line | Windows Terminal uses Alt+Enter for full screen. End the line with `\` and press Enter. |
| Project folder | `claude-code-mini C:\projects\app`, or `claude-code-mini .` from inside the folder. |
| Sleep | While claude-code-mini runs, Windows is kept from going to sleep (the screen may still turn off), as on macOS (section 8.3). |

## 4. Your first session

Go to a project folder and start it:

```bash
cd ~/proyek/kalkulator
claude-code-mini
```

You can also run `claude-code-mini ~/proyek/kalkulator` from anywhere. That folder becomes Claude's workspace:
Claude may read anything inside it, and it asks before touching anything outside it.

A real session on Ubuntu 26.04, in a small project with `kalkulator.py` and its test file (some lines trimmed). The
prompt asks Claude to "run the tests, then fix whatever fails":

```text
$ cd ~/proyek/kalkulator && claude-code-mini --model sonnet --budget 0.5
╭───────────────────────────────────────────────────────────────────╮
│ ⚛ claude-code-mini (Claude Code via API key)                      │
│ 📂 /home/dev/proyek/kalkulator                                    │
│ 🤖 claude-sonnet-5-5 · mode: acceptEdits · budget: $0.5           │
│ ? bantuan · ! shell · @ file · # memori · Esc menghentikan Claude │
╰───────────────────────────────────────────────────────────────────╯

› jalankan test-nya, lalu perbaiki kalau ada yang gagal
✓ Terhubung · model claude-sonnet-5-5 · mode acceptEdits · auth: ANTHROPIC_API_KEY · 32 tool tersedia
  … (2 percobaan dipotong: python & pytest belum terpasang di mesin ini)
● Bash(python3 -m unittest -v 2>&1 | tail -40; head -20 test_kalkulator.py)
╭─ 🔐 Claude minta izin ──────────────────────────────────────────────╮
│ Bash                                                                │
│ python3 -m unittest -v 2>&1 | tail -40; head -20 test_kalkulator.py │
╰─────────────────────────────────────────────────────────────────────╯
  1 Ya
  2 Ya, dan jangan tanya lagi untuk Bash(python3 -m unittest -v) (disimpan di .claude/settings.local.json)
  3 Tidak, dan beri tahu Claude harus bagaimana
Pilih [1/2/3, Enter=1] › 2
✓ Aturan ditambahkan: Bash(python3 -m unittest -v)
  ⎿  test_bagi (test_kalkulator.TesKalkulator.test_bagi) ... FAIL
     test_tambah (test_kalkulator.TesKalkulator.test_tambah) ... ok
     … +27 baris
● Read(kalkulator.py)
  ⎿  Membaca 7 baris

Bug-nya ketemu: bagi memakai *, padahal seharusnya /. Saya perbaiki sekarang.

● Update(kalkulator.py)
    Ditambah 1 baris, dihapus 1 baris
    6 -     return a * b
    6 +     return a / b
  ⎿  Tersimpan
● Bash(python3 -m unittest -v 2>&1 | tail -10)
  ⎿  test_bagi (test_kalkulator.TesKalkulator.test_bagi) ... ok
     test_tambah (test_kalkulator.TesKalkulator.test_tambah) ... ok
     … +3 baris

Semua test sekarang lulus (2 dari 2).

Sebelumnya test_bagi gagal karena fungsi bagi di kalkulator.py memakai a * b, jadi bagi(10, 2)
menghasilkan 20. Saya ganti menjadi a / b. …

✓ Selesai  ·  8 langkah · 14.6 detik · ↓ 818 token · biaya: $0.0379 · total sesi: $0.0379
```

What happened:

1. Claude ran the tests. Because that is a Bash command, it asked first (`Claude minta izin`, "Claude asks for
   permission"). Answering `2` means "yes, and don't ask again for this command"; the rule is saved in
   `.claude/settings.local.json`.
2. The tests failed. Claude read `kalkulator.py`, found the bug (`bagi`, "divide", used `*` instead of `/`), and
   edited the file. The starting mode is `acceptEdits`, so the edit was applied right away, but the diff is still
   shown.
3. Claude ran the tests again without asking (already allowed), and this time they passed.
4. The `✓ Selesai` ("done") line sums up the turn: number of steps, duration, tokens, the cost of this turn, and the
   total cost of the session.

To quit, press **Ctrl+D**, type `/exit`, or press **Ctrl+C twice**. claude-code-mini then shows the total cost and
the command to continue this conversation later ("continue later with"):

```text
Total biaya: $0.0379 · Lanjutkan nanti dengan:
  claude-code-mini /home/dev/proyek/kalkulator --resume 93d57805-c135-45ea-88ae-2744df32bf27
```

### 4.1 Or use the GUI in your browser

If you prefer a window to a terminal, start it with `--gui`:

```bash
claude-code-mini ~/projects/calculator --gui
```

claude-code-mini starts a small server on your own computer (`127.0.0.1`) and opens the interface in your browser.
If Edge or Chrome is installed, it opens as an app window without an address bar; otherwise in your default
browser. The terminal stays open and shows the address:

```text
⚛ claude-code-mini GUI · 📂 /home/dev/projects/calculator
  http://127.0.0.1:8765/?t=…
  Browser sudah dibuka. Biarkan terminal ini terbuka; Ctrl+C (atau /exit di GUI) untuk berhenti.
```

("The browser is open. Keep this terminal open; Ctrl+C (or /exit in the GUI) to stop.") Everything works as in the
terminal; only the presentation differs:

- **Theme.** The default is a "neon space" dark theme: a starry deep-navy background with a faint nebula and neon-blue
  accents that glow on the main buttons, the message field in use and active choices (Geist type, Phosphor icons); a
  flat light variant is there too. The stars drift very slowly and stay still when your system asks for reduced
  motion. The
  moon/sun button in the top bar switches between dark, light and "follow my system"; the choice is remembered.
- **Start page.** A new conversation opens with four starter prompts you can click (explain the project, find
  bugs, write tests, summarize changes); the text lands in the message box, where you can edit it first.
- **Conversation.** Your messages appear as bubbles, and Claude's answers are rendered as Markdown (headings, lists,
  tables, code blocks) that streams in while Claude writes it. Claude's thinking (`✻ Berpikir…`) can be expanded.
  When you have scrolled up, the arrow button at the bottom right takes you to the newest message.
- **Tool cards.** Each tool call is a card: `Bash` with its command, `Update` with a colored, line-numbered diff,
  `Read`, `Write`, the todo list, sub-agents. Results appear under their card; long output opens with "Lihat output
  lengkap" ("show full output").
- **Permissions and plans.** Permission questions (section 6) and plan approvals appear as cards with buttons. Click
  a button or press 1/2/3. Choosing "Tidak" ("no") opens a field to tell Claude what to do instead. The tab title
  turns into 🔐 while a question is waiting.
- **While Claude works.** A working status (the terminal's spinner) appears above the message box, with a
  **■ Stop** button. The message box stays usable, with the same rules as section 7.4: plain messages are read
  after the current step, `/commands` and `!command` queue, and the queue is shown above the message box.
- **Copy buttons.** Every code block in Claude's answers has a copy button in its top-right corner (tooltip
  `Salin kode · /copy 2`, "copy code"), every answer has one underneath (`Salin jawaban`, "copy answer"), and a
  command card (`Bash`) shows one when you point at it. Copied code has no Enter at the end, so it doesn't run as
  soon as you paste it into a terminal. Typing `/copy` or `/copy 2` in the message box works too (section 7.5).
- **History sidebar** (`Riwayat obrolan`, "chat history"). On the left: the conversations in the project folder,
  newest first, with the open one marked. Click one to continue it, or **+ Baru** for a new one. Each switch opens a
  clean page: a new conversation starts empty, and a continued one shows its own messages, answers and tool cards
  from the start, under its title. Reloading the page shows only the open conversation. The `Cari percakapan…`
  ("search conversations") box above the list filters it by title. Point at a conversation to show ✎ (rename; Enter
  saves, Esc cancels) and 🗑 (delete for good, after a confirmation; the open conversation can't be deleted). To hide
  the sidebar, use the
  panel button at the top left, the ‹ button next to **+ Baru**, or Ctrl+B (⌘B on a Mac); the choice is remembered.
  In a narrow window the sidebar slides in over the page.
- **Attachments.** Click 📎 left of the message box, drag files onto the page, or paste an image or screenshot with
  Ctrl+V (wherever the cursor is, not only in the message box). Each file shows as a chip above the message box
  (× removes it), images with a thumbnail. When you send, the files are saved under
  `~/.local/share/claude-code-mini/uploads/` (up to 25 MB each, deleted after 14 days) and Claude reads them with
  its `Read` tool, which handles images, PDFs and text. Your bubble shows the images; click one to enlarge it.
  (For files already in the project folder, `@path` is still handier, section 7.2.)
- **Notifications.** The 🔔 button in the bottom bar turns on a soft chime plus a browser notification
  (`✓ Claude selesai`, "Claude is done"; `🔐 Claude minta izin`, "Claude asks for permission") when Claude finishes
  or asks for permission while you are in another tab or window. The browser asks for notification permission the
  first time you send a message; click 🔔 again to turn it off.
- **Claude's questions.** When Claude needs a decision, the question appears as a card: click an option (or press
  its number), tick several where it says `boleh pilih lebih dari satu` ("pick more than one"), or type your own
  answer under `Lainnya` ("other"), then click **Kirim jawaban** ("send answer"). A single question with one choice
  is sent as soon as you click. **Biarkan Claude memutuskan** ("let Claude decide") hands the choice back to Claude
  (section 6.7).
- **New version.** When a newer version is on GitHub, a strip at the top of the page says so, with a button that
  copies the `claude-code-mini --update` command (section 17).
- **Bottom bar.** One button summarizing the model and permission mode (e.g. `Sonnet 5.5 · auto-terima edit`); click
  it to change the permission mode, model and effort (section 10). Next to it: context usage, cost, goal, and
  background tasks.
- **Top bar.** The sidebar button (show or hide the history), the project folder, the git branch
  (`main · 3 berubah`, "3 changed"), the theme button, and the **⋯** menu with **Percakapan baru** ("new
  conversation", `/clear`), **Rewind**, **Bantuan** ("help") and **Keluar** ("quit").
- **Claude's steps.** Finished tool cards collapse into one line (`3 langkah · Update ×2 · Bash`); click it to see
  the details. Failed or running steps stay open.
- **`!command`.** A command started with `!` shows as running above the message box and can be stopped with
  **■ Stop** or Esc.

| Key | What it does |
|---|---|
| Enter / Shift+Enter | send / new line |
| Esc | stop Claude (same as the Stop button) |
| Shift+Tab | switch the permission mode |
| Tab | pick the `/command` or `@path` suggestion shown while typing |
| ↑ (empty box) | the last message you sent |
| Ctrl+B (⌘B on a Mac) | show or hide the history sidebar |
| Ctrl+V (an image or file on the clipboard) | attach it |
| 1 / 2 / 3 | answer the permission question on screen, or pick an option in Claude's question card |

All other commands and shortcuts (`!command`, `@file`, `# note`, `/goal`, `/tasks`, `/model`, …) are typed into the
message box, as in the terminal. Conversations from the GUI and the terminal are stored in the same place, so you can
continue them either way (`--resume`, `-c`, or the history sidebar).

To stop, choose **⋯ → Keluar**, type `/exit`, or press **Ctrl+C** in its terminal. Reloading the page or opening another
tab does not interrupt anything: the running conversation shows up again right away.

> **Security.** By default the GUI server only accepts connections from the same computer (see section 16.2 for phones), and every request must carry the
> random token printed in the terminal (the `?t=…` part of the address). Other web pages you open cannot send
> commands to Claude through it. Don't share the full address.

Extra options: `--port 9000` uses another port (default `8765`; if it is taken, the next free one is used), and
`--no-browser` does not open a browser. For a server over SSH, see section 16.1.

## 5. Reading the screen

### 5.1 Activity lines

| On screen | Meaning |
|---|---|
| `● Read(kalkulator.py)` | Claude reads a file |
| `● Bash(python3 -m unittest -v)` | Claude runs a command |
| `● Update(kalkulator.py)` + diff | Claude edits a file (`-` removed, `+` added, with line numbers) |
| `● Write(…)` | Claude creates or overwrites a file |
| `● Update Todos` + checklist | Claude updates its todo list |
| `⎿ …` | the result of the tool above; long results are trimmed (`… +27 baris`, "+27 lines") |
| an indented purple `●` | activity of a sub-agent |

### 5.2 The spinner while Claude works

While Claude works, the prompt stays at the bottom and remains usable (section 7.4). Claude's output is printed
above it, and the working status is shown in the toolbar, right under the prompt:

```text
› ketik pesan susulan… Enter = kirim (dibaca Claude setelah langkah ini) · Esc = hentikan
  ⏵⏵ auto-terima edit (shift+tab)  ·  sonnet-5-5 · konteks 12% · $0.0379
  ─╱╲╱─ Mengulik… Bash (12s · ↓ 1.2k token · esc untuk berhenti)
```

The first line is the prompt with a dim hint ("type a follow-up message… Enter = send (Claude reads it after this
step) · Esc = stop"); the hint disappears as soon as you type. The third line is the spinner: the verb rotates
(Berpikir, Mengulik, Meracik, Ngoding, …: thinking, tinkering, brewing, coding, …), followed by the tool that is
running, how long the turn has taken, output tokens, and a reminder that **Esc** stops Claude
(`esc untuk berhenti`). When a sub-agent is working, its progress (tool count, tokens, latest activity) is shown
too. In `-p` mode (no prompt) the same spinner is shown as the last line of the screen.

### 5.3 The toolbar under the prompt

```text
  ⏵⏵ auto-terima edit (shift+tab)  ·  sonnet-5-5 · konteks 12% · $0.0379 · ? untuk bantuan
```

From left to right: the permission mode (switch with Shift+Tab; `auto-terima edit` means "auto-accept edits"), the
model, context usage (`konteks`), and the total cost of the session. `? untuk bantuan` means "? for help". When a
goal is active or tasks run in the background, you also see items like `🎯 goal · 2m 10s · 3 cek (/goal)` (`cek` =
checks) and `⧗ 1 background (/tasks)`, plus one progress line per background task. While Claude works, the
spinner line (5.2) follows, and so do any messages that are waiting (7.4):

```text
  ⏳ dibaca Claude setelah langkah ini: tambahkan juga tes untuk pembagian
  ⏳ setelah giliran selesai: /clear  (↑ di kolom kosong = ambil kembali)
```

("read by Claude after this step: …" and "after the turn ends: … (↑ in the empty field = take it back)".) The
toolbar refreshes every second while Claude is idle and several times per second while it works, even while you
type.

**Your own status line.** `/statusline <command>` adds a line under the toolbar with the output of a command (its
first line), refreshed every few seconds. The command gets the session info as JSON on stdin, in the same format as
Claude Code's `statusLine`: `model.id`, `model.display_name`, `cwd`, `session_id`, `cost.total_cost_usd`,
`context_window.used_percentage`, plus `permission_mode` and `effort`. An example with `jq`:

```text
› /statusline jq -r '"\(.model.display_name) · $\(.cost.total_cost_usd)"'
✓ Status line diatur: … (tersimpan; tampil di bawah prompt, diperbarui tiap beberapa detik)
```

("status line set … saved; shown under the prompt, refreshed every few seconds".) `/statusline` alone shows the one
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
| `✓ Selesai · 8 langkah · 14.6 detik · ↓ 818 token · biaya: $0.0379 · total sesi: $0.0379` | the turn finished normally (steps, seconds, tokens, cost, session total) |
| `⏹ Dihentikan oleh user · ketik instruksi baru, atau 'lanjutkan'` | you pressed Esc or Ctrl+C ("stopped by user; type a new instruction, or 'lanjutkan' to continue") |
| `⏹ Dihentikan oleh user · lanjut ke pesan susulan` | you pressed Esc while a follow-up message was still unread; Claude goes straight on to that message ("stopped by user · continuing with the follow-up message", see 7.4) |
| `✗ Berhenti: batas budget $5 tercapai.` | the `--budget` limit was reached |
| `✗ Berhenti (…)` | the turn ended with an error |
| `🔄 Menyambung ulang (1/3)…` | the Claude engine crashed or the connection dropped; it is reconnecting automatically |

## 6. Permissions and permission modes

### 6.1 What needs permission?

| Kind of tool | Behavior |
|---|---|
| Read-only and notes: `Read`, `Glob`, `Grep`, `TodoWrite`, `WebSearch`, `WebFetch` | always run without asking (including opening web pages) |
| File edits: `Edit`, `Write`, … | applied right away in `acceptEdits` mode (the starting mode); asked in `default` mode |
| `Bash` and other tools | asked, unless already allowed |
| `AskUserQuestion` (Claude's multiple-choice questions) | always asked of you (section 6.7) |

### 6.2 The permission panel

```text
╭─ 🔐 Claude minta izin ──────────────────╮
│ Bash                                    │
│ python3 -m unittest -v 2>&1 | tail -40  │
╰─────────────────────────────────────────╯
❯ 1 Ya
  2 Ya, dan jangan tanya lagi untuk Bash(python3 -m unittest -v) (disimpan di .claude/settings.local.json)
  3 Tidak, dan beri tahu Claude harus bagaimana
Pilih [1/2/3, Enter=1] ›   (↑↓ pilih · Enter kirim · atau ketik)
```

Move the `❯` marker with ↑/↓ and press Enter, or type the number. The options read: 1 "Yes", 2 "Yes, and don't ask again for … (saved in …)", 3 "No, and tell Claude what to do".

| Answer | Effect |
|---|---|
| `1` or Enter | allow this once |
| `2` | allow, and save the rule suggested by Claude Code to the project's `.claude/settings.local.json` (it keeps applying in that project). If there is no suggested rule, the tool stays allowed until you close claude-code-mini. |
| `3` | deny, then (optionally) type an instruction for Claude, e.g. "just use pytest -q" |
| Ctrl+C | cancel: the request is denied and the turn stops |

Careful: pressing Enter without a number means **Yes**.

When the request comes from a sub-agent or a background agent, the panel title names it, for example
`Agent #2 “cari pemakaian fungsi X” (background) · Claude minta izin`.

### 6.3 Permission modes

| Mode | Toolbar label | Behavior |
|---|---|---|
| `default` | `? tanya dulu sebelum edit & command` ("ask before edits & commands") | file edits and commands are asked |
| `acceptEdits` (**starting mode**) | `⏵⏵ auto-terima edit` ("auto-accept edits") | file edits are applied right away; commands are still asked |
| `plan` | `⏸ plan mode` | Claude only investigates and writes a plan; nothing changes until you approve it |
| `bypassPermissions` (`--yolo`) | `⚠ YOLO: tanpa izin` ("no permissions") | every tool runs without asking |
| `dontAsk` | `dontAsk` | never asks: anything not already allowed is denied |
| `auto` | `⏵ auto mode` | permission decisions go to Claude Code's automatic checker (a newer feature; depends on the Claude Code version) |

How to switch modes:

- **Shift+Tab** at the prompt cycles `default → acceptEdits → plan → default`. Whatever you are typing is kept.
- `/mode <name>`, for example `/mode plan`. `/mode` on its own shows the current mode.
- At startup: `--mode plan`, or `--yolo` (same as `--mode bypassPermissions`).

### 6.4 Plan mode

Plan mode suits bigger changes: Claude investigates first, then presents a plan for you to approve.

```text
╭─ 📋 Rencana dari Claude ───────────────╮
│ 1. Tambah fungsi ekspor_csv() …        │
│ 2. …                                   │
╰────────────────────────────────────────╯
  1 Ya, mulai dan auto-terima edit
  2 Ya, tapi tanya dulu setiap edit
  3 Tidak, lanjut merencanakan
Setujui rencana? [1/2/3, Enter=1] ›
```

`Rencana dari Claude` is "Claude's plan" and `Setujui rencana?` is "approve the plan?". `1` ("yes, start and
auto-accept edits") runs the plan in `acceptEdits` mode, `2` ("yes, but ask before every edit") in `default` mode.
`3` ("no, keep planning") asks what should change, and Claude revises the plan.

Example: `claude-code-mini ~/project --mode plan`, then type something like "design a feature that exports the
report to CSV".

### 6.5 YOLO mode

`--yolo` lets every tool run without asking, including `rm`, `git push`, and the like. Use it only in a disposable
container/VM, or in a repository that is safe to reset.

Claude Code refuses YOLO mode when run as root/sudo. Run it as a normal user. For disposable containers/VMs only,
there is a shortcut: `IS_SANDBOX=1 claude-code-mini . --yolo`.

### 6.6 Viewing and revoking permissions

- `/allow` lists the tools allowed automatically, the permissions granted this session, and the rules saved in
  `.claude/settings*.json`.
- `/allow reset` clears this session's permissions (the rule files are not changed).
- `/permissions` lists the saved permission rules, numbered, with the file each comes from. `/permissions hapus 2`
  ("hapus" = remove) revokes rule 2 from its file; Claude is asked again from the next message on.

```text
› /permissions
Aturan izin tersimpan di proyek ini:
   1. Bash(npm test)  boleh tanpa tanya · .claude/settings.local.json (hanya di komputer ini)
   2. WebFetch(domain:docs.python.org)  boleh tanpa tanya · .claude/settings.json (ikut di git, …)
Cabut satu aturan: /permissions hapus <nomor>
```

(`boleh tanpa tanya` = allowed without asking; `hanya di komputer ini` = only on this computer; `ikut di git` = in
git, shared with everyone on the project.)

- `/add-dir ../shared-lib` lets Claude work in another folder too, until claude-code-mini is closed. In
  `acceptEdits` mode, edits there are applied right away, as in the project folder.

### 6.7 When Claude asks you (multiple choice)

Sometimes Claude needs a decision only you can make, such as which database to use. It then asks with numbered
options:

```text
● Pertanyaan(Pakai database apa?)
╭─ ❓ Claude bertanya · Database ─────────────────────────────────╮
│ Pakai database apa?                                             │
╰─────────────────────────────────────────────────────────────────╯
  1. Postgres  cocok untuk banyak user
❯ 2. SQLite  satu file, tanpa server
  3. Lainnya  ketik jawabanmu sendiri
Jawab [1-3, Enter=1, atau langsung ketik jawabanmu] › 2
  → SQLite
```

(`Claude bertanya` = "Claude asks", `Lainnya` = "other: type your own answer", `Jawab` = "answer".)

- Move the `❯` marker with ↑/↓ and press Enter, or type the number and press Enter (Enter alone picks 1).
- Where it says `boleh beberapa` ("several allowed"), Space ticks options (`[x]`) and Enter sends them; or type several numbers at once, for example `1,3`.
- Want something else? Just type your own answer (or pick `Lainnya`).
- Ctrl+C cancels the question and stops Claude.
- In `-p` mode without a terminal nobody can answer, so Claude is told to choose itself and state its assumption.

In the GUI the question appears as a card with buttons (section 4.1).

## 7. Typing messages

| Type | What it does |
|---|---|
| Enter | send the message |
| `\` at the end of a line, then Enter, or Alt+Enter | new line (multi-line message) |
| ↑ / ↓ | message history (stored in `~/.claude-code-mini_history`) |
| Tab | complete `/commands` and `@paths` |
| Ctrl+V (Windows Terminal: Alt+V) | paste the clipboard image as an attachment (section 7.2) |
| `?` | same as `/help` |
| `!command` | run a shell command yourself |
| `@path` | attach a file or folder |
| `# note` | save a note to `CLAUDE.md` |

Pasted multi-line text becomes a single message automatically. In the macOS Terminal, Alt (Option)+Enter only works
after you enable "Use Option as Meta key" (in iTerm2: Option key → Esc+). Otherwise, use `\` and then Enter. In
Windows Terminal, Alt+Enter toggles full screen, so use `\` and then Enter.

### 7.1 `!command`: run a command yourself

```text
› !git status --short
! git status --short
  ⎿ M kalkulator.py
  (output akan ikut dikirim ke Claude bersama pesan berikutnya)
› summarize these changes and suggest a commit message
```

- It runs in the project folder with your shell (`$SHELL`; on Windows: PowerShell), with a 10-minute time limit.
- The screen shows at most 30 lines of output; Claude receives up to the last 30,000 characters, together with your
  next message (that is what the grey line says).
- No permission is needed, because you typed it yourself.

### 7.2 `@path`: attach a file or folder

```text
› explain the main flow in @src/app.py and @src/utils/
  ⎿ Melampirkan @src/app.py (120 baris)
  ⎿ Melampirkan isi folder @src/utils/ (5 item)
```

- A file's content is attached ("attaching … (120 lines)"), up to 200 KB; the rest is cut off. Binary files are
  skipped.
- Images and PDFs (`@design.png`, `@report.pdf`) are handed to Claude as attachments: Claude reads them itself
  with its `Read` tool.
- For a folder, its listing is attached (without `.git`, `node_modules`, `__pycache__`).
- Tab completes paths. For paths with spaces, write `\ `, e.g. `@final\ report.md`.

#### Pasting images: Ctrl+V or drag a file

```text
📎 [Gambar #1] ditempel dari clipboard (182 KB) · hapus teksnya dari pesan untuk membatalkan
› [Gambar #1] kenapa tampilan halaman ini berantakan?
  ⎿ Melampirkan tempel-104512.png
```

(`[Gambar #1]` = "image #1"; `ditempel dari clipboard` = "pasted from the clipboard"; `hapus teksnya dari pesan
untuk membatalkan` = "delete its text from the message to cancel"; `Melampirkan` = "attaching".)

- Take a screenshot to the clipboard (macOS: Ctrl+⌘+Shift+4; Windows: Win+Shift+S), then press **Ctrl+V** at the
  prompt. In Windows Terminal, Ctrl+V belongs to the terminal itself, so use **Alt+V**.
- The image is saved as an attachment and `[Gambar #1]` appears in your message. Type your question around it and
  press Enter. Delete the `[Gambar #1]` text to drop the attachment.
- **Drag an image or PDF file into the terminal window**: its path turns into an attachment (`[Gambar #2]`).
- With no image on the clipboard, Ctrl+V pastes the text as usual.
- Over SSH the server cannot see your computer's clipboard: use `@path` for a file on the server, or the GUI
  through an SSH tunnel (section 16.1). On Linux this needs `wl-paste` (Wayland) or `xclip` (X11).

### 7.3 `# note`: project memory

```text
› # always run the tests with python3 -m unittest
✓ Disimpan ke memori proyek (CLAUDE.md)
```

The note is appended as a `- …` bullet to `CLAUDE.md` (created if missing): "saved to project memory". Claude reads
this file in every session and is told about the new note right away. Lines starting with `##` are not treated as
notes.

`/memory` lists every memory file Claude reads for this folder (the project's `CLAUDE.md` and those of its parent
folders, `CLAUDE.local.md`, and your user memory `~/.claude/CLAUDE.md`, which is only loaded with
`--user-settings`):

```text
› /memory
Memori yang dibaca Claude di folder ini:
   1. ~/.claude/CLAUDE.md  memori user (semua proyek) · 12 baris · tidak dimuat (aktifkan dengan --user-settings)
   2. CLAUDE.md  memori proyek (ikut di git) · 8 baris
Buka di editor: /memory edit [nomor] · tambah catatan: /memory add <catatan> (atau # catatan)
```

("memory Claude reads in this folder"; "tidak dimuat" = not loaded; "baris" = lines.) `/memory edit` opens the
project's `CLAUDE.md` in your editor (`$VISUAL`/`$EDITOR`, otherwise nano/vim, Notepad on Windows); `/memory edit 1`,
`/memory edit lokal` (`CLAUDE.local.md`) or `/memory edit user` open another file. When the content changed, Claude
is told and rereads the file with your next message. In the GUI the file opens in the computer's default text
editor.

### 7.4 Typing while Claude works

The chat field is never locked. While Claude works, the prompt stays at the bottom of the screen, and whatever you
type there is handled the way Claude Code handles it:

**Plain messages are sent right away.** Press Enter and your message is forwarded to Claude immediately; Claude
reads it as soon as the step (tool call) that is running finishes, and adjusts its work without starting over.
This is how you correct course ("don't touch the config file", "use pytest, not unittest") or add a request while
Claude is still busy with the first one. Until Claude has read it, the message is shown in the toolbar:

```text
  ⏳ dibaca Claude setelah langkah ini: pakai pytest, bukan unittest
```

("read by Claude after this step: use pytest, not unittest".) Once Claude reads it, the message is printed in the
transcript as `› pakai pytest, bukan unittest`, at the exact point where Claude received it, and Claude carries on
with the new instruction. If the turn ends before the message is read (for example because Claude was only writing
its answer, with no tool running), the message automatically becomes the next turn: the spinner keeps going, and
you will see two `✓ Selesai` lines, one per turn. Pending `@file` attachments and `!command` output are sent along
as usual, and a follow-up message is also a `/rewind` point.

**Commands wait for the turn to end.** `/commands` (such as `/clear`, `/goal`, `/compact`), `!command` and
`# note` are not run in the middle of a turn. They queue, appear in the toolbar as
`⏳ setelah giliran selesai: /clear` ("after the turn ends: /clear"), and run in order once the turn is over,
printed as `› /clear` as if you had just typed them. Once something is queued, plain messages you type after it
queue behind it too, so the order stays the order you typed. Queued something by mistake? Press **↑** in the empty
field to pull the last queued entry back into the prompt, then edit or delete it.

**A few commands run immediately.** `/tasks`, `/help` (or `?`), `/status`, `/cost`, `/allow`, `/stop` and `/mode`
only read or change settings, so they run on the spot, their output is printed above the prompt, and Claude keeps
working.

**Everything else works as usual.** Text you have not sent yet is never lost: permission questions (section 6)
appear above the prompt and your draft comes back once you have answered, and the same happens while the queue is
processed. Esc stops the turn; if a follow-up message is still unread, Claude goes straight on to it
(`⏹ Dihentikan oleh user · lanjut ke pesan susulan`). Ctrl+D while Claude works asks first, because quitting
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

Both work while Claude is still working, and the numbers stay the same for the whole session, even after `/clear`.
On your own computer the text goes straight to the clipboard (`✓ Blok kode 2 disalin ke clipboard`, "code block 2
copied to the clipboard"): through `pbcopy` on macOS, the Windows clipboard, or `wl-copy`, `xclip` or `xsel` on
Linux. Over SSH it is sent to your terminal as an OSC 52 escape sequence, which many terminals turn into a copy (for
example Windows Terminal, kitty, WezTerm, and iTerm2 once clipboard access is allowed in its settings). Whether that
worked can't be checked, so the text is then also printed plainly between two lines, ready to select with the mouse.
In the GUI, use the copy buttons or type `/copy` in the message box.

## 8. Controlling Claude while it works

| Key or command | Effect |
|---|---|
| Enter (while Claude works) | send a follow-up message: Claude reads it after the step that is running finishes; `/commands`, `!command` and `# note` queue until the turn ends (7.4) |
| Esc or Ctrl+C (while Claude works) | stop the current turn. The context is kept; type a new instruction or `lanjutkan` ("continue"). |
| ↑ (in the empty field, with a queue) | take the last queued entry back into the prompt |
| Ctrl+C twice within 2 seconds (at the prompt) | quit |
| Ctrl+D (at the prompt) | quit; while Claude works it asks first |
| `/rewind` | restore files to how they were before an earlier prompt |

### 8.1 `/rewind`

```text
› /rewind
Kembalikan file ke kondisi sebelum prompt:
   1 add input validation
   2 run the tests, then fix whatever fails
Pilih nomor (Enter untuk batal) › 1
✓ File dikembalikan ke kondisi sebelum: add input validation
```

("Restore files to how they were before the prompt:" · "Pick a number (Enter to cancel)" · "Files restored to how
they were before: …")

- The list holds up to the last 10 prompts of this conversation; number 1 is the most recent.
- Only changes made through Claude's editing tools (`Edit`, `Write`, …) are restored. The effects of Bash commands
  (e.g. `rm`, `git commit`, `npm install`) are **not** undone; use git for those.
- Claude is told that you rewound, so it is not confused by your next message.

### 8.2 Automatic recovery

If the Claude engine crashes or the connection drops, claude-code-mini reconnects by itself (up to 3 times in a row)
and continues the same conversation:

```text
🔄 Menyambung ulang (1/3)… percakapan dilanjutkan, konteks tetap ada.
Tugas terakhir terhenti. Ketik 'lanjutkan' untuk meneruskan, atau beri instruksi lain.
```

("Reconnecting (1/3)… the conversation continues, the context is kept. The last task was interrupted. Type
'lanjutkan' to continue, or give another instruction.")

### 8.3 Keeping the computer awake

On macOS and Windows, the computer is kept from sleeping while claude-code-mini runs (on macOS like
`caffeinate -i`; on Windows the screen may still turn off), so long jobs are not cut off. This stops automatically
when you quit. To turn it off, set the environment variable `CCMINI_NO_CAFFEINATE=1`, for example
`CCMINI_NO_CAFFEINATE=1 claude-code-mini` (in PowerShell: `$env:CCMINI_NO_CAFFEINATE = 1`, then
`claude-code-mini`).

### 8.4 A bell when Claude needs you

When a turn has run for at least 30 seconds, the terminal beeps once when Claude finishes or asks something
(permission, a plan, or a multiple-choice question), in case you are in another window. Turn it off with
`CCMINI_NO_BELL=1`. In the GUI, use the 🔔 button (section 4.1).

### 8.5 Hitting an API limit: continue automatically or yourself

When a turn stops on an API limit, such as a rate limit (429), the monthly usage limit set in the Console ("You will
regain access on …"), or an overloaded server (529), claude-code-mini works out when the limit resets and asks:

```text
✗ Berhenti (kena limit)
⏸ Kena rate limit API · reset 14:05:30 (58s lagi)
Lanjutkan bagaimana?
❯ 1 Lanjut otomatis saat limit reset (14:05:30)
  2 Selalu lanjut otomatis kalau kena limit (jangan tanya lagi)
  3 Saya lanjutkan sendiri nanti (diberi tahu saat reset)
```

(1 = continue automatically at reset, 2 = always do that without asking, 3 = I'll continue myself.)

- **Automatic**: the toolbar counts down (`⏸ limit · lanjut otomatis 52s`). At reset, claude-code-mini sends
  `lanjutkan` ("continue") itself and Claude carries on. Sending any other message before then cancels it. After 5
  automatic continues in a row that still hit the limit, the next one is left to you so it does not loop forever.
- **Manual**: you are told when the limit resets (terminal bell, or a notification in the GUI); type `lanjutkan`.

In the GUI the question is a choice card and the countdown shows in the bottom bar.

| Command | What it does |
|---|---|
| `/limit` | show the current choice and whether it is waiting |
| `/limit otomatis` / `manual` / `tanya` | the default on a limit: automatic, manual, or ask (saved in `~/.config/claude-code-mini/prefs.json`) |
| `/limit batal` | stop waiting |
| `/limit sekarang` | try to continue right now |

`/limit` works at any time, also while waiting (for example to switch from manual to automatic). The default can
also come from `--on-limit otomatis|manual|tanya` or the `CCMINI_ON_LIMIT` environment variable. In `-p` mode,
`--on-limit otomatis` waits for the reset and continues by itself (at most 5 times); without it, the reset time and
the `--resume` command to continue are printed.

Note: an empty credit balance ("credit balance is too low") is not a limit with a reset time. Top up in the Console.

## 9. Managing conversations

Claude Code saves every conversation automatically, per folder, in `~/.claude/projects/`.

| How | What it does |
|---|---|
| `claude-code-mini -c` | continue the last conversation in this folder |
| `claude-code-mini -r` | pick from a list of older conversations |
| `claude-code-mini --resume <ID>` | continue a specific conversation (the ID is shown when you quit) |
| `/resume` | switch to an older conversation without quitting |
| `/clear` | start a new conversation (the old context is dropped) |
| `/compact [instructions]` | summarize the conversation to free up context (a Claude Code command) |
| `/context` | show context usage, broken down by category |
| `/export` / `/export notes.md` | save this conversation as a Markdown file in the project folder |

Example list from `/resume` or `-r` ("older conversations in this folder", with how long ago and the git branch):

```text
Percakapan lama di folder ini:
   1    5 menit lalu  run the tests, then fix whatever fails ⎇ main
   2      2 jam lalu  add a CSV export feature ⎇ feature/csv
Pilih nomor (Enter untuk batal) ›
```

When a conversation is continued, its last few messages are shown as a reminder. Claude Code's auto-compact stays
on: when the context is nearly full, the conversation is summarized automatically.

**Edit an earlier message (`/edit`).** Pick one of your messages (in the GUI: point at it and click ✎). Choose
whether the files go back too; the conversation then continues from just before that message, which is back in
the message box to change and send again. The original conversation stays in the history as it was (this is a new
branch of it).

## 10. Models, effort, and cost

| Alias | Model |
|---|---|
| `opus` (default) | `claude-opus-5-5` |
| `sonnet` | `claude-sonnet-5-5` |
| `haiku` | `claude-haiku-5-5` |
| `fable` | `claude-fable-5-2` |

This list is refreshed from the Claude Code engine every time it connects, so an alias always points to the newest
model the engine knows.

- At startup: `claude-code-mini --model sonnet` (or the full ID of any other model).
- During a session: `/model` shows the current model with the list of models and their prices, `/model haiku`
  switches. In the GUI: the **Model** menu in the bottom bar, with the price per million tokens.
- `--effort low|medium|high|xhigh|max` sets how hard Claude thinks (default: the model's own setting). Higher is
  more thorough, but slower and more expensive.
- Mid-session: `/effort` shows the current effort, `/effort high` changes it from the next request on (no restart,
  this session only), and `/effort auto` goes back to the model's default. In the GUI: the **Effort** menu in the
  bottom bar.
- `--budget 5` caps this session's cost at $5. When it is reached, Claude stops with
  `✗ Berhenti: batas budget $5 tercapai.` ("stopped: budget limit of $5 reached").
- `/cost` shows this session's total, then a summary from the record on your computer: today, the last 7 and the
  last 30 days, and per model. The record is `~/.local/share/claude-code-mini/usage.jsonl` (only time, cost, model
  and folder name; no conversation content).
- The first line of `/cost` is still the session total. `/status` summarizes the session: folder, model, mode, auth source, session ID,
  Claude Code version, background tasks, goal, and cost.

Saving money:

- Use `haiku` for light tasks (short explanations, renames) and `sonnet`/`opus` for heavy work.
- `/clear` when you switch topics, `/compact` when a conversation gets long.
- Attach only the files you need.
- Always set `--budget` for long or unattended jobs.

**Cost dashboard (GUI).** Click the cost in the bottom bar (or type `/cost`): today, 7 and 30 days and the number of
turns, a daily chart (point at or Tab to a day for its numbers), and the split per model and per project folder, with
a table view. It reads the local `usage.jsonl`; the official bill is still the Anthropic console.

## 11. Background agents and commands

Claude can run long commands (dev servers, builds, test suites) or sub-agents in the background while it keeps
helping you. Just ask, for example:

- "run npm run dev in the background, then check that the home page loads"
- "use a background agent to find every use of the calculate_tax function; meanwhile, explain the folder structure"

While tasks run, the toolbar looks roughly like this:

```text
  ⏵⏵ auto-terima edit (shift+tab)  ·  opus-5-5 · konteks 9% · $0.0412  ·  ⧗ 2 background (/tasks)
  ⧗ #1 Jalankan server dev · bash · 1m 05s · ⎿ ready on http://localhost:3000
  ⧗ #2 Cari pemakaian hitung_pajak · agent · 40s · 12 tool · 8.1k token · Grep(hitung_pajak)
```

- Progress is shown live under the prompt and refreshes every second, even while you type. For a command you see its
  last output line; for an agent, its latest activity.
- The agents' activity log is printed above the prompt. `/tasks log` turns it off or on.
- When a task finishes, claude-code-mini announces it and Claude **automatically follows up on the result**
  (`✓ Respons otomatis selesai`, "automatic response done"). Esc stops that automatic response.
- Permission requests from background agents appear above the prompt, with the agent's name.

| Command | What it does |
|---|---|
| `/tasks` | list all agents and background tasks (running and finished) |
| `/tasks 2` | details of task #2: the task, latest activity, and the last output (command) or report (agent) |
| `/tasks log` | turn the on-screen activity log on or off |
| `/stop 2` | stop task #2 (`/kill 2` works too) |
| `/stop all` | stop every background task |

Background tasks stop when the Claude process is closed (`/exit`, `/clear`, `/resume`); claude-code-mini asks you
first. In `-p` mode, claude-code-mini waits for all background tasks (and Claude's follow-up on their results) to
finish before it exits.

## 12. /goal: keep working until it's done

`/goal` makes Claude keep working until a condition you define is met. It uses Claude Code's own `/goal`: every time
Claude is about to stop, an evaluator (a small model) reads the conversation and judges whether the condition is
met. If it is not, Claude keeps working in the same turn.

Example (screen text is Indonesian; translations below):

```text
› /goal all tests pass (python3 -m unittest exits 0) and git status is clean, at most 20 turns
🎯 Goal ditetapkan: all tests pass (python3 -m unittest exits 0) and git status is clean, at most 20 turns
   Claude langsung mengerjakannya. Tiap kali ia mau berhenti, pemeriksa (model kecil, kena biaya per cek) …
   …
🎯 Cek goal #1 · belum terpenuhi · git status still shows uncommitted changes
   …
🎯 Goal berakhir: all tests pass (…) · 1 cek · 1m 12s · biaya $0.0831
   pemeriksa menilai kondisinya terpenuhi — atau mustahil dicapai; lihat jawaban terakhir Claude di atas.
```

`Goal ditetapkan` = "goal set" (followed by a short explanation the first time). `Cek goal #1 · belum terpenuhi` =
"goal check #1 · not met yet", followed by the evaluator's reason. `Goal berakhir` = "goal ended", with checks,
duration, and cost; the grey line says "the evaluator judged the condition met — or impossible to reach; see
Claude's last answer above".

| Command | What it does |
|---|---|
| `/goal <condition>` | set a goal (replacing the previous one) and start right away |
| `/goal` | status: condition, duration, number of checks, the last check's reason, cost since the goal was set |
| `/goal clear` | cancel the goal (also: `stop`, `off`, `reset`, `none`, `cancel`, `batal`, `hapus`) |

Good to know:

- While a goal is active, the toolbar shows `🎯 goal · 2m 10s · 3 cek` (with `⏸` when paused), and `/status` has a
  Goal row.
- The goal stays active across your next messages, until the evaluator judges it done or you cancel it.
- **Esc** only pauses the goal (`⏸ Goal dijeda · dihentikan user`, "goal paused · stopped by user"). Send any
  message (e.g. `lanjutkan`) to resume.
- If Claude is judged not done several times in a row without using any tool, the turn is ended forcibly and the
  goal is paused. This usually means the condition cannot be proven from the conversation, or Claude needs input
  from you. The limit is Claude Code's default (8) and can be changed with `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`.
- `🎯 Goal berakhir` is deliberately neutral: Claude Code does not say whether the condition was **met** or the
  evaluator judged it **impossible**. Read Claude's last answer to be sure.
- Continuing a conversation (`--resume`, `-c`) also restores an unfinished goal; `/clear` cancels it.
- In `plan` mode Claude cannot edit files, so a goal that needs file changes can never be met (claude-code-mini warns
  you). In `default`/`acceptEdits` mode, commands that are not allowed yet are still asked; answer `2` (don't ask
  again), or use `--yolo` in a sandbox if you want to leave it running unattended.
- Each check is one small API call: cheap, but counted. The number of checks appears in the turn statistics
  (`🎯 N cek`).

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
claude-code-mini ~/project -p "explain this repo's architecture in 10 points" > summary.txt
claude-code-mini . --model haiku -p "find forgotten TODOs and list them"
claude-code-mini . --budget 3 -p "/goal all tests pass (pytest -q exits 0), at most 20 turns"
```

- The banner is not shown; Claude's activity and answer are printed as plain text.
- Prompts that start with `/` are sent as they are, e.g. `-p "/compact"` or `-p "/goal …"`.
- **Piped input** is sent after the prompt (up to 1 million characters), e.g.
  `git diff | claude-code-mini . -p "review these changes"` or `claude-code-mini . -p "why did it fail?" < build.log`.
  Use `-p -` when the whole prompt comes from the pipe: `cat task.txt | claude-code-mini . -p -`.
- **`--output-format json`** prints one JSON object on stdout, while Claude's activity still shows on stderr. Handy
  for scripts and CI:

  ```bash
  claude-code-mini . -p "summarize the README" --output-format json > result.json
  ```

  ```json
  {"type": "result", "is_error": false, "exit_code": 0, "result": "…Claude's answer…",
   "session_id": "9f09…", "model": "claude-sonnet-5-5", "num_turns": 1, "duration_ms": 4210,
   "cost_usd": 0.0123, "usage": {"input_tokens": 1200, "output_tokens": 310, …}, "error": null}
  ```

  On failure, `is_error` is `true`, `exit_code` matches the process exit code, and `error` says why (for example a
  permission question that cannot be asked without a terminal). Get the answer with `jq -r .result result.json`.
- claude-code-mini waits for background tasks to finish before it exits, for at most 30 minutes (change it with
  `CCMINI_BG_TIMEOUT`, in seconds; `0` = no limit). If the wait runs out, the exit code is 1.
- If a goal is unfinished, it prints the command to continue: `claude-code-mini <folder> --resume <ID>`. Continue
  interactively, or keep it unattended with `claude-code-mini <folder> --resume <ID> -p "lanjutkan"`.

Exit codes:

| Code | Meaning |
|---|---|
| `0` | success |
| `1` | failure: an error, the budget ran out, a permission prompt with no terminal to answer it, a missing API key, or the Claude engine failed to start |
| `3` | a `/goal` is unfinished, was refused, or was dropped after an error |
| `130` | interrupted with Ctrl+C in a terminal |

In a script:

```bash
if claude-code-mini . --budget 2 -p "/goal pytest -q exits 0, at most 15 turns"; then
  echo "done"
else
  echo "not done (exit $?)"
fi
```

About permissions: in `-p` mode, permission prompts still appear when there is a terminal. In CI or cron (no
terminal), they are denied automatically (`✗ Izin Bash ditolak: tidak ada terminal untuk menjawab.`, "Bash
permission denied: no terminal to answer"), the turn stops, and the exit code is 1. Prepare permission rules in
`.claude/settings.json` (section 15), or run in a disposable container with `--yolo`.

## 14. Claude Code built-in and custom commands

The commands handled by claude-code-mini itself are listed in appendix B. Any other command Claude Code knows is
passed through as is, for example:

- `/compact [instructions]` to summarize the conversation.
- `/init` to create a `CLAUDE.md` based on the project.

The full list (it depends on your Claude Code version and your project) is in `/help`, under "Perintah Claude Code /
proyek" ("Claude Code / project commands"), and appears when you press Tab after `/`.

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

Then type `/release 1.4.0` in claude-code-mini. `$ARGUMENTS` is replaced with the text after the command name.

## 15. Per-project configuration

By default claude-code-mini reads **project-level** settings only:

| File | Purpose |
|---|---|
| `CLAUDE.md` | standing instructions for Claude: how to run tests, code style, things to avoid. Create it with `/init`, add to it with `# note`. |
| `.claude/settings.json` | shared permission rules (fine to commit) |
| `.claude/settings.local.json` | personal permission rules; answers of "2 (don't ask again)" are saved here. Best added to `.gitignore`. |
| `.claude/commands/*.md` | custom commands (section 14) |

User-level settings (`~/.claude/settings.json`, `~/.claude/CLAUDE.md`, and the skills, agents, commands and
plugins in `~/.claude/`) are not used, so hooks or plugins from a regular Claude Code installation don't run (and
spend API money) by accident. To use them, start with `--user-settings` (or set `CCMINI_USER_SETTINGS=1`). `/status`
shows which settings are loaded. The API-key safeguard still applies: if user settings make Claude use another
login, claude-code-mini stops (section 18).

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
claude-code-mini ~/project   # work as usual
# detach: press Ctrl+B, then D (claude-code-mini keeps running on the server)
tmux attach -t ccm           # reattach later
```

Tips:

- Don't run it as root. Claude Code refuses YOLO mode for root (except with `IS_SANDBOX=1` in a disposable
  container/VM).
- Want to run it straight from your laptop without opening a shell, like `ssh server 'claude-code-mini … -p …'`?
  Ubuntu's default `~/.bashrc` returns early for non-interactive shells, so a PATH line near the bottom is never
  read. Use the full path: `ssh server '~/.local/bin/claude-code-mini … -p …'`. A key saved with `--set-key` (or
  the installer) is still found, because claude-code-mini reads it from `~/.config/claude-code-mini/api_key` by
  itself.

### 16.1 The GUI on a server through an SSH tunnel

The GUI also works for claude-code-mini running on a server. On the server (preferably inside tmux):

```bash
claude-code-mini ~/project --gui --no-browser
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

The terminal then prints an address for other devices (`Dari HP / komputer lain`), still with the token: open it on
the phone. Anyone with that address can drive Claude on this computer, including running commands, so don't share
it, and don't combine it with `--yolo`. Host names other than this computer's are refused (DNS rebinding protection);
add a Tailscale MagicDNS name with `--allow-host name.tailnet.ts.net` to use it.

## 17. Updating and uninstalling

Updating to the newest version takes one command:

```bash
claude-code-mini --update
```

It downloads the latest `claude-code-mini.py` from GitHub into the install folder, then updates the libraries
(including the Claude Code engine) as `--setup` does. On Windows, close the other claude-code-mini windows first.

You don't have to check by hand: about twice a day claude-code-mini looks at GitHub in the background. When a
newer version is out, it prints `⬆ Versi baru claude-code-mini tersedia. Update dengan:  claude-code-mini --update`
("a new version is available; update with …") when it starts, and the GUI shows a strip at the top of the page with
a button that copies the command. Turn the check off with `CCMINI_NO_UPDATE_CHECK=1`.

Running the installer command again ([section 3.0](#30-the-fastest-way-the-one-command-installer)) works too.

If you installed by hand from a `git clone`, `--update` updates the installed command but not your clone. To keep
both in step, update from the clone instead:

```bash
cd ~/claude-code-mini     # the folder you cloned
git pull
python3 claude-code-mini.py --setup
```

To update only the libraries (e.g. `claude-agent-sdk`, which brings the latest Claude Code engine):

```bash
claude-code-mini --setup
```

Uninstall:

```bash
rm -f ~/.local/bin/claude-code-mini ~/.claude-code-mini_history
rm -rf ~/.local/share/claude-code-mini ~/.config/claude-code-mini
```

Also delete the installer's block, from `# >>> claude-code-mini >>>` to `# <<< claude-code-mini <<<` (or the
`export ANTHROPIC_API_KEY=…`/PATH lines you added yourself), in `~/.zshrc`, `~/.bashrc` or `~/.bash_profile`, and the
cloned folder if there is one. Conversation history lives in `~/.claude/projects/` (shared with the official Claude
Code); delete it by hand if needed.

On Windows (PowerShell), to update:

```powershell
cd ~\claude-code-mini; git pull; py claude-code-mini.py --setup
claude-code-mini --setup    # libraries only
```

Close any other claude-code-mini windows before updating, because Windows cannot overwrite library files that are in
use. To uninstall:

```powershell
Remove-Item "$HOME\.local\bin\claude-code-mini.exe*", "$HOME\.claude-code-mini_history" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$HOME\.local\share\claude-code-mini"
[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", $null, "User")    # if you no longer need the key
```

### 17.1 Changing your API key (rotate)

Want to replace your API key, for example to rotate it regularly or because the old one leaked? Create a new key on
the [API keys](https://platform.claude.com/settings/keys) page, then run:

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

That reads: the current key; paste the new key; checking it with Anthropic; key accepted; new key saved;
claude-code-mini uses the new key right away, also in terminals that are already open; a claude-code-mini (or GUI)
that is running keeps the old key until you close and reopen it; once it works, delete the old key on the API keys
page. Keys are only ever shown masked: the `sk-ant-` prefix and the last 4 characters. What happens:

1. The new key is checked with Anthropic first. A rejected key (`Key ditolak Anthropic (401)`) is not saved, and the
   old one stays in use. An empty Enter cancels.
2. The new key replaces the old one in the same place: `~/.config/claude-code-mini/api_key` on macOS and Linux, the
   user environment variable `ANTHROPIC_API_KEY` on Windows.
3. Terminals that are already open still carry the old key in their environment. claude-code-mini recognizes it as
   a replaced key (it only remembers its SHA-256 fingerprint, never the key) and uses the new one, so you don't have
   to open new terminals. A claude-code-mini that is running, the GUI included, keeps the old key until restarted.
4. If `~/.zshrc` or `~/.bashrc` still has a hand-written `export ANTHROPIC_API_KEY=…` line (from the older manual
   install), it offers to replace that line with one that loads the saved key, so other programs get the new key
   too.

Once the new key works, delete the old one on the [API keys](https://platform.claude.com/settings/keys) page. For
scripts: without a terminal, `--set-key` reads the key from its input, for example
`claude-code-mini --set-key < new-key.txt`.

## 18. Troubleshooting

Start with the self-check. It verifies the version, the libraries, the Claude Code engine, the command and your
PATH, the API key (with one free request to Anthropic) and Git, and prints the fix next to anything that is wrong:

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

(`Versi` = version, `Sistem` = system, `Mesin` = engine, `Perintah` = command, `tersimpan` = saved, `diterima` =
accepted, `terpasang` = installed, `Semua beres` = all good.) `✓` is fine, `!` is a warning, `✗` needs fixing; the
line after `→` is the command to run. When you ask someone for help, send them this output (the key is masked).
`claude-code-mini --version` prints the versions on one line.

**Logs and a bundle for bug reports.** claude-code-mini records the important events (start, connecting to the
engine, errors, the result of every turn, limits) in `~/.local/share/claude-code-mini/logs/claude-code-mini.log` (up
to 1 MB, plus 3 older files). Your messages are not logged, API keys are masked and your home folder is written as
`~`. `claude-code-mini --doctor --bundle` runs the check above and saves its output, the logs and `prefs.json` to one
zip file in the current folder, ready to attach to a bug report. Turn logging off with `CCMINI_NO_LOG=1`.

| Symptom | Cause and fix |
|---|---|
| `ANTHROPIC_API_KEY belum di-set.` ("not set") | No key is saved yet. Save one with `claude-code-mini --set-key` (section 3.3). |
| `✗ Dihentikan: Claude memakai auth '…', bukan ANTHROPIC_API_KEY.` ("stopped: Claude uses auth '…', not ANTHROPIC_API_KEY") | The Claude engine is using another login, so claude-code-mini stops on purpose to avoid drawing on a subscription. Make sure `ANTHROPIC_API_KEY` is exported in the same terminal. |
| `✗ Butuh Python 3.10 atau lebih baru` ("needs Python 3.10 or newer") | Install a newer Python (sections 2.1–2.3), then run `--setup` with it. |
| `✗ Gagal membuat virtualenv` ("failed to create the virtualenv"), or an error about `ensurepip` | Ubuntu/Debian: `sudo apt install -y python3-venv`, then repeat `--setup`. |
| `✗ pip install gagal` ("pip install failed") | Check your internet/proxy access to PyPI, then repeat `--setup`. |
| `claude-code-mini: command not found` | `~/.local/bin` is not on your PATH (section 3.2), or open a new terminal. |
| Installer: `Key ditolak Anthropic (401)` ("Anthropic rejected the key") | The key is mistyped, was deleted, or belongs to another workspace. Create a new one (section 2.4) and paste it again. |
| An invalid or deleted API key | Create a new key (section 2.4) and save it with `claude-code-mini --set-key` (section 17.1). |
| Installer: `Key belum bisa dicek` ("the key couldn't be checked yet") | The installer couldn't reach `api.anthropic.com`. The key is saved anyway; check your internet, proxy or firewall. |
| Windows: `running scripts is disabled on this system` | You ran the downloaded `install.ps1` file directly. Use the `irm … \| iex` line, or `powershell -ExecutionPolicy Bypass -File install.ps1`. |
| `Binary Claude Code tidak ditemukan.` ("Claude Code binary not found") | The library install is incomplete. Run `python3 claude-code-mini.py --setup`. |
| `✗ Mesin Claude Code gagal start` ("the Claude Code engine failed to start") | Check internet/proxy access to `api.anthropic.com` and that the API key is valid, then update with `--setup`. Details from the engine appear above this message. |
| `Output tool terlalu besar untuk buffer (64 MB)` ("tool output too large for the buffer") | Start with `--buffer-mb 128`, or ask Claude to read files in parts. |
| `⚠ Rate limit: …` | Your account's API limit was reached. Wait a moment, or check your limits in the Claude Console. |
| `Claude Code menolak mode YOLO kalau dijalankan sebagai root/sudo` ("Claude Code refuses YOLO mode as root/sudo") | Run as a normal user. In disposable containers/VMs only: `IS_SANDBOX=1`. |
| Alt+Enter doesn't add a new line (macOS) | Enable "Use Option as Meta key" in Terminal, or end the line with `\`. |
| Alt+Enter switches to full screen (Windows Terminal) | That is a Windows Terminal key. End the line with `\` and press Enter. |
| `python` opens the Microsoft Store (Windows) | Python is not installed, or use `py`. Install it with `winget install -e --id Python.Python.3.13`. |
| `The term 'claude-code-mini' is not recognized…` (Windows) | `%USERPROFILE%\.local\bin` is not on your PATH (section 3.5), or open a new terminal. |
| `✗ pip install gagal` with `Access is denied` / WinError 5 or 32 (Windows) | Another claude-code-mini window is still using the library files. Close it, then repeat `--setup`. |
| Odd codes like `←[32m` appear, or the prompt looks broken (Windows) | Run it in Windows Terminal, not in the mintty Git Bash window or MobaXterm's local terminal. |
| Windows: `irm: command not found` and `iex: command not found` | The Windows installer line was typed into a bash terminal (MobaXterm, Git Bash, Cygwin). Open PowerShell (Windows key, type `PowerShell`) and run it there. |
| Activity lines show `PowerShell(…)` instead of `Bash(…)` (Windows) | Git for Windows is not installed: `winget install -e --id Git.Git`, then open a new terminal. If Git lives somewhere unusual, set `CLAUDE_CODE_GIT_BASH_PATH` to its `bash.exe`. |
| `Mesin Claude Code (claude.exe) tidak ikut terpasang` ("the Claude Code engine was not installed", Windows ARM64) | Use the x64 build of Python, or `irm https://claude.ai/install.ps1 \| iex`, then repeat `--setup`. |

## 19. FAQ

**How much does it cost?**
It depends on the model and the length of the work; Anthropic bills per token. The cost per turn and the session
total are always visible (in the toolbar, on the `✓ Selesai` line, and via `/cost`). The example in section 4
(Sonnet, 8 steps) cost about $0.04. Cap it with `--budget`.

**Does it use my Claude Pro/Max subscription quota?**
No. claude-code-mini only runs with `ANTHROPIC_API_KEY`; if it detects any other login source, it stops.

**Is there a GUI?**
Yes: `claude-code-mini --gui` opens the interface in your browser, with the same features as the terminal version (section 4.1).

**How is it different from the official Claude Code?**
The engine is the same. claude-code-mini adds an Indonesian interface, live cost and token info, background-task
monitoring in the toolbar, and the API key safeguard. On the other hand, a few things are not available: IDE
integration, subscription login, and user-level settings.

**Does it work on Windows?**
Yes, on Windows 11 (sections 2.3 and 3.5). Git for Windows is recommended so that Claude can use Bash. WSL (Ubuntu)
works too; follow the Ubuntu steps there.

**Where are conversations stored?**
In `~/.claude/projects/`, in Claude Code's format. Your typing history is in `~/.claude-code-mini_history`.

## 20. Git: changes, commits, pull requests, worktrees

claude-code-mini records what each turn changed (with git, without touching your staging area or history). When files
changed, the turn ends with a line like:

```text
📝 2 file berubah +6 −1 · kalkulator.py, test_kalkulator.py · /diff turn untuk detail · /commit untuk commit
```

(`file berubah` = "files changed", `untuk detail` = "for details".)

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

**Watch CI (`/pr watch`).** Checks this branch's pull request (or `/pr watch 12` for PR 12) every 30 seconds. When a
check fails, Claude gets the failure log and is asked to fix it and push to the same branch (up to 3 times, once per
commit). When everything is green you get a notification. The CI state shows in the toolbar; `/pr watch stop` stops
watching.

**Worktrees.** `claude-code-mini --worktree login-fix` creates a separate working copy under
`~/.local/share/claude-code-mini/worktrees/` on branch `ccm/login-fix` and starts the session there; your main checkout
is not touched. Running the same command again continues that worktree.

| Command | What it does |
|---|---|
| `/worktree` | list this repo's worktrees: main and the ones claude-code-mini made (name, branch, clean or ±files) |
| `/worktree remove <name>` | remove a worktree; if it has uncommitted changes you are asked first. Its branch is kept |
| `/worktree remove <name> --force` | remove without asking |
| `/worktree prune` | clean up records of worktrees whose folder is gone |

A session can't remove the worktree it is running in.

**Project actions.** Keep the commands you run often in `.claude-code-mini.json` (T3 Code's `t3.json` format is read
too):

```json
{ "scripts": [
  { "name": "Setup", "command": "pip install -r requirements.txt", "runOnWorktreeCreate": true },
  { "name": "Test", "command": "pytest -q" } ] }
```

`/run` lists them, `/run test` or `/run 2` runs one (its output goes to Claude). Actions with `runOnWorktreeCreate` run
once when a new worktree is created. In the GUI they are in the **▶ Aksi** menu, and changes are in the **Perubahan**
panel (the branch button in the top bar, or Ctrl+Shift+G).

## 21. Parallel conversations (GUI and terminal)

The GUI can run several conversations at once, each with its own Claude process. While Claude is working, **+ Baru**
("new") doesn't stop it; it asks where to open the new conversation instead:

- **Di folder yang sama** ("in the same folder"): quick; fine for questions or tasks that don't touch the same files.
- **Di worktree terpisah** ("in a separate worktree"): the new conversation gets its own folder and branch
  (`ccm/paralel-…`), so the two can't overwrite each other's files. Merge it later with `/pr` or `git merge`, then
  remove it with `/worktree remove`.

Clicking an old conversation in the history while Claude works also opens it alongside. The **Sedang berjalan**
("running") list in the sidebar shows every open conversation and its state (working, waiting for you, ready, plus its
worktree name), and the number on the sidebar button counts them. ✕ closes one (its process stops, the conversation
stays in the history). Up to 8 at once.

**In the terminal:** `/paralel <task>` runs another task at the same time as a background `claude-code-mini -p` run
(add `--worktree` for its own folder and branch). The toolbar shows `⧉ 1 paralel` while it runs and tells you when it
is done; `/paralel` lists the runs, `/paralel 2` shows a result and the `--resume` command to continue that
conversation interactively, and `/paralel stop 2` stops one. Nobody can answer permission prompts in the
background, so it runs in `acceptEdits` (file edits allowed; commands only if your rules allow them). Its cost shows
in the cost dashboard and `/cost`, not in the session total in the toolbar.

**The budget covers all of them.** `--budget 5` in the GUI caps the *total* of all conversations, including closed
ones. The bottom bar shows `this conversation's cost · semua $…` ("all"). Once the total is used up, running turns are
stopped and new messages are refused.

## 22. Appendix

### A. Command-line options

```text
usage: claude-code-mini [-h] [--model MODEL]
                        [--mode {default,acceptEdits,plan,auto,bypassPermissions,dontAsk}]
                        [--effort {low,medium,high,xhigh,max}]
                        [--budget BUDGET] [--on-limit {otomatis,manual,tanya}]
                        [--yolo] [-c] [-r [SESSION_ID]] [-p PROMPT]
                        [--output-format {text,json}] [--buffer-mb BUFFER_MB]
                        [--setup] [--update] [--set-key] [--doctor] [--bundle]
                        [--user-settings] [--version] [--gui] [--port PORT]
                        [--no-browser] [--host ALAMAT] [--allow-host NAMA]
                        [-w [NAME]]
                        [repo]
```

| Option | What it does |
|---|---|
| `repo` | the project folder (default: the current folder) |
| `--model MODEL` | a model or the alias `opus`/`sonnet`/`haiku`/`fable` (default: `claude-opus-5-5`) |
| `--mode MODE` | the starting permission mode (default: `acceptEdits`) |
| `--effort LEVEL` | `low`, `medium`, `high`, `xhigh`, `max` |
| `--budget USD` | cost limit, e.g. `5` (in the GUI: the total of all conversations, section 21) |
| `--on-limit otomatis\|manual\|tanya` | on an API limit: continue automatically at reset, manually, or ask (section 8.5) |
| `--yolo` | every tool without asking (`bypassPermissions`) |
| `-c`, `--continue` | continue the last conversation |
| `-r`, `--resume [ID]` | continue an older conversation (without an ID: pick from a list) |
| `-p`, `--print PROMPT` | one-shot, then exit (exit codes in section 13); `-p -` = prompt from the pipe |
| `--output-format json` | `-p` mode: the result as one JSON object on stdout (section 13) |
| `--buffer-mb MB` | the tool-output size limit (default: 64) |
| `--setup` | install/update the libraries and the `claude-code-mini` command |
| `--update` | download the newest version from GitHub, then update the libraries (section 17) |
| `--set-key` | save or replace the API key; checked with Anthropic first, never shown on screen (section 17.1) |
| `--doctor` | check the installation end to end and show how to fix what is wrong (section 18) |
| `--doctor --bundle` | the same, then save its output and the logs to a zip file for a bug report (section 18) |
| `--user-settings` | also load your user settings from `~/.claude` (skills, agents, commands, hooks, MCP, `CLAUDE.md`; section 15) |
| `--version` | the versions of claude-code-mini, the SDK and Claude Code |
| `--gui` | open the GUI in your browser (section 4.1) |
| `--port PORT` | GUI port (default: 8765; if it is taken, the next free one is used) |
| `--no-browser` | GUI: don't open a browser (e.g. on a server, section 16.1) |
| `--host ADDRESS` | GUI: reachable from a phone/other computer: `tailscale`, an IP, or `0.0.0.0` (section 16.2) |
| `--allow-host NAME` | GUI with `--host`: an extra accepted host name |
| `-w`, `--worktree [NAME]` | work in a separate git worktree on branch `ccm/NAME` (section 20) |

### B. In-session commands

| Command | What it does |
|---|---|
| `/help` (or `?`) | help |
| `/status` | session info: model, mode, folder, session ID, auth, Claude Code version, background tasks, goal, cost |
| `/cost` | the session's total cost, plus today / 7 days / 30 days |
| `/mcp` | this project's MCP servers (from `.mcp.json`) and their status |
| `/context` | context window usage |
| `/model [alias or ID]` | show the models and prices, or switch the model |
| `/effort [level]` | show or change the effort: low, medium, high, xhigh, max, auto (section 10) |
| `/export [file]` | save the conversation as a Markdown file (section 9) |
| `/mode [name]` | show or switch the permission mode |
| `/allow` / `/allow reset` | show permissions / clear this session's permissions |
| `/permissions` / `/permissions hapus N` | saved permission rules, numbered / revoke rule N (section 6.6) |
| `/add-dir [folder]` | let Claude work in another folder too, until the session closes (section 6.6) |
| `/rename [title]` | show or change this conversation's name |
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
| `/limit [otomatis\|manual\|tanya\|batal\|sekarang]` | what happens on an API limit (section 8.5) |
| `/paralel <task>` / `/paralel` / `/paralel 2` | another task in the background / list / result (section 21) |
| `/clear` | start a new conversation |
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
| `~/.local/bin/claude-code-mini` | the launcher command |
| `~/.local/share/claude-code-mini/claude-code-mini.py` | the copy of the script that actually runs |
| `~/.local/share/claude-code-mini/venv/` | libraries: claude-agent-sdk (with the Claude Code engine), rich, prompt_toolkit |
| `~/.local/share/claude-code-mini/uploads/` | attachments from the GUI (deleted after 14 days) |
| `~/.local/share/claude-code-mini/update-check.json` | the result of the last version check |
| `~/.local/share/claude-code-mini/usage.jsonl` | cost per turn for `/cost` (time, cost, model, folder name) |
| `~/.local/share/claude-code-mini/logs/` | event log (no message content; API keys masked) for tracking down problems (section 18) |
| `~/.config/claude-code-mini/prefs.json` | remembered choices: `/limit`, `/statusline`, `/vim` |
| `~/.local/share/claude-code-mini/worktrees/` | worktrees from `--worktree` and parallel conversations (section 20) |
| `<project>/.claude-code-mini.json` | project actions for `/run` (section 20) |
| `~/.config/claude-code-mini/api_key` | the API key (macOS/Linux; readable only by your account) |
| `~/.config/claude-code-mini/rotated_keys` | SHA-256 fingerprints of replaced keys (not the keys) |
| `~/.claude-code-mini_history` | your typing history |
| `~/.claude/projects/` | conversations (Claude Code format) |
| `<project>/CLAUDE.md`, `<project>/.claude/` | project settings (section 15) |

If `XDG_DATA_HOME` is set, the data folder moves to `$XDG_DATA_HOME/claude-code-mini`. On Windows, `~` is
`%USERPROFILE%` (e.g. `C:\Users\budi`) and the command is `claude-code-mini.exe`.

### E. Environment variables

| Variable | What it does |
|---|---|
| `ANTHROPIC_API_KEY` | the API key (required) |
| `CCMINI_NO_CAFFEINATE=1` | macOS/Windows: don't keep the computer awake |
| `CCMINI_NO_BELL=1` | don't ring the terminal bell when Claude finishes or asks (section 8.4) |
| `CCMINI_ON_LIMIT=otomatis` | the default on an API limit: `otomatis`, `manual`, or `tanya` (section 8.5) |
| `CCMINI_BG_TIMEOUT` | `-p` mode: how long to wait for background tasks, in seconds (default 1800; `0` = no limit) |
| `CCMINI_NO_UPDATE_CHECK=1` | don't check GitHub for a new version (section 17) |
| `CCMINI_USER_SETTINGS=1` | same as `--user-settings`: also load the settings in `~/.claude` (section 15) |
| `CCMINI_NO_LOG=1` | don't write the log file (section 18); `CCMINI_LOG_DIR` moves its folder |
| `CLAUDE_CODE_GIT_BASH_PATH` | Windows: where `bash.exe` is, if Git for Windows is installed in an unusual place |
| `IS_SANDBOX=1` | allow YOLO mode as root (disposable containers/VMs only) |
| `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP` | the limit on consecutive `/goal` rejections (Claude Code default: 8) |
| `XDG_DATA_HOME` | where the data folder lives (default: `~/.local/share`) |
| `CCMINI_NO_ARROWS=1` | use the plain typed prompt instead of arrow-key menus |
| `CCMINI_NO_TURN_DIFF=1` | turn off the per-turn change summary (section 20) |

## License

claude-code-mini is licensed under the [Apache License 2.0](../LICENSE).
