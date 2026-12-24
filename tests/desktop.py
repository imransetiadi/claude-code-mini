"""The desktop app (desktop/) from its first start to an update and back, in a HOME of its own, with the API and GitHub stand-ins.

    python tests/desktop.py --program PATH      # an installed app: "CodeBoy.exe", "CodeBoy.app/Contents/MacOS/…"
    python tests/desktop.py                     # from the source: after tools/desktop.py --prepare and npm ci in desktop/
    ... [--before FILE]                         # the claude-code-mini.py of an older release for the second part (default: v1.9.0)
    ... [--only first|existing]

Needs Node.js with Playwright, and the internet (the Python Package Index). Linux without a screen: xvfb-run -a python tests/desktop.py
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import e2e  # noqa: E402
from e2e import OUT, PORT, WIN, check, start_fake  # noqa: E402
from fakegithub import FakeGitHub  # noqa: E402

ROOT = HERE.parent
APP = (ROOT / "claude-code-mini.py").read_bytes().replace(b"\r\n", b"\n")
VERSION = re.search(rb'^VERSION = "([^"]+)"', APP, re.M)[1].decode()
NEXT = "90.0.0"
OLD = "https://github.com/imransetiadi/claude-code-mini/releases/download/v1.9.0/claude-code-mini.py"


class Place:
    def __init__(self, name: str, site: FakeGitHub) -> None:
        self.home = OUT / name
        shutil.rmtree(self.home, ignore_errors=True)
        self.data = self.home / ".local" / "share" / "claude-code-mini"
        self.project, self.second = self.home / "Proyek satu", self.home / "proyek-dua"
        for d in (self.project, self.second):
            d.mkdir(parents=True)
        # as an app that is started from the Start menu: nothing of this checkout's own settings
        e = {k: v for k, v in os.environ.items() if not k.startswith(("CCMINI_", "ANTHROPIC_", "XDG_DATA", "XDG_CONFIG", "CLAUDE", "NODE_OPTIONS", "ELECTRON_"))}
        if WIN:
            e.update(USERPROFILE=str(self.home), APPDATA=str(self.home / "AppData" / "Roaming"), LOCALAPPDATA=str(self.home / "AppData" / "Local"))
            for d in ("Roaming", "Local"):
                (self.home / "AppData" / d).mkdir(parents=True)
        else:
            e["HOME"] = str(self.home)
        e.update(CCMINI_LANG="en", CCMINI_GITHUB=site.url, CCMINI_NO_UPDATE_CHECK="1", ANTHROPIC_BASE_URL=f"http://127.0.0.1:{PORT}",
                 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", IS_SANDBOX="1", CCMINI_WINDOW_DATA=str(self.home / "window"))
        self.env = e

    def drive(self, part: str, program: str, args: list[str]) -> None:
        out = OUT / f"pictures-{part}"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        facts = {"part": part, "program": program, "args": args, "home": str(self.home), "env": self.env, "project": str(self.project),
                 "second": str(self.second), "version": VERSION, "next": NEXT, "data": str(self.data)}
        p = subprocess.Popen(["node", str(HERE / "desktop.js"), str(out), json.dumps(facts)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for raw in p.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            print(line, flush=True)
            if line.startswith(("ok ", "FAIL ")):
                e2e.results.append(line)
            if line.startswith("FAIL "):
                e2e.fails.append(line[5:])
        check(f"the {part} part ran to its end", p.wait() == 0 or bool(e2e.fails))
        log = self.data / "logs" / "claude-code-mini.log"
        if e2e.fails and log.is_file():
            print(log.read_text(encoding="utf-8", errors="replace")[-3000:])


def use_old_release(place: Place, before: str) -> None:
    """What install.sh and install.ps1 do, then a conversation in the terminal."""
    first = place.home / "first.py"
    first.write_bytes(Path(before).read_bytes() if before else urllib.request.urlopen(OLD, timeout=60).read())
    env = {**place.env, "ANTHROPIC_API_KEY": "sk-ant-fake-desktop-0123456789abcdef", "PYTHONIOENCODING": "utf-8", "CCMINI_NO_APP": "1"}
    command = place.home / ".local" / "bin" / ("claude-code-mini.exe" if WIN else "claude-code-mini")  # what it was called up to 1.9.0
    for argv in ([sys.executable, str(first), "--setup"], [str(command), str(place.project), "--model", "haiku", "-p", "[[say:from the terminal]]"]):
        r = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900)
        if r.returncode:
            raise RuntimeError(r.stdout.decode("utf-8", "replace")[-2000:])
    config = place.home / ".config" / "claude-code-mini"
    config.mkdir(parents=True, exist_ok=True)
    if not WIN:  # on Windows the key is in the registry, where the first part has put it
        (config / "api_key").write_text(env["ANTHROPIC_API_KEY"] + "\n")
        (config / "api_key").chmod(0o600)
    (config / "config.json").write_text(json.dumps({"theme": "nord", "language": "en", "app_folder": str(place.project)}))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--program", default="")
    p.add_argument("--before", default="")
    p.add_argument("--only", choices=["first", "existing"], default="")
    args = p.parse_args()
    program, first = args.program, []
    if not program:
        program = subprocess.run(["node", "-p", "require(process.argv[1])", str(ROOT / "desktop" / "node_modules" / "electron")], capture_output=True, text=True).stdout.strip()
        first = [str(ROOT / "desktop")]
    if os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() == 0:
        first.insert(0, "--no-sandbox")  # Chromium refuses to run as root otherwise
    site, fake = FakeGitHub(), start_fake()
    site.publish(NEXT, APP.replace(f'VERSION = "{VERSION}"'.encode(), f'VERSION = "{NEXT}"'.encode(), 1))
    try:
        if args.only != "existing":
            Place("desktop-home", site).drive("first", program, first)
        if args.only != "first":
            place = Place("desktop-home-2", site)
            use_old_release(place, args.before)
            place.drive("existing", program, first)
    except Exception as e:
        check("DESKTOP (exception)", False, f"{type(e).__name__}: {e}"[-2500:])
    finally:
        fake.terminate()
    print("\nFAILS:", e2e.fails or "none", flush=True)
    sys.exit(1 if e2e.fails else 0)


if __name__ == "__main__":
    main()
