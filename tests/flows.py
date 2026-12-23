"""Offline tests of whole flows, each from the first question to its result: --set-key, --doctor, /pr (with /commit) and
the conversation loop, session(). unit.py checks single functions; here the questions are answered as a user would, and
the result is looked up where it ends up: the key file, the bug report's zip, a real git remote, the exit code.

    ~/.local/share/claude-code-mini/venv/bin/python tests/flows.py
(Windows: %USERPROFILE%\\.local\\share\\claude-code-mini\\venv\\Scripts\\python.exe tests\\flows.py)

Nothing real is touched: the home folder is a new temporary one, the Windows registry is a dict, git reads no settings of
the user, Anthropic is a small server on this computer, and gh and the Claude engine are stand-ins."""
import argparse
import asyncio
import contextlib
import getpass
import http.server
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import zipfile
from pathlib import Path

for _s in (sys.stdout, sys.stderr):  # a Windows runner writes cp1252, which has no ✓
    _s.reconfigure(encoding="utf-8", errors="replace")

# ---------------------------------------------------------------- a computer of its own, before the app is loaded
TMP = Path(tempfile.mkdtemp(prefix="ccmini-flows-")).resolve()
HOME = TMP / "home"
HOME.mkdir()
for _name in [n for n in os.environ if n.startswith(("ANTHROPIC_", "CCMINI_", "CLAUDE_CODE_", "XDG_", "GIT_"))]:
    if _name != "CCMINI_SCRIPT":
        del os.environ[_name]
os.environ.pop("ZDOTDIR", None)
os.environ.update(HOME=str(HOME), USERPROFILE=str(HOME), CCMINI_LANG="en", SHELL="/bin/bash", GIT_CONFIG_NOSYSTEM="1",
                  GIT_CONFIG_GLOBAL=str(TMP / "gitconfig"), CCMINI_NO_CAFFEINATE="1")
(TMP / "gitconfig").write_text("[user]\n\tname = Test\n\temail = test@example.invalid\n[init]\n\tdefaultBranch = main\n"
                               "[core]\n\tautocrlf = false\n", encoding="utf-8")
sys.argv = ["claude-code-mini"]
APP = Path(os.environ.get("CCMINI_SCRIPT") or Path(__file__).resolve().parents[1] / "claude-code-mini.py")
_spec = importlib.util.spec_from_file_location("ccm", APP)
ng = importlib.util.module_from_spec(_spec)
sys.modules["ccm"] = ng
_spec.loader.exec_module(ng)
import claude_agent_sdk  # noqa: E402  (the app's own libraries)
from claude_agent_sdk._internal.message_parser import parse_message  # noqa: E402

assert HOME in ng.CONFIG_DIR.parents and HOME in ng.DATA_DIR.parents, "the tests would write into the real home folder"
_registry: dict[str, str] = {}  # Windows keeps the key in the user's environment variables
ng.win_user_env = lambda name: _registry.get(name, "") if ng.WINDOWS else ""
ng.win_set_user_env = _registry.__setitem__
fails: list[str] = []


def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)
    if not cond:
        fails.append(name)


@contextlib.contextmanager
def patched(target, **values):
    """Other values for these names of a module or class, for the length of a `with`."""
    missing = object()
    old = {k: getattr(target, k, missing) for k in values}
    for k, v in values.items():
        setattr(target, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            delattr(target, k) if v is missing else setattr(target, k, v)


@contextlib.contextmanager
def environ(**values):
    old = {k: os.environ.get(k) for k in values}
    for k, v in values.items():
        os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


# ---------------------------------------------------------------- Anthropic, for GET /v1/models
class _Anthropic(http.server.BaseHTTPRequestHandler):
    seen: list[str] = []  # the keys that were asked about

    def do_GET(self):
        key = self.headers.get("x-api-key") or ""
        _Anthropic.seen.append(key)
        status = next((code for word, code in (("wrong", 401), ("forbidden", 403), ("overloaded", 529)) if word in key), 200)
        self.send_response(status if self.path == "/v1/models" and self.headers.get("anthropic-version") else 404)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


_server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Anthropic)
threading.Thread(target=_server.serve_forever, daemon=True).start()
ONLINE = f"http://127.0.0.1:{_server.server_port}"
with socket.socket() as _sock:
    _sock.bind(("127.0.0.1", 0))
    OFFLINE = f"http://127.0.0.1:{_sock.getsockname()[1]}"  # nobody listens there any more
