"""An update that goes wrong halfway: afterwards CodeBoy has to start, as the old version or as the new one, never not.

Installs this checkout in a new HOME with the oldest Claude SDK it accepts, and then updates it to a "newer" version (the same
file with another number) with the newest libraries, while something goes wrong each time: no connection, a download that is cut
off, a damaged file, a full disk, a version that doesn't run, and the whole process killed at one moment after another. After
each of them the installed command answers a prompt, with the real Claude Code engine and the API stand-in (fakeapi.py).
Releases come from fakegithub.py, libraries from a small package index in this file.

    python tests/update.py [--small-disk FOLDER] [--only failures|killed|old_release|small_disk]
FOLDER: an empty folder on a disk of about 900 MB, for the update that runs out of space (CI makes one; see tests.yml).
"""
import contextlib
import http.server
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from e2e import OUT, PORT, WIN, check, fails, start_fake  # noqa: E402
from fakegithub import FakeGitHub  # noqa: E402

ROOT = HERE.parent
WHEELS = OUT / "wheels"
APP = (ROOT / "claude-code-mini.py").read_bytes().replace(b"\r\n", b"\n")
VERSION = re.search(rb'^VERSION = "([^"]+)"', APP, re.M)[1].decode()
REQUIREMENTS = re.findall(r'"([^"]+)"', re.search(rb"^REQUIREMENTS = \[(.+)\]", APP, re.M)[1].decode())
NO_SERVER = "http://127.0.0.1:9/simple/"
OLDEST_SDK = re.sub(r">=([\d.]+),.*", r"==\1", REQUIREMENTS[0])  # claude-agent-sdk==0.2.178


def numbered(version: str) -> bytes:
    return APP.replace(f'VERSION = "{VERSION}"'.encode(), f'VERSION = "{version}"'.encode(), 1)


class Index:
    """A package index with the wheels of one folder. cut: the Claude SDK's download stops halfway, as when the connection is lost."""

    def __init__(self, folder: Path) -> None:
        self.cut, index = False, self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                kind, _, name = self.path.strip("/").partition("/")
                if kind == "simple":
                    rows = [f.name for f in folder.iterdir() if re.sub(r"[-_.]+", "-", f.name.split("-")[0]).lower() == name]
                    body = "".join(f'<a href="/files/{n}">{n}</a>\n' for n in rows).encode()
                    self.send_response(200 if rows else 404)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                file = folder / Path(name).name
                self.send_response(200)
                self.send_header("Content-Length", str(file.stat().st_size))
                self.end_headers()
                with file.open("rb") as f:
                    left = file.stat().st_size // 2 if index.cut and name.startswith("claude_agent_sdk") else file.stat().st_size
                    while left > 0 and (part := f.read(min(1 << 20, left))):
                        self.wfile.write(part)
                        left -= len(part)
                self.close_connection = True

            def log_message(self, *a) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.handle_error = lambda *a: None  # a pip that was killed
        self.url = f"http://127.0.0.1:{self.server.server_port}/simple/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


