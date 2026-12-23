"""Moving to another computer, with real backups: the app is used on this computer and backed up, and that backup and the ones
in tests/backups (made in the same way on real Windows, macOS and Linux) are restored as on a new computer, where the
conversations go on.

    python tests/move.py                        # everything
    python tests/move.py make my.zip            # only make a backup
    python tests/move.py restore my.zip ...     # only restore these
Same needs and CCMINI_OUT as tests/e2e.py; the real Claude Code engine, a simulated API, nothing outside CCMINI_OUT is touched.
The files in tests/backups lack the engine's own long texts (its instructions and tools), which a restore leaves out anyway.
"""
import json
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


def gui(home, folder):
    return Gui(app=[*APP, str(folder)], environ=env(CCMINI_LANG="en", XDG_DATA_HOME=None, XDG_CONFIG_HOME=None, **{HOME: str(home)}), repo=False)


def restore(file):
    with zipfile.ZipFile(file) as z:
        manifest = json.loads(z.read("manifest.json"))
    came = f"{manifest['system']} -> {sys.platform}"
    print(f"--- {file}: {came}", flush=True)
    old = OUT / "old"
    if old.exists():  # the old computer isn't this one
        old.rename(OUT / f"gone-{time.time_ns()}")
    home = OUT / "new" / Path(file).stem
    shutil.rmtree(home, ignore_errors=True)
    main = home / "Documents" / NAME
    project(main)  # this one was copied to the new computer already, the others weren't
    code, text = run(home, "--restore", Path(file).resolve(), say="y\n")
    print(text, flush=True)
    check(f"MV2 {came}: all four conversations are restored", code == 0 and "4 conversations restored" in text, text[-1500:])
    rows = [json.loads(x) for f in (home / ".claude" / "projects").rglob("*.jsonl") for x in f.read_text(encoding="utf-8").splitlines()]
    cwds = {r["cwd"] for r in rows if "cwd" in r}
    here = manifest["system"] == sys.platform  # then a folder outside the home folder keeps its place
    check(f"MV3 {came}: every line has a folder of this computer", len(cwds) == 4 and all(Path(c).is_absolute() and (here or str(home) in c) for c in cwds), repr(cwds))
    ones = [c for c in cwds if Path(c).name == "app"]
    check(f"MV4 {came}: two projects with the same name stay two, and the missing folders are named",
          sorted(Path(c).parent.name for c in ones) == ["client one", "client two"] and "Not here yet" in text and "client one" in text.partition("Not here yet")[2], repr(ones))
    for c in ones:
        if str(OUT) in c:
            project(Path(c))
    g = None
    try:
        for c in ones:
            if str(OUT) not in c:
                continue
            g = gui(home, c)
            titles = [i["title"] for i in g.api("sessions", {}).get("items", [])]
            name = Path(c).parent.name.replace(" ", "-")
            check(f"MV5 {came}: once the project is there, its own conversation is listed ({name})", len(titles) == 1 and name in titles[0], repr(titles))
            g.proc.kill()
        g = gui(home, main)
        items = g.api("sessions", {}).get("items", [])
        titles = " | ".join(i["title"] for i in items)
        check(f"MV6 {came}: the project lists its conversation and the one from its worktree", len(items) == 2 and "answer-in-worktree" in titles, titles)
        moved = next(i for i in items if "worktree" not in i["title"])
        n = g.mark()
        g.api("send", {"text": "/resume " + moved["id"]})
        g.wait(lambda e: "moved-answer" in json.dumps(e), 60, n)
        n = g.mark()
        g.api("send", {"text": "[[read:app.py]]"})
        g.turn_done(n)
        last = json.loads((OUT / "fakeapi.log.last").read_text(encoding="utf-8"))
        said = json.dumps(last["messages"], ensure_ascii=False)
        env_now = said.rpartition("Primary working directory: ")[2][:1500]
        check(f"MV7 {came}: Claude goes on with it, reads the file here, and is told the new folder and system",
              "moved-answer" in said and "print('one')" in json.dumps(last["messages"][-3:]) and env_now.startswith(json.dumps(str(main), ensure_ascii=False)[1:-1])
              and (here or f"Platform: {sys.platform}" in env_now), env_now[:600] + " … " + said[-600:])
    except Exception as e:
        check(f"MV {came} (exception)", False, f"{type(e).__name__}: {e}"[-1500:])
    finally:
        if g is not None:
            g.proc.kill()


if __name__ == "__main__":
    fake = start_fake()
    try:
        what, *files = sys.argv[1:] or ["everything"]
        if what == "make":
            make(Path(files[0]).resolve())
        elif what == "restore":
            for name in files:
                restore(name)
        else:
            (OUT / "this-computer.zip").unlink(missing_ok=True)
            make(OUT / "this-computer.zip")
            for name in (OUT / "this-computer.zip", *sorted((HERE / "backups").glob("*.zip"))):
                restore(name)
    finally:
        fake.kill()
    print("\nFAILS:", e2e.fails or "none")
    sys.exit(1 if e2e.fails else 0)