os.environ["ANTHROPIC_BASE_URL"] = ONLINE

OLD, NEW, OWN = "sk-ant-fake-old-0123456789aaaa", "sk-ant-fake-new-0123456789bbbb", "sk-ant-fake-own-0123456789cccc"
WRONG, FORBIDDEN, OVERLOADED = "sk-ant-fake-wrong-01234567dddd", "sk-ant-fake-forbidden-0123eeee", "sk-ant-fake-overloaded-012ffff"


def no_keys():
    shutil.rmtree(ng.CONFIG_DIR, ignore_errors=True)
    _registry.clear()
    _Anthropic.seen.clear()


# ================================================================ --set-key
def set_key(*typed, saved="", env=None, terminal=True, answer="", base=ONLINE):
    """Runs --set-key; `typed` is what is pasted at each question for the key, `answer` goes to the question about the
    startup file. Returns the exit code, what was printed and the questions."""
    no_keys()
    if saved:
        ng.store_key(saved)
    pasted, asked = iter(typed), []

    def paste(prompt=""):
        asked.append(prompt)
        item = next(pasted)
        if isinstance(item, BaseException):
            raise item
        return item

    def reply(prompt=""):
        asked.append(prompt)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    piped = b"" if terminal else b"".join(x if isinstance(x, bytes) else x.encode() for x in typed)
    out, stdin = io.StringIO(), io.TextIOWrapper(io.BytesIO(piped))
    with (environ(ANTHROPIC_API_KEY=env, ANTHROPIC_BASE_URL=base), patched(getpass, getpass=paste), patched(sys, stdin=stdin),
          patched(ng, is_terminal=lambda s: terminal and s is stdin, input=reply), contextlib.redirect_stdout(out)):
        try:
            ng.set_key()
            code = "didn't exit"
        except SystemExit as e:
            code = e.code
    shown = out.getvalue()
    leaked = [k for k in {*typed, saved, env} if isinstance(k, str) and k.startswith("sk-ant-") and k.strip() in shown]
    check("  no key is shown in full", not leaked, f"{leaked} {shown}")
    return code, shown, asked


def startup_file(name, text):
    path = HOME / name
    path.write_text(text, encoding="utf-8")
    return path


code, out, _ = set_key(NEW)
check("K1 first key: checked with Anthropic, saved, and only this user can read it",
      code == 0 and ng.saved_key() == NEW and _Anthropic.seen == [NEW] and "No API key saved yet" in out and "Key accepted by Anthropic" in out
      and "New API key saved: sk-ant-…bbbb" in out and (ng.WINDOWS or (ng.KEY_FILE.stat().st_mode & 0o777) == 0o600), f"{code} {out}")
code, out, _ = set_key("hello", WRONG, NEW, saved=OLD)
check("K2 a typo and a key that Anthropic refuses: asks again, and the third one replaces the old key",
      code == 0 and ng.saved_key() == NEW and _Anthropic.seen == [WRONG, NEW] and "must start with sk-ant-" in out and "rejected by Anthropic (401)" in out
      and "Delete the old key (sk-ant-…aaaa)" in out, f"{code} {out}")
code, out, asked = set_key(WRONG, FORBIDDEN, WRONG, NEW, saved=OLD)
check("K3 three refused keys: gives up, the old key stays", code == 1 and ng.saved_key() == OLD and len(asked) == 3 and "keeping the old key" in out
      and not ng.rotated_hashes(), f"{code} {out}")
for how, item in (("an empty Enter", ""), ("Ctrl+C", KeyboardInterrupt()), ("Ctrl+D", EOFError())):
    code, out, _ = set_key(item, saved=OLD)
    check(f"K4 {how} cancels: the old key stays", code == 1 and ng.saved_key() == OLD and "Cancelled" in out and not _Anthropic.seen, f"{code} {out}")
