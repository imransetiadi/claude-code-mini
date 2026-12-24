"""Catatan rilis GitHub untuk satu versi: bagian CHANGELOG.md versi itu + cara memasang versi tersebut.

    python tools/release_notes.py v1.0.0            # cetak ke stdout (dipakai tools/release.py)
    python tools/release_notes.py v1.0.0 --check    # hanya cek: tag == VERSION di claude-code-mini.py, ada di CHANGELOG
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "imransetiadi/claude-code-mini"


def script_version() -> str:
    m = re.search(r'^VERSION = "([^"]+)"', (ROOT / "claude-code-mini.py").read_text(encoding="utf-8"), re.M)
    if not m:
        sys.exit("VERSION tidak ditemukan di claude-code-mini.py")
    return m.group(1)


def changelog_section(version: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", text, re.M | re.S)
    if not m or not m.group(1).strip():
        sys.exit(f"CHANGELOG.md belum punya bagian '## [{version}]'")
    return m.group(1).strip()


def notes(tag: str) -> str:
    version = tag[1:] if tag.startswith("v") else tag
    if script_version() != version:
        sys.exit(f"tag {tag} tidak sama dengan VERSION = \"{script_version()}\" di claude-code-mini.py")
    files = f"https://github.com/{REPO}/releases/download/{tag}"
    raw = f"https://raw.githubusercontent.com/{REPO}/{tag}"
    return f"""{changelog_section(version)}

## Install

The app with its own window: open the file for your computer.

| | |
|---|---|
| Windows 10/11 | [codeboy-windows.exe]({files}/codeboy-windows.exe) |
| Mac with Apple silicon | [codeboy-mac-arm64.dmg]({files}/codeboy-mac-arm64.dmg) |
| Mac with Intel | [codeboy-mac-x64.dmg]({files}/codeboy-mac-x64.dmg) |
| Ubuntu, Debian | [codeboy-ubuntu.deb]({files}/codeboy-ubuntu.deb) |
| other Linux | [codeboy-linux.AppImage]({files}/codeboy-linux.AppImage) |

Or for the terminal and the browser, on macOS / Linux (Terminal):

```bash
curl -fsSL https://raw.githubusercontent.com/{REPO}/main/install.sh | bash
```

Windows 11 (PowerShell):

```powershell
irm https://raw.githubusercontent.com/{REPO}/main/install.ps1 | iex
```

Already installed? `codeboy --update` (from 1.9.0 or older: `claude-code-mini --update`). Step by step, screenshots and every option:
[README](https://github.com/{REPO}#readme).

<details><summary>Install exactly this version ({tag})</summary>

```bash
curl -fsSL {raw}/install.sh | CCMINI_REF={tag} bash
```

```powershell
$env:CCMINI_REF = "{tag}"; irm {raw}/install.ps1 | iex
```

Or download `claude-code-mini.py` below and run `python3 claude-code-mini.py --setup` (Windows:
`py claude-code-mini.py --setup`). Note that `--update` moves you to the newest release again. `SHA256SUMS` has the
checksums of the files, for `sha256sum -c SHA256SUMS --ignore-missing`.
</details>

Full history: [CHANGELOG.md](https://github.com/{REPO}/blob/{tag}/CHANGELOG.md)"""


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    text = notes(sys.argv[1])
    print(f"ok: {sys.argv[1]} = VERSION, ada di CHANGELOG.md" if "--check" in sys.argv[2:] else text)


if __name__ == "__main__":
    main()
