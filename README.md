<p align="center">
  <img src="docs/images/logo.svg" width="120" height="120" alt="CodeBoy logo: a kid with a steel-blue cap with a red brim, whose eyes are a terminal prompt">
</p>

# CodeBoy

[![tests](https://github.com/imransetiadi/claude-code-mini/actions/workflows/tests.yml/badge.svg)](https://github.com/imransetiadi/claude-code-mini/actions/workflows/tests.yml)
[![release](https://img.shields.io/github/v/release/imransetiadi/claude-code-mini)](https://github.com/imransetiadi/claude-code-mini/releases/latest)
[![license](https://img.shields.io/github/license/imransetiadi/claude-code-mini)](LICENSE)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![platforms](https://img.shields.io/badge/platforms-macOS%20%C2%B7%20Linux%20%C2%B7%20Windows%2011-lightgrey)

A coding assistant powered by Claude, in its own window, your browser or your terminal, that runs on your own **Anthropic
API key**. It is one Python file on top of the [Claude Agent SDK](https://pypi.org/project/claude-agent-sdk/), installs
without admin rights, and speaks English or Bahasa Indonesia. Claude Opus is the default model; Sonnet, Haiku and Fable
are one command away.

**[Install](#install)** · **[First steps](#first-steps)** · **[What it does](#what-it-does)** ·
**[Full guide](docs/TUTORIAL.en.md)** · **[Panduan lengkap (Bahasa Indonesia)](docs/TUTORIAL.md)** ·
**[What's new](CHANGELOG.md)**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/gui-permission-dark.png">
  <img src="docs/images/gui-permission.png" width="100%" alt="The GUI while Claude works on 'Add a test for divide() in test_calculator.py, then run the tests': the steps 'Read test_calculator.py, 16 lines' and 'Edited test_calculator.py +3' with the three new lines in color, then 'Running python3 -m unittest -v' with the card 'Claude needs your permission' and the buttons Yes, Yes and don't ask again, and No. Above the message box is Claude's plan: 1 of 2, Running all tests.">
</picture>

*The GUI in a demo project: every step is one line, the change is right there, and Claude asks before it runs the tests.
Its plan stays in view above the message box.*

> Unofficial community project, not affiliated with or endorsed by Anthropic. "Claude" and "Claude Code" are
> trademarks of Anthropic. Up to version 1.9.0 CodeBoy was called claude-code-mini. The repository and
> the folders with your settings still have that name, and the old command goes on working where it was installed.

## Install

You need an **Anthropic API key** with credit: create one in the [Claude Console](https://platform.claude.com/settings/keys).

### The app

Download one file and open it. It has its own window and icon, and needs no terminal and no Python.

| Your computer | Download | Then |
|---|---|---|
| Windows 10 or 11 | [codeboy-windows.exe](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-windows.exe) | Double-click it. On "Windows protected your PC": **More info**, **Run anyway** |
| Mac with Apple silicon (M1 or newer) | [codeboy-mac-arm64.dmg](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-mac-arm64.dmg) | Drag the app to Applications and open it. On the first warning: **System Settings > Privacy & Security > Open Anyway** |
| Mac with Intel | [codeboy-mac-x64.dmg](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-mac-x64.dmg) | The same |
| Ubuntu, Debian | [codeboy-ubuntu.deb](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-ubuntu.deb) | `sudo apt install ./codeboy-ubuntu.deb` |
| Other Linux | [codeboy-linux.AppImage](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-linux.AppImage) | `chmod +x` the file, then open it |

The system warns because the app isn't signed with a paid certificate. The first start downloads Claude's engine from the
Python Package Index (about 160 MB), then asks for your key and a project folder. The `codeboy` command for the
terminal comes with it. [More about the app](docs/TUTORIAL.en.md#38-the-app-with-its-own-window).

### In the terminal

One line installs the terminal command, and the same GUI in your browser. The installer takes care of the rest, Python
included, and asks for the key at the end.

**macOS and Linux**, in a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh | bash
```

**Windows 11**, in PowerShell (not in Git Bash or MobaXterm):

```powershell
irm https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.ps1 | iex
```

Paste your key when it asks; nothing shows on screen while you do. The installer checks the key with Anthropic (free)
and saves it where only your account can read it.

Would you rather install by hand, or read the script first? See the
[step-by-step setup](docs/TUTORIAL.en.md#3-installation).

## First steps

Open a new terminal in a project folder and start it there. You can also click the **CodeBoy** icon that the
installer added.

```bash
CodeBoy          # in the terminal
codeboy --gui    # in your browser
```

Then say what you want in plain words, for example "run the tests, then fix whatever fails".

<img src="docs/images/terminal-session.svg" width="100%" alt="Terminal screenshot of a codeboy session: Claude asks permission to run the tests, sees test_divide fail, finds that divide multiplies, fixes calculator.py with a line-numbered diff, runs the tests again, and reports 5 steps, 15.3 seconds and a cost of $0.0297, followed by '1 file changed'.">

*A real session in the terminal, recorded with Claude Sonnet 5.5: it asks before running the tests, finds the bug, shows
the fix as a diff, and runs the tests again.*

| Type | To |
|---|---|
| `1`, `2` or `3` | answer a permission question: yes, yes and don't ask again, or no |
| Esc | stop Claude; the conversation is kept |
| Shift+Tab | switch between asking before every edit, editing freely, and planning first |
| `/` | see the commands, the ones you use most first |
| `@file`, `!command`, `# note` | attach a file, run a command yourself, save a note for Claude |
| `/model sonnet` | switch to a cheaper model for lighter work; `/model` lists them all with their prices |
| `/help diff` | explain one command; `/help` lists them all |
| `/language id` | switch to Bahasa Indonesia; the terminal and the GUI each remember their own language |
| Ctrl+D | quit; `codeboy -c` continues where you left off |

Claude reads the project folder freely, edits files in it without asking (you see every change, and `/rewind` undoes
them), and asks before it runs a command or looks outside the folder.

## What it does

**Everything the Claude Code engine can do.** Permission questions, line-numbered diffs, plan mode, sub-agents, background tasks, `/goal`,
MCP servers, `CLAUDE.md`, and your own commands. You can keep typing while Claude works.

**Has a full GUI.** Claude's steps in plain words, its plan, code and changes in color, and a start page with your latest
conversations and what isn't committed yet. Also a history with search, attachments, a Changes panel where you accept or
discard edits, formulas and diagrams (without internet too), voice input, a command palette, and seven themes.

**Keeps you safe.** A [guard](docs/TUTORIAL.en.md#68-the-guard-for-dangerous-commands) stops destructive commands such as
`rm -rf ~`, `git push --force` or `terraform destroy` and waits for your yes, in every mode. It only runs with
`ANTHROPIC_API_KEY`, so it never draws on a Claude Pro or Max subscription.

**Shows what it costs.** Live tokens and cost, a dashboard per model and project, and
[limits](docs/TUTORIAL.en.md#22-more-tools-budgets-notifications-search-issues-queue) per session, day and month.

**Works with Git.** See [what each turn changed](docs/TUTORIAL.en.md#20-git-changes-commits-pull-requests-worktrees),
commit with a message Claude writes, open a pull request, watch its CI, or start from an issue. GitHub and GitLab.

**Does several things at once.** [Parallel conversations](docs/TUTORIAL.en.md#21-parallel-conversations-gui-and-terminal),
a task queue that runs unattended, two models compared on the same task, and a message on your phone when Claude is done.

**Fits into scripts.** `codeboy -p "…"` answers once and exits, with
[exit codes and JSON output](docs/TUTORIAL.en.md#13-one-shot-mode--p-for-scripts-and-ci).

**Comes with you.** [Open the GUI on your phone](docs/TUTORIAL.en.md#162-the-gui-from-your-phone-or-another-computer---host)
with a QR code, over Tailscale or your own network. A
[backup](docs/TUTORIAL.en.md#172-back-up-or-move-to-another-computer) moves your settings and conversations to another
computer, also between Windows, macOS and Linux.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/gui-session-dark.png">
  <img src="docs/images/gui-session.png" width="100%" alt="The GUI after two requests: the chat history on the left; in the conversation, Claude's answers with Copy, Listen and Retry buttons, its steps folded into one sentence ('Edited 1 file, ran 1 command'), and the card '2 files changed +6 −0' with View changes and Commit buttons; at the bottom the message box, the model and mode, the context usage and the cost.">
</picture>

*Later in the same demo: the steps folded into one sentence, what it cost, and the changed files, ready to review or commit.*

## Documentation

| | |
|---|---|
| [Full guide](docs/TUTORIAL.en.md) | Everything, from installing to background agents. [Dalam Bahasa Indonesia](docs/TUTORIAL.md) |
| [All options, commands, keys, files and variables](docs/TUTORIAL.en.md#23-appendix) | The reference |
| [Troubleshooting](docs/TUTORIAL.en.md#18-troubleshooting) and [FAQ](docs/TUTORIAL.en.md#19-faq) | When something doesn't work |
| [Using it on a server or from your phone](docs/TUTORIAL.en.md#16-using-it-on-an-ubuntu-server-over-ssh) | SSH, tunnels, Tailscale |
| [Developing](docs/DEVELOPING.md) | How it is built, tested and released |
| [Changelog](CHANGELOG.md) | What changed in each version |

## Update, go back, get help

```bash
codeboy --update        # get the newest release (the GUI has a button for it)
codeboy --rollback      # go back to the version you had before the update
codeboy --backup        # settings and conversations in one file, without your API key
codeboy --restore FILE  # put a backup back, also on another computer
codeboy --set-key       # replace your API key
codeboy --doctor        # check the installation and show how to fix what is wrong
```

The installer and `--update` take the newest [release](https://github.com/imransetiadi/claude-code-mini/releases/latest)
and replace nothing until the download matches its SHA-256 checksum. After an update in the GUI, the app restarts and your
open conversations and unsent text come back.

Found a bug? `codeboy --doctor --bundle` makes a zip file for the
[bug report](https://github.com/imransetiadi/claude-code-mini/issues), without your messages or keys. To remove
CodeBoy, see [Updating and uninstalling](docs/TUTORIAL.en.md#17-updating-and-uninstalling).

## Good to know

- API usage is billed to the account that owns the key, and is subject to
  [Anthropic's terms](https://www.anthropic.com/legal/commercial-terms).
- `--yolo` lets Claude do anything without asking, except what the guard catches. Use it only in a disposable sandbox:
  the guard knows a list of destructive commands, not every way to do damage.
- Several ideas come from [T3 Code](https://github.com/pingdotgg/t3code) and [jcode](https://github.com/1jehuang/jcode).
  The GUI uses [Geist](https://github.com/vercel/geist-font) (SIL OFL 1.1) and [Phosphor](https://phosphoricons.com) icons
  (MIT); [KaTeX](https://katex.org) and [Mermaid](https://mermaid.js.org) (MIT) draw the formulas and diagrams.

## License

Licensed under the [Apache License 2.0](LICENSE). Copyright 2026 Imran Setiadi.