code, out, _ = set_key(OLD, saved=OLD)
check("K5 the key that is already saved: says so and doesn't count it as an old key",
      code == 0 and "already saved" in out and ng.saved_key() == OLD and not ng.rotated_hashes(), f"{code} {out}")
code, out, _ = set_key(NEW, saved=OLD, base=OFFLINE)
check("K6 without internet the key is saved, and it says that it couldn't be checked", code == 0 and ng.saved_key() == NEW
      and "Couldn't verify the key" in out and "accepted" not in out, f"{code} {out}")
code, out, _ = set_key(OVERLOADED, saved=OLD)
check("K7 Anthropic is overloaded (529): that says nothing about the key, so it is saved", code == 0 and ng.saved_key() == OVERLOADED
      and "code 529" in out, f"{code} {out}")
code, out, _ = set_key(f"  {NEW[:12]}\n{NEW[12:]} \r\n", saved=OLD)
check("K8 a key pasted with line breaks and spaces in it is put together again", code == 0 and ng.saved_key() == NEW, f"{code} {out}")
code, out, _ = set_key(NEW + "\nsecond line\n", saved=OLD, terminal=False)
check("K9 --set-key < file: the first line is the key", code == 0 and ng.saved_key() == NEW, f"{code} {out}")
for how, encoding in (("Notepad (with a byte order mark)", "utf-8-sig"), ("echo … > file in PowerShell (UTF-16)", "utf-16")):
    code, out, _ = set_key((NEW + "\r\n").encode(encoding), saved=OLD, terminal=False)
    check(f"K10 --set-key < file from {how}", code == 0 and ng.saved_key() == NEW and "bbbb" in out, f"{code} {out}")


def next_start(env):
    """The key that claude-code-mini uses in a terminal which has `env` in its environment."""
    with environ(ANTHROPIC_API_KEY=env):
        ng.resolve_api_key()
        return os.environ.get("ANTHROPIC_API_KEY")


set_key(NEW, saved=OLD, env=OLD)
check("K11 a terminal that was open before still has the old key: the new one is used there", next_start(OLD) == NEW and next_start(None) == NEW)
check("K12 a key that a project sets for itself is still used there", next_start(OWN) == OWN)
set_key(NEW, saved=OLD, env=OWN)
check("K13 --set-key in such a terminal doesn't turn the project's own key into an old key", next_start(OWN) == OWN and next_start(OLD) == NEW)
set_key(NEW, env=OLD)
check("K14 only an exported key and none saved: the exported one is what gets replaced", next_start(OLD) == NEW)

