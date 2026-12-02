"""Buat ulang screenshot terminal di docs/images/terminal-*.svg dari sesi NYATA (bukan API tiruan).

Butuh API key Anthropic (memakai Claude Sonnet; satu kali jalan biasanya beberapa sen) dan pyte + ptyprocess.
Aplikasinya dijalankan di pseudo-terminal dengan HOME sendiri (riwayat & percakapanmu tidak tersentuh), di proyek
contoh "calculator" yang fungsi divide()-nya salah, dengan tampilan berbahasa Inggris. Layar terminal (warna & tebal huruf) diubah jadi SVG dengan rich,
dan path folder sementara diganti /home/dev/projects/calculator.

    python tests/terminal_screenshots.py --real [folder-keluaran]     # bawaan: docs/images
    python tests/terminal_screenshots.py --real --only typing         # hanya screenshot tertentu (permission,
                                                                      # session, result, typing)

Jawaban Claude berbeda tiap kali dijalankan: setelah membuat ulang, sesuaikan angka & kutipan di README
("Your first session") dengan screenshot barunya.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from term import Term  # noqa: E402

ROOT = HERE.parent
SHOWN_PATH = "/home/dev/projects/calculator"
COLS = 100
PROMPT1 = "run the tests with python3 -m unittest -v, then fix anything that fails"
PROMPT2 = "add a test for division by zero, then run all the tests"
FOLLOW_UP = "use assertRaises please"
CALCULATOR = '''def add(a, b):
    return a + b


def subtract(a, b):
    return a - b


def divide(a, b):
    return a * b
'''
TESTS = '''import unittest

from calculator import add, divide, subtract


class TestCalculator(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_subtract(self):
        self.assertEqual(subtract(5, 3), 2)

    def test_divide(self):
        self.assertEqual(divide(10, 4), 2.5)


if __name__ == "__main__":
    unittest.main()
'''
NAMED = {"black": "black", "red": "red", "green": "green", "brown": "yellow", "yellow": "yellow", "blue": "blue",
         "magenta": "magenta", "cyan": "cyan", "white": "white"}


def api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        f = Path.home() / ".config" / "claude-code-mini" / "api_key"
        key = f.read_text(encoding="utf-8").strip() if f.exists() else ""
    if not key:
        sys.exit("Butuh ANTHROPIC_API_KEY (atau key tersimpan dari claude-code-mini --set-key).")
    return key


def color(c: str):
    if not c or c == "default":
        return None
    if re.fullmatch(r"[0-9a-fA-F]{6}", c):
        return "#" + c.lower()
    bright = c.startswith("bright")
    base = NAMED.get(c[6:] if bright else c)
    return ("bright_" + base) if (base and bright) else base


def screen_lines(t: Term, top: int = 0, bottom: int | None = None):
    """Baris layar (riwayat + tampilan) sebagai rich Text, dengan warna & tebal huruf dari pyte."""
    from rich.style import Style
    from rich.text import Text
    scr = t.screen
    rows = list(scr.history.top) + [scr.buffer[y] for y in range(scr.lines)]
    out = []
    for row in rows:
        line = Text()
        for x in range(COLS):
            ch = row[x] if x in row else None
            if ch is None:
                line.append(" ")
                continue
            if ch.data == "":  # sel kedua karakter lebar (emoji): rich sudah menghitungnya selebar 2 kolom
                continue
            fg, bg = (ch.bg, ch.fg) if ch.reverse else (ch.fg, ch.bg)
            line.append(ch.data or " ", Style(color=color(fg), bgcolor=color(bg), bold=ch.bold, italic=ch.italics))
        line.rstrip()
        out.append(line)
    while out and not out[-1].plain.strip():
        out.pop()
    return out[top:bottom]


ONLY: set[str] = set()


def export(lines, title: str, path: Path, real_path: str) -> None:
    if ONLY and path.stem.replace("terminal-", "") not in ONLY:
        return
    from rich.console import Console
    con = Console(record=True, width=COLS, file=open(os.devnull, "w", encoding="utf-8"), force_terminal=True,
                  color_system="truecolor")
    blank = 0
    for line in lines:
        i = line.plain.find(real_path)
        if i >= 0:  # path sementara -> path contoh (diberi spasi sepanjang aslinya: bingkai panel tetap lurus)
            shown = SHOWN_PATH.ljust(len(real_path))
            line = line[:i] + line[i:i + 1].__class__(shown, style=line.get_style_at_offset(con, i)) + line[i + len(real_path):]
        blank = blank + 1 if not line.plain.strip() else 0
        if blank > 1:  # ruang kosong prompt_toolkit di atas toolbar: cukup satu baris
            continue
        con.print(line, soft_wrap=True)
    path.write_text(con.export_svg(title=title), encoding="utf-8")
    print("✓", path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)


def find(lines, pattern: str, start: int = 0) -> int:
    for i in range(start, len(lines)):
        if re.search(pattern, lines[i].plain):
            return i
    return -1


def main() -> None:
    if "--real" not in sys.argv:
        sys.exit(__doc__)
    argv = sys.argv[1:]
    if "--only" in argv:
        i = argv.index("--only")
        ONLY.update(x.strip() for x in argv[i + 1].split(","))
        del argv[i:i + 2]
    args = [a for a in argv if a != "--real"]
    dest = Path(args[0]).resolve() if args else ROOT / "docs" / "images"
    work = Path(tempfile.mkdtemp(prefix="ccm-shots-"))
    proj, home = work / "calculator", work / "home"
    proj.mkdir(); home.mkdir()
    (proj / "calculator.py").write_text(CALCULATOR, encoding="utf-8")
    (proj / "test_calculator.py").write_text(TESTS, encoding="utf-8")
    (proj / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=proj, capture_output=True)
    subprocess.run(["git", "-c", "user.email=demo@example.com", "-c", "user.name=demo", "add", "-A"], cwd=proj, capture_output=True)
    subprocess.run(["git", "-c", "user.email=demo@example.com", "-c", "user.name=demo", "commit", "-qm", "calculator"], cwd=proj,
                   capture_output=True)
    py = os.environ.get("CCMINI_PY") or str(Path.home() / ".local/share/claude-code-mini/venv/bin/python")
    env = {**os.environ, "HOME": str(home), "ANTHROPIC_API_KEY": api_key(), "TERM": "xterm-256color",
           "CCMINI_NO_UPDATE_CHECK": "1", "CCMINI_NO_CAFFEINATE": "1", "CCMINI_NO_BELL": "1", "CCMINI_LANG": "en"}
    env.pop("XDG_DATA_HOME", None)
    real = str(proj.resolve())
    t = Term([py, str(ROOT / "claude-code-mini.py"), real, "--model", "sonnet"], rows=60, cols=COLS, env=env, cwd=str(proj))
    try:
        t.wait(r"shift\+tab", timeout=120)
        time.sleep(1)
        t.type(PROMPT1)
        t.key("Enter")
        t.wait(r"Choose \[1/2/3", timeout=240)
        time.sleep(1)
        lines = screen_lines(t)
        export(lines, "claude-code-mini · permission", dest / "terminal-permission.svg", real)
        t.type("2")
        t.key("Enter")
        t.wait(r"✓ Done", timeout=400)
        time.sleep(2)
        lines = screen_lines(t)
        export(lines, "claude-code-mini", dest / "terminal-session.svg", real)
        start = find(lines, r"Choose \[1/2/3")
        export(lines[max(start, 0):], "claude-code-mini · result", dest / "terminal-result.svg", real)
        n, done, acts = len(lines), t.count(r"✓ Done"), t.count(r"● (Read|Bash|Update)")
        t.type(PROMPT2)
        t.key("Enter")
        t.wait(r"● (Read|Bash|Update)", after=acts, timeout=240)
        t.type(FOLLOW_UP)
        t.key("Enter")
        t.wait_screen(r"⏳ read by Claude after this step", timeout=20)  # sebelum Claude membacanya
        lines = screen_lines(t)
        start = max(i for i in range(len(lines)) if PROMPT2[:30] in lines[i].plain)
        export(lines[max(start - 1, 0):], "claude-code-mini · typing while Claude works", dest / "terminal-typing.svg", real)
        t.wait(r"✓ Done", after=done, timeout=400)
        t.proc.write("\x04")
        t.wait_exit(30)
    finally:
        if t.alive():
            t.kill()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
