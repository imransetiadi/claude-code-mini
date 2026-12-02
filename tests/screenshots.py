"""Buat ulang screenshot GUI di docs/images/ dari sesi demo terskrip.

Tidak butuh API key: mesin Claude Code yang asli dijalankan terhadap tests/fakeapi.py dalam mode skrip
(FAKEAPI_SCRIPT), di proyek contoh "calculator", dengan tampilan berbahasa Inggris (bawaan). Event yang dikirim GUI direkam di tiga momen (izin ditanya,
Claude sedang bekerja dengan pesan susulan menunggu, akhir sesi), lalu diputar ulang di salinan halaman GUI
(EventSource dan fetch diganti rekaman) dan difoto Chrome headless, masing-masing untuk tema gelap dan terang.

Jalankan (macOS/Linux, butuh Google Chrome atau Chromium):
    python tests/screenshots.py [folder-keluaran]        # bawaan: docs/images
Env sama dengan tests/e2e.py (CCMINI_APP, CCMINI_OUT).
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import e2e  # noqa: E402
from e2e import APP, OUT, env  # noqa: E402
from gui import URL_RE, Gui  # noqa: E402

ROOT = HERE.parent
DEMO = OUT / "calculator"
SHOWN_PATH = "/home/dev/projects/calculator"  # path yang tampil di screenshot (bukan folder sementara)
ASK1 = "Add a test for divide() in test_calculator.py, then run the tests"
ASK2 = "Now handle division by zero in divide(), with a test for it"
FOLLOW = "use assertRaises please"

CALCULATOR = '''"""A simple calculator."""


def add(a, b):
    return a + b


def subtract(a, b):
    return a - b


def divide(a, b):
    return a / b
'''
TESTS = '''import unittest

from calculator import add, divide, subtract


class TestCalculator(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_subtract(self):
        self.assertEqual(subtract(5, 3), 2)


if __name__ == "__main__":
    unittest.main()
'''
OLD_TAIL = '''    def test_subtract(self):
        self.assertEqual(subtract(5, 3), 2)
'''
NEW_DIVIDE = OLD_TAIL + '''
    def test_divide(self):
        self.assertEqual(divide(10, 4), 2.5)
'''
OLD_DIVIDE_FN = '''def divide(a, b):
    return a / b
'''
NEW_DIVIDE_FN = '''def divide(a, b):
    if b == 0:
        raise ValueError("cannot divide by zero")
    return a / b
'''
OLD_TEST_DIVIDE = '''    def test_divide(self):
        self.assertEqual(divide(10, 4), 2.5)
'''
NEW_TEST_ZERO = OLD_TEST_DIVIDE + '''
    def test_divide_by_zero(self):
        with self.assertRaises(ValueError):
            divide(1, 0)
'''


def script(py):
    run_tests = {"tool": "Bash", "input": {"command": f"{py} -m unittest -v", "description": "Run all tests"}}
    return [
        {"match": ASK1, "steps": [
            {"tool": "Read", "input": {"file_path": str(DEMO / "test_calculator.py")}},
            {"tool": "Edit", "input": {"file_path": str(DEMO / "test_calculator.py"), "old_string": OLD_TAIL, "new_string": NEW_DIVIDE}},
            run_tests,
            {"text": "I added `test_divide` to `test_calculator.py`, and **all three tests pass**:\n\n"
                     "- `test_add`\n- `test_subtract`\n- `test_divide` (new): `divide(10, 4)` must be `2.5`\n\n"
                     "Run them again any time with:\n\n```bash\npython3 -m unittest -v\n```\n\n"
                     "Note: `divide()` doesn't handle division by zero yet."},
        ]},
        {"match": ASK2, "steps": [
            {"tool": "Read", "input": {"file_path": str(DEMO / "calculator.py")}},
            {"tool": "Edit", "delay": 14, "input": {"file_path": str(DEMO / "calculator.py"), "old_string": OLD_DIVIDE_FN, "new_string": NEW_DIVIDE_FN}},
            {"tool": "Edit", "input": {"file_path": str(DEMO / "test_calculator.py"), "old_string": OLD_TEST_DIVIDE, "new_string": NEW_TEST_ZERO}},
            run_tests,
            {"text": "`divide()` now raises `ValueError` when the divisor is zero, and the new test uses "
                     "`assertRaises` as you asked. **All four tests pass.**"},
        ]},
    ]


class DemoGui(Gui):
    """GUI di proyek contoh, memakai model sonnet (seperti sesi sungguhan), dengan klien SSE dari tests/gui.py."""

    def __init__(self):
        self.proc = subprocess.Popen(APP + [str(DEMO), "--model", "sonnet", "--gui", "--no-browser", "--port", "0"],
                                     env=env(CCMINI_LANG="en"), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.out, self.events = [], []
        threading.Thread(target=self._pump, daemon=True).start()
        end, m = time.time() + 60, None
        while time.time() < end and not m:
            m = URL_RE.search("".join(self.out))
            time.sleep(0.1)
        if not m:
            raise RuntimeError("GUI tidak memberi URL:\n" + "".join(self.out)[-1500:])
        self.port, self.token = int(m.group(1)), m.group(2)
        threading.Thread(target=self._sse, daemon=True).start()
        self.wait(lambda e: e["type"] == "status", 30)


SHIM = """<script>
window.__EV__ = %s; window.__SESS__ = %s;
window.EventSource = function () {
  const es = this; es.readyState = 1; es.close = () => {};
  setTimeout(() => {
    if (es.onopen) es.onopen();
    for (const ev of window.__EV__) es.onmessage({ data: JSON.stringify(ev) });
    es.onmessage({ data: JSON.stringify({ type: "ready" }) });
  }, 0);
};
window.fetch = (u) => Promise.resolve({ ok: true, json: () => Promise.resolve(
  String(u).includes("/api/sessions") ? window.__SESS__ : { ok: true, items: [] }) });