if not ng.WINDOWS:  # Windows has no startup file with an export line
    rc_text = f'alias ll="ls -l"\nexport ANTHROPIC_API_KEY="{OLD}"  # work\nexport EDITOR=vi\n'

    def new_terminal(rc):
        r = subprocess.run(["bash", "--norc", "-c", f'. "{rc}"; printf %s "$ANTHROPIC_API_KEY|$EDITOR"'], capture_output=True, text=True,
                           env={"HOME": str(HOME), "PATH": os.environ["PATH"]}, timeout=30)
        return r.stdout

    rc = startup_file(".bashrc", rc_text)
    code, out, asked = set_key(NEW, env=OLD, answer="")
    check("K15 the old key is exported in ~/.bashrc: names the line, and after Enter a new terminal has the new key",
          code == 0 and "~/.bashrc:2" in out and new_terminal(rc) == f"{NEW}|vi" and OLD not in rc.read_text(encoding="utf-8")
          and rc.read_text(encoding="utf-8").startswith('alias ll="ls -l"\n'), f"{code} {out} {new_terminal(rc)}")
    for how, answer in (("n", "n"), ("Ctrl+C", KeyboardInterrupt())):
        rc = startup_file(".bashrc", rc_text)
        code, out, _ = set_key(NEW, env=OLD, answer=answer)
        check(f"K16 {how} at that question: the file stays as it is, the key is saved all the same, and it shows the line to use",
              code == 0 and rc.read_text(encoding="utf-8") == rc_text and ng.saved_key() == NEW and ng.LOAD_KEY_LINE in out, f"{code} {out}")
    code, out, asked = set_key(NEW + "\n", env=OLD, terminal=False)
    check("K17 without a terminal the startup file is never changed", code == 0 and rc.read_text(encoding="utf-8") == rc_text and not asked
          and "~/.bashrc:2" in out, f"{code} {out}")
    rc.unlink()
    dotfiles = TMP / "dotfiles-zshrc"
    dotfiles.write_text(rc_text, encoding="utf-8")
    dotfiles.chmod(0o640)
    link = HOME / ".zshrc"
    link.symlink_to(dotfiles)
    code, out, _ = set_key(NEW, env=OLD, answer="y")
    check("K18 a startup file that is a link into a dotfiles folder stays a link, with the same permissions",
          code == 0 and link.is_symlink() and new_terminal(dotfiles) == f"{NEW}|vi" and (dotfiles.stat().st_mode & 0o777) == 0o640, f"{code} {out}")
    link.unlink()
    rc = startup_file(".bashrc", "export ANTHROPIC_API_KEY=$(op read op://work/key)\n")
    code, out, asked = set_key(NEW)
    check("K19 a key that comes from a password manager isn't touched or mentioned", code == 0 and "op read" in rc.read_text(encoding="utf-8")
          and "exported manually" not in out and len(asked) == 1, f"{code} {out}")
    rc.unlink()


def disk_full(*a):
    raise OSError(28, "No space left on device")


with patched(ng, store_key=disk_full):  # `saved` has to stay empty: it is put there with store_key too
    code, out, _ = set_key(NEW)
check("K20 the key can't be written: exit 1 with the reason, and no 'saved'", code == 1 and "No space left" in out and "New API key saved" not in out, f"{code} {out}")
no_keys()


# ================================================================ --doctor
FACTS = {"script": "abc1234", "sdk": "0.2.1", "rich": "14.0", "prompt_toolkit": "3.0", "engine": "2.1.0"}
RELEASED = {"version": ng.VERSION, "sha256": ng.app_sha256(APP.read_bytes())}
launcher = ng.LAUNCHER
launcher.parent.mkdir(parents=True, exist_ok=True)
icon = HOME / "icon"
_which = shutil.which


def doctor(*argv, key=NEW, env=None, facts=None, release=RELEASED, lacking=(), on_path=True, programs=("git",), base=ONLINE, cwd=TMP, **more):
    """Runs --doctor on a computer where everything is in order, except for what the arguments say."""
    _Anthropic.seen.clear()
    out, asked = io.StringIO(), []

    def newest(**kw):
        asked.append(kw)
        if isinstance(release, BaseException):
            raise release
        return release

    path = os.pathsep.join([str(ng.BIN_DIR)] * on_path + [str(TMP)])
    here = os.getcwd()
    os.chdir(cwd)
    try:
        with (environ(ANTHROPIC_API_KEY=env, ANTHROPIC_BASE_URL=base, PATH=path, **more), contextlib.redirect_stdout(out),
              patched(sys, argv=["claude-code-mini", "--doctor", *argv]),
              patched(ng, install_facts=lambda: {**FACTS, **(facts or {})}, release_info=newest, missing_libs=lambda: list(lacking),
                      desktop_app_paths=lambda: [icon], saved_key=lambda: key),
              patched(ng.shutil, which=lambda name, *a, **k: f"/bin/{name}" if name in programs else None)):
            try:
                ng.doctor()
                code = "didn't exit"
            except SystemExit as e:
                code = e.code
    finally:
        os.chdir(here)
    text = out.getvalue()
    check("  no key is shown in full", not any(k and k in text for k in (key, env)), text)
    return code, text, asked


def row(text, label):
    """The line with that label and the advice under it."""
    lines = text.splitlines()
    at = next((i for i, line in enumerate(lines) if line[2:].startswith(label)), None)
    if at is None:
        return ""
    return lines[at] + (" " + lines[at + 1].strip() if at + 1 < len(lines) and "→" in lines[at + 1] else "")


