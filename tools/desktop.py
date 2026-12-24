"""Build the desktop app (desktop/): the installers for the system this runs on, in desktop/dist/.

    python tools/desktop.py                 # Windows: .exe · macOS: .dmg · Linux: .deb and .AppImage; needs Node.js
    python tools/desktop.py --arch x64      # macOS: for Intel (default: the processor of this computer)
    python tools/desktop.py --prepare       # only desktop/build/, to start it from the source: cd desktop && npm ci && npx electron .
    python tools/desktop.py --index DIR     # writes DIR/desktop.json about the installers in DIR (tools/release.py)

An installer has the window (Electron), a Python and claude-code-mini.py in it. It does not have Claude's engine: that is
Anthropic's, "all rights reserved", so everyone gets it from Anthropic's own package on PyPI at the first start, as with the other
installers. desktop/python.json says which Python; it is checked against the SHA-256 there.
"""
import argparse
import base64
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"
BUILD, DIST = DESKTOP / "build", DESKTOP / "dist"
PYTHON = json.loads((DESKTOP / "python.json").read_text(encoding="utf-8"))
SYSTEMS = {("win32", "x64"): "x86_64-pc-windows-msvc", ("darwin", "arm64"): "aarch64-apple-darwin", ("darwin", "x64"): "x86_64-apple-darwin",
           ("linux", "x64"): "x86_64-unknown-linux-gnu"}
# the names in a release: README links to them, and desktop/lib/newer.js looks for its own kind
INSTALLERS = {"windows": "claude-code-mini-windows.exe", "mac-arm64": "claude-code-mini-mac-arm64.dmg", "mac-x64": "claude-code-mini-mac-x64.dmg",
              "linux-deb": "claude-code-mini-ubuntu.deb", "linux-appimage": "claude-code-mini-linux.AppImage"}


class Incomplete(Exception):
    pass


def app_version() -> str:
    return re.search(r'^VERSION = "([\w.-]+)"', (ROOT / "claude-code-mini.py").read_text(encoding="utf-8"), re.M).group(1)


def window_number() -> int:
    """Goes up with every commit that changes desktop/, so an installed app knows whether a release has a newer window. Needs the
    whole history (actions/checkout: fetch-depth 0)."""
    git = lambda *args: subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
    if git("rev-parse", "--is-shallow-repository") == "true":
        sys.exit("the git history isn't complete, so the window can't be numbered: git fetch --unshallow")
    return int(git("rev-list", "--count", "HEAD", "--", "desktop"))


def python_archive(system: str) -> None:
    """desktop/build/python.tar.gz: https://github.com/astral-sh/python-build-standalone, a Python that runs from any folder."""
    want, dst = PYTHON["sha256"][system], BUILD / "python.tar.gz"
    if not (dst.is_file() and hashlib.sha256(dst.read_bytes()).hexdigest() == want):
        url = (f"https://github.com/astral-sh/python-build-standalone/releases/download/{PYTHON['build']}/"
               f"cpython-{PYTHON['version']}%2B{PYTHON['build']}-{system}-install_only_stripped.tar.gz")
        print(f"→ {url}", flush=True)
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != want:
            sys.exit(f"{url}\nisn't the file that desktop/python.json describes (SHA-256)")
        dst.write_bytes(data)
    (BUILD / "python.json").write_text(json.dumps({"id": f"{PYTHON['version']}-{PYTHON['build']}-{system.split('-')[0]}", "sha256": want}), encoding="utf-8")


def fonts() -> None:
    """The start page has the GUI's typefaces."""
    names: dict[str, dict[str, str]] = {}
    exec((ROOT / "src" / "71_gui_fonts.py").read_text(encoding="utf-8"), names)  # one dict of base64
    for name, data in names["GUI_FONTS"].items():
        (DESKTOP / "start" / f"{name}.woff2").write_bytes(base64.b64decode(data))


def prepare(system: str) -> None:
    subprocess.run([sys.executable, str(ROOT / "tools" / "build.py"), "--check"], check=True)
    BUILD.mkdir(exist_ok=True)
    for src, name in (("claude-code-mini.py", "claude-code-mini.py"), ("src/app/icon-512.png", "icon.png"), ("LICENSE", "LICENSE.txt"),
                      ("desktop/THIRD-PARTY.txt", "THIRD-PARTY.txt")):
        shutil.copyfile(ROOT / src, BUILD / name)
    (BUILD / "window.json").write_text(json.dumps({"window": window_number()}), encoding="utf-8")
    python_archive(system)
    fonts()


def package(arch: str) -> None:
    npm, npx = shutil.which("npm"), shutil.which("npx")
    if not npm or not npx:
        sys.exit("npm not found: install Node.js first")
    subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=DESKTOP, check=True)
    shutil.rmtree(DIST, ignore_errors=True)
    # the Mac app is signed without a certificate (electron-builder.config.js), so in a pull request too: there is no secret in that
    env = {**os.environ, "CSC_IDENTITY_AUTO_DISCOVERY": "false", "CSC_FOR_PULL_REQUEST": "true"}
    subprocess.run([npx, "electron-builder", f"--{arch}", "--publish", "never", "--config", "electron-builder.config.js",
                    f"-c.extraMetadata.version={app_version()}"], cwd=DESKTOP, check=True, env=env)
    made = [f for f in sorted(DIST.iterdir()) if f.name in INSTALLERS.values()]
    if not made:
        sys.exit("electron-builder made no installer")
    for f in made:
        print(f"✓ desktop/dist/{f.name}  {f.stat().st_size / 1e6:.0f} MB  {hashlib.sha256(f.read_bytes()).hexdigest()}")


def index(folder: Path) -> list[Path]:
    """Writes desktop.json: which window this is, and the installers with their SHA-256 (desktop/lib/newer.js reads it).
    Returns the files that belong in a release."""
    files = {kind: {"name": name, "size": (folder / name).stat().st_size, "sha256": hashlib.sha256((folder / name).read_bytes()).hexdigest()}
             for kind, name in INSTALLERS.items() if (folder / name).is_file()}
    lacking = sorted(set(INSTALLERS) - set(files))
    if lacking:
        raise Incomplete(f"no installer for {', '.join(lacking)}")
    info = {"version": app_version(), "window": window_number(), "files": files}
    (folder / "desktop.json").write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8", newline="\n")
    return [*(folder / f["name"] for f in files.values()), folder / "desktop.json"]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]  # Windows, when it isn't a terminal
    here = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--arch", choices=["x64", "arm64"], default=here)
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--index", type=Path, metavar="DIR")
    args = p.parse_args()
    if args.index:
        index(args.index)
        return
    system = SYSTEMS.get((sys.platform, args.arch))
    if not system:
        sys.exit(f"no desktop app for {sys.platform} {args.arch}")
    prepare(system)
    if not args.prepare:
        package(args.arch)


if __name__ == "__main__":
    main()
