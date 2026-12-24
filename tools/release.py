"""Publish the version on main as a GitHub release. .github/workflows/release.yml runs it for the "Run workflow" button
and for a pushed tag vX.Y.Z.

    python tools/release.py --check             # what can be checked on this computer: the build and the changelog
    python tools/release.py --installers DIR    # with the desktop app: the installers that desktop.yml has made, in DIR

It stops before changing anything when the version is already released, claude-code-mini.py isn't built from src/, the
changelog has no section for it, or the tests of this commit didn't pass. The tag and the release are made in one step at
the end, so a run that stops leaves nothing behind.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import desktop  # noqa: E402
import release_notes  # noqa: E402

FILES = ("claude-code-mini.py", "install.sh", "install.ps1")
WAIT_TESTS = 40 * 60  # seconds; the tests take about 10 minutes
WAIT_START = 2 * 60  # after a merge it takes a moment before they show up
POLL = 20


class Refused(Exception):
    """Why nothing was released, and what to do about it."""


def gh(*args: str, stdin: str | None = None) -> str:
    r = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def say(text: str) -> None:
    """In the log, and on the run's page, which is what you see on a phone."""
    print(text, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n\n")


def check_files(tag: str) -> None:
    for tool, *args in (("build.py", "--check"), ("release_notes.py", tag, "--check")):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / tool), *args], capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            raise Refused((r.stderr or r.stdout).strip())


def check_new(repo: str, tag: str) -> None:
    refs = json.loads(gh("api", f"repos/{repo}/git/matching-refs/tags/{tag}"))
    if any(r["ref"] == f"refs/tags/{tag}" for r in refs):
        raise Refused(f"{tag} already exists: https://github.com/{repo}/releases/tag/{tag}. For a new release, first merge a "
                      "change with a higher VERSION and its section in CHANGELOG.md.")


def wait_for_tests(repo: str, sha: str) -> None:
    """The newest run of tests.yml for exactly this commit has to pass; one that is still going is waited for."""
    page = f"https://github.com/{repo}/actions/workflows/tests.yml"
    start, told = time.monotonic(), False
    while True:
        runs = json.loads(gh("api", f"repos/{repo}/actions/workflows/tests.yml/runs?head_sha={sha}&per_page=1"))["workflow_runs"]
        waited = time.monotonic() - start
        if runs and runs[0]["status"] == "completed":
            if runs[0]["conclusion"] == "success":
                return
            raise Refused(f"The tests of this commit ended with \"{runs[0]['conclusion']}\": {runs[0]['html_url']}. "
                          "Run the failed jobs again there, or merge a fix.")
        if not runs and waited > WAIT_START:
            raise Refused(f"The tests haven't run for this commit (they skip changes to the documentation). Start them at {page}, "
                          "then release again.")
        if waited > WAIT_TESTS:
            raise Refused(f"The tests of this commit are still not finished: {page}. Release again when they have passed.")
        if runs and not told:
            told = True
            say(f"Waiting for the tests of this commit: {runs[0]['html_url']}")
        time.sleep(POLL)


def release_files(folder: Path | None) -> list[Path]:
    """What a release has: the files of the installation in the terminal, and the desktop app's installers with desktop.json,
    which tells an installed desktop app whether there is a newer one."""
    files = [ROOT / f for f in FILES]
    if folder:
        try:
            files += desktop.index(folder)
        except desktop.Incomplete as e:
            raise Refused(f"The desktop app isn't complete: {e}.") from e
    return files


def checksums(files: list[Path]) -> str:
    """SHA256SUMS, in the format of `sha256sum -c`: --update and the installers compare their download with it when GitHub's
    API, which knows the checksums too, can't be asked."""
    return "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files)


def publish(repo: str, tag: str, sha: str, tagged: bool, files: list[Path]) -> str:
    # without a tag, GitHub makes it on this commit when the release goes public, after the files are uploaded
    where = ["--verify-tag"] if tagged else ["--target", sha]
    with tempfile.TemporaryDirectory() as tmp:
        sums = Path(tmp) / "SHA256SUMS"
        sums.write_text(checksums(files), encoding="utf-8", newline="\n")
        return gh("release", "create", tag, *map(str, files), str(sums), "--repo", repo, *where, "--latest",
                  "--title", f"claude-code-mini {tag}", "--notes-file", "-", stdin=release_notes.notes(tag)).strip()


def release(installers: Path | None = None) -> str:
    repo, sha, ref = (os.environ[k] for k in ("GITHUB_REPOSITORY", "GITHUB_SHA", "GITHUB_REF"))
    tagged = ref.startswith("refs/tags/")
    if not tagged and ref != "refs/heads/main":
        raise Refused(f"Releases are made from main, not from {ref.removeprefix('refs/heads/')}. Choose \"Branch: main\" next to "
                      "the button.")
    tag = ref.removeprefix("refs/tags/") if tagged else f"v{release_notes.script_version()}"
    check_files(tag)
    files = release_files(installers)
    if not tagged:
        check_new(repo, tag)
        wait_for_tests(repo, sha)
    return publish(repo, tag, sha, tagged, files)


def main() -> None:
    try:
        if "--check" in sys.argv[1:]:
            tag = f"v{release_notes.script_version()}"
            check_files(tag)
            print(f"ok: {tag} can be released once it is on main and its tests have passed")
        else:
            folder = Path(sys.argv[sys.argv.index("--installers") + 1]) if "--installers" in sys.argv else None
            say(f"Released: {release(folder)}")
    except Refused as e:
        say(f"Nothing was released. {e}")
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::error title=Nothing was released::{e}")
        sys.exit(1)
    except RuntimeError as e:  # GitHub refused or didn't answer; `gh` removes a release that it couldn't finish
        say(f"GitHub returned an error: {e}\n\nCheck the list of releases; when the version isn't there, run this again.")
        sys.exit(1)


if __name__ == "__main__":
    main()