code, out, _ = doctor()
check("D1 without a launcher: a problem with the command that fixes it, exit 1", code == 1 and row(out, "Command").startswith("✗")
      and "--setup" in row(out, "Command") and "1 problem to fix." in out, out)
launcher.write_text("#!/bin/sh\necho started\n", encoding="utf-8")
launcher.chmod(0o755)
code, out, _ = doctor()
check("D2 everything in order: 'All good.', exit 0, and no other sign than ✓", code == 0 and "All good." in out and "!" not in out and "✗" not in out
      and "the newest release" in row(out, "Version") and "accepted by Anthropic" in row(out, "API key") and _Anthropic.seen == [NEW], out)
code, out, _ = doctor(key=WRONG)
check("D3 Anthropic refuses the key: a problem, with where to make a new one and how to save it", code == 1 and row(out, "API key").startswith("✗")
      and "rejected by Anthropic (401)" in out and ng.CONSOLE_KEYS_URL in row(out, "API key") and "--set-key" in row(out, "API key"), out)
code, out, _ = doctor(key="")
check("D4 no key: a problem with --set-key; nothing is sent to Anthropic", code == 1 and "not set" in row(out, "API key") and "--set-key" in row(out, "API key")
      and not _Anthropic.seen, out)
code, out, _ = doctor(base=OFFLINE)
check("D5 no internet: a warning that doesn't blame the key, exit 0", code == 0 and row(out, "API key").startswith("!") and "unreachable" in out
      and "rejected" not in out and "Usable, with 1 warning." in out, out)
ng.remember_rotated(OLD)
code, out, _ = doctor(env=OLD)
check("D6 a terminal with the old key: the saved key is checked, because that one is used", code == 0 and _Anthropic.seen == [NEW]
      and "sk-ant-…bbbb (saved)" in out, out)
code, out, _ = doctor(env=OWN)
check("D7 a terminal with a key of its own: that one is checked", code == 0 and _Anthropic.seen == [OWN] and "from this terminal's environment" in out, out)
code, out, _ = doctor(release={"version": "99.0.0", "sha256": "0" * 64})
check("D8 a newer release: --update", code == 0 and "version 99.0.0 is out" in row(out, "Version") and "--update" in row(out, "Version"), out)
code, out, _ = doctor(release={"version": ng.VERSION, "sha256": "0" * 64})
check("D9 the same version but another file than the released one", "not the same file as release" in row(out, "Version") and "--update" in row(out, "Version"), out)
code, out, _ = doctor(release={"version": "0.9.0", "sha256": "0" * 64})
check("D10 newer than the newest release: nothing to fix", code == 0 and "newer than the newest release (0.9.0)" in out and "All good." in out, out)
code, out, _ = doctor(release=OSError("offline"))
check("D11 GitHub can't be reached: says so, no warning", code == 0 and "couldn't compare with GitHub" in out and "All good." in out, out)
code, out, asked = doctor(CCMINI_NO_UPDATE_CHECK="1")
check("D12 CCMINI_NO_UPDATE_CHECK: GitHub isn't asked", code == 0 and not asked, out)
code, out, _ = doctor(facts={"sdk": "", "engine": ""})
check("D13 a library and the engine are missing: two problems, each with what to run", code == 1 and "--setup" in row(out, "Libraries")
      and "--setup" in row(out, "Engine") and "2 problems to fix." in out, out)
code, out, _ = doctor(facts={"engine": ""}, programs=("git", "claude"))
check("D14 no bundled engine, but claude is installed", code == 0 and "Claude Code from PATH" in row(out, "Engine"), out)
code, out, _ = doctor(programs=(), lacking=["katex"])
check("D15 no git and no formulas yet: usable, with two warnings", code == 0 and row(out, "Git").startswith("!") and "--setup" in row(out, "Formulas")
      and "Usable, with 2 warnings." in out, out)
