"""Browser tests: the real page in Chromium, with the real Claude Code engine and the fake API (no API key, no cost).

    python tests/browser.py      (after `claude-code-mini.py --setup`; needs Node.js with the "playwright" package)

This script starts the app and prepares a project with many old conversations; the clicks and checks are in
browser.js. Same environment variables as tests/e2e.py (CCMINI_APP, CCMINI_OUT); NODE_PATH says where Node finds
Playwright when it isn't installed in this folder."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import e2e  # noqa: E402
from e2e import APP_HOME, OUT, REPO, check, make_repo, start_fake  # noqa: E402
from gui import Gui  # noqa: E402

CODE = "def total(prices):\n    result = sum(prices)  # no tax yet\n    return result\n"  # total.py, which the plan below changes
OLD = 70  # more than the history shows at once (60)


def old_conversations() -> list[tuple[str, str]]:
    """OLD conversations of REPO as Claude Code saves them, one hour apart: [(id, title)], newest first."""
    folder = APP_HOME / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(REPO.resolve()))
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(OLD):
        sid, title, when = str(uuid.uuid4()), f"Old conversation number {i + 1:02d}", time.time() - 3600 * (i + 30)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(when))
        base = {"isSidechain": False, "userType": "external", "cwd": str(REPO.resolve()), "sessionId": sid, "version": "2.0.0"}
        ask, answer = str(uuid.uuid4()), str(uuid.uuid4())
        rows = [{**base, "parentUuid": None, "type": "user", "uuid": ask, "timestamp": stamp,
                 "message": {"role": "user", "content": title}},
                {**base, "parentUuid": ask, "type": "assistant", "uuid": answer, "timestamp": stamp,
                 "message": {"id": f"msg_{i}", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
                             "content": [{"type": "text", "text": f"Answer {i + 1}"}], "stop_reason": "end_turn",
                             "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}}]
        file = folder / f"{sid}.jsonl"
        file.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        os.utime(file, (when, when))
        out.append((sid, title))
    return out


def plan_script() -> list[dict]:
    """What the fake Claude does for "Work through the plan": a plan of two items, thinking, reading, an edit, a command."""
    path = str(REPO / "total.py")
    plan = [{"tool": "TaskCreate", "input": {"subject": s, "description": s, "activeForm": a}}
            for s, a in (("Read the code", "Reading the code"), ("Add the tax", "Adding the tax"))]
    step = lambda n, status: {"tool": "TaskUpdate", "input": {"taskId": str(n), "status": status}}  # noqa: E731
    return [{"match": "Work through the plan", "steps": [
        *plan, step(1, "in_progress"),
        {"tool": "Read", "input": {"file_path": path}, "think": "First the code, then the tax."},
        step(1, "completed"), step(2, "in_progress"),
        {"tool": "Edit", "input": {"file_path": path, "old_string": "    result = sum(prices)  # no tax yet\n",
                                   "new_string": "    result = sum(prices) * 1.11\n"}},
        {"tool": "Bash", "input": {"command": "ls no-such-folder", "description": "Look for the folder"}, "say": "Now the folder."},
        step(2, "completed"),
        {"text": "The tax is in:\n\n```python\ndef total(prices):  # with tax\n    return sum(prices) * 1.11\n```"},
    ]}]


def other_backup() -> Path:
    """A backup from another (Windows) computer, with settings that make Claude ask less and with odd names in it."""
    sid, ask = str(uuid.uuid4()), str(uuid.uuid4())
    line = {"parentUuid": None, "type": "user", "uuid": ask, "sessionId": sid, "cwd": "C:\\Users\\Dana\\shop", "message": {"role": "user", "content": "From the other computer"}}
    out = OUT / "other.zip"
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": 1, "app": "1.7.0", "created": 1_760_000_000, "home": "C:\\Users\\Dana", "system": "win32",
                                                "projects": [{"id": "p1", "path": "C:\\Users\\Dana\\shop", "sessions": [{"id": sid, "mtime": 1_760_000_000}]}]}))
        z.writestr("settings.json", json.dumps({"settings": {"guard": False, "vim": True, "statusline": "echo <b>x</b>"}, "prompts": {"<img src=x>": "Look at this"}}))
        z.writestr(f"conversations/p1/{sid}.jsonl", json.dumps(line) + "\n")
    return out


def main() -> None:
    make_repo()
    (REPO / "total.py").write_text(CODE, encoding="utf-8")
    script = OUT / "browser-script.json"
    script.write_text(json.dumps(plan_script()), encoding="utf-8")
    os.environ["FAKEAPI_SCRIPT"] = str(script)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "add", "-A"], cwd=REPO, capture_output=True)
    subprocess.run([*git, "commit", "-qm", "start"], cwd=REPO, capture_output=True)
    old = old_conversations()
    lib = Path.home() / ".local" / "share" / "claude-code-mini" / "lib"  # what --setup downloaded: this test needs no internet
    if lib.is_dir():
        shutil.copytree(lib, APP_HOME / ".local" / "share" / "claude-code-mini" / "lib", dirs_exist_ok=True)
    fake, g = start_fake(), None
    try:
        g = Gui(CCMINI_LANG="en", CCMINI_NO_UPDATE_CHECK="1")
        g.api("mode", {"mode": "default"})  # every change asks first
        g.api("pin", {"id": old[-2][0], "on": True})
        facts = {"old": OLD, "pinnedTitle": old[-2][1], "oldestTitle": old[-1][1], "file": str(REPO / "halo.py"),
                 "backup": str(other_backup()), "home": str(APP_HOME)}
        r = subprocess.run(["node", str(HERE / "browser.js"), f"http://127.0.0.1:{g.port}/?t={g.token}", str(OUT), json.dumps(facts)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        text = r.stdout.decode("utf-8", "replace")
        print(text, end="", flush=True)
        e2e.results += [line for line in text.splitlines() if line.startswith(("ok ", "FAIL "))]
        e2e.fails += [line[5:] for line in text.splitlines() if line.startswith("FAIL ")]
        check("B22 the browser script ran to its end", r.returncode == 0 or "FAIL " in text, text[-600:])
        prefs = json.loads((APP_HOME / ".config" / "claude-code-mini" / "prefs.json").read_text(encoding="utf-8"))
        made = zipfile.ZipFile(OUT / "from-browser.zip")
        check("B24 the backup from the page has every conversation, and the restored settings are only the ones that were ticked",
              len([n for n in made.namelist() if n.startswith("conversations/")]) > OLD and b"sk-ant-" not in b"".join(map(made.read, made.namelist()))
              and prefs.get("vim") is True and prefs.get("guard") is False and "statusline" not in prefs
              and prefs.get("prompts") == {"<img src=x>": "Look at this"}, json.dumps(prefs)[:600])
        check("B25 the other computer's conversation is under the folder that was typed in",
              len(list((APP_HOME / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str((APP_HOME / "shop two").resolve()))).glob("*.jsonl"))) == 1)
        check("B23 the allowed command ran, the refused one didn't",
              (REPO / "from-browser.txt").exists() and not (REPO / "refused.txt").exists())
    except Exception as e:
        check("BROWSER (exception)", False, str(e)[-1500:])
    finally:
        if g is not None and g.proc.poll() is None:
            g.proc.kill()
        fake.terminate()
    (OUT / "browser-results.txt").write_text("\n".join(e2e.results) + f"\nFAILS: {e2e.fails or 'none'}\n", encoding="utf-8")
    print("\nFAILS:", e2e.fails or "none", flush=True)
    sys.exit(1 if e2e.fails else 0)


if __name__ == "__main__":
    main()
