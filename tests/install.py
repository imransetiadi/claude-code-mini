"""Tes installer sekali jalan: install.sh (macOS/Linux) dan install.ps1 (Windows).

1. Installer dari checkout ini dijalankan di pseudo-terminal dengan HOME (Windows: USERPROFILE) baru di dalam folder
   log dan API palsu (fakeapi.py, termasuk GET /v1/models untuk cek key). Yang diketik: teks yang bukan key, key yang
   ditolak, lalu key yang benar. Dicek: tidak ada key yang tampil di layar, key tersimpan (file 600 / environment
   variable user), PATH ditambahkan, dan perintah claude-code-mini yang terpasang jalan (-p) dengan PATH dan key dari
   konfigurasi yang disimpan installer.
2. Installer dijalankan lagi tanpa terminal (= update): tidak bertanya lagi dan tidak menggandakan apa pun, dan mengambil
   versi rilis (dari tiruan GitHub, fakegithub.py) yang checksum-nya diperiksa. Dengan --download, run kedua memakai
   perintah dari README (`curl … | bash` / `irm … | iex`) dengan installer dari GitHub pada commit GITHUB_SHA.
3. --update dan --rollback pada perintah yang terpasang, dengan rilis dari tiruan GitHub yang sama.
4. Update dari GUI: dipasang selagi percakapan jalan, lalu GUI memulai ulang dirinya sendiri di alamat yang sama dan
   semua percakapannya kembali.

    python tests/install.py [--download]
Butuh pyte + ptyprocess (Linux/macOS) atau pyte + pywinpty (Windows). Di Windows installer menulis PATH dan
ANTHROPIC_API_KEY ke environment variable user (registry), jadi tes ini hanya jalan di CI (GITHUB_ACTIONS) kecuali
diberi --force; nilai lamanya dipulihkan sesudahnya.
"""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import e2e  # noqa: E402
from e2e import OUT, PORT, WIN, check, fails, start_fake  # noqa: E402
from fakegithub import FakeGitHub  # noqa: E402
from gui import Gui, beat, beating  # noqa: E402
from term import Term  # noqa: E402

if WIN:
    import winreg

ROOT = HERE.parent
HOMEDIR = OUT / "install-home"
KEY_OK = "sk-ant-fake-installer-0123456789abcdef"
KEY_BAD = "sk-ant-api03-ditolak-0123456789abcdef"  # fakeapi menolaknya (401)
KEY_NEW = "sk-ant-fake-rotated-0123456789zyxw98"  # --set-key: key pengganti
NOT_KEY = "halo-ini-bukan-api-key"
SHELL = "/bin/zsh" if sys.platform == "darwin" else "/bin/bash"
RC = HOMEDIR / (".zshrc" if sys.platform == "darwin" else ".bashrc")
MARK = "# >>> claude-code-mini >>>"
BIN = HOMEDIR / ".local" / "bin"
LAUNCHER = BIN / ("claude-code-mini.exe" if WIN else "claude-code-mini")
KEY_FILE = HOMEDIR / ".config" / "claude-code-mini" / "api_key"
if WIN:
    _MENU = HOMEDIR / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    APP_ICONS = [_MENU / "Claude Code Mini.lnk", _MENU / "Claude Code Mini (GUI).lnk"]
elif sys.platform == "darwin":
    APP_ICONS = [HOMEDIR / "Applications" / "Claude Code Mini.app" / "Contents" / "Info.plist"]
else:
    APP_ICONS = [HOMEDIR / ".local" / "share" / "applications" / "claude-code-mini.desktop"]


# ---------------------------------------------------------------- environment variable user (Windows)
def reg_get(name):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        try:
            return winreg.QueryValueEx(k, name)  # (nilai mentah, jenis)
        except FileNotFoundError:
            return None


def reg_restore(name, saved):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as k:
        if saved is None:
            try:
                winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(k, name, 0, saved[1], saved[0])


def user_path_entries():
    raw = (reg_get("Path") or ("", 0))[0]
    return [os.path.expandvars(p).rstrip("\\").lower() for p in raw.split(";") if p]


