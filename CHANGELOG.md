# Changelog

All notable changes to CodeBoy, which was called claude-code-mini up to version 1.9.0. Versions follow
[Semantic Versioning](https://semver.org/); each version is a
[GitHub release](https://github.com/imransetiadi/claude-code-mini/releases) with `claude-code-mini.py` and the
installers attached. `codeboy --update` installs the newest release (up to version 1.6.2 it took the newest
`main`); `codeboy --version` shows the release number and the exact file (`1.0.0 (abc1234)`).

To release: bump `VERSION` in `src/00_bootstrap.py`, add a section here, run `python tools/build.py`, merge, then press
**Run workflow** at [Actions > release](https://github.com/imransetiadi/claude-code-mini/actions/workflows/release.yml).
It checks that everything is in place and publishes the release with this section as its notes.

## [2.1.0] - 2026-12-25

A check of everything in CodeBoy, in the terminal, the browser and the app with its own window, with what it found fixed.

### Changed

- **The terminal has its own language, English by default.** The terminal and the GUI used to share one choice. Now each remembers its
  own: if you had chosen Bahasa Indonesia, the GUI stays that way and the terminal starts in English. `/language id` in the terminal
  brings Indonesian back there.
- **`/help` in the terminal is a table you can read**, also in a narrow window. `/help diff` explains one command, `/help keys` shows
  only the keys, and a mistyped command gets a suggestion (`/skils`: did you mean `/skills`?).
- **`/model`, `/effort`, `/mode` and `/language` without anything after them open a list to pick from** with the arrow keys.
- Long choices in the terminal's questions wrap instead of being cut off, and the status bar drops whole items in a narrow window,
  the least important first.
- **Help in the GUI is a window with a search box**: every key and every command. Click a command to put it in the message box.
- `/status` in the GUI is a table that fits on a phone.

### Added

- **Find in the conversation** (**⋯ > Find in this conversation**, and Ctrl+F in the app with its own window): marks every place and jumps
  from one to the next. It works on phones too, and in conversations with hundreds of questions.
- **The app with its own window has a right-click menu**: copy, cut and paste, copy a picture, open or copy a link. Its menus follow the
  language you choose in the page.
- When the page in that window crashes it is loaded again, and when it stops responding you are asked whether to wait. Claude goes on
  working meanwhile.

### Fixed

- A step that you refused said the same as one that had failed. It now says "Not run".
- After "yes, and don't ask again" the note says what is no longer asked and where that is saved.
- Counts are written correctly in English ("1 file", not "1 files").
- What a parallel task or the queue reported could land in the middle of the line you were typing.
- `codeboy --version` answers about three times faster, and `codeboy --doctor` notices libraries that are installed but can't be loaded.
  `codeboy --doctor | head` no longer ends with an error.
- "Open on your phone" shows the command to start with, ready to copy.
- The **Listen** button can be reached by voice control under the name it shows.

## [2.0.0] - 2026-12-24

claude-code-mini is now called **CodeBoy**, and it can be an app with its own window.

### Changed

- **A new name, CodeBoy, and a new logo**: a kid with a cap, whose eyes are a terminal prompt, `>_`. The command is `codeboy`. When you
  update, your conversations, API key and settings stay where they are, in folders that keep the old name, and the
  `claude-code-mini` command goes on working next to the new one. The icons with the old name are replaced by new ones; one that you
  pinned to the taskbar or the Dock yourself has to be pinned again.
- **The file with a project's actions and prompts is now `.codeboy.json`.** `.claude-code-mini.json` is still read when a project
  doesn't have the new one.
- The icon is sharper on Windows: small sizes have a drawing of their own.

### Added

- **An app with its own window**, for Windows (`.exe`), Mac (`.dmg`, for Apple silicon and Intel), Ubuntu and Debian (`.deb`) and
  other Linux (`.AppImage`). Download one file and open it: no terminal, no Python. The first start downloads Claude's engine,
  asks for your API key and a project folder, and shows the GUI; after that it opens your last project right away. It works on
  the installation you may already have, with your settings, key and conversations, and brings the `codeboy` command along.
  Updating and going back to the version before work from the window too. The installers aren't signed with a certificate yet, so
  Windows and macOS warn about an unknown publisher; the [guide](https://github.com/imransetiadi/claude-code-mini/blob/main/docs/TUTORIAL.en.md#38-the-app-with-its-own-window) says what to
  click.

### Fixed

- **Windows: the guard recognizes your project when Git Bash writes it as `/d/work/shop`.** `rm -rf D:/work/shop` was asked about, but
  the same folder written that way was not, nor was a home folder outside `C:\Users`. A whole drive without a slash at the end
  (`rm -rf /d`) was missed too.

## [1.9.0] - 2026-12-23

Updates that can't leave you without a working app, backups that move between Windows, Mac and Linux, long conversations that
stay fast on a phone, and a plan that Claude makes by itself.

### Changed

- **An update that fails halfway can no longer leave you without a working app.** `--update` used to change the libraries of the
  version in use, so when it was cut off at the wrong moment (in 4 of 10 tries), claude-code-mini didn't start any more. Now the
  new version is installed next to the one you have, really started once, and only then switched to, in a single step. Connection
  lost, disk full, computer switched off, a library that can't be installed, a new version that doesn't run on your computer: you
  keep the version you had, and are told what happened, at the next start if need be. The button in the GUI works the same way.
  This already helps when you update from 1.8.2 or older: if that goes wrong, the old version puts itself back.
- **`--rollback` needs no internet** and takes a moment, because the version before keeps its libraries.
- On Windows, `--update` no longer asks you to close other windows of the app first.
- **Claude makes its plan by itself.** For a task with three or more parts, the plan above the message box (in the terminal:
  the `● Plan(…)` lines) now appears without asking for it, and its items are ticked off one by one. Until now you had to ask:
  in a test with three such tasks, Opus 5.6 and Sonnet 5.6 never made one. Questions and small changes stay without a plan,
  and so does `-p`. Conversations you started before this version go on as they were.
- **Long conversations are fast in the GUI, above all on a phone.** Measured with a conversation of 150 questions on a phone
  profile (a processor four times slower): it can be read less than 2 seconds after opening instead of 14. Scrolling ran at 8
  to 15 pictures per second and an answer coming in at about 8; both are now at about 60. A key you press shows after 20 ms
  instead of 60. The newest messages are drawn first; the ones above follow when the page has time, or as soon as you scroll
  or jump there.
- **A phone that connects again gets only what it missed.** Before, the whole conversation was downloaded and drawn again
  every time the connection had been gone (6 MB and 12 seconds in the same test). Now it takes under half a second, and the page
  stays where you were reading. What goes to other devices is also sent compressed, about half as much.

### Fixed

- **A backup from another system goes to the right places.** Made on Windows and restored on a Mac or Linux (or the other way
  around), two projects with the same name outside your home folder (`D:\one\app` and `D:\two\app`) ended up in one folder with
  their conversations mixed. They now stay two. A folder is also found when its capitals differ, conversations from a worktree go
  to the project itself, and a drive that the new computer doesn't have is no problem.
- **After a restore you see which project folders aren't here yet**, and what to do about them. Their conversations were there, but
  nothing said why they didn't show up.
- **A long conversation opened from the history is there in full.** The GUI left out everything but the last 400 messages
  without saying so: of a conversation with 400 questions and their steps only 19 were shown.
- **Alt+Up and Alt+Down stop exactly at the question** in long conversations with pictures. They could miss it by half a
  screen, or skip one.
- **A phone that wakes up connects again within seconds, also when the browser kept old connections.** Such a connection is dead
  without the browser knowing, and when the page got one of those, new answers took 25 seconds or longer to appear.
- **On a phone the conversation stays where you were reading when the keyboard opens.** If you had scrolled up and tapped the
  message box, it jumped to the very first message. And the page now always notices the first time that the keyboard opens;
  sometimes it only did from the second time on, so the line of settings took up room above the keyboard.
- **A search in the history shows the message that has the most of your words**, not the first one that has any of them.
- **`/pr` works when an earlier pull request had the same title.** The branch from last time was still there, so it stopped with
  "Couldn't create branch". The new branch now gets a number (`ccm/update-readme-2`).
- **The zip from `--doctor --bundle` no longer has your user name in it on Windows.** The settings and some log lines write the
  home folder as `C:\\Users\\Name`, which was not recognized and stayed in, although the message says it is taken out.
- **`--set-key < new-key.txt` accepts a file from Notepad or from `echo … > new-key.txt` in PowerShell.** It said "That's not
  an Anthropic API key" because of the invisible characters Windows puts at the start of such a file.

### Tests

- Two new suites, on real Windows, macOS and Linux: `tests/update.py` breaks an update in every way we know and checks that the
  command still answers, `tests/move.py` restores backups made on the other systems and goes on with their conversations.
- A new suite, `tests/flows.py`, for the parts that no test ran yet: replacing the API key, `--doctor`, `/pr`, and what the app
  does when Claude's process dies, a limit is used up, or a goal isn't reached.

## [1.8.2] - 2026-12-23

Fixes from using the app for real work on Windows: closing it, restarting it after an update, and coming back to a
conversation.

### Fixed

- **Quit closes the app at once while Claude is working.** It waited until the running command was done, sometimes for
  minutes, although it had just said that the work would be stopped. The same goes for Ctrl+C in its terminal while a
  `!command` runs.
- **What Claude was running stops too, on Windows as well**: with Quit, with **Restart now** after an update, and when you
  close one conversation. On Windows the command went on in the background without the app.
- **A message you sent while Claude was working is there again when you reopen the conversation.** Claude had read it, but the
  history left it out; so did `/export` and `/search`. **Edit from here** now works on such a message, and on the one before it.
- **Two tabs with the same conversation no longer take each other's unsent text.** An empty tab deleted what was typed in the
  other one. A restart with a message Claude hadn't read yet also replaced the unsent text, and that message came back at every
  reload, even after it was sent.
- **The Code and Copy buttons no longer cover a diagram.** On a phone they hid its last box; they have a line of their own now.

## [1.8.1] - 2026-12-22

Fixes from a second round of testing: on Macs with an Apple and with an Intel processor, and in Chrome on an Android emulator
with its own on-screen keyboard.

### Fixed

- **On a phone, what you type into a question or permission card stays in view** when the keyboard opens. An own answer to the
  first of several questions was pushed off the screen.
- **No empty boxes in the list of permission modes on Android**, whose fonts don't have the ⏵⏵ sign.
- **Installing on a Mac with an Intel processor.** One library no longer has a ready-made package for those Macs, so the
  installation compiled it: over ten minutes without a word, and impossible without a Rust compiler. Now it takes the newest
  version that is ready-made.
- **`--host 0.0.0.0` on a Mac no longer makes macOS ask "Allow Python to find devices on local networks?"**. The app never
  looks for devices; it only looked up the Mac's own address in a way that counts as that.
- **Error messages on a phone are a readable card below the top bar.** They were half as wide as the screen, up to six lines
  high, and covered the buttons of a permission card. Longer notices use the full width too.

## [1.8.0] - 2026-12-22

The GUI shows what Claude is doing in plain words, and the pages you see most (the conversation, the history, the start page)
were redone after using them for whole tasks on a computer and on a phone-sized screen.

### Added

- **Claude's plan** stays in view above the message box: `2 of 4`, a progress line and the part being worked on; click it for
  the whole list. The Claude Code engine doesn't offer its plan tools to current models unless asked, so until now a plan
  never appeared. They are switched on now, in the terminal too; `CLAUDE_CODE_ENABLE_TODO_TOOLS=0` switches them off. Claude
  decides when a plan is useful.
- **Syntax colors** in answers, in the changes of a step, in the **Changes** panel and in the file viewer, with the changed
  words of a line marked. They follow the theme, and copying gives the same text as before.
- **The start page knows your project**: the last three conversations and the changes that are not committed yet, each one
  click away.
- **Jumping between questions**: while you scroll through a long answer your question stays at the top; click it, use its
  arrows, or press Alt+↑ / Alt+↓.

### Changed

- **One line per step instead of a card**: `Read prices.py 24 lines`, `Edited coupons.py +2 −1`, `Ran python3 -m unittest OK`.
  When Claude goes on, the steps fold into one sentence (`Read 3 files, edited 2 files`). A click on a line shows its output
  or change, a click on a file that was read opens it, and a step that failed stays in sight.
- **A permission question stands under the step that needs it**, with the command or the change, and shrinks to one line once
  you have answered. A step you refused says `not allowed` instead of `failed`.
- **The line above the message box says what is happening** (`Running python3 -m unittest`) instead of a random word.
- **The history fits about twice as many conversations**: one line each, with the time at the end. On a touch screen the
  buttons are under **⋯**.
- The line "Connected · model …" is no longer part of the conversation; it is under the dot at the bottom right.
- On phones the bar under the message box takes one row.

## [1.7.0] - 2026-12-22

Safer updates, an update button, backups that also move you to another computer, and formulas and diagrams without internet.
Plus the fixes from a test on phones and on a Mac: Chrome on an Android emulator with its own on-screen keyboard, Safari and
Terminal on macOS, and how the page looks in Safari in the iPhone Simulator.

### Added

- **Update from the GUI.** The strip that says there is a new version has an **Update now** button, and **⋯ > Check for
  updates** looks for one. You keep working while it installs. Then the app restarts on the same address, right away or when
  Claude is done, and your open conversations and unsent text come back. A new version that doesn't start is not switched to.
- **Back up and restore** (`--backup`, `--restore FILE`, or **⋯ > Back up and restore**): settings, saved prompts, cost record
  and conversations in one file, also for another computer, between Windows, macOS and Linux. Your API key, the notification
  address and MCP servers are not in it, and keys or tokens of a known form inside conversations are taken out. Restoring
  shows what is in the file first and never deletes or replaces what is there.
- **Formulas and diagrams work without internet.** KaTeX and Mermaid are downloaded once, during the update or installation.
  The GUI's page no longer loads anything from another site.

### Changed

- **`--update` and the installers install the newest release**, not the newest `main`, and compare the file with its SHA-256
  checksum before anything is replaced. That catches a damaged or changed download; it can't protect against someone who can
  publish releases here. `CCMINI_REF=main` still installs the development version.
- A second update while one is still running says so and stops, instead of installing into the same files.
- The microphone button is hidden where the browser never allows it (`http://` with an IP address, as on a phone). The
  microphone of the phone's keyboard works everywhere.

### Fixed

- **`--host tailscale` and `--host <address>` also work on the computer itself.** The window that opened there, and the first
  address in the terminal, pointed to `127.0.0.1`, where nothing was listening. An address that isn't this computer's is now
  named as such, with the right ones, instead of "no free port".
- **New answers after the phone's screen was off.** The page kept saying "connected" on a connection that was long dead and
  showed nothing new until it was reloaded. Now it connects again within a few seconds after you come back, or after a
  change from Wi-Fi to mobile data, and you stay at the place where you were reading.
- **The message box stays above the on-screen keyboard**, with the top bar and the conversation still in view.
- **Enter on an on-screen keyboard starts a new line**, because there is no Shift+Enter there. The arrow button sends.
- **Fewer surprise keyboards**: answering a permission card, jumping to the latest message or switching conversations no longer
  opens the keyboard on a touch screen.
- **Dictating on Android** repeated words ("open open the open the file").
- **iPhone: the page no longer zooms in** when you tap the search box, a reason field or a setting.
- **A message sent while the phone has no connection** comes back to the message box after 15 seconds at most, with the reason.

### For contributors

- The page's script is about twenty numbered files in `src/gui/app/` instead of one of 2,600 lines; `python tools/lint_js.py` checks them.
- A release also has `SHA256SUMS`. Version 1.6.2 and older still update from `main`, so `main` has to stay in a state that
  could be released.
- `tests/fakegithub.py` stands in for GitHub's releases.

## [1.6.2] - 2026-12-22

Errors from the Claude API say what is wrong and what to do about it. These messages were checked against a simulated API
that answers as Anthropic's documentation describes, because a working account can't cause most of these errors.

### Fixed

- **An API error looks like an error.** It was printed as if it were Claude's answer, under a line with an internal name such
  as `unknown`. Now it is one red line, `⚠ API error: …`, with the next step after `→`. That next step was missing when
  Claude was working on its own.
- **A next step for more errors**: a problem with the payment, a key that may not use the chosen model, and a spending limit
  from the Console that is used up. For a spending limit it says which of the three it is (your organization's, the
  workspace's, or the maximum of your usage tier) and on which page it can be raised.
- **Opus 5.6 without data retention**: the message now also names the way to start with Opus 5.5 (`--model opus-5.5`) and the
  page where an admin can switch data retention on.
- **"Resets around 14:05"** when the API didn't say when a limit ends. It was shown as an exact time. The wait until a limit
  resets next month is given in days (`9d 14h`), not in hundreds of hours.
- **`/btw` and commit messages**: when the API refuses, `/btw` showed the error as its answer and the commit message was
  left empty without a word. Both now say why.
- **`-p --output-format json`**: `error` has the reason from the API.
- **`--update` and `--rollback` with a full disk** or without permission to write say so and leave the installed version as
  it was, instead of ending in a Python traceback.
- `--rollback --lang en` works; `--lang` was taken for a version.

### For contributors

- **A release is one button**: Actions > release > Run workflow, also from a phone. It checks the build, the changelog and
  the tests of that commit first, and publishes nothing when something is wrong.
- About 40 new tests, most of them for `--update`, `--rollback`, spending limits and API limits, which had few or none.

## [1.6.1] - 2026-12-22

Four problems found by using 1.6.0 on a real Windows computer, and one found by the browser tests.

### Fixed

- **Windows: `--update` works while claude-code-mini is open.** It ended with `WinError 32`, although the app and its
  libraries had been updated. Windows that are open keep the old version until you reopen them; `--update` now says so.
- **You see it when the connection drops.** The screen only showed "Thinking…" for about three minutes. Now the status line
  says what is wrong and when the next attempt is (`⚠ Can't reach the Claude API · trying again in 12s (6 of 10)`), in the
  terminal and in the GUI, and a line in the conversation says that Claude keeps trying. The same goes for an API that is
  overloaded or limits requests.
- **`--rollback` no longer claims to have gone back when nothing changed.** After `--rollback 1.5.0` and an `--update`, the
  kept version was the installed one. It now goes back to 1.5.0 in that case, and says so when there is no other version
  to go back to. `--doctor` only lists a version that `--rollback` can go back to.
- **Windows: the folder dialog is sharp** on screens scaled to 125%, 150% and more.
- **"+ New" right after a question from Claude appears** opens the new conversation next to the waiting one. In the first
  quarter of a second the click ended up in the queue instead, and cleared the conversation after your answer.

## [1.6.0] - 2026-12-22

A way back after an update, a history that shows everything, drafts that survive a reload, and a guard that knows cloud
commands.

### New

- **`--rollback` goes back to the version you had before an update**, with the exact library versions it used;
  `--rollback 1.5.0` installs one release. Updates made from 1.6.0 on keep the version they replace, and `--doctor` shows
  which one that is. To go from 1.6.0 back to 1.5.0, use `claude-code-mini --rollback 1.5.0`.
- **The guard knows cloud, cluster and database commands**: `terraform destroy`, `kubectl delete namespace`, deleting
  buckets, databases or projects with `aws`, `gcloud`, `az` and similar tools, `prisma migrate reset`,
  `redis-cli flushall`, and more.
- **Your project's own guard list**: `"guard": ["./deploy.sh prod"]` in `.claude-code-mini.json` makes Claude ask before
  those commands too. It can only add to the guard, never switch it off.
- `/new` does the same as `/clear`.

### Changed

- **The GUI's history has no end**: it loads older conversations when you scroll down, and the title search covers all of
  them (it stopped at the newest 60). `/resume` and `-r` list 200 conversations instead of 20.
- **The "/" menu is grouped**, in the terminal and the GUI, with the commands you use most on top. `/help` uses the same
  groups.
- **Shorter documentation**: the README is now one page. The details moved to the guides (English and Indonesian), which
  now also cover the guard, `/btw`, `/catchup`, `/fork`, `/autoreview`, `/wrapped` and every environment variable, and to
  [docs/DEVELOPING.md](docs/DEVELOPING.md).
- `claude-agent-sdk` stays below 0.3, so an update can't bring in a version that claude-code-mini wasn't made for.

### Fixed

- **Text you haven't sent stays** when you reload the page, close the browser or switch conversations.
- **A damaged settings file is no longer overwritten.** `prefs.json` or `config.json` that can't be read is kept under
  another name, and claude-code-mini says so when it starts. Settings are now written in one step, so a crash can't leave
  half a file.
- **A permission mode, model or effort picked while Claude is still starting** was shown but not used: the screen could say
  "ask before edits" while edits were accepted. It is now passed on, and a mode that is refused is not shown as on.
- GUI: clicking the conversation you just left opens it again; clicking through old conversations quickly doesn't open
  parallel ones or say "Claude is done"; a reload stays in the conversation you were in.

### Behind the scenes

- The tests now also use the GUI in a real browser, run every Monday against the newest libraries, and check that both
  guides list every command, option and variable. Two linters look for mistakes in the Python and JavaScript code.

## [1.5.0] - 2026-12-22

Claude asks before it looks outside your project, spending limits hold during long turns, and one failing conversation no
longer closes the GUI.

### Changed

- **Reading outside the project asks first.** Claude still reads and searches the project folder freely, but files
  anywhere else (SSH keys, saved API keys, other projects) and web pages now need your permission, in the terminal and
  the GUI; `/btw` only reads the project folder. Text in a file or on a web page could otherwise get Claude to read a secret and send it out. Answer `2`
  to allow a website from then on or a folder for the session, or use `/add-dir`. Web search, attachments and `/add-dir`
  folders work as before. **Scripts**: `-p` without a terminal refuses these reads and `WebFetch` unless a rule in
  `.claude/settings.json` allows them, for example `"WebFetch(domain:docs.python.org)"`.
- **Daily and monthly limits stop a running turn.** `/budget day` and `/budget month` were only checked between turns, so
  one long turn or `/goal` could go far past them. Now the cost is checked after every step, sub-agents included; the turn
  and background agents stop, and `-p` exits with code 1. The GUI's shared `--budget` is checked the same way.
- **Your model, permission mode and effort are remembered** for the next start, wherever you chose them (`/model`,
  `/mode`, Shift+Tab, `/effort`, the GUI menus). Plan mode, `dontAsk` and no-permission mode are never remembered,
  options on the command line win, and `-p` and `--queue` always use the defaults. New: `--effort auto`.

### Fixed

- **GUI: one conversation that fails doesn't close the others.** When its folder is gone or its Claude process keeps
  stopping, only that conversation stops; it says why, keeps your unsent message and has a **Try again** button.
- **API errors say what to do**: a rejected key, no credit, a missing permission, an unknown model and no connection each
  have their own next step, and the turn ends with "Stopped (API error)" instead of "Stopped (success)".
- Ctrl+C in the terminal closes the GUI also when every conversation is asleep, and a sleeping conversation can change its
  model, mode and effort.

## [1.4.0] - 2026-12-21

Claude Opus 5.6 and Claude Sonnet 5.6, and the fixes from a full audit of the terminal, the GUI and the texts.

### New

- **Opus 5.6 and Sonnet 5.6**: `opus` (the default) and `sonnet` now mean the 5.6 models, at the same prices as 5.5.
  Opus 5.5 and Sonnet 5.5 stay in every model list under "Previous versions". Opus 5.6 needs 30-day data retention:
  organizations with zero data retention get an error, with a hint to use `/model opus 5.5`.
- **Type a model the way you say it**: `/model opus 5.5`, `--model sonnet-5.5` and `/compare opus-5.5 sonnet` work next
  to the aliases and full ids. An older Claude Code engine no longer moves `opus` back to an older model.
- **PDF files** in the GUI viewer show and download under their own name.

### Changed

- **A guard that understands shell commands**: it reads a command the way a shell does. It now also catches
  `git -C dir reset --hard`, `git push origin +main`, `bash -c "rm -rf ~"`, `sudo -u root rm -rf /etc`, deleting the
  project folder or its `.git`, and more; and it no longer asks about text that only mentions such a command, like
  `git commit -m "fix rm -rf ~"`.
- **Long conversations are faster in the GUI**: a conversation of 400 messages opens in about a second, at the newest
  message, and scrolls smoothly. Diagrams are drawn when they come near the screen, and long answers stream without
  slowing the page down.
- A turn ends right after "Done": the context count is refreshed in the background (it could take seconds).
- `/status` is aligned and shows the model's name; `/cost` and the usage dashboard group costs by model name.
- Cache savings use each model's own cache price and subtract the cost of writing to the cache, in `/cost`, the
  dashboard, `/wrapped` and the cold-cache notice.
- In the GUI, Esc closes the Changes panel or the open sidebar first, instead of stopping Claude.

### Fixed

- **Diffs**: deleted lines that start with `--` (SQL and Lua comments) were hidden in the GUI's Changes panel and drawn
  as a file header in the terminal.
- **Menus longer than the terminal** scroll instead of drawing over themselves; a typed number highlights its choice.
- The Changes panel keeps its scroll position and open files when it refreshes, and ignores answers that arrive late.
- File names with spaces: `@` suggestions keep working after the space, and the command palette opens such files.
- The "N files changed" card stays under its own turn when your next message is already sent.
- Read aloud reads long answers to the end and can be stopped.
- Diagrams follow the theme when you switch it; copy buttons and formulas also work in plans and Markdown files.
- Line counts of edits are exact, also for "replace all". File names with square brackets (`app/[id]/page.tsx`) and
  error messages with brackets are shown whole.
- Diffs and logs that contain ` ``` ` no longer break the prompts of `/pr review`, `/pr watch` and `/autoreview`.
- `/autoreview` reports findings that begin with "LGTM, except …", and no longer holds up the next message.
- `/poke` stops when the budget is used up. Messages that wake a sleeping conversation keep their order.
- `/paralel --worktree` with no budget left doesn't leave an empty worktree behind; a reused worktree opens in the same
  subfolder; a new worktree in the GUI belongs to the project you are looking at.
- The shared GUI budget also covers conversations opened through "Switch project".
- Settings files saved by Windows Notepad (with a byte order mark) are read; a `--queue` file that isn't text gives a
  clear message. The Windows folder dialog no longer times out after a minute.
- PDF and diagram previews no longer use unlimited memory.
- Accessibility: the usage chart is one Tab stop with arrow keys, code blocks scroll with the keyboard, buttons are
  larger on touch screens, and controls in the Changes panel are announced correctly.
- The help, README and tutorials match the current menus, themes and models.

## [1.3.0] - 2026-12-21

The other nine ideas from [jcode](https://github.com/1jehuang/jcode).

### New

- **Formulas in the GUI**: `$…$`, `$$…$$`, `\(…\)` and `\[…\]` in an answer are drawn with KaTeX, loaded only when an
  answer has a formula (a pinned version, checked against its hash). Prices like "$5 and $10" stay text.
- **Mermaid diagrams in the GUI**: a ` ```mermaid ` block is drawn as a diagram in a sealed frame, with a button to
  switch to the code.
- **HTML previews in the GUI**: a ` ```html ` block gets a Preview button; the page runs in a sandboxed frame with no
  network and no access to the app or its token.
- **Markdown and PDF files in the GUI file viewer**: `.md` files open rendered (formulas and diagrams too), with a
  button for the numbered source; `.pdf` files open in the browser's PDF viewer.
- **`/fork`**: continue in a copy of the conversation; the original stays in the history.
- **`/autoreview`**: after each turn that changes files, Haiku reviews the diff in the background and reports real
  bugs, or that it found none. `/autoreview now` reviews the last turn once. Off by default.
- **`/wrapped`**: a summary of your usage from the local cost log (turns, spend, streak, busiest day, favourite hour,
  model and project, cache share), for the last week, month, year or all time; `save` writes it to a Markdown file.
- **Read aloud in the GUI**: a Listen button under each answer, and `/speak on` to read every answer.
- **E-mail notifications**: `/notify email:you@example.com`, sent through the SMTP server in `CCMINI_SMTP_URL`.
- **Idle GUI conversations sleep**: after 30 minutes with nothing to do, a conversation's Claude process stops to
  free memory and resumes the same conversation with your next message. `CCMINI_HIBERNATE_MIN` changes the minutes
  (`0` turns it off).

### Fixed

- `/btw` side questions asked before the first message no longer leave an empty conversation in the history.

## [1.2.0] - 2026-12-21

Seven ideas adopted from [jcode](https://github.com/1jehuang/jcode), another coding agent, chosen because they fit a
tool that runs on your API key with no extra dependencies.

### New

- **A guard for dangerous commands**: `rm -rf ~`, `git reset --hard`, `git push --force`, `git clean -f`,
  `curl … | sh`, `mkfs`, `DROP TABLE` and similar commands always wait for your yes on a red card, in every permission
  mode including `auto`, `dontAsk` and `--yolo`. In `-p` without a terminal they are blocked and Claude is told why.
  Turn it off with `/guard off`, `--no-guard` or `CCMINI_GUARD=off`.
- **`/poke`**: when Claude stops with todo items still open, it is asked once to continue them (at most twice per
  message; not after a question to you, during a `/goal` or background task, or when the list didn't change).
  `/poke off` turns it off.
- **`/btw <question>`**: a side question answered while Claude keeps working, by a separate process that knows the
  conversation and can only read files. It is removed from the history afterwards; its cost counts toward the session.
- **Prompt cache notice**: when a reply comes after the prompt cache expired, a line says how many tokens were read
  again at full price and roughly what that cost.
- **`/catchup`**: the other GUI conversations with their state, last answer and edited files, and the background
  tasks and `/paralel` runs that finished since you last looked.
- **Conflict notice between GUI conversations**: a conversation that read a file another conversation then changed
  shows a notice, and Claude there is told to read the file again with your next message.

### Improved

- The line under each reply also shows the tokens read (↑). `/status` shows the lines Claude's file tools added and
  removed in this conversation and its tokens with the share from the cache; the GUI shows `+N −N` in the bottom bar.

## [1.1.2] - 2026-12-20

A new logo, and an alignment pass over every icon in the browser GUI: each one was measured on the rendered page (the
painted pixels, not just the box around them) at phone, tablet and desktop widths.

### New

- **A new logo**: one solid dot between two bold angle brackets. It is the atom reduced to its core, with the orbits
  drawn as code brackets: two shapes instead of a dozen thin lines, so it stays crisp at 16px. It replaces the old
  mark in the top bar, on the start page, next to "Claude" in the conversation, on the sign-in page, in the browser
  tab, and as the app icon (white on a solid blue tile, visible on dark and light taskbars alike).

### Fixed

- **Message box**: the microphone sat 4px lower than the paperclip next to it, in a smaller button and in a different
  drawing style. Attach, dictate and send are now the same size on one line, and the box keeps the same gap above
  and below them (it was 7px above, 5px below).
- **Windows**: the Start menu and desktop shortcuts pick up a changed icon on `--update` (Windows remembers an icon
  by its file path, so the icon file is now named after its content).

### Improved

- Every icon comes from one family again: MCP servers, Open on your phone, the pin star, Find bugs and the git
  branch mark (it was the text character `⎇`, which looked different in every font) are drawn like the rest.
- The lines under the message box start and end exactly at its edges, "+ New" is as tall as the button beside it,
  conversation titles line up with "Chat history", and the close button of the cost dashboard lines up with its
  content.
- Start page: the icons of two ideas in one row sit on the same line, also when one description wraps.
- Touch screens: the theme button is as large as its neighbours, and the pills under the message box are easier to
  hit.

## [1.1.1] - 2026-12-20

A design pass over the browser GUI. Every screen was rendered in all seven themes at phone, tablet and desktop
widths, and what looked off was fixed.

### Improved

- **Tables in Claude's answers** have one rounded frame with thin lines inside, a left-aligned header, and roomier
  cells. On a phone a wide table now scrolls sideways; words used to break in the middle ("Func" + "tion").
- **Start page**: centred in the window, each idea has an icon, and the hint line no longer repeats the keys already
  shown under the message box.
- **Changes panel**: title, tabs, summary, file list and buttons share one left edge; "1 file +3 −0" stays on one
  line; on a phone the Commit and Create PR buttons fill the row.
- **More menu**: all items fit on a laptop screen (Quit was cut in half); MCP servers and Open on your phone have
  icons that match what they do.
- **Permission and question cards**: the answered card shows the chosen option once (the "→ Yes" line under it only
  appears when it adds something, such as a typed reason); the buttons of a question card have space above them;
  keyboard hints are hidden on touch screens.
- **Cost dashboard**: the chart is drawn at the width of the dialog, so its labels are readable on a phone (they
  were scaled down to about 5px), and the first and last dates stay inside the chart. The table has a quieter header.
- **Command palette**: the key hint is a small footer line. **Settings panel**: "Language / Bahasa" fits on one line.
- Quotes in answers hug their text, the Copy and Retry row lines up with the answer, the pills in the footer are as
  tall as the model button, the search box lines up with the conversation rows, the edit button of a message no
  longer overlaps the next line on a phone, and a long placeholder in the message box stays on one line.

## [1.1.0] - 2026-12-20

Eighteen new features, the result of a full audit of the app (features, design, UI/UX, behaviour, security,
accessibility), and new themes.

### New

- **Spending limits per day and month**: `/budget day 5`, `/budget month 50` (or `CCMINI_BUDGET_DAY` /
  `CCMINI_BUDGET_MONTH`). A warning at 80%; at 100% new messages are refused until the period ends or you raise the
  limit. The GUI's cost dashboard shows the limits.
- **Notifications on your phone**: `/notify` with an ntfy topic, a Telegram bot, Slack, Discord or any webhook, when
  Claude finishes a long turn, needs your answer, or a limit is reached. Only the folder name, duration and cost are
  sent.
- **Search inside conversations**: `/search <words>` (`--all` for every folder), and the GUI sidebar's search box now
  also finds matches inside messages.
- **Command palette in the GUI** (Ctrl+K / ⌘K): actions, commands, conversations, prompts, project actions, themes,
  files, issues and projects in one search box.
- **`/issue`**: list open issues, or `/issue 12` to create a branch and hand the issue to Claude; `/pr` then adds
  `Closes #12`.
- **Accept or discard changes per file and per hunk** in the GUI's Changes panel; **Commit** commits only the ticked
  files.
- **Switch project and pin conversations** in the GUI: a new conversation in another folder without restarting, and
  a star to keep a conversation at the top of the sidebar.
- **Saved prompts**: `/prompts`, `/prompts save <name>: <text>`, and `"prompts"` in `.claude-code-mini.json`; shown
  on the GUI's start page and in the palette.
- **QR code for the phone**: with `--gui --host`, the address is printed as a QR code in the terminal and shown under
  **⋯ → Open on your phone**.
- **Prompt-cache numbers**: `/cost` and the dashboard show how much input was read from the cache and roughly what
  that saved.
- **`/export name.html`**: the conversation as one self-contained web page.
- **Task queue**: `/queue add`, `/queue load <file>`, `/queue run` (optionally one worktree per task), and
  `claude-code-mini --queue tasks.txt` without a session.
- **Pull request review**: `/pr review [number]`, and `/pr review post` to post it as a comment after you approve
  the text.
- **MCP servers from the app**: `/mcp add`, `remove`, `on`, `off`, `reconnect`, and an MCP panel in the GUI.
- **File viewer in the GUI**: click a file name in an answer (or the eye in the Changes panel) to read the file with
  line numbers; click a line number to reference it.
- **Voice input in the GUI**: a microphone button that dictates into the message box, using the browser's speech
  recognition.
- **`/compare <model> <model> <task>`**: the same task with two models, each in its own worktree; `/compare diff`
  and `/compare pick` to look at and keep a result.
- **GitLab**: `/pr`, `/pr watch`, `/pr review` and `/issue` work with `glab` and merge requests when the remote is a
  GitLab one (`CCMINI_FORGE` to force it). Tested against a stand-in for `glab`, not a real GitLab server.

### Changed

- `runOnWorktreeCreate` commands are shown and confirmed before they run in a new worktree (run and remember for
  this repository, run once, or don't run); without anyone to ask they are not run. `CCMINI_TRUST_SETUP=1` restores
  the old behaviour.
- `usage.jsonl` is trimmed automatically when it passes 2 MB.
- Diff line numbers in the GUI can be reached and used from the keyboard (Tab, ↑/↓, Enter).
- The GUI allows the microphone for its own page only (`Permissions-Policy: microphone=(self)`), for voice input.

### Themes

- The GUI's theme button now opens a **theme menu** with seven themes instead of cycling through three: **Neon
  space** (the default), **Midnight** (flat near-black, no glow or motion), **Synthwave** (purple with pink neon),
  **Aurora** (dark teal with green neon), **High contrast** (black, white and yellow, thicker focus ring), **Light**
  and **Paper** (warm cream). **Match the system** follows the computer's light or dark setting with the light and
  dark theme picked last. Every theme keeps text contrast at 4.5:1 or better, and the choice is applied before the
  page paints (no flash).

### Fixed

- A file edited right after a commit, to the same size and within the same second, was missing from the change
  summary and `/diff`.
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

[1.1.0]: https://github.com/imransetiadi/claude-code-mini/releases/tag/v1.1.0
[1.0.0]: https://github.com/imransetiadi/claude-code-mini/releases/tag/v1.0.0
