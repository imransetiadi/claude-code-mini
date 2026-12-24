"""Tes end-to-end claude-code-mini: mesin Claude Code asli + API tiruan (fakeapi.py), tanpa API key dan tanpa biaya.

Mencakup --setup (perintah claude-code-mini), mode -p (exit code, output UTF-8, izin tanpa terminal, Ctrl+C/Esc)
dan tampilan interaktif yang dijalankan di pseudo-terminal (term.py): izin, mengetik saat Claude bekerja, Esc,
Shift+Tab, !command, @file, keluar. Jalan di Windows, Linux, dan macOS (CI: .github/workflows/tests.yml).

    python tests/e2e.py            # semua tes (jalankan setelah `claude-code-mini.py --setup`)
    python tests/e2e.py --nogit    # Windows tanpa Git Bash: Claude harus memakai tool PowerShell
Butuh: pyte + ptyprocess (Linux/macOS) atau pyte + pywinpty (Windows).
Env:
    CCMINI_APP   perintah aplikasi sebagai JSON list (bawaan: ~/.local/bin/claude-code-mini[.exe]; tes --setup
                 dilewati kalau diisi)
    CCMINI_OUT   folder log dan repo tes (bawaan: ./test-out)
Aplikasi dijalankan dengan HOME (Windows: USERPROFILE) di dalam folder log, jadi riwayat ketikan dan percakapan
asli tidak tersentuh.
"""
import base64
import contextlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fakejev import start_jev  # noqa: E402
from term import Term  # noqa: E402

WIN = os.name == "nt"
for _s in (sys.stdout, sys.stderr):  # runner Windows: cp1252, tidak bisa mencetak ✓ / ⏹
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
OUT = Path(os.environ.get("CCMINI_OUT") or Path.cwd() / "test-out").resolve()
OUT.mkdir(parents=True, exist_ok=True)
LAUNCHER = Path.home() / ".local" / "bin" / ("claude-code-mini.exe" if WIN else "claude-code-mini")
APP = json.loads(os.environ["CCMINI_APP"]) if os.environ.get("CCMINI_APP") else [str(LAUNCHER)]
REPO = OUT / "repo"
APP_HOME = OUT / "home"  # HOME untuk aplikasi: riwayat ketikan & percakapan tes tidak bercampur dengan yang asli
APP_HOME.mkdir(parents=True, exist_ok=True)
PY = "python" if WIN else "python3"  # untuk command yang butuh izin (echo diizinkan otomatis oleh Claude Code)
fails: list[str] = []
results: list[str] = []


def check(name, cond, info=""):
    line = ("ok   " if cond else "FAIL ") + name + (f"  [{info}]" if info and not cond else "")
    print(line, flush=True)
    results.append(line)
    if not cond:
        fails.append(name)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


PORT = free_port()


def start_fake():
    p = subprocess.Popen([sys.executable, str(HERE / "fakeapi.py"), str(PORT), str(OUT / "fakeapi.log")],
                         stdout=subprocess.DEVNULL, stderr=open(OUT / "fakeapi.err", "w"))
    for _ in range(100):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", PORT)) == 0:
                return p
        time.sleep(0.1)
    raise RuntimeError("fakeapi tidak jalan")


def env(isolate=True, **extra):
    e = dict(os.environ)
    e.update(ANTHROPIC_API_KEY="sk-ant-fake-test-key", ANTHROPIC_BASE_URL=f"http://127.0.0.1:{PORT}",
             CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", CCMINI_NO_CAFFEINATE="1", TERM="xterm-256color",
             CCMINI_CLIPBOARD="osc52",  # /copy tidak menyentuh clipboard asli komputer; hasilnya dibaca dari log PTY
             CCMINI_LANG="id",  # tes lama memeriksa teks Indonesia; tes bahasa Inggris memakai lang="en"
             PYTHONIOENCODING="")
    e.pop("PYTHONIOENCODING")
    if isolate:
        e["USERPROFILE" if WIN else "HOME"] = str(APP_HOME)
    for k, v in extra.items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    return e


