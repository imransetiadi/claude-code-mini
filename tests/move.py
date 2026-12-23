"""Moving to another computer, with real backups: `make` runs the app on this computer and saves its backup, `restore`
puts backups (also ones made on another system) back on this one and goes on with the conversations.

    python tests/move.py make windows.zip
    python tests/move.py restore tests/backups/*.zip        # what tests/gui.py does with the ones in the repository
Same needs and CCMINI_OUT as tests/e2e.py; the real Claude Code engine, a simulated API, nothing outside CCMINI_OUT is touched.
"""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import e2e  # noqa: E402
from e2e import APP, OUT, WIN, check, env, start_fake  # noqa: E402
from gui import Gui  # noqa: E402

HOME = "USERPROFILE" if WIN else "HOME"
NAME = "My App é"  # a space and a letter that isn't ASCII


def run(home, *args, say="", lang="en"):
    r = subprocess.run([*APP, *map(str, args)], env=env(CCMINI_LANG=lang, XDG_DATA_HOME=None, XDG_CONFIG_HOME=None, **{HOME: str(home)}), input=say.encode(),
                       capture_output=True, timeout=180, cwd=str(home))
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)


def project(folder):
    (folder / "sub").mkdir(parents=True)
    (folder / "app.py").write_text("print('one')\n", encoding="utf-8")
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "first")


def make(out):
    home, work = OUT / "old" / "home", OUT / "old" / "work"
    shutil.rmtree(OUT / "old", ignore_errors=True)
    home.mkdir(parents=True)
    main, one, two = home / "Documents" / NAME, work / "client one" / "app", work / "client two" / "app"
    for p in (main, one, two):
        project(p)

    def ask(folder, prompt, *args):
        code, text = run(home, folder, "--model", "haiku", "--yolo", *args, "-p", prompt)
        check(f"MV0 {prompt[:50]}", code == 0, text[-900:])

    ask(main, "[[edit:app.py|one|two]]")
    ask(main, "[[sh:cd sub && pwd]]", "--continue")
    ask(main, "[[say:moved-answer]]", "--continue")
    ask(one, "[[say:answer-for-client-one]]")
    ask(two, "[[say:answer-for-client-two]]")
    ask(main, "[[say:answer-in-worktree]]", "--worktree", "feature")
    prefs = next(home.rglob("prefs.json"), None) or home / ".config" / "claude-code-mini" / "prefs.json"
    prefs.parent.mkdir(parents=True, exist_ok=True)
    now = json.loads(prefs.read_text(encoding="utf-8")) if prefs.exists() else {}
    prefs.write_text(json.dumps({**now, "vim": True, "statusline": "powershell -c date" if WIN else "date +%H:%M",
                                 "prompts": {"Review": "Check my code.\r\nThen fix it: é"}}), encoding="utf-8")
    code, text = run(home, "--backup", out)
    print(text)
    check("MV1 the backup is there", code == 0 and Path(out).is_file(), text[-900:])
    with zipfile.ZipFile(out) as z:
        print(z.read("manifest.json").decode())


if __name__ == "__main__":
    fake = start_fake()
    try:
        if sys.argv[1] == "make":
            make(Path(sys.argv[2]).resolve())
    finally:
        fake.kill()
    print("\nFAILS:", e2e.fails or "none")
    sys.exit(1 if e2e.fails else 0)