# ---------------------------------------------------------------- menjalankan installer
def inst_env(**extra):
    e = dict(os.environ)
    for k in ("ANTHROPIC_API_KEY", "CCMINI_SOURCE", "CCMINI_NEW_KEY", "CCMINI_PYTHON", "CCMINI_REF", "CCMINI_REPO",
              "CCMINI_GITHUB", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_BIN_HOME", "ZDOTDIR"):
        e.pop(k, None)
    e["CCMINI_LANG"] = "id"  # tes ini memeriksa teks installer dan aplikasi dalam bahasa Indonesia
    e.update(ANTHROPIC_BASE_URL=f"http://127.0.0.1:{PORT}", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
             CCMINI_NO_CAFFEINATE="1", TERM="xterm-256color")
    # PATH tanpa .local/bin milik HOME asli: perintah yang dipakai tes pasti hasil instalasi ini
    e["PATH"] = os.pathsep.join(p for p in e.get("PATH", "").split(os.pathsep)
                                if not re.search(r"[\\/]\.local[\\/]bin[\\/]?$", p))
    if WIN:
        e["USERPROFILE"] = str(HOMEDIR)
        e["APPDATA"] = str(HOMEDIR / "AppData" / "Roaming")  # shortcut Start Menu masuk ke HOME tes
        e["CCMINI_NO_DESKTOP_ICON"] = "1"  # Desktop dicari Windows lewat registry, bukan USERPROFILE
    else:
        e["HOME"] = str(HOMEDIR)
        e["SHELL"] = SHELL
        if sys.platform != "darwin":
            e["XDG_CURRENT_DESKTOP"] = "test"  # runner CI tanpa desktop: ikon aplikasi tetap dipasang dan dicek
        if (Path.home() / ".pyenv").is_dir():  # shim pyenv mencari Python-nya di $HOME/.pyenv
            e.setdefault("PYENV_ROOT", str(Path.home() / ".pyenv"))
    e.update(extra)
    return e


def installer_cmd():
    if WIN:
        return ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "install.ps1")]
    return ["bash", str(ROOT / "install.sh")]