code, out, _ = doctor(on_path=False)
check("D16 the command isn't on PATH: a warning with a command", code == 0 and "isn't on PATH" in row(out, "Command") and ng.path_hint() in out, out)
if not ng.WINDOWS and _which("bash"):
    r = subprocess.run(["bash", "--norc", "-c", ng.path_hint() + "; claude-code-mini"], capture_output=True, text=True, timeout=30,
                       env={"HOME": str(HOME), "PATH": "/usr/bin:/bin"})
    check("D17 that command really works: afterwards claude-code-mini is found", r.stdout == "started\n", r.stdout + r.stderr)
    (HOME / Path(ng.shell_rc()).name).unlink()
prefs = ng.CONFIG_DIR / "prefs.json"
prefs.write_text('{"vim": true', encoding="utf-8")
code, out, _ = doctor()
check("D18 damaged settings: a warning that names the file; the file is only read", code == 0 and "prefs.json" in row(out, "Settings") and "fix the JSON" in out
      and prefs.read_text(encoding="utf-8") == '{"vim": true', out)
ng.set_aside(prefs)
code, out, _ = doctor()
check("D19 settings that were set aside before: a warning that names the kept file", code == 0 and "prefs.damaged-" in row(out, "Settings"), out)
for path in ng.CONFIG_DIR.glob("*.damaged-*"):
    path.unlink()

# --- the zip for a bug report
ng.LOG_DIR.mkdir(parents=True, exist_ok=True)
ng.LOG_FILE.write_text(f"start {HOME / 'project'} {NEW}\n", encoding="utf-8")


def bundle(home=HOME):
    """--doctor --bundle -> what is in the zip, by name."""
    folder = Path(tempfile.mkdtemp(dir=TMP))
    code, out, _ = doctor("--bundle", cwd=folder)
    zips = list(folder.glob("*.zip"))
    check("  one zip in the current folder, and its name is printed", len(zips) == 1 and zips[0].name in out and code == 0, f"{zips} {out}")
    with zipfile.ZipFile(zips[0]) as z:
        return {n: z.read(n).decode("utf-8") for n in z.namelist()}


ng.save_pref("recent_projects", [str(HOME / "project")])
ng.save_pref("notify_url", "https://ntfy.sh/my-secret-topic")
parts = bundle()
everything = "\n".join(parts.values())
check("D20 --bundle: the report, the log and the settings, without key, home folder and notification address",
      set(parts) == {"doctor.txt", "logs/claude-code-mini.log", "prefs.json"} and "All good." in parts["doctor.txt"] and "project" in parts["prefs.json"]
      and not any(x in everything for x in (NEW, str(HOME), "my-secret-topic")), everything)
windows_home = "C:\\Users\\Budi Santoso"
fake_home = type("Path", (type(Path()),), {"home": classmethod(lambda cls: windows_home)})
prefs.write_text(json.dumps({"recent_projects": [windows_home + "\\project"], "notify_url": 'https://x/"quoted"/my-secret-topic'}), encoding="utf-8")
ng.LOG_FILE.write_text(f"start {windows_home}\\project\nerror {windows_home + chr(92) + 'project'!r}\nopened C:/Users/Budi Santoso/project\n", encoding="utf-8")
folder = Path(tempfile.mkdtemp(dir=TMP))
here = os.getcwd()
os.chdir(folder)
with patched(ng, Path=fake_home):
    zipped = ng.write_doctor_bundle("report")
os.chdir(here)
with zipfile.ZipFile(zipped) as z:
    everything = "\n".join(z.read(n).decode("utf-8") for n in z.namelist())
check("D21 --bundle on Windows: the user's name is gone from the settings and the log too, however the path is written",
      "Budi" not in everything and "my-secret-topic" not in everything and everything.count("project") >= 4, everything)
prefs.unlink()
if not ng.WINDOWS and os.geteuid() != 0:  # root may write everywhere
    locked = TMP / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    code, out, _ = doctor("--bundle", cwd=locked)
    check("D22 --bundle in a folder without write permission: says so", "Couldn't write the bundle" in out, out)
no_keys()


print("\nFAILS:", fails or "none", flush=True)
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if fails else 0)