def run_p(prompt, *args, extra_env=None, timeout=180):
    r = subprocess.run(APP + [str(REPO), "--model", "haiku", *args, "-p", prompt], env=env(**(extra_env or {})),
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    return r.returncode, out


def told_to_plan(marker):
    """Whether the requests that answered a message with this text carried the app's advice on plans (59_plan.py)."""
    rows = [json.loads(x) for x in (OUT / "fakeapi.log").read_text(encoding="utf-8").splitlines() if marker in x]
    return {r["plan_prompt"] for r in rows if marker in r.get("last_user", "") and r.get("tools")}


def make_repo():
    REPO.mkdir(parents=True, exist_ok=True)
    (REPO / "halo.py").write_text('def halo():\n    return "halo"\n', encoding="utf-8")
    try:
        subprocess.run(["git", "init", "-q"], cwd=REPO, capture_output=True)
    except OSError:  # tes tanpa Git
        pass


SLEEP = r"(Bash\(sleep \d\)|PowerShell\(Start-Sleep -Seconds \d\))"


# ---------------------------------------------------------------- setup
def test_setup():
    if os.environ.get("CCMINI_APP"):  # aplikasi dijalankan dengan perintah lain, bukan launcher hasil --setup
        return
    e = dict(os.environ, CCMINI_LANG="id")  # HOME asli (tempat launcher dipasang); teks yang dicek berbahasa Indonesia
    check("S1 perintah claude-code-mini ada setelah --setup", LAUNCHER.is_file(), str(LAUNCHER))
    r = subprocess.run([str(LAUNCHER), "--help"], env=e, capture_output=True, timeout=120)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    check("S2 claude-code-mini --help", r.returncode == 0 and "usage: claude-code-mini" in out, out[-300:])
    # --setup lewat perintahnya sendiri. Windows: .exe yang sedang jalan harus bisa diganti, pip tidak boleh terkunci
    r = subprocess.run([str(LAUNCHER), "--setup"], env=e, capture_output=True, timeout=900)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    (OUT / "setup2.txt").write_text(out, encoding="utf-8")
    check("S3 claude-code-mini --setup lewat perintahnya sendiri",
          r.returncode == 0 and "Perintah claude-code-mini dibuat" in out and LAUNCHER.is_file(), out[-600:])
    if WIN:
        check("S4 pesan setup Windows (mesin, shell, PATH/key)",
              "Mesin Claude Code" in out and ("Git Bash" in out or "PowerShell" in out), out[-600:])
    r = subprocess.run([str(LAUNCHER), "--help"], env=e, capture_output=True, timeout=120)
    check("S5 perintah hasil setup ulang jalan", r.returncode == 0)


# ---------------------------------------------------------------- penjaga command berbahaya (/guard, dari jcode)
def test_guard():
    rc, out = run_p("[[sh:git reset --hard]]", "--yolo")
    (OUT / "guard1.txt").write_text(out, encoding="utf-8")
    check("G1 -p --yolo: command berbahaya tetap diblokir tanpa terminal (Claude diberi tahu, lalu selesai)",
          "Command berbahaya diblokir" in out and "git reset --hard" in out and "SELESAI" in out, f"rc={rc} {out[-600:]}")
    rc, out = run_p("[[sh:git reset --hard]]", "--yolo", "--no-guard")
    (OUT / "guard2.txt").write_text(out, encoding="utf-8")
    check("G2 --no-guard: penjaga mati, command dijalankan", "diblokir" not in out and "SELESAI" in out, f"rc={rc} {out[-600:]}")


def test_jev():
    """Jev (/jev): with the real engine in --yolo, a command that the guard's list doesn't know."""
    log = OUT / "fakejev.log"
    log.unlink(missing_ok=True)
    jev = dict(TYPESAFE_API_KEY="fake-typesafe-key-0001", TYPESAFE_BASE_URL=start_jev(log=log))
    cmd = f'[[sh:{PY} -c "print(97531)  # npm publish"]]'
    rc, out = run_p(cmd, "--yolo", extra_env=jev)
    check("JE1 a key alone changes nothing: Jev is off", "Jev" not in out and "SELESAI" in out and not log.exists(), f"rc={rc} {out[-600:]}")
    rc, out = run_p(cmd, "--yolo", extra_env={**jev, "CCMINI_JEV": "on"})
    sent = log.read_text(encoding="utf-8") if log.exists() else ""
    check("JE2 on: the command is blocked when nobody can answer, and Claude goes on", "Command diblokir karena Jev ragu" in out and "CCMINI_JEV=off" in out
          and "SELESAI" in out and "97531" in sent, f"rc={rc} {out[-600:]} {sent[-300:]}")
    rc, out = run_p(cmd, "--yolo", extra_env={**jev, "CCMINI_JEV": "on", "TYPESAFE_BASE_URL": "http://127.0.0.1:9"})
    check("JE3 Jev can't be reached: said, and the command runs as without Jev", "Jev tidak bisa dihubungi" in out and "diblokir" not in out and "SELESAI" in out,
          f"rc={rc} {out[-600:]}")


# ---------------------------------------------------------------- yang boleh tanpa izin, batas biaya, error API
def test_outside_project():
    """Membaca di folder proyek jalan tanpa tanya; di luar proyek dan membuka halaman web butuh izin (di sini tanpa
    terminal, jadi ditolak) dan isinya tidak pernah sampai ke Claude."""
    outside = OUT / "luar"
    outside.mkdir(exist_ok=True)
    (outside / "rahasia.txt").write_text("ISI-RAHASIA-LUAR\n", encoding="utf-8")
    api_log = OUT / "fakeapi.log"

    def ask(prompt):
        start = api_log.stat().st_size if api_log.exists() else 0
        rc, out = run_p(prompt, "--mode", "default")
        with api_log.open("rb") as f:
            f.seek(start)
            return rc, out, f.read().decode("utf-8", "replace")

    rc, out, sent = ask(f"[[read:{REPO / 'halo.py'}]]")
    check("L1 baca file di folder proyek: tanpa tanya", rc == 0 and "DIBACA" in out and "def halo" in sent, f"rc={rc} {out[-500:]}")
    rc, out, sent = ask(f"[[grep:{REPO}]]")
    check("L2 cari di folder proyek: tanpa tanya", rc == 0 and ("DICARI" in out and "def halo" in sent or "TANPA GREP" in out),
          f"rc={rc} {out[-500:]}")
    rc, out, sent = ask(f"[[read:{outside / 'rahasia.txt'}]]")
    check("L3 baca file di luar proyek: butuh izin, isinya tidak terkirim",
          rc == 1 and "tidak ada terminal" in out and "ISI-RAHASIA-LUAR" not in sent, f"rc={rc} {out[-500:]}")
    rc, out, sent = ask(f"[[grep:{outside}]]")
    check("L4 cari di luar proyek: butuh izin, isinya tidak terkirim",
          ("tidak ada terminal" in out or "TANPA GREP" in out) and "ISI-RAHASIA-LUAR" not in sent, f"rc={rc} {out[-500:]}")
    rc, out, sent = ask(f"[[fetch:http://127.0.0.1:{PORT}/bocor?x=1]]")
    check("L5 membuka halaman web: butuh izin, alamatnya tidak dibuka", rc == 1 and "tidak ada terminal" in out and "/bocor" not in
          "".join(line for line in sent.splitlines() if '"method": "GET"' in line), f"rc={rc} {out[-500:]}")


def test_budget_and_errors():
    """Batas harian berlaku di tengah giliran (-p), dan error API memberi langkah berikutnya."""
    home = OUT / "home-batas"  # catatan biaya sendiri: tes lain tidak ikut dihitung
    home.mkdir(exist_ok=True)
    extra = {"USERPROFILE" if WIN else "HOME": str(home), "XDG_DATA_HOME": None, "CCMINI_BUDGET_DAY": "0.05"}
    rc, out = run_p("[[sleep:1:12]]", "--yolo", "--model", "opus", extra_env=extra)
    (OUT / "batas.txt").write_text(out, encoding="utf-8")
    steps = len(re.findall(SLEEP, out))
    check("L6 batas harian habis di tengah giliran: berhenti sebelum semua langkah selesai, exit 1 + alasannya",
          rc == 1 and 1 <= steps < 8 and "Berhenti: Batas $0.05" in out and "SELESAI" not in out, f"rc={rc} steps={steps} {out[-600:]}")
    rc, out = run_p("[[say:masih-jalan]]", extra_env=extra)
    check("L7 pesan berikutnya ditolak sampai batasnya diubah", rc == 1 and "masih-jalan" not in out and "/budget day" in out,
          f"rc={rc} {out[-400:]}")
    cases = {"401": "--set-key", "402": "masalah pembayaran", "credit": "Saldo akun Anthropic-mu habis", "403": "tidak punya izin untuk ini",
             "grant": "tidak punya izin untuk model ini", "404": "/model sonnet", "retention": "/model opus 5.5",
             "spend": "spending/rate-limits", "own": "spending/spend-limits", "workspace": "settings/workspaces"}
    with ThreadPoolExecutor(3) as pool:
        for (code, words), (rc, out) in zip(cases.items(), pool.map(lambda c: run_p(f"[[err:{c}]]"), cases), strict=True):
            flat = " ".join(out.split())
            stopped = "Berhenti (kena limit)" if code in ("spend", "own", "workspace") else "Berhenti (error API)"
            check(f"L8 error API {code}: satu baris error, lalu langkah berikutnya", rc == 1 and stopped in flat and words in flat.split("→")[1]
                  and flat.count("Error dari API: ") == 1 and "unknown" not in flat and "(success)" not in flat, f"rc={rc} {out[-700:]}")
    r = subprocess.run(APP + [str(REPO), "--model", "haiku", "-p", "[[err:credit]]", "--output-format", "json"], env=env(),
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
    check("L8b --output-format json: alasannya ada di \"error\"", r.returncode == 1
          and "Saldo akun Anthropic-mu habis" in json.loads(r.stdout)["error"], r.stdout.decode("utf-8", "replace")[-500:])
    rc, out = run_p("[[drop:4]]")
    check("L9 koneksi putus: diberi tahu sekali bahwa Claude mencoba lagi, lalu jawabannya tetap datang",
          rc == 0 and out.count("API Claude tidak bisa dihubungi.") == 1 and "TERSAMBUNG LAGI" in out, f"rc={rc} {out[-600:]}")


# ---------------------------------------------------------------- mode -p
def test_print_mode():
    rc, out = run_p("tes [[sh:echo halo-p]]", "--yolo")
    (OUT / "p1.txt").write_text(out, encoding="utf-8")
    check("P1 -p tool shell + jawaban, exit 0", rc == 0 and "halo-p" in out and "SELESAI" in out, f"rc={rc} {out[-400:]}")
    check("P1b -p: no advice on plans, nobody would see one", told_to_plan("halo-p") == {False}, repr(told_to_plan("halo-p")))
    rc, out = run_p(f'[[sh:{PY} -c "print(5)"]]')
    (OUT / "p2.txt").write_text(out, encoding="utf-8")
    check("P2 -p izin tanpa terminal -> exit 1", rc == 1 and "tidak ada terminal" in out, f"rc={rc} {out[-400:]}")
    rc, out = run_p("[[say:✓ héllo 🎯 selesai]]")
    (OUT / "p3.txt").write_text(out, encoding="utf-8")
    check("P3 -p output Unicode ke pipe (UTF-8)", rc == 0 and "✓ héllo 🎯 selesai" in out, f"rc={rc} {out[-300:]}")
    rc, out = run_p("[[say:x]]", extra_env={"ANTHROPIC_API_KEY": None})
    check("P4 tanpa API key -> exit 1 + petunjuk",
          rc == 1 and "ANTHROPIC_API_KEY belum di-set" in out and "--set-key" in out,
          f"rc={rc} {out[-400:]}")
    if WIN:
        rc, out = run_p("[[ps:Write-Output hai-ps]]", "--yolo", extra_env={"CLAUDE_CODE_USE_POWERSHELL_TOOL": "1"})
        (OUT / "p5.txt").write_text(out, encoding="utf-8")
        check("P5 tool PowerShell tampil seperti Bash", rc == 0 and "PowerShell(Write-Output hai-ps)" in out
              and "hai-ps" in out.split("PowerShell(Write-Output hai-ps)")[-1], f"rc={rc} {out[-500:]}")
    if WIN:
        # Dijalankan langsung dari folder clone dengan Python sistem: script menjalankan ulang dirinya di venv sebagai
        # proses anak (os.execv tidak bisa di Windows). Exit code harus diteruskan; pencegah sleep ikut aktif di sini.
        script = str(HERE.parent / "claude-code-mini.py")
        e = env(isolate=False, CCMINI_NO_CAFFEINATE=None)  # butuh venv di HOME asli
        r = subprocess.run([sys.executable, script, str(REPO), "--model", "haiku", "-p", "[[say:lewat-venv]]"], env=e,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
        out = (r.stdout + r.stderr).decode("utf-8", "replace")
        check("P8 py claude-code-mini.py -> jalan ulang di venv, exit 0", r.returncode == 0 and "lewat-venv" in out,
              f"rc={r.returncode} {out[-400:]}")
        r = subprocess.run([sys.executable, script, str(REPO), "-p", "[[say:x]]"], env=env(False, ANTHROPIC_API_KEY=None),
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
        check("P9 exit code dari proses venv diteruskan (tanpa key -> 1)", r.returncode == 1, f"rc={r.returncode}")
    # percakapan lanjutan (-c): biaya lama yang dipulihkan mesin bukan pengeluaran run ini
    run_p("[[say:biaya-satu]]")
    rc, out = run_p("[[say:biaya-dua]]", "-c")
    (OUT / "p10.txt").write_text(out, encoding="utf-8")
    m = re.search(r"biaya:\s*\$([\d.]+)\s*·\s*total\s+sesi:\s*\$([\d.]+)", out)
    check("P10 -c: biaya lama tidak dihitung lagi (satu baris Selesai, total sesi = biaya giliran)",
          rc == 0 and out.count("Selesai") == 1 and m is not None and m.group(1) == m.group(2) and float(m.group(1)) > 0,
          f"rc={rc} {out[-500:]}")
    # Ctrl+C dan Esc di mode -p (butuh terminal): exit 130
    for name, keyname in (("P6 -p Ctrl+C -> exit 130", "C-c"), ("P7 -p Esc -> exit 130", "Escape")):
        t = Term(APP + [str(REPO), "--model", "haiku", "--yolo", "-p", "[[sleep:4:3]]"], env=env(),
                 log=str(OUT / f"{name[:2]}.raw"))
        try:
            t.wait(SLEEP, timeout=90)
            time.sleep(1.0)
            t.key(keyname)
            ended = t.wait_exit(40)
            code = t.exitstatus()
            hist = t.history()
            check(name, ended and code == 130 and "Dihentikan oleh user" in hist, f"ended={ended} code={code}\n{t.screen_text()[-500:]}")
        except Exception as e:
            check(name, False, str(e)[-500:])
        finally:
            (OUT / f"{name[:2]}.screen.txt").write_text(t.history(), encoding="utf-8")
            t.kill()


# ---------------------------------------------------------------- interaktif
def test_interactive():
    t = Term(APP + [str(REPO), "--model", "haiku"], env=env(), log=str(OUT / "tui.raw"))
    try:
        t.wait(r"shift\+tab", timeout=90)
        time.sleep(1.0)
        check("I1 prompt + toolbar tampil", t.has(r"(?m)^›") and t.has(r"shift\+tab"), t.screen_text()[-300:])

        t.type("[[sh:echo halo-tui]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", timeout=90)
        check("I2 tool shell + jawaban", t.count(r"halo-tui") >= 2 and t.count("SELESAI") >= 1, t.screen_text()[-600:])
        check("I2b baris 'Terhubung'", t.count(r"Terhubung · model") == 1)

        n = t.count(r"✓ Selesai")
        t.type(f'[[sh:{PY} -c "print(12345)"]]')
        t.key("Enter")
        t.wait(r"Claude minta izin", timeout=90)
        time.sleep(0.5)
        t.type("1")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        check("I3 panel izin -> jawab 1 -> command jalan", t.count(r"12345") >= 2, t.screen_text()[-600:])

        nperm = t.count(r"Claude minta izin")
        t.type(f'[[sh:{PY} -c "print(67890)"]]')
        t.key("Enter")
        t.wait(r"Claude minta izin", after=nperm, timeout=90)
        time.sleep(0.8)
        t.key("C-c")
        t.wait(r"dibatalkan \(Ctrl\+C\)", timeout=30)
        t.wait(r"Dihentikan oleh user", timeout=60)
        time.sleep(1.0)
        n = t.count(r"✓ Selesai")
        t.type("[[say:masih-hidup]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        hist = t.history()
        check("I4 Ctrl+C di pertanyaan izin: dibatalkan, mesin Claude tetap hidup",
              "masih-hidup" in hist and "Menyambung ulang" not in hist and "koneksi tertutup" not in hist,
              t.screen_text()[-600:])

        # pesan susulan saat Claude bekerja
        n, ns = t.count(r"✓ Selesai"), t.count(SLEEP)
        t.type("[[sleep:3:3]]")
        t.key("Enter")
        t.wait(SLEEP, after=ns, timeout=90)
        try:  # prompt + toolbar digambar ulang sesaat setelah output tool dicetak di atasnya
            t.wait_screen(r"esc untuk berhenti", timeout=10)
            check("I5a spinner di toolbar saat bekerja", True)
        except TimeoutError as e:
            check("I5a spinner di toolbar saat bekerja", False, str(e)[-400:])
        t.type("[[say:42]]")
        t.key("Enter")
        t.wait(r"› \[\[say:42\]\]", timeout=60)
        t.wait(r"✓ Selesai", after=n, timeout=90)
        time.sleep(0.8)
        hist = t.history()
        check("I5b pesan susulan dibaca Claude, satu giliran", "42" in hist.split("› [[say:42]]")[-1]
              and t.count(r"✓ Selesai") == n + 1, t.screen_text()[-600:])

        # /cost langsung saat bekerja, lalu Esc
        nd, ns = t.count(r"Dihentikan oleh user"), t.count(SLEEP)
        t.type("[[sleep:3:3]]")
        t.key("Enter")
        t.wait(SLEEP, after=ns, timeout=90)
        t.type("/cost")
        t.key("Enter")
        t.wait(r"Total biaya sesi ini", timeout=30)
        try:  # seperti I5a: toolbar digambar ulang sesaat setelah hasil /cost dicetak di atasnya
            t.wait_screen(r"esc untuk berhenti", timeout=5)
            check("I6 /cost langsung dijalankan saat Claude bekerja", True)
        except TimeoutError as e:
            check("I6 /cost langsung dijalankan saat Claude bekerja", False, str(e)[-400:])
        t.key("Escape")
        t.wait(r"Menghentikan Claude", timeout=30)
        t.wait(r"Dihentikan oleh user", after=nd, timeout=60)
        check("I7 Esc menghentikan Claude", True)
        time.sleep(1.0)

        # !command lewat shell lokal
        if WIN:
            t.type('!Write-Output "halo shell"; Write-Output "héllo ✓"')
        else:
            t.type('!echo "halo shell"; echo "héllo ✓"')
        t.key("Enter")
        t.wait(r"⎿ halo shell", timeout=60)
        time.sleep(0.5)
        check("I8 !command (PowerShell di Windows), kutip & UTF-8 utuh", t.count(r"héllo ✓") >= 2, t.screen_text()[-400:])

        # @file
        n = t.count(r"✓ Selesai")
        t.type("lihat @halo.py [[say:ok-file]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        check("I9 @file dilampirkan", t.count(r"Melampirkan @halo\.py") >= 1 and t.count("ok-file") >= 2,
              t.screen_text()[-400:])

        # /copy: label "📋 /copy N" di bawah blok kode; /copy N -> OSC 52 ke terminal + teks polos untuk diblok mouse
        n = t.count(r"✓ Selesai")
        t.type("[[say:Jalankan:\\n```bash\\necho salin-ini\\n```]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        label = re.search(r"📋 /copy (\d+)", t.history())
        time.sleep(0.5)
        t.type(f"/copy {label.group(1) if label else 1}")
        t.key("Enter")
        try:
            t.wait(r"dikirim ke clipboard lewat terminal", timeout=20)
            t.wait(r"(?m)^echo salin-ini$", timeout=10)  # teks polos tanpa bingkai/padding blok kode
            raw = (OUT / "tui.raw").read_text(encoding="utf-8", errors="replace")
            osc = "\x1b]52;c;" + base64.b64encode(b"echo salin-ini").decode() in raw
            # ConPTY di Windows bisa menelan OSC 52; di sana cukup pesan + teks polosnya
            check("I13 /copy N: label di bawah blok kode, OSC 52 + teks polos", label is not None and (osc or WIN),
                  f"label={bool(label)} osc={osc}")
        except TimeoutError as e:
            check("I13 /copy N: label di bawah blok kode, OSC 52 + teks polos", False, str(e)[-500:])

        # Shift+Tab mengganti mode izin, Ctrl+C sekali di prompt kosong = peringatan
        time.sleep(1.0)
        t.key("BTab")
        try:
            t.wait_screen(r"plan mode", timeout=10)
            t.key("BTab")
            t.wait_screen(r"tanya dulu sebelum edit", timeout=10)
            t.key("BTab")
            t.wait_screen(r"auto-terima edit", timeout=10)
            check("I11 Shift+Tab mengganti mode izin", True)
        except TimeoutError as e:
            check("I11 Shift+Tab mengganti mode izin", False, str(e)[-400:])
        t.key("C-c")
        try:
            t.wait(r"tekan Ctrl\+C sekali lagi untuk keluar", timeout=10)
            check("I12 Ctrl+C di prompt: peringatan, belum keluar", t.alive())
        except TimeoutError as e:
            check("I12 Ctrl+C di prompt: peringatan, belum keluar", False, str(e)[-400:])

        # keluar
        time.sleep(2.5)  # lewat jendela 2 detik Ctrl+C ganda
        t.key("C-d")
        ended = t.wait_exit(30)
        hist = t.history()
        check("I10 Ctrl+D keluar (exit 0) + petunjuk --resume", ended and t.exitstatus() == 0
              and "Lanjutkan nanti dengan" in hist, f"ended={ended} code={t.exitstatus()} {t.screen_text()[-300:]}")
    except Exception as e:
        check("interaktif (exception)", False, str(e)[-1500:])
    finally:
        (OUT / "tui.screen.txt").write_text(t.history(), encoding="utf-8")
        t.kill()


ASK = "[[ask:Pakai database apa?|Postgres|SQLite||*Fitur apa saja?|Login|Export|Cari]]"


def test_questions():
    """AskUserQuestion: Claude bertanya pilihan ganda; jawabannya sampai ke Claude (dilihat dari tool_result)."""
    t = Term(APP + [str(REPO), "--model", "haiku"], env=env(), log=str(OUT / "tui-ask.raw"))
    try:
        t.wait(r"shift\+tab", timeout=90)
        time.sleep(1.0)
        t.type(ASK)
        t.key("Enter")
        t.wait(r"Pakai database apa\?", timeout=90)
        t.wait(r"Jawab", timeout=30)
        time.sleep(0.5)
        check("Q1 panel pertanyaan: pilihan bernomor + Lainnya",
              t.has(r"1\. Postgres") and t.has(r"2\. SQLite") and t.has(r"3\. Lainnya"), t.screen_text()[-800:])
        t.type("2")
        t.key("Enter")
        t.wait(r"Fitur apa saja\?", timeout=30)
        t.wait(r"boleh beberapa", timeout=30)
        time.sleep(0.5)
        t.type("1,3")
        t.key("Enter")
        t.wait(r"JAWABAN:", timeout=90)
        t.wait(r"✓ Selesai", timeout=60)
        hist = t.history()
        got = hist[hist.find("JAWABAN:"):][:600]
        check("Q2 jawaban (satu pilihan + pilih banyak) sampai ke Claude",
              "SQLite" in got and "Login, Cari" in got and "Postgres" not in got and "Export" not in got, got)
        n, nj = t.count(r"✓ Selesai"), t.count(r"Jawab \[")
        t.type("[[ask:Nama proyeknya?|alpha|beta]]")
        t.key("Enter")
        t.wait(r"Nama proyeknya\?", timeout=90)
        t.wait(r"Jawab \[", after=nj, timeout=30)
        time.sleep(0.5)
        t.type("Kalkulator Pajak")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        hist = t.history()
        got = hist[hist.rfind("JAWABAN:"):][:400]
        check("Q3 jawaban yang diketik sendiri (huruf besar tetap)", "Kalkulator Pajak" in got, got)

        # /effort: diganti di tengah sesi (tanpa restart), terlihat di permintaan ke API
        t.type("/effort high")
        t.key("Enter")
        t.wait(r"Effort diganti ke high", timeout=30)
        log = OUT / "fakeapi.log"
        start = len(log.read_text(encoding="utf-8").splitlines())
        n = t.count(r"✓ Selesai")
        t.type("[[say:effort-tinggi]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        efforts = [json.loads(x).get("effort") for x in log.read_text(encoding="utf-8").splitlines()[start:]
                   if '"effort"' in x]
        check("Q5 /effort high: permintaan berikutnya ke API memakai effort high", efforts and set(efforts) == {"high"},
              repr(efforts))

        check("Q7 in a conversation Claude is told when to make a plan", told_to_plan("effort-tinggi") == {True}, repr(told_to_plan("effort-tinggi")))

        # /export: percakapan ke file Markdown di folder proyek
        out_md = REPO / "ekspor-tes.md"
        if out_md.exists():
            out_md.unlink()
        t.type("/export ekspor-tes.md")
        t.key("Enter")
        t.wait(r"Percakapan disimpan ke ekspor-tes\.md", timeout=30)
        md = out_md.read_text(encoding="utf-8") if out_md.exists() else ""
        check("Q6 /export: Markdown berisi pesan user, jawaban Claude, pertanyaan + jawabannya",
              "## 🧑 Kamu" in md and "## ✻ Claude" in md and "effort-tinggi" in md and "Pertanyaan" in md
              and "Kalkulator Pajak" in md, md[-800:])
    finally:
        t.kill()
    rc, out = run_p(ASK)
    check("Q4 -p tanpa terminal: Claude diminta memutuskan sendiri, tidak macet", rc == 0 and "JAWABAN:" in out
          and "Claude bertanya" in out and "Pilih sendiri" in out, f"rc={rc} {out[-600:]}")


def tiny_png():
    import struct
    import zlib

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    raw = b"".join(b"\x00" + bytes((0, 229, 255)) * 8 for _ in range(6))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 6, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def test_paste_and_tools():
    """Tempel gambar (Ctrl+V), file diseret ke terminal, path di awal pesan, /mode yang ditolak mesin, /cost, /mcp,
    /model, lalu --version / --doctor / -p kosong / --resume yang salah."""
    clip_img = OUT / "clipboard.png"
    clip_img.write_bytes(tiny_png())
    desk = OUT / "desk top"
    desk.mkdir(exist_ok=True)
    (desk / "foto uji.png").write_bytes(tiny_png())
    # "clipboard" dibaca dari file ini; clipboard asli komputer tidak pernah disentuh
    t = Term(APP + [str(REPO), "--model", "haiku"], env=env(CCMINI_CLIPBOARD_IMAGE=str(clip_img)), log=str(OUT / "tui-paste.raw"))
    try:
        t.wait(r"shift\+tab", timeout=90)
        time.sleep(1.0)
        t.key("C-v")
        t.wait(r"\[Gambar #1\] ditempel dari clipboard", timeout=30)
        t.type("lihat ini [[readatt:]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", timeout=90)
        hist = t.history()
        check("V1 Ctrl+V: gambar di clipboard jadi [Gambar #1], dibaca Claude tanpa pertanyaan izin",
              "Melampirkan tempel-" in hist and "DIBACA" in hist and "Claude minta izin" not in hist and "📎 tempel-" in hist,
              hist[-900:])
        if not WIN:  # bracketed paste (file diseret ke jendela terminal) tidak lewat ConPTY di tes
            n = t.count(r"✓ Selesai")
            t.type("\x1b[200~" + str(desk).replace(" ", "\\ ") + "/foto\\ uji.png" + "\x1b[201~")
            t.wait(r"\[Gambar #2\]: foto uji\.png dilampirkan", timeout=30)
            t.type("dan ini [[readatt:]]")
            t.key("Enter")
            t.wait(r"✓ Selesai", after=n, timeout=90)
            hist = t.history()
            check("V2 file gambar diseret ke terminal (nama ber-spasi): jadi lampiran dan dibaca",
                  "Melampirkan foto uji.png" in hist and hist.count("DIBACA") >= 2 and "Claude minta izin" not in hist, hist[-900:])

        n = t.count(r"✓ Selesai")
        t.type(f"{REPO / 'catatan.txt'} [[say:pesan-diawali-path]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        hist = t.history()
        check("V3 pesan yang diawali path absolut dikirim ke Claude, bukan 'Perintah tidak dikenal'",
              hist.count("pesan-diawali-path") >= 2 and "Perintah tidak dikenal" not in hist, hist[-600:])

        t.type("/mode bypassPermissions")
        t.key("Enter")
        t.wait(r"/mode gagal", timeout=30)
        n = t.count(r"✓ Selesai")
        t.type("[[say:masih-hidup-setelah-mode]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        hist = t.history()
        check("V4 /mode yang ditolak mesin Claude: pesan error, sesi tetap hidup",
              "masih-hidup-setelah-mode" in hist and "Traceback" not in hist and "Mode izin diganti ke bypassPermissions" not in hist,
              hist[-700:])

        t.type("/cost")
        t.key("Enter")
        t.wait(r"Di komputer ini:", timeout=30)
        t.type("/mcp")
        t.key("Enter")
        t.wait(r"Belum ada server MCP", timeout=30)
        t.type("/model")
        t.key("Enter")
        t.wait(r"Ganti dengan /model", timeout=30)
        time.sleep(0.5)
        hist = t.history()
        check("V5 /cost merangkum hari ini/7 hari/30 hari, /mcp tanpa server, /model berisi daftar + harga dari mesin",
              "hari ini $" in hist and "30 hari $" in hist and "per Mtok" in hist and "claude-sonnet" in hist, hist[-900:])
    finally:
        t.kill()

    r = subprocess.run(APP + ["--version"], env=env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    check("V6 --version: versi script, Python, SDK, dan Claude Code dalam satu baris",
          r.returncode == 0 and re.search(r"^claude-code-mini \d+\.\d+\.\d+ \([0-9a-f]{7}\) · Python \d+\.\d+", out, re.M) is not None
          and "claude-agent-sdk" in out and "Claude Code" in out, out[-300:])
    r = subprocess.run(APP + ["--doctor"], env=env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    check("V7 --doctor: memeriksa versi, library, mesin, perintah, API key (dicek, tersamar), git",
          all(x in out for x in ("Versi", "Library", "claude-agent-sdk", "Mesin", "Perintah", "API key", "diterima Anthropic", "Git"))
          and "sk-ant-fake-test-key" not in out and r.returncode in (0, 1), out[-900:])
    r = subprocess.run(APP + [str(REPO), "-p", "   "], env=env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    check("V8 -p tanpa isi: ditolak (exit 2), bukan diam-diam masuk mode interaktif", r.returncode == 2 and "butuh isi prompt" in out, out[-300:])
    r = subprocess.run(APP + [str(REPO), "--resume", "00000000-0000-0000-0000-000000000000", "-p", "[[say:x]]"],
                       env=env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    check("V9 --resume dengan ID yang tidak ada: pesan jelas, bukan 'mesin gagal start'",
          r.returncode != 0 and "tidak ada di folder ini" in out, out[-400:])


def test_set_key_terminal():
    """--set-key in a real terminal: nothing that is pasted shows up on the screen, and the line in ~/.bashrc with the old
    key is replaced. (tests/flows.py has the other cases; on Windows the key goes into the user's registry, so
    tests/install.py does that one, in CI only.)"""
    if WIN:
        return
    home = OUT / "home-key"
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir()
    old, new, refused = "sk-ant-fake-terminal-old-0123456789", "sk-ant-fake-terminal-new-9876543210", "sk-ant-api03-ditolak-0123456789abcdef"
    rc = home / ".bashrc"
    rc.write_text(f"export ANTHROPIC_API_KEY={old}\nexport EDITOR=vi\n", encoding="utf-8")
    raw = OUT / "tui-set-key.raw"
    t = Term(APP + ["--set-key"], env=env(HOME=str(home), ANTHROPIC_API_KEY=old, ZDOTDIR=None, XDG_CONFIG_HOME=None), log=str(raw))
    try:
        for n, pasted in enumerate((refused, new)):
            t.wait(r"Tempel API key baru", after=n, timeout=60)
            time.sleep(0.5)  # getpass switches the echo off right after it has printed the question
            t.type(pasted + "\r")
        t.wait(r"Ganti baris itu", timeout=60)
        t.key("Enter")
        t.wait(r"Diganti\.", timeout=30)
        done = t.wait_exit(30)
    finally:
        t.kill()
    shown = raw.read_text(encoding="utf-8")
    check("KT1 --set-key di terminal: key yang ditempel tidak pernah tampil, key yang ditolak ditanya lagi",
          done and "ditolak Anthropic (401)" in shown and not any(k in shown for k in (old, new, refused)), shown[-900:])
    saved = home / ".config" / "claude-code-mini" / "api_key"
    r = subprocess.run(["bash", "--norc", "-c", '. ~/.bashrc; printf %s "$ANTHROPIC_API_KEY"'], env={"HOME": str(home), "PATH": os.environ["PATH"]},
                       capture_output=True, text=True, timeout=30)
    check("KT2 key baru tersimpan (hanya bisa dibaca user), dan terminal baru memakainya",
          saved.read_text(encoding="utf-8").strip() == new and saved.stat().st_mode & 0o777 == 0o600 and r.stdout == new and old not in rc.read_text(encoding="utf-8"),
          r.stdout + r.stderr)


def test_arrow_keys():
    """Menu panah sungguhan (Windows: ConPTY -> msvcrt \\xe0 + H/P; macOS/Linux: termios): ↓↓↑ lalu Enter memilih
    pilihan 2 di panel izin; ↓ + Enter memilih jawaban kedua di pertanyaan Claude; banner bertanda ⚛."""
    t = Term(APP + [str(REPO), "--model", "haiku", "--mode", "default"], env=env(), log=str(OUT / "tui-arrows.raw"))
    try:
        t.wait(r"shift\+tab", timeout=90)
        time.sleep(1.0)
        check("AR0 banner aplikasi bertanda ⚛", t.has("⚛ claude-code-mini"), t.screen_text()[:300])
        n = t.count(r"✓ Selesai")
        t.type(f'[[sh:{PY} -c "print(24680)"]]')
        t.key("Enter")
        t.wait(r"Claude minta izin", timeout=90)
        t.wait(r"pilih · Enter kirim", timeout=30)
        time.sleep(0.5)
        for k in ("Down", "Down", "Up"):
            t.key(k)
            time.sleep(0.2)
        screen = t.screen_text()
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        hist = t.history()
        check("AR1 panel izin dengan panah: ↓↓↑ menyorot pilihan 2, Enter memilihnya (izin disimpan), command jalan",
              re.search(r"❯ 2 Ya, dan jangan tanya lagi", screen) is not None and "› 2" in hist
              and ("Aturan ditambahkan" in hist or "tanpa tanya sampai keluar" in hist) and hist.count("24680") >= 2,
              screen[-700:])
        n = t.count(r"✓ Selesai")
        t.type("[[ask:Pakai database apa?|Postgres|SQLite]]")
        t.key("Enter")
        t.wait(r"Pakai database apa\?", timeout=90)
        t.wait(r"pilih · Enter kirim", timeout=30)
        time.sleep(0.5)
        t.key("Down")
        time.sleep(0.2)
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        hist = t.history()
        check("AR2 pertanyaan Claude dengan panah: ↓ + Enter -> jawaban kedua sampai ke Claude",
              "→ SQLite" in hist and re.search(r"JAWABAN:.*SQLite", hist) is not None, hist[-700:])
        t.key("C-d")
        t.wait_exit(20)
    finally:
        if t.alive():
            t.kill()


def test_english():
    """Bahasa Inggris bawaan (tanpa CCMINI_LANG / config.json): banner, panel izin, dan baris selesai berbahasa
    Inggris; /language id mengganti bahasa saat itu juga dan diingat; --lang menang atas pilihan yang tersimpan."""
    cfg = APP_HOME / ".config" / "claude-code-mini" / "config.json"
    with contextlib.suppress(OSError):
        cfg.unlink()
    t = Term(APP + [str(REPO), "--model", "haiku", "--mode", "default"], env=env(CCMINI_LANG=None),
             log=str(OUT / "tui-english.raw"))
    try:
        t.wait(r"shift\+tab", timeout=90)
        time.sleep(1.0)
        check("EN1 bawaan bahasa Inggris: banner dan toolbar", t.has("⚛ claude-code-mini") and t.has("for help")
              and not t.has("untuk bantuan"), t.screen_text()[:400])
        t.type(f'[[sh:{PY} -c "print(13579)"]]')
        t.key("Enter")
        t.wait(r"Claude needs your permission", timeout=90)
        t.wait(r"select · Enter send", timeout=30)
        screen = t.screen_text()
        t.key("Enter")
        t.wait(r"✓ Done", timeout=90)
        hist = t.history()
        check("EN2 panel izin dan baris selesai berbahasa Inggris", "1 Yes" in screen and "don't ask again" in screen
              and "No, and tell Claude" in screen and hist.count("13579") >= 2, screen[-600:])
        t.type("/language id")
        t.key("Enter")
        t.wait(r"Bahasa: Bahasa Indonesia", timeout=30)
        n = t.count(r"✓ Selesai")
        t.type("[[say:sudah-indonesia]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        time.sleep(0.5)
        check("EN3 /language id: langsung berbahasa Indonesia (baris selesai, toolbar)",
              "sudah-indonesia" in t.history() and t.has("untuk bantuan"), t.screen_text()[-400:])
        t.key("C-d")
        t.wait_exit(20)
    finally:
        if t.alive():
            t.kill()
    saved = ""
    with contextlib.suppress(OSError, ValueError):
        saved = json.loads(cfg.read_text(encoding="utf-8")).get("language", "")
    rc, out_id = run_p("[[say:x]]", extra_env={"CCMINI_LANG": None, "ANTHROPIC_API_KEY": None})
    rc2, out_en = run_p("[[say:x]]", "--lang", "en", extra_env={"CCMINI_LANG": None, "ANTHROPIC_API_KEY": None})
    check("EN4 pilihan bahasa disimpan di config.json; --lang en menang atas pilihan tersimpan",
          saved == "id" and "belum di-set" in out_id and "is not set" in out_en and rc == rc2 == 1,
          repr((saved, out_id[-200:], out_en[-200:])))
    with contextlib.suppress(OSError):
        cfg.unlink()


def test_parallel():
    """/paralel: tugas lain jalan bersamaan sebagai proses -p di latar; status di toolbar, hasil + cara melanjutkan."""
    t = Term(APP + [str(REPO), "--model", "haiku"], env=env(), log=str(OUT / "tui-paralel.raw"))
    try:
        t.wait(r"shift\+tab", timeout=90)
        time.sleep(1.0)
        t.type("/paralel [[say:hasil-paralel]]")
        t.key("Enter")
        t.wait(r"Tugas paralel #1 dimulai", timeout=30)
        t.wait(r"Tugas paralel #1 selesai", timeout=180)
        t.type("/paralel 1")
        t.key("Enter")
        t.wait(r"Lanjutkan percakapan itu", timeout=30)
        time.sleep(0.5)
        hist = t.history()
        check("PL1 /paralel: tugas jalan di latar, selesai dengan notifikasi, hasil + --resume untuk melanjutkan",
              "hasil-paralel" in hist and "--resume" in re.sub(r"\s+", "", hist) and "exit 0" in hist, hist[-900:])
        t.key("C-d")
        t.wait_exit(20)
    finally:
        if t.alive():
            t.kill()


def test_limit():
    """Kena limit API (429 dari API tiruan): mode tanya -> menu, Enter = lanjut otomatis; saat reset "lanjutkan" dikirim
    sendiri dan Claude melanjutkan. -p --on-limit otomatis menunggu lalu lanjut sendiri (exit 0)."""
    lim = {"CCMINI_LIMIT_WAIT": "4", "CCMINI_ON_LIMIT": None}
    t = Term(APP + [str(REPO), "--model", "haiku"], env=env(**lim), log=str(OUT / "tui-limit.raw"))
    try:
        t.wait(r"shift\+tab", timeout=90)
        time.sleep(1.0)
        t.type("[[limit:429:3]]")
        t.key("Enter")
        t.wait(r"Lanjutkan bagaimana\?", timeout=90)
        t.wait(r"pilih · Enter kirim", timeout=30)
        time.sleep(0.5)
        menu = t.screen_text()
        t.key("Enter")
        t.wait(r"Claude lanjut otomatis saat limit reset", timeout=30)
        time.sleep(1.0)
        bar = t.screen_text()
        t.wait(r"LANJUT OK", timeout=90)
        t.wait(r"✓ Selesai", timeout=60)
        hist = t.history()
        check("LM1 kena limit (TUI): menu lanjut otomatis/manual, hitung mundur di toolbar, saat reset Claude melanjutkan sendiri",
              "Kena rate limit API" in hist and "Selalu lanjut otomatis" in menu and "limit · lanjut otomatis" in bar
              and "Limit sudah reset" in hist and "› lanjutkan" in hist, hist[-1200:])
        t.key("C-d")
        t.wait_exit(20)
    finally:
        if t.alive():
            t.kill()
    rc, out = run_p("[[limit:429:2]]", "--on-limit", "otomatis", extra_env=lim)
    (OUT / "limit-print.txt").write_text(out, encoding="utf-8")
    check("LM2 -p --on-limit otomatis: menunggu limit reset lalu lanjut sendiri, exit 0",
          rc == 0 and "lanjut otomatis (1/" in " ".join(out.split()) and "LANJUT OK" in out, f"rc={rc} {out[-800:]}")


def test_scripting():
    """-p untuk skrip: isi pipe ikut terkirim, -p - membaca prompt dari pipe, --output-format json."""
    def piped(stdin_text, *args):
        r = subprocess.run(APP + [str(REPO), "--model", "haiku", *args], env=env(), input=stdin_text.encode(),
                           capture_output=True, timeout=180)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    rc, out, err = piped("baris satu\n[[say:isi-pipe-terbaca]]\n", "-p", "ringkas input ini")
    check("S1 isi pipe ikut dikirim bersama prompt (git diff | claude-code-mini -p ...)",
          rc == 0 and "isi-pipe-terbaca" in out and "Input dari pipe dilampirkan (2 baris)" in out + err, f"rc={rc} {(out + err)[-500:]}")
    rc, out, err = piped("[[say:prompt-dari-pipe]]\n", "-p", "-")
    check("S2 -p -: seluruh prompt dibaca dari pipe", rc == 0 and "prompt-dari-pipe" in out, f"rc={rc} {(out + err)[-500:]}")
    rc, out, err = piped("", "-p", "[[say:halo json]]", "--output-format", "json")
    try:
        data = json.loads(out)
    except ValueError:
        data = {}
    check("S3 --output-format json: stdout hanya satu objek JSON (jawaban, biaya, session id, exit code)",
          rc == 0 and data.get("result") == "halo json" and data.get("exit_code") == 0 and data.get("is_error") is False
          and data.get("session_id") and data.get("cost_usd", 0) > 0 and "Selesai" in err, f"rc={rc} out={out[-400:]} err={err[-300:]}")
    rc, out, err = piped("", "--mode", "default", "-p", f'[[sh:{PY} -c "print(5)"]]', "--output-format", "json")
    try:
        data = json.loads(out)
    except ValueError:
        data = {}
    check("S4 json saat gagal: exit 1, is_error, alasan yang jelas",
          rc == 1 and data.get("is_error") is True and "izin" in (data.get("error") or ""), f"rc={rc} out={out[-400:]}")


def test_session_commands():
    """/rename, /permissions (cabut aturan tersimpan), /add-dir (folder lain di tengah sesi)."""
    outside = OUT / "folder-luar"
    outside.mkdir(exist_ok=True)
    (outside / "catatan.txt").write_text("lama\n", encoding="utf-8")
    local = REPO / ".claude" / "settings.local.json"
    local.parent.mkdir(exist_ok=True)
    rule = f'Bash({PY} -c "print(4242)")'
    local.write_text(json.dumps({"permissions": {"allow": [rule, "Read(./tidak-ada/**)"]}}, indent=2), encoding="utf-8")
    t = Term(APP + [str(REPO), "--model", "haiku", "--mode", "acceptEdits"], env=env(), log=str(OUT / "tui-cmds.raw"))
    try:
        t.wait(r"shift\+tab", timeout=90)
        time.sleep(1.0)
        t.type("[[say:pesan pertama]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", timeout=90)
        t.type("/rename Perbaikan kalkulator")
        t.key("Enter")
        t.wait(r"sekarang bernama", timeout=30)
        t.type("/rename")
        t.key("Enter")
        t.wait(r"Nama percakapan ini: Perbaikan kalkulator", timeout=30)
        check("C1 /rename: nama percakapan diganti dan terbaca lagi", True)

        t.type("/permissions")
        t.key("Enter")
        t.wait(r"Cabut satu aturan", timeout=30)
        time.sleep(0.3)
        listed = t.history()
        t.type("/permissions hapus 1")
        t.key("Enter")
        t.wait(r"Aturan dicabut", timeout=30)
        data = json.loads(local.read_text(encoding="utf-8"))
        n, np_ = t.count(r"✓ Selesai"), t.count(r"Claude minta izin")
        t.type(f'[[sh:{PY} -c "print(4242)"]]')
        t.key("Enter")
        t.wait(r"Claude minta izin", after=np_, timeout=90)
        time.sleep(0.5)
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        check("C2 /permissions: daftar bernomor; aturan yang dicabut hilang dari file dan Claude ditanya lagi",
              "1. " + rule in listed and "settings.local.json" in listed and data["permissions"]["allow"] == ["Read(./tidak-ada/**)"],
              json.dumps(data)[:300])

        n, np_ = t.count(r"✓ Selesai"), t.count(r"Claude minta izin")
        t.type(f"/add-dir {outside}")
        t.key("Enter")
        t.wait(r"boleh bekerja di", timeout=30)
        t.type(f"[[edit:{outside / 'catatan.txt'}|lama|baru]]")
        t.key("Enter")
        t.wait(r"✓ Selesai", after=n, timeout=90)
        check("C3 /add-dir: edit di folder tambahan langsung diterapkan (mode acceptEdits), tanpa pertanyaan izin",
              (outside / "catatan.txt").read_text(encoding="utf-8") == "baru\n" and t.count(r"Claude minta izin") == np_,
              t.history()[-700:])
    finally:
        t.kill()
        local.unlink(missing_ok=True)


def test_prefs_vim_statusline():
    """Mode vim (tersimpan di prefs), status line buatan sendiri di bawah prompt, /memory, dan log ke file."""
    prefs = APP_HOME / ".config" / "claude-code-mini" / "prefs.json"
    prefs.parent.mkdir(parents=True, exist_ok=True)
    saved = prefs.read_text(encoding="utf-8") if prefs.exists() else None
    sl = "Write-Output STATUS-$((1+1))-OK" if WIN else "echo STATUS-$((1+1))-OK"
    prefs.write_text(json.dumps({"vim": True, "statusline": sl, "model": "sonnet", "mode": "default", "effort": "low"}),
                     encoding="utf-8")
    log = APP_HOME / ".local" / "share" / "claude-code-mini" / "logs" / "claude-code-mini.log"
    t = Term(APP + [str(REPO)], env=env(XDG_DATA_HOME=None), log=str(OUT / "tui-vim.raw"))
    try:
        t.wait(r"shift\+tab", timeout=90)
        t.wait_screen(r"STATUS-2-OK", timeout=30)
        check("V0 model dan mode terakhir dipakai lagi saat mulai tanpa opsi", "sonnet-5" in t.history()
              and t.has("tanya dulu sebelum edit"), t.screen_text()[-600:])
        check("V1 status line: output command-nya tampil di bawah prompt", True)
        t.wait_screen(r"-- INSERT --", timeout=10)
        t.type("halo dunia")
        time.sleep(0.3)
        t.key("Escape")
        t.wait_screen(r"-- NORMAL --", timeout=10)
        t.type("0dw")  # hapus kata pertama dengan perintah vim
        time.sleep(0.5)
        screen = t.screen_text()
        check("V2 mode vim: Esc = NORMAL, 0dw menghapus kata pertama",
              "› dunia" in screen and "halo" not in screen.split("›")[-1], screen[-400:])
        t.type("dd")
        time.sleep(0.3)
        t.type("i")
        t.wait_screen(r"-- INSERT --", timeout=10)
        t.type("/memory")
        t.key("Enter")
        t.wait(r"/memory edit", timeout=30)
        check("V3 /memory menampilkan file memori / petunjuknya", "Belum ada file memori" in t.history()
              or "Memori yang dibaca" in t.history(), t.history()[-500:])
        t.type("/vim off")
        t.key("Enter")
        t.wait(r"Mode vim mati", timeout=30)
        time.sleep(0.5)
        check("V4 /vim off: indikator hilang dan tersimpan", "-- INSERT --" not in t.screen_text()
              and json.loads(prefs.read_text(encoding="utf-8")).get("vim") is False, t.screen_text()[-300:])
        t.type("/exit")
        t.key("Enter")
        t.wait_exit(30)
        text = log.read_text(encoding="utf-8") if log.exists() else ""
        check("V5 log: start tercatat di file log, tanpa API key", " start " in text and "sk-ant-fake" not in text,
              text[-400:] or str(log))
    finally:
        t.kill()
        if saved is None:
            prefs.unlink(missing_ok=True)
        else:
            prefs.write_text(saved, encoding="utf-8")


def test_nogit():
    """Windows tanpa Git Bash (folder Git disingkirkan oleh workflow): Claude Code harus memakai tool PowerShell."""
    rc, out = run_p("[[sh:Write-Output tanpa-git-bash]]", "--yolo")
    (OUT / "nogit.txt").write_text(out, encoding="utf-8")
    check("G1 tanpa Git Bash: tool PowerShell dipakai + catatan di header",
          rc == 0 and "PowerShell(Write-Output tanpa-git-bash)" in out and "lewat PowerShell" in out, f"rc={rc} {out[-600:]}")


def main():
    make_repo()
    fake = start_fake()
    try:
        if "--nogit" in sys.argv:
            test_nogit()
        else:
            test_setup()
            test_print_mode()
            test_guard()
            test_jev()
            test_outside_project()
            test_budget_and_errors()
            test_interactive()
            test_questions()
            test_paste_and_tools()
            test_set_key_terminal()
            test_scripting()
            test_session_commands()
            test_parallel()
            test_arrow_keys()
            test_limit()
            test_prefs_vim_statusline()
            test_english()
    finally:
        fake.terminate()
    (OUT / "results.txt").write_text("\n".join(results) + f"\nFAILS: {fails or 'none'}\n", encoding="utf-8")
    print("\nFAILS:", fails or "none", flush=True)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