def run_installed(prompt):
    """Perintah claude-code-mini yang terpasang, dengan PATH dan API key dari yang disimpan installer."""
    e2e.make_repo()
    if WIN:
        env = inst_env(ANTHROPIC_API_KEY=(reg_get("ANTHROPIC_API_KEY") or ("", 0))[0])
        env["PATH"] = os.path.expandvars((reg_get("Path") or ("", 0))[0]) + ";" + env["PATH"]
        exe = shutil.which("claude-code-mini", path=env["PATH"]) or "claude-code-mini"
        cmd = [exe, str(e2e.REPO), "--model", "haiku", "-p", prompt]
    else:  # shell baru yang memuat file startup hasil installer (tanpa ANTHROPIC_API_KEY dari luar)
        env = inst_env()
        cmd = [SHELL, "-c", f'. "{RC}" && claude-code-mini "$0" --model haiku -p "$1"', str(e2e.REPO), prompt]
    r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def test_interactive():
    t = Term(installer_cmd(), rows=50, cols=200, env=inst_env(), cwd=str(HOMEDIR), log=str(OUT / "install1.raw"))
    try:
        t.wait(r"Tempel API key", timeout=900)  # Python dicari, --setup memasang library, baru key ditanya
        t.type(NOT_KEY)
        t.key("Enter")
        t.wait(r"bukan API key", timeout=30)
        t.wait(r"Tempel API key", after=1, timeout=30)
        t.type(KEY_BAD)
        t.key("Enter")
        t.wait(r"ditolak Anthropic \(401\)", timeout=60)
        t.wait(r"Tempel API key", after=2, timeout=30)
        t.type(KEY_OK)
        t.key("Enter")
        t.wait(r"siap dipakai", timeout=120)
        t.wait_exit(60)
        code = t.exitstatus()
        out = t.history()
    except TimeoutError as e:
        code, out = None, t.history()
        check("N0 installer interaktif sampai selesai", False, str(e)[-1500:])
    finally:
        t.kill()
    (OUT / "install1.txt").write_text(out, encoding="utf-8")
    check("N1 installer: Python ditemukan, --setup, perintah claude-code-mini dibuat (exit 0)",
          code == 0 and "Python 3." in out and LAUNCHER.is_file(), f"exit {code}: {out[-1500:]}")
    check("N2 teks yang bukan key ditolak, key yang salah ditolak Anthropic (401)",
          "bukan API key" in out and "ditolak Anthropic (401)" in out and "Key diterima Anthropic" in out, out[-1500:])
    check("N3 key tidak pernah tampil di layar", not any(s in out for s in (KEY_OK, KEY_BAD, NOT_KEY)))
    check("N4 petunjuk PATH/key dari --setup tidak muncul (diurus installer)",
          "belum ada di PATH" not in out and "ANTHROPIC_API_KEY belum di-set" not in out, out[-1500:])
    if WIN:
        val = reg_get("ANTHROPIC_API_KEY")
        check("N5 key tersimpan sebagai environment variable user", val is not None and val[0] == KEY_OK)
        check("N6 ~\\.local\\bin masuk PATH user sebagai REG_EXPAND_SZ",
              user_path_entries().count(str(BIN).lower()) == 1 and reg_get("Path")[1] == winreg.REG_EXPAND_SZ,
              str(reg_get("Path")))
    else:
        mode = stat.S_IMODE(KEY_FILE.stat().st_mode) if KEY_FILE.exists() else 0
        check("N5 key tersimpan di ~/.config/claude-code-mini/api_key, hanya bisa dibaca pemiliknya",
              KEY_FILE.exists() and KEY_FILE.read_text().strip() == KEY_OK and mode == 0o600, oct(mode))
        rc = RC.read_text() if RC.exists() else ""
        check(f"N6 blok PATH + API key di ~/{RC.name}", rc.count(MARK) == 1, rc[-600:])
    check("N20 ikon aplikasi dipasang (macOS .app, Linux .desktop, Windows Start Menu)",
          all(p.exists() for p in APP_ICONS), str([(str(p), p.exists()) for p in APP_ICONS]) + out[-800:])
    if not WIN:
        made = APP_ICONS[0].read_text(encoding="utf-8") if sys.platform != "darwin" else ""
        check("N21 .desktop menjalankan perintah yang terpasang dengan --app",
              sys.platform == "darwin" or f"Exec={LAUNCHER} --app %f" in made, made)
    e2e.make_repo()
    r = subprocess.run([str(LAUNCHER), "--app", str(e2e.REPO), "--model", "haiku", "-p", "[[say:halo dari ikon]]"],
                       env=inst_env(ANTHROPIC_API_KEY=KEY_OK), stdin=subprocess.DEVNULL, capture_output=True,
                       timeout=300)
    o = (r.stdout + r.stderr).decode("utf-8", "replace")
    cfg = HOMEDIR / ".config" / "claude-code-mini" / "config.json"
    check("N22 --app <folder> (perintah dari ikon) jalan dan mengingat foldernya",
          r.returncode == 0 and "halo dari ikon" in o and cfg.exists()
          and json.loads(cfg.read_text(encoding="utf-8")).get("app_folder") == str(e2e.REPO.resolve()), o[-800:])
    rc, out = run_installed("[[say:halo dari installer]]")
    check("N7 perintah terpasang jalan dengan PATH dan key dari installer (-p)",
          rc == 0 and "halo dari installer" in out, out[-800:])