class Computer:
    """A HOME of its own with CodeBoy installed (the data folder may be on another disk)."""

    def __init__(self, name: str, index: Index, site: FakeGitHub, data: "Path | None" = None) -> None:
        self.home, self.index, self.site = OUT / name, index, site
        shutil.rmtree(self.home, ignore_errors=True)
        (self.home / "project").mkdir(parents=True)
        self.share = data or self.home / ".local" / "share"
        self.data = self.share / "claude-code-mini"
        self.command = self.bin("codeboy")

    def bin(self, name: str) -> Path:
        return self.home / ".local" / "bin" / (f"{name}.exe" if WIN else name)

    def env(self, **extra: str) -> dict[str, str]:
        e = {k: v for k, v in os.environ.items() if not k.startswith(("CCMINI_", "ANTHROPIC_", "XDG_", "PIP_", "CLAUDE"))}
        e.update({"USERPROFILE": str(self.home), "APPDATA": str(self.home / "AppData" / "Roaming")} if WIN else {"HOME": str(self.home)})
        e.update(XDG_DATA_HOME=str(self.share), CCMINI_LANG="en", CCMINI_NO_APP="1", CCMINI_GITHUB=self.site.url, PIP_INDEX_URL=self.index.url,
                 PIP_CONFIG_FILE=os.devnull, PIP_NO_CACHE_DIR="1", PIP_RETRIES="1", PIP_RESUME_RETRIES="1", ANTHROPIC_API_KEY="sk-ant-fake-update-0123456789abcdef",
                 ANTHROPIC_BASE_URL=f"http://127.0.0.1:{PORT}", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", IS_SANDBOX="1", PYTHONIOENCODING="utf-8")
        return {**e, **extra}

    def run(self, *args: str, **extra: str) -> tuple[int, str]:
        r = subprocess.run([str(self.command), *args], env=self.env(**extra), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=600)
        return r.returncode, r.stdout.decode("utf-8", "replace")

    def install(self, app: bytes) -> None:
        source, oldest = self.home / "first.py", self.home / "oldest.txt"
        source.write_bytes(app)
        oldest.write_text(OLDEST_SDK + "\n")
        r = subprocess.run([sys.executable, str(source), "--setup"], env=self.env(PIP_CONSTRAINT=str(oldest)), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        if r.returncode:
            raise RuntimeError(r.stdout.decode("utf-8", "replace"))

    def works(self) -> str:
        """The version that answers a prompt; "" and its output when it doesn't."""
        code, said = self.run(str(self.home / "project"), "-p", "[[say:still here]]")
        version = re.search(r"(?:CodeBoy|claude-code-mini) (\d\S*)", self.run("--version")[1])
        self.said = said
        return version[1] if code == 0 and "still here" in said and version else ""

    def update_killed(self, at: str, wait: float) -> str:
        """--update, killed with everything it started `wait` seconds after it says `at`. Returns what it said."""
        log = self.home / "update.txt"
        with log.open("wb") as out:
            p = subprocess.Popen([str(self.command), "--update"], env=self.env(), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                 **({} if WIN else {"start_new_session": True}))
        end = time.time() + 300
        while p.poll() is None and at.encode() not in log.read_bytes() and time.time() < end:
            time.sleep(0.02)
        time.sleep(wait)
        if WIN:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        else:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):  # it had just ended by itself (PermissionError: macOS)
                pass
        p.wait()
        return log.read_text(encoding="utf-8", errors="replace")

    def venvs(self) -> list[str]:
        return sorted(p.name for p in self.data.glob("venv*") if p.is_dir())


def get_wheels() -> None:
    """The newest libraries, and the oldest Claude SDK that REQUIREMENTS allows (with an engine of its own, about 300 MB)."""
    if WHEELS.is_dir() and any(WHEELS.iterdir()):
        return
    pip = [sys.executable, "-m", "pip", "download", "-q", "--disable-pip-version-check", "--prefer-binary", "-d", str(WHEELS)]
    runs = [subprocess.Popen([*pip, *REQUIREMENTS]),
            subprocess.Popen([*pip, "--no-deps", OLDEST_SDK])]
    if any([p.wait() for p in runs]):
        raise RuntimeError("the libraries couldn't be downloaded")


def test_failures(pc: Computer) -> None:
    site, index, old, new = pc.site, pc.index, "90.0.0", "90.1.0"
    pc.install(numbered(old))
    before = pc.venvs()
    sdk = OLDEST_SDK.partition("==")[2]
    newer_sdk = numbered(new).replace(f'"claude-agent-sdk>={sdk},'.encode(), f'"claude-agent-sdk>{sdk},'.encode(), 1)  # it needs a newer one
    check("U1 installed with the oldest Claude SDK", pc.works() == old and before == ["venv"], pc.said[-600:])

    def refused(name: str, expect: str, **env: str) -> None:
        code, said = pc.run("--update", **env)
        now = pc.works()
        last = next((ln for ln in reversed(said.splitlines()) if ln.startswith("✗")), "")
        check(f"{name}: said in one line, and the old version still works",
              code == 1 and now == old and expect in last and "Nothing was changed" in last and pc.venvs() == before
              and not (pc.data / "update-unfinished.json").exists(), f"exit {code}, now {now or pc.said[-400:]!r}, {pc.venvs()}, {said[-900:]}")

    site.publish(new, newer_sdk)
    refused("U2 no connection to the package index", "couldn't be downloaded", PIP_INDEX_URL=NO_SERVER)
    index.cut = True
    refused("U3 the connection is lost in the middle of the libraries", "couldn't be downloaded")
    index.cut, site.damage = False, lambda d: d[:len(d) // 2]
    refused("U4 the download of the app itself is cut off", "SHA-256 is different")
    site.damage = None
    site.publish(new, numbered(new).replace(b"class UI(", b"class UI(MissingPart, ", 1))
    refused("U5 the new version doesn't run on this computer", "it doesn't run on this computer (NameError")
    site.publish(new, numbered(new).replace(b'"claude-agent-sdk>=', b'"no-such-library>=1", "claude-agent-sdk>=', 1))
    refused("U6 a library that can't be installed", "pip couldn't install the libraries")
    site.publish(new, numbered(new))
    code, said = pc.run("--update", PIP_INDEX_URL=NO_SERVER)
    check("U7 no connection to the package index, but the libraries that are there fit: the new version is installed with those",
          code == 0 and pc.works() == new and pc.venvs() == before and "pypi.org can't be reached" in said, f"exit {code}, {pc.venvs()}, {said[-900:]}")


def test_killed(pc: Computer) -> None:
    site, old, new = pc.site, "90.0.0", "90.1.0"
    pc.install(numbered(old))
    site.publish(new, numbered(new))
    pc.update_killed("Installing", 0.5)
    shown = subprocess.run([str(pc.command), str(pc.home / "project")], env=pc.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=120).stdout.decode("utf-8", "replace")
    again = subprocess.run([str(pc.command), str(pc.home / "project")], env=pc.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=120).stdout.decode("utf-8", "replace")
    check("U10 the next start says once that the update was cut off and that nothing is broken",
          f"Version {new} isn't installed: its update was cut off" in " ".join(shown.split()) and "cut off" not in again, f"{shown[-900:]}\n---\n{again[-400:]}")
    results, versions = [], []
    moments = [("Installing", 0), ("Installing", 1), ("Installing", 3), ("Trying it", 0.3), ("Trying it", 1.2), ("Trying it", 2), ("Trying it", 3),
               ("Libraries installed", 0), ("Libraries installed", 0.2), ("Created the", 0)]
    for at, wait in moments:
        said = pc.update_killed(at, wait)
        now = pc.works()
        versions.append(now)
        results.append(f"{at} + {wait}: {pc.venvs()} {now or 'DOES NOT START ' + pc.said[-500:] + said[-300:]}")
        if now == new:
            pc.run("--rollback")
            if pc.works() != old:
                results.append(f"--rollback after that: {pc.said[-500:]}")
                versions.append("")
    print("\n".join(results), flush=True)
    check("U11 killed at any moment: the command starts, as the old version or as the new one", set(versions) <= {old, new} and versions[0] == old and versions[-1] == new, "\n".join(results))

    left = pc.venvs()
    code, said = pc.run("--update")
    now, venvs = pc.works(), pc.venvs()
    check("U12 the next update works, and what the cut off one left is gone", code == 0 and f"updated to version {new} (from {old})" in said and now == new
          and len(venvs) == 2, f"exit {code}, {now}, {left} -> {venvs}, {said[-900:]}")
    code, said = pc.run("--rollback", PIP_INDEX_URL=NO_SERVER)
    check("U13 --rollback works without internet", code == 0 and pc.works() == old and "Installing" not in said, said[-600:])
    code, said = pc.run("--rollback", PIP_INDEX_URL=NO_SERVER)
    check("U14 ... and forward again", code == 0 and pc.works() == new, said[-600:])


def test_old_release(pc: Computer) -> None:
    """The same from 1.8.2, whose --update puts the new claude-code-mini.py in place before its libraries are there."""
    old, new = "1.8.2", VERSION if VERSION != "1.8.2" else "90.1.0"
    try:
        url = f"https://github.com/imransetiadi/claude-code-mini/releases/download/v{old}/claude-code-mini.py"
        app = urllib.request.urlopen(url, timeout=60).read()
    except OSError as e:
        print(f"skip U30-U33: version {old} couldn't be downloaded ({e})", flush=True)
        return
    pc.command = pc.bin("claude-code-mini")  # what the app was called
    pc.install(app)
    pc.site.publish(new, numbered(new).replace(b"class UI(", b"class UI(MissingPart, ", 1))
    code, said = pc.run("--update")
    check("U30 from 1.8.2, the new version doesn't run here: 1.8.2 is put back and works", code == 1 and pc.works() == old
          and "Nothing was changed: you still have version 1.8.2" in said, f"exit {code}, {pc.said[-400:]}, {said[-900:]}")
    pc.site.publish(new, numbered(new))
    pc.index.cut = True
    code, said = pc.run("--update")
    check("U31 from 1.8.2, the connection is lost: 1.8.2 is put back and works", code == 1 and pc.works() == old and "couldn't be downloaded" in said,
          f"exit {code}, {pc.said[-400:]}, {said[-900:]}")
    pc.index.cut = False
    results, versions = [], []
    for at, wait in [("updated to version", 0), ("Installing", 0), ("Installing", 1.5), ("Trying it", 0.5), ("Trying it", 1.5), ("Libraries installed", 0)]:
        said = pc.update_killed(at, wait)
        versions.append(pc.works())
        results.append(f"{at} + {wait}: {pc.venvs()} {versions[-1] or 'DOES NOT START ' + pc.said[-500:] + said[-300:]}")
        if versions[-1] == new:
            break
    print("\n".join(f"from {old}: {r}" for r in results), flush=True)
    check("U32 from 1.8.2, killed at any moment: the command starts, as 1.8.2 or as the new version", set(versions) <= {old, new} and versions[0] == old, "\n".join(results))
    if versions[-1] == old:
        pc.run("--update")
    there, pc.command = pc.works(), pc.bin("codeboy")
    renamed, pc.command = pc.works(), pc.bin("claude-code-mini")
    check("U34 from claude-code-mini to CodeBoy: the update brings the new command, and the old one goes on working", renamed == there == new, f"{there}, {renamed}, {pc.said[-400:]}")
    code, said = pc.run("--rollback", PIP_INDEX_URL=NO_SERVER)
    check("U33 from 1.8.2 to the new version and back, without internet", there == new and code == 0 and pc.works() == old, f"{there}, exit {code}, {said[-600:]}")


def test_small_disk(pc: Computer) -> None:
    folder, old, new = pc.share, "90.0.0", "90.1.0"
    pc.install(numbered(old))
    pc.site.publish(new, numbered(new))
    ballast, results = folder / "ballast.bin", []
    for free in (250, 100, 20, 3, 0):  # MB that are left when the update starts
        ballast.unlink(missing_ok=True)
        with ballast.open("wb", buffering=0) as f, contextlib.suppress(OSError):
            for _ in range(max(shutil.disk_usage(folder).free - free * 1024 * 1024, 0) >> 20):
                f.write(b"\1" * (1 << 20))
            while not free:
                f.write(b"\1" * 4096)
        code, said = pc.run("--update", TMPDIR=str(folder), TEMP=str(folder), TMP=str(folder))
        now = pc.works()
        last = next((ln for ln in reversed(said.splitlines()) if ln.startswith("✗")), "")
        ok = code == 1 and now == old and "the disk is full" in last and pc.venvs() == ["venv"]
        results.append((ok, f"{free} MB free: exit {code}, now {now or 'DOES NOT START ' + pc.said[-500:]}, {pc.venvs()}, {last or said[-500:]}"))
    print("\n".join(r for _, r in results), flush=True)
    check("U20 the disk is full, sooner or later in the update: said so, and the old version still works", all(ok for ok, _ in results), "\n".join(r for _, r in results))
    ballast.unlink(missing_ok=True)


def main() -> None:
    get_wheels()
    fake = start_fake()

    def run(test, *args) -> None:
        try:
            test(*args)
        except Exception as e:
            check(f"{test.__name__} (exception)", False, f"{type(e).__name__}: {e}"[-2500:])

    small = sys.argv[sys.argv.index("--small-disk") + 1] if "--small-disk" in sys.argv else ""
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else ""
    tests = [threading.Thread(target=run, args=a) for a in (  # each has a HOME, a package index and a GitHub of its own
        (test_failures, Computer("failures-home", Index(WHEELS), FakeGitHub())),
        (test_killed, Computer("killed-home", Index(WHEELS), FakeGitHub())),
        (test_old_release, Computer("old-release-home", Index(WHEELS), FakeGitHub())),
        *([(test_small_disk, Computer("small-disk-home", Index(WHEELS), FakeGitHub(), Path(small)))] if small else [])) if only in a[0].__name__]
    for t in tests:
        t.start()
    for t in tests:
        t.join()
    fake.terminate()
    print("FAILS:", ", ".join(fails) if fails else "none")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