</script>
"""


FONTS: dict = {}  # nama -> woff2 base64, dari GUI_FONTS di claude-code-mini.py


def page(html, events, sessions, theme):
    """Halaman GUI yang memutar ulang rekaman, dengan tema tertentu (tanpa server)."""
    shown = json.dumps(events, ensure_ascii=False).replace(json.dumps(str(DEMO))[1:-1], SHOWN_PATH)
    sess = json.dumps(sessions, ensure_ascii=False).replace(json.dumps(str(DEMO))[1:-1], SHOWN_PATH)
    out = html.replace("__CCM_TOKEN__", '"demo"')
    for name, data in FONTS.items():  # halaman file:// tanpa server: huruf Geist disisipkan langsung
        out = out.replace(f'url("/font/{name}.woff2")', f'url("data:font/woff2;base64,{data}")')
    # tanpa animasi: foto diambil pada keadaan akhir, bukan di tengah animasi masuk
    out = out.replace("</style>", "*, *::before, *::after { animation: none !important; transition: none !important; }\n</style>", 1)
    out = out.replace("<script>\n(() => {", (SHIM % (shown, sess)) + "<script>\n(() => {", 1)
    if theme == "light":  # tema dipaksa lewat sumbernya: localStorage tidak dipakai untuk halaman file://
        out = out.replace('localStorage.getItem("ccmini.theme")||"dark"', '"light"', 1)
        out = out.replace('return THEMES[t] ? t : "dark";', 'return "light";', 1)
    return out


def chrome():
    for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome") or "",
              shutil.which("chromium") or "", shutil.which("chromium-browser") or ""):
        if c and Path(c).exists():
            return c
    sys.exit("Butuh Google Chrome atau Chromium untuk memotret halaman.")


def shoot(html_file, png, height):
    subprocess.run([chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                    f"--window-size=1180,{height}", "--virtual-time-budget=4000", f"--screenshot={png}",
                    html_file.as_uri()], check=True, capture_output=True, timeout=120)


def main():
    dest = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "docs" / "images"
    source = (ROOT / "claude-code-mini.py").read_text(encoding="utf-8")  # halaman GUI diambil dari teks sumbernya
    start = source.index("GUI_HTML = r\'\'\'") + len("GUI_HTML = r\'\'\'")
    gui_html = source[start:source.index("\n\'\'\'\n", start)]
    import ast
    fstart = source.index("GUI_FONTS = {")
    FONTS.update(ast.literal_eval(source[fstart + len("GUI_FONTS = "):source.index("}\n", fstart) + 1]))

    shutil.rmtree(DEMO, ignore_errors=True)  # folder milik skrip ini sendiri
    shutil.rmtree(e2e.APP_HOME / ".claude" / "projects", ignore_errors=True)  # riwayat demo sebelumnya (HOME tes)
    DEMO.mkdir(parents=True)
    (DEMO / "calculator.py").write_text(CALCULATOR, encoding="utf-8")
    (DEMO / "test_calculator.py").write_text(TESTS, encoding="utf-8")
    (DEMO / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")  # seperti proyek sungguhan: .pyc tidak dihitung berubah
    if shutil.which("git"):  # repo sendiri: sidebar menampilkan branch "main", bukan branch repo claude-code-mini
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=DEMO, check=False, capture_output=True)
    script_file = OUT / "demo-script.json"
    script_file.write_text(json.dumps(script("python3"), ensure_ascii=False), encoding="utf-8")
    os.environ["FAKEAPI_SCRIPT"] = str(script_file)
    fake = e2e.start_fake()
    g = None
    scenes = {}

    def snap(name):
        time.sleep(1.0)  # status terakhir ikut terekam
        scenes[name] = (list(g.events), g.api("sessions", {}))

    try:
        g = DemoGui()
        m = g.mark()
        g.api("send", {"text": ASK1})
        ask = g.wait(lambda e: e["type"] == "ask" and e.get("kind") == "permission", 120, m)
        snap("permission")
        g.api("answer", {"id": ask["id"], "value": "always"})
        g.turn_done(m)

        m = g.mark()
        g.api("send", {"text": ASK2})
        g.wait(lambda e: e["type"] == "tool_result", 120, m)  # Read selesai; langkah berikutnya sengaja lambat
        time.sleep(1.5)
        g.api("send", {"text": FOLLOW})
        g.wait(lambda e: e["type"] == "status" and e.get("pending"), 30, m)
        snap("typing")
        g.turn_done(m, timeout=180)
        snap("session")
    finally:
        if g is not None:
            g.proc.terminate()
        fake.terminate()

    work = OUT / "shots"
    work.mkdir(exist_ok=True)
    dest.mkdir(parents=True, exist_ok=True)
    for name, height in (("permission", 700), ("typing", 900), ("session", 1100)):
        events, sessions = scenes[name]
        for theme, suffix in (("light", ""), ("dark", "-dark")):
            html_file = work / f"gui-{name}{suffix}.html"
            html_file.write_text(page(gui_html, events, sessions, theme), encoding="utf-8")
            png = dest / f"gui-{name}{suffix}.png"
            shoot(html_file, png, height)
            print(f"✓ {png.relative_to(ROOT) if png.is_relative_to(ROOT) else png}")


if __name__ == "__main__":
    main()