def piped_installer():
    """The installer without the checkout around it, as `curl … | bash` and `irm … | iex` run it."""
    if WIN:
        ps = "pwsh" if shutil.which("pwsh") else "powershell.exe"
        return [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", f"Get-Content -Raw -LiteralPath '{ROOT / 'install.ps1'}' | iex"]
    return ["bash", "-c", f'cat "{ROOT / "install.sh"}" | bash']


def test_again(download):
    site = FakeGitHub()
    app = (ROOT / "claude-code-mini.py").read_bytes().replace(b"\r\n", b"\n")
    version = re.search(rb'^VERSION = "([^"]+)"', app, re.M)[1].decode()
    site.publish(version, app)
    env = inst_env(CCMINI_GITHUB=site.url)
    cmd = piped_installer()
    if download:
        repo, sha = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_SHA")
        base = f"https://raw.githubusercontent.com/{repo}/{sha}"
        try:
            urllib.request.urlopen(f"{base}/install.sh", timeout=30).close()
        except Exception as e:  # mis. commit dari fork, atau dijalankan di luar GitHub Actions
            print(f"installer dari checkout: {base} tidak bisa diunduh ({e})", flush=True)
        else:
            if WIN:
                cmd = [cmd[0], "-NoProfile", "-Command", f"irm {base}/install.ps1 | iex"]
            else:
                cmd = ["bash", "-c", f"curl -fsSL {base}/install.sh | bash"]
    # tanpa terminal (start_new_session: tidak ada /dev/tty) -> installer tidak boleh bertanya apa pun
    data_dir = HOMEDIR / ".local" / "share" / "claude-code-mini"
    with (data_dir / "claude-code-mini.py").open("ab") as f:
        f.write(b"\n# versi lama\n")  # so the installer replaces a different version
    r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=900, cwd=str(HOMEDIR),
                       **({} if WIN else {"start_new_session": True}))
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    (OUT / "install2.txt").write_text(out, encoding="utf-8")
    check("N8 installer lagi tanpa terminal (update): selesai, key tidak ditanya lagi",
          r.returncode == 0 and "siap dipakai" in out and "sudah tersimpan" in out and "Tempel API key" not in out,
          out[-1500:])
    kept = data_dir / "previous" / "claude-code-mini.py"
    check("N8b versi yang diganti installer disimpan untuk --rollback",
          kept.is_file() and kept.read_bytes().endswith(b"# versi lama\n") and not (data_dir / ".claude-code-mini.py.old").exists(),
          str(sorted(p.name for p in data_dir.iterdir())))
    installed = data_dir / "claude-code-mini.py"
    check("N9 lewat perintah README: versi rilis diunduh dan diperiksa", f"Mengunduh claude-code-mini.py v{version}" in out
          and "Diperiksa: ini file yang dirilis" in out and installed.read_bytes() == app, out[-800:])

    def refused():
        r = subprocess.run(piped_installer(), env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=300, cwd=str(HOMEDIR),
                           **({} if WIN else {"start_new_session": True}))
        return (r.stdout + r.stderr).decode("utf-8", "replace")

    site.damage = lambda d: d[:len(d) // 2]
    cut = refused()
    site.damage, site.api = (lambda d: d.replace(b"ANTHROPIC", b"anthropic", 1)), False  # the API is used up: SHA256SUMS says it too
    changed = refused()
    site.damage, site.releases = None, {}
    none = refused()
    site.publish(version, app)
    check("N9b unduhan terpotong, file yang diubah, atau tanpa rilis: versi yang terpasang tidak disentuh",
          "SHA-256-nya berbeda" in cut and "SHA-256-nya berbeda" in changed and "tidak ditemukan di GitHub" in none
          and installed.read_bytes() == app and not (data_dir / ".claude-code-mini.py.new").exists(), "\n".join(x[-400:] for x in (cut, changed, none)))
    if WIN:
        check("N10 tidak ada yang digandakan (PATH user)", user_path_entries().count(str(BIN).lower()) == 1)
    else:
        check("N10 tidak ada yang digandakan (blok di file startup)", RC.read_text().count(MARK) == 1)
    rc, out = run_installed("[[say:masih jalan setelah update]]")
    check("N11 perintah terpasang masih jalan setelah update", rc == 0 and "masih jalan setelah update" in out,
          out[-800:])
    installed.write_bytes(installed.read_bytes() + b"\n# diubah tes\n")
    upd = subprocess.run([str(LAUNCHER), "--update"], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                         timeout=900)
    out = (upd.stdout + upd.stderr).decode("utf-8", "replace")
    same = installed.read_bytes().replace(b"\r\n", b"\n") == (ROOT / "claude-code-mini.py").read_bytes().replace(b"\r\n", b"\n")
    again = subprocess.run([str(LAUNCHER), "--update"], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=900)
    out2 = (again.stdout + again.stderr).decode("utf-8", "replace")
    check("N13 claude-code-mini --update: versi rilis diperiksa dan dipasang (juga saat API GitHub menolak), lalu 'sudah versi terbaru'",
          upd.returncode == 0 and f"diperbarui ke versi {version}" in out and "Diperiksa: ini file yang dirilis" in out and same and again.returncode == 0
          and "Sudah versi terbaru" in out2, (out + out2)[-1200:])
    back = subprocess.run([str(LAUNCHER), "--rollback"], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=900)
    changed = installed.read_bytes().endswith(b"# diubah tes\n")
    rc, said = run_installed("[[say:jalan setelah rollback]]")
    there = subprocess.run([str(LAUNCHER), "--rollback"], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=900)
    check("N13b --rollback: kembali ke versi sebelum update dan tetap jalan; sekali lagi = versi yang baru",
          back.returncode == 0 and changed and rc == 0 and "jalan setelah rollback" in said and there.returncode == 0
          and not installed.read_bytes().endswith(b"# diubah tes\n"),
          (back.stdout + back.stderr + there.stdout + there.stderr).decode("utf-8", "replace")[-1200:] + said[-300:])
    # aplikasi masih terbuka saat --update (Windows: file yang sedang dipakai tidak bisa ditimpa)
    installed.write_bytes(installed.read_bytes() + b"\n# diubah tes\n")
    with (OUT / "open-gui.txt").open("wb") as shown:
        gui = subprocess.Popen([str(LAUNCHER), str(e2e.REPO), "--gui", "--no-browser", "--port", "0"], env=env,
                               stdin=subprocess.DEVNULL, stdout=shown, stderr=subprocess.STDOUT)
        try:
            for _ in range(300):
                if b"http://127.0.0.1:" in (OUT / "open-gui.txt").read_bytes() or gui.poll() is not None:
                    break
                time.sleep(0.2)
            time.sleep(3)
            upd = subprocess.run([str(LAUNCHER), "--update"], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=900)
            still = gui.poll() is None
        finally:
            if WIN:  # launcher -> python -> claude.exe
                subprocess.run(["taskkill", "/PID", str(gui.pid), "/T", "/F"], capture_output=True)
            gui.kill()
    out = (upd.stdout + upd.stderr).decode("utf-8", "replace")
    check("N13c --update saat GUI masih terbuka: berhasil sampai selesai, versi lama disimpan",
          still and upd.returncode == 0 and "Versi yang tadi terpasang disimpan" in out and "WinError" not in out
          and not installed.read_bytes().endswith(b"# diubah tes\n"), f"terbuka={still} {out[-1200:]}")


def test_gui_update():
    """The update button: installs while Claude works, waits for it, and restarts with every conversation still there."""
    app = (HOMEDIR / ".local" / "share" / "claude-code-mini" / "claude-code-mini.py").read_bytes()
    version = re.search(rb'^VERSION = "([^"]+)"', app, re.M)[1]
    newer = {v: app.replace(b'VERSION = "' + version + b'"', b'VERSION = "' + v + b'"', 1) for v in (b"99.0.0", b"99.1.0")}
    site = FakeGitHub()
    site.publish("99.0.0", newer[b"99.0.0"])
    e2e.make_repo()
    (HOMEDIR / ".local" / "share" / "claude-code-mini" / "update-unfinished.json").write_text('{"version": "98.0.0"}')  # as when the computer was switched off
    g = Gui(app=[str(LAUNCHER)], environ=inst_env(CCMINI_GITHUB=site.url, CCMINI_LANG="en", ANTHROPIC_API_KEY=KEY_OK))

    def update(op="status", **body):
        try:
            return g.api("update", {"op": op, **body})
        except OSError:  # between the old process and the new one
            return {}

    def until(pred, seconds):
        end, u = time.time() + seconds, {}
        while time.time() < end and not pred(u := update()):
            time.sleep(0.4)
        return u

    try:
        cut = update()
        check("N19 the last update was cut off: the GUI says so when it starts, with a button to try again", cut.get("state") == "failed"
              and "Version 98.0.0 isn't installed: its update was cut off" in cut.get("line", "") and cut.get("can"), str(cut))
        found = update("check")
        check("N20 'Check for updates' in the GUI finds the newest release", found.get("state") == "available" and found.get("version") == "99.0.0"
              and found.get("can") and found.get("url", "").endswith("/releases/tag/v99.0.0"), str(found))
        g.api("send", {"text": "[[say:before the update]]"})
        g.turn_done(0)
        other = g.api("spawn", {})["slot"]
        old_run, sid = found["run"], g.api("slots")["items"][0]["session"]
        started = update("start")
        g.api("send", {"text": "[[say:while it installs]]"})
        ready = until(lambda u: u.get("state") in ("ready", "failed"), 600)
        said = [e.get("text", "") for e in g.events if e["type"] == "assistant"]
        check("N21 the update installs in the background while the conversation goes on",
              started.get("state") == "running" and ready.get("state") == "ready" and ready["current"].encode() == version
              and any("while it installs" in x for x in said), f"{started} {ready} {said}")
        g.api("send", {"slot": other, "text": "[[sleep:8:1]] a long one"})
        time.sleep(2)
        waiting = update("restart")
        after = until(lambda u: u.get("run") not in (None, old_run), 90)
        items = g.api("slots")["items"]
        first, second = g.replay(3), g.replay(3, other)
        check("N22 the restart waits until Claude is done, then the new version answers on the same address",
              waiting.get("state") == "waiting" and len(waiting.get("waiting", [])) == 1 and after.get("current") == "99.0.0"
              and any(e["type"] == "assistant" and "SELESAI" in e.get("text", "") for e in second), f"{waiting} {after} {''.join(g.out)[-600:]}")
        check("N23 both conversations are back, with their tab, history and cost",
              [x["id"] for x in items] == ["s1", other] and items[0]["session"] == sid and items[0]["cost"] != "$0.0000"
              and any(e["type"] == "assistant" and "before the update" in e.get("text", "") for e in first), f"{items} {str(first)[-600:]}")
        g.events.clear()
        g.listen()
        g.api("send", {"text": "[[say:after the restart]]"})
        g.wait(lambda e: e["type"] == "assistant" and "after the restart" in e.get("text", ""), 60)
        again = g.api("slots")["items"][0]["session"]
        check("N24 the conversation goes on in the same session", again == sid, f"{sid} -> {again}")
        site.publish("99.1.0", newer[b"99.1.0"].replace(b"\nclass UI(", b"\nraise RuntimeError('this one is broken')\nclass UI(", 1))
        update("check")
        update("start")
        broken = until(lambda u: u.get("state") in ("ready", "failed"), 600)
        installed = HOMEDIR / ".local" / "share" / "claude-code-mini" / "claude-code-mini.py"
        check("N25 a new version that doesn't start isn't installed: said with its error, and the one you have goes on",
              broken.get("state") == "failed" and "this one is broken" in broken.get("log", "") and "still have version 99.0.0" in broken["line"]
              and broken["current"] == "99.0.0" and installed.read_bytes() == newer[b"99.0.0"], str(broken))
        site.publish("99.2.0", newer[b"99.1.0"].replace(b"99.1.0", b"99.2.0", 1))
        update("check")
        run = update("start")["run"]
        until(lambda u: u.get("state") in ("ready", "failed"), 600)
        g.api("send", {"slot": other, "text": f"[[sh:{beat('restart')}]] interrupted"})
        ask, end = None, time.time() + 60
        while ask is None and time.time() < end:
            ask = next((e for e in g.replay(1, other) if e["type"] == "ask"), None)
        g.api("answer", {"slot": other, "id": ask["id"], "value": "yes"})
        while not beating("restart")[0] and time.time() < end:
            pass
        g.api("send", {"slot": other, "text": "a message for later"})
        update("restart", now=True)
        after = until(lambda u: u.get("run") not in (None, run), 90)
        check("N26b the command Claude was running stops with the restart", beating("restart") == [False])
        second = g.replay(4, other)
        logs = "".join(e.get("html", "") for e in second if e["type"] == "log")
        check("N26 'Restart now' while Claude works: it says that Claude was interrupted, and the unread message comes back",
              after.get("current") == "99.2.0" and "The restart after the update stopped Claude here" in logs
              and any(e["type"] == "prefill" and "a message for later" in e["text"] for e in second), f"{after} {str(second)[-900:]}")
        left = [p.name for p in (HOMEDIR / ".local" / "share" / "claude-code-mini").glob(".restart-*")]
        check("N27 the file for the restart (it has the page's token) is gone", not left, str(left))
    except Exception as e:
        check("GUI UPDATE (exception)", False, f"{type(e).__name__}: {e} {''.join(g.out)[-1200:]}")
    finally:
        if WIN:  # launcher -> python -> python -> claude.exe
            subprocess.run(["taskkill", "/PID", str(g.proc.pid), "/T", "/F"], capture_output=True)
        g.proc.kill()
        site.server.shutdown()


def stored_key():
    if WIN:
        return (reg_get("ANTHROPIC_API_KEY") or ("", 0))[0]
    return KEY_FILE.read_text().strip() if KEY_FILE.exists() else ""


def test_set_key():
    """claude-code-mini --set-key: ganti (rotate) key; terminal lama yang masih membawa key lama ikut memakai key baru."""
    def set_key(new, old_env):
        r = subprocess.run([str(LAUNCHER), "--set-key"], env=inst_env(ANTHROPIC_API_KEY=old_env),
                           input=(new + "\n").encode(), capture_output=True, timeout=120)
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")

    rc, out = set_key(KEY_BAD, KEY_OK)
    check("N14a --set-key: key yang ditolak Anthropic tidak menggantikan key lama",
          rc == 1 and "ditolak Anthropic (401)" in out and stored_key() == KEY_OK, out[-800:])
    rc, out = set_key(KEY_NEW, KEY_OK)
    mode_ok = WIN or (KEY_FILE.stat().st_mode & 0o777) == 0o600
    check("N14b --set-key: key baru dicek, disimpan (file 600 / env user), tidak tampil utuh di layar",
          rc == 0 and "API key baru disimpan" in out and stored_key() == KEY_NEW and mode_ok
          and KEY_NEW not in out and KEY_OK not in out, out[-800:])
    e2e.make_repo()
    log = OUT / "fakeapi.log"
    start = len(log.read_text(encoding="utf-8").splitlines())
    r = subprocess.run([str(LAUNCHER), str(e2e.REPO), "--model", "haiku", "-p", "[[say:pakai key baru]]"],
                       env=inst_env(ANTHROPIC_API_KEY=KEY_OK), stdin=subprocess.DEVNULL, capture_output=True,
                       timeout=300)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    tails = [json.loads(line).get("key_tail") for line in log.read_text(encoding="utf-8").splitlines()[start:]
             if '"key_tail"' in line]
    check("N14c terminal lama (env masih key lama) otomatis memakai key baru",
          r.returncode == 0 and "pakai key baru" in out and tails and set(tails) == {KEY_NEW[-6:]},
          f"tails={tails} {out[-600:]}")


def test_bash_on_windows():
    """install.sh di terminal bash Windows (Git Bash; MobaXterm/Cygwin serupa): harus mengarahkan ke PowerShell."""
    bash = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"
    if not bash.exists():
        print("skip N12: Git Bash tidak ada", flush=True)
        return
    r = subprocess.run([str(bash), (ROOT / "install.sh").as_posix()], env=inst_env(), stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    check("N12 install.sh di Git Bash: berhenti dan mengarahkan ke PowerShell (irm … | iex)",
          r.returncode == 1 and "terminal bash di Windows" in out and "install.ps1 | iex" in out, out[-800:])


def main():
    if WIN and not (os.environ.get("GITHUB_ACTIONS") or "--force" in sys.argv):
        print("skip: di Windows tes ini mengubah environment variable user; jalankan di CI atau dengan --force")
        return
    shutil.rmtree(HOMEDIR, ignore_errors=True)  # folder milik tes ini sendiri: instalasi harus mulai dari nol
    HOMEDIR.mkdir(parents=True)
    saved = {n: reg_get(n) for n in ("Path", "ANTHROPIC_API_KEY")} if WIN else {}
    fake = start_fake()
    try:
        test_interactive()
        test_again("--download" in sys.argv)
        test_gui_update()
        test_set_key()
        if WIN:
            test_bash_on_windows()
    finally:
        fake.terminate()
        for name, value in saved.items():
            reg_restore(name, value)
    print("FAILS:", ", ".join(fails) if fails else "none")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
