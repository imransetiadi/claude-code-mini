"""eslint for the GUI's script and the browser tests: only mistakes (eslint.config.mjs), no style rules.

    python tools/lint_js.py        # needs Node.js; npx downloads eslint the first time

The parts in src/gui/app/ share one function, so a part can't be checked on its own: every name from another part would be
unknown. This checks the joined script and reports each finding in the part it comes from.
"""
import json
import os
import shutil
import subprocess
import sys

import build

ESLINT = "eslint@10.17.0"
JOINED = "src/gui/app/joined.js"  # only a name, for eslint.config.mjs


def where(line: int) -> tuple[str, int]:
    """Line of the joined script -> (part, line in that part)."""
    line -= build.SCRIPT_OPEN.count("\n")
    for part in build.script_parts():
        count = build.read(part).count("\n")
        if line <= count:
            return part.relative_to(build.ROOT).as_posix(), max(line, 1)
        line -= count
    return part.relative_to(build.ROOT).as_posix(), count


def eslint(*args: str, stdin: str | None = None) -> list[dict]:
    npx = shutil.which("npx")
    if not npx:
        sys.exit("npx not found: install Node.js first")
    r = subprocess.run([npx, "--yes", ESLINT, "--format", "json", *args], input=stdin, capture_output=True, text=True,
                       encoding="utf-8", cwd=build.ROOT)
    if r.returncode not in (0, 1):  # 2: eslint itself failed, e.g. a mistake in its configuration
        sys.exit(r.stderr or r.stdout)
    return [m for f in json.loads(r.stdout) for m in f["messages"]]


def main() -> None:
    found = [(*where(m.get("line") or 1), m) for m in eslint("--stdin", "--stdin-filename", JOINED, stdin=build.gui_script())]
    found += [("tests/browser.js", m.get("line") or 1, m) for m in eslint("tests/browser.js")]
    for name, line, m in found:
        text = f"{m['message']} ({m.get('ruleId') or 'syntax'})"
        print(f"{name}:{line}:{m.get('column') or 1}  {text}")
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::error file={name},line={line}::{text}")
    if found:
        sys.exit(1)
    print("ok: no mistakes found by eslint")


if __name__ == "__main__":
    main()
