#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Imran Setiadi
"""
claude-code-mini - Claude Code versi mini yang jalan pakai API key (Claude Agent SDK).
https://github.com/imransetiadi/claude-code-mini

Tampilannya dibuat mirip Claude Code: kelihatan Claude lagi baca file apa,
ngedit apa (lengkap dengan diff bernomor baris), jalanin command apa, todo list,
hasil tool, lama kerja, token, biaya, dan pemakaian konteks. Command Bash dan tool
berisiko lain minta izin dulu, dan "jangan tanya lagi" bisa disimpan permanen
ke .claude/settings.local.json persis seperti Claude Code.

Instalasi (sekali) - Ubuntu 26.04 / Linux / macOS:
    git clone https://github.com/imransetiadi/claude-code-mini.git
    python3 claude-code-mini/claude-code-mini.py --setup
        # -> pasang library ke ~/.local/share/claude-code-mini/venv
        #    + bikin perintah `claude-code-mini` di ~/.local/bin
    echo 'export ANTHROPIC_API_KEY="sk-ant-..."' >> ~/.bashrc && source ~/.bashrc   # macOS: ~/.zshrc
    (Ubuntu: kalau muncul error venv/ensurepip, jalankan dulu: sudo apt install -y python3-venv)
    Library juga otomatis ditawarkan untuk dipasang kalau belum ada. Tidak perlu sudo / pip global.

Instalasi (sekali) - Windows 11, di PowerShell (Windows Terminal):
    winget install -e --id Python.Python.3.13      # Python 3.10+ (python.org / winget)
    winget install -e --id Git.Git                 # disarankan: Claude menjalankan command lewat Git Bash
    git clone https://github.com/imransetiadi/claude-code-mini.git   # atau download ZIP dari GitHub
    py claude-code-mini\\claude-code-mini.py --setup
        # -> library ke %USERPROFILE%\\.local\\share\\claude-code-mini\\venv
        #    + perintah claude-code-mini.exe di %USERPROFILE%\\.local\\bin
        #    + menampilkan perintah PowerShell untuk PATH dan API key (key tidak tampil di layar)
    Tanpa Git for Windows, Claude memakai PowerShell untuk menjalankan command.

Pakai:
    claude-code-mini /path/ke/repo        # atau: python3 claude-code-mini.py /path/ke/repo
    claude-code-mini /path/ke/repo --model sonnet --budget 5
    claude-code-mini /path/ke/repo --mode plan   # rencana dulu, eksekusi setelah disetujui
    claude-code-mini /path/ke/repo -c            # lanjutkan percakapan terakhir
    claude-code-mini /path/ke/repo -r            # pilih percakapan lama untuk dilanjutkan
    claude-code-mini /path/ke/repo -p "jelaskan repo ini"   # sekali jalan, lalu keluar
    claude-code-mini /path/ke/repo -p "/goal semua test di tests/ lulus"   # kerja terus sampai
                                                 # kondisi terpenuhi (exit code 3 kalau belum)
    claude-code-mini /path/ke/repo --yolo        # semua tool tanpa tanya (hati-hati!)
    claude-code-mini /path/ke/repo --gui         # tampilan GUI di browser (server lokal 127.0.0.1 + token)
    claude-code-mini /path/ke/repo --gui --no-browser   # di server: buka URL-nya lewat ssh -L 8765:127.0.0.1:8765
    claude-code-mini --setup                     # update library (claude-agent-sdk dkk.)
    git pull && python3 claude-code-mini.py --setup   # di folder clone: update script-nya juga

Di dalam sesi (ketik ? atau /help):
    !ls -la          jalankan command shell langsung, output-nya masuk konteks Claude
    @src/main.py     lampirkan file/folder ke pesan (Tab untuk melengkapi path)
    # selalu pakai pytest   simpan catatan ke CLAUDE.md (memori proyek)
    /tasks           pantau agent & command yang jalan di background (progres, log, output)
    /stop 2          hentikan tugas background nomor 2 (/stop all = semuanya)
    /goal kondisi    Claude kerja terus sampai kondisi terpenuhi (/goal = status, /goal clear = batal)
    Shift+Tab        ganti mode izin: default -> acceptEdits -> plan
    Esc / Ctrl+C     hentikan Claude saat sedang bekerja
    Ctrl+C 2x / Ctrl+D di prompt  -> keluar

Kolom chat tetap bisa dipakai saat Claude sedang bekerja (seperti Claude Code): pesan yang
dikirim saat itu langsung diteruskan dan dibaca Claude begitu langkah (tool) yang sedang jalan
selesai - tidak perlu menunggu giliran berakhir. /perintah, !command, dan # catatan yang diketik
saat Claude bekerja antre sampai giliran selesai; /tasks, /help, /status, /cost, /stop, /mode
langsung dijalankan.

Agent / command background tetap terpantau walau Claude sudah selesai menjawab:
progresnya (tool terakhir, jumlah tool, token, durasi, baris output terakhir) tampil
live di bawah prompt, log aktivitasnya muncul di layar, dan begitu selesai Claude
otomatis menanggapi hasilnya - persis seperti Claude Code.
"""

from __future__ import annotations

import argparse
import asyncio
import atexit
import base64
import contextlib
import difflib
import html as htmllib
import inspect
import io
import json
import logging
import os
import random
import re
import secrets
import select
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import warnings
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

# Prompt utama memakai prompt_toolkit (riwayat, Tab completion, Shift+Tab, paste, status live).
# readline cuma dipakai untuk pertanyaan singkat (izin, pilih nomor) lewat input() biasa.
# Python dari Homebrew / python.org di macOS memakai libedit; `gnureadline` (dipasang --setup
# di macOS kalau paket siap pakainya ada) memberi GNU readline asli, jadi dipakai duluan kalau ada.
try:
    import gnureadline as readline  # type: ignore[import-not-found]
except ImportError:
    try:
        import readline
    except ImportError:  # mis. Windows tanpa pyreadline
        readline = None  # type: ignore[assignment]

try:
    import termios
    import tty
except ImportError:  # Windows: tidak ada termios; tombol Esc dibaca lewat msvcrt
    termios = None  # type: ignore[assignment]
    tty = None  # type: ignore[assignment]
try:
    import msvcrt
except ImportError:  # selain Windows
    msvcrt = None  # type: ignore[assignment]

WINDOWS = os.name == "nt"

# ---------- bootstrap: pasang dependency sendiri ----------
# Ubuntu 23.04+ (termasuk 26.04) menolak `pip install` ke Python sistem (PEP 668:
# "externally-managed-environment"). Jadi script ini memasang library-nya sendiri ke
# virtualenv khusus di ~/.local/share/claude-code-mini/venv lalu menjalankan ulang dirinya di sana.
# (Windows juga di %USERPROFILE%\.local\share, bukan %LOCALAPPDATA%: Python dari Microsoft Store
#  mengalihkan tulisan ke AppData ke folder pribadinya, sehingga venv-nya tidak ditemukan dari luar.)
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "claude-code-mini"
VENV_DIR = DATA_DIR / "venv"
UPLOAD_DIR = DATA_DIR / "uploads"  # lampiran dari GUI (drag & drop / paste), dibersihkan setelah 14 hari
VENV_PY = VENV_DIR / ("Scripts/python.exe" if WINDOWS else "bin/python")
BIN_DIR = Path.home() / ".local" / "bin"
# Windows: launcher .exe (dibuat pip), bukan .cmd: Ctrl+C di file .cmd memunculkan "Terminate batch job (Y/N)?".
LAUNCHER = BIN_DIR / ("claude-code-mini.exe" if WINDOWS else "claude-code-mini")
PY_CMD = "py" if WINDOWS else "python3"  # cara memanggil Python di petunjuk yang dicetak
REQUIREMENTS = ["claude-agent-sdk>=0.2.178", "rich>=13", "prompt_toolkit>=3.0.40"]
# Opsional (macOS): hanya dari wheel siap pakai. Untuk Python yang sangat baru (mis. 3.15 dari Homebrew) wheel-nya
# belum ada, dan membangunnya butuh compiler C (Xcode Command Line Tools); gagal = dilewati, readline bawaan dipakai.
OPTIONAL_REQUIREMENTS = ["gnureadline"] if sys.platform == "darwin" else []
# Dipakai untuk cek apakah venv claude-code-mini sudah lengkap & cukup baru.
DEPS_CHECK = ("import rich.console, prompt_toolkit; "
              "from claude_agent_sdk import PermissionUpdate, list_sessions, TaskStartedMessage")


def quote_arg(s: str) -> str:
    """Kutip argumen supaya perintah yang dicetak bisa langsung disalin (PowerShell/cmd di Windows, sh selain itu)."""
    if WINDOWS:
        return f'"{s}"' if not s or any(c in s for c in " \t&()[]{}^=;!'+,`~$%@#") else s
    return shlex.quote(s)


_VT_ON = False  # Windows: escape sequence ANSI (warna, kursor) sudah diaktifkan di console


def enable_windows_vt() -> None:
    """Windows: aktifkan pemrosesan escape sequence ANSI di console (warna rich, spinner, output yang dicetak di atas
    prompt). Python tidak mengaktifkannya sendiri; tanpa ini kode warna tampil sebagai teks ←[32m. Dikembalikan
    seperti semula saat keluar."""
    global _VT_ON
    if not WINDOWS or _VT_ON:
        return
    try:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetStdHandle.restype = wintypes.HANDLE
        k32.GetStdHandle.argtypes = [wintypes.DWORD]
        k32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        restore = []
        for std in (-11, -12):  # STD_OUTPUT_HANDLE, STD_ERROR_HANDLE
            h = k32.GetStdHandle(wintypes.DWORD(std & 0xFFFFFFFF))
            mode = wintypes.DWORD()
            if not h or not k32.GetConsoleMode(h, ctypes.byref(mode)):
                continue  # bukan console (diarahkan ke file / pipe)
            # ENABLE_PROCESSED_OUTPUT | ENABLE_VIRTUAL_TERMINAL_PROCESSING
            if k32.SetConsoleMode(h, mode.value | 0x0001 | 0x0004):
                _VT_ON = True
                restore.append((h, mode.value))
        if restore:
            atexit.register(lambda: [k32.SetConsoleMode(h, m) for h, m in restore])
    except Exception:
        pass


def is_terminal(stream: Any) -> bool:
    """isatty() yang juga benar di Windows: di sana perangkat NUL (`< NUL`, stdin kosong di CI) ikut dianggap
    terminal oleh isatty(), jadi dicek lagi apakah benar-benar console (GetConsoleMode berhasil)."""
    try:
        if not stream.isatty():
            return False
    except (AttributeError, ValueError, OSError):
        return False
    if not WINDOWS or msvcrt is None:
        return True
    try:
        import ctypes
        from ctypes import wintypes

        handle = msvcrt.get_osfhandle(stream.fileno())
        mode = wintypes.DWORD()
        return bool(ctypes.windll.kernel32.GetConsoleMode(wintypes.HANDLE(handle), ctypes.byref(mode)))
    except Exception:
        return False


def setup_windows_console() -> None:
    """Windows: warna & kursor ANSI aktif di console, dan output yang diarahkan ke file / pipe memakai UTF-8
    (bawaannya cp1252, yang gagal menulis → ✓ / emoji). Hanya library bawaan: dipanggil juga oleh --setup."""
    if not WINDOWS:
        return
    enable_windows_vt()
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            if is_terminal(stream):
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")


def win_user_env(name: str) -> str:
    """Windows: environment variable milik user yang tersimpan permanen (registry HKCU\\Environment)."""
    if not WINDOWS:
        return ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return str(winreg.QueryValueEx(k, name)[0] or "")
    except OSError:
        return ""


def same_dir(a: str, b: Path) -> bool:
    a = os.path.expandvars(a.strip().strip('"'))
    return bool(a) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(str(b)))


def path_hint() -> str:
    """Perintah (sekali saja) supaya ~/.local/bin ada di PATH."""
    if WINDOWS:
        return ('$p = [Environment]::GetEnvironmentVariable("Path", "User"); '
                '[Environment]::SetEnvironmentVariable("Path", "$p;$HOME\\.local\\bin", "User"); '
                '$env:Path += ";$HOME\\.local\\bin"')
    rc = shell_rc()
    return f"echo 'export PATH=\"$HOME/.local/bin:$PATH\"' >> {rc} && source {rc}"


def key_hint() -> str:
    """Perintah untuk menyimpan (atau mengganti) API key tanpa menampilkannya di layar: --set-key."""
    on_path = any(same_dir(p, BIN_DIR) for p in os.environ.get("PATH", "").split(os.pathsep))
    if LAUNCHER.exists():
        return f"{'claude-code-mini' if on_path else quote_arg(str(LAUNCHER))} --set-key"
    return f"{PY_CMD} {quote_arg(os.path.abspath(sys.argv[0] or __file__))} --set-key"


# ---------- API key tersimpan: --set-key (ganti / rotate key) ----------
# macOS/Linux: ~/.config/claude-code-mini/api_key (600), dimuat blok installer di ~/.zshrc / ~/.bashrc dan juga dibaca
# claude-code-mini sendiri kalau ANTHROPIC_API_KEY kosong. Windows: environment variable user ANTHROPIC_API_KEY.
# rotated_keys berisi SHA-256 key lama yang sudah diganti (bukan key-nya): terminal yang dibuka sebelum key diganti
# masih membawa key lama di environment-nya, dan claude-code-mini lalu memakai key baru yang tersimpan.
CONFIG_DIR = Path.home() / ".config" / "claude-code-mini"
KEY_FILE = CONFIG_DIR / "api_key"
ROTATED_FILE = CONFIG_DIR / "rotated_keys"
KEY_RE = re.compile(r"^sk-ant-[A-Za-z0-9_-]{10,}$")
CONSOLE_KEYS_URL = "https://platform.claude.com/settings/keys"


def tilde(path: Path) -> str:
    """~/… untuk path di dalam folder home (lebih pendek dan tidak menampilkan nama user), path utuh kalau tidak."""
    try:
        return "~/" + path.relative_to(Path.home()).as_posix()
    except ValueError:
        return str(path)


def mask_key(key: str) -> str:
    """sk-ant-…wxyz: cukup untuk mengenali key di Console tanpa membocorkannya."""
    key = key.strip()
    return f"{key[:7]}…{key[-4:]}" if len(key) > 16 else "sk-ant-…"


def key_hash(key: str) -> str:
    import hashlib

    return hashlib.sha256(key.strip().encode()).hexdigest()


def saved_key() -> str:
    """Key yang tersimpan permanen (bukan yang ada di environment proses ini)."""
    if WINDOWS:
        return win_user_env("ANTHROPIC_API_KEY").strip()
    try:
        return KEY_FILE.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""


def rotated_hashes() -> set[str]:
    try:
        return set(ROTATED_FILE.read_text(encoding="utf-8").split())
    except OSError:
        return set()


def resolve_api_key() -> str | None:
    """Pilih key yang dipakai: ANTHROPIC_API_KEY dari environment, kecuali kosong atau key lama yang sudah diganti
    lewat --set-key; dalam dua kasus itu key yang tersimpan dipakai. Mengembalikan catatan untuk user, atau None."""
    env = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    saved = saved_key()
    if not saved or env == saved:
        return None
    if not env:
        os.environ["ANTHROPIC_API_KEY"] = saved
        return None
    if key_hash(env) in rotated_hashes():
        os.environ["ANTHROPIC_API_KEY"] = saved
        return (f"Memakai API key baru ({mask_key(saved)}); terminal ini masih membawa key lama di environment-nya. "
                "Buka terminal baru supaya program lain juga memakai key baru.")
    return None


def win_set_user_env(name: str, value: str) -> None:
    """Windows: simpan environment variable user (seperti [Environment]::SetEnvironmentVariable(..., "User"))."""
    import ctypes
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
    with contextlib.suppress(Exception):  # beri tahu Explorer: jendela yang dibuka sesudah ini membaca nilai baru
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 2, 5000, None)


def store_key(key: str) -> str:
    """Simpan key secara permanen; mengembalikan tempatnya (untuk ditampilkan)."""
    if WINDOWS:
        win_set_user_env("ANTHROPIC_API_KEY", key)
        return "environment variable user ANTHROPIC_API_KEY"
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        CONFIG_DIR.chmod(0o700)
    tmp = KEY_FILE.with_name(".api_key.new")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key + "\n")
    os.replace(tmp, KEY_FILE)
    KEY_FILE.chmod(0o600)
    return tilde(KEY_FILE)


def remember_rotated(*old_keys: str) -> None:
    """Catat SHA-256 key lama (maks. 50 terakhir) supaya terminal lama otomatis memakai key baru."""
    hashes = [h for h in (ROTATED_FILE.read_text(encoding="utf-8").split() if ROTATED_FILE.exists() else [])]
    for k in old_keys:
        if k and key_hash(k) not in hashes:
            hashes.append(key_hash(k))
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    fd = os.open(ROTATED_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(hashes[-50:]) + "\n")


def http_open(req: Any, timeout: float) -> Any:
    """urllib.request.urlopen yang juga jalan di Python tanpa sertifikat sistem (python.org di macOS sebelum
    "Install Certificates.command" dijalankan): kalau verifikasi sertifikat gagal, coba lagi dengan certifi."""
    import ssl
    import urllib.error
    import urllib.request

    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as e:
        if not isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
            raise
        try:
            import certifi  # ikut terpasang di venv (dependency httpx)
        except ImportError:
            raise e from None
        return urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context(cafile=certifi.where()))


def check_api_key(key: str) -> int:
    """Kode HTTP GET /v1/models dengan key ini (200 = diterima; gratis), 0 kalau tidak tersambung."""
    import urllib.error
    import urllib.request

    base = (os.environ.get("ANTHROPIC_BASE_URL") or "https://api.anthropic.com").rstrip("/")
    req = urllib.request.Request(f"{base}/v1/models", headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "User-Agent": "claude-code-mini"})
    try:
        with http_open(req, 20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


# Hanya baris yang isinya key literal (sk-ant-…). Baris seperti `export ANTHROPIC_API_KEY=$(op read …)` atau yang
# meng-export variabel lain sekaligus tidak disentuh.
EXPORT_KEY_RE = re.compile(r"""^\s*export\s+ANTHROPIC_API_KEY=(["']?)sk-ant-[A-Za-z0-9_-]+\1\s*(#.*)?$""")
LOAD_KEY_LINE = ('if [ -r "$HOME/.config/claude-code-mini/api_key" ]; then '
                 'read -r ANTHROPIC_API_KEY < "$HOME/.config/claude-code-mini/api_key"; export ANTHROPIC_API_KEY; fi')


def startup_key_exports() -> list[tuple[Path, int]]:
    """Baris `export ANTHROPIC_API_KEY=…` yang ditulis manual di file startup shell (file, nomor baris)."""
    zdot = Path(os.environ.get("ZDOTDIR") or Path.home())
    found = []
    for f in (zdot / ".zshrc", zdot / ".zshenv", zdot / ".zprofile", Path.home() / ".bashrc",
              Path.home() / ".bash_profile", Path.home() / ".profile"):
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        found += [(f, i) for i, line in enumerate(lines, 1) if EXPORT_KEY_RE.match(line)]
    return found


def replace_startup_exports(found: list[tuple[Path, int]]) -> None:
    """Ganti baris export manual dengan baris yang memuat key dari ~/.config/claude-code-mini/api_key."""
    for f in sorted({f for f, _ in found}):
        nums = {n for g, n in found if g == f}
        f = f.resolve()  # ~/.zshrc yang berupa symlink ke repo dotfiles: file aslinya yang diubah, symlink-nya tetap
        text = f.read_text(encoding="utf-8")
        lines = text.splitlines(keepends=True)
        for n in nums:  # file bisa berubah sejak diperiksa: hanya baris yang masih berupa export key yang diganti
            if n <= len(lines) and EXPORT_KEY_RE.match(lines[n - 1].rstrip("\r\n")):
                end = "\n" if lines[n - 1].endswith("\n") else ""
                lines[n - 1] = LOAD_KEY_LINE + end
        tmp = f.with_name(f".{f.name}.claude-code-mini.new")
        tmp.write_text("".join(lines), encoding="utf-8")
        with contextlib.suppress(OSError):
            os.chmod(tmp, f.stat().st_mode & 0o777)
        os.replace(tmp, f)


def set_key() -> None:
    """--set-key: ganti API key yang tersimpan (rotate). Key tidak pernah tampil di layar; dicek dulu ke Anthropic.
    Tanpa terminal (mis. `… --set-key < file`), key dibaca dari baris pertama stdin."""
    import getpass

    setup_windows_console()
    old = saved_key()
    env = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    where = "environment variable user ANTHROPIC_API_KEY" if WINDOWS else "~/.config/claude-code-mini/api_key"
    if old:
        print(f"API key sekarang: {mask_key(old)} ({where})")
    elif env:
        print(f"API key di terminal ini: {mask_key(env)} (belum tersimpan permanen)")
    else:
        print("Belum ada API key tersimpan.")
    interactive = is_terminal(sys.stdin)
    if interactive:
        print(f"Buat key baru di {CONSOLE_KEYS_URL} (awalnya sk-ant-…).")
    key = ""
    for _ in range(3 if interactive else 1):
        try:
            raw = (getpass.getpass("Tempel API key baru (tidak tampil di layar; Enter kosong = batal): ")
                   if interactive else sys.stdin.readline())
        except (EOFError, KeyboardInterrupt):
            print()
            raw = ""
        k = re.sub(r"\s", "", raw)
        if not k:
            _say("!", "Dibatalkan: key lama tetap dipakai.", "yellow")
            sys.exit(1)
        if not KEY_RE.match(k):
            _say("!", "Itu bukan API key Anthropic (harus diawali sk-ant-).", "yellow")
            continue
        if k == old:
            _say("✓", "Key ini sudah yang tersimpan; tidak ada yang diubah.", "green")
            sys.exit(0)
        print("→ Mengecek key ke Anthropic …", flush=True)
        code = check_api_key(k)
        if code == 200:
            _say("✓", "Key diterima Anthropic", "green")
        elif code in (401, 403):
            _say("!", f"Key ditolak Anthropic ({code}): salah ketik, sudah dihapus, atau dari workspace lain.",
                 "yellow")
            continue
        else:
            _say("!", f"Key belum bisa dicek (tidak tersambung, kode {code}). Key tetap disimpan.", "yellow")
        key = k
        break
    if not key:
        _say("✗", "Key tidak diganti: key lama tetap dipakai.", "red")
        sys.exit(1)
    try:
        place = store_key(key)
        # Key di environment hanya dianggap "key lama" kalau memang key yang digantikan: sama dengan yang tersimpan,
        # atau belum ada key tersimpan (instalasi manual dengan export). Key lain yang sengaja dipasang di terminal
        # ini (mis. workspace lain lewat direnv) tetap dihormati.
        replaced = [old] + ([env] if not old or env == old else [])
        remember_rotated(*(k for k in replaced if k and k != key))
    except OSError as e:
        _say("✗", f"Gagal menyimpan API key: {e}", "red")
        sys.exit(1)
    _say("✓", f"API key baru disimpan: {mask_key(key)} ({place})", "green")
    print("  claude-code-mini langsung memakai key baru, juga di terminal yang sudah terbuka.\n"
          "  claude-code-mini (atau GUI) yang sedang jalan masih memakai key lama sampai ditutup dan dibuka lagi.")
    if old or env:
        print(f"  Sudah dicoba dan jalan? Hapus key lama ({mask_key(old or env)}) di {CONSOLE_KEYS_URL}")
    found = [] if WINDOWS else startup_key_exports()
    if found:
        spots = ", ".join(f"{tilde(f)}:{n}" for f, n in found)
        _say("!", f"Key juga di-export manual di {spots}. Program lain yang membaca ANTHROPIC_API_KEY masih "
                  "mendapat key dari baris itu.", "yellow")
        answer = "n"  # Ctrl+C / Ctrl+D di pertanyaan ini = jangan ubah file startup
        if interactive:
            try:
                answer = input("  Ganti baris itu supaya memuat key yang tersimpan? [Y/n] ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
        if interactive and answer in ("", "y", "ya", "yes"):
            try:
                replace_startup_exports(found)
                _say("✓", "Diganti. Terminal baru memuat key yang tersimpan.", "green")
            except OSError as e:
                _say("!", f"Gagal mengubah file: {e}", "yellow")
        else:
            print(f"  Ganti sendiri baris itu dengan:\n    {LOAD_KEY_LINE}")
    sys.exit(0)


def shell_rc() -> str:
    """File konfigurasi shell user: ~/.zshrc (macOS default), ~/.bash_profile (bash di macOS), ~/.bashrc."""
    shell = os.path.basename(os.environ.get("SHELL", ""))
    if shell == "zsh":
        return "~/.zshrc"
    if shell == "bash" and sys.platform == "darwin":
        return "~/.bash_profile"
    return "~/.bashrc"


def _deps_ok() -> bool:
    """True kalau rich + prompt_toolkit + claude-agent-sdk (versi yang cukup baru) bisa dipakai di Python ini."""
    import importlib

    try:
        con = importlib.import_module("rich.console")
        importlib.import_module("prompt_toolkit")
        sdk = importlib.import_module("claude_agent_sdk")
    except ImportError:  # belum terpasang (mis. cuma ada python3-rich dari apt)
        return False
    # Versi terlalu lama juga dianggap belum terpasang -> pakai venv sendiri.
    needed = ("PermissionUpdate", "list_sessions", "TaskStartedMessage", "TaskProgressMessage")
    return hasattr(con, "Console") and all(hasattr(sdk, n) for n in needed)


def _reexec_in_venv() -> None:
    os.environ["CCMINI_BOOTSTRAPPED"] = "1"
    sys.stdout.flush()
    argv = [str(VENV_PY), os.path.abspath(__file__), *sys.argv[1:]]
    if WINDOWS:
        # os.execv di Windows tidak mengganti proses ini (shell mengira programnya sudah selesai), jadi jalankan
        # sebagai proses anak dan tunggu. Ctrl+C diurus proses anak; di sini diabaikan supaya anaknya tidak ikut
        # dimatikan (subprocess.call membunuh proses anak kalau KeyboardInterrupt muncul saat menunggu).
        signal.signal(signal.SIGINT, lambda *_: None)
        sys.exit(subprocess.call(argv))
    os.execv(str(VENV_PY), argv)


def install_deps() -> bool:
    """Buat/perbarui virtualenv claude-code-mini dan pasang library yang dibutuhkan."""
    if os.path.lexists(VENV_DIR):
        # venv lama yang rusak -> buat ulang: Python < 3.10 (mis. /usr/bin/python3 macOS = 3.9), Python asalnya sudah
        # dihapus (symlink menggantung), atau pembuatannya dulu terputus sebelum pip terpasang.
        try:
            ok = subprocess.run([str(VENV_PY), "-c", "import sys, pip; sys.exit(sys.version_info < (3, 10))"],
                                capture_output=True, timeout=120).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
        if not ok:
            import shutil

            print("→ Virtualenv lama tidak bisa dipakai (Python terlalu lama / rusak), dibuat ulang …", flush=True)
            shutil.rmtree(VENV_DIR, ignore_errors=True)
    if not VENV_PY.exists():
        print(f"→ Membuat virtualenv di {VENV_DIR} …", flush=True)
        try:
            r = subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], capture_output=True, text=True)
        except KeyboardInterrupt:  # venv setengah jadi (tanpa pip) jangan ditinggal
            import shutil

            shutil.rmtree(VENV_DIR, ignore_errors=True)
            raise
        if r.returncode != 0 or not VENV_PY.exists():
            import shutil

            shutil.rmtree(VENV_DIR, ignore_errors=True)
            detail = (r.stdout + r.stderr).strip()
            if detail:
                print(detail[-600:])
            if WINDOWS:
                print("✗ Gagal membuat virtualenv. Pakai Python dari python.org atau:\n"
                      "    winget install -e --id Python.Python.3.13\nlalu jalankan script ini lagi dengan Python itu.")
            else:
                print("✗ Gagal membuat virtualenv. Di Ubuntu/Debian pasang dulu paket venv:\n"
                      "    sudo apt install -y python3-venv\nlalu jalankan script ini lagi.")
            return False
    print(f"→ Memasang {', '.join(REQUIREMENTS)} …", flush=True)
    r = subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-U",
                        *REQUIREMENTS])
    if r.returncode != 0:
        print("✗ pip install gagal (lihat pesan di atas). Cek koneksi internet / proxy lalu coba lagi.")
        if WINDOWS:
            print("  Kalau pesannya 'Access is denied' / WinError 5 / 32: tutup dulu semua jendela claude-code-mini "
                  "yang masih jalan (file library-nya sedang dipakai), lalu ulangi.")
        return False
    if OPTIONAL_REQUIREMENTS:
        r = subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-U",
                            "--only-binary=:all:", *OPTIONAL_REQUIREMENTS], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"  ({', '.join(OPTIONAL_REQUIREMENTS)} dilewati: belum ada paket siap pakai untuk Python "
                  f"{sys.version_info.major}.{sys.version_info.minor} ini. Tidak masalah, claude-code-mini tetap "
                  "jalan normal.)", flush=True)
    return True


def _say(mark: str, text: str, color: str = "") -> None:
    """Satu baris output --setup. Sengaja tanpa rich (library belum tentu terpasang di Python ini)."""
    code = {"green": "32", "yellow": "33", "red": "31"}.get(color)
    if code and is_terminal(sys.stdout) and (_VT_ON or not WINDOWS):
        mark = f"\x1b[{code}m{mark}\x1b[0m"
    print(f"{mark} {text}", flush=True)


def build_windows_launcher(script: Path) -> Path:
    """Windows: buat claude-code-mini.exe lewat pip (launcher .exe standar, seperti pip.exe) dari paket kecil berisi
    satu entry point yang menjalankan `script`. Hasilnya di venv\\Scripts; setup() menyalinnya ke ~/.local/bin."""
    import hashlib
    import tempfile
    import zipfile

    name, ver = "ccmini_launch", "1.0"
    info = f"{name}-{ver}.dist-info"
    files = {
        f"{name}.py": ("import os, runpy, sys\n"
                       f"SCRIPT = {str(script)!r}\n\n\n"
                       "def main():\n"
                       "    os.environ['CCMINI_LAUNCHER'] = '1'\n"
                       "    sys.argv[0] = SCRIPT\n"
                       "    runpy.run_path(SCRIPT, run_name='__main__')\n"),
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: ccmini-launch\nVersion: {ver}\n"
                            "Summary: perintah claude-code-mini (dibuat oleh --setup)\n",
        f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: claude-code-mini\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        f"{info}/entry_points.txt": "[console_scripts]\nclaude-code-mini = ccmini_launch:main\n",
    }
    record = []
    for path, text in files.items():
        data = text.encode()
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        record.append(f"{path},sha256={digest},{len(data)}")
    files[f"{info}/RECORD"] = "\n".join(record + [f"{info}/RECORD,,"]) + "\n"
    with tempfile.TemporaryDirectory() as tmp:
        whl = Path(tmp) / f"{name}-{ver}-py3-none-any.whl"
        with zipfile.ZipFile(whl, "w", zipfile.ZIP_DEFLATED) as z:
            for path, text in files.items():
                z.writestr(path, text)
        r = subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                            "--force-reinstall", "--no-deps", "--no-index", str(whl)], capture_output=True, text=True)
    exe = VENV_DIR / "Scripts" / "claude-code-mini.exe"
    if r.returncode != 0 or not exe.is_file():
        raise OSError((r.stdout + r.stderr).strip()[-500:] or f"{exe} tidak terbentuk")
    return exe


def replace_file(src: Path, dst: Path) -> None:
    """Salin src ke dst. Windows tidak bisa menimpa .exe yang sedang jalan (mis. saat `claude-code-mini --setup`),
    tapi bisa mengganti namanya: file lama disingkirkan dulu dan dihapus pada setup berikutnya."""
    for old in dst.parent.glob(dst.name + ".old*"):
        with contextlib.suppress(OSError):
            old.unlink()
    if dst.exists():
        try:
            dst.unlink()
        except OSError:
            dst.replace(dst.with_name(f"{dst.name}.old{os.getpid()}"))
    shutil.copy2(src, dst)


def git_bash() -> str | None:
    """Windows: bash.exe dari Git for Windows (dicari seperti Claude Code mencarinya)."""
    cands = [os.environ.get("CLAUDE_CODE_GIT_BASH_PATH", "")]
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", ""),
                 str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs")):
        if base:
            cands.append(str(Path(base) / "Git" / "bin" / "bash.exe"))
    git = shutil.which("git")
    if git:  # ...\Git\cmd\git.exe -> ...\Git\bin\bash.exe
        cands.append(str(Path(git).resolve().parent.parent / "bin" / "bash.exe"))
    return next((c for c in cands if c and Path(c).is_file()), None)


def windows_engine_notes() -> None:
    """Windows: cek mesin Claude Code (claude.exe) dan shell yang akan dipakai Claude untuk menjalankan command."""
    r = subprocess.run([str(VENV_PY), "-c", "import claude_agent_sdk, pathlib; print((pathlib.Path("
                        "claude_agent_sdk.__file__).parent / '_bundled' / 'claude.exe').is_file())"],
                       capture_output=True, text=True)
    native = shutil.which("claude.exe") or (BIN_DIR / "claude.exe").is_file()
    if r.stdout.strip() == "True":
        _say("✓", "Mesin Claude Code: claude.exe bawaan claude-agent-sdk", "green")
    elif native:
        _say("✓", "Mesin Claude Code: claude.exe yang terpasang di komputer ini", "green")
    else:
        _say("!", "Mesin Claude Code (claude.exe) tidak ikut terpasang: paket claude-agent-sdk untuk komputer ini "
                  "(mis. Windows ARM64) tidak membawanya. Pasang sekali di PowerShell:", "yellow")
        print("    irm https://claude.ai/install.ps1 | iex\n  atau pakai Python versi x64, lalu ulangi --setup.")
    bash = git_bash()
    if bash:
        _say("✓", f"Git Bash: {bash} (Claude menjalankan command lewat Bash)", "green")
    else:
        _say("!", "Git for Windows belum terpasang: Claude akan menjalankan command lewat PowerShell.\n"
                  "  Disarankan pasang Git (Claude Code paling lancar dengan Bash), lalu buka terminal baru:", "yellow")
        print("    winget install -e --id Git.Git")


def setup() -> None:
    """--setup: pasang/update library ke venv sendiri, salin script ke DATA_DIR, buat perintah `claude-code-mini`.
    Sengaja cuma memakai library bawaan Python dan dijalankan sebelum rich/claude-agent-sdk di-import: di Windows,
    file library yang sedang dipakai proses ini tidak bisa ditimpa pip."""
    setup_windows_console()
    if not install_deps():
        sys.exit(1)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    src, dst = Path(__file__).resolve(), DATA_DIR / "claude-code-mini.py"
    # Folder data bisa dicapai lewat symlink/junction ($HOME dipindah, /tmp di macOS): bandingkan file-nya, bukan teksnya.
    same = dst.exists() and os.path.samefile(src, dst)
    if not same:
        tmp = dst.with_name(".claude-code-mini.py.copy")
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)  # salinan yang terputus di tengah tidak meninggalkan script terpotong
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if WINDOWS:
            replace_file(build_windows_launcher(dst), LAUNCHER)
        else:  # ditulis ke file sementara lalu diganti: symlink lama di tempat itu tidak ikut tertimpa isinya
            tmp = LAUNCHER.with_name(".claude-code-mini.new")
            tmp.write_text(f'#!/bin/sh\nexport CCMINI_LAUNCHER=1\n'
                           f'[ -x "{VENV_PY}" ] || {{ echo "claude-code-mini: virtualenv-nya rusak atau hilang. '
                           f'Jalankan lagi installer atau: python3 \\"{dst}\\" --setup" >&2; exit 1; }}\n'
                           f'exec "{VENV_PY}" "{dst}" "$@"\n')
            tmp.chmod(0o755)
            os.replace(tmp, LAUNCHER)
    except OSError as e:
        _say("✗", f"Gagal membuat perintah claude-code-mini: {e}", "red")
        print(f"  Tetap bisa dijalankan dengan: {quote_arg(str(VENV_PY))} {quote_arg(str(dst))} <folder-repo>")
        sys.exit(1)
    _say("✓", f"Library terpasang ({VENV_DIR})", "green")
    _say("✓", f"Perintah claude-code-mini dibuat ({LAUNCHER} → {dst})", "green")
    if WINDOWS:
        windows_engine_notes()
    if os.environ.get("CCMINI_INSTALLER"):  # install.sh / install.ps1 mengurus PATH, API key dan pesan penutupnya
        return
    paths = os.environ.get("PATH", "").split(os.pathsep)
    if not any(same_dir(p, BIN_DIR) for p in paths):
        if WINDOWS and any(same_dir(p, BIN_DIR) for p in win_user_env("Path").split(";")):
            _say("!", f"{BIN_DIR} sudah ada di PATH user, tapi belum terbaca di terminal ini: buka terminal baru.",
                 "yellow")
        elif WINDOWS:
            _say("!", f"{BIN_DIR} belum ada di PATH. Jalankan ini di PowerShell (sekali saja):", "yellow")
            print(f"    {path_hint()}")
        else:
            _say("!", "~/.local/bin belum ada di PATH. Jalankan ini (sekali saja):", "yellow")
            print(f"    {path_hint()}")
    if not os.environ.get("ANTHROPIC_API_KEY") and not saved_key():
        _say("!", "ANTHROPIC_API_KEY belum di-set. Simpan sekali dengan (key tidak tampil di layar):", "yellow")
        print(f"    {key_hint()}")
    example = r"C:\path\ke\repo" if WINDOWS else "/path/ke/repo"
    if not same:
        print(f"\nCoba: claude-code-mini {example}\n"
              f"Versi baru (setelah git pull / edit {src.name}) dipasang dengan: {PY_CMD} {quote_arg(str(src))} --setup")
    else:
        print(f"\nCoba: claude-code-mini {example}  ·  library sudah diperbarui")


GITHUB_REPO = "imransetiadi/claude-code-mini"
UPDATE_FILE = DATA_DIR / "update-check.json"


def blob_sha(data: bytes) -> str:
    """SHA blob git dari isi file (akhir baris CRLF dianggap LF): sama dengan "sha" file itu di GitHub."""
    import hashlib

    data = data.replace(b"\r\n", b"\n")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def update_self() -> None:
    """--update: unduh claude-code-mini.py terbaru dari GitHub ke folder instalasi, lalu jalankan --setup dengan
    versi itu (library ikut diperbarui). Hanya memakai library bawaan Python, seperti --setup."""
    import ast
    import json
    import urllib.request

    setup_windows_console()
    repo = os.environ.get("CCMINI_REPO") or GITHUB_REPO
    ref = os.environ.get("CCMINI_REF") or "main"
    url = f"https://raw.githubusercontent.com/{repo}/{ref}/claude-code-mini.py"
    print(f"→ Mengunduh claude-code-mini.py terbaru ({ref}) …", flush=True)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "claude-code-mini"})
        with http_open(req, 60) as r:
            data = r.read()
        ast.parse(data.decode("utf-8"))
        if b"def bootstrap" not in data:
            raise ValueError("bukan claude-code-mini.py")
    except Exception as e:
        _say("✗", f"Gagal mengambil versi terbaru dari {url}: {e}", "red")
        sys.exit(1)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    dst = DATA_DIR / "claude-code-mini.py"
    new_sha = blob_sha(data)
    if dst.exists() and blob_sha(dst.read_bytes()) == new_sha:
        _say("✓", "Sudah versi terbaru. Library tetap diperiksa dan diperbarui.", "green")
    else:
        tmp = DATA_DIR / ".claude-code-mini.py.new"
        tmp.write_bytes(data)
        os.replace(tmp, dst)
        _say("✓", "claude-code-mini diperbarui ke versi terbaru.", "green")
    with contextlib.suppress(OSError):
        UPDATE_FILE.write_text(json.dumps({"checked": time.time(), "remote": new_sha}), encoding="utf-8")
    sys.exit(subprocess.call([sys.executable, str(dst), "--setup"]))


def install_facts() -> dict[str, str]:
    """Versi yang terpasang: script (awal sha blob git), library di venv, dan mesin Claude Code bawaan SDK."""
    facts = {"script": "", "sdk": "", "rich": "", "prompt_toolkit": "", "engine": ""}
    with contextlib.suppress(OSError):
        facts["script"] = blob_sha(Path(__file__).read_bytes())[:7]
    code = ("import json, importlib.metadata as m, pathlib\n"
            "out = {}\n"
            "for key, name in (('sdk', 'claude-agent-sdk'), ('rich', 'rich'), ('prompt_toolkit', 'prompt_toolkit')):\n"
            "    try:\n        out[key] = m.version(name)\n    except Exception:\n        out[key] = ''\n"
            "try:\n"
            "    import claude_agent_sdk\n"
            "    v = pathlib.Path(claude_agent_sdk.__file__).parent / '_bundled' / 'claude.version'\n"
            "    out['engine'] = v.read_text().split()[0]\n"
            "except Exception:\n    out['engine'] = ''\n"
            "print(json.dumps(out))\n")
    py = str(VENV_PY) if VENV_PY.exists() else sys.executable
    with contextlib.suppress(Exception):
        import json

        r = subprocess.run([py, "-c", code], capture_output=True, text=True, timeout=60)
        facts.update({k: str(v) for k, v in json.loads(r.stdout.strip().splitlines()[-1]).items()})
    return facts


def show_version() -> None:
    f = install_facts()
    print(f"claude-code-mini {f['script'] or '?'} · Python {sys.version.split()[0]}"
          + (f" · claude-agent-sdk {f['sdk']}" if f["sdk"] else "")
          + (f" · Claude Code {f['engine']}" if f["engine"] else ""))
    sys.exit(0)


def doctor() -> None:
    """--doctor: periksa instalasi dari ujung ke ujung (versi, library, perintah, PATH, API key, koneksi) dan beri
    tahu cara memperbaiki yang bermasalah. Hanya library bawaan Python; tidak ada yang diubah."""
    import json
    import platform
    import urllib.request

    setup_windows_console()
    bad = warn = 0

    def row(mark: str, label: str, text: str, hint: str = "") -> None:
        nonlocal bad, warn
        bad += mark == "✗"
        warn += mark == "!"
        _say(mark, f"{label:<10} {text}", {"✓": "green", "!": "yellow", "✗": "red"}[mark])
        if hint:
            print(f"             → {hint}")

    print("✻ claude-code-mini --doctor")
    f = install_facts()
    remote = ""
    offline = os.environ.get("CCMINI_NO_UPDATE_CHECK") or os.environ.get("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")
    with contextlib.suppress(Exception):
        if offline:
            raise RuntimeError("cek versi dimatikan")
        req = urllib.request.Request(
            f"https://api.github.com/repos/{os.environ.get('CCMINI_REPO') or GITHUB_REPO}/contents/claude-code-mini.py"
            f"?ref={os.environ.get('CCMINI_REF') or 'main'}",
            headers={"User-Agent": "claude-code-mini", "Accept": "application/vnd.github+json"})
        with http_open(req, 8) as r:
            remote = str(json.load(r).get("sha") or "")
    where = tilde(Path(__file__).resolve())
    if remote and f["script"] and not remote.startswith(f["script"]):
        row("!", "Versi", f"{f['script']} ({where}) · ada versi lebih baru di GitHub", "claude-code-mini --update")
    else:
        row("✓", "Versi", f"{f['script'] or '?'} ({where})" + (" · sama dengan GitHub" if remote else
                                                               " · belum bisa dibandingkan dengan GitHub"))
    row("✓", "Sistem", f"{platform.system()} {platform.release()} · {platform.machine()} · Python "
                       f"{sys.version.split()[0]} ({sys.executable})")
    if f["sdk"] and f["rich"] and f["prompt_toolkit"]:
        row("✓", "Library", f"claude-agent-sdk {f['sdk']} · rich {f['rich']} · prompt_toolkit {f['prompt_toolkit']}")
    else:
        row("✗", "Library", "belum lengkap di " + tilde(VENV_DIR), f"{PY_CMD} {quote_arg(os.path.abspath(__file__))} --setup")
    if f["engine"]:
        row("✓", "Mesin", f"Claude Code {f['engine']} (bawaan claude-agent-sdk)")
    elif shutil.which("claude"):
        row("✓", "Mesin", f"Claude Code dari PATH ({shutil.which('claude')})")
    else:
        row("✗", "Mesin", "Claude Code tidak ditemukan", "jalankan --setup lagi; di Windows ARM64 pasang lewat: "
                                                         "irm https://claude.ai/install.ps1 | iex")
    on_path = any(same_dir(x, BIN_DIR) for x in os.environ.get("PATH", "").split(os.pathsep))
    if LAUNCHER.exists() and on_path:
        row("✓", "Perintah", f"{tilde(LAUNCHER)} (ada di PATH)")
    elif LAUNCHER.exists():
        row("!", "Perintah", f"{tilde(LAUNCHER)} ada, tapi {tilde(BIN_DIR)} belum ada di PATH", path_hint())
    else:
        row("✗", "Perintah", "perintah claude-code-mini belum dibuat", f"{PY_CMD} {quote_arg(os.path.abspath(__file__))} --setup")
    env_key, stored = os.environ.get("ANTHROPIC_API_KEY", "").strip(), saved_key()
    key = stored if stored and (not env_key or key_hash(env_key) in rotated_hashes()) else env_key
    if not key:
        row("✗", "API key", "belum ada", key_hint())
    else:
        src = "tersimpan" if key == stored else "dari environment terminal ini"
        code = check_api_key(key)
        if code == 200:
            row("✓", "API key", f"{mask_key(key)} ({src}) · diterima Anthropic")
        elif code in (401, 403):
            row("✗", "API key", f"{mask_key(key)} ({src}) · ditolak Anthropic ({code})",
                f"buat key baru di {CONSOLE_KEYS_URL}, lalu: {key_hint()}")
        else:
            row("!", "API key", f"{mask_key(key)} ({src}) · belum bisa dicek: api.anthropic.com tidak terjangkau "
                                f"(kode {code})", "cek koneksi internet, proxy, atau firewall")
    if shutil.which("git"):
        row("✓", "Git", "terpasang" + (f" · Git Bash: {git_bash()}" if WINDOWS and git_bash() else ""))
    else:
        row("!", "Git", "belum terpasang (opsional; /rewind dan info branch butuh git)",
            "winget install -e --id Git.Git" if WINDOWS else
            ("xcode-select --install" if sys.platform == "darwin" else "sudo apt install -y git"))
    print()
    if bad:
        _say("✗", f"{bad} masalah perlu diperbaiki" + (f", {warn} peringatan" if warn else "") + ".", "red")
    elif warn:
        _say("!", f"Bisa dipakai, dengan {warn} peringatan.", "yellow")
    else:
        _say("✓", "Semua beres.", "green")
    sys.exit(1 if bad else 0)


def bootstrap() -> None:
    setup_windows_console()
    if sys.version_info < (3, 10):
        sys.exit(f"✗ Butuh Python 3.10 atau lebih baru (sekarang {sys.version.split()[0]}).")
    if "--setup" in sys.argv[1:]:  # dikerjakan sebelum library berat di-import (lihat setup())
        setup()
        sys.exit(0)
    if "--update" in sys.argv[1:]:
        update_self()
    if "--set-key" in sys.argv[1:]:  # cuma library bawaan: tetap jalan walau library belum terpasang
        set_key()
    if "--doctor" in sys.argv[1:]:
        doctor()
    if "--version" in sys.argv[1:]:
        show_version()
    if _deps_ok():
        return
    reqs = " ".join(quote_arg(r) for r in REQUIREMENTS)
    if os.environ.get("CCMINI_BOOTSTRAPPED"):
        sys.exit(f"✗ Library masih belum bisa di-import setelah instalasi.\n"
                 f"  Coba manual: {quote_arg(str(VENV_PY))} -m pip install -U {reqs}")
    if VENV_PY.exists() and Path(sys.prefix).resolve() != VENV_DIR.resolve():
        check = subprocess.run([str(VENV_PY), "-c", DEPS_CHECK], capture_output=True)
        if check.returncode == 0:
            _reexec_in_venv()  # sudah terpasang sebelumnya -> langsung pakai
    print("Library yang dibutuhkan (claude-agent-sdk, rich, prompt_toolkit) belum terpasang / perlu diperbarui.",
          flush=True)
    if not is_terminal(sys.stdin):
        sys.exit(f"Jalankan sekali: {PY_CMD} {quote_arg(sys.argv[0])} --setup\n"
                 f"atau pasang manual: {PY_CMD} -m venv {quote_arg(str(VENV_DIR))} && "
                 f"{quote_arg(str(VENV_PY))} -m pip install -U {reqs}")
    try:
        ans = input(f"Pasang otomatis ke {VENV_DIR}? (tidak butuh {'admin' if WINDOWS else 'sudo'}) [Y/n] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        sys.exit(1)
    if ans not in ("", "y", "ya", "yes"):
        sys.exit("Dibatalkan.")
    if not install_deps():
        sys.exit(1)
    _reexec_in_venv()


if __name__ == "__main__":
    bootstrap()

try:
    from rich.console import Console, Group
    from rich.live import Live
    from rich.markdown import CodeBlock, Markdown
    from rich.markup import escape as rich_escape
    from rich.padding import Padding
    from rich.panel import Panel
    from rich.spinner import Spinner
    from rich.text import Text
except ImportError:
    sys.exit(f"Library 'rich' belum terpasang. Jalankan: {PY_CMD} claude-code-mini.py --setup")

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.application import in_terminal, run_in_terminal
    from prompt_toolkit.application.current import get_app, set_app
    from prompt_toolkit.completion import Completer, Completion
    from prompt_toolkit.filters import Condition
    from prompt_toolkit.formatted_text import ANSI
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.keys import Keys
    from prompt_toolkit.styles import Style
except ImportError:
    sys.exit(f"Library 'prompt_toolkit' belum terpasang. Jalankan: {PY_CMD} claude-code-mini.py --setup")

try:
    from claude_agent_sdk import (
        AssistantMessage,
        ClaudeAgentOptions,
        ClaudeSDKClient,
        ClaudeSDKError,
        CLINotFoundError,
        PermissionResultAllow,
        PermissionResultDeny,
        PermissionUpdate,
        ResultMessage,
        SystemMessage,
        TextBlock,
        ThinkingBlock,
        ToolPermissionContext,
        ToolResultBlock,
        ToolUseBlock,
        UserMessage,
    )
except ImportError:
    sys.exit(f"Library 'claude-agent-sdk' belum terpasang / terlalu lama. Jalankan: {PY_CMD} claude-code-mini.py --setup")

# Fitur dari SDK versi baru. Kalau SDK-nya lama, fitur ini dimatikan tanpa bikin crash.
try:
    from claude_agent_sdk import get_session_messages, list_sessions
except ImportError:
    get_session_messages = list_sessions = None  # type: ignore[assignment]
try:
    from claude_agent_sdk import delete_session, rename_session
except ImportError:
    delete_session = rename_session = None  # type: ignore[assignment]
try:  # potongan jawaban yang sedang ditulis (include_partial_messages), untuk streaming di GUI
    from claude_agent_sdk.types import StreamEvent
except ImportError:
    StreamEvent = ()  # type: ignore[assignment,misc]
try:
    from claude_agent_sdk import ConversationResetMessage, RateLimitEvent
except ImportError:  # isinstance(x, ()) selalu False
    ConversationResetMessage = RateLimitEvent = ()  # type: ignore[assignment,misc]
try:  # event tugas background (agent / command / monitor)
    from claude_agent_sdk import (
        TaskNotificationMessage,
        TaskProgressMessage,
        TaskStartedMessage,
        TaskUpdatedMessage,
    )
except ImportError:
    TaskNotificationMessage = TaskProgressMessage = TaskStartedMessage = TaskUpdatedMessage = ()  # type: ignore[assignment,misc]
TASK_EVENTS = tuple(c for c in (TaskStartedMessage, TaskProgressMessage, TaskUpdatedMessage, TaskNotificationMessage)
                    if isinstance(c, type))


def isolate_cli_from_ctrl_c() -> None:
    """Ctrl+C di terminal dikirim ke SELURUH process group - termasuk mesin Claude Code (proses anak),
    yang lalu mematikan semua tugas background-nya dan keluar. Jalankan mesin itu di session sendiri,
    jadi Ctrl+C cuma diterima script ini, yang meneruskannya sebagai 'interrupt' biasa.
    Windows: Ctrl+C dikirim ke semua proses di console yang sama; proses di process group baru tidak menerimanya."""
    try:
        import anyio
    except ImportError:
        return
    orig = getattr(anyio, "open_process", None)
    if orig is None or getattr(orig, "_ccmini", False):
        return

    async def open_process(*args: Any, **kwargs: Any) -> Any:
        if WINDOWS:
            kwargs["creationflags"] = (kwargs.get("creationflags") or 0) | subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs.setdefault("start_new_session", True)
        return await orig(*args, **kwargs)

    open_process._ccmini = True  # type: ignore[attr-defined]
    anyio.open_process = open_process


isolate_cli_from_ctrl_c()


setup_windows_console()
console = Console(highlight=False)

# Log internal SDK disembunyikan; error-nya ditampilkan sendiri dengan pesan yang lebih jelas.
logging.getLogger("claude_agent_sdk").setLevel(logging.CRITICAL)
# Sengaja: tool baca-saja (AUTO_TOOLS) memang tidak perlu lewat can_use_tool.
warnings.filterwarnings("ignore", message="can_use_tool will not be invoked")

# Pesan stderr CLI yang cuma bikin berisik (bukan error).
STDERR_NOISE = ("claude.ai connectors are disabled",)


def on_cli_stderr(line: str) -> None:
    line = line.rstrip()
    if line and not any(n in line for n in STDERR_NOISE):
        console.print(Text(line, style="dim"))

DEFAULT_MODEL = "claude-opus-5-5"
MODEL_ALIASES = {
    "opus": "claude-opus-5-5",
    "sonnet": "claude-sonnet-5-5",
    "haiku": "claude-haiku-5-5",
    "fable": "claude-fable-5-2",
}
# Tabel di atas hanya cadangan: begitu tersambung, alias dan keterangan model diambil dari mesin Claude Code sendiri
# (load_models), jadi alias selalu menunjuk model terbaru yang dikenal mesinnya.
MODEL_INFO: dict[str, dict[str, Any]] = {}  # id model -> {"alias", "desc", "efforts"}


def model_label(model: str) -> str:
    """Keterangan singkat sebuah model untuk daftar pilihan: 'Sonnet 5.5 · $2/$10 per Mtok'."""
    parts = [x.strip() for x in str(MODEL_INFO.get(model, {}).get("desc") or "").split("·") if x.strip()]
    if not parts:
        return ""
    price = parts[-1].split(" (")[0] if len(parts) > 1 and "$" in parts[-1] else ""  # tanpa catatan dalam kurung
    return parts[0] + (f" · {price}" if price else "")
# Batas ukuran satu pesan dari mesin Claude ke script. Bawaan SDK cuma 1 MB, jadi output
# tool yang besar (file panjang, log, gambar) bikin error "exceeded maximum buffer size".
DEFAULT_BUFFER_MB = 64
MAX_RECOVERY = 3  # berapa kali boleh auto-recovery berturut-turut sebelum menyerah
MODES = ["default", "acceptEdits", "plan", "auto", "bypassPermissions", "dontAsk"]
MODE_CYCLE = ["default", "acceptEdits", "plan"]  # urutan Shift+Tab, sama seperti Claude Code
MODE_LABEL = {
    "default": "? tanya dulu sebelum edit & command",
    "acceptEdits": "⏵⏵ auto-terima edit",
    "plan": "⏸ plan mode",
    "auto": "⏵ auto mode",
    "bypassPermissions": "⚠ YOLO: tanpa izin",
    "dontAsk": "dontAsk",
}
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
EFFORT_LABEL = {"": "bawaan model", "low": "low · cepat", "medium": "medium", "high": "high",
                "xhigh": "xhigh", "max": "max · paling teliti"}
EFFORT_DEFAULT_WORDS = ("auto", "bawaan", "default", "reset")

# Tool yang aman (cuma baca / catatan) -> langsung jalan tanpa tanya.
# Edit file otomatis diizinkan oleh mode "acceptEdits". Sisanya (Bash, dll) ditanya dulu.
AUTO_TOOLS = ["Read", "Glob", "Grep", "TodoWrite", "WebSearch", "WebFetch"]

BELL_AFTER = 30.0  # detik: bunyi bel terminal kalau Claude selesai / bertanya setelah bekerja selama ini
# Tool yang tidak boleh dipakai Claude di sini (kosong: AskUserQuestion dijawab lewat panel pertanyaan).
BLOCKED_TOOLS: list[str] = []
# AskUserQuestion tanpa ada yang bisa menjawab (mode -p tanpa terminal): Claude diminta memutuskan sendiri.
SKIP_ANSWER_MSG = ("User memilih tidak menjawab dan menyerahkan keputusannya kepadamu. Pilih opsi yang paling masuk "
                   "akal, sebutkan pilihanmu dan alasannya singkat, lalu lanjutkan.")
NO_ANSWER_MSG = ("Tidak ada user yang bisa menjawab pertanyaan ini sekarang (berjalan tanpa terminal). Pilih sendiri "
                 "opsi yang paling masuk akal, sebutkan asumsimu di jawaban, lalu lanjutkan.")

# Riwayat prompt (format prompt_toolkit). Riwayat lama dari versi readline dipindahkan sekali.
HISTORY_FILE = Path.home() / ".claude-code-mini_history"
# Riwayat dari versi lama script ini (dulu bernama "ngoding") ikut dipindahkan sekali.
LEGACY_HISTORY_FILE = Path.home() / ".ngoding_history_v2"  # sudah format prompt_toolkit -> cukup disalin
OLD_HISTORY_FILES = (Path.home() / ".ngoding_history", Path.home() / ".ngoding_history_libedit")  # format readline
MAX_MENTION_BYTES = 200_000  # batas isi satu file yang dilampirkan lewat @mention
MAX_SHELL_CONTEXT = 30_000  # batas output "!command" yang dikirim ke Claude
BIG_PASTE_BYTES = 32 * 1024  # tempelan teks sebesar ini jadi lampiran .txt (sama dengan GUI)
SPINNER_VERBS = ["Berpikir", "Mengulik", "Meracik", "Menimbang", "Ngoding", "Merenung", "Menelusuri", "Menyusun"]
TOOL_LABEL = {"TodoWrite": "Update Todos", "Edit": "Update", "MultiEdit": "Update", "AskUserQuestion": "Pertanyaan"}
MAX_TASK_LINES = 4  # baris tugas background yang tampil live di bawah prompt / spinner
TERMINAL_STATUSES = {"completed", "failed", "stopped", "killed"}
PROMPT_TEXT = "\x1b[1;36m› \x1b[0m"
PT_STYLE = Style.from_dict({"bottom-toolbar": "noreverse"})

LOCAL_COMMANDS = {
    "/help": "tampilkan bantuan ini",
    "/status": "info sesi: model, mode, folder, session id",
    "/cost": "total biaya sesi ini",
    "/context": "pemakaian context window",
    "/copy": "salin jawaban terakhir Claude ( /copy 2 = blok kode nomor 2 )",
    "/export": "simpan percakapan ini ke file Markdown ( /export nama.md )",
    "/mcp": "server MCP di proyek ini (.mcp.json) dan statusnya",
    "/model": "ganti model: opus, sonnet, haiku, fable, atau id lengkap",
    "/effort": "seberapa keras Claude berpikir: low, medium, high, xhigh, max ( /effort auto = bawaan model )",
    "/mode": "ganti mode izin (atau tekan Shift+Tab)",
    "/allow": "lihat tool yang diizinkan ( /allow reset = hapus izin sesi )",
    "/tasks": "pantau agent/command background ( /tasks 2 = detail & log, /tasks log = on/off log )",
    "/stop": "hentikan tugas background ( /stop 2, /stop all )",
    "/goal": "kerja terus sampai kondisi terpenuhi (/goal = status, clear = batal)",
    "/resume": "lanjutkan percakapan lama di folder ini ( /resume ID = langsung ke percakapan itu )",
    "/rewind": "kembalikan file ke kondisi sebelum prompt tertentu",
    "/diff": "lihat perubahan: /diff (belum di-commit) · /diff turn (giliran terakhir) · /diff branch · /diff stat",
    "/commit": "commit semua perubahan; tanpa pesan = Claude yang menulis pesannya ( /commit <pesan> )",
    "/pr": "push branch + buat pull request GitHub (judul & deskripsi ditulis Claude, butuh gh)",
    "/run": "aksi proyek dari .claude-code-mini.json / t3.json ( /run = daftar, /run test = jalankan )",
    "/worktree": "info worktree sesi ini (mulai di worktree baru: claude-code-mini --worktree nama)",
    "/clear": "mulai percakapan baru (konteks lama dibuang)",
    "/exit": "keluar",
}

SHORTCUTS_TEXT = """\
[bold]Shortcut:[/]
  [cyan]![/][dim]command[/]        jalankan command shell langsung (output masuk konteks Claude)
  [cyan]@[/][dim]path[/]           lampirkan file/folder ke pesan (Tab untuk melengkapi)
  [cyan]Ctrl+V[/]          tempel gambar/screenshot dari clipboard sebagai lampiran (Windows Terminal: [cyan]Alt+V[/]);
                  file gambar yang diseret ke terminal juga otomatis jadi lampiran
  [cyan]#[/][dim] catatan[/]       simpan catatan ke CLAUDE.md (memori proyek)
  [cyan]Tab[/]             lengkapi /perintah dan @path
  [cyan]Shift+Tab[/]       ganti mode izin: default → acceptEdits → plan
  [cyan]Esc[/] / [cyan]Ctrl+C[/]    hentikan Claude saat sedang bekerja (juga saat menanggapi tugas background)
  [cyan]Ctrl+C 2x[/] / [cyan]Ctrl+D[/]  keluar
  akhiri baris dengan [cyan]\\\\[/] atau [cyan]Alt+Enter[/]  pesan multi-baris (paste multi-baris otomatis jadi satu pesan)
[bold]Salin:[/] [cyan]/copy[/] jawaban terakhir Claude · [cyan]/copy 2[/] blok kode nomor 2 (nomornya tertulis di bawah tiap
  blok kode: 📋 /copy 2) · masuk clipboard; lewat SSH dikirim lewat terminal (OSC 52) dan teksnya juga ditampilkan
[bold]Saat Claude bekerja:[/] kolom chat tetap bisa dipakai.
  [cyan]Enter[/]  pesan langsung dikirim; Claude membacanya begitu langkah (tool) yang sedang jalan selesai
  /perintah, !command, # catatan  antre sampai giliran selesai ([cyan]↑[/] di kolom kosong = ambil kembali)
  /tasks /help /status /cost /stop /mode /copy  langsung dijalankan
[bold]Tugas background:[/] progres agent/command background tampil live di bawah prompt.
  [cyan]/tasks[/] daftar & progres · [cyan]/tasks 2[/] detail, log & output · [cyan]/stop 2[/] hentikan
[bold]Goal:[/] [cyan]/goal[/] [dim]kondisi[/]   Claude kerja terus sampai pemeriksa menilai kondisinya terpenuhi · [cyan]/goal[/] status · [cyan]/goal clear[/] batal
  tulis kondisi yang bisa dibuktikan dari output Claude (mis. "`pytest` exit 0 dan `git status` bersih") dan batasi,
  mis. "atau berhenti setelah 20 giliran" · Esc = jeda (goal tetap aktif, kirim pesan untuk lanjut) · tiap cek = 1
  panggilan API kecil · command yang belum diizinkan tetap ditanya: jawab 2 (jangan tanya lagi) atau pakai --yolo
[bold]Git:[/] tiap giliran yang mengubah file diringkas (📝 N file berubah) · [cyan]/diff turn[/] detailnya · [cyan]/diff[/] belum di-commit ·
  [cyan]/diff branch[/] · [cyan]/commit[/] (pesan ditulis Claude) · [cyan]/pr[/] push + pull request · toolbar: ⎇ branch ±file ↑ahead
  sesi di worktree terpisah: [cyan]claude-code-mini --worktree nama[/] · [cyan]/run[/] aksi proyek (.claude-code-mini.json / t3.json)
[bold]Tempelan panjang:[/] teks ≥ 32 KB yang ditempel otomatis jadi lampiran .txt (\\[Lampiran #N])
"""

if WINDOWS:  # Alt+Enter dipakai Windows Terminal untuk layar penuh: tawarkan \ saja
    SHORTCUTS_TEXT = SHORTCUTS_TEXT.replace(" atau [cyan]Alt+Enter[/]", "")

# Kata yang diterima Claude Code untuk membatalkan goal (+ padanan Indonesia yang kita ubah ke "clear").
GOAL_CLEAR_WORDS = {"clear", "stop", "off", "reset", "none", "cancel"}
GOAL_CLEAR_ALIASES = {"batal", "hapus"}

# Perintah lokal yang aman dijalankan saat Claude sedang bekerja (cuma membaca status / tidak menyentuh percakapan).
IMMEDIATE_COMMANDS = {"/help", "/tasks", "/status", "/cost", "/allow", "/stop", "/mode", "/copy"}
DRAIN = object()  # hasil khusus prompt: ditutup sementara untuk memproses antrean (bukan ketikan user)
BUSY_HINT = "ketik pesan susulan… Enter = kirim (dibaca Claude setelah langkah ini) · Esc = hentikan"


class WrongAuthSource(Exception):
    """Dilempar kalau ternyata yang dipakai bukan ANTHROPIC_API_KEY (mis. login subscription)."""


class StartFailed(Exception):
    """Mesin Claude Code gagal start (crash, timeout, dll)."""


def clip(s: str, width: int = 200) -> str:
    s = s.replace("\t", "    ")
    return s if len(s) <= width else s[: width - 1] + "…"


def oneline(s: str) -> str:
    return " ".join(s.split())


# ---------------------------------------------------------------- versi baru di GitHub
UPDATE_EVERY = 12 * 3600


def update_check_enabled() -> bool:
    """Hanya untuk perintah claude-code-mini yang terpasang, dan tidak di CI / tes / kalau dimatikan."""
    return bool(os.environ.get("CCMINI_LAUNCHER")) and not (
        os.environ.get("CCMINI_NO_UPDATE_CHECK") or os.environ.get("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"))


def update_notice(remote: str | None = None) -> str | None:
    """Pesan "versi baru tersedia" kalau versi di GitHub (cek terakhir, atau `remote`) beda dengan yang terpasang."""
    if not update_check_enabled():
        return None
    if remote is None:
        try:
            remote = json.loads(UPDATE_FILE.read_text(encoding="utf-8")).get("remote")
        except (OSError, ValueError):
            return None
    try:
        local = blob_sha(Path(__file__).read_bytes())
    except OSError:
        return None
    if remote and remote != local:
        return "Versi baru claude-code-mini tersedia. Update dengan:  claude-code-mini --update"
    return None


def check_for_update(force: bool = False) -> str | None:
    """Tanya GitHub (paling sering sekali per 12 jam) sha claude-code-mini.py di main; disimpan di update-check.json.
    Jalan di thread terpisah; gagal tersambung = diam saja."""
    if not update_check_enabled():
        return None
    try:
        cache = json.loads(UPDATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if not force and time.time() - float(cache.get("checked") or 0) < UPDATE_EVERY:
        return cache.get("remote")
    import urllib.request

    # repo/ref yang sama dengan yang dipakai --update (instalasi dari fork atau ref tertentu tidak salah diberi tahu)
    url = (f"https://api.github.com/repos/{os.environ.get('CCMINI_REPO') or GITHUB_REPO}/contents/claude-code-mini.py"
           f"?ref={os.environ.get('CCMINI_REF') or 'main'}")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "claude-code-mini",
                                                   "Accept": "application/vnd.github+json"})
        with http_open(req, 8) as r:
            remote = json.loads(r.read().decode("utf-8")).get("sha")
    except Exception:
        with contextlib.suppress(OSError):  # gagal (offline / batas API GitHub): coba lagi sejam lagi, bukan tiap start
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            UPDATE_FILE.write_text(json.dumps({"checked": time.time() - UPDATE_EVERY + 3600,
                                               "remote": cache.get("remote")}), encoding="utf-8")
        return None
    with contextlib.suppress(OSError):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        UPDATE_FILE.write_text(json.dumps({"checked": time.time(), "remote": remote}), encoding="utf-8")
    return remote


# ---------------------------------------------------------------- menyalin jawaban Claude (/copy, tombol Salin di GUI)
_MD_PARSER: Any = None


def code_blocks(text: str) -> list[str]:
    """Isi tiap blok kode (```fence``` maupun blok berindentasi) di jawaban Claude, sesuai urutannya."""
    global _MD_PARSER
    if _MD_PARSER is None:
        from markdown_it import MarkdownIt

        _MD_PARSER = MarkdownIt("commonmark").enable(["table", "strikethrough"])  # parser yang sama dengan rich
    return [t.content.rstrip() for t in _MD_PARSER.parse(text) if t.type in ("fence", "code_block")]


class _CopyCodeBlock(CodeBlock):
    """Blok kode di jawaban Claude, dengan nomornya untuk /copy di bawahnya."""

    copy_nums: dict[str, int] = {}

    @classmethod
    def create(cls, markdown: Any, token: Any) -> Any:
        block = super().create(markdown, token)
        block.copy_nums = getattr(markdown, "copy_nums", {})
        return block

    def __rich_console__(self, console: Any, options: Any) -> Any:
        yield from super().__rich_console__(console, options)
        n = self.copy_nums.get(str(self.text).rstrip())
        if n:
            yield Text(f"  📋 /copy {n}", style="dim")


class CopyMarkdown(Markdown):
    """Markdown jawaban Claude dengan label "📋 /copy N" di bawah tiap blok kode."""

    elements = {**Markdown.elements, "fence": _CopyCodeBlock, "code_block": _CopyCodeBlock}

    def __init__(self, text: str, copy_nums: dict[str, int]):
        super().__init__(text)
        self.copy_nums = copy_nums


def osc52_sequence(text: str) -> str:
    """Escape OSC 52: terminal menaruh teks di clipboard komputer tempat terminal itu jalan, juga lewat SSH.
    Di tmux dikirim dua versi: lewat passthrough (allow-passthrough on) dan apa adanya (set-clipboard on)."""
    seq = "\033]52;c;" + base64.b64encode(text.encode("utf-8")).decode("ascii") + "\a"
    if os.environ.get("TMUX"):
        return "\033Ptmux;" + seq.replace("\033", "\033\033") + "\033\\" + seq
    return seq


def _run_copy(cmd: list[str], text: str, env: dict[str, str] | None = None) -> bool:
    try:  # stdout/stderr tidak di-pipe: xclip/xsel/wl-copy tetap jalan di background untuk melayani clipboard
        return subprocess.run(cmd, input=text.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5, env={**os.environ, **(env or {})}).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _win_clipboard(text: str) -> bool:
    """Clipboard Windows lewat Win32 API (CF_UNICODETEXT), tanpa program luar."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\0\0"
    handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
    if not handle:
        return False
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        return False
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(handle)
    for _ in range(10):  # clipboard bisa sedang dipegang program lain sebentar
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        kernel32.GlobalFree(handle)
        return False
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(13, handle):  # CF_UNICODETEXT; kalau berhasil, memorinya milik sistem
            kernel32.GlobalFree(handle)
            return False
    finally:
        user32.CloseClipboard()
    return True


def copy_to_clipboard(text: str) -> str | None:
    """Salin teks ke clipboard; return cara yang dipakai, atau None kalau tidak ada cara yang bisa.
    Di komputer sendiri: clipboard sistem. Lewat SSH (atau kalau itu tidak ada): OSC 52 ke terminal, yang hasilnya
    tidak bisa dipastikan, jadi pemanggil juga menampilkan teksnya. CCMINI_CLIPBOARD=osc52 / none memaksa caranya."""
    force = os.environ.get("CCMINI_CLIPBOARD", "").strip().lower()
    remote = bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"))
    if not force and not remote:
        if WINDOWS:
            with contextlib.suppress(Exception):
                if _win_clipboard(text):
                    return "clipboard Windows"
        elif sys.platform == "darwin":
            if _run_copy(["pbcopy"], text, {"LANG": "en_US.UTF-8"}):
                return "pbcopy"
        else:
            if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy") and _run_copy(["wl-copy"], text):
                return "wl-copy"
            if os.environ.get("DISPLAY"):
                if shutil.which("xclip") and _run_copy(["xclip", "-selection", "clipboard"], text):
                    return "xclip"
                if shutil.which("xsel") and _run_copy(["xsel", "--clipboard", "--input"], text):
                    return "xsel"
    if force != "none" and is_terminal(sys.stdout):
        with contextlib.suppress(Exception):
            sys.stdout.write(osc52_sequence(text))
            sys.stdout.flush()
            return "OSC 52"
    return None


def copy_target(ui: Any, arg: str) -> tuple[str, str] | None:
    """Teks untuk /copy: jawaban terakhir Claude, atau blok kode nomor N. Pesan salahnya dicetak di sini."""
    arg = arg.strip()
    if not arg:
        if not ui.answers:
            console.print("[yellow]Belum ada jawaban Claude untuk disalin.[/]")
            return None
        return ui.answers[-1].strip("\n"), "Jawaban terakhir Claude"
    if arg.isdigit() and 1 <= int(arg) <= len(ui.code_blocks):
        return ui.code_blocks[int(arg) - 1], f"Blok kode {int(arg)}"
    have = f"1–{len(ui.code_blocks)}" if ui.code_blocks else "belum ada"
    console.print(f"[yellow]Pakai /copy (jawaban terakhir) atau /copy N (blok kode nomor N; yang ada: {have}).[/]")
    return None


def copy_command(ui: Any, arg: str) -> None:
    """/copy di terminal. Kalau cuma lewat OSC 52 (mis. di SSH) atau tidak ada clipboard sama sekali, teksnya juga
    dicetak polos (tanpa bingkai dan tanpa potongan baris) supaya bisa diblok dengan mouse."""
    target = copy_target(ui, arg)
    if target is None:
        return
    text, what = target
    size = f"{text.count(chr(10)) + 1} baris"
    how = copy_to_clipboard(text)
    if how and how != "OSC 52":
        console.print(f"[green]✓ {what} disalin ke clipboard[/] [dim]({size} · {how})[/]")
        return
    if how:
        console.print(f"[green]✓ {what} dikirim ke clipboard lewat terminal (OSC 52)[/] [dim]({size})[/]\n"
                      "[dim]  Kalau tidak masuk (terminalnya belum mendukung OSC 52), blok teks di bawah ini dengan mouse:[/]")
    else:
        console.print(f"[yellow]📋 {what}: clipboard tidak tersedia di sini, blok teks di bawah ini dengan mouse:[/]")
    console.rule(style="dim")
    console.print(text, markup=False, highlight=False, emoji=False, soft_wrap=True)
    console.rule(style="dim")


def epoch_seconds(ts: Any) -> float:
    """Timestamp (epoch detik/milidetik, ISO string, datetime) -> epoch detik; 0 kalau tidak dikenali."""
    try:
        if isinstance(ts, datetime):
            return ts.timestamp()
        if isinstance(ts, (int, float)) and not isinstance(ts, bool):
            return ts / 1000 if ts > 1e11 else float(ts)
        if isinstance(ts, str):
            return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except (ValueError, OSError, OverflowError):
        pass
    return 0.0


def ago(ts: Any) -> str:
    """Ubah timestamp (epoch detik/milidetik, ISO string, datetime) jadi '5 menit lalu'."""
    t = epoch_seconds(ts)
    if not t:
        return ""
    d = max(time.time() - t, 0)
    if d < 60:
        return "baru saja"
    if d < 3600:
        return f"{int(d // 60)} menit lalu"
    if d < 86400:
        return f"{int(d // 3600)} jam lalu"
    return f"{int(d // 86400)} hari lalu"


def fmt_tokens(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def fmt_dur(sec: float) -> str:
    sec = int(max(sec, 0))
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m {sec % 60:02d}s"
    return f"{sec // 3600}j {sec % 3600 // 60:02d}m"


def is_ours(origin: Any) -> bool:
    """True kalau pesan/hasil berasal dari prompt yang kita kirim (bukan giliran otomatis dari CLI)."""
    return origin is None or (isinstance(origin, dict) and origin.get("kind") == "human")


# ---------- goal (/goal): kerja terus sampai kondisi terpenuhi ----------
# Dikerjakan oleh Claude Code sendiri (Stop hook berbasis prompt: tiap kali Claude mau berhenti,
# model kecil menilai kondisinya). Script ini cuma menerjemahkan jawabannya dan memantau statusnya.
@dataclass
class Goal:
    condition: str
    set_at: float = field(default_factory=time.monotonic)
    cost_at_set: float = 0.0
    checks: int = 0  # penolakan pemeriksa yang terlihat di layar (hitungan lokal)
    cli_turns: int | None = None  # "(N turns)" menurut Claude Code (reset saat --resume), dipisah
    last_reason: str = ""
    paused: bool = False
    pause_cause: str = ""  # "cap" | "dihentikan user" | "error" | "pemeriksa tidak menilai"
    ended_at: float = 0.0  # epoch, diisi saat goal berakhir
    ended_mono: float = 0.0
    cost_at_end: float = 0.0

    def end(self, cost_now: float) -> None:
        self.ended_at, self.ended_mono, self.cost_at_end = time.time(), time.monotonic(), cost_now

    def stats(self, cost_now: float) -> str:
        end = self.ended_mono or time.monotonic()
        cost = (self.cost_at_end if self.ended_mono else cost_now) - self.cost_at_set
        return f"{self.checks} cek · {fmt_dur(end - self.set_at)} · biaya ${max(cost, 0.0):.4f}"


def same_goal(a: str, b: str) -> bool:
    """Dua teks kondisi dianggap goal yang sama (Claude Code memotong kondisi panjang jadi 500 karakter + '…')."""
    a, b = oneline(a).rstrip("…").strip(), oneline(b).rstrip("…").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 40 and long_.startswith(short)


def parse_goal_active(text: str) -> tuple[str, int | None, str]:
    """'Goal active: <kondisi> (N turns|not yet evaluated)\\nLast check: <alasan>' -> (kondisi, N, alasan)."""
    body = text[len("Goal active:"):].strip()
    head, _, reason = body.partition("\nLast check: ")
    cond, turns = head.strip(), None
    left, sep, tail = head.rstrip().rpartition(" (")
    if sep:
        m = re.fullmatch(r"(\d+) turns?\)", tail)
        if m:
            cond, turns = left.strip(), int(m.group(1))
        elif tail == "not yet evaluated)":
            cond = left.strip()
    return cond, turns, reason.strip()


def tail_lines(path: str, n: int = 15, max_bytes: int = 16384) -> list[str]:
    """Baris-baris terakhir dari file output tugas background (tanpa membaca seluruh file)."""
    if not path:
        return []
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(size - max_bytes, 0))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    lines = [ln.rstrip() for ln in data.replace("\r", "\n").splitlines()]
    if size > max_bytes and lines:
        lines = lines[1:]  # baris pertama mungkin terpotong
    lines = [ln for ln in lines if ln.strip()]
    return lines[-n:]


def agent_report(path: str) -> str:
    """Teks jawaban terakhir sebuah agent, dibaca dari transkripnya (output_file agent = transkrip JSONL)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(f.tell() - 262144, 0))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        msg = d.get("message") if isinstance(d, dict) and d.get("type") == "assistant" else None
        content = msg.get("content") if isinstance(msg, dict) else None
        if isinstance(content, list):
            text = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
            if text.strip():
                return text.strip()
    return ""


_ANSI_CONSOLES: dict[int, Console] = {}


def to_ansi(renderable: Any, width: int) -> str:
    """Render objek rich jadi string ANSI (untuk toolbar prompt_toolkit)."""
    c = _ANSI_CONSOLES.get(width)
    if c is None:
        c = _ANSI_CONSOLES[width] = Console(file=io.StringIO(), force_terminal=True, width=width, highlight=False,
                                            color_system=console.color_system or "standard")
    c.file = io.StringIO()
    c.print(renderable, end="")
    return c.file.getvalue()


def write_raw(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def migrate_history() -> None:
    """Pindahkan riwayat input dari versi lama (ngoding / readline / libedit), sekali saja."""
    if HISTORY_FILE.exists():
        return
    if LEGACY_HISTORY_FILE.exists():
        try:
            shutil.copyfile(LEGACY_HISTORY_FILE, HISTORY_FILE)
            return
        except OSError:
            pass
    entries: list[str] = []
    for f in OLD_HISTORY_FILES:
        try:
            lines = f.read_text(errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if line.startswith("_HiStOrY_V2_"):
                continue
            if f.name.endswith("libedit"):  # libedit menyimpan spasi sebagai \040
                line = re.sub(r"\\(\d{3})", lambda m: chr(int(m.group(1), 8)), line)
            if line.strip():
                entries.append(line)
    try:
        with HISTORY_FILE.open("w", encoding="utf-8") as out:
            for e in entries[-1000:]:
                out.write(f"\n# riwayat lama\n+{e}\n")
    except OSError:
        pass


# ---------- tugas background (agent / command / monitor) ----------
TASK_KIND = {"local_agent": "agent", "local_bash": "bash", "monitor": "monitor", "local_workflow": "workflow"}
KIND_LABEL = {"agent": "Agent", "bash": "Command", "monitor": "Monitor", "workflow": "Workflow"}
STATUS_VIEW = {  # status -> (ikon, warna, kata)
    "running": ("⧗", "yellow", "berjalan"),
    "completed": ("✓", "green", "selesai"),
    "failed": ("✗", "red", "gagal"),
    "stopped": ("⏹", "yellow", "dihentikan"),
}


@dataclass
class BgTask:
    id: str
    num: int
    kind: str  # agent / bash / monitor / ...
    desc: str
    agent_type: str = ""
    tool_use_id: str | None = None
    background: bool = False  # False = sub-agent biasa yang ditunggu Claude (foreground)
    detached: bool = False  # benar-benar dijalankan di background oleh CLI (bukan cuma anak dari agent background)
    parent: str | None = None
    prompt: str = ""
    status: str = "running"
    started: float = field(default_factory=time.monotonic)
    ended: float | None = None
    tokens: int = 0
    tool_uses: int = 0
    last_tool: str = ""
    activity: str = ""  # aktivitas terakhir, mis. "Bash(npm test)"
    output_file: str = ""
    summary: str = ""
    announced: bool = False
    log: deque = field(default_factory=lambda: deque(maxlen=60))

    @property
    def label(self) -> str:
        return KIND_LABEL.get(self.kind, "Tugas")

    def elapsed(self) -> float:
        return (self.ended or time.monotonic()) - self.started

    def note(self, entry: str) -> None:
        self.log.append((time.time(), entry))

    def finish(self, status: str) -> None:
        if self.status == "running":
            self.status = "stopped" if status == "killed" else status
            self.ended = time.monotonic()

    def stats(self) -> list[str]:
        bits = [fmt_dur(self.elapsed())]
        if self.tool_uses:
            bits.append(f"{self.tool_uses} tool")
        if self.tokens:
            bits.append(f"{fmt_tokens(self.tokens)} token")
        return bits

    def latest(self) -> str:
        """Satu baris 'sedang apa': baris output terakhir (command) atau aktivitas terakhir (agent)."""
        if self.kind != "agent" and self.output_file:
            out = tail_lines(self.output_file, 1, 4096)
            if out:
                return "⎿ " + out[-1].strip()
        return self.activity or (f"{self.last_tool}…" if self.last_tool else "")


CANCEL = "\x03"  # jawaban ask() kalau user menekan Ctrl+C / Ctrl+D (BUKAN "Enter = ya")


def kill_tree(proc: Any) -> None:
    """Hentikan sebuah proses beserta anak-anaknya (mis. `npm run dev` yang dijalankan lewat !command)."""
    with contextlib.suppress(Exception):
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10)
        else:
            try:
                if os.getpgid(proc.pid) == proc.pid:  # grup proses sendiri (GUI): matikan seluruh grupnya
                    os.killpg(proc.pid, signal.SIGTERM)
                else:
                    proc.terminate()
            except ProcessLookupError:
                return
    with contextlib.suppress(Exception):
        proc.wait(timeout=3)
    with contextlib.suppress(Exception):
        if proc.poll() is None:
            proc.kill()


def shell_command(cmd: str) -> list[str]:
    """argv untuk '!command'. Windows: PowerShell (pwsh kalau ada, kalau tidak Windows PowerShell bawaan) dengan
    output UTF-8; script dikirim sebagai -EncodedCommand supaya tanda kutip di dalamnya tidak rusak.
    Selain Windows: $SHELL -c."""
    if WINDOWS:
        exe = shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"
        script = ("[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
                  "$OutputEncoding = [Console]::OutputEncoding\n" + cmd)
        encoded = base64.b64encode(script.encode("utf-16-le")).decode()
        return [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    return [os.environ.get("SHELL") or "/bin/sh", "-c", cmd]


def ask(question: str, raw: bool = False) -> str:
    """Pertanyaan singkat (izin, pilihan nomor). Jawabannya tidak masuk riwayat input. raw=True: huruf besar/kecil
    dipertahankan (jawaban bebas yang diketik user)."""
    if readline:
        readline.set_auto_history(False)
    try:
        console.print(question, end="")
        ans = input().strip()
        return ans if raw else ans.lower()
    except (EOFError, KeyboardInterrupt):
        console.print()
        return CANCEL
    finally:
        if readline:
            readline.set_auto_history(True)


# ---------- pilihan dengan panah ↑/↓ (izin, rencana, pertanyaan Claude) ----------
class _Keys:
    """Baca satu tombol dari terminal (mode raw/cbreak). Return nama tombol ("up", "down", "enter", "esc", "space",
    "backspace", "cancel", "home", "end") atau karakter yang diketik."""

    def __init__(self) -> None:
        self.fd = sys.stdin.fileno()
        self.old: Any = None
        self.dec: Any = None

    def __enter__(self) -> "_Keys":
        if not WINDOWS:
            import codecs
            import termios
            self.old = termios.tcgetattr(self.fd)
            new = termios.tcgetattr(self.fd)
            new[3] &= ~(termios.ICANON | termios.ECHO)  # ISIG tetap: Ctrl+C = KeyboardInterrupt seperti biasa
            new[6][termios.VMIN], new[6][termios.VTIME] = 1, 0
            termios.tcsetattr(self.fd, termios.TCSANOW, new)
            self.dec = codecs.getincrementaldecoder("utf-8")("replace")
        return self

    def __exit__(self, *exc: Any) -> None:
        if self.old is not None:
            import termios
            termios.tcsetattr(self.fd, termios.TCSANOW, self.old)

    def _ready(self, timeout: float) -> bool:
        return bool(select.select([self.fd], [], [], timeout)[0])

    def read(self) -> str:
        if WINDOWS:
            import msvcrt
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                return {"H": "up", "P": "down", "K": "left", "M": "right", "G": "home", "O": "end"}.get(msvcrt.getwch(), "")
            return self._name(ch)
        while True:
            ch = self.dec.decode(os.read(self.fd, 1))
            if ch:
                break
        if ch == "\x1b":
            if not self._ready(0.05):
                return "esc"
            seq = ""
            while self._ready(0.01) and len(seq) < 8:
                seq += os.read(self.fd, 1).decode("ascii", "replace")
                if seq[-1:].isalpha() or seq[-1:] == "~":
                    break
            return {"[A": "up", "OA": "up", "[B": "down", "OB": "down", "[C": "right", "OC": "right", "[D": "left",
                    "OD": "left", "[H": "home", "OH": "home", "[1~": "home", "[F": "end", "OF": "end",
                    "[4~": "end"}.get(seq, "")
        return self._name(ch)

    @staticmethod
    def _name(ch: str) -> str:
        return {"\r": "enter", "\n": "enter", " ": "space", "\x7f": "backspace", "\x08": "backspace",
                "\x03": "cancel", "\x04": "cancel", "\x1b": "esc"}.get(ch, ch)


def arrow_menu_ok() -> bool:
    if os.environ.get("CCMINI_NO_ARROWS") or not (is_terminal(sys.stdin) and is_terminal(sys.stdout)):
        return False
    try:
        if WINDOWS:
            import msvcrt  # noqa: F401
        else:
            import termios  # noqa: F401
    except ImportError:
        return False
    return True


def choose_menu(lines: list[Any], prompt: str, multi: bool = False, default: int = 0) -> str:
    """Daftar pilihan bernomor yang bisa dipilih dengan ↑/↓ lalu Enter (Spasi = centang di pilihan ganda).
    Mengetik tetap bisa seperti dulu: angka ("2", "1,3") atau teks bebas, lalu Enter. Return string yang sama
    dengan yang dulu dikembalikan ask(raw=True): nomor pilihan, "1,3", teks ketikan, atau CANCEL.
    Tanpa terminal yang mendukung (atau CCMINI_NO_ARROWS=1): baris pilihan dicetak lalu ask() biasa."""
    if not arrow_menu_ok():
        for line in lines:
            console.print(Text("  ") + (line if isinstance(line, Text) else Text.from_markup(str(line))))
        return ask(prompt, raw=True)
    n = len(lines)
    cur, checked, typed, drawn = max(0, min(default, n - 1)), set(), "", 0
    hint = ("↑↓ pindah · spasi centang · Enter kirim" if multi else "↑↓ pilih · Enter kirim") + " · atau ketik"

    def render() -> None:
        nonlocal drawn
        width = max(shutil.get_terminal_size().columns - 1, 20)
        rows: list[Text] = []
        for i, line in enumerate(lines):
            t = line.copy() if isinstance(line, Text) else Text.from_markup(str(line))
            on = i == cur and not typed
            mark = ("[x] " if i in checked else "[ ] ") if multi else ""
            row = Text.assemble(("❯ " if on else "  ", "bold cyan"), (mark, "cyan" if i in checked else "dim"))
            row.append_text(t)
            if on:
                row.stylize("bold cyan", 2 + len(mark))
            row.truncate(width, overflow="ellipsis")
            rows.append(row)
        head = Text.from_markup(prompt)
        head.append(typed, style="bold")
        if not typed:
            head.append(f"  ({hint})", style="dim")
        head.truncate(width, overflow="ellipsis")
        rows.append(head)
        out = ("\x1b[%dF" % drawn if drawn else "") + "".join(
            "\x1b[2K" + to_ansi(r, width + 1).rstrip("\n") + ("\n" if k < len(rows) - 1 else "")
            for k, r in enumerate(rows))
        drawn = len(rows) - 1
        write_raw(out)

    def finish(shown: str) -> None:
        write_raw("\x1b[%dF" % drawn if drawn else "\r")
        write_raw("\x1b[J")  # hapus menu, cetak ringkasannya saja
        for i, line in enumerate(lines):
            t = line.copy() if isinstance(line, Text) else Text.from_markup(str(line))
            chosen = (i in checked) if multi else (str(i + 1) == shown)
            console.print(Text.assemble(("❯ " if chosen else "  ", "bold cyan")) + t, style="bold cyan" if chosen else "")
        console.print(Text.from_markup(prompt) + Text(shown, style="bold"))

    try:
        with _Keys() as keys:
            render()
            while True:
                k = keys.read()
                if k == "cancel":
                    finish("")
                    return CANCEL
                if k == "esc":
                    if typed:
                        typed = ""
                    else:
                        finish("")
                        return CANCEL
                elif k in ("up", "left") and not typed:
                    cur = (cur - 1) % n
                elif k in ("down", "right") and not typed:
                    cur = (cur + 1) % n
                elif k == "home" and not typed:
                    cur = 0
                elif k == "end" and not typed:
                    cur = n - 1
                elif k in ("up", "down", "left", "right", "home", "end"):
                    typed = ""  # mulai memilih dengan panah: ketikan dibuang
                elif k == "space" and multi and not typed:
                    checked ^= {cur}
                elif k == "enter":
                    if typed:
                        ans = typed
                    elif multi and checked:
                        ans = ",".join(str(i + 1) for i in sorted(checked))
                    else:
                        ans = str(cur + 1)
                        checked = checked or {cur}
                    finish(ans if typed or not multi else ", ".join(str(i + 1) for i in sorted(checked)))
                    return ans
                elif k == "backspace":
                    typed = typed[:-1]
                elif k == "space":
                    typed += " "
                elif len(k) == 1 and k.isprintable():
                    typed += k
                    if typed.isdigit() and 1 <= int(typed) <= n:  # angka: sorot pilihan itu juga
                        cur = int(typed) - 1
                render()
    except KeyboardInterrupt:
        with contextlib.suppress(Exception):
            finish("")
        return CANCEL
    except (OSError, ValueError, ImportError):  # terminal aneh: kembali ke cara lama
        console.print()
        return ask(prompt, raw=True)


# ---------- tombol Esc saat Claude bekerja ----------
class KeyWatcher:
    """Selama Claude bekerja tanpa prompt aktif (mode -p, cek goal saat start), tombol Esc ditangkap di sini.
    POSIX: terminal dipasang ke mode cbreak. Windows: console dibaca lewat msvcrt tiap 50 ms.

    Ketikan lain selama Claude bekerja ditampung (type-ahead) dan otomatis
    diisikan ke prompt berikutnya, mirip Claude Code.
    """

    def __init__(self) -> None:
        self.fd: int | None = None
        self.saved: list[Any] | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.on_esc: Any = None
        self.active = False
        self.typed = ""
        self.timer: asyncio.TimerHandle | None = None  # Windows: jadwal baca console berikutnya
        atexit.register(self.stop)

    def start(self, loop: asyncio.AbstractEventLoop, on_esc: Any) -> None:
        if not is_terminal(sys.stdin):
            return
        if termios is None:  # Windows
            if msvcrt is not None:
                self.loop, self.on_esc, self.saved = loop, on_esc, []
                self.resume()
            return
        self.loop, self.on_esc = loop, on_esc
        self.fd = sys.stdin.fileno()
        try:
            self.saved = termios.tcgetattr(self.fd)
        except termios.error:
            self.saved = None
            return
        self.resume()

    def _feed(self, ch: str) -> None:
        if ch in ("\x7f", "\b"):
            self.typed = self.typed[:-1]
        elif ch == "\x15":  # Ctrl+U
            self.typed = ""
        elif ch in ("\r", "\n"):
            self.typed += " " if self.typed and not self.typed.endswith(" ") else ""
        elif ch.isprintable():
            self.typed += ch

    def _read(self) -> None:
        try:
            data = os.read(self.fd, 256)  # type: ignore[arg-type]
        except OSError:
            return
        if data == b"\x1b":
            # Lewat SSH, tombol panah (\x1b[A) bisa datang terpecah. Tunggu sebentar:
            # kalau ada lanjutan berarti escape sequence, bukan tombol Esc.
            try:
                more = select.select([self.fd], [], [], 0.06)[0]
            except (ValueError, OSError):
                more = []
            if not more:
                self.on_esc()
                return
            try:
                data += os.read(self.fd, 256)  # type: ignore[arg-type]
            except OSError:
                return
        if data.startswith(b"\x1b"):
            return
        for ch in data.decode("utf-8", "ignore"):
            self._feed(ch)

    def _poll_windows(self) -> None:
        self.timer = None
        try:
            while msvcrt.kbhit():  # type: ignore[union-attr]
                ch = msvcrt.getwch()  # type: ignore[union-attr]
                if ch in ("\x00", "\xe0"):  # tombol khusus (panah, F1, …): kode keduanya dibuang
                    msvcrt.getwch()  # type: ignore[union-attr]
                elif ch == "\x1b":
                    self.on_esc()
                else:
                    self._feed(ch)
        except OSError:
            pass
        if self.active and self.loop is not None:
            self.timer = self.loop.call_later(0.05, self._poll_windows)

    def pause(self) -> None:
        """Kembalikan terminal ke mode normal (mis. untuk menanyakan izin)."""
        if not self.active:
            return
        self.active = False
        if termios is None:  # Windows
            if self.timer is not None:
                self.timer.cancel()
                self.timer = None
            return
        try:
            self.loop.remove_reader(self.fd)  # type: ignore[union-attr,arg-type]
        except (ValueError, RuntimeError):
            pass
        try:
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)  # type: ignore[union-attr,arg-type]
        except termios.error:  # type: ignore[union-attr]
            pass

    def resume(self) -> None:
        if self.active or self.saved is None or self.loop is None:
            return
        if termios is None:  # Windows
            self.active = True
            self.timer = self.loop.call_later(0.05, self._poll_windows)
            return
        try:
            tty.setcbreak(self.fd)  # type: ignore[union-attr]
            self.loop.add_reader(self.fd, self._read)  # type: ignore[arg-type]
            self.active = True
        except (termios.error, ValueError, RuntimeError):  # type: ignore[union-attr]
            pass

    def stop(self) -> None:
        self.pause()
        self.saved = None
        self.loop = None

    def take_typeahead(self) -> str:
        text, self.typed = self.typed.strip(), ""
        return text


# ---------- input prompt (prompt_toolkit: riwayat, completion, Shift+Tab, paste, status live) ----------
class Completions(Completer):
    """/perintah di awal baris dan @path di mana saja (muncul saat mengetik, Tab untuk memilih)."""

    def __init__(self, prompt: "PromptInput"):
        self.prompt = prompt

    def get_completions(self, document: Any, complete_event: Any) -> Any:
        before = document.text_before_cursor
        word = re.search(r"(?<!\S)\S*$", before).group(0)  # type: ignore[union-attr]  # lookbehind: tetap cepat untuk tempelan panjang
        if word.startswith("/") and before.lstrip() == word:
            for c in sorted(self.prompt.commands):
                if c.startswith(word):
                    yield Completion(c + " ", start_position=-len(word), display=c,
                                     display_meta=clip(self.prompt.commands.get(c) or "", 70))
        elif word.startswith("@"):
            try:
                matches = self.prompt.path_matches(word)
            except (OSError, RuntimeError):  # RuntimeError: "@~namauser" yang tidak ada
                return
            for m in matches:
                yield Completion(m, start_position=-len(word), display=m.rstrip())


class PromptInput:
    """Prompt utama. Prompt ini tetap aktif saat Claude bekerja (seperti Claude Code): pesan dari mesin
    Claude (output tool, progres agent background, dll) dicetak DI ATAS prompt tanpa merusak ketikan,
    status kerja + tugas background tampil live di toolbar bawah, dan Enter saat Claude bekerja langsung
    mengirim pesan susulan / mengantrekan perintah (lihat UI.submit_while_busy)."""

    def __init__(self, ui: "UI"):
        self.ui = ui
        self.repo = ui.repo
        self.commands: dict[str, str] = dict(LOCAL_COMMANDS)
        self.session: PromptSession | None = None
        self.interactive = is_terminal(sys.stdin) and is_terminal(sys.stdout)
        self.queue: deque[str] = deque()  # ketikan saat Claude bekerja yang menunggu giliran selesai (/perintah, !command, …)
        self.draft = ""  # ketikan yang belum dikirim saat prompt ditutup sementara (drain), dikembalikan ke prompt berikutnya
        self.ticker: asyncio.Task | None = None  # gambar ulang toolbar (spinner) saat Claude bekerja
        self.gap = False  # cetak baris kosong sebelum prompt (tidak untuk prompt pertama, header sudah berjarak)

    def path_matches(self, text: str) -> list[str]:
        frag = text[1:].replace("\\ ", " ")  # "@laporan\ akhir" -> "laporan akhir"
        base = Path(frag).expanduser() if frag.startswith(("/", "~")) else self.repo / frag
        ends_sep = frag.endswith(("/", "\\") if WINDOWS else "/")  # Windows: @src\ juga berarti "isi folder src"
        folder, prefix = (base, "") if ends_sep or not frag else (base.parent, base.name)
        out = []
        for p in sorted(folder.iterdir()):
            if not p.name.startswith(prefix) or p.name in (".git", "node_modules", "__pycache__"):
                continue
            if p.name.startswith(".") and not prefix.startswith("."):
                continue
            shown = (frag[: len(frag) - len(prefix)] + p.name).replace(" ", "\\ ")  # spasi di nama: ditulis "\ "
            out.append("@" + shown + ("/" if p.is_dir() else " "))
            if len(out) >= 200:
                break
        return out

    def active(self) -> bool:
        return self.session is not None and self.session.app.is_running

    def _build(self) -> PromptSession:
        migrate_history()
        ui = self.ui
        kb = KeyBindings()

        def buffer_empty() -> bool:
            return not get_app().current_buffer.text

        @kb.add("s-tab")
        def _cycle(event: Any) -> None:  # ganti mode izin di tempat, ketikan tidak hilang
            ui.cycle_mode()
            event.app.invalidate()

        @kb.add("enter")
        def _enter(event: Any) -> None:
            buf = event.current_buffer
            state = buf.complete_state
            is_cmd = buf.text.lstrip().startswith("/") and " " not in buf.text.strip()
            if state and state.current_completion is not None and not is_cmd:
                buf.complete_state = None  # pilih @path dari menu, pesan belum dikirim
                return
            if buf.text.endswith("\\"):  # lanjut baris
                buf.delete_before_cursor(1)
                buf.insert_text("\n")
                return
            if state and is_cmd and state.current_completion is None and state.completions:
                typed = buf.text.strip()
                if len(state.completions) == 1:
                    buf.apply_completion(state.completions[0])  # "/cont" + Enter -> /context
                elif typed not in self.commands:
                    return  # "/c" cocok dengan /clear, /compact, /cost, …: pilih dulu dari menunya (Tab)
            if ui.busy():  # Claude sedang bekerja: prompt tetap aktif, pesan dikirim / diantrekan dari sini
                text = buf.text.strip()
                if text:
                    buf.reset(append_to_history=True)
                    ui.submit_while_busy(text)
                event.app.invalidate()
                return
            buf.validate_and_handle()

        @kb.add("escape", "enter")
        def _newline(event: Any) -> None:  # Alt/Option+Enter = baris baru
            event.current_buffer.insert_text("\n")

        @kb.add("escape")
        def _esc(event: Any) -> None:
            buf = event.current_buffer
            if buf.complete_state:
                buf.cancel_completion()
            else:
                ui.interrupt_turn()  # Claude sedang bekerja (giliran kita / otomatis) -> hentikan

        @kb.add("c-c")
        def _ctrl_c(event: Any) -> None:
            if ui.interrupt_turn():  # Claude sedang bekerja -> hentikan dulu; Ctrl+C berikutnya baru ke "keluar"
                return
            event.app.exit(exception=KeyboardInterrupt(), style="class:aborting")

        @kb.add("c-d", filter=Condition(buffer_empty))
        def _ctrl_d(event: Any) -> None:
            if ui.busy() or ui.auto_running():  # tanya dulu di atas prompt, giliran yang jalan ikut mati
                asyncio.ensure_future(ui.confirm_exit_above())
            else:
                event.app.exit(exception=EOFError(), style="class:exiting")

        @kb.add("c-v")
        @kb.add("escape", "v")
        def _paste(event: Any) -> None:  # gambar di clipboard -> lampiran; tanpa gambar: tempel teksnya
            tok = ui.paste_image()
            if tok:
                event.current_buffer.insert_text(tok + " ")
                return
            text = clipboard_text().replace("\r\n", "\n").replace("\r", "\n")
            if text:
                event.current_buffer.insert_text(ui.paste_paths(text) or text)
            else:
                ui.note("[dim]Clipboard tidak berisi gambar atau teks yang bisa ditempel di sini "
                        "(lewat SSH clipboard komputermu tidak terjangkau: pakai @path atau --gui).[/]")

        @kb.add(Keys.BracketedPaste)
        def _bracketed(event: Any) -> None:  # file gambar yang diseret ke terminal (path-nya ditempel) -> lampiran
            data = event.data.replace("\r\n", "\n").replace("\r", "\n")
            event.current_buffer.insert_text(ui.paste_paths(data) or ui.paste_big_text(data) or data)

        @kb.add("up", filter=Condition(lambda: bool(self.queue) and buffer_empty()))
        def _unqueue(event: Any) -> None:  # ↑ di kolom kosong: ambil kembali ketikan terakhir yang masih antre
            event.current_buffer.insert_text(self.queue.pop())

        session = PromptSession(
            history=FileHistory(str(HISTORY_FILE)),
            completer=Completions(self),
            complete_while_typing=True,
            reserve_space_for_menu=4,
            key_bindings=kb,
            bottom_toolbar=ui.toolbar,
            placeholder=self.placeholder,
            refresh_interval=1.0,  # toolbar diperbarui tiap detik saat idle (saat Claude bekerja: lihat _tick)
            prompt_continuation=ANSI("\x1b[1;36m… \x1b[0m"),
            style=PT_STYLE,
        )
        session.app.ttimeoutlen = 0.2  # Esc dikenali lebih cepat (bawaan 0.5 detik)
        session.app.timeoutlen = 0.4  # Esc tidak menunggu 1 detik penuh untuk kemungkinan Alt+Enter (Esc, Enter)
        return session

    def placeholder(self) -> Any:
        """Petunjuk di kolom kosong saat Claude bekerja."""
        return ANSI(f"\x1b[2m{BUSY_HINT}\x1b[0m") if self.ui.busy() else ""

    async def _tick(self) -> None:
        """Gambar ulang toolbar lebih sering saat Claude bekerja (spinner), tiap detik saat idle."""
        while True:
            await asyncio.sleep(0.12 if self.ui.busy() or self.ui.auto_running() else 1.0)
            app = self.session.app if self.session else None
            if app is not None and app.is_running:
                app.invalidate()

    async def read(self, prefill: str = "") -> str:
        if not self.interactive:  # stdin/stdout bukan terminal (pipe): input() biasa
            console.print()
            line = await asyncio.get_running_loop().run_in_executor(None, input, "› ")
            return line.strip()
        if self.session is None:
            self.session = self._build()
        if self.ticker is None:
            self.ticker = asyncio.ensure_future(self._tick())
        while True:
            err, self.ui.turn_error = self.ui.turn_error, None
            if err is not None:  # giliran (task) gagal saat prompt sedang tidak aktif
                raise err
            if self.queue and not self.ui.busy():  # antrean dari saat Claude bekerja: diproses seperti diketik sekarang
                text = self.queue.popleft()
                console.print()
                console.print(Text.assemble(("› ", "bold cyan"), (text, "")))
                self.gap = True
                return text
            default, self.draft = prefill or self.draft, ""  # ketikan yang disimpan drain() kembali ke prompt
            self.session.app.erase_when_done = False
            if self.gap:  # jarak antara ketikan sebelumnya dan output Claude yang akan dicetak di atas prompt ini
                console.print()
            self.gap = True
            # Baris kosong ikut jadi bagian prompt: tetap ada di atas "› …" walau output Claude dicetak di atas prompt.
            result = await self.session.prompt_async(ANSI("\n" + PROMPT_TEXT), default=default, handle_sigint=False)
            if result is DRAIN:  # prompt ditutup sementara oleh drain(): proses antrean dulu
                continue
            return result.strip()

    def drain(self) -> None:
        """Giliran selesai dan ada antrean: tutup prompt sementara (ketikan disimpan) supaya loop utama
        memproses antrean seperti ketikan biasa; read() membuka prompt lagi dengan ketikan tadi."""
        app = self.session.app if self.session else None
        if app is None or not app.is_running:
            return
        if not self.queue or self.ui.busy():
            app.invalidate()
            return
        self.draft = app.current_buffer.text
        app.erase_when_done = True  # baris prompt dihapus supaya tidak terlihat seperti pesan yang terkirim
        with contextlib.suppress(Exception):
            app.exit(result=DRAIN)

    async def run_above(self, func: Any) -> Any:
        """Jalankan func (cetak output / tanya izin) di atas prompt yang sedang aktif, lalu gambar ulang prompt."""
        app = self.session.app if self.session else None
        if app is None or not app.is_running:
            return func()
        with set_app(app):
            return await run_in_terminal(func)

    async def above(self, func: Any) -> Any:
        """Seperti run_above, tapi func boleh async. Selama func jalan, prompt disembunyikan dan terminal
        dalam mode normal (input() bisa dipakai); setelah itu prompt digambar ulang."""

        async def call() -> Any:
            r = func()
            return await r if inspect.isawaitable(r) else r

        app = self.session.app if self.session else None
        if app is None or not app.is_running:
            return await call()
        with set_app(app):
            async with in_terminal():
                return await call()

    def abort(self, err: BaseException) -> None:
        """Hentikan prompt yang sedang aktif dengan error (mis. mesin Claude mati). Kalau prompt sedang
        tidak aktif, error disimpan dan dilempar oleh read() berikutnya."""
        app = self.session.app if self.session else None
        if app is not None and app.is_running and app.future is not None and not app.future.done():
            with contextlib.suppress(Exception):
                app.exit(exception=err)
                return
        self.ui.turn_error = err

    def stop(self) -> None:
        if self.ticker is not None:
            self.ticker.cancel()
            self.ticker = None


class UI:
    def __init__(self, repo: Path, args: argparse.Namespace):
        self.repo = repo
        self.args = args
        self.client: ClaudeSDKClient | None = None
        self.spinner = Spinner("dots", style="cyan")
        self.live: Live | None = None  # spinner + baris progres tugas background di bawahnya
        self.spinning = False
        self.session_allow: set[str] = set()
        self.keys = KeyWatcher()
        self.prompt = PromptInput(self)
        self.pending_context: list[str] = []
        self.shell_proc: Any = None  # !command yang sedang jalan (GUI: bisa dihentikan dengan Stop)
        self.shell_stopped = False
        self.attachments: dict[int, Path] = {}  # lampiran yang ditempel/diseret: nomor di token "[Gambar #N]" -> file
        self.att_seq = 0
        self.last_ctrl_c = 0.0
        self.auth_source = "(muncul setelah pesan pertama)"
        self.cli_version = ""
        self.bg_log = True  # tampilkan log aktivitas agent background di layar (/tasks log)
        self.goal_explained = False  # penjelasan panjang /goal cuma untuk goal pertama di run ini
        self.exit_code = 0
        self.perm_unanswerable = False  # izin ditolak otomatis karena tidak ada terminal (mis. -p di CI)
        self.exit_confirmed = False  # Ctrl+D saat Claude bekerja sudah dikonfirmasi (jangan tanya lagi di loop utama)
        # untuk /copy: jawaban Claude terakhir dan semua blok kodenya (nomor urut sesi, tetap sama walau /clear)
        self.answers: list[str] = []
        self.code_blocks: list[str] = []
        # Git (diadopsi dari T3 Code): perubahan giliran terakhir (/diff turn) + lencana branch di toolbar
        self.git_top: Path | None | bool = False  # False = belum dicek; None = bukan repo git
        self.last_turn: tuple[str, str, str] | None = None  # (tree sebelum, tree sesudah, label prompt)
        self.git_badge_text = ""
        self.git_badge_info: dict[str, Any] = {}
        self.git_badge_at = 0.0
        self.git_badge_busy = False
        # sesi ini jalan di worktree (--worktree): {"name", "branch", "base", "top"}
        self.worktree: dict[str, str] | None = getattr(args, "worktree_info", None)
        self.begin_turn(None)
        self.reset()
        self.attach(None)

    def attach(self, client: ClaudeSDKClient | None) -> None:
        """Proses Claude baru (awal, /clear, /resume, auto-recovery): status giliran & tugas mulai dari nol."""
        self.client = client
        self.fg_active = False  # giliran yang kita kirim sedang berjalan (spinner + Esc aktif)
        self.cli_busy = False  # mesin Claude sedang memproses giliran apa pun (punya kita / otomatis)
        self.turn_future: asyncio.Future | None = None
        self.echo_seen = False
        self.result_ours = False
        self.auto_start = 0.0
        self.auto_interrupted = False
        self.auto_header = False
        self.bg_finished = False
        self.pump_error: BaseException | None = None
        self.tasks: dict[str, BgTask] = {}
        self.task_by_tool: dict[str, BgTask] = {}
        self.task_seq = 0
        self.goal_cmd: str | None = None  # jawaban /goal yang sedang ditunggu: "set" | "status" | "clear"
        self.goal_why: str | None = None  # None = diketik user; "after_turn" | "after_error" | "startup" | "recovered" | "print"
        self.goal_late = False  # cek status goal kehabisan waktu; jawabannya mungkin datang terlambat
        self.goal_err = ""  # subtype hasil giliran yang gagal, untuk pesan "dihapus otomatis setelah error"
        self.goal_auto_err = ""  # giliran otomatis berakhir error saat goal aktif -> cek ke Claude Code sebelum prompt berikutnya
        self.goal_dirty = False  # ada umpan balik Stop hook berkurung yang tidak cocok dengan goal lokal -> cek statusnya
        self.goal_refused = False  # /goal <kondisi> ditolak Claude Code (untuk exit code -p)
        self.goal_failed = False  # goal dihapus Claude Code setelah error (untuk exit code -p)
        self.quiet_turn = False  # giliran yang sedang jalan = cek status goal (bukan prompt user)
        self.auto_during_quiet = False  # giliran otomatis ternyata jalan saat cek status goal dikirim
        self.turn_prompt = ""
        self.turn_task: asyncio.Task | None = None  # giliran user yang jalan sebagai task (prompt tetap aktif)
        self.turn_error: BaseException | None = None  # error dari task giliran, dilempar oleh prompt.read()
        self.sent_pending: deque[list[Any]] = deque()  # [isi terkirim, label] pesan susulan yang belum dibaca Claude
        self.tui_turn = False  # giliran kita jalan dengan prompt aktif: spinner & Esc lewat prompt, bukan Live/KeyWatcher
        self.cont_seq = 0  # nomor urut giliran lanjutan (continue_turn), untuk pengaman waktunya
        # Biaya yang dipulihkan mesin untuk percakapan lanjutan (--resume, -c, /resume, sambung ulang): total_cost_usd
        # proses baru langsung membawa biaya lama percakapan itu. Angka itu titik nol, bukan pengeluaran run ini.
        self.cost_offset = 0.0
        self.cost_seen = False  # hasil pertama proses ini sudah diterima

    def reset(self) -> None:
        """Mulai percakapan baru dari nol (awal script, /clear, /resume)."""
        self.tool_names: dict[str, str] = {}
        self.cost_base = 0.0  # biaya dari proses sebelumnya (sebelum auto-recovery / /resume)
        self.cost_proc = 0.0  # pengeluaran proses yang sedang jalan (total_cost_usd - cost_offset, kumulatif)
        self.header_shown = False
        self.session_id: str | None = None
        self.failures = 0
        self.checkpoints: list[tuple[str, str]] = []  # (uuid pesan user, isi prompt) untuk /rewind
        self.ctx_pct: float | None = None
        self.goal: Goal | None = None  # goal aktif (/goal); hilang saat /clear & /resume, tetap saat sambung ulang
        self.last_goal: Goal | None = None
        self.plan_file: str | None = None  # file rencana yang terakhir ditulis Claude di plan mode (~/.claude/plans/…)

    def on_reconnect(self) -> None:
        """Proses baru setelah error (atau CLI me-reset hitungannya): biaya proses lama disimpan, hitungan baru dari 0."""
        self.cost_base += self.cost_proc
        self.cost_proc = 0.0
        self.cost_offset = 0.0
        self.cost_seen = False

    @property
    def cost_total(self) -> float:
        return self.cost_base + self.cost_proc

    def bell(self) -> None:
        """Bunyi bel terminal (Claude selesai / menunggu jawaban) kalau gilirannya sudah lama: kemungkinan user
        sedang di jendela lain. Hanya di terminal interaktif; matikan dengan CCMINI_NO_BELL=1."""
        if (getattr(self, "gui", False) or self.args.print or os.environ.get("CCMINI_NO_BELL")
                or not is_terminal(sys.stdout)):
            return
        if time.monotonic() - getattr(self, "turn_start", time.monotonic()) >= BELL_AFTER:
            console.bell()

    # ---------- spinner + status kerja ----------
    def begin_turn(self, label: str | None) -> None:
        self.turn_start = time.monotonic()
        self.verb = random.choice(SPINNER_VERBS)
        self.current_tool: str | None = None
        self.out_tokens: dict[str, int] = {}
        self.printed_text = False
        self.checkpoint_label = label
        self.interrupted = False
        self.stopping = False  # Esc / Ctrl+C sudah ditekan untuk giliran ini
        self.waiting_bg = False
        self.turn_checks = 0  # cek goal (penolakan pemeriksa) di giliran ini
        self.turn_capped = False  # batas Stop hook tercapai di giliran ini
        self.goal_note = ""  # teks spinner sementara, mis. "pemeriksa menilai goal…"
        self.last_result: ResultMessage | None = None
        # (goal.paused sengaja TIDAK di-reset di sini: giliran "/goal" (status) harus tetap melihatnya;
        #  jeda dicabut di classify() begitu prompt user benar-benar diproses Claude)

    def status_text(self) -> Text:
        bits = [fmt_dur(time.monotonic() - self.turn_start)]
        tokens = sum(list(self.out_tokens.values()))
        if tokens:
            bits.append(f"↓ {fmt_tokens(tokens)} token")
        if self.goal:
            bits.append(self.goal_note or f"🎯 goal · {self.goal.checks} cek")
        bits.append("esc untuk berhenti")
        t = Text()
        if self.waiting_bg:
            n = len(self.running_bg())
            t.append(f"Menunggu {n} tugas background selesai…" if n else "Menunggu Claude menanggapi…", style="cyan")
        else:
            t.append(f"{self.verb}…", style="cyan")
            agent = self.active_fg_agent()
            if agent:  # sub-agent foreground sedang bekerja -> tampilkan progresnya
                t.append(f" Agent: {clip(agent.desc, 40)}", style="bold")
                prog = [f"{agent.tool_uses} tool"] if agent.tool_uses else []
                if agent.tokens:
                    prog.append(f"{fmt_tokens(agent.tokens)} token")
                if agent.activity:
                    prog.append(clip(agent.activity, 50))
                if prog:
                    t.append(" · " + " · ".join(prog))
            elif self.current_tool:
                t.append(f" {self.current_tool}", style="bold")
        t.append(f" ({' · '.join(bits)})", style="dim")
        return t

    def live_view(self) -> Any:
        """Isi area live saat Claude bekerja: spinner + progres tugas background (dipanggil tiap refresh)."""
        try:
            self.spinner.update(text=self.status_text())
            rows: list[Any] = [self.spinner]
            rows += self.task_rows(max(console.width - 1, 20))
            return Group(*rows)
        except Exception:  # jangan sampai thread refresh mati gara-gara data sedang berubah
            return self.spinner

    def spin_start(self, tool: str | None = None) -> None:
        self.current_tool = tool
        if not self.fg_active or self.tui_turn:  # Live cuma saat giliran jalan tanpa prompt (-p); selain itu spinner ada di toolbar
            return
        if not self.spinning:
            # Live baru tiap kali: Live lama "ingat" tinggi areanya dan akan menghapus baris yang baru dicetak.
            self.live = Live(console=console, get_renderable=self.live_view, refresh_per_second=8, transient=True)
            self.live.start()
            self.spinning = True

    def spin_stop(self) -> None:
        if self.spinning and self.live is not None:
            self.live.stop()
        self.spinning = False

    # ---------- status tugas background ----------
    def running_bg(self) -> list[BgTask]:
        return [t for t in list(self.tasks.values()) if t.detached and t.status == "running"]

    def active_fg_agent(self) -> BgTask | None:
        for t in reversed(list(self.tasks.values())):
            if t.kind == "agent" and not t.background and t.status == "running":
                return t
        return None

    def auto_running(self) -> bool:
        """Claude sedang menjalankan giliran otomatis (mis. menanggapi tugas background yang selesai)."""
        return self.cli_busy and not self.fg_active and self.turn_future is None

    def task_line(self, t: BgTask, width: int) -> Text:
        icon, style, _ = STATUS_VIEW.get(t.status, ("•", "dim", t.status))
        line = Text("  ")
        line.append(f"{icon} ", style=style)
        line.append(f"#{t.num} ", style="bold")
        line.append(clip(oneline(t.desc), 40) or t.label, style="bold")
        line.append(" · " + " · ".join([t.kind] + t.stats()), style="dim")
        latest = t.latest()
        if latest:
            line.append(" · " + oneline(latest), style="dim italic")
        line.truncate(width, overflow="ellipsis")
        return line

    def task_rows(self, width: int) -> list[Text]:
        running = self.running_bg()
        rows = [self.task_line(t, width) for t in running[:MAX_TASK_LINES]]
        if len(running) > MAX_TASK_LINES:
            rows.append(Text(f"    … +{len(running) - MAX_TASK_LINES} tugas background lagi · /tasks", style="dim"))
        return rows

    def footer(self) -> Text:
        mode = self.args.mode
        t = Text("  ")
        t.append(MODE_LABEL.get(mode, mode), style="bold red" if mode == "bypassPermissions" else "magenta")
        if mode in MODE_CYCLE:
            t.append(" (shift+tab)", style="dim")
        extra = [self.args.model.replace("claude-", "") + (f" · effort {self.args.effort}" if self.args.effort else "")]
        if self.ctx_pct is not None:
            extra.append(f"konteks {self.ctx_pct:.0f}%")
        extra.append(f"${self.cost_total:.4f}")
        t.append("  ·  " + " · ".join(extra), style="dim")
        g = self.goal
        if g:
            t.append(f"  ·  🎯 goal · {fmt_dur(time.monotonic() - g.set_at)} · {g.checks} cek" + (" ⏸" if g.paused else ""),
                     style="yellow" if g.paused else "cyan")
            t.append(" (/goal)", style="dim")
        n = len(self.running_bg())
        if n:
            t.append(f"  ·  ⧗ {n} background", style="yellow")
            t.append(" (/tasks)", style="dim")
        elif not g:
            t.append(" · ? untuk bantuan", style="dim")
        badge = self.git_badge()
        if badge:
            t.append(f"  ·  {badge}", style="green" if "±" not in badge else "yellow")
        return t

    # ---------- git: lencana branch (⎇ main ±3 ↑1) ----------
    def git_root(self) -> Path | None:
        if self.git_top is False:
            self.git_top = git_toplevel(self.repo)
        return self.git_top  # type: ignore[return-value]

    def git_badge(self, force: bool = False) -> str:
        """Teks lencana git dari cache; disegarkan di thread latar (toolbar tidak boleh menunggu git)."""
        if self.git_top is None:
            return ""
        now = time.monotonic()
        if (force or now - self.git_badge_at > 8) and not self.git_badge_busy:
            self.git_badge_busy, self.git_badge_at = True, now
            threading.Thread(target=self._refresh_git_badge, daemon=True).start()
        return self.git_badge_text

    def _refresh_git_badge(self) -> None:
        try:
            if self.git_root() is None:
                self.git_badge_text, self.git_badge_info = "", {}
                return
            info = git_status_info(self.repo)
            self.git_badge_info = info
            self.git_badge_text = git_badge_text(info) if info else ""
        except Exception:
            pass
        finally:
            self.git_badge_busy = False

    async def show_turn_changes(self, files: list[dict[str, Any]]) -> None:
        """Ringkasan file yang diubah giliran ini (seperti "Turn changes" T3 Code)."""
        add = sum(f["add"] for f in files)
        dele = sum(f["del"] for f in files)
        names = ", ".join(Path(f["path"]).name for f in files[:4]) + (f", +{len(files) - 4} lagi" if len(files) > 4 else "")
        await self.say(f"[cyan]📝 {len(files)} file berubah[/] [green]+{add}[/] [red]−{dele}[/] "
                       f"[dim]· {rich_escape(names)} · /diff turn untuk detail · /commit untuk commit[/]")

    def queue_rows(self) -> list[Text]:
        """Pesan susulan yang belum dibaca Claude + ketikan yang antre sampai giliran selesai (toolbar)."""
        rows: list[Text] = []
        pending = [label for _, label in list(self.sent_pending)]
        queued = list(self.prompt.queue)
        for what, items in (("dibaca Claude setelah langkah ini", pending), ("setelah giliran selesai", queued)):
            for text in items[:2]:
                rows.append(Text.assemble(("  ⏳ ", "yellow"), (f"{what}: ", "dim"), (clip(oneline(text), 70), "")))
            if len(items) > 2:
                rows.append(Text(f"     … +{len(items) - 2} lagi", style="dim"))
        if queued:
            rows[-1].append("  (↑ di kolom kosong = ambil kembali)", style="dim")
        return rows

    def toolbar(self) -> Any:
        """Toolbar di bawah prompt: mode/model/biaya, spinner saat Claude bekerja, pesan yang antre,
        progres live tugas background."""
        try:
            width = max(shutil.get_terminal_size().columns - 1, 20)
            lines = [self.footer()]
            if self.fg_active:  # giliran kita jalan dengan prompt aktif: spinner di sini (bukan Live)
                self.spinner.update(text=self.status_text())
                lines.append(self.spinner.render(time.monotonic()))  # type: ignore[arg-type]
            elif self.auto_running():
                lines.append(Text(f"  ✻ Claude menanggapi tugas background… ({fmt_dur(time.monotonic() - self.auto_start)}"
                                  " · esc untuk berhenti)", style="cyan"))
            lines += self.queue_rows()
            lines += self.task_rows(width)
            for line in lines:
                line.truncate(width, overflow="ellipsis")
            return ANSI(to_ansi(Text("\n").join(lines), width + 1))
        except Exception:
            return ""

    def cycle_mode(self) -> None:
        """Shift+Tab: default -> acceptEdits -> plan (dari mode lain balik ke default)."""
        cur = self.args.mode
        new = MODE_CYCLE[(MODE_CYCLE.index(cur) + 1) % len(MODE_CYCLE)] if cur in MODE_CYCLE else "default"
        self.args.mode = new
        if self.client:
            asyncio.ensure_future(self._call(self.client.set_permission_mode(new)))

    @staticmethod
    async def _call(coro: Any) -> None:
        with contextlib.suppress(Exception):
            await coro

    def interrupt_auto(self) -> None:
        if not self.client or not self.cli_busy or self.auto_interrupted:
            return
        self.auto_interrupted = True
        asyncio.ensure_future(self._call(self.client.interrupt()))
        asyncio.ensure_future(self.say("[yellow]⏹ Menghentikan respons otomatis Claude…[/]"))

    async def say(self, *objs: Any, **kw: Any) -> None:
        """console.print yang aman dipakai kapan saja (kalau prompt aktif, dicetak di atas prompt)."""
        if self.prompt.active():
            with console.capture() as cap:
                console.print(*objs, **kw)
            out = cap.get()
            await self.prompt.run_above(lambda: write_raw(out))
        else:
            console.print(*objs, **kw)

    def note(self, *objs: Any, **kw: Any) -> None:
        """Versi sinkron say(): aman dipanggil dari key binding / callback."""
        if self.prompt.active():
            asyncio.ensure_future(self.say(*objs, **kw))
        else:
            console.print(*objs, **kw)

    # ---------- kolom chat saat Claude bekerja ----------
    def busy(self) -> bool:
        """Giliran user (yang kita kirim) sedang jalan -> Enter di prompt = pesan susulan / antrean."""
        return self.turn_task is not None or self.fg_active

    def can_steer(self) -> bool:
        """Pesan susulan bisa langsung dikirim: giliran kita jalan dengan prompt aktif (bukan cek status goal)."""
        return (self.fg_active and self.tui_turn and not self.quiet_turn and not self.waiting_bg
                and self.client is not None and self.pump_error is None)

    def submit_while_busy(self, text: str) -> None:
        """Enter saat Claude bekerja. Pesan biasa langsung dikirim - Claude Code menyisipkannya begitu tool call
        yang sedang jalan selesai ("steering", persis Claude Code). Perintah ringan (/tasks, /help, …) dijalankan
        saat itu juga; sisanya (/clear, !command, # catatan, …) antre sampai giliran selesai. Begitu ada yang antre,
        ketikan berikutnya ikut antre supaya urutannya tetap seperti yang diketik."""
        if text == "?":
            text = "/help"
        word = text.split()[0] if text.startswith("/") else ""
        plain = not text.startswith(("/", "!", "#")) or text.startswith("##")
        if not self.prompt.queue and word in IMMEDIATE_COMMANDS:
            asyncio.ensure_future(self.run_local(text))
        elif plain and not self.prompt.queue and self.can_steer():
            asyncio.ensure_future(self.steer(text))
        else:
            self.prompt.queue.append(text)

    async def run_local(self, text: str) -> None:
        """Perintah ringan saat Claude bekerja: dijalankan di atas prompt saat itu juga. Panggilan ke mesin Claude
        (/stop, /mode) dijadwalkan terpisah supaya pembaca pesan tidak ikut menunggu di balik prompt."""
        name, _, arg = text.partition(" ")
        arg = arg.strip()
        client = self.client

        async def job() -> None:
            self.show_user(text, gap=False)
            if name == "/stop":
                targets = stop_targets(self, arg)
                for t in targets:
                    console.print(f"[yellow]⏹ Menghentikan #{t.num} {clip(oneline(t.desc), 60)}…[/]")
                if targets and client is not None:
                    asyncio.ensure_future(stop_bg(client, self, targets))
            elif name == "/mode" and arg in MODES:
                prev, self.args.mode = self.args.mode, arg

                async def apply_mode() -> None:  # mesin bisa menolak (mis. bypassPermissions tanpa --yolo)
                    try:
                        await client.set_permission_mode(arg)  # type: ignore[union-attr]
                    except Exception as e:  # pesan sama dengan jalur biasa (loop prompt): "✗ /mode gagal: …"
                        self.args.mode = prev
                        self.note(f"[red]✗ /mode gagal: {rich_escape(clip(oneline(str(e) or type(e).__name__), 300))}[/]")
                        return
                    self.note(f"[green]✓ Mode izin diganti ke {arg}[/]")  # baru setelah mesin menerimanya

                if client is not None:
                    asyncio.ensure_future(apply_mode())
                else:
                    console.print(f"[green]✓ Mode izin diganti ke {arg}[/]")
            elif client is not None:
                await handle_command(text, client, self)

        try:
            await self.prompt.above(job)
        except Exception as e:
            self.note(f"[red]✗ {name} gagal: {e}[/]")

    async def steer(self, text: str) -> None:
        """Pesan susulan: dikirim sekarang juga. Claude Code menyisipkannya setelah tool call yang sedang jalan
        selesai; kalau giliran keburu selesai (atau dihentikan), pesan ini otomatis jadi giliran berikutnya
        (lihat continue_turn). Gemanya ("› …") dicetak begitu Claude benar-benar membacanya."""
        entry: list[Any] = [None, text]  # dicatat dulu: kalau hasil giliran datang duluan, giliran dianggap berlanjut
        self.sent_pending.append(entry)
        try:
            to_send = await self.prompt.above(lambda: compose(self, text))
            entry[0] = to_send
            if self.client is None:
                raise ClaudeSDKError("mesin Claude tidak aktif")
            await self.client.query(to_send)
        except Exception as e:
            with contextlib.suppress(ValueError):
                self.sent_pending.remove(entry)
            self.note(f"[red]✗ Gagal mengirim pesan susulan: {e}[/]")

    def take_sent(self, content: str) -> str | None:
        """Gema pesan user dari mesin Claude: cocokkan dengan pesan susulan yang menunggu -> labelnya."""
        for entry in list(self.sent_pending):
            sent, label = entry
            if sent is not None and sent.strip() == content.strip():
                self.sent_pending.remove(entry)
                return label
        return None

    def interrupt_turn(self) -> bool:
        """Esc / Ctrl+C saat Claude bekerja: hentikan giliran kita (atau giliran otomatis).
        True kalau ada yang dihentikan."""
        if self.fg_active:
            if self.stopping:
                return False
            self.stopping = True
            fut = self.turn_future
            lead = "" if self.tui_turn else "\n"  # tanpa prompt: spinner Live baru saja dihapus, mulai di baris baru
            if self.quiet_turn:  # cek status goal: cukup berhenti menunggu; jangan hentikan giliran Claude yang mungkin jalan
                self.goal_late = True
                self.spin_stop()
                self.note(f"{lead}[dim]cek status goal dilewati[/]")
                if fut is not None and not fut.done():
                    fut.set_result(None)
                return True
            self.interrupted = True
            self.spin_stop()
            self.note(f"{lead}[yellow]⏹ Menghentikan Claude…[/]")
            if self.client:
                asyncio.ensure_future(self._call(self.client.interrupt()))
            return True
        if self.auto_running() and not self.auto_interrupted:
            self.interrupt_auto()
            return True
        return False

    async def confirm_exit_above(self) -> None:
        """Ctrl+D saat Claude bekerja: tanya dulu di atas prompt; kalau ya, prompt ditutup (loop utama keluar)."""
        if await self.prompt.above(lambda: confirm_drop_tasks(self, "keluar")):
            self.exit_confirmed = True
            self.prompt.abort(EOFError())

    def on_turn_finished(self) -> None:
        """Task giliran selesai: proses antrean (kalau ada) lewat prompt, atau cukup segarkan toolbar."""
        self.turn_task = None
        self.prompt.drain()

    def continue_turn(self) -> None:
        """Hasil giliran datang padahal masih ada pesan susulan yang belum dibaca Claude: Claude Code langsung
        memulai giliran baru untuk pesan itu, jadi giliran kita (spinner, Esc, antrean) tetap dianggap jalan."""
        sent, label = self.sent_pending[0]
        self.begin_turn(label)
        self.quiet_turn, self.turn_prompt = False, sent or ""
        self.cont_seq += 1
        asyncio.get_running_loop().call_later(10, self._continuation_check, self.turn_future, self.cont_seq)

    def _continuation_check(self, fut: asyncio.Future, seq: int) -> None:
        if seq != self.cont_seq or fut is not self.turn_future or fut.done() or self.cli_busy:
            return
        for _, label in list(self.sent_pending):  # mesin tidak memulai giliran untuk pesan ini: jangan menunggu selamanya
            self.note(f"[yellow]⚠ Pesan susulan tidak diproses Claude:[/] {rich_escape(clip(oneline(label), 80))}")
        self.sent_pending.clear()
        fut.set_result(self.last_result)

    # ---------- format tampilan tool ----------
    def rel(self, p: str) -> str:
        if not p:
            return ""
        try:
            return str(Path(p).resolve().relative_to(self.repo))
        except (ValueError, OSError):
            pass
        with contextlib.suppress(ValueError, OSError):  # lampiran (gambar ditempel, upload GUI): cukup namanya
            if Path(p).resolve().is_relative_to(UPLOAD_DIR.resolve()):
                return f"📎 {Path(p).name}"
        return p

    def abs_path(self, p: str) -> Path:
        try:
            path = Path(p).expanduser()
        except RuntimeError:  # "~namauser" yang tidak ada di komputer ini
            path = Path(p)
        return path if path.is_absolute() else self.repo / path

    def find_line(self, path: str, old: str, new: str) -> int:
        """Cari nomor baris tempat edit terjadi (sebelum atau sesudah edit diterapkan)."""
        try:
            f = self.abs_path(path)
            if f.stat().st_size > 5_000_000:
                return 1
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return 1
        for needle in (old, new):
            if needle:
                idx = text.find(needle)
                if idx >= 0:
                    return text.count("\n", 0, idx) + 1
        return 1

    def edit_view(self, path: str, old: str, new: str, max_lines: int = 14) -> Group:
        start = self.find_line(path, old, new)
        old_l, new_l = old.splitlines(), new.splitlines()
        rows: list[tuple[int | None, str, str]] = []
        adds = dels = 0
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old_l, new_l, autojunk=False).get_opcodes():
            if tag == "equal":
                seg: list[tuple[int | None, str, str]] = [(start + j1 + k, " ", new_l[j1 + k]) for k in range(j2 - j1)]
                if len(seg) > 4:
                    seg = seg[:2] + [(None, "⋮", "")] + seg[-2:]
                rows += seg
                continue
            rows += [(start + i, "-", old_l[i]) for i in range(i1, i2)]
            rows += [(start + j, "+", new_l[j]) for j in range(j1, j2)]
            dels += i2 - i1
            adds += j2 - j1
        width = len(str(max((r[0] or 0) for r in rows))) if rows else 1
        body = Text()
        for ln, sign, line in rows[:max_lines]:
            if sign == "⋮":
                body.append(" " * width + "  ⋮\n", style="dim")
                continue
            style = {"+": "green", "-": "red"}.get(sign, "dim")
            body.append(f"{ln:>{width}} {sign} ", style="dim" if sign == " " else style)
            body.append(clip(line, 150) + "\n", style=style)
        if len(rows) > max_lines:
            body.append(f"… +{len(rows) - max_lines} baris diff lagi\n", style="dim")
        body.rstrip()
        parts = []
        if adds:
            parts.append(f"ditambah {adds} baris")
        if dels:
            parts.append(f"dihapus {dels} baris")
        summary = Text(", ".join(parts).capitalize() or "Tanpa perubahan", style="dim")
        return Group(summary, body)

    @staticmethod
    def write_view(content: str, max_lines: int = 6) -> Text:
        lines = content.splitlines()
        width = len(str(min(len(lines), max_lines))) if lines else 1
        t = Text(f"Menulis {len(lines)} baris\n", style="dim")
        for i, line in enumerate(lines[:max_lines], 1):
            t.append(f"{i:>{width}}  ", style="dim")
            t.append(clip(line, 150) + "\n")
        if len(lines) > max_lines:
            t.append(f"… +{len(lines) - max_lines} baris\n", style="dim")
        t.rstrip()
        return t

    @staticmethod
    def todo_view(todos: list[dict[str, Any]]) -> Text:
        t = Text()
        for item in todos:
            status = item.get("status")
            content = item.get("content", "")
            if status == "completed":
                t.append("☒ " + content + "\n", style="green dim strike")
            elif status == "in_progress":
                t.append("◐ " + item.get("activeForm", content) + "\n", style="bold yellow")
            else:
                t.append("☐ " + content + "\n")
        t.rstrip()
        return t

    def describe_tool(self, name: str, inp: dict[str, Any], full: bool = False) -> tuple[str, Any]:
        """Kembalikan (ringkasan satu baris, detail tambahan atau None). full=True untuk prompt izin."""
        if name == "Read":
            s = self.rel(inp.get("file_path", ""))
            if inp.get("offset") or inp.get("limit"):
                s += f", baris {inp.get('offset', 1)}" + (f"+{inp['limit']}" if inp.get("limit") else "")
            return s, None
        if name == "Write":
            return self.rel(inp.get("file_path", "")), self.write_view(inp.get("content", ""), 20 if full else 6)
        if name == "Edit":
            return self.rel(inp.get("file_path", "")), self.edit_view(
                inp.get("file_path", ""), inp.get("old_string", ""), inp.get("new_string", ""), 40 if full else 14
            )
        if name == "MultiEdit":
            edits = inp.get("edits", [])
            path = inp.get("file_path", "")
            views: list[Any] = [
                self.edit_view(path, e.get("old_string", ""), e.get("new_string", ""), 12 if full else 8)
                for e in edits[:3]
            ]
            if len(edits) > 3:
                views.append(Text(f"… +{len(edits) - 3} edit lagi", style="dim"))
            return f"{self.rel(path)}, {len(edits)} edit", Group(*views)
        if name == "NotebookEdit":
            return self.rel(inp.get("notebook_path", "")), None
        if name in ("Bash", "PowerShell"):  # PowerShell: tool shell Claude Code di Windows tanpa Git Bash
            desc = inp.get("description")
            cmd = inp.get("command", "")
            if full:
                return "", Group(Text(cmd, style="bold"), *([Text(desc, style="dim")] if desc else []))
            extra = " (latar belakang)" if inp.get("run_in_background") else ""
            return clip(cmd, 300) + extra, (Text(desc, style="dim") if desc else None)
        if name in ("Glob", "Grep"):
            s = f'"{inp.get("pattern", "")}"'
            if inp.get("path"):
                s += f" di {self.rel(inp['path'])}"
            if inp.get("glob"):
                s += f" ({inp['glob']})"
            return s, None
        if name == "WebSearch":
            return inp.get("query", ""), None
        if name == "WebFetch":
            return inp.get("url", ""), None
        if name in ("Task", "Agent"):
            bg = " · background" if inp.get("run_in_background") else ""
            return f"{inp.get('subagent_type', 'agent')}: {inp.get('description', '')}{bg}", None
        if name in ("TaskStop", "TaskOutput", "BashOutput", "KillShell"):
            tid = str(inp.get("task_id") or inp.get("shell_id") or inp.get("bash_id") or "")
            t = self.tasks.get(tid)
            return (f"#{t.num} {t.desc}" if t else tid), None
        if name == "Monitor":
            return clip(oneline(str(inp.get("description") or inp.get("command") or "")), 200), None
        if name == "SendMessage":
            return f"→ {inp.get('to', '')}: {clip(oneline(str(inp.get('summary') or inp.get('message') or '')), 100)}", None
        if name == "ScheduleWakeup":
            return f"{inp.get('delaySeconds', '?')} detik · {clip(str(inp.get('reason', '')), 100)}", None
        if name == "TodoWrite":
            return "", self.todo_view(inp.get("todos", []))
        if name == "Skill":
            return inp.get("skill", inp.get("command", "")), None
        if name == "ToolSearch":
            return inp.get("query", ""), None
        if name == "ExitPlanMode":
            return "", None  # rencananya ditampilkan di panel persetujuan
        if name == "AskUserQuestion":  # pertanyaannya tampil di panel pertanyaan
            qs = [q for q in inp.get("questions") or [] if isinstance(q, dict)]
            return clip(oneline(str(qs[0].get("question") or "")), 120) if len(qs) == 1 else f"{len(qs)} pertanyaan", None
        return clip(json.dumps(inp, ensure_ascii=False), 400 if full else 160), None

    def on_stream(self, msg: Any) -> None:
        """Potongan jawaban yang sedang ditulis Claude. Terminal: tidak dipakai (jawaban dicetak utuh)."""

    def models_changed(self) -> None:
        """Daftar model dari mesin Claude Code sudah dimuat. GUI: daftar pilihan model diperbarui."""

    def new_view(self, kind: str, session_id: str | None) -> None:
        """Percakapan berganti ("clear" = baru, "resume" = lanjutkan). Terminal: cuplikan riwayat di bawah yang lama.
        GUI (WebUI): layar dibersihkan dan isi percakapan yang dilanjutkan ditampilkan lengkap."""
        if kind == "resume" and session_id:
            show_history(session_id, self.repo)

    def remember_answer(self, text: str) -> list[tuple[str, int]]:
        """Simpan jawaban Claude untuk /copy. Tiap blok kodenya mendapat nomor urut sesi; return (isi, nomor) per blok
        sesuai urutannya (blok kosong: nomor 0; blok yang sama persis di satu jawaban memakai satu nomor)."""
        self.answers.append(text)
        del self.answers[:-50]
        seen: dict[str, int] = {}
        out = []
        for code in code_blocks(text):
            if code and code not in seen:
                self.code_blocks.append(code)
                seen[code] = len(self.code_blocks)
            out.append((code, seen.get(code, 0)))
        return out

    # ---------- tampilan pesan (versi GUI: WebUI) ----------
    def show_text(self, text: str) -> None:
        """Jawaban Claude (markdown). Blok kodenya diberi label "📋 /copy N"."""
        nums = {code: n for code, n in self.remember_answer(text) if n}
        console.print()
        console.print(CopyMarkdown(text, nums) if nums else Markdown(text))
        console.print()

    def show_thinking(self, text: str) -> None:
        lines = text.splitlines()
        body = "\n".join(lines[:6]) + (f"\n… +{len(lines) - 6} baris" if len(lines) > 6 else "")
        console.print(Text("✻ Berpikir…", style="dim italic"))
        console.print(Padding(Text(body, style="dim italic"), (0, 0, 0, 2)))

    def show_user(self, text: str, gap: bool = True) -> None:
        """Pesan user yang baru diproses (pesan susulan yang dibaca Claude, perintah yang dijalankan saat Claude bekerja)."""
        if gap:
            console.print()
        console.print(Text.assemble(("› ", "bold cyan"), (text, "")))

    def print_tool_use(self, block: ToolUseBlock, nested: bool) -> None:
        summary, detail = self.describe_tool(block.name, block.input or {})
        label = TOOL_LABEL.get(block.name, block.name)
        indent = 4 if nested else 0
        line = Text.assemble(("● ", "magenta" if nested else "green"), (label, "bold"))
        if summary:
            line.append(f"({summary})")
        console.print(Padding(line, (0, 0, 0, indent)))
        if detail is not None:
            console.print(Padding(detail, (0, 0, 0, indent + 4)))

    @staticmethod
    def result_text(block: ToolResultBlock) -> str:
        c = block.content
        if c is None:
            return ""
        if isinstance(c, str):
            return c
        parts = []
        for item in c:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
            elif isinstance(item, dict) and item.get("type") == "image":
                parts.append("[gambar]")
        return "\n".join(parts)

    def print_tool_result(self, block: ToolResultBlock, nested: bool) -> None:
        msg = self.result_summary(block)
        if msg is not None:
            console.print(Padding(Text(f"⎿  {msg}", style="red" if block.is_error else "dim"), (0, 0, 0, 6 if nested else 2)))

    def result_summary(self, block: ToolResultBlock) -> str | None:
        """Ringkasan hasil tool (baris "⎿ …"); None = tidak perlu ditampilkan."""
        name = self.tool_names.get(block.tool_use_id, "")
        if name == "AskUserQuestion":  # pertanyaan & jawabannya (atau "Claude memutuskan sendiri") sudah tampil
            return None
        text = self.result_text(block).strip("\n")
        if block.is_error:
            return "Error: " + clip(text.splitlines()[0] if text else "gagal", 300)
        if name == "TodoWrite":
            return None
        task = self.task_by_tool.get(block.tool_use_id)
        if name == "Read":
            msg = f"Membaca {len(text.splitlines())} baris"
        elif name in ("Edit", "MultiEdit", "Write", "NotebookEdit"):
            msg = "Tersimpan"
        elif name in ("Task", "Agent"):
            msg = self.agent_result(text, task)
        elif task is not None and task.background:  # Bash / Monitor yang dijalankan di background
            m = re.search(r"written to: (\S+)", text)
            if m and not task.output_file:
                task.output_file = m.group(1).rstrip(".")
            msg = f"Berjalan di background sebagai #{task.num} · progres tampil live, detail: /tasks {task.num}"
        else:
            lines = text.splitlines() or ["(tidak ada output)"]
            shown = [clip(x, 180) for x in lines[:4]]
            if len(lines) > 4:
                shown.append(f"… +{len(lines) - 4} baris")
            msg = "\n   ".join(shown)
        return msg

    @staticmethod
    def agent_result(text: str, task: BgTask | None) -> str:
        """Hasil tool Agent: 'Selesai (3 tool · 12.3k token · 8s)' + awal laporannya (tanpa metadata internal)."""
        if text.startswith("Async agent launched"):
            num = f" sebagai #{task.num}" if task else ""
            return f"Berjalan di background{num} · progres tampil live di bawah prompt, detail: /tasks"
        usage: dict[str, int] = {}
        m = re.search(r"<usage>(.*?)</usage>", text, re.S)
        if m:
            usage = {k: int(v) for k, v in re.findall(r"(\w+):\s*(\d+)", m.group(1))}
        tokens = usage.get("subagent_tokens") or usage.get("total_tokens") or (task.tokens if task else 0)
        tools = usage.get("tool_uses", task.tool_uses if task else 0)
        dur = usage.get("duration_ms", 0) / 1000 or (task.elapsed() if task else 0)
        report = text.split("The report follows:", 1)[-1]
        report = re.split(r"\nagentId: ", report)[0]
        report = re.sub(r"<(tools-used-before-summary|usage)>.*?</\1>", "", report, flags=re.S)
        lines = [ln.strip() for ln in report.strip().splitlines() if ln.strip()]
        head = f"Selesai ({tools} tool · {fmt_tokens(tokens)} token · {fmt_dur(dur)})"
        shown = [clip(x, 180) for x in lines[:3]] + ([f"… +{len(lines) - 3} baris"] if len(lines) > 3 else [])
        return "\n   ".join([head, *shown])

    # ---------- event tugas background ----------
    def on_task_event(self, msg: Any) -> None:
        d = msg.data if isinstance(getattr(msg, "data", None), dict) else {}
        if isinstance(msg, TaskStartedMessage):
            ttype = msg.task_type or d.get("task_type") or ""
            detached = bool(d.get("is_backgrounded"))
            parent = self.tasks.get(d.get("parent_task_id") or "")
            if ttype != "local_agent" and not detached:
                return  # command biasa milik sebuah agent (ditunggu), cukup tercatat sebagai aktivitas agent
            t = self.tasks.get(msg.task_id)
            if t is None:
                self.task_seq += 1
                t = self.tasks[msg.task_id] = BgTask(id=msg.task_id, num=self.task_seq,
                                                      kind=TASK_KIND.get(ttype, ttype or "tugas"),
                                                      desc=msg.description or "")
                if parent:
                    parent.note(f"▸ memulai #{t.num} {t.label.lower()}: {clip(t.desc, 80)}")
            # (daftar background dari CLI kadang datang duluan -> lengkapi datanya di sini)
            t.desc = msg.description or t.desc
            t.agent_type = str(d.get("subagent_type") or t.agent_type)
            t.tool_use_id = msg.tool_use_id or t.tool_use_id
            t.prompt = str(d.get("prompt") or t.prompt)
            t.parent = d.get("parent_task_id") or t.parent
            t.detached = t.detached or detached
            t.background = t.detached or bool(parent and parent.background)
            if t.tool_use_id:
                self.task_by_tool[t.tool_use_id] = t
            return
        t = self.tasks.get(msg.task_id)
        if t is None:
            return
        if isinstance(msg, TaskProgressMessage):
            u = msg.usage or {}
            t.tokens = int(u.get("total_tokens") or t.tokens)
            t.tool_uses = int(u.get("tool_uses") or t.tool_uses)
            t.last_tool = msg.last_tool_name or t.last_tool
            if msg.description and msg.description != t.desc and not t.activity:
                t.activity = msg.description
        elif isinstance(msg, TaskUpdatedMessage):
            patch = msg.patch or {}
            if patch.get("is_backgrounded"):
                t.background = t.detached = True
            status = msg.status or patch.get("status")
            if status in TERMINAL_STATUSES:
                t.finish(status)  # diumumkan saat notifikasi / daftar background berubah (ada ringkasannya)
        elif isinstance(msg, TaskNotificationMessage):
            t.summary = msg.summary or t.summary
            t.output_file = msg.output_file or t.output_file
            if msg.usage:
                t.tokens = int(msg.usage.get("total_tokens") or t.tokens)
                t.tool_uses = int(msg.usage.get("tool_uses") or t.tool_uses)
            t.finish(msg.status)
            self.announce(t)

    def on_bg_changed(self, tasks: list[dict[str, Any]]) -> None:
        """Daftar resmi tugas background yang masih jalan (dari CLI)."""
        alive = set()
        for info in tasks or []:
            tid = str(info.get("task_id") or "")
            if not tid:
                continue
            alive.add(tid)
            if tid not in self.tasks:  # biasanya datang sebelum task_started
                self.task_seq += 1
                ttype = str(info.get("task_type") or "")
                self.tasks[tid] = BgTask(id=tid, num=self.task_seq, kind=TASK_KIND.get(ttype, ttype or "tugas"),
                                         desc=str(info.get("description") or ""),
                                         agent_type=str(info.get("subagent_type") or ""))
            self.tasks[tid].background = self.tasks[tid].detached = True
        for t in list(self.tasks.values()):
            if t.detached and t.id not in alive and t.status == "running":
                t.finish("completed")
            self.announce(t)

    def announce(self, t: BgTask) -> None:
        """Satu baris saat tugas background selesai / gagal / dihentikan."""
        if t.announced or not t.background or t.status == "running":
            return
        if not t.detached:  # agent di dalam agent background: cukup dicatat di log induknya
            t.announced = True
            parent = self.tasks.get(t.parent or "")
            if parent:
                parent.note(f"▸ #{t.num} {STATUS_VIEW.get(t.status, ('', '', t.status))[2]}: {clip(t.desc, 80)}")
            return
        t.announced = True
        self.bg_finished = True
        icon, style, word = STATUS_VIEW.get(t.status, ("•", "dim", t.status))
        self.spin_stop()
        line = Text.assemble((f"{icon} ", style), (f"#{t.num} ", "bold"), (f"{t.label} background {word}: ", style),
                             (clip(oneline(t.desc), 80), "bold"), (" · " + " · ".join(t.stats()), "dim"))
        console.print(line)
        summary = t.summary if t.summary and t.summary != t.desc else ""
        if summary:
            console.print(Padding(Text(clip(oneline(summary), 300), style="dim"), (0, 0, 0, 2)))
        self.spin_start(self.current_tool)

    def render_bg(self, task: BgTask, msg: Any) -> None:
        """Pesan dari agent background: dicatat ke log-nya (/tasks N) + satu baris ringkas di layar."""
        if isinstance(msg, AssistantMessage):
            for b in msg.content:
                if isinstance(b, ToolUseBlock):
                    self.tool_names[b.id] = b.name
                    summary, _ = self.describe_tool(b.name, b.input or {})
                    entry = TOOL_LABEL.get(b.name, b.name) + (f"({clip(oneline(summary), 120)})" if summary else "")
                    task.note(entry)
                    task.activity = entry
                    if self.bg_log:
                        self.print_bg(task, entry)
                elif isinstance(b, TextBlock) and b.text.strip():
                    task.note("💬 " + clip(oneline(b.text), 300))
        elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
            for b in msg.content:
                if isinstance(b, ToolResultBlock) and b.is_error:
                    first = (self.result_text(b).strip().splitlines() or ["gagal"])[0]
                    task.note("✗ " + clip(first, 200))
                    if self.bg_log:
                        self.print_bg(task, "✗ " + first, "red")

    def print_bg(self, task: BgTask, entry: str, style: str = "dim") -> None:
        self.spin_stop()
        line = Text.assemble(("  ⧗ ", "yellow"), (f"#{task.num} {clip(oneline(task.desc), 30)}", "bold dim"),
                             (" › ", "dim"), (oneline(entry), style))
        line.truncate(max(console.width - 1, 20), overflow="ellipsis")
        console.print(line)
        self.spin_start(self.current_tool)

    # ---------- pesan dari SDK ----------
    def render(self, msg: Any) -> None:
        if isinstance(msg, StreamEvent):
            self.on_stream(msg)
            return
        if isinstance(msg, RateLimitEvent):
            info = msg.rate_limit_info
            status = getattr(info, "status", "")
            if status and status != "allowed":
                console.print(f"[yellow]⚠ Rate limit: {status}[/]")
            return
        if isinstance(msg, ConversationResetMessage):
            self.on_reconnect()  # total biaya proses di-reset oleh CLI; simpan yang lama
            return
        if TASK_EVENTS and isinstance(msg, TASK_EVENTS):
            self.on_task_event(msg)
            return
        if isinstance(msg, SystemMessage):
            if msg.subtype == "init":
                self.on_init(msg.data)
                if self.auto_header:  # CLI memulai giliran sendiri (mis. tugas background selesai)
                    self.print_auto_header()
            elif msg.subtype == "background_tasks_changed":
                self.on_bg_changed(msg.data.get("tasks") or [])
            elif msg.subtype == "compact_boundary":
                console.print("[dim]✻ Konteks percakapan dipadatkan (compact)[/]")
            elif msg.subtype == "notification":
                self.on_notification(msg.data)
            return

        parent_id = getattr(msg, "parent_tool_use_id", None)
        nested = bool(parent_id)
        task = self.task_by_tool.get(parent_id) if parent_id else None
        if task is not None and task.background:  # pesan dari agent background
            self.render_bg(task, msg)
            return

        if isinstance(msg, AssistantMessage):
            if msg.error:
                console.print(f"[red]⚠ Error dari API: {msg.error}[/]")
            usage = getattr(msg, "usage", None) or {}
            if usage.get("output_tokens"):
                key = getattr(msg, "message_id", None) or str(id(msg))
                self.out_tokens[key] = usage["output_tokens"]
            if self.goal and not nested and getattr(msg, "stop_reason", None) == "end_turn":
                self.goal_note = "🎯 pemeriksa menilai goal…"  # Claude selesai bicara -> Stop hook (pemeriksa) jalan
            for b in msg.content:
                if isinstance(b, TextBlock) and b.text.strip():
                    self.spin_stop()
                    if nested:
                        console.print(Padding(Text(clip(b.text, 400), style="dim"), (0, 0, 0, 4)))
                    elif self.on_goal_reply(b.text):
                        self.printed_text = True  # jawaban lokal /goal dari Claude Code -> versi Indonesia
                    else:
                        self.printed_text = True
                        self.show_text(b.text)
                elif isinstance(b, ThinkingBlock) and b.thinking.strip():
                    self.spin_stop()
                    self.show_thinking(b.thinking.strip())
                elif isinstance(b, ToolUseBlock):
                    self.spin_stop()
                    self.tool_names[b.id] = b.name
                    path = (b.input or {}).get("file_path") if b.name in ("Write", "Edit", "MultiEdit") else None
                    if path and Path(str(path)).parent.name == "plans" and str(path).endswith(".md"):
                        self.plan_file = str(path)
                    self.print_tool_use(b, nested)
                    self.current_tool = b.name
                    if task is not None:  # sub-agent foreground: catat untuk spinner & /tasks
                        summary, _ = self.describe_tool(b.name, b.input or {})
                        task.activity = TOOL_LABEL.get(b.name, b.name) + (f"({clip(oneline(summary), 80)})" if summary else "")
                        task.note(task.activity)
            self.spin_start(self.current_tool)
        elif isinstance(msg, UserMessage):
            self.goal_note = ""
            if self.auto_header and not nested:  # giliran otomatis yang baru terdeteksi (lihat classify)
                self.print_auto_header()
            blocks = msg.content if isinstance(msg.content, list) else []
            results = [b for b in blocks if isinstance(b, ToolResultBlock)]
            if results:
                self.spin_stop()
                for b in results:
                    self.print_tool_result(b, nested)
                self.spin_start()
            elif (not nested and blocks and isinstance(blocks[0], TextBlock)
                  and blocks[0].text.startswith("Stop hook feedback:")):
                self.on_stop_feedback(blocks[0].text)  # pemeriksa goal: "belum terpenuhi" + alasannya
            elif not nested and isinstance(msg.content, str) and is_ours(getattr(msg, "origin", None)):
                label = self.take_sent(msg.content)
                if label is not None:  # pesan susulan baru dibaca Claude -> tampilkan di titik ini
                    self.spin_stop()
                    self.show_user(label)
                    self.checkpoint_label = label
                    self.spin_start(self.current_tool)
                if msg.uuid and self.checkpoint_label is not None:
                    # Gema dari prompt user sendiri (bukan notifikasi otomatis) -> titik untuk /rewind
                    self.checkpoints.append((msg.uuid, self.checkpoint_label))
                    self.checkpoint_label = None
        elif isinstance(msg, ResultMessage):
            self.on_result(msg)

    def print_auto_header(self) -> None:
        self.auto_header = False
        console.print()
        if self.bg_finished:
            console.print("[cyan]✻ Tugas background selesai — Claude menanggapi hasilnya[/] [dim](esc untuk menghentikan)[/]")
        elif self.goal:
            console.print("[cyan]✻ Claude melanjutkan goal secara otomatis[/] [dim](esc untuk menghentikan)[/]")
        else:
            console.print("[cyan]✻ Claude melanjutkan secara otomatis[/]")
        self.bg_finished = False

    def begin_auto_turn(self) -> None:
        """Giliran otomatis (dimulai CLI sendiri) baru saja mulai: status per giliran dari nol."""
        self.auto_start = time.monotonic()
        self.auto_header = not self.goal_late  # jawaban /goal yang terlambat bukan giliran baru
        self.auto_interrupted = False
        self.printed_text = False
        self.turn_checks = 0
        self.turn_capped = False
        self.goal_note = ""
        if self.goal:  # giliran otomatis sedang jalan -> goal tidak lagi "menunggu user"
            self.goal.paused, self.goal.pause_cause = False, ""

    # ---------- pembaca pesan (jalan terus selama sesi) ----------
    def classify(self, msg: Any) -> None:
        """Catat giliran siapa yang sedang jalan / selesai, sebelum pesannya ditampilkan."""
        if isinstance(msg, SystemMessage) and not isinstance(msg, TASK_EVENTS) and msg.subtype == "init":
            if self.turn_future is None and not self.cli_busy:  # giliran otomatis, bukan prompt kita
                self.begin_auto_turn()
            self.cli_busy = True
        elif isinstance(msg, UserMessage) and not msg.parent_tool_use_id and isinstance(msg.content, str):
            origin = getattr(msg, "origin", None)
            if self.turn_future is not None and is_ours(origin):
                self.echo_seen = True  # prompt kita sudah mulai diproses
                if self.goal and self.goal.paused and not self.quiet_turn:
                    self.goal.paused, self.goal.pause_cause = False, ""  # pesan user = melanjutkan goal yang dijeda
            elif self.turn_future is not None and self.quiet_turn and not self.auto_during_quiet:
                # Giliran otomatis (notifikasi tugas) ternyata mulai tepat saat cek status goal dikirim:
                # tampilkan seperti giliran otomatis biasa; jawaban /goal datang setelahnya.
                self.auto_during_quiet = True
                self.begin_auto_turn()
        elif isinstance(msg, ResultMessage):
            fut = self.turn_future
            ours = fut is not None and not fut.done() and (is_ours(msg.origin) or self.echo_seen or self.interrupted)
            words = self.turn_prompt.split()
            goal_local = words[:1] == ["/goal"] and (len(words) == 1 or (len(words) == 2 and words[1].lower() in GOAL_CLEAR_WORDS))
            if ours and self.goal_late and msg.num_turns == 0 and not self.echo_seen and not goal_local:
                ours = False  # jawaban "/goal" yang terlambat, bukan hasil prompt user yang sedang ditunggu
            self.result_ours = bool(ours)

    async def dispatch(self, msg: Any) -> None:
        self.classify(msg)
        if self.prompt.active():  # user sedang di prompt: cetak di atas prompt tanpa merusak ketikan
            with console.capture() as cap:
                self.safe_render(msg)
            out = cap.get()
            if out:
                await self.prompt.run_above(lambda: write_raw(out))
        else:
            self.safe_render(msg)
        if isinstance(msg, ResultMessage):
            self.cli_busy = False
            fut = self.turn_future
            if fut is not None and not fut.done():
                if self.result_ours and self.sent_pending:  # pesan susulan belum dibaca: giliran berlanjut
                    self.continue_turn()
                elif self.result_ours:
                    fut.set_result(msg)
                else:  # pengaman: prompt kita ternyata tidak pernah diproses
                    asyncio.get_running_loop().call_later(15, self._stale_check, fut)
            if not self.result_ours and self.client:
                asyncio.ensure_future(self.refresh_context(self.client, warn=False))

    def _stale_check(self, fut: asyncio.Future) -> None:
        if not fut.done() and not self.cli_busy:
            fut.set_result(None)

    def safe_render(self, msg: Any) -> None:
        try:
            self.render(msg)
        except WrongAuthSource:
            raise
        except Exception as e:  # bug tampilan jangan sampai memutus sesi
            console.print(Text(f"⚠ Gagal menampilkan {type(msg).__name__}: {e}", style="dim"))

    def on_pump_error(self, err: BaseException) -> None:
        self.pump_error = err
        self.cli_busy = False
        fut = self.turn_future
        if fut is not None and not fut.done():
            fut.set_exception(err)
        else:
            self.prompt.abort(err)

    def on_init(self, data: dict[str, Any]) -> None:
        source = data.get("apiKeySource", "?")
        if source != "ANTHROPIC_API_KEY":
            raise WrongAuthSource(source)
        self.auth_source = source
        self.cli_version = data.get("claude_code_version", self.cli_version)
        self.session_id = data.get("session_id") or self.session_id
        for c in data.get("slash_commands", []) or []:
            self.prompt.commands.setdefault("/" + str(c).lstrip("/"), "")
        if self.header_shown:
            return
        self.header_shown = True
        console.print(
            f"[dim]✓ Terhubung · model [bold]{data.get('model', '?')}[/bold] · "
            f"mode {data.get('permissionMode', '?')} · auth: {source} · "
            f"{len(data.get('tools', []))} tool tersedia[/]"
        )
        tools = data.get("tools") or []
        if "PowerShell" in tools and "Bash" not in tools:  # Windows tanpa Git Bash
            console.print("[dim]  Command dijalankan lewat PowerShell (Git Bash tidak ditemukan · "
                          "pasang Git for Windows untuk memakai Bash: winget install -e --id Git.Git)[/]")

    def on_result(self, msg: ResultMessage) -> None:
        self.spin_stop()
        self.session_id = msg.session_id or self.session_id
        self.failures = 0
        # total_cost_usd kumulatif per percakapan: saat percakapan dilanjutkan (--resume, -c, /resume, sambung ulang),
        # mesin memulihkan biaya lamanya (lastCost). Hasil pertama proses seperti itu selalu cek /goal lokal tanpa
        # panggilan API (num_turns 0), jadi angkanya = biaya yang dipulihkan -> titik nol, bukan pengeluaran baru.
        total = msg.total_cost_usd or 0.0
        if not self.cost_seen:
            self.cost_seen = True
            if msg.num_turns == 0 and total > 0:
                self.cost_offset = total
        spent = max(total - self.cost_offset, 0.0)
        turn_cost = max(spent - self.cost_proc, 0.0)
        self.cost_proc = max(spent, self.cost_proc)
        log_cost(turn_cost, self.args.model, self.repo)

        if self.result_ours:
            self.last_result = msg
            self.goal_cmd = self.goal_why = None  # jawaban /goal selalu datang di giliran kita sendiri
        self.goal_note = ""
        g = self.goal

        if msg.stop_reason == "refusal":
            console.print("[yellow]⚠ Claude menolak melanjutkan permintaan ini.[/]")
        usage = msg.usage or {}
        tokens = f" · ↓ {fmt_tokens(usage['output_tokens'])} token" if usage.get("output_tokens") else ""
        checks = f" · 🎯 {self.turn_checks} cek" if self.turn_checks else ""
        stats = (f"{msg.num_turns} langkah · {msg.duration_ms / 1000:.1f} detik{tokens}{checks} · "
                 f"biaya: ${turn_cost:.4f} · total sesi: ${self.cost_total:.4f}")
        # Jawaban perintah lokal Claude Code (/goal, /compact, ...): 0 langkah, tanpa panggilan API.
        local = msg.num_turns == 0 and msg.subtype == "success" and not msg.is_error and not self.interrupted
        if local:
            self.goal_late = False
        if not self.result_ours:  # giliran otomatis (mis. menanggapi tugas background)
            if not self.printed_text and not msg.is_error and msg.result and msg.result.strip():
                self.show_text(msg.result)
            self.printed_text = False
            if local:
                self.auto_interrupted = False
                return
            if self.auto_interrupted:
                head = "[yellow]⏹ Respons otomatis dihentikan[/]"
            elif msg.is_error or msg.subtype != "success":
                head = f"[red]✗ Respons otomatis berhenti ({msg.subtype})[/]"
                self.auto_failed = True
            else:
                head = "[green]✓ Respons otomatis selesai[/]"
            console.print(f"{head}[dim]  ·  {stats}[/]")
            if g:  # tidak bisa tanya Claude Code dari sini (jalur pembaca pesan) -> simpulkan dari alurnya
                if self.auto_interrupted or msg.is_error or msg.subtype != "success":
                    g.paused, g.pause_cause = True, ("dihentikan user" if self.auto_interrupted else "error")
                    if not self.auto_interrupted:
                        self.goal_auto_err = msg.subtype  # Claude Code mungkin menghapus goal-nya -> dicek sebelum prompt berikutnya
                    console.print(f"[yellow]⏸ Goal dijeda · {g.pause_cause} · kirim pesan untuk melanjutkan, "
                                  "/goal clear untuk membatalkan[/]")
                elif self.turn_capped or self.running_bg():
                    pass  # batas cek sudah dijelaskan / penilaian ditunda selama ada tugas background
                else:
                    self.goal_finish(inferred=True)
            self.auto_interrupted = False
            return
        if local:
            if not self.printed_text and msg.result and msg.result.strip():
                self.show_text(msg.result)
            if turn_cost > 0 or msg.duration_ms >= 1000:  # mis. /compact: ada biaya/waktu -> tetap tampilkan
                console.print(f"[green]✓ Selesai[/][dim]  ·  {stats}[/]")
            return  # jawaban seketika (/goal status, dll): tanpa "✓ Selesai · 0 langkah"
        if self.interrupted and self.perm_unanswerable:
            console.print("[yellow]⏹ Giliran dihentikan: ada izin yang tidak bisa ditanyakan (tanpa terminal)[/]", end="")
        elif self.interrupted and self.sent_pending:  # pesan susulan menunggu: Claude Code lanjut ke pesan itu
            console.print("[yellow]⏹ Dihentikan oleh user[/] [dim]· lanjut ke pesan susulan[/]", end="")
        elif self.interrupted:
            console.print("[yellow]⏹ Dihentikan oleh user[/] [dim]· ketik instruksi baru, atau 'lanjutkan'[/]", end="")
        elif msg.subtype == "error_max_budget_usd":
            console.print(f"[red]✗ Berhenti: batas budget ${self.args.budget} tercapai.[/]")
        elif msg.is_error or msg.subtype != "success":
            console.print(f"[red]✗ Berhenti ({msg.subtype})[/]")
            if msg.result:
                console.print(f"[red]{rich_escape(clip(msg.result, 500))}[/]")
        elif g and self.turn_capped:
            console.print("[yellow]⏹ Giliran diakhiri paksa — goal dijeda[/]", end="")
        else:
            # Perintah slash yang diteruskan ke Claude (mis. /compact) kadang cuma kirim hasil akhir.
            if not self.printed_text and msg.result and msg.result.strip():
                self.show_text(msg.result)
            console.print("[green]✓ Selesai[/]", end="")
        console.print(f"[dim]  ·  {stats}[/]")
        self.bell()
        n = len(self.running_bg())
        if n:
            console.print(f"[yellow]⧗ {n} tugas background masih berjalan[/] [dim]— progresnya tampil live di bawah "
                          "prompt, detail: /tasks. Claude otomatis menanggapi begitu selesai"
                          + (" · penilaian goal ditunda sampai tugas selesai, lalu Claude lanjut otomatis" if g else "")
                          + ".[/]")

    # ---------- goal (/goal) ----------
    def goal_line(self, text: str, style: str = "cyan") -> None:
        """Satu baris status goal, aman dicetak saat spinner aktif (pola yang sama dengan print_bg)."""
        self.spin_stop()
        console.print(Text(text, style=style))
        self.spin_start(self.current_tool)

    def goal_cond(self, cond: str) -> str:
        return clip(oneline(cond), 160)

    def on_goal_reply(self, text: str) -> bool:
        """Terjemahkan jawaban lokal /goal dari Claude Code. Return False kalau teks ini bukan jawaban /goal."""
        cmd, why = self.goal_cmd, self.goal_why
        head = text.strip()
        g = self.goal
        if head.startswith(("Goal condition is limited", "/goal is only available", "/goal can't run")):
            if cmd is None:
                return False
            self.goal_cmd = self.goal_why = None  # kondisi > 4000 karakter, folder belum dipercaya, hooks dimatikan
            if cmd == "set":
                self.goal_refused = True
            self.goal_line(f"⚠ {'Goal tidak diset' if cmd == 'set' else '/goal ditolak'}: {clip(oneline(head), 400)}", "yellow")
            return True
        if cmd == "set":
            if not head.startswith("Goal set:"):
                return False  # teks lain (mis. jawaban giliran otomatis yang masih jalan): tampilkan biasa, tetap tunggu
            self.goal_cmd = self.goal_why = None
            cond = head[len("Goal set:"):].strip()
            self.goal = Goal(condition=cond, cost_at_set=self.cost_total)
            self.goal_line(f"🎯 Goal ditetapkan: {cond}", "bold cyan")
            if not self.goal_explained:
                self.goal_explained = True
                console.print(Text("   Claude langsung mengerjakannya. Tiap kali ia mau berhenti, pemeriksa (model kecil, kena "
                                   "biaya per cek) menilai kondisinya — juga setelah pesan-pesanmu berikutnya. "
                                   "Esc = jeda · /goal = status · /goal clear = batal.", style="dim"))
                console.print(Text("   Pemeriksa cuma membaca percakapan: tulis kondisi yang bisa dibuktikan dari output Claude "
                                   "(mis. `pytest` exit 0, `git status` bersih) dan batasi, mis. \"atau berhenti setelah "
                                   "20 giliran\" — tidak ada batas giliran bawaan.", style="dim"))
            return True
        if head.startswith("Goal active:"):
            self.goal_cmd = self.goal_why = None
            cond, turns, reason = parse_goal_active(head)
            fresh = False
            if g is None or not same_goal(g.condition, cond):  # Claude Code = sumber kebenaran
                lg = self.last_goal
                if lg and same_goal(lg.condition, cond):  # tadi dianggap selesai/dibuang -> hidupkan lagi, hitungan tetap
                    g, self.goal, self.last_goal = lg, lg, None
                    g.ended_at = g.ended_mono = g.cost_at_end = 0.0
                else:
                    g = self.goal = Goal(condition=cond, cost_at_set=self.cost_total)
                    fresh = True
            if len(cond) > len(g.condition):
                g.condition = cond  # versi lengkap (yang lokal mungkin terpotong)
            g.cli_turns = turns
            if reason:
                g.last_reason = reason
            last = clip(oneline(g.last_reason), 200) if g.last_reason else "belum dinilai"
            if why is None:  # diketik user: /goal
                self.goal_line(f"🎯 Goal aktif: {g.condition}", "bold cyan")
                bits = [f"berjalan {fmt_dur(time.monotonic() - g.set_at)}", f"dicek {g.checks}x",
                        f"cek terakhir: {last}", f"biaya sejak diset ${max(self.cost_total - g.cost_at_set, 0.0):.4f}"]
                if turns is not None and turns != g.checks:
                    bits.append(f"(Claude Code: {turns} giliran dinilai)")
                if g.paused:
                    bits.append(f"⏸ dijeda ({g.pause_cause})")
                if fresh:
                    bits.append("(baru tercatat di sini: hitungan cek & durasi mulai dari nol)")
                console.print(Text("   " + " · ".join(bits), style="dim"))
            elif why == "auto_error":
                pass  # goal selamat dari error giliran otomatis; pesan user yang barusan melanjutkannya
            elif why in ("after_turn", "print"):
                g.paused, g.pause_cause = True, "pemeriksa tidak menilai"
                self.goal_line("⏸ Goal masih aktif: giliran berakhir tanpa keputusan pemeriksa (pemeriksa gagal/timeout?) "
                               f"· cek terakhir: {last} · kirim pesan untuk melanjutkan, /goal clear untuk membatalkan", "yellow")
            elif why == "after_error":
                g.paused, g.pause_cause = True, "error"
                self.goal_line("⏸ Goal dijeda · giliran berakhir karena error · kirim pesan untuk melanjutkan, "
                               "/goal clear untuk membatalkan", "yellow")
            elif why == "startup":
                self.goal_line(f"🎯 Goal aktif dipulihkan dari percakapan ini: {self.goal_cond(g.condition)} "
                               "(hitungan cek & durasi mulai dari nol)", "cyan")
            elif why == "recovered":
                self.goal_line(f"🎯 Goal masih aktif setelah sambung ulang: {self.goal_cond(g.condition)} "
                               "· kirim pesan untuk melanjutkan", "cyan")
            return True
        if head.startswith("Goal cleared:"):  # konfirmasi pembatalan, apa pun yang tercatat di sini
            self.goal_cmd = self.goal_why = None
            cond = head[len("Goal cleared:"):].strip()
            if g:
                g.end(self.cost_total)
                self.last_goal, self.goal = g, None
            self.goal_line(f"🎯 Goal dibatalkan: {self.goal_cond(cond)}", "cyan")
            return True
        if head.startswith("No goal set"):
            self.goal_cmd = self.goal_why = None
            stale = ""
            if g and (cmd == "clear" or why is None):  # Claude Code bilang tidak ada goal -> status lokal yang tersisa dibuang
                g.end(self.cost_total)
                self.last_goal, self.goal = g, None
                stale = " (goal yang masih tercatat di sini ternyata sudah tidak aktif di Claude Code)"
            if cmd == "clear":
                self.goal_line("Tidak ada goal aktif." + stale, "dim")
            elif why is None:  # diketik user: /goal
                lg = self.last_goal
                last = (f" Goal terakhir: {self.goal_cond(lg.condition)} · berakhir {ago(lg.ended_at)} · "
                        f"{lg.stats(self.cost_total)}." if lg else "")
                console.print(Text(f"Belum ada goal aktif.{stale}{last} Pakai: /goal <kondisi>", style="dim"))
            elif why in ("after_turn", "print"):
                if g:
                    self.goal_finish(inferred=False)
            elif why in ("after_error", "auto_error"):
                if g:
                    g.end(self.cost_total)
                    self.last_goal, self.goal = g, None
                    self.goal_failed = True
                    self.goal_line(f"✗ Goal dihapus otomatis oleh Claude Code setelah error ({self.goal_err or 'error'}): "
                                   f"{self.goal_cond(g.condition)} · jalankan /goal lagi untuk melanjutkan", "red")
            elif why == "recovered":
                if g:
                    self.goal = None
                    self.goal_line(f"🎯 Goal hilang setelah sambung ulang: {self.goal_cond(g.condition)} "
                                   "· jalankan /goal lagi kalau masih perlu", "yellow")
            # why == "startup": tidak ada goal yang dipulihkan -> diam
            return True
        return False  # teks lain (mis. jawaban giliran otomatis yang masih jalan): tampilkan biasa, tetap tunggu jawaban /goal

    def goal_finish(self, inferred: bool) -> None:
        """Goal sudah tidak aktif lagi di Claude Code setelah giliran berjalan normal: tercapai atau dinilai mustahil."""
        g = self.goal
        if g is None:
            return
        g.end(self.cost_total)
        self.last_goal, self.goal = g, None
        self.goal_line(f"🎯 Goal berakhir: {self.goal_cond(g.condition)} · {g.stats(self.cost_total)}", "bold cyan")
        console.print(Text("   pemeriksa menilai kondisinya terpenuhi — atau mustahil dicapai; lihat jawaban terakhir Claude di atas."
                           + (" (disimpulkan: giliran otomatis berakhir tanpa penolakan pemeriksa — ketik /goal untuk memastikan)"
                              if inferred else ""), style="dim"))

    def on_stop_feedback(self, text: str) -> None:
        """'Stop hook feedback:\\n[<kondisi>]: <alasan>' = pemeriksa goal menolak; Claude lanjut di giliran yang sama."""
        body = text[len("Stop hook feedback:"):].strip()
        self.goal_note = ""
        g = self.goal
        flat = oneline(body)
        reason = None
        if g:  # cocokkan dulu dengan kondisi yang diketahui (kondisi bisa mengandung "]:" / spasi berubah)
            prefix = "[" + oneline(g.condition) + "]:"
            if flat.startswith(prefix):
                reason = flat[len(prefix):].strip()
        if reason is None:
            m = re.match(r"\[(.*?)\]:\s*(.*)", body, re.S)  # bentuk berkurung: pemeriksa /goal (atau Stop hook command user)
            bracket, rest = (m.group(1).strip(), m.group(2).strip()) if m else (None, "")
            if bracket is not None and g and same_goal(g.condition, bracket):
                reason = rest  # kondisi panjang dipotong Claude Code jadi 500 karakter + "…"
            elif bracket is not None and g is None and self.last_goal and same_goal(self.last_goal.condition, bracket):
                g = self.goal = self.last_goal  # tadi dianggap selesai -> ternyata masih dinilai: hidupkan lagi
                self.last_goal = None
                g.ended_at = g.ended_mono = g.cost_at_end = 0.0
                reason = rest
                self.goal_line(f"🎯 Goal masih aktif di Claude Code: {self.goal_cond(g.condition)}", "cyan")
            else:  # tanpa kurung, atau kurung yang bukan goal kita (mis. "[npm run lint]: ..." dari Stop hook user)
                self.goal_line(f"⚑ Umpan balik Stop hook: {clip(flat, 300)}", "yellow")
                if bracket is not None:
                    self.goal_dirty = True  # bisa jadi goal yang tidak tercatat di sini -> cek ke Claude Code setelah giliran
                return
        g.checks += 1
        self.turn_checks += 1
        g.last_reason = reason or ""
        g.paused, g.pause_cause = False, ""
        self.goal_line(f"🎯 Cek goal #{g.checks} · belum terpenuhi · {clip(oneline(reason or '(tanpa alasan)'), 200)}", "cyan")

    def on_notification(self, data: dict[str, Any]) -> None:
        """Pemberitahuan dari Claude Code (mis. batas Stop hook / goal)."""
        text = str(data.get("text") or data.get("content") or "").strip()
        if data.get("key") == "stop-hook-block-cap":
            m = re.search(r"(\d+) consecutive", text)
            n = f"{m.group(1)}x" if m else "berkali-kali"
            g = self.goal
            self.turn_capped = True
            if g:
                g.paused, g.pause_cause = True, "cap"
                self.goal_note = ""
                self.goal_line(f"⏸ Goal dijeda: {n} berturut-turut Claude dinilai belum memenuhi goal tanpa memakai tool. "
                               "Biasanya kondisinya tidak bisa dibuktikan dari percakapan atau butuh input darimu. "
                               "Kirim pesan untuk melanjutkan, /goal clear untuk membatalkan "
                               "(batas: CLAUDE_CODE_STOP_HOOK_BLOCK_CAP).", "yellow")
            else:
                self.goal_line(f"⚠ {text}", "yellow")
            return
        if text:
            self.goal_line(text, "yellow" if data.get("color") == "warning" else "dim")

    async def refresh_context(self, client: ClaudeSDKClient, warn: bool = True) -> None:
        try:
            usage = await asyncio.wait_for(client.get_context_usage(), 5)
            self.ctx_pct = float(usage.get("percentage", 0))
        except Exception:
            return
        if warn and self.ctx_pct >= 80:
            await self.say(f"[yellow]⚠ Konteks sudah {self.ctx_pct:.0f}% terpakai. Ketik /compact untuk meringkas.[/]")

    # ---------- izin tool ----------
    @staticmethod
    def describe_suggestions(suggestions: list[PermissionUpdate]) -> tuple[str, str]:
        """Ubah saran izin dari Claude Code jadi teks: (aturan, tempat disimpan)."""
        where_map = {
            "localSettings": ".claude/settings.local.json",
            "projectSettings": ".claude/settings.json",
            "userSettings": "~/.claude/settings.json",
            "session": "sesi ini",
        }
        rules: list[str] = []
        where: set[str] = set()
        for s in suggestions or []:
            if s.type in ("addRules", "replaceRules") and s.rules and s.behavior in (None, "allow"):
                rules += [r.tool_name + (f"({r.rule_content})" if r.rule_content else "") for r in s.rules]
            elif s.type == "setMode" and s.mode:
                rules.append(f"mode {s.mode}")
            elif s.type == "addDirectories" and s.directories:
                rules.append("folder " + ", ".join(s.directories))
            else:
                continue
            if s.destination:
                where.add(where_map.get(s.destination, s.destination))
        return ", ".join(rules), ", ".join(sorted(where))

    async def can_use_tool(
        self, tool: str, inp: dict[str, Any], ctx: ToolPermissionContext
    ) -> PermissionResultAllow | PermissionResultDeny:
        if tool in self.session_allow:
            return PermissionResultAllow()

        if tool == "ExitPlanMode":
            inp = {**inp, "plan": await self.plan_text(inp)}

        if not is_terminal(sys.stdin):  # stdin berupa pipe/file: jangan memakan isinya sebagai jawaban
            if tool == "AskUserQuestion":
                return self.no_answer()
            return self.cancelled("Persetujuan rencana" if tool == "ExitPlanMode" else f"Izin {tool}")

        def question() -> Any:
            self.bell()
            if tool == "ExitPlanMode":
                return self.ask_plan(inp)
            if tool == "AskUserQuestion":
                return self.ask_questions(inp)
            return self.ask_tool(tool, inp, ctx)

        if self.prompt.active():  # diminta agent background / giliran otomatis saat user sedang di prompt
            return await self.prompt.run_above(question)
        self.spin_stop()
        self.keys.pause()
        # Selama giliran berjalan, Ctrl+C ditangani asyncio (tidak memutus input()). Saat bertanya izin,
        # Ctrl+C harus langsung membatalkan pertanyaan -> pasang handler bawaan sementara.
        try:
            old_sigint = signal.signal(signal.SIGINT, signal.default_int_handler)
        except ValueError:
            old_sigint = None
        try:
            return question()
        finally:
            if old_sigint is not None:
                with contextlib.suppress(ValueError):
                    signal.signal(signal.SIGINT, old_sigint)
            self.keys.resume()
            self.spin_start(self.current_tool)

    async def plan_text(self, inp: dict[str, Any]) -> str:
        """Isi rencana untuk persetujuan ExitPlanMode. Claude Code versi baru menulis rencananya ke file rencana
        (~/.claude/plans/…) lalu memanggil ExitPlanMode tanpa argumen; isinya diminta lewat control request
        "get_plan" (belum ada method-nya di SDK), dengan cadangan membaca file rencana yang terakhir ditulis."""
        plan = str(inp.get("plan") or "").strip()
        if plan:
            return plan
        query = getattr(self.client, "_query", None)
        if query is not None and hasattr(query, "_send_control_request"):
            with contextlib.suppress(Exception):
                r = await asyncio.wait_for(query._send_control_request({"subtype": "get_plan"}), 5)
                if isinstance(r, dict) and r.get("exists") and str(r.get("content") or "").strip():
                    return str(r["content"]).strip()
        if self.plan_file:
            with contextlib.suppress(OSError):
                return Path(self.plan_file).read_text(encoding="utf-8", errors="replace").strip()
        return ""

    def cancelled(self, what: str) -> PermissionResultDeny:
        """Ctrl+C / Ctrl+D di pertanyaan izin = tolak (saat giliran kita: sekalian hentikan Claude)."""
        if not is_terminal(sys.stdin):  # mis. CI / cron: tidak ada yang bisa menjawab pertanyaan izin
            self.perm_unanswerable = True
            console.print(f"[yellow]✗ {what} ditolak: tidak ada terminal untuk menjawab.[/] "
                          "[dim]Siapkan aturan izin di .claude/settings.json, atau pakai --yolo di sandbox.[/]")
            why = "Tidak ada user yang bisa menyetujui permintaan ini (berjalan tanpa terminal)."
        else:
            console.print(f"[yellow]✗ {what} dibatalkan (Ctrl+C)[/]")
            why = "User membatalkan permintaan ini (Ctrl+C)."
        if self.fg_active:
            self.interrupted = True
        return PermissionResultDeny(message=why, interrupt=self.fg_active)

    def permission_view(self, tool: str, inp: dict[str, Any], ctx: ToolPermissionContext) -> tuple[str, Any, list[Any], str, str]:
        """Isi pertanyaan izin: (judul, isi panel, saran izin dari Claude Code, aturan, tempat disimpan)."""
        summary, detail = self.describe_tool(tool, inp, full=True)
        head = Text.assemble((tool, "bold"))
        if summary:
            head.append(f"({summary})")
        body: list[Any] = [head] + ([detail] if detail is not None else [])
        if getattr(ctx, "decision_reason", None):
            body.append(Text(f"Alasan: {ctx.decision_reason}", style="dim"))
        if getattr(ctx, "blocked_path", None):
            body.append(Text(f"Di luar folder yang diizinkan: {ctx.blocked_path}", style="dim"))
        title = getattr(ctx, "title", None) or "Claude minta izin"
        agent = self.tasks.get(getattr(ctx, "agent_id", None) or "")
        if agent:  # permintaan dari sub-agent: sebutkan agent yang mana
            where = " (background)" if agent.background else ""
            title = f"Agent #{agent.num} “{clip(oneline(agent.desc), 40)}”{where} · {title}"
        suggestions = getattr(ctx, "suggestions", None) or []
        rules, where = self.describe_suggestions(suggestions)
        return title, Group(*body), suggestions, rules, where

    def ask_tool(self, tool: str, inp: dict[str, Any], ctx: ToolPermissionContext) -> Any:
        title, body, suggestions, rules, where = self.permission_view(tool, inp, ctx)
        console.print(Panel(body, title=f"🔐 {rich_escape(title)}", title_align="left", border_style="yellow"))
        lines = ["[bold]1[/] Ya"]
        if rules:
            lines.append(f"[bold]2[/] Ya, dan jangan tanya lagi untuk [bold]{rich_escape(rules)}[/]"
                         + (f" [dim](disimpan di {rich_escape(where)})[/]" if where else ""))
        else:
            lines.append(f"[bold]2[/] Ya, dan jangan tanya lagi untuk [bold]{rich_escape(tool)}[/] "
                         "[dim](sampai script ditutup)[/]")
        lines.append("[bold]3[/] Tidak, dan beri tahu Claude harus bagaimana")
        ans = choose_menu(lines, "[yellow]Pilih[/] [dim]\\[1/2/3, Enter=1][/] › ").strip().lower()
        if ans == CANCEL:
            return self.cancelled(f"Izin {tool}")
        why = ""
        if ans not in ("", "1", "y", "ya", "yes", "2", "a", "always", "selalu"):
            why = ask("[dim]Kasih tahu Claude harus gimana (opsional, Enter untuk lewati):[/] ")
            ans, why = "no", ("" if why == CANCEL else why)
        return self.permission_answer(tool, ans, suggestions, rules, why)

    def permission_answer(self, tool: str, ans: str, suggestions: list[Any], rules: str, why: str = "") -> Any:
        """Jawaban izin -> hasil untuk Claude Code. ans: "1"/"yes" = ya, "2"/"always" = jangan tanya lagi, lainnya = tidak."""
        if ans in ("", "1", "y", "ya", "yes"):
            return PermissionResultAllow()
        if ans in ("2", "a", "always", "selalu"):
            if rules:
                console.print(f"[dim]✓ Aturan ditambahkan: {rich_escape(rules)}[/]")
                for s in suggestions:  # saran bisa ikut mengganti mode (mis. acceptEdits) -> sinkronkan footer
                    if s.type == "setMode" and s.mode:
                        self.args.mode = s.mode
                return PermissionResultAllow(updated_permissions=suggestions)
            self.session_allow.add(tool)
            console.print(f"[dim]✓ {rich_escape(tool)} diizinkan tanpa tanya sampai keluar dari script.[/]")
            return PermissionResultAllow()
        return PermissionResultDeny(message=why or f"User menolak penggunaan {tool}. Tanyakan alternatifnya.")

    # ---------- AskUserQuestion: Claude bertanya, user memilih ----------
    @staticmethod
    def questions_of(inp: dict[str, Any]) -> list[dict[str, Any]]:
        """Pertanyaan AskUserQuestion yang rapi: [{question, header, multi, options: [{label, description}]}]."""
        out = []
        for q in inp.get("questions") or []:
            if not isinstance(q, dict) or not str(q.get("question") or "").strip():
                continue
            opts = [{"label": str(o.get("label") or "").strip(), "description": str(o.get("description") or "").strip()}
                    for o in q.get("options") or [] if isinstance(o, dict) and str(o.get("label") or "").strip()]
            out.append({"question": str(q["question"]).strip(), "header": str(q.get("header") or "").strip(),
                        "multi": bool(q.get("multiSelect")), "options": opts})
        return out

    @staticmethod
    def parse_choice(ans: str, n: int, multi: bool) -> list[int] | None:
        """'2' / '1,3' / '1 3' -> nomor pilihan (1-based, n+1 = Lainnya); None kalau bukan daftar nomor yang sah."""
        if not re.fullmatch(r"\d+(?:\s*[, ]\s*\d+)*", ans):
            return None
        picks = list(dict.fromkeys(int(x) for x in re.findall(r"\d+", ans)))
        if not all(1 <= k <= n + 1 for k in picks) or (not multi and len(picks) > 1):
            return None
        return picks

    def questions_result(self, inp: dict[str, Any], answers: dict[str, str]) -> Any:
        """Jawaban -> hasil untuk Claude Code: input asli + "answers" {teks pertanyaan: label (dipisah koma)}."""
        return PermissionResultAllow(updated_input={**inp, "answers": answers})

    def no_answer(self) -> Any:
        console.print("[yellow]? Claude bertanya, tapi tidak ada terminal untuk menjawab: Claude diminta "
                      "memutuskan sendiri.[/]")
        return PermissionResultDeny(message=NO_ANSWER_MSG)

    def ask_questions(self, inp: dict[str, Any]) -> Any:
        qs = self.questions_of(inp)
        answers: dict[str, str] = {}
        for i, q in enumerate(qs, 1):
            opts, n = q["options"], len(q["options"])
            choices: list[Any] = []
            for k, o in enumerate(opts, 1):
                line = Text.assemble((f"{k}. ", "bold"), (o["label"], "bold"))
                if o["description"]:
                    line.append(f"  {o['description']}", style="dim")
                choices.append(line)
            choices.append(Text.assemble((f"{n + 1}. ", "bold"), ("Lainnya", "bold"), ("  ketik jawabanmu sendiri", "dim")))
            title = "❓ Claude bertanya" + (f" ({i}/{len(qs)})" if len(qs) > 1 else "") + \
                    (f" · {rich_escape(q['header'])}" if q["header"] else "")
            console.print(Panel(Text(q["question"], style="bold"), title=title, title_align="left", border_style="cyan"))
            hint = (f"1-{n + 1}, boleh beberapa mis. 1,3" if q["multi"] else f"1-{n + 1}, Enter=1") + \
                   ", atau langsung ketik jawabanmu"
            while True:
                ans = choose_menu(choices, f"[cyan]Jawab[/] [dim]\\[{hint}][/] › ", multi=q["multi"])
                if ans == CANCEL:
                    return self.cancelled("Pertanyaan Claude")
                picks = [1] if not ans and n else self.parse_choice(ans, n, q["multi"])
                if picks is None and re.fullmatch(r"[\d,\s]+", ans):
                    console.print(f"[yellow]Pilih nomor 1-{n + 1}" + ("" if q["multi"] else " (satu saja)") + ".[/]")
                    continue
                if picks is None:  # teks bebas = jawaban sendiri
                    answer = ans
                else:
                    labels = [opts[k - 1]["label"] for k in picks if k <= n]
                    if n + 1 in picks:
                        own = ask("[dim]Jawabanmu:[/] ", raw=True)
                        if own == CANCEL:
                            return self.cancelled("Pertanyaan Claude")
                        if own:
                            labels.append(own)
                    answer = ", ".join(labels)
                if answer:
                    break
                console.print("[yellow]Jawabannya kosong. Pilih nomor atau ketik jawabanmu.[/]")
            answers[q["question"]] = answer
            console.print(f"[dim]  → {rich_escape(answer)}[/]")
        return self.questions_result(inp, answers)

    def ask_plan(self, inp: dict[str, Any]) -> Any:
        console.print(Panel(Markdown(inp.get("plan") or "(rencana kosong)"), title="📋 Rencana dari Claude",
                            title_align="left", border_style="cyan"))
        ans = choose_menu(["[bold]1[/] Ya, mulai dan auto-terima edit", "[bold]2[/] Ya, tapi tanya dulu setiap edit",
                           "[bold]3[/] Tidak, lanjut merencanakan"],
                          "[yellow]Setujui rencana?[/] [dim]\\[1/2/3, Enter=1][/] › ").strip().lower()
        if ans == CANCEL:
            return self.cancelled("Persetujuan rencana")
        if ans in ("", "1", "y", "ya", "yes", "2"):
            return self.plan_answer(ans)
        why = ask("[dim]Apa yang perlu diubah dari rencananya?[/] ")
        return self.plan_answer("no", "" if why == CANCEL else why)

    def plan_answer(self, ans: str, why: str = "") -> Any:
        """Jawaban persetujuan rencana: "1" = mulai + auto-terima edit, "2" = mulai + tanya tiap edit, lainnya = tidak."""
        if ans in ("", "1", "y", "ya", "yes", "2"):
            mode = "default" if ans == "2" else "acceptEdits"
            self.args.mode = mode
            if self.client:  # cadangan kalau CLI tidak memproses updated_permissions
                client = self.client
                asyncio.get_running_loop().call_soon(
                    lambda: asyncio.ensure_future(client.set_permission_mode(mode))
                )
            return PermissionResultAllow(
                updated_permissions=[PermissionUpdate(type="setMode", mode=mode, destination="session")]
            )
        return PermissionResultDeny(message=why or "User belum setuju dengan rencana ini. Tanyakan apa yang perlu diubah.")

    # ---------- fitur input ala Claude Code ----------
    def run_shell(self, cmd: str) -> None:
        """'!command': jalankan langsung di folder repo, output-nya dikirim ke Claude di pesan berikutnya."""
        if not cmd:
            return
        console.print(Text.assemble(("! ", "bold magenta"), (cmd, "bold")))
        own_group: dict[str, Any] = {}
        if getattr(self, "gui", False):  # GUI: command jalan di grup proses sendiri supaya tombol Stop bisa mematikannya
            own_group = ({"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)} if WINDOWS
                         else {"start_new_session": True})
        proc = None
        try:
            proc = subprocess.Popen(shell_command(cmd), cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, **own_group)
            self.shell_proc, self.shell_stopped = proc, False
            out, err = proc.communicate(timeout=600)
            code = proc.returncode
            if self.shell_stopped:
                err = (err + "\n" if err else "") + "dihentikan user"
        except KeyboardInterrupt:
            if proc is not None:
                kill_tree(proc)
            console.print("[yellow]  ⎿ dibatalkan[/]")
            return
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            out, err, code = "", "timeout setelah 600 detik", -1
        except (OSError, ValueError) as e:
            console.print(f"[red]  ⎿ Command tidak bisa dijalankan: {rich_escape(str(e))}[/]")
            return
        finally:
            self.shell_proc = None
        combined = (out + ("\n" if out and err else "") + err).rstrip("\n")
        lines = combined.splitlines() or ["(tidak ada output)"]
        shown = "\n    ".join(clip(x, 200) for x in lines[:30])
        if len(lines) > 30:
            shown += f"\n    … +{len(lines) - 30} baris"
        console.print(Text(f"  ⎿ {shown}", style="red" if code else "dim"))
        if code:
            console.print(f"[dim]  exit code {code}[/]")
        if len(combined) > MAX_SHELL_CONTEXT:
            combined = "…(dipotong)…\n" + combined[-MAX_SHELL_CONTEXT:]
        self.pending_context.append(
            f"<bash-input>{cmd}</bash-input>\n<bash-output exit_code=\"{code}\">\n{combined}\n</bash-output>"
        )
        console.print("[dim]  (output akan ikut dikirim ke Claude bersama pesan berikutnya)[/]")

    def add_memory(self, note: str) -> None:
        """'# catatan': tambahkan ke CLAUDE.md di repo, seperti shortcut # di Claude Code."""
        path = self.repo / "CLAUDE.md"
        try:
            existing = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
            with path.open("a", encoding="utf-8") as f:
                if not existing:
                    f.write("# CLAUDE.md\n\n")
                elif not existing.endswith("\n"):
                    f.write("\n")
                f.write(f"- {note}\n")
        except (OSError, ValueError) as e:
            console.print(f"[red]✗ Gagal menulis CLAUDE.md: {rich_escape(str(e))}[/]")
            return
        console.print("[green]✓ Disimpan ke memori proyek[/] [dim](CLAUDE.md)[/]")
        self.pending_context.append(f"(User menambahkan catatan ke CLAUDE.md, ikuti mulai sekarang: {note})")

    # ---------- lampiran: gambar ditempel (Ctrl+V) atau file diseret ke terminal ----------
    ATT_TOKEN_RE = re.compile(r"\[(?:Gambar|Lampiran) #(\d+)\]")

    def add_attachment(self, path: Path) -> str:
        """Daftarkan file lampiran; mengembalikan token yang ditaruh di ketikan user, mis. "[Gambar #1]"."""
        self.att_seq += 1
        self.attachments[self.att_seq] = path
        return f"[{'Gambar' if path.suffix.lower() in IMAGE_TYPES else 'Lampiran'} #{self.att_seq}]"

    def paste_image(self) -> str | None:
        """Gambar di clipboard -> token lampiran (None kalau clipboard tidak berisi gambar)."""
        path = clipboard_image()
        if path is None:
            return None
        tok = self.add_attachment(path)
        self.note(f"[dim]📎 {tok} ditempel dari clipboard ({fmt_size(path.stat().st_size)}) · hapus teksnya dari pesan "
                  "untuk membatalkan[/]")
        return tok

    def paste_big_text(self, data: str) -> str | None:
        """Tempelan teks raksasa (log, dump) -> lampiran .txt, supaya kolom ketik dan riwayat input tetap ringan
        (T3 Code melakukan hal yang sama mulai 32 KB). None kalau tempelannya biasa saja."""
        if len(data.encode("utf-8", "replace")) < BIG_PASTE_BYTES:
            return None
        try:
            path = upload_folder() / f"tempelan-{self.att_seq + 1}.txt"
            path.write_text(data, encoding="utf-8", errors="replace")
        except OSError:
            return None
        tok = self.add_attachment(path)
        self.note(f"[dim]📎 {tok}: teks panjang ({fmt_size(len(data.encode('utf-8', 'replace')))}, "
                  f"{data.count(chr(10)) + 1} baris) dilampirkan sebagai file · hapus teksnya dari pesan untuk membatalkan[/]")
        return tok + " "

    def paste_paths(self, data: str) -> str | None:
        """Tempelan yang isinya hanya path file gambar/PDF (file diseret ke terminal, atau path disalin) -> token
        lampiran. None kalau bukan itu: tempelannya diperlakukan sebagai teks biasa."""
        text = data.strip()
        if not text or "\n" in text or len(text) > 4000:
            return None
        try:
            parts = shlex.split(text, posix=not WINDOWS)
        except ValueError:
            return None
        files = []
        for part in parts:
            part = part.strip("\"'")
            if part.startswith("file://"):
                part = urllib.parse.unquote(urllib.parse.urlsplit(part).path)
            f = Path(part).expanduser()
            try:
                if not (f.is_absolute() and f.suffix.lower() in ATTACH_EXTS and f.is_file()):
                    return None
            except OSError:
                return None
            files.append(f)
        toks = []
        for f in files:
            stored = store_attachment(f)
            if stored is None:
                self.note(f"[yellow]📎 {rich_escape(f.name)} tidak bisa dilampirkan (maks "
                          f"{UPLOAD_MAX // 1024 // 1024} MB).[/]")
                return None
            toks.append(self.add_attachment(stored))
        if not toks:
            return None
        self.note(f"[dim]📎 {' '.join(toks)}: {rich_escape(', '.join(f.name for f in files))} dilampirkan · hapus "
                  "teksnya dari pesan untuk membatalkan[/]")
        return " ".join(toks) + " "

    def expand_attachments(self, prompt: str, extra: list[Path] | None = None) -> str:
        """Token "[Gambar #N]" yang masih ada di pesan -> daftar lampiran untuk Claude (format yang sama dengan GUI)."""
        used: list[Path] = []
        for m in self.ATT_TOKEN_RE.finditer(prompt):
            f = self.attachments.pop(int(m.group(1)), None)
            if f is not None and f not in used:
                used.append(f)
        used += [f for f in extra or [] if f not in used]
        if not used:
            return prompt
        for f in used:
            console.print(f"[dim]  ⎿ Melampirkan {rich_escape(f.name)}[/]")
        return (prompt + "\n\n" + ATT_HEAD + "\n"
                + "\n".join(f"- {f}" + (" (gambar)" if f.suffix.lower() in IMAGE_TYPES else "") for f in used))

    MENTION_RE = re.compile(r"(?<![\w`])@((?:\\ |[^\s`'\"])+)")  # "\ " (spasi ber-escape) dicoba dulu

    def expand_mentions(self, prompt: str) -> str:
        """'@path' -> isi file (atau daftar isi folder) dilampirkan ke pesan; gambar/PDF jadi lampiran untuk Read."""
        blocks = []
        seen = set()
        self.mention_files: list[Path] = []
        for m in self.MENTION_RE.finditer(prompt):
            raw = m.group(1).rstrip(".,;:!?)").replace("\\ ", " ")
            if raw in seen:
                continue
            seen.add(raw)
            p = self.abs_path(raw)
            try:
                if p.is_file():
                    if p.suffix.lower() in ATTACH_EXTS:  # gambar / PDF: Claude membacanya sendiri dengan tool Read
                        self.mention_files.append(p)
                        continue
                    with p.open("rb") as fh:  # file berukuran GB tidak dimuat seluruhnya ke memori
                        data = fh.read(MAX_MENTION_BYTES + 1)
                    if b"\0" in data[:8000]:
                        console.print(f"[dim]  ⎿ @{raw}: file biner, cuma path-nya yang disebut[/]")
                        continue
                    text = data[:MAX_MENTION_BYTES].decode("utf-8", "replace")
                    cut = "\n…(dipotong)…" if len(data) > MAX_MENTION_BYTES else ""
                    blocks.append(f'<file path="{raw}">\n{text}{cut}\n</file>')
                    console.print(f"[dim]  ⎿ Melampirkan @{raw} ({len(text.splitlines())} baris)[/]")
                elif p.is_dir():
                    names = sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir()
                                   if x.name not in (".git", "node_modules", "__pycache__"))
                    blocks.append(f'<directory path="{raw}">\n' + "\n".join(names[:300]) + "\n</directory>")
                    console.print(f"[dim]  ⎿ Melampirkan isi folder @{raw} ({len(names)} item)[/]")
            except OSError:
                continue
        if not blocks:
            return prompt
        return (prompt + "\n\nFile/folder yang disebut user dengan @ (sudah dilampirkan, tidak perlu dibaca ulang):\n"
                + "\n".join(blocks))


# ---------- daftar & riwayat sesi lama ----------
def session_infos(repo: Path, limit: int = 40) -> list[Any]:
    """Percakapan di folder ini (terbaru dulu), tanpa mencetak apa pun: [] kalau SDK terlalu lama atau gagal dibaca."""
    if list_sessions is None:
        return []
    try:
        return list(list_sessions(directory=str(repo), limit=limit))
    except Exception:
        return []


def session_title(s: Any) -> str:
    return oneline(s.custom_title or s.summary or s.first_prompt or "(tanpa judul)")


def session_list(repo: Path, exclude: str | None = None) -> list[tuple[str, str]]:
    """Percakapan lama di folder ini: [(session id, keterangan satu baris)], terbaru dulu."""
    if list_sessions is None:
        console.print("[red]SDK terlalu lama untuk /resume. Jalankan: pip install -U claude-agent-sdk[/]")
        return []
    try:
        sessions = [s for s in list_sessions(directory=str(repo), limit=20) if s.session_id != exclude]
    except Exception as e:
        console.print(f"[red]Gagal membaca daftar sesi: {e}[/]")
        return []
    if not sessions:
        console.print("[dim]Belum ada percakapan lama di folder ini.[/]")
    out = []
    for s in sessions:
        branch = f"  ⎇ {s.git_branch}" if s.git_branch else ""
        out.append((s.session_id, f"{ago(s.last_modified)} · {clip(session_title(s), 70)}{branch}"))
    return out


def pick_session(repo: Path, exclude: str | None = None) -> str | None:
    sessions = session_list(repo, exclude)
    if not sessions:
        return None
    console.print("[bold]Percakapan lama di folder ini:[/]")
    for i, (_, label) in enumerate(sessions, 1):
        when, _, rest = label.partition(" · ")
        console.print(f"  [bold]{i:>2}[/] [dim]{when:>14}[/]  {rich_escape(rest)}")
    ans = ask("Pilih nomor [dim](Enter untuk batal)[/] › ")
    if ans.isdigit() and 1 <= int(ans) <= len(sessions):
        return sessions[int(ans) - 1][0]
    return None


# Pesan ber-role "user" yang bukan ketikan user: obrolan internal Claude Code (/goal, hook, perintah lokal) dan
# pembungkus seperti <command-name>, <system-reminder>, <local-command-stdout>, <task-notification>, <bash-input>.
# Tag HTML/JSX yang diketik user sendiri (<Button>, <div>) tidak punya tanda hubung di namanya, jadi tetap tampil.
INTERNAL_PREFIXES = ("Stop hook feedback:", "A session-scoped Stop hook is now active", "Goal check-in:", "Caveat:")
INTERNAL_TAG_RE = re.compile(r"<[a-z]+[-_][a-z0-9_-]*[ >]")
COMPACT_PREFIX = "This session is being continued from a previous conversation"


def internal_user_text(text: str) -> bool:
    t = text.lstrip()
    return t.startswith(INTERNAL_PREFIXES) or bool(INTERNAL_TAG_RE.match(t))


def visible_user_text(text: str) -> str:
    """Pesan user seperti yang diketiknya: tanpa isi file @mention dan konteks tambahan yang disisipkan compose()
    (daftar lampiran tetap ada; GUI menampilkannya sebagai gambar/label)."""
    text = text.split("\n\nKonteks tambahan dari user:\n", 1)[0]
    i = text.find("\n\nFile/folder yang disebut user dengan @")
    if i >= 0:
        j = text.find("\n\n" + ATT_HEAD, i)
        text = text[:i] + (text[j:] if j >= 0 else "")
    return text.strip()


def conversation_markdown(ui: UI, session_id: str) -> str:
    """Percakapan (dari file sesi Claude Code) sebagai Markdown: pesan user, jawaban Claude, dan tool yang dipakai."""
    msgs = get_session_messages(session_id, directory=str(ui.repo)) if get_session_messages else []
    title = next((session_title(x) for x in session_infos(ui.repo) if x.session_id == session_id), "") or ui.repo.name
    out = [f"# {title}", "",
           f"*Diekspor dari claude-code-mini · {datetime.now():%Y-%m-%d %H:%M} · folder `{ui.repo}` · "
           f"model {ui.args.model} · session `{session_id}`*", ""]
    names: dict[str, str] = {}
    last = ""
    for m in msgs:
        if m.parent_tool_use_id or m.type not in ("user", "assistant"):
            continue
        content = m.message.get("content") if isinstance(m.message, dict) else None
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else (content or [])
        for b in blocks:
            if not isinstance(b, dict):
                continue
            kind = b.get("type")
            if kind == "text" and (b.get("text") or "").strip():
                text = b["text"].strip()
                if m.type == "user" and internal_user_text(text):
                    continue
                if m.type == "user" and text.startswith(COMPACT_PREFIX):
                    # Percakapan pernah dipadatkan (/compact atau otomatis): file sesi hanya memuat ringkasannya,
                    # pesan-pesan sebelum itu tidak bisa diekspor.
                    out += ["## 🗜 Ringkasan percakapan sebelumnya", "",
                            "*Percakapan ini pernah dipadatkan (compact); pesan-pesan sebelum titik ini tidak tersimpan "
                            "utuh, yang ada hanya ringkasan berikut.*", "", text, ""]
                    last = ""
                    continue
                if m.type == "user":
                    text = visible_user_text(text)
                who = "## 🧑 Kamu" if m.type == "user" else "## ✻ Claude"
                if who != last:
                    out += [who, ""]
                    last = who
                out += [text, ""]
            elif kind == "tool_use" and m.type == "assistant":
                name, inp = b.get("name") or "", b.get("input") or {}
                names[b.get("id", "")] = name
                summary, _ = ui.describe_tool(name, inp)
                label = TOOL_LABEL.get(name, name)
                if last != "## ✻ Claude":
                    out += ["## ✻ Claude", ""]
                    last = "## ✻ Claude"
                out += [f"- 🔧 **{label}**" + (f" `{oneline(summary)}`" if summary else ""), ""]
            elif kind == "tool_result" and m.type == "user":
                tid = b.get("tool_use_id", "")
                name = names.get(tid, "")
                if name == "AskUserQuestion" and not b.get("is_error"):
                    val = b.get("content")
                    val = " ".join(x.get("text", "") for x in val if isinstance(x, dict)) if isinstance(val, list) else str(val or "")
                    pairs = re.findall(r'"([^"]+)"="([^"]*)"', val)  # 'User answered: "Q"="A", …' dari Claude Code
                    out += ([f"  - {q} → **{ans}**" for q, ans in pairs] if pairs else [f"  - Jawaban: {oneline(val)}"])
                    out.append("")
                elif b.get("is_error"):
                    val = b.get("content")
                    val = " ".join(x.get("text", "") for x in val if isinstance(x, dict)) if isinstance(val, list) else str(val or "")
                    out += [f"  - ✗ {clip(oneline(val), 300)}", ""]
    return "\n".join(out).rstrip() + "\n"


def export_conversation(ui: UI, arg: str) -> Path | None:
    """/export [file]: tulis percakapan ini ke file Markdown (bawaan: di folder proyek)."""
    if not ui.session_id:
        console.print("[yellow]Belum ada percakapan untuk diekspor.[/]")
        return None
    default = f"percakapan-{datetime.now():%Y%m%d-%H%M%S}.md"
    name = arg.strip().strip('"').strip("'")
    try:
        text = conversation_markdown(ui, ui.session_id)
        if "\n## " not in text:  # hanya kepala file: belum ada pesan yang bisa diekspor
            console.print("[yellow]Belum ada pesan di percakapan ini untuk diekspor.[/]")
            return None
        path = ui.abs_path(name) if name else ui.repo / default
        if name.endswith(("/", "\\")) or path.is_dir():  # tujuan berupa folder: nama file bawaan di dalamnya
            path = path / default
        elif path.suffix.lower() not in (".md", ".markdown", ".txt"):
            path = path.with_name(path.name + ".md")
        stem, n = path.stem, 1
        while path.exists():  # jangan menimpa file yang sudah ada (mis. /export README.md)
            n += 1
            path = path.with_name(f"{stem}-{n}{path.suffix}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except Exception as e:
        console.print(f"[red]✗ Gagal mengekspor: {rich_escape(str(e) or type(e).__name__)}[/]")
        return None
    shown = os.path.relpath(path, ui.repo) if path.is_relative_to(ui.repo) else str(path)
    console.print(f"[green]✓ Percakapan disimpan ke {rich_escape(shown)}[/] [dim]({len(text.splitlines())} baris)[/]")
    return path


def show_history(session_id: str, repo: Path, n: int = 6) -> None:
    if get_session_messages is None:
        return
    try:
        msgs = get_session_messages(session_id, directory=str(repo))
    except Exception:
        return
    rows = []
    for m in msgs:
        if m.parent_tool_use_id or m.type not in ("user", "assistant"):
            continue
        content = m.message.get("content") if isinstance(m.message, dict) else None
        if isinstance(content, list):
            content = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
        if isinstance(content, str) and content.strip() and not internal_user_text(content):  # obrolan /goal dilewati
            shown = visible_user_text(content) if m.type == "user" else content
            if shown and not shown.startswith(COMPACT_PREFIX):
                rows.append((m.type, oneline(shown)))
    if not rows:
        return
    console.print("[dim]─── percakapan sebelumnya ───[/]")
    for typ, text in rows[-n:]:
        if typ == "user":
            console.print(Text("› " + clip(text, 200), style="bold dim"))
        else:
            console.print(Text("  " + clip(text, 300), style="dim"))
    console.print("[dim]────────────────────────────[/]")


# ---------- loop utama ----------
async def pump(client: ClaudeSDKClient, ui: UI) -> None:
    """Satu-satunya pembaca pesan dari mesin Claude. Jalan terus selama sesi - juga saat user
    sedang mengetik di prompt - jadi progres agent/command background tetap tampil dan
    giliran otomatis (Claude menanggapi tugas yang selesai) tidak menumpuk di antrean."""
    err: BaseException
    try:
        async for msg in client.receive_messages():
            await ui.dispatch(msg)
        err = ClaudeSDKError("mesin Claude Code berhenti (koneksi tertutup)")
    except asyncio.CancelledError:
        raise
    except Exception as e:
        err = e
    ui.on_pump_error(err)


def on_ctrl_c(loop: asyncio.AbstractEventLoop, callback: Any) -> Any:
    """Ctrl+C -> callback di event loop, tanpa memutus await yang sedang berjalan. Mengembalikan fungsi pelepasnya.
    Windows: event loop-nya tidak mendukung add_signal_handler, jadi lewat signal.signal + call_soon_threadsafe."""
    try:
        loop.add_signal_handler(signal.SIGINT, callback)
        return lambda: loop.remove_signal_handler(signal.SIGINT)
    except (NotImplementedError, RuntimeError, ValueError):
        pass
    try:
        old = signal.signal(signal.SIGINT, lambda *_: loop.call_soon_threadsafe(callback))
    except ValueError:  # bukan thread utama
        return lambda: None
    return lambda: signal.signal(signal.SIGINT, old)


async def run_turn(client: ClaudeSDKClient, ui: UI, prompt: str, label: str | None = None,
                   quiet: bool = False) -> None:
    """Kirim satu prompt dan tunggu hasilnya. quiet=True untuk perintah lokal cepat (cek status /goal).

    Dipanggil dari task giliran (mode interaktif, ui.turn_task) -> prompt tetap aktif: spinner tampil di
    toolbar dan Esc/Ctrl+C ditangani key binding prompt. Selain itu (-p, pipe, cek goal saat start):
    spinner Live + KeyWatcher + SIGINT seperti biasa."""
    loop = asyncio.get_running_loop()
    if ui.pump_error:
        raise ui.pump_error

    fut = loop.create_future()
    tui = ui.turn_task is not None or getattr(ui, "gui", False)  # GUI: Esc/Stop di browser, Ctrl+C menutup GUI
    release_ctrl_c = None if tui else on_ctrl_c(loop, ui.interrupt_turn)

    # Snapshot pohon kerja git sebelum giliran (tanpa menyentuh index/commit user) -> "/diff turn" sesudahnya.
    track = (not quiet and not ui.args.print and not getattr(ui, "turn_diff_off", False)
             and not prompt.lstrip().startswith("/") and turn_diff_enabled() and ui.git_root() is not None)
    before = None
    if track:
        t0 = time.monotonic()
        before = await asyncio.to_thread(git_snapshot, ui.repo)
        if time.monotonic() - t0 > SNAPSHOT_SLOW:  # repo raksasa / folder besar yang tidak di-.gitignore
            ui.turn_diff_off, before = True, None
            await ui.say(f"[dim]📝 Ringkasan perubahan per giliran dimatikan untuk sesi ini: membaca isi folder lewat git "
                         f"butuh >{SNAPSHOT_SLOW:.0f} detik (cek .gitignore). /diff tetap bisa dipakai.[/]")

    ui.begin_turn(label)
    ui.quiet_turn, ui.turn_prompt, ui.tui_turn = quiet, prompt, tui
    if quiet:
        ui.verb = "Mengecek status goal"
    ui.turn_future, ui.echo_seen, ui.fg_active = fut, False, True
    if not tui:
        ui.keys.start(loop, ui.interrupt_turn)
        ui.spin_start()
    try:
        await client.query(prompt)
        ui.cli_busy = True
        await fut  # diselesaikan oleh pump() saat hasil giliran kita datang
    finally:
        ui.fg_active = False
        ui.turn_future = None
        ui.tui_turn = False
        ui.spin_stop()
        ui.keys.stop()
        if release_ctrl_c is not None:
            release_ctrl_c()
    if before:  # di latar: giliran sudah selesai, prompt tidak boleh tetap "sibuk" menunggu git (lambat di Windows)
        ui.turn_diff_task = asyncio.ensure_future(record_turn_changes(ui, before, label or prompt))
    if not quiet:
        await ui.refresh_context(client)


async def turn_job(client: ClaudeSDKClient, ui: UI, to_send: str, label: str) -> None:
    """Giliran user di mode interaktif: jalan sebagai task supaya prompt tetap bisa dipakai (pesan susulan,
    antrean perintah). Error diteruskan ke loop prompt lewat prompt.abort."""
    try:
        await run_turn(client, ui, to_send, label)
        await goal_after_turn(client, ui)
    except asyncio.CancelledError:
        raise
    except Exception as e:  # WrongAuthSource / mesin Claude mati -> loop utama yang menangani (recover)
        ui.prompt.abort(e)
    finally:
        ui.on_turn_finished()


async def goal_check(client: ClaudeSDKClient, ui: UI, why: str) -> None:
    """Tanya status goal ke Claude Code lewat perintah lokal "/goal" (tanpa panggilan API, hampir seketika).
    Jawabannya diterjemahkan oleh UI.on_goal_reply sesuai `why`. HANYA dipanggil dari loop prompt / jalur -p,
    tidak pernah dari pembaca pesan (pump), supaya tidak saling tunggu."""
    if ui.pump_error or ui.cli_busy:
        return
    ui.goal_cmd, ui.goal_why = "status", why
    ui.auto_during_quiet = False
    try:
        await asyncio.wait_for(run_turn(client, ui, "/goal", quiet=True), 20)
    except asyncio.TimeoutError:
        ui.goal_late = True  # jawabannya mungkin masih datang; on_goal_reply tetap mengenalinya
        if ui.auto_during_quiet or ui.cli_busy:
            await ui.say("[dim]Status goal belum bisa dicek: Claude Code sedang menjalankan giliran otomatis · "
                         "ketik /goal nanti untuk mengecek.[/]")
        else:
            await ui.say("[yellow]⚠ Status goal tidak bisa dicek (Claude Code tidak menjawab) · ketik /goal untuk "
                         "mencoba lagi.[/]")
    finally:
        ui.goal_cmd = ui.goal_why = None


async def goal_after_turn(client: ClaudeSDKClient, ui: UI) -> None:
    """Setelah giliran user selesai dan ada goal aktif: pastikan statusnya ke Claude Code."""
    g, res = ui.goal, ui.last_result
    if res is None or res.num_turns == 0 or ui.cli_busy:
        return  # jawaban lokal (/goal, /compact) / giliran otomatis sudah mulai -> tidak perlu dicek
    if not g:
        if ui.goal_dirty and not ui.interrupted:  # umpan balik Stop hook berkurung yang tidak dikenal: goal siapa?
            ui.goal_dirty = False
            await goal_check(client, ui, "after_turn")
        return
    if ui.interrupted or res.terminal_reason in ("aborted_streaming", "aborted_tools"):
        g.paused, g.pause_cause = True, "dihentikan user"  # Esc / Ctrl+C: goal tetap aktif di Claude Code
        await ui.say("[yellow]⏸ Goal dijeda · dihentikan user · kirim pesan untuk melanjutkan, /goal clear untuk "
                     "membatalkan[/]")
        return
    if ui.turn_capped or ui.running_bg():
        return  # batas cek sudah dijelaskan / penilaian ditunda selama ada tugas background
    failed = res.is_error or res.subtype != "success"
    ui.goal_err = res.subtype if failed else ""
    await goal_check(client, ui, "after_error" if failed else "after_turn")


async def wait_background(ui: UI) -> None:
    """Mode -p: tunggu tugas background (dan tanggapan otomatis Claude) selesai sebelum keluar."""
    if not ui.running_bg() and not ui.cli_busy:
        return
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    release_ctrl_c = on_ctrl_c(loop, stop.set)
    ui.begin_turn(None)
    ui.waiting_bg, ui.fg_active = True, True
    ui.keys.start(loop, stop.set)
    ui.spin_start()
    quiet_since: float | None = None
    started = time.monotonic()
    try:
        limit = float(os.environ.get("CCMINI_BG_TIMEOUT", "1800") or 0)  # detik; 0 = tunggu tanpa batas
    except ValueError:
        limit = 1800.0
    try:
        while not stop.is_set() and not ui.pump_error:
            if limit and time.monotonic() - started > limit:  # mis. dev server di background: tidak akan selesai
                ui.bg_timed_out = True
                break
            if ui.running_bg() or ui.cli_busy:
                quiet_since = None
            elif quiet_since is None:
                quiet_since = time.monotonic()
            elif time.monotonic() - quiet_since > 2.5:  # beri waktu CLI memulai giliran tanggapan
                break
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(stop.wait(), 0.25)
    finally:
        ui.fg_active = ui.waiting_bg = False
        ui.spin_stop()
        ui.keys.stop()
        release_ctrl_c()
    if stop.is_set() and ui.running_bg():
        console.print("[yellow]⏹ Berhenti menunggu tugas background.[/]")
    elif getattr(ui, "bg_timed_out", False):
        console.print(f"[yellow]⏹ {len(ui.running_bg())} tugas background masih berjalan setelah "
                      f"{fmt_dur(limit)}: berhenti menunggu.[/] [dim](batasnya bisa diatur dengan CCMINI_BG_TIMEOUT, "
                      "dalam detik; 0 = tanpa batas)[/]")


def confirm_drop_tasks(ui: UI, action: str) -> bool:
    """Giliran yang sedang jalan / tugas background ikut mati kalau proses Claude ditutup (/exit, /clear, /resume)
    -> tanya dulu. GUI: browser sudah menanyakannya sebelum mengirim perintah."""
    if getattr(ui, "gui", False):
        return True
    n = len(ui.running_bg())
    if ui.busy() or ui.auto_running():
        lead = "Claude masih bekerja" + (f" dan {n} tugas background berjalan" if n else "")
    elif n:
        lead = f"Masih ada {n} tugas background berjalan"
    else:
        return True
    if not is_terminal(sys.stdin):  # stdin sudah habis (pipe): tidak ada yang bisa menjawab -> lanjut, jangan berputar
        return True
    ans = ask(f"[yellow]{lead}; {action} akan menghentikannya. Lanjut?[/] [dim]\\[y/N][/] › ")
    return ans in ("y", "ya", "yes")


def show_tasks(ui: UI, arg: str) -> None:
    """/tasks: daftar tugas background & agent, /tasks N: detail, /tasks log: on/off log di layar."""
    if arg.split()[:1] == ["log"]:
        word = arg.split()[1].lower() if len(arg.split()) > 1 else ""
        ui.bg_log = {"on": True, "nyala": True, "off": False, "mati": False}.get(word, not ui.bg_log)
        console.print("[green]✓ Log aktivitas agent background di layar: " + ("nyala" if ui.bg_log else "mati")
                      + "[/] [dim](progres live di bawah prompt tetap tampil)[/]")
        return
    tasks = list(ui.tasks.values())
    if not tasks:
        console.print("[dim]Belum ada agent / tugas background di sesi ini. Contoh: minta Claude "
                      "\"jalankan test di background\" atau \"pakai agent background untuk …\".[/]")
        return
    if arg.lstrip("#").isdigit():
        t = next((x for x in tasks if x.num == int(arg.lstrip("#"))), None)
        if t is None:
            console.print(f"[red]Tugas #{arg.lstrip('#')} tidak ada.[/] Ketik /tasks untuk daftarnya.")
            return
        show_task_detail(t)
        return
    width = max(console.width - 1, 40)
    running = sum(1 for t in tasks if t.status == "running")
    console.print(f"[bold]Agent & tugas background[/] [dim]({running} berjalan, {len(tasks) - running} selesai)[/]")
    for t in tasks:
        line = ui.task_line(t, width)
        if not t.background:
            line.append(" · foreground", style="dim")
            line.truncate(width, overflow="ellipsis")
        console.print(line)
    console.print("[dim]/tasks <no> detail, log & output · /stop <no> hentikan · /tasks log on/off log di layar[/]")


def show_task_detail(t: BgTask) -> None:
    icon, style, word = STATUS_VIEW.get(t.status, ("•", "dim", t.status))
    head = Text.assemble((f"#{t.num} ", "bold"), (f"{t.label} ", "cyan"), (t.desc or "(tanpa deskripsi)", "bold"))
    if t.agent_type:
        head.append(f" ({t.agent_type})", style="dim")
    head.append(" · ")
    head.append(f"{icon} {word}", style=style)
    head.append(" · " + " · ".join(t.stats()) + (" · background" if t.background else " · foreground"), style="dim")
    console.print(head)
    if t.prompt:
        console.print(Padding(Text("Tugas: " + clip(oneline(t.prompt), 500), style="dim"), (0, 0, 0, 2)))
    if t.last_tool:
        console.print(Padding(Text(f"Tool terakhir: {t.last_tool}", style="dim"), (0, 0, 0, 2)))
    if t.log:
        console.print("  [bold]Aktivitas[/] [dim](terbaru di bawah)[/]")
        for ts, entry in list(t.log)[-20:]:
            console.print(Padding(Text(f"{time.strftime('%H:%M:%S', time.localtime(ts))}  {clip(entry, 220)}",
                                       style="dim"), (0, 0, 0, 4)))
    report = ""
    if t.kind == "agent":
        report = agent_report(t.output_file) if t.output_file and t.status != "running" else ""
        if report:
            console.print("  [bold]Laporan agent[/]")
            console.print(Padding(Markdown(clip(report, 4000)), (0, 0, 0, 4)))
    elif t.output_file:
        out = tail_lines(t.output_file, 20)
        console.print("  [bold]Output terakhir[/]")
        for line in out or ["(belum ada output)"]:
            console.print(Padding(Text(clip(line, 220), style="dim"), (0, 0, 0, 4)))
        console.print(Padding(Text(f"file lengkap: {t.output_file}", style="dim"), (0, 0, 0, 2)))
    if t.summary and t.summary != t.desc and not report:
        console.print(Padding(Text("Ringkasan: " + clip(oneline(t.summary), 400), style="dim"), (0, 0, 0, 2)))
    if t.status == "running" and t.detached:
        console.print(f"[dim]  /stop {t.num} untuk menghentikan[/]")


def stop_targets(ui: UI, arg: str) -> list[BgTask]:
    """Tugas background mana yang dimaksud /stop (cetak daftar / kesalahan kalau belum jelas)."""
    running = ui.running_bg()
    if not running:
        console.print("[dim]Tidak ada tugas background yang sedang berjalan.[/]")
        return []
    num = arg.lstrip("#")
    if arg == "all":
        return running
    if num.isdigit():
        targets = [t for t in running if t.num == int(num)]
        if not targets:
            console.print(f"[red]Tugas #{num} tidak sedang berjalan.[/] Ketik /tasks untuk daftarnya.")
        return targets
    if not arg and len(running) == 1:
        return running
    console.print("Tugas background yang berjalan:")
    for t in running:
        console.print(ui.task_line(t, max(console.width - 1, 40)))
    console.print("[dim]Ketik /stop <no> atau /stop all[/]")
    return []


async def stop_bg(client: ClaudeSDKClient, ui: UI, targets: list[BgTask]) -> None:
    for t in targets:
        try:
            await client.stop_task(t.id)
        except Exception as e:
            ui.note(f"[red]✗ Gagal menghentikan #{t.num}: {e}[/]")


async def stop_tasks(client: ClaudeSDKClient, ui: UI, arg: str) -> None:
    targets = stop_targets(ui, arg)
    for t in targets:
        console.print(f"[yellow]⏹ Menghentikan #{t.num} {clip(oneline(t.desc), 60)}…[/]")
    await stop_bg(client, ui, targets)


async def show_context(client: ClaudeSDKClient) -> None:
    try:
        u = await asyncio.wait_for(client.get_context_usage(), 15)
    except Exception as e:
        console.print(f"[red]Gagal membaca pemakaian konteks: {e}[/]")
        return
    pct = float(u.get("percentage", 0))
    filled = int(round(pct / 100 * 30))
    bar = Text("█" * filled, style="red" if pct >= 80 else "yellow" if pct >= 50 else "green")
    bar.append("░" * (30 - filled), style="dim")
    console.print(Text.assemble(("Konteks ", "bold"), bar,
                                f"  {u.get('totalTokens', 0):,} / {u.get('maxTokens', 0):,} token ({pct:.0f}%)"))
    total = max(u.get("maxTokens", 0), 1)
    for c in sorted(u.get("categories", []), key=lambda c: -c.get("tokens", 0)):
        if c.get("tokens"):
            console.print(f"  [dim]●[/] {c['name']:<28} {c['tokens']:>9,}  [dim]{c['tokens'] / total * 100:4.1f}%[/]")
    if u.get("isAutoCompactEnabled"):
        console.print("[dim]Auto-compact aktif. Ketik /compact untuk meringkas sekarang.[/]")


def settings_rules(repo: Path) -> list[str]:
    rules = []
    for f in (repo / ".claude" / "settings.local.json", repo / ".claude" / "settings.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            rules += [f"{r} [dim]({f.name})[/]" for r in data.get("permissions", {}).get("allow", [])]
        except (OSError, ValueError, AttributeError):
            continue
    return rules


COST_LOG = DATA_DIR / "usage.jsonl"  # satu baris per giliran yang berbiaya: {"t", "cost", "model", "repo"}


def log_cost(cost: float, model: str, repo: Path) -> None:
    """Catat biaya satu giliran supaya /cost bisa merangkum pemakaian lintas sesi (hanya di komputer ini)."""
    if cost <= 0:
        return
    with contextlib.suppress(OSError):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(COST_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "cost": round(cost, 6), "model": model, "repo": repo.name}) + "\n")


def cost_history(now: float | None = None) -> dict[str, Any]:
    """Jumlah biaya dari catatan lokal: hari ini, 7 hari, 30 hari terakhir, dan per model (30 hari)."""
    now = now or time.time()
    today = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    out: dict[str, Any] = {"today": 0.0, "week": 0.0, "month": 0.0, "models": {}, "turns": 0}
    try:
        lines = COST_LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            row = json.loads(line)
            t, cost = float(row["t"]), float(row["cost"])
        except (ValueError, KeyError, TypeError):
            continue
        if t < now - 30 * 86400:
            continue
        out["month"] += cost
        out["turns"] += 1
        out["models"][str(row.get("model") or "?")] = out["models"].get(str(row.get("model") or "?"), 0.0) + cost
        if t >= now - 7 * 86400:
            out["week"] += cost
        if t >= today:
            out["today"] += cost
    return out


def show_cost_history() -> None:
    h = cost_history()
    if not h["turns"]:
        return
    console.print(f"[dim]Di komputer ini:[/] hari ini [bold]${h['today']:.2f}[/] · 7 hari [bold]${h['week']:.2f}[/] · "
                  f"30 hari [bold]${h['month']:.2f}[/] [dim]({h['turns']} giliran)[/]")
    top = sorted(h["models"].items(), key=lambda kv: -kv[1])[:4]
    if top:
        console.print("[dim]Per model (30 hari): " + " · ".join(f"{m.replace('claude-', '')} ${c:.2f}" for m, c in top)
                      + "[/]")


# ---------- Git: perubahan per giliran, /diff, /commit, /pr, worktree, aksi proyek ----------
# Diadopsi dari alur T3 Code (github.com/pingdotgg/t3code): tiap giliran punya diff sendiri, perubahan bisa
# di-review lalu di-commit / dibuatkan PR dengan pesan yang ditulis Claude, sesi bisa jalan di worktree terpisah,
# dan script proyek (setup/dev/test) bisa dijalankan dari chat.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # hash pohon kosong git (repo tanpa commit)
DIFF_MAX_BYTES = 400_000  # teks diff yang diambil sekali jalan (terminal & GUI)
DIFF_SHOW_LINES = 400  # baris diff yang dicetak di terminal per /diff
SNAPSHOT_SLOW = 3.0  # detik: snapshot sebelum giliran selambat ini -> pelacakan per giliran dimatikan untuk sesi itu
DIFF_VIEWS = {"turn": "giliran terakhir", "uncommitted": "belum di-commit", "branch": "seluruh branch"}
DIFF_VIEW_WORDS = {"turn": "turn", "giliran": "turn", "last": "turn", "terakhir": "turn",
                   "uncommitted": "uncommitted", "kerja": "uncommitted", "wip": "uncommitted",
                   "branch": "branch", "cabang": "branch", "pr": "branch"}
ACTION_FILES = (".claude-code-mini.json", "t3.json")  # t3.json: format "scripts" T3 Code juga dibaca
WORKTREE_DIR = DATA_DIR / "worktrees"
COMMIT_SYSTEM = ("You write git commit messages. Reply with ONLY the commit message, no code fences and no commentary: "
                 "a subject line of at most 72 characters in the imperative mood, then (only if useful) a blank line "
                 "and a short body. Follow the language and conventions of the recent commits you are shown.")
PR_SYSTEM = ("You write GitHub pull request descriptions. Reply with ONLY: the PR title on the first line (at most 70 "
             "characters, no prefix like 'Title:'), a blank line, then a concise Markdown body with a '## Summary' "
             "section of bullet points and, when tests are visible, a '## Testing' section. Follow the language of "
             "the commit messages you are shown.")


def turn_diff_enabled() -> bool:
    return not os.environ.get("CCMINI_NO_TURN_DIFF") and shutil.which("git") is not None


def git_run(repo: Path, *args: str, env: dict[str, str] | None = None, timeout: float = 30,
            stdin: str | None = None) -> subprocess.CompletedProcess:
    full_env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", **(env or {})}
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=full_env, timeout=timeout, input=stdin,
                          stdin=None if stdin is not None else subprocess.DEVNULL)


def git_out(repo: Path, *args: str, **kw: Any) -> str | None:
    """stdout git kalau berhasil, None kalau gagal / git tidak ada / kelamaan."""
    try:
        r = git_run(repo, *args, **kw)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return r.stdout if r.returncode == 0 else None


def git_toplevel(repo: Path) -> Path | None:
    if not shutil.which("git"):
        return None
    out = git_out(repo, "rev-parse", "--show-toplevel", timeout=10)
    return Path(out.strip()) if out and out.strip() else None


def git_head(repo: Path) -> str | None:
    out = git_out(repo, "rev-parse", "--verify", "-q", "HEAD^{commit}", timeout=10)
    return out.strip() if out and out.strip() else None


def git_snapshot(repo: Path) -> str | None:
    """Hash pohon (tree) dari isi folder kerja sekarang, termasuk file baru yang belum di-add (mengikuti .gitignore).
    Memakai salinan index sementara: index, staging, dan riwayat commit user tidak disentuh."""
    try:
        gdir = git_out(repo, "rev-parse", "--absolute-git-dir", timeout=10)
        top = git_toplevel(repo)
        if not gdir or top is None:
            return None
        import tempfile
        with tempfile.TemporaryDirectory(prefix="ccmini-idx-") as td:
            tmp = Path(td) / "index"
            real = Path(gdir.strip()) / "index"
            if real.is_file():
                shutil.copyfile(real, tmp)  # info stat ikut tersalin -> file yang tidak berubah tidak di-hash ulang
            env = {"GIT_INDEX_FILE": str(tmp)}
            if git_out(top, "add", "-A", "--ignore-errors", env=env, timeout=30) is None:
                return None
            out = git_out(top, "write-tree", env=env, timeout=30)
            return out.strip() if out and out.strip() else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def git_numstat(repo: Path, a: str, b: str, paths: list[str] | tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """File yang berbeda antara dua pohon/commit: [{"path", "status", "add", "del"}] (biner: add/del = 0)."""
    top = git_toplevel(repo) or repo
    spec = ["--", *paths] if paths else []
    num = git_out(top, "diff", "--numstat", "-z", "--no-renames", "--no-ext-diff", a, b, *spec)
    st = git_out(top, "diff", "--name-status", "-z", "--no-renames", "--no-ext-diff", a, b, *spec)
    if num is None or st is None:
        return []
    status: dict[str, str] = {}
    parts = st.split("\0")
    for i in range(0, len(parts) - 1, 2):
        status[parts[i + 1]] = parts[i][:1]
    files = []
    for rec in num.split("\0"):
        bits = rec.split("\t", 2)
        if len(bits) != 3:
            continue
        add, dele, path = bits
        files.append({"path": path, "status": status.get(path, "M"), "add": int(add) if add.isdigit() else 0,
                      "del": int(dele) if dele.isdigit() else 0, "binary": add == "-"})
    return files


def git_diff_text(repo: Path, a: str, b: str, paths: list[str] | tuple[str, ...] = (),
                  max_bytes: int = DIFF_MAX_BYTES) -> tuple[str, bool]:
    """(teks unified diff, dipotong?)"""
    top = git_toplevel(repo) or repo
    out = git_out(top, "diff", "--no-color", "--no-ext-diff", "--no-renames", a, b, *(["--", *paths] if paths else []))
    out = out or ""
    if len(out) > max_bytes:
        return out[:max_bytes].rsplit("\n", 1)[0], True
    return out, False


def git_default_base(repo: Path) -> str | None:
    """Branch dasar untuk perbandingan seluruh branch / PR: origin/HEAD, lalu main/master (remote dulu)."""
    out = git_out(repo, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", timeout=10)
    cands = ([out.strip()] if out and out.strip() else []) + ["origin/main", "origin/master", "main", "master"]
    for ref in cands:
        if git_out(repo, "rev-parse", "--verify", "-q", ref + "^{commit}", timeout=10):
            return ref
    return None


def git_status_info(repo: Path) -> dict[str, Any]:
    out = git_out(repo, "status", "--porcelain=v1", "--branch", "--untracked-files=normal", timeout=15)
    if out is None:
        return {}
    lines = out.splitlines()
    head = lines[0][3:] if lines and lines[0].startswith("## ") else ""
    branch = head.split("...", 1)[0].split(" [", 1)[0]
    if branch.startswith("No commits yet on "):
        branch = branch[len("No commits yet on "):]
    if branch.startswith("HEAD (no branch)"):
        sha = git_out(repo, "rev-parse", "--short", "HEAD", timeout=10)
        branch = "HEAD " + (sha.strip() if sha else "?")
    ahead = re.search(r"ahead (\d+)", head)
    behind = re.search(r"behind (\d+)", head)
    return {"branch": branch, "dirty": sum(1 for x in lines[1:] if x.strip()),
            "ahead": int(ahead.group(1)) if ahead else 0, "behind": int(behind.group(1)) if behind else 0,
            "upstream": "..." in head}


def git_badge_text(info: dict[str, Any]) -> str:
    if not info.get("branch"):
        return ""
    s = f"⎇ {info['branch']}"
    if info.get("dirty"):
        s += f" ±{info['dirty']}"
    if info.get("ahead"):
        s += f" ↑{info['ahead']}"
    if info.get("behind"):
        s += f" ↓{info['behind']}"
    return s


def changes_refs(ui: UI, view: str) -> tuple[str, str, str] | str:
    """(dari, ke, keterangan) untuk satu tampilan perubahan, atau pesan kenapa tidak bisa."""
    repo = ui.repo
    if ui.git_root() is None:
        return "Folder ini bukan repo git (jalankan `git init` dulu)."
    if view == "turn":
        if not ui.last_turn:
            return ("Belum ada giliran yang mengubah file di sesi ini."
                    + (" (pelacakan dimatikan: CCMINI_NO_TURN_DIFF)" if not turn_diff_enabled() else ""))
        a, b, label = ui.last_turn
        return a, b, f'giliran terakhir · "{clip(oneline(label), 50)}"'
    now = git_snapshot(repo)
    if not now:
        return "Isi folder tidak bisa dibaca git (cek `git status`)."
    head = git_head(repo)
    if view == "branch":
        base = git_default_base(repo)
        mb = git_out(repo, "merge-base", "HEAD", base, timeout=10) if base and head else None
        if mb and mb.strip():
            return mb.strip(), now, f"seluruh branch vs {base}"
    return head or EMPTY_TREE, now, "belum di-commit" + (" (belum ada commit)" if not head else "")


def collect_changes(ui: UI, view: str, paths: list[str] | tuple[str, ...] = (), with_diff: bool = True) -> dict[str, Any]:
    """Data perubahan untuk terminal (/diff) dan panel Perubahan di GUI."""
    view = view if view in DIFF_VIEWS else "uncommitted"
    refs = changes_refs(ui, view)
    info = git_status_info(ui.repo) if ui.git_root() is not None else {}
    if isinstance(refs, str):
        return {"ok": False, "error": refs, "view": view, "branch": info.get("branch", "")}
    a, b, label = refs
    files = git_numstat(ui.repo, a, b, paths)
    data: dict[str, Any] = {"ok": True, "view": view, "label": label, "files": files, "branch": info.get("branch", ""),
                            "add": sum(f["add"] for f in files), "del": sum(f["del"] for f in files)}
    if with_diff and files:
        data["diff"], data["truncated"] = git_diff_text(ui.repo, a, b, paths)
    return data


async def record_turn_changes(ui: UI, before: str, label: str) -> None:
    try:
        after = await asyncio.to_thread(git_snapshot, ui.repo)
        if not after or after == before:
            return
        files = await asyncio.to_thread(git_numstat, ui.repo, before, after)
        if not files:
            return
        ui.last_turn = (before, after, label)
        ui.git_badge(force=True)
        await ui.show_turn_changes(files)
    except Exception:
        pass  # ringkasan perubahan cuma pelengkap: jangan pernah mengganggu giliran


def diff_lines(text: str) -> list[Text]:
    out = []
    for line in text.splitlines():
        if line.startswith("diff --git"):
            out.append(Text(line, style="bold"))
        elif line.startswith(("+++", "---", "index ", "new file", "deleted file", "similarity", "old mode", "new mode")):
            out.append(Text(line, style="dim"))
        elif line.startswith("@@"):
            out.append(Text(line, style="cyan"))
        elif line.startswith("+"):
            out.append(Text(line, style="green"))
        elif line.startswith("-"):
            out.append(Text(line, style="red"))
        else:
            out.append(Text(line))
    return out


STATUS_MARK = {"A": ("A", "green"), "D": ("D", "red"), "M": ("M", "yellow"), "T": ("T", "yellow")}


def print_changes(data: dict[str, Any], stat_only: bool = False) -> None:
    if not data.get("ok"):
        console.print(f"[yellow]{rich_escape(data.get('error') or 'Tidak bisa membaca perubahan.')}[/]")
        return
    files = data["files"]
    branch = f" · ⎇ {data['branch']}" if data.get("branch") else ""
    if not files:
        console.print(f"[dim]Tidak ada perubahan ({rich_escape(data['label'])}){rich_escape(branch)}.[/]")
        return
    console.print(f"[bold]📝 Perubahan {rich_escape(data['label'])}[/][dim]{rich_escape(branch)}[/] · "
                  f"{len(files)} file [green]+{data['add']}[/] [red]−{data['del']}[/]")
    for f in files:
        mark, color = STATUS_MARK.get(f["status"], (f["status"], "white"))
        nums = "biner" if f.get("binary") else f"[green]+{f['add']}[/] [red]−{f['del']}[/]"
        console.print(f"  [{color}]{mark}[/] {rich_escape(f['path'])}  {nums}")
    if stat_only or not data.get("diff"):
        if not stat_only:
            console.print("[dim]  (perubahan biner saja)[/]")
        return
    lines = diff_lines(data["diff"])
    for line in lines[:DIFF_SHOW_LINES]:
        console.print(line, soft_wrap=True, highlight=False)
    if len(lines) > DIFF_SHOW_LINES or data.get("truncated"):
        console.print(f"[dim]… diff dipotong ({len(lines)} baris+) · persempit dengan /diff <file>, "
                      "atau lihat di GUI (panel Perubahan)[/]")


def parse_diff_arg(arg: str) -> tuple[str, list[str], bool]:
    """'/diff [turn|branch|uncommitted] [stat] [file…]' -> (view, paths, stat_only)."""
    view, paths, stat_only = "uncommitted", [], False
    for i, w in enumerate(arg.split()):
        lw = w.lower()
        if i == 0 and lw in DIFF_VIEW_WORDS:
            view = DIFF_VIEW_WORDS[lw]
        elif lw in ("stat", "--stat", "ringkas"):
            stat_only = True
        else:
            paths.append(w)
    return view, paths, stat_only


async def diff_command(ui: UI, arg: str) -> None:
    view, paths, stat_only = parse_diff_arg(arg)
    if getattr(ui, "gui", False) and not paths:
        ui.hub.emit("open_changes", {"view": view})  # GUI: diff lengkapnya di panel Perubahan (lebih enak dibaca)
        stat_only = True
    data = await asyncio.to_thread(collect_changes, ui, view, paths, not stat_only)
    print_changes(data, stat_only)


async def quick_text(ui: UI, prompt: str, system: str) -> str | None:
    """Satu jawaban teks singkat dari model kecil (Haiku), tanpa tool, di luar percakapan utama: untuk pesan commit
    dan deskripsi PR. Biayanya dicatat ke /cost dan total sesi."""
    from claude_agent_sdk import query
    model = MODEL_ALIASES.get("haiku", "claude-haiku-5-5")
    opts = ClaudeAgentOptions(cwd=str(ui.repo), model=model, system_prompt=system, max_turns=1, tools=[],
                              setting_sources=[], permission_mode="default", stderr=on_cli_stderr)
    text, cost = "", 0.0
    try:
        async for msg in query(prompt=prompt, options=opts):
            if isinstance(msg, SystemMessage) and msg.subtype == "init":
                source = (msg.data or {}).get("apiKeySource", "?")
                if source != "ANTHROPIC_API_KEY":
                    raise WrongAuthSource(source)
            elif isinstance(msg, AssistantMessage):
                text += "".join(b.text for b in msg.content if isinstance(b, TextBlock))
            elif isinstance(msg, ResultMessage):
                cost = msg.total_cost_usd or 0.0
                if msg.is_error:
                    text = ""
    except WrongAuthSource:
        raise
    except Exception as e:
        console.print(f"[yellow]⚠ Claude tidak bisa menulis teksnya: {rich_escape(clip(oneline(str(e)), 200))}[/]")
        return None
    if cost:
        ui.cost_base += cost
        log_cost(cost, model, ui.repo)
    text = re.sub(r"^```[a-z]*\n|\n```$", "", text.strip()).strip()
    return text or None


async def confirm_text(ui: UI, title: str, text: str, yes: str, edit_hint: str) -> str | None:
    """Tampilkan teks (pesan commit / PR) dan minta persetujuan. Return teks final, atau None kalau batal."""
    if getattr(ui, "gui", False):
        value, why = await ui.ask_web("choice", title, htmllib.escape(text),
                                      [("yes", yes), ("no", "Ubah teksnya…"), ("cancel", "Batal")], reason=edit_hint)
        if value == "yes":
            return text
        if value == "no" and why.strip():
            return why.strip()
        return None
    console.print(Panel(Text(text), title=title, title_align="left", border_style="cyan"))
    ans = ask(f"[bold]{yes}?[/] [dim](Enter/y = ya · e = ubah · n = batal)[/] › ")
    if ans in ("", "y", "ya", "yes"):
        return text
    if ans in ("e", "edit", "ubah"):
        new = ask(f"{edit_hint} › ", raw=True)
        return new.strip() if new not in (CANCEL, "") and new.strip() else None
    return None


async def commit_command(ui: UI, arg: str) -> bool:
    """/commit [pesan]: commit semua perubahan (git add -A). Tanpa pesan: Claude (Haiku) menuliskannya dari diff."""
    repo = ui.repo
    if ui.git_root() is None:
        console.print("[yellow]Folder ini bukan repo git.[/]")
        return False
    porcelain = await asyncio.to_thread(git_out, repo, "status", "--porcelain")
    if not (porcelain or "").strip():
        console.print("[dim]Tidak ada perubahan untuk di-commit.[/]")
        return False
    data = await asyncio.to_thread(collect_changes, ui, "uncommitted", (), True)
    print_changes(data, stat_only=True)
    msg = arg.strip()
    if not msg:
        await ui.say("[dim]✻ Claude (Haiku) menulis pesan commit…[/]")
        log = await asyncio.to_thread(git_out, repo, "log", "-12", "--format=%s") or "(belum ada commit)"
        msg = await quick_text(ui, f"Recent commit subjects:\n{log}\n\nChanged files:\n"
                               + "\n".join(f"{f['status']} {f['path']} +{f['add']} -{f['del']}" for f in data.get("files", []))
                               + f"\n\nDiff:\n{clip(data.get('diff') or '', 60_000)}", COMMIT_SYSTEM) or ""
        if not msg:
            console.print("[dim]Tulis pesannya sendiri: /commit <pesan>[/]")
            return False
        msg = await confirm_text(ui, "Pesan commit", msg, "Commit", "Pesan commit baru") or ""
        if not msg:
            console.print("[dim]Commit dibatalkan.[/]")
            return False
    top = ui.git_root() or repo
    add = await asyncio.to_thread(git_run, top, "add", "-A")
    res = add if add.returncode else await asyncio.to_thread(git_run, top, "commit", "-F", "-", stdin=msg + "\n", timeout=120)
    ui.git_badge(force=True)
    if res.returncode:
        console.print(f"[red]✗ Commit gagal:[/] {rich_escape(clip((res.stderr or res.stdout).strip(), 800))}")
        return False
    sha = (await asyncio.to_thread(git_out, repo, "rev-parse", "--short", "HEAD") or "").strip()
    console.print(f"[green]✓ Commit {sha}[/] {rich_escape(clip(msg.splitlines()[0], 90))}")
    ui.pending_context.append(f"(Catatan: user meng-commit semua perubahan sebagai {sha}: {clip(msg.splitlines()[0], 120)})")
    return True


def slugify(text: str, limit: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:limit].rstrip("-") or time.strftime("%Y%m%d-%H%M")


async def pr_command(ui: UI, arg: str) -> None:
    """/pr: (commit dulu kalau ada perubahan) -> branch baru kalau masih di branch utama -> push -> gh pr create.
    Semua langkah keluar (push, membuat PR) ditanyakan dulu."""
    repo = ui.repo
    if ui.git_root() is None:
        console.print("[yellow]Folder ini bukan repo git.[/]")
        return
    if not shutil.which("gh"):
        console.print("[yellow]Butuh GitHub CLI (gh) yang sudah login:[/] https://cli.github.com lalu `gh auth login`")
        return
    if not (await asyncio.to_thread(git_out, repo, "remote") or "").strip():
        console.print("[yellow]Repo ini belum punya remote. Buat dulu, mis.:[/] gh repo create --source . --private --push")
        return
    if (await asyncio.to_thread(git_out, repo, "status", "--porcelain") or "").strip():
        console.print("[cyan]Ada perubahan yang belum di-commit; commit dulu.[/]")
        if not await commit_command(ui, ""):
            return
    base = await asyncio.to_thread(git_default_base, repo)
    if not base:
        console.print("[yellow]Branch dasar (main/master) tidak ditemukan.[/]")
        return
    base_name = base.split("/", 1)[1] if base.startswith("origin/") else base
    info = await asyncio.to_thread(git_status_info, repo)
    branch = info.get("branch", "")
    log = await asyncio.to_thread(git_out, repo, "log", "--format=%s%n%b", f"{base}..HEAD") or ""
    if not log.strip():
        console.print(f"[dim]Tidak ada commit baru dibanding {base}; tidak ada yang bisa dijadikan PR.[/]")
        return
    stat = await asyncio.to_thread(git_out, repo, "diff", "--stat", f"{base}...HEAD") or ""
    diff = await asyncio.to_thread(git_out, repo, "diff", "--no-color", f"{base}...HEAD") or ""
    await ui.say("[dim]✻ Claude (Haiku) menulis judul & deskripsi PR…[/]")
    text = (await quick_text(ui, f"{('Extra instructions from the user: ' + arg) if arg else ''}\nCommits:\n{clip(log, 8000)}"
                             f"\n\nDiff stat:\n{clip(stat, 4000)}\n\nDiff:\n{clip(diff, 50_000)}", PR_SYSTEM)) or ""
    if not text:
        text = log.strip().splitlines()[0] + "\n\n" + log.strip()
    text = await confirm_text(ui, f"Pull request ke {base_name}", text, "Push & buat PR",
                              "Judul (baris pertama) dan deskripsi PR") or ""
    if not text:
        console.print("[dim]PR dibatalkan.[/]")
        return
    title, _, body = text.partition("\n")
    title, body = title.strip().lstrip("# ").strip(), body.strip()
    if branch in (base_name, "") or branch.startswith("HEAD "):
        new = f"ccm/{slugify(title)}"
        r = await asyncio.to_thread(git_run, repo, "switch", "-c", new)
        if r.returncode:
            console.print(f"[red]✗ Gagal membuat branch {new}:[/] {rich_escape(clip(r.stderr.strip(), 400))}")
            return
        console.print(f"[green]✓ Branch baru {new}[/] [dim](commit-nya tetap juga ada di {base_name} lokal)[/]")
        branch = new
    await ui.say(f"[dim]⇡ Push {rich_escape(branch)} ke origin…[/]")
    r = await asyncio.to_thread(git_run, repo, "push", "-u", "origin", branch, timeout=300)
    if r.returncode:
        console.print(f"[red]✗ Push gagal:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 800))}")
        return
    r = await asyncio.to_thread(subprocess.run, ["gh", "pr", "create", "--base", base_name, "--head", branch,
                                                 "--title", title, "--body", body or title],
                                cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                stdin=subprocess.DEVNULL, timeout=120)
    ui.git_badge(force=True)
    if r.returncode:
        err = (r.stderr or r.stdout).strip()
        console.print(f"[red]✗ PR gagal dibuat:[/] {rich_escape(clip(err, 800))}")
        return
    url = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    console.print(f"[green]✓ Pull request dibuat:[/] {rich_escape(url)}")
    ui.pending_context.append(f"(Catatan: user membuat pull request {url} dari branch {branch} ke {base_name}.)")


# --- worktree: tiap sesi boleh punya salinan kerja + branch sendiri (T3 Code: "thread in its own worktree") ---
def worktree_path(top: Path, name: str) -> Path:
    tag = hashlib_short(str(top))
    return WORKTREE_DIR / f"{top.name}-{tag}" / name


def hashlib_short(s: str) -> str:
    import hashlib
    return hashlib.sha1(s.encode()).hexdigest()[:6]


def setup_worktree(repo: Path, name: str) -> tuple[Path, dict[str, str]]:
    """Buat (atau pakai lagi) worktree <DATA_DIR>/worktrees/<repo>-<hash>/<nama> di branch ccm/<nama>."""
    top = git_toplevel(repo)
    if top is None:
        raise SystemExit(f"--worktree butuh repo git: {repo} bukan repo git.")
    name = slugify(name) if name else time.strftime("%Y%m%d-%H%M%S")
    path, branch = worktree_path(top, name), f"ccm/{name}"
    base = (git_out(top, "branch", "--show-current") or "").strip() or "HEAD"
    if path.is_dir() and git_toplevel(path):
        cur = (git_out(path, "branch", "--show-current") or "").strip() or branch
        return path, {"name": name, "branch": cur, "base": base, "created": "", "top": str(top)}
    if not git_head(top):
        raise SystemExit("--worktree butuh minimal satu commit di repo ini.")
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = git_out(top, "rev-parse", "--verify", "-q", f"refs/heads/{branch}") is not None
    args = ["worktree", "add", str(path), branch] if exists else ["worktree", "add", "-b", branch, str(path), "HEAD"]
    r = git_run(top, *args, timeout=300)
    if r.returncode:
        raise SystemExit(f"✗ Worktree gagal dibuat: {(r.stderr or r.stdout).strip()}")
    sub = path / repo.resolve().relative_to(top) if repo.resolve() != top else path  # mulai di subfolder yang sama
    return (sub if sub.is_dir() else path), {"name": name, "branch": branch, "base": base, "created": "1", "top": str(top)}


def worktree_command(ui: UI, arg: str) -> None:
    top = ui.git_root()
    if top is None:
        console.print("[yellow]Folder ini bukan repo git.[/]")
        return
    wt = ui.worktree
    if wt:
        console.print(f"🌿 Sesi ini jalan di worktree [bold]{rich_escape(wt['name'])}[/] · branch "
                      f"[cyan]{rich_escape(wt['branch'])}[/] (dari {rich_escape(wt['base'])})\n  📂 {rich_escape(str(top))}")
        console.print(f"[dim]  Gabungkan: /pr (push + pull request), atau dari repo utama: git merge {rich_escape(wt['branch'])}\n"
                      f"  Hapus sesudahnya: git -C {quote_arg(wt['top'])} worktree remove {quote_arg(str(top))}[/]")
    out = git_out(top, "worktree", "list") or ""
    rows = [x for x in out.splitlines() if x.strip()]
    if rows:
        console.print("[bold]Worktree repo ini:[/]")
        for x in rows:
            console.print(f"  {rich_escape(x)}", soft_wrap=True)
    if not wt:
        console.print(f"[dim]Mulai sesi di worktree baru (branch sendiri, folder kerja utama tidak tersentuh):\n"
                      f"  {self_command()} {quote_arg(str(ui.repo))} --worktree nama-fitur[/]")


# --- aksi proyek: script setup/dev/test dari .claude-code-mini.json (atau t3.json milik T3 Code) ---
def load_actions(repo: Path) -> tuple[list[dict[str, Any]], str]:
    """Daftar aksi proyek dan nama file asalnya. Format sama dengan "scripts" di t3.json:
    [{"name": "Test", "command": "pytest -q", "runOnWorktreeCreate": false}]"""
    roots = [repo]
    top = git_toplevel(repo) if shutil.which("git") else None
    if top is not None and top != repo:
        roots.append(top)
    for root in roots:
        for fname in ACTION_FILES:
            f = root / fname
            if not f.is_file():
                continue
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                console.print(f"[yellow]⚠ {rich_escape(fname)} tidak bisa dibaca: {rich_escape(clip(str(e), 120))}[/]")
                continue
            items = data.get("scripts") if isinstance(data, dict) else None
            acts = [s for s in (items or []) if isinstance(s, dict) and str(s.get("name") or "").strip()
                    and str(s.get("command") or "").strip()][:50]
            if acts:
                return acts, fname
    return [], ""


def find_action(acts: list[dict[str, Any]], arg: str) -> dict[str, Any] | None:
    if arg.isdigit() and 1 <= int(arg) <= len(acts):
        return acts[int(arg) - 1]
    low = arg.lower()
    return (next((a for a in acts if str(a["name"]).lower() == low), None)
            or next((a for a in acts if slugify(str(a["name"])) == slugify(arg)), None))


async def run_action_command(ui: UI, arg: str) -> None:
    acts, src = await asyncio.to_thread(load_actions, ui.repo)
    if not acts:
        console.print("[dim]Belum ada aksi proyek. Buat file .claude-code-mini.json di root repo, mis.:[/]")
        console.print('[dim]  {"scripts": [{"name": "Test", "command": "pytest -q"},\n'
                      '               {"name": "Setup", "command": "pip install -r requirements.txt", '
                      '"runOnWorktreeCreate": true}]}[/]\n'
                      "[dim]  (t3.json milik T3 Code juga dibaca)[/]")
        return
    if not arg:
        console.print(f"[bold]Aksi proyek[/] [dim]({rich_escape(src)})[/]:")
        for i, a in enumerate(acts, 1):
            console.print(f"  [bold]{i:>2}[/] [cyan]{rich_escape(str(a['name']))}[/]  [dim]{rich_escape(clip(str(a['command']), 90))}[/]")
        console.print("[dim]Jalankan dengan /run <nama atau nomor>; output-nya ikut dikirim ke Claude di pesan berikutnya.[/]")
        return
    act = find_action(acts, arg)
    if act is None:
        console.print(f"[yellow]Aksi {rich_escape(arg)} tidak ada.[/] Ketik /run untuk daftarnya.")
        return
    console.print(f"[dim]▶ {rich_escape(str(act['name']))}[/]")
    if getattr(ui, "gui", False):
        await asyncio.to_thread(ui.run_shell, str(act["command"]))
    else:
        ui.run_shell(str(act["command"]))
    ui.git_badge(force=True)


def run_worktree_setup(path: Path) -> None:
    """Aksi dengan runOnWorktreeCreate jalan sekali saat worktree baru dibuat (mis. install dependency)."""
    acts, src = load_actions(path)
    for a in acts:
        if not a.get("runOnWorktreeCreate"):
            continue
        console.print(f"[cyan]▶ {rich_escape(str(a['name']))}[/] [dim]({rich_escape(src)} · runOnWorktreeCreate)[/]: "
                      f"{rich_escape(str(a['command']))}")
        try:
            r = subprocess.run(shell_command(str(a["command"])), cwd=path, timeout=1800)
            if r.returncode:
                console.print(f"[yellow]⚠ {rich_escape(str(a['name']))} selesai dengan exit code {r.returncode}[/]")
        except (OSError, subprocess.SubprocessError) as e:
            console.print(f"[yellow]⚠ {rich_escape(str(a['name']))} gagal: {rich_escape(str(e))}[/]")


async def show_mcp(client: Any) -> None:
    """/mcp: server MCP yang dimuat mesin Claude Code (dari .mcp.json proyek) dan statusnya."""
    try:
        status = await asyncio.wait_for(client.get_mcp_status(), 10)
    except Exception as e:
        console.print(f"[red]✗ Gagal membaca status MCP: {rich_escape(str(e) or type(e).__name__)}[/]")
        return
    servers = [x for x in (status or {}).get("mcpServers") or [] if isinstance(x, dict)]
    if not servers:
        console.print("Belum ada server MCP di proyek ini.\n[dim]Tambahkan lewat file .mcp.json di folder proyek "
                      "(format Claude Code), lalu mulai ulang claude-code-mini.[/]")
        return
    marks = {"connected": "[green]●[/]", "failed": "[red]✗[/]", "needs-auth": "[yellow]![/]", "pending": "[yellow]…[/]",
             "disabled": "[dim]○[/]"}
    console.print("[bold]Server MCP:[/]")
    for sv in servers:
        st = str(sv.get("status") or "?")
        tools = sv.get("tools") or []
        line = f"  {marks.get(st, '[dim]?[/]')} [bold]{rich_escape(str(sv.get('name') or '?'))}[/] [dim]· {st}"
        if tools:
            line += f" · {len(tools)} tool"
        if sv.get("scope"):
            line += f" · {rich_escape(str(sv['scope']))}"
        console.print(line + "[/]")
        if sv.get("error"):
            console.print(f"      [red]{rich_escape(clip(oneline(str(sv['error'])), 300))}[/]")


async def set_effort(client: Any, ui: UI, level: str) -> bool:
    """Ganti effort di tengah sesi lewat control request "apply_flag_settings" (belum ada method-nya di SDK
    Python). Hanya untuk sesi ini: tidak ada pengaturan yang ditulis ke file. level "" = bawaan model."""
    query = getattr(client, "_query", None)
    try:
        if query is None or not hasattr(query, "_send_control_request"):
            raise RuntimeError("SDK ini belum mendukung ganti effort di tengah sesi; jalankan ulang dengan --effort")
        await asyncio.wait_for(query._send_control_request(
            {"subtype": "apply_flag_settings", "settings": {"effortLevel": level or None}}), 10)
    except Exception as e:
        console.print(f"[red]✗ Gagal mengganti effort: {rich_escape(str(e) or type(e).__name__)}[/]")
        return False
    ui.args.effort = level or None
    console.print(f"[green]✓ Effort diganti ke {level or 'bawaan model'}[/] [dim](mulai permintaan berikutnya)[/]")
    return True


async def handle_command(cmd: str, client: ClaudeSDKClient, ui: UI) -> Any:
    """Return None (selesai), "exit", "clear", "forward" (kirim ke Claude), atau ("resume", id)."""
    name, _, arg = cmd.partition(" ")
    arg = arg.strip()
    args = ui.args
    if name in ("/exit", "/quit"):
        return "exit" if confirm_drop_tasks(ui, "keluar") else None
    if name == "/clear":
        return "clear" if confirm_drop_tasks(ui, "/clear") else None
    if name == "/tasks":
        show_tasks(ui, arg)
        return None
    if name in ("/stop", "/kill"):
        await stop_tasks(client, ui, arg)
        return None
    if name == "/help":
        console.print("[bold]Perintah:[/]")
        for c, desc in LOCAL_COMMANDS.items():
            console.print(f"  [cyan]{c:<10}[/] {desc}")
        forwarded = sorted(c for c in ui.prompt.commands if c not in LOCAL_COMMANDS)
        if forwarded:
            console.print("[bold]Perintah Claude Code / proyek[/] [dim](diteruskan ke Claude)[/]:")
            console.print("  " + "  ".join(f"[cyan]{c}[/]" for c in forwarded))
        console.print(GUI_SHORTCUTS_TEXT if getattr(ui, "gui", False) else SHORTCUTS_TEXT)
    elif name == "/status":
        console.print(
            f"  📂 Folder       {ui.repo}\n"
            f"  🤖 Model        {args.model}\n"
            f"  🧠 Effort       {args.effort or 'bawaan model'}\n"
            f"  🔐 Mode         {args.mode}\n"
            f"  🔑 Auth         {ui.auth_source}\n"
            f"  🧾 Session      {ui.session_id or '(belum ada)'}\n"
            f"  ⚙️  Claude Code  {ui.cli_version or '(muncul setelah pesan pertama)'}\n"
            f"  ⧗ Background   {len(ui.running_bg())} berjalan · {len(ui.tasks)} total di sesi ini (/tasks)\n"
            f"  🎯 Goal         {goal_status_row(ui)}\n"
            f"  💰 Biaya        ${ui.cost_total:.4f}" + (f" / budget ${args.budget}" if args.budget else "")
        )
    elif name == "/copy":
        if getattr(ui, "gui", False):  # biasanya sudah ditangani browser; cadangan: browser yang menyalin
            target = copy_target(ui, arg)
            if target is not None:
                ui.hub.emit("copy", {"text": target[0], "what": target[1]})
        else:
            copy_command(ui, arg)
    elif name == "/cost":
        console.print(f"Total biaya sesi ini: [bold]${ui.cost_total:.4f}[/]"
                      + (f" [dim](budget ${args.budget})[/]" if args.budget else ""))
        show_cost_history()
    elif name == "/context":
        await show_context(client)
    elif name == "/model":
        if not arg:
            console.print(f"Model sekarang: [bold]{args.model}[/]")
            for k, v in MODEL_ALIASES.items():
                desc = model_label(v)
                console.print(f"  [cyan]{k:<7}[/] {v}" + (f" [dim]· {rich_escape(desc)}[/]" if desc else ""))
            console.print("[dim]Ganti dengan /model <alias atau id lengkap>, mis. /model sonnet[/]")
        else:
            model = MODEL_ALIASES.get(arg.lower(), arg)
            await client.set_model(model)
            args.model = model
            args.model_alias = arg.lower() if arg.lower() in MODEL_ALIASES else None
            console.print(f"[green]✓ Model diganti ke {model}[/]"
                          + (f" [dim]· {rich_escape(model_label(model))}[/]" if model_label(model) else ""))
    elif name == "/export":
        export_conversation(ui, arg)
    elif name == "/mcp":
        await show_mcp(client)
    elif name == "/effort":
        level = arg.lower()
        if not level:
            console.print(f"Effort sekarang: [bold]{args.effort or 'bawaan model'}[/]")
            console.print(f"[dim]Pilihan: {', '.join(EFFORTS)}, atau auto (bawaan model)[/]")
        elif level not in EFFORTS and level not in EFFORT_DEFAULT_WORDS:
            console.print(f"[yellow]Effort tidak dikenal: {rich_escape(arg)}.[/] Pilihan: {', '.join(EFFORTS)}, auto")
        else:
            await set_effort(client, ui, "" if level in EFFORT_DEFAULT_WORDS else level)
    elif name == "/mode":
        if arg not in MODES:
            console.print(f"Mode sekarang: [bold]{args.mode}[/]. Pilihan: {', '.join(MODES)}")
        else:
            await client.set_permission_mode(arg)
            args.mode = arg
            console.print(f"[green]✓ Mode izin diganti ke {arg}[/]")
    elif name == "/allow":
        if arg == "reset":
            ui.session_allow.clear()
            console.print("[green]✓ Izin sesi dihapus[/] [dim](aturan di .claude/settings*.json tidak diubah)[/]")
        else:
            console.print(f"[bold]Otomatis:[/] {', '.join(AUTO_TOOLS)}")
            console.print(f"[bold]Izin sesi:[/] {', '.join(sorted(ui.session_allow)) or '(belum ada)'}")
            rules = settings_rules(ui.repo)
            console.print("[bold]Aturan tersimpan:[/] " + ("\n  " + "\n  ".join(rules) if rules else "(belum ada)"))
    elif name == "/resume":
        if arg:  # /resume <session id>: dari sidebar riwayat di GUI, atau diketik langsung
            sid = arg
            if sid == ui.session_id:
                console.print("[dim]Percakapan itu sedang dibuka.[/]")
                sid = None
            elif sid not in {s.session_id for s in session_infos(ui.repo, 500)}:
                console.print(f"[yellow]Percakapan {rich_escape(clip(sid, 60))} tidak ada di folder ini.[/]")
                sid = None
        elif getattr(ui, "gui", False):
            sid = await ui.pick_session(exclude=ui.session_id)
        else:
            sid = pick_session(ui.repo, exclude=ui.session_id)
        if sid and confirm_drop_tasks(ui, "pindah percakapan"):
            return ("resume", sid)
    elif name == "/rewind":
        if not ui.checkpoints:
            console.print("[dim]Belum ada titik rewind di percakapan ini.[/]")
            return None
        recent = ui.checkpoints[-10:]
        if getattr(ui, "gui", False):
            pick = await ui.choose("Kembalikan file ke kondisi sebelum prompt:",
                                   [clip(oneline(label), 90) for _, label in reversed(recent)])
            ans = str(pick + 1) if pick is not None else ""
        else:
            console.print("[bold]Kembalikan file ke kondisi sebelum prompt:[/]")
            for i, (_, label) in enumerate(reversed(recent), 1):
                console.print(f"  [bold]{i:>2}[/] {clip(oneline(label), 90)}")
            ans = ask("Pilih nomor [dim](Enter untuk batal)[/] › ")
        if not (ans.isdigit() and 1 <= int(ans) <= len(recent)):
            return None
        idx = len(ui.checkpoints) - int(ans)
        uuid, label = ui.checkpoints[idx]
        try:
            await client.rewind_files(uuid)
        except Exception as e:
            console.print(f"[red]✗ Gagal rewind: {e}[/]")
            return None
        del ui.checkpoints[idx:]
        console.print(f"[green]✓ File dikembalikan ke kondisi sebelum:[/] {clip(oneline(label), 80)}")
        ui.pending_context.append(
            f'(Catatan: user memakai /rewind. Semua perubahan file sejak pesan "{clip(oneline(label), 120)}" '
            "sudah dibatalkan, jadi file kembali ke kondisi sebelum pesan itu.)"
        )
    elif name == "/diff":
        await diff_command(ui, arg)
    elif name == "/commit":
        await commit_command(ui, arg)
    elif name == "/pr":
        await pr_command(ui, arg)
    elif name == "/run":
        await run_action_command(ui, arg)
    elif name == "/worktree":
        worktree_command(ui, arg)
    elif name == "/goal":
        # Dikerjakan Claude Code sendiri; kita cuma menandai jawaban apa yang ditunggu lalu meneruskannya
        # lewat run_turn biasa (spinner, Esc, label /rewind ikut jalan). Jawabannya diterjemahkan di on_goal_reply.
        word = arg.lower()
        if not arg:
            ui.goal_cmd, ui.goal_why = "status", None
        elif word in GOAL_CLEAR_WORDS:
            ui.goal_cmd, ui.goal_why = "clear", None
            if ui.auto_running():  # Claude Code mengantre perintah sampai giliran yang sedang jalan selesai
                ui.interrupt_auto()
                console.print("[dim]⏹ Giliran otomatis dihentikan dulu supaya /goal clear tidak mengantre di belakangnya.[/]")
        else:
            if ui.goal:
                console.print(f"[yellow]🎯 Goal sebelumnya akan diganti:[/] {rich_escape(ui.goal_cond(ui.goal.condition))} "
                              f"[dim]({ui.goal.stats(ui.cost_total)})[/]")
            if args.mode == "plan":
                console.print("[yellow]⚠ Mode plan: Claude tidak bisa mengedit file, jadi goal ini mungkin tidak pernah "
                              "terpenuhi (pemeriksa akan menolak terus sampai batasnya).[/]")
            elif args.mode in ("default", "acceptEdits"):
                what = "edit file & command" if args.mode == "default" else "command (Bash dll.)"
                console.print(f"[yellow]⚠ Mode {args.mode}: {what} yang belum diizinkan tetap ditanya dulu, jadi goal bisa "
                              "berhenti menunggu jawabanmu — jawab 2 (jangan tanya lagi) atau pakai --yolo kalau mau "
                              "lepas tangan.[/]")
            ui.goal_cmd, ui.goal_why = "set", None
        return "forward"
    elif name in ui.prompt.commands or (ui.repo / ".claude" / "commands" / f"{name[1:]}.md").exists():
        return "forward"  # /compact, /init, /review, perintah custom dari .claude/commands, skill, dll
    elif "/" in name[1:] or "\\" in name[1:]:
        return "prompt"  # path absolut (mis. file yang diseret ke terminal) di awal pesan: kirim sebagai pesan biasa
    else:
        console.print(f"[red]Perintah tidak dikenal: {rich_escape(name)}[/]. Ketik /help")
    return None


def goal_status_row(ui: UI) -> str:
    g = ui.goal
    if not g:
        return "(tidak ada)"
    row = f"{rich_escape(clip(oneline(g.condition), 80))} · {g.checks} cek"
    if g.paused:
        row += f" · ⏸ dijeda ({g.pause_cause})"
    return row + " · detail: /goal"


async def load_commands(client: ClaudeSDKClient, ui: UI) -> None:
    """Ambil daftar slash command dari Claude Code (bawaan + .claude/commands + skill) untuk Tab & /help."""
    try:
        info = await asyncio.wait_for(client.get_server_info(), 5) or {}
    except Exception:
        return
    for c in info.get("commands", []) or []:
        name = c.get("name") if isinstance(c, dict) else c
        if name:
            desc = c.get("description", "") if isinstance(c, dict) else ""
            ui.prompt.commands.setdefault("/" + str(name).lstrip("/"), desc)
    await load_models(client, ui, info.get("models"))


async def load_models(client: Any, ui: UI, models: Any) -> None:
    """Daftar model dari mesin Claude Code: alias -> id terbaru, keterangan + harga, level effort yang didukung.
    Kalau user memilih model lewat alias dan mesin memetakannya ke id yang lebih baru, model sesi ikut diganti."""
    changed = False
    for m in models or []:
        if not isinstance(m, dict):
            continue
        alias, rid = str(m.get("value") or "").lower(), str(m.get("resolvedModel") or "")
        if not alias or alias == "default" or not rid.startswith("claude-"):
            continue
        info = {"alias": alias, "desc": str(m.get("description") or ""),
                "efforts": [e for e in m.get("supportedEffortLevels") or [] if e in EFFORTS]}
        if MODEL_ALIASES.get(alias) != rid or MODEL_INFO.get(rid) != info:
            changed = True
        MODEL_ALIASES[alias] = rid
        MODEL_INFO[rid] = info
    alias = getattr(ui.args, "model_alias", None)
    want = MODEL_ALIASES.get(alias or "")
    if want and want != ui.args.model:  # alias (mis. "fable") sekarang menunjuk model yang lebih baru
        with contextlib.suppress(Exception):
            await client.set_model(want)
            console.print(f"[dim]✻ Model {alias} sekarang {want} (sebelumnya {ui.args.model}).[/]")
            ui.args.model = want
    if changed:
        ui.models_changed()


def build_options(ui: UI, resume_id: str | None = None, continue_last: bool = False) -> ClaudeAgentOptions:
    a = ui.args
    kwargs: dict[str, Any] = dict(
        cwd=str(ui.repo),
        max_buffer_size=a.buffer_mb * 1024 * 1024,
        model=a.model,
        system_prompt={"type": "preset", "preset": "claude_code"},
        setting_sources=["project", "local"],  # baca CLAUDE.md & .claude/settings*.json milik repo
        allowed_tools=AUTO_TOOLS,
        disallowed_tools=BLOCKED_TOOLS,
        permission_mode=a.mode,
        can_use_tool=ui.can_use_tool,
        thinking={"type": "adaptive", "display": "summarized"},
        # /rewind: simpan snapshot file + kirim balik uuid tiap prompt user
        enable_file_checkpointing=True,
        extra_args={"replay-user-messages": None},
        stderr=on_cli_stderr,
    )
    with contextlib.suppress(OSError):
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        kwargs["add_dirs"] = [str(UPLOAD_DIR)]  # lampiran (GUI, atau gambar yang ditempel di terminal) boleh dibaca Claude
    if getattr(ui, "gui", False):
        kwargs["include_partial_messages"] = True  # jawaban mengalir di browser saat ditulis
    if a.effort:
        kwargs["effort"] = a.effort
    if a.budget:
        kwargs["max_budget_usd"] = a.budget
    if resume_id:
        kwargs["resume"] = resume_id  # lanjutkan percakapan yang sama (auto-recovery / --resume)
    elif continue_last:
        kwargs["continue_conversation"] = True
    return ClaudeAgentOptions(**kwargs)


def explain_error(e: Exception, buffer_mb: int) -> str:
    text = str(e) or type(e).__name__
    if "maximum buffer size" in text:
        return (
            f"Output tool terlalu besar untuk buffer ({buffer_mb} MB), mis. file/log yang sangat panjang.\n"
            "  Tips: jalankan ulang dengan --buffer-mb lebih besar, atau minta Claude membaca "
            "file per bagian / memotong output (mis. `| tail -200`)."
        )
    return text


def compose(ui: UI, prompt: str) -> str:
    """Gabungkan output '!command' / catatan yang tertunda + lampiran @file ke pesan user."""
    prompt = ui.expand_mentions(prompt)
    prompt = ui.expand_attachments(prompt, getattr(ui, "mention_files", None))
    if ui.pending_context:
        # Teks user tetap di depan supaya judul sesi (/resume) = apa yang user ketik.
        prompt += "\n\nKonteks tambahan dari user:\n" + "\n\n".join(ui.pending_context)
        ui.pending_context.clear()
    return prompt


async def session(ui: UI, resume_id: str | None, continue_last: bool = False) -> Any:
    """Satu proses Claude. Return "exit", "clear", "recover" (error), atau ("resume", id)."""
    # asyncio.run (Python 3.11+) membatalkan seluruh sesi saat Ctrl+C; kita mau perilaku klasik:
    # Ctrl+C di pertanyaan singkat = batal menjawab, saat Claude bekerja = hentikan Claude.
    # (GUI: Ctrl+C di terminal menutup GUI dengan rapi, diatur run_gui.)
    if not getattr(ui, "gui", False):
        with contextlib.suppress(ValueError):
            signal.signal(signal.SIGINT, signal.default_int_handler)
    client = ClaudeSDKClient(options=build_options(ui, resume_id, continue_last))
    reader: asyncio.Future | None = None
    try:
        try:
            await client.connect()
        except (CLINotFoundError, WrongAuthSource):
            raise
        except Exception as e:
            raise StartFailed(str(e) or type(e).__name__) from e
        ui.attach(client)
        reader = asyncio.ensure_future(pump(client, ui))
        await load_commands(client, ui)

        # Goal (/goal) hidup di proses Claude Code: dipulihkan saat --resume/-c dan saat sambung ulang
        # ke sesi yang sama; hilang kalau proses baru dimulai tanpa sesi.
        if ui.goal and not resume_id:
            console.print(f"[yellow]🎯 Goal hilang karena proses Claude dimulai ulang tanpa sesi:[/] "
                          f"{rich_escape(ui.goal_cond(ui.goal.condition))} [dim]· jalankan /goal lagi kalau masih perlu[/]")
            ui.goal = None
        elif resume_id or continue_last:
            try:
                await goal_check(client, ui, "recovered" if ui.goal else "startup")
            except WrongAuthSource:
                raise
            except Exception as e:
                ui.spin_stop()
                console.print(f"\n[red]✗ Terjadi error:[/] {explain_error(e, ui.args.buffer_mb)}")
                return "recover"

        if ui.args.print:  # mode sekali jalan (-p)
            raw = ui.args.print
            if raw.lstrip().startswith("/"):  # perintah slash dikirim apa adanya (tanpa lampiran @file)
                to_send = raw.strip()
                if to_send.lower().split() in [["/goal", w] for w in GOAL_CLEAR_ALIASES]:
                    to_send = "/goal clear"
                if to_send.split()[0] == "/goal":
                    await handle_command(to_send, client, ui)  # tandai jawaban /goal yang ditunggu + peringatan mode
            else:
                to_send = compose(ui, raw)
            await run_turn(client, ui, to_send, raw)
            main_result, main_interrupted = ui.last_result, ui.interrupted  # dicek ulang di bawah untuk exit code
            await goal_after_turn(client, ui)
            await wait_background(ui)
            if (ui.goal and not ui.goal.paused and not ui.cli_busy and ui.last_result is not None
                    and ui.last_result.num_turns > 0):  # ada giliran yang dinilai -> pastikan statusnya
                await goal_check(client, ui, "print")
            if ui.goal:  # belum selesai (dijeda / batas cek): beri tahu cara melanjutkan + exit code khusus
                console.print(f"[yellow]⏸ Goal belum selesai (dijeda):[/] {rich_escape(ui.goal_cond(ui.goal.condition))}")
                if ui.session_id:
                    console.print("[dim]Lanjutkan dengan:[/]")
                    console.print(f"  {self_command()} {quote_arg(str(ui.repo))} --resume {ui.session_id}", soft_wrap=True)
                ui.exit_code = 3
            elif ui.goal_refused or ui.goal_failed:  # ditolak / dihapus setelah error: jangan terlihat seperti sukses
                ui.exit_code = 3
            elif main_interrupted:  # Ctrl+C = 130; izin yang tak bisa ditanyakan (tanpa terminal) = gagal biasa
                ui.exit_code = 1 if ui.perm_unanswerable else 130
            elif main_result is not None and (main_result.is_error or main_result.subtype != "success"):
                ui.exit_code = 1  # error / budget habis: jangan terlihat sukses di script & CI
            elif ui.pump_error is not None:  # mesin Claude mati saat menunggu tugas background
                console.print(f"\n[red]✗ Terjadi error:[/] {explain_error(ui.pump_error, ui.args.buffer_mb)}")  # type: ignore[arg-type]
                ui.exit_code = 1
            elif getattr(ui, "auto_failed", False) or getattr(ui, "bg_timed_out", False):
                ui.exit_code = 1  # tanggapan otomatis gagal / tugas background tidak selesai: bukan sukses
            return "exit"

        prefill = ""
        while True:
            try:
                prompt = await ui.prompt.read(prefill)
            except EOFError:
                if ui.exit_confirmed or confirm_drop_tasks(ui, "keluar"):
                    console.print()
                    return "exit"
                prefill = ""
                continue
            except KeyboardInterrupt:
                prefill = ""
                if ui.auto_running():  # Ctrl+C saat Claude menanggapi tugas background -> hentikan dulu
                    ui.interrupt_auto()
                    continue
                now = time.monotonic()
                if now - ui.last_ctrl_c < 2:
                    console.print()
                    return "exit"
                ui.last_ctrl_c = now
                n = len(ui.running_bg())
                console.print("[dim](tekan Ctrl+C sekali lagi untuk keluar"
                              + (f" — {n} tugas background akan ikut berhenti" if n else "") + ")[/]")
                continue
            except WrongAuthSource:
                raise
            except Exception as e:  # mesin Claude mati saat user di prompt (dilempar lewat prompt.abort)
                console.print(f"\n[red]✗ Terjadi error:[/] {explain_error(e, ui.args.buffer_mb)}")
                return "recover"
            prefill = ""
            if ui.pump_error is not None:
                if isinstance(ui.pump_error, WrongAuthSource):
                    raise ui.pump_error
                console.print(f"\n[red]✗ Terjadi error:[/] {explain_error(ui.pump_error, ui.args.buffer_mb)}")  # type: ignore[arg-type]
                return "recover"
            if not prompt:
                continue
            if prompt == "?":
                prompt = "/help"
            if prompt.startswith("!"):
                if getattr(ui, "gui", False):  # GUI tetap responsif selama command berjalan
                    await asyncio.to_thread(ui.run_shell, prompt[1:].strip())
                else:
                    ui.run_shell(prompt[1:].strip())
                continue
            if prompt.startswith("#") and not prompt.startswith("##") and "\n" not in prompt and prompt[1:].strip():
                ui.add_memory(prompt[1:].strip())
                continue
            if ui.goal and ui.goal_auto_err and not ui.cli_busy:
                # Giliran otomatis tadi berakhir error: Claude Code mungkin sudah menghapus goal-nya. Pastikan dulu,
                # supaya giliran berikutnya tidak melaporkan "goal berakhir" seolah-olah tercapai.
                ui.goal_err, ui.goal_auto_err = ui.goal_auto_err, ""
                try:
                    await goal_check(client, ui, "auto_error")
                except WrongAuthSource:
                    raise
                except Exception as e:
                    ui.spin_stop()
                    console.print(f"\n[red]✗ Terjadi error:[/] {explain_error(e, ui.args.buffer_mb)}")
                    return "recover"
            if prompt.startswith("/"):
                if prompt.lower().split() in [["/goal", w] for w in GOAL_CLEAR_ALIASES]:
                    prompt = "/goal clear"  # padanan Indonesia -> kata yang dimengerti Claude Code
                try:
                    action = await handle_command(prompt, client, ui)
                except WrongAuthSource:
                    raise
                except Exception as e:  # mesin menolak (/mode, /model) atau argumen yang aneh: sesi tetap jalan
                    console.print(f"[red]✗ {rich_escape(prompt.split()[0])} gagal: "
                                  f"{rich_escape(clip(oneline(str(e) or type(e).__name__), 300))}[/]")
                    continue
                if action not in ("forward", "prompt"):
                    if action is not None:
                        return action
                    continue
                to_send = prompt if action == "forward" else compose(ui, prompt)  # perintah slash tetap di awal pesan
            else:
                try:
                    to_send = compose(ui, prompt)
                except Exception as e:  # lampiran yang tidak bisa dibaca dll.: pesan tidak dikirim, sesi tetap jalan
                    console.print(f"[red]✗ Pesan tidak bisa disiapkan: {rich_escape(str(e) or type(e).__name__)}[/]")
                    continue
            if ui.prompt.interactive:
                # Giliran jalan sebagai task: prompt langsung aktif lagi, jadi user bisa mengirim pesan susulan
                # atau mengantrekan perintah selagi Claude bekerja (seperti Claude Code).
                ui.turn_task = asyncio.ensure_future(turn_job(client, ui, to_send, prompt))
                continue
            try:
                await run_turn(client, ui, to_send, prompt)
                await goal_after_turn(client, ui)
            except WrongAuthSource:
                raise
            except Exception as e:  # mesin Claude crash / koneksi putus -> sambung ulang
                ui.spin_stop()
                console.print(f"\n[red]✗ Terjadi error:[/] {explain_error(e, ui.args.buffer_mb)}")
                return "recover"
            prefill = ui.keys.take_typeahead()
    finally:
        task = ui.turn_task
        if task is not None:  # keluar / /clear / /resume / recover saat giliran masih jalan
            task.cancel()
            with contextlib.suppress(BaseException):
                await task
        ui.prompt.stop()
        ui.spin_stop()
        ui.keys.stop()
        if reader is not None:
            reader.cancel()
            with contextlib.suppress(BaseException):
                await reader
        n = len(ui.running_bg())
        if n:
            console.print(f"[dim]⏹ {n} tugas background dihentikan karena proses Claude ditutup.[/]")
        try:
            await client.disconnect()
        except Exception:
            pass


def keep_awake() -> None:
    """Cegah komputer tidur (sleep) selama claude-code-mini jalan, berhenti otomatis saat keluar.
    macOS: `caffeinate -i`. Windows: SetThreadExecutionState (layar tetap boleh mati)."""
    if os.environ.get("CCMINI_NO_CAFFEINATE"):
        return
    if WINDOWS:
        with contextlib.suppress(Exception):
            import ctypes

            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        return
    if sys.platform != "darwin":
        return
    try:
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def self_command() -> str:
    """Cara menjalankan script ini lagi (untuk petunjuk --resume)."""
    if os.environ.get("CCMINI_LAUNCHER"):
        return "claude-code-mini"
    return f"{PY_CMD} {quote_arg(sys.argv[0])}"


# ---------- GUI (--gui): tampilan web lokal di browser ----------
# Server lokal (Starlette + uvicorn, sudah ikut terpasang bersama claude-agent-sdk) di 127.0.0.1. Logika giliran, izin,
# goal, tugas background, dan pesan susulan memakai UI yang sama dengan terminal; WebUI cuma mengganti tampilannya.
# Keamanan: semua request harus membawa token acak (dicetak di terminal), Host/Origin harus loopback, dan API hanya
# menerima header X-CCMini-Token, jadi halaman web lain tidak bisa menyuruh Claude menjalankan apa pun.
GUI_PORT = 8765
GUI_WIDTH = 100  # lebar (kolom) output rich yang dikirim ke browser

GUI_SHORTCUTS_TEXT = """\
[bold]Di GUI:[/]
  [cyan]Enter[/] kirim · [cyan]Shift+Enter[/] baris baru · [cyan]Esc[/] hentikan Claude · [cyan]Shift+Tab[/] ganti mode izin
  [cyan]![/][dim]command[/], [cyan]@[/][dim]path[/], [cyan]#[/][dim] catatan[/], /perintah: sama seperti di terminal ([cyan]Tab[/] melengkapi / dan @)
  Saat Claude bekerja: pesan biasa dibaca Claude setelah langkah ini; /perintah, !command, # catatan antre
  (↑ di kolom kosong = pesan terakhir) · pertanyaan izin: klik tombolnya atau tekan 1/2/3
[bold]Salin:[/] tombol salin di pojok blok kode, di jawaban Claude dan di kartu command (Bash) · atau ketik
  [cyan]/copy[/] (jawaban terakhir) / [cyan]/copy 2[/] (blok kode nomor 2)
[bold]Riwayat:[/] daftar percakapan di folder ini ada di sidebar kiri; klik salah satunya untuk melanjutkan ·
  [cyan]+ Baru[/] = percakapan baru · kotak cari di atas daftar · ✎ ganti nama · 🗑 hapus (arahkan kursor ke item) ·
  sembunyikan/tampilkan: tombol panel di kiri atas, Riwayat, atau [cyan]Ctrl+B[/] (⌘B di Mac)
[bold]Lampiran:[/] tombol 📎, seret file ke halaman, atau tempel gambar ([cyan]Ctrl+V[/]); Claude membacanya dengan Read
[bold]Notifikasi:[/] tombol 🔔 di bawah: bunyi + notifikasi saat Claude selesai atau minta izin selagi tab ini tidak dilihat
[bold]Claude bertanya:[/] klik pilihannya (tombol 1-9), ketik jawaban sendiri di Lainnya, atau Biarkan Claude memutuskan
[bold]Tema:[/] tombol bulan/matahari di bar atas: neon gelap, neon terang, atau ikuti sistem · gambar di pesan bisa diklik untuk diperbesar
[bold]Effort:[/] pilihan Effort di bar bawah (atau [cyan]/effort high[/]) · [cyan]/export[/] simpan percakapan ke file Markdown
[bold]Tugas background:[/] progres tampil di bawah · [cyan]/tasks[/] detail & log · [cyan]/stop 2[/] hentikan
[bold]Goal:[/] [cyan]/goal[/] [dim]kondisi[/] kerja terus sampai terpenuhi · [cyan]/goal[/] status · [cyan]/goal clear[/] batal
[bold]Perubahan (git):[/] tombol ⎇ branch di bar atas atau [cyan]Ctrl+Shift+G[/]: diff giliran terakhir / belum di-commit / branch ·
  klik nomor baris untuk merujuknya di pesan · tombol Commit (pesan ditulis Claude) dan Buat PR · kartu "N file berubah" tiap giliran
[bold]Aksi proyek:[/] tombol ▶ Aksi di bar bawah (script dari .claude-code-mini.json / t3.json) atau [cyan]/run[/]
[bold]Tempelan panjang:[/] teks ≥ 32 KB otomatis jadi lampiran .txt · [cyan]Ctrl+Shift+V[/] = tempel langsung
"""

GUI_HTML = r'''<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>claude-code-mini</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext x='50' y='78' font-size='90' text-anchor='middle' fill='%2300e5ff'%3E%E2%9C%BB%3C/text%3E%3C/svg%3E">
<script>(function(){try{var t=localStorage.getItem("ccmini.theme")||"dark";if(t==="auto")t=matchMedia("(prefers-color-scheme: light)").matches?"light":"dark";document.documentElement.dataset.theme=t==="light"?"light":"dark";}catch(e){document.documentElement.dataset.theme="dark";}})();</script>
<style>
:root {
  color-scheme: dark;
  --bg:#06070d; --panel:#0c0e19; --raised:#121526; --hover:#191d33; --text:#e8ebff; --muted:#9aa2cc; --faint:#646c98;
  --border:#1f2440; --border2:#2d3458; --accent:#00e5ff; --accent2:#ff2bd6; --accent3:#8b5cff; --lime:#b8ff3c;
  --accent-fg:#04060c; --accent-soft:rgba(0,229,255,.09); --accent-line:rgba(0,229,255,.5);
  --user-a:rgba(139,92,255,.22); --user-b:rgba(255,43,214,.13); --user-line:rgba(160,120,255,.45); --user:rgba(139,92,255,.14);
  --code:#090b14; --ok:#3dffa0; --err:#ff5577; --warn:#ffd24a; --link:#62d0ff;
  --grad:linear-gradient(120deg,#00e5ff 0%,#8b5cff 52%,#ff2bd6 100%);
  --glow:0 0 0 1px rgba(0,229,255,.4), 0 0 22px rgba(0,229,255,.18);
  --glow2:0 0 0 1px rgba(255,43,214,.45), 0 0 22px rgba(255,43,214,.18);
  --halo-a:rgba(0,229,255,.075); --halo-b:rgba(255,43,214,.07); --glass:rgba(12,14,25,.82);
  --shadow:0 10px 34px rgba(0,0,0,.5);
  --c0:#e8ebff; --c1:#ff5577; --c2:#3dffa0; --c3:#ffd24a; --c4:#62a8ff; --c5:#c58bff; --c6:#4ff0ff; --c7:#b7bde0; --c8:#7c84ad; --c9:#ff7f98; --c10:#7dffc0; --c11:#ffe27d; --c12:#8fc2ff; --c13:#dcb0ff; --c14:#8ff6ff; --c15:#ffffff;
  --mono: "JetBrains Mono", "Fira Code", ui-monospace, "SF Mono", SFMono-Regular, Menlo, "Cascadia Mono", Consolas, "Liberation Mono", monospace;
  --sans: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
}
:root[data-theme="light"] {
  color-scheme: light;
  --bg:#f3f4fb; --panel:#ffffff; --raised:#f6f6fd; --hover:#eceefb; --text:#14162b; --muted:#565c85; --faint:#8a90b4;
  --border:#dde0f1; --border2:#c6cbe6; --accent:#6a2cff; --accent2:#e6007e; --accent3:#0096c7; --lime:#3f9d00;
  --accent-fg:#ffffff; --accent-soft:rgba(106,44,255,.08); --accent-line:rgba(106,44,255,.5);
  --user-a:rgba(106,44,255,.11); --user-b:rgba(230,0,126,.07); --user-line:rgba(106,44,255,.32); --user:rgba(106,44,255,.08);
  --code:#eff0fa; --ok:#00875a; --err:#d61f4b; --warn:#a96a00; --link:#2457e6;
  --grad:linear-gradient(120deg,#0096c7 0%,#6a2cff 50%,#e6007e 100%);
  --glow:0 0 0 1px rgba(106,44,255,.38), 0 4px 18px rgba(106,44,255,.16);
  --glow2:0 0 0 1px rgba(230,0,126,.4), 0 4px 18px rgba(230,0,126,.14);
  --halo-a:rgba(0,150,199,.10); --halo-b:rgba(230,0,126,.07); --glass:rgba(255,255,255,.86);
  --shadow:0 8px 26px rgba(40,44,90,.12);
  --c0:#14162b; --c1:#d61f4b; --c2:#00875a; --c3:#a96a00; --c4:#2457e6; --c5:#8a2be2; --c6:#0087a8; --c7:#565c85; --c8:#8a90b4; --c9:#ef3a63; --c10:#12a06e; --c11:#c07d00; --c12:#3b6fe0; --c13:#a44fe8; --c14:#0aa2c0; --c15:#14162b;
}
* { box-sizing: border-box; }
html, body { height: 100%; margin: 0; }
body { color: var(--text); font: 15px/1.6 var(--sans); display: flex; flex-direction: column; -webkit-font-smoothing: antialiased;
  background: radial-gradient(900px 520px at 8% -12%, var(--halo-a), transparent 62%),
              radial-gradient(900px 620px at 104% 112%, var(--halo-b), transparent 60%), var(--bg);
  background-attachment: fixed; }
::selection { background: color-mix(in srgb, var(--accent3) 45%, transparent); color: var(--text); }
* { scrollbar-width: thin; scrollbar-color: var(--border2) transparent; }
::-webkit-scrollbar { width: 10px; height: 10px; } ::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--border2); border-radius: 999px; border: 2px solid transparent; background-clip: content-box; }
::-webkit-scrollbar-thumb:hover { background: var(--faint); background-clip: content-box; }
header { position: relative; display: flex; align-items: center; gap: 12px; padding: 9px 16px; background: var(--glass);
  backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); border-bottom: 1px solid var(--border); flex-wrap: wrap; z-index: 6; }
header::after { content: ""; position: absolute; left: 0; right: 0; bottom: -1px; height: 1px; background: var(--grad); opacity: .55; }
.brand { font-weight: 700; letter-spacing: -.01em; display: flex; align-items: center; gap: 8px; white-space: nowrap; }
.brand .star { font-size: 20px; line-height: 1; color: var(--accent); text-shadow: 0 0 14px var(--accent-line); }
.brand .name { background: var(--grad); -webkit-background-clip: text; background-clip: text; color: transparent; }
.repo { color: var(--muted); font: 12.5px var(--mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; flex: 1; }
.actions { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
button { font: inherit; font-size: 13px; border: 1px solid var(--border2); background: var(--raised); color: var(--text);
  border-radius: 10px; padding: 5px 12px; cursor: pointer; transition: border-color .15s, box-shadow .15s, background .15s, color .15s, transform .08s; }
button:hover:not(:disabled) { border-color: var(--accent-line); box-shadow: 0 0 14px var(--accent-soft); }
button:active:not(:disabled) { transform: translateY(1px); }
button:disabled { opacity: .5; cursor: default; }
button:focus-visible, select:focus-visible, textarea:focus-visible, input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
button.primary { background: var(--grad); color: var(--accent-fg); border-color: transparent; font-weight: 700; box-shadow: 0 0 18px var(--accent-soft); }
button.primary:hover:not(:disabled) { border-color: transparent; box-shadow: var(--glow); filter: brightness(1.06); }
button.danger { color: var(--err); }
button.danger:hover:not(:disabled) { border-color: var(--err); box-shadow: 0 0 14px color-mix(in srgb, var(--err) 22%, transparent); }
.actions button { display: inline-flex; align-items: center; gap: 6px; }
.actions button svg { width: 15px; height: 15px; flex: none; }
main { flex: 1; overflow-y: auto; position: relative; scroll-behavior: smooth; }
#chat { max-width: 940px; margin: 0 auto; padding: 22px 16px 30px; display: flex; flex-direction: column; gap: 12px; transition: opacity .18s ease; }
#chat > * { animation: rise .2s ease both; }
@keyframes rise { from { opacity: 0; transform: translateY(6px); } }
/* pindah percakapan: lembar lama meredup, lembar baru masuk dengan halus */
#chat.switching { opacity: .35; pointer-events: none; }
.convtitle { display: flex; align-items: center; gap: 12px; color: var(--faint); font-size: 12.5px; margin: 2px 0 6px; }
.convtitle::before, .convtitle::after { content: ""; flex: 1; height: 1px; background: linear-gradient(90deg, transparent, var(--border2)); }
.convtitle::after { background: linear-gradient(270deg, transparent, var(--border2)); }
.convtitle span { max-width: 70%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* layar kosong: sambutan + saran pembuka */
.empty { color: var(--muted); text-align: center; margin: 9vh auto 0; max-width: 660px; line-height: 1.7; }
.empty .big { font-size: 46px; line-height: 1; color: var(--accent); text-shadow: 0 0 26px var(--accent-line), 0 0 60px var(--halo-b); animation: pulse 3.2s ease-in-out infinite; }
@keyframes pulse { 50% { text-shadow: 0 0 34px var(--accent-line), 0 0 80px var(--accent2); } }
.empty h2 { margin: 14px 0 2px; font-size: 24px; letter-spacing: -.02em; font-weight: 700; background: var(--grad);
  -webkit-background-clip: text; background-clip: text; color: transparent; }
.empty p { margin: 0 0 16px; }
.empty .ideas { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; text-align: left; }
.empty .ideas button { display: flex; flex-direction: column; gap: 2px; text-align: left; padding: 10px 13px; border-radius: 14px;
  background: var(--panel); border-color: var(--border); }
.empty .ideas button:hover { border-color: var(--accent-line); box-shadow: var(--glow); }
.empty .ideas b { font-size: 13.5px; font-weight: 600; color: var(--text); }
.empty .ideas span { font-size: 12.5px; color: var(--muted); line-height: 1.45; }
.empty small { display: block; margin-top: 16px; color: var(--faint); font-size: 12.5px; }
.empty kbd, .hintkeys kbd { font: 11.5px var(--mono); padding: 1px 6px; border-radius: 6px; border: 1px solid var(--border2); background: var(--raised); color: var(--muted); }
.user { align-self: flex-end; max-width: 85%; border-radius: 16px 16px 4px 16px; padding: 9px 14px; white-space: pre-wrap; overflow-wrap: anywhere;
  background: linear-gradient(135deg, var(--user-a), var(--user-b)); border: 1px solid var(--user-line); }
.md { overflow-wrap: anywhere; }
.md > :first-child { margin-top: 0; } .md > :last-child { margin-bottom: 0; }
.md h1, .md h2, .md h3 { letter-spacing: -.01em; line-height: 1.3; }
.md pre { background: var(--code); padding: 11px 13px; border-radius: 12px; overflow: auto; font: 13px/1.55 var(--mono); border: 1px solid var(--border); }
.md code { font: 13px var(--mono); background: var(--accent-soft); color: var(--accent); padding: 1px 6px; border-radius: 6px; }
.md pre code { background: none; padding: 0; color: inherit; }
.md table { border-collapse: collapse; display: block; overflow-x: auto; }
.md th, .md td { border: 1px solid var(--border2); padding: 5px 10px; }
.md th { background: var(--raised); }
.md a { color: var(--link); text-underline-offset: 3px; }
.md blockquote { margin: 0; padding: 2px 0 2px 14px; border-left: 3px solid var(--accent3); color: var(--muted); }
.md hr { border: 0; height: 1px; background: var(--border2); }
/* tombol salin: blok kode, jawaban Claude, command di kartu Bash */
.codewrap { position: relative; }
.codewrap > pre { padding-right: 48px; }
.cpy { position: relative; display: inline-flex; align-items: center; justify-content: center; flex: none;
  width: 30px; height: 30px; padding: 0; border-radius: 9px; color: var(--muted); background: var(--raised); }
.cpy svg { width: 16px; height: 16px; }
.cpy:hover:not(:disabled) { color: var(--accent); }
.cpy.ok { color: var(--ok); border-color: var(--ok); } .cpy.fail { color: var(--err); }
.cpy:hover::after, .cpy:focus-visible::after, .cpy.ok::after, .cpy.fail::after {
  content: attr(data-tip); position: absolute; bottom: calc(100% + 6px); right: 0; z-index: 5; white-space: nowrap;
  background: var(--panel); color: var(--text); border: 1px solid var(--border2); border-radius: 8px; padding: 2px 9px;
  font: 12.5px/1.6 var(--sans); box-shadow: var(--shadow); pointer-events: none; }
.codewrap > .cpy { position: absolute; top: 7px; right: 7px; opacity: .75; }
.codewrap:hover > .cpy, .codewrap > .cpy:focus-visible, .codewrap > .cpy.ok { opacity: 1; }
.reply { display: flex; flex-direction: column; gap: 4px; }
.reply .acts { display: flex; gap: 6px; opacity: .45; transition: opacity .15s; }
.reply:hover .acts, .reply .acts:focus-within { opacity: 1; }
.reply .acts .cpy { width: 26px; height: 26px; border-color: transparent; background: none; }
.reply .acts .cpy:hover { border-color: var(--border2); background: var(--raised); }
.reply .acts .cpy::after { right: auto; left: 0; }
.tool .head .cpy { margin-left: auto; align-self: center; width: 26px; height: 26px; opacity: 0; }
.tool:hover .head .cpy, .tool .head .cpy:focus-visible, .tool .head .cpy.ok { opacity: 1; }
.tool .head .cpy::after { bottom: auto; top: 50%; right: calc(100% + 6px); transform: translateY(-50%); }
@media (hover: none) { .tool .head .cpy, .reply .acts, .codewrap > .cpy { opacity: 1; } }
.toast { position: fixed; left: 50%; bottom: 160px; transform: translate(-50%, 8px); z-index: 50; pointer-events: none;
  background: var(--panel); color: var(--text); border: 1px solid var(--accent-line); box-shadow: var(--glow);
  padding: 7px 16px; border-radius: 999px; font-size: 13px; opacity: 0; transition: opacity .2s, transform .2s; }
.toast.on { opacity: 1; transform: translate(-50%, 0); }
/* sidebar riwayat obrolan */
#body { flex: 1; display: flex; min-height: 0; }
#pane { flex: 1; display: flex; flex-direction: column; min-width: 0; position: relative; }
#side { display: flex; width: 0; flex: none; min-height: 0; overflow: hidden; background: var(--glass);
  border-right: 0 solid var(--border); transition: width .22s ease; }
body.side-open #side { width: 272px; border-right-width: 1px; }
body.no-anim #side { transition: none; }
.side-inner { width: 272px; flex: none; display: flex; flex-direction: column; min-height: 0; }
.side-head { display: flex; align-items: center; gap: 6px; padding: 12px 8px 8px 14px;
  font-size: 12px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--faint); }
.side-head .grow { flex: 1; }
.side-head button { font-size: 12.5px; padding: 3px 10px; text-transform: none; letter-spacing: 0; font-weight: 500; }
.side-head .iconbtn { padding: 0; width: 28px; height: 28px; }
.iconbtn { display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px; padding: 0;
  border-color: transparent; background: none; color: var(--muted); flex: none; border-radius: 10px; }
.iconbtn:hover:not(:disabled) { color: var(--accent); background: var(--accent-soft); border-color: transparent; box-shadow: none; }
.iconbtn svg { width: 18px; height: 18px; }
#sidetoggle[aria-pressed="true"] { color: var(--accent); }
#sessions { flex: 1; overflow-y: auto; padding: 2px 8px 14px; display: flex; flex-direction: column; gap: 2px; }
.sess-group { font-size: 11px; font-weight: 700; letter-spacing: .07em; text-transform: uppercase; color: var(--faint); padding: 10px 8px 3px; }
.sess { display: flex; align-items: center; border-radius: 10px; border: 1px solid transparent; transition: background .12s, border-color .12s; }
.sess:hover { background: var(--hover); }
.sess .open { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; text-align: left; background: none;
  border: 1px solid transparent; border-radius: 10px; padding: 7px 4px 7px 10px; box-shadow: none; }
.sess .open:hover:not(:disabled) { border-color: transparent; box-shadow: none; }
.sess .acts { display: flex; padding-right: 4px; opacity: 0; transition: opacity .12s; }
.sess:hover .acts, .sess:focus-within .acts { opacity: 1; }
.sess .acts .iconbtn { width: 26px; height: 26px; }
.sess .acts .iconbtn svg { width: 15px; height: 15px; }
.sess .acts .del:hover:not(:disabled) { color: var(--err); background: color-mix(in srgb, var(--err) 12%, transparent); }
.sess .rename { flex: 1; min-width: 0; margin: 4px 6px; font: 14px var(--sans); padding: 4px 8px; border-radius: 8px;
  border: 1px solid var(--accent); background: var(--bg); color: var(--text); box-shadow: var(--glow); }
#sesssearch { margin: 0 10px 6px; padding: 7px 11px; border: 1px solid var(--border2); border-radius: 10px;
  background: var(--bg); color: var(--text); font: 13px var(--sans); transition: border-color .15s, box-shadow .15s; }
#sesssearch:focus { outline: none; border-color: var(--accent-line); box-shadow: var(--glow); }
@media (hover: none) { .sess .acts { opacity: 1; } }
.sess.on { background: var(--accent-soft); border-color: var(--accent-line); box-shadow: inset 3px 0 0 var(--accent), 0 0 16px var(--accent-soft); }
.sess.on .t { font-weight: 600; }
.sess .t { font-size: 13.5px; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sess .w { font-size: 11.5px; color: var(--faint); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sess-empty { color: var(--faint); font-size: 13px; padding: 8px 10px; }
#histbtn[aria-pressed="true"], #gitbtn[aria-pressed="true"] { background: var(--accent-soft); border-color: var(--accent-line); color: var(--accent); }
/* panel Perubahan (diff per giliran / belum di-commit / branch), diadopsi dari T3 Code */
#gitbtn span { font-family: var(--mono); font-size: 12px; max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
#gitbtn.dirty { border-color: color-mix(in srgb, var(--warn) 55%, transparent); }
#changes { display: flex; width: 0; flex: none; min-height: 0; overflow: hidden; background: var(--glass);
  border-left: 0 solid var(--border); transition: width .22s ease; }
body.chg-open #changes { width: min(600px, 48vw); border-left-width: 1px; }
.chg-inner { width: min(600px, 48vw); flex: none; display: flex; flex-direction: column; min-height: 0; }
.chg-tabs { display: flex; gap: 5px; padding: 0 12px 8px; flex-wrap: wrap; }
.chg-tabs button { font-size: 12.5px; padding: 3px 11px; }
.chg-tabs button.on { background: var(--accent-soft); border-color: var(--accent-line); color: var(--accent); }
.chg-sum { padding: 0 14px 8px; font-size: 12.5px; color: var(--muted); font-family: var(--mono); }
.chg-sum .add, .df .add, .changes-card .add { color: var(--ok); }
.chg-sum .del, .df .del, .changes-card .del { color: var(--err); }
#chglist { flex: 1; overflow: auto; padding: 0 12px 12px; display: flex; flex-direction: column; gap: 8px; }
.df { border: 1px solid var(--border); border-radius: 12px; background: var(--panel); overflow: hidden; flex: none; }
.df > summary { display: flex; gap: 8px; align-items: center; padding: 7px 11px; cursor: pointer; font: 12.5px var(--mono); list-style: none; }
.df > summary::-webkit-details-marker { display: none; }
.df > summary:hover { background: var(--hover); }
.df .st { font-weight: 700; width: 12px; flex: none; }
.st.A { color: var(--ok); } .st.D { color: var(--err); } .st.M, .st.T { color: var(--warn); }
.df .p { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dl { font: 12px/1.55 var(--mono); overflow-x: auto; background: var(--code); border-top: 1px solid var(--border); }
.dl > div { display: flex; white-space: pre; min-width: max-content; }
.dl .n { width: 46px; flex: none; text-align: right; padding-right: 9px; color: var(--faint); user-select: none; cursor: pointer; }
.dl .n:hover { color: var(--accent); text-decoration: underline; }
.dl .c { padding-right: 12px; }
.dl .a { background: color-mix(in srgb, var(--ok) 13%, transparent); }
.dl .r { background: color-mix(in srgb, var(--err) 13%, transparent); }
.dl .h { color: var(--c6); background: var(--accent-soft); }
.dl .h .n { cursor: default; }
.chg-empty { color: var(--faint); padding: 10px 14px; font-size: 13px; }
.chg-hint { color: var(--faint); font-size: 11.5px; padding: 4px 14px 0; }
.chg-foot { display: flex; gap: 6px; padding: 10px 12px 12px; flex-wrap: wrap; }
.changes-card { border: 1px solid var(--border); border-left: 3px solid var(--accent3); background: var(--panel); border-radius: 12px;
  padding: 8px 12px; display: flex; gap: 10px; align-items: center; flex-wrap: wrap; font-size: 13.5px; }
.changes-card .files { color: var(--muted); font: 12px var(--mono); flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.changes-card button { font-size: 12.5px; padding: 3px 10px; }
.menu { position: fixed; z-index: 50; min-width: 220px; max-width: 420px; max-height: 60vh; overflow: auto; background: var(--panel);
  border: 1px solid var(--border2); border-radius: 12px; box-shadow: var(--shadow); padding: 5px; display: flex; flex-direction: column; gap: 2px; }
.menu[hidden] { display: none; }
.menu button { text-align: left; border-color: transparent; background: none; display: flex; flex-direction: column; gap: 0; padding: 6px 10px; }
.menu button:hover:not(:disabled) { background: var(--hover); box-shadow: none; }
.menu button small { color: var(--faint); font: 11.5px var(--mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.menu .menu-note { color: var(--faint); font-size: 12px; padding: 6px 10px; }
@media (max-width: 859px) {
  #changes, body.chg-open #changes { position: fixed; z-index: 40; top: 0; bottom: 0; right: 0; width: min(600px, 96vw);
    transform: translateX(102%); transition: transform .22s ease; border-left-width: 1px; background: var(--panel); }
  body.chg-open #changes { transform: none; box-shadow: 0 0 40px rgba(0,0,0,.5); }
  .chg-inner { width: 100%; }
}
@media (max-width: 859px) {  /* layar sempit: sidebar menggeser masuk di atas halaman */
  #side, body.side-open #side { position: fixed; z-index: 40; top: 0; bottom: 0; left: 0; width: min(300px, 86vw);
    transform: translateX(-102%); transition: transform .22s ease; border-right-width: 1px; background: var(--panel); }
  body.side-open #side { transform: none; box-shadow: 0 0 40px rgba(0,0,0,.5); }
  .side-inner { width: 100%; }
}
details.thinking { color: var(--muted); font-style: italic; font-size: 14px; border-left: 2px solid var(--accent3); padding-left: 10px; }
details.thinking summary { cursor: pointer; }
details.thinking div { white-space: pre-wrap; padding: 4px 0 0 8px; }
.tool { position: relative; border: 1px solid var(--border); background: var(--panel); border-radius: 14px; box-shadow: var(--shadow); overflow: hidden; }
.tool::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 3px; background: var(--ok); opacity: .85; }
.tool.nested { margin-left: 28px; } .tool.nested::before { background: var(--c5); }
.tool.err::before { background: var(--err); }
.tool.run { border-color: var(--accent-line); box-shadow: 0 0 20px var(--accent-soft); }
.tool.run::before { background: var(--grad); background-size: 100% 300%; animation: flow 1.6s linear infinite; }
@keyframes flow { to { background-position: 0 300%; } }
.tool .head { display: flex; gap: 8px; align-items: baseline; padding: 8px 12px 8px 15px; font-size: 14px; }
.tool .dot { color: var(--ok); text-shadow: 0 0 8px currentColor; } .tool.nested .dot { color: var(--c5); } .tool.err .dot { color: var(--err); }
.tool.run .dot { color: var(--accent); animation: blink 1.2s infinite; }
.tool .name { font-weight: 650; white-space: nowrap; }
.tool .sum { font-family: var(--mono); font-size: 12.5px; color: var(--muted); overflow-wrap: anywhere; }
.tool pre, pre.log, .ask pre { margin: 0; font: 12.5px/1.5 var(--mono); white-space: pre-wrap; overflow-wrap: anywhere; }
.tool .detail { padding: 0 12px 9px 33px; }
.tool .result { border-top: 1px dashed var(--border2); padding: 7px 12px 9px 33px; color: var(--muted); }
.tool .result.err { color: var(--err); }
.tool details summary { cursor: pointer; font-size: 12px; color: var(--accent); margin-top: 4px; }
.tool details pre { max-height: 360px; overflow: auto; background: var(--code); padding: 9px; border-radius: 9px; margin-top: 5px; color: var(--text); border: 1px solid var(--border); }
pre.log { padding: 0 2px; color: var(--muted); }
.ask { border: 1px solid var(--accent2); background: var(--panel); border-radius: 16px; padding: 14px 16px; box-shadow: var(--glow2); }
.ask.questions { border-color: var(--accent); box-shadow: var(--glow); }
.ask .title { font-weight: 700; margin-bottom: 9px; letter-spacing: -.01em; }
.ask .body { background: var(--code); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; margin: 0 0 11px; max-height: 50vh; overflow: auto; }
.ask .opts { display: flex; flex-direction: column; gap: 7px; }
.ask .opts button { text-align: left; padding: 8px 13px; display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; border-radius: 11px; }
.ask .opts kbd { font: 11.5px var(--mono); color: var(--accent); border: 1px solid var(--border2); border-radius: 6px; padding: 0 6px; background: var(--bg); }
.ask .opts small { color: var(--muted); }
.ask .opts button.chosen { border-color: var(--accent); background: var(--accent-soft); opacity: 1; box-shadow: 0 0 14px var(--accent-soft); }
.ask .opts button:focus-visible { outline: none; border-color: var(--accent); background: var(--hover); box-shadow: var(--glow); }
.ask .keyhint { font-size: 11.5px; color: var(--faint); margin-top: 7px; }
.ask.done { border-color: var(--border); box-shadow: none; }
.ask.done .opts button:not(.chosen) { display: none; }
.ask .reason { display: flex; gap: 6px; margin-top: 9px; }
.ask .reason input, .ask .q .other { flex: 1; font: inherit; font-size: 14px; padding: 7px 11px; border-radius: 10px; border: 1px solid var(--border2);
  background: var(--bg); color: var(--text); min-width: 0; }
.ask .reason input:focus, .ask .q .other:focus { outline: none; border-color: var(--accent-line); box-shadow: var(--glow); }
.ask .q { margin: 2px 0 13px; }
.ask .q .qhead { display: flex; gap: 8px; align-items: baseline; margin-bottom: 7px; flex-wrap: wrap; }
.ask .q .chip { font-size: 10.5px; font-weight: 700; text-transform: uppercase; letter-spacing: .06em; color: var(--accent); border: 1px solid var(--accent-line);
  border-radius: 999px; padding: 1px 8px; background: var(--accent-soft); max-width: none; }
.ask .q .multi { font-size: 12px; color: var(--muted); }
.ask .q .opts button .tick { width: 14px; display: inline-block; color: var(--accent); font-weight: 700; }
.ask .q .opts button:not(.chosen) .tick { visibility: hidden; }
.ask .q .other { width: 100%; margin-top: 3px; }
.ask .qactions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.ask .qactions .hint { font-size: 12px; color: var(--muted); }
.ask.done .q .other, .ask.done .qactions, .ask.done .q .multi { display: none; }
.answer { font-size: 13px; color: var(--muted); margin-top: 6px; }
.banner { background: var(--accent-soft); color: var(--text); border-bottom: 1px solid var(--accent-line); padding: 8px 16px; font-size: 14px; text-align: center; }
.banner.err { color: var(--err); background: color-mix(in srgb, var(--err) 10%, transparent); border-bottom-color: var(--err); }
#tobottom { position: absolute; right: 22px; bottom: calc(100% + 12px); z-index: 5; width: 38px; height: 38px; padding: 0; border-radius: 50%;
  display: inline-flex; align-items: center; justify-content: center; background: var(--panel); color: var(--accent);
  border-color: var(--accent-line); box-shadow: var(--glow); }
#tobottom svg { width: 18px; height: 18px; }
#tobottom.new::after { content: ""; position: absolute; top: 3px; right: 3px; width: 9px; height: 9px; border-radius: 50%; background: var(--accent2); box-shadow: 0 0 10px var(--accent2); }
#dockwrap { position: relative; }
#dock { background: var(--glass); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); border-top: 1px solid var(--border); }
#dock .inner { max-width: 940px; margin: 0 auto; padding: 9px 16px 10px; }
#working { display: flex; align-items: center; gap: 10px; padding: 1px 2px 8px; }
#working .spin { width: 15px; height: 15px; border-radius: 50%; flex: none; animation: spin .9s linear infinite;
  background: conic-gradient(from 0deg, transparent 10%, var(--accent), var(--accent3), var(--accent2));
  -webkit-mask: radial-gradient(farthest-side, transparent calc(100% - 3px), #000 calc(100% - 2.5px)); mask: radial-gradient(farthest-side, transparent calc(100% - 3px), #000 calc(100% - 2.5px)); }
#working .txt { flex: 1; min-width: 0; font: 12.5px var(--mono); color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
#working button { padding: 3px 11px; }
.rows { font: 12.5px/1.5 var(--mono); color: var(--muted); padding: 0 2px 6px; }
.rows:empty { display: none; }
.rows div { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.composer { position: relative; display: flex; gap: 6px; align-items: flex-end; padding: 6px 6px 6px 4px; border-radius: 18px;
  background: var(--panel); border: 1px solid var(--border2); transition: border-color .15s, box-shadow .15s; }
.composer:focus-within { border-color: var(--accent-line); box-shadow: var(--glow); }
#attach { height: 40px; width: 38px; }
#attach svg { width: 20px; height: 20px; }
#chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 0 2px 8px; }
#chips:empty { display: none; }
.chip { display: inline-flex; align-items: center; gap: 6px; max-width: 280px; padding: 3px 3px 3px 7px; font-size: 12.5px;
  border: 1px solid var(--border2); border-radius: 10px; background: var(--raised); }
.chip img { width: 30px; height: 30px; object-fit: cover; border-radius: 6px; }
.chip .n { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chip.busy { opacity: .6; } .chip.err { border-color: var(--err); color: var(--err); }
.chip button { border: 0; background: none; padding: 0 5px; color: var(--muted); font-size: 15px; box-shadow: none; }
.chip button:hover:not(:disabled) { color: var(--err); box-shadow: none; }
.user .att { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 7px; }
.user .att span { font-size: 12.5px; padding: 2px 9px; border-radius: 8px; background: var(--bg); border: 1px solid var(--border2); }
.user .att img { display: block; max-width: 220px; max-height: 160px; border-radius: 10px; border: 1px solid var(--user-line); cursor: zoom-in; object-fit: cover; }
#lightbox { position: fixed; inset: 0; z-index: 70; display: none; align-items: center; justify-content: center; padding: 24px;
  background: rgba(3,4,9,.86); cursor: zoom-out; }
#lightbox.on { display: flex; }
#lightbox img { max-width: 100%; max-height: 100%; border-radius: 12px; box-shadow: var(--glow); }
#drop { position: fixed; inset: 0; z-index: 60; display: none; align-items: center; justify-content: center;
  background: rgba(3,4,9,.6); color: #fff; font-size: 18px; font-weight: 600; pointer-events: none; }
#drop div { padding: 22px 30px; border: 2px dashed var(--accent); border-radius: 18px; box-shadow: var(--glow); background: rgba(0,229,255,.06); }
body.dragging #drop { display: flex; }
.reply.draft .md::after { content: "▍"; color: var(--accent); text-shadow: 0 0 10px var(--accent); animation: caret 1s steps(2, start) infinite; }
@keyframes caret { to { visibility: hidden; } }
.notice { display: flex; align-items: center; justify-content: center; gap: 10px; padding: 6px 16px; font-size: 13.5px;
  background: var(--accent-soft); border-bottom: 1px solid var(--accent-line); }
.notice[hidden] { display: none; }
.notice .cpy { width: 26px; height: 26px; }
#notifybtn, #themebtn { width: 28px; height: 28px; } #notifybtn svg, #themebtn svg { width: 16px; height: 16px; }
#notifybtn.off { color: var(--faint); }
textarea { flex: 1; resize: none; font: 15px/1.5 var(--sans); padding: 9px 8px; border: 0; background: none; color: var(--text);
  max-height: 40vh; min-height: 40px; }
textarea:focus, textarea:focus-visible { outline: none; }
textarea::placeholder, input::placeholder { color: var(--faint); }
#send { height: 40px; width: 44px; padding: 0; border-radius: 13px; display: inline-flex; align-items: center; justify-content: center; }
#send svg { width: 19px; height: 19px; }
#sugg { position: absolute; left: 0; right: 0; bottom: 100%; margin-bottom: 8px; background: var(--panel); border: 1px solid var(--border2);
  border-radius: 14px; box-shadow: var(--shadow); max-height: 280px; overflow: auto; z-index: 5; padding: 4px; }
#sugg div { padding: 6px 10px; font: 13px var(--mono); cursor: pointer; display: flex; gap: 14px; border-radius: 9px; }
#sugg div span { color: var(--muted); font-family: var(--sans); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
#sugg div.on { background: var(--accent-soft); color: var(--accent); }
footer { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; font-size: 12px; color: var(--muted); padding: 8px 2px 0; }
footer label { display: inline-flex; align-items: center; gap: 6px; }
footer select { font: inherit; font-size: 12px; background: var(--raised); color: var(--text); border: 1px solid var(--border2); border-radius: 999px;
  padding: 3px 8px; max-width: 230px; cursor: pointer; transition: border-color .15s, box-shadow .15s; }
footer select:hover { border-color: var(--accent-line); }
footer select.yolo { color: var(--err); font-weight: 700; border-color: var(--err); }
footer .pill { display: inline-flex; align-items: center; gap: 6px; padding: 2px 9px; border-radius: 999px; border: 1px solid var(--border); background: var(--raised); font-family: var(--mono); font-size: 11.5px; }
footer .pill:empty { display: none; }
#ctx { position: relative; overflow: hidden; }
#ctx::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: calc(var(--pct, 0) * 1%); background: var(--accent-soft); border-right: 1px solid var(--accent-line); }
#ctx.high::before { background: color-mix(in srgb, var(--err) 18%, transparent); border-right-color: var(--err); }
#goal { color: var(--accent); }
footer .fstat { display: inline-flex; align-items: center; gap: 6px 8px; flex-wrap: wrap; margin-left: auto; }  /* pindah baris bersama-sama */
#mode { max-width: 170px; } #effort { max-width: 150px; }
#conn { display: inline-flex; align-items: center; gap: 6px; }
#conn::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 9px var(--ok); }
#conn.lost::before { background: var(--err); box-shadow: 0 0 9px var(--err); }
[hidden] { display: none !important; }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes blink { 50% { opacity: .3; } }
.b { font-weight: 600; } .d { opacity: .62; } .i { font-style: italic; } .u { text-decoration: underline; } .s { text-decoration: line-through; }
.c0{color:var(--c0)}.c1{color:var(--c1)}.c2{color:var(--c2)}.c3{color:var(--c3)}.c4{color:var(--c4)}.c5{color:var(--c5)}.c6{color:var(--c6)}.c7{color:var(--c7)}.c8{color:var(--c8)}.c9{color:var(--c9)}.c10{color:var(--c10)}.c11{color:var(--c11)}.c12{color:var(--c12)}.c13{color:var(--c13)}.c14{color:var(--c14)}.c15{color:var(--c15)}.bg0{background:var(--c0)}.bg1{background:var(--c1)}.bg2{background:var(--c2)}.bg3{background:var(--c3)}.bg4{background:var(--c4)}.bg5{background:var(--c5)}.bg6{background:var(--c6)}.bg7{background:var(--c7)}.bg8{background:var(--c8)}.bg9{background:var(--c9)}.bg10{background:var(--c10)}.bg11{background:var(--c11)}.bg12{background:var(--c12)}.bg13{background:var(--c13)}.bg14{background:var(--c14)}.bg15{background:var(--c15)}
@media (max-width: 640px) {
  body { font-size: 14px; } .user { max-width: 95%; } .tool.nested { margin-left: 10px; }
  .tool .detail, .tool .result { padding-left: 15px; } #chat { padding: 14px 10px 24px; } #dock .inner { padding: 8px 10px 10px; }
  .actions button span { display: none; } .actions button { padding: 6px 8px; } .repo { display: none; }
  .empty .ideas { grid-template-columns: 1fr; } .empty { margin-top: 5vh; } footer select { max-width: 132px; }
  footer label span { display: none; } header { gap: 8px; padding: 8px 10px; flex-wrap: nowrap; } .actions { flex-wrap: nowrap; gap: 4px; margin-left: auto; }
  #tobottom { right: 12px; }
}
@media (max-width: 460px) { .brand .name { display: none; } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } main { scroll-behavior: auto; } }
</style>
</head>
<body>
<header>
  <button id="sidetoggle" class="iconbtn" aria-controls="side" aria-pressed="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M9 4v16"/></svg></button>
  <div class="brand"><span class="star">✻</span><span class="name">claude-code-mini</span></div>
  <div class="repo" id="repo"></div>
  <div class="actions">
    <button data-cmd="/clear" title="Mulai percakapan baru (konteks lama dibuang)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg><span>Baru</span></button>
    <button id="histbtn" title="Riwayat obrolan di folder ini (tampilkan/sembunyikan)" aria-controls="side" aria-pressed="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/><path d="M12 8v4l3 2"/></svg><span>Riwayat</span></button>
    <button id="gitbtn" hidden title="Perubahan file: diff per giliran, commit, pull request (Ctrl+Shift+G)" aria-controls="changes" aria-pressed="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="8" r="2"/><path d="M6 7v10"/><path d="M18 10c0 4-6 3-11.5 7"/></svg><span id="gittext">Perubahan</span></button>
    <button data-cmd="/rewind" title="Kembalikan file ke kondisi sebelum prompt tertentu"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/></svg><span>Rewind</span></button>
    <button data-cmd="/help" title="Bantuan: perintah dan pintasan"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 1-1 1.7"/><path d="M12 17h.01"/></svg><span>Bantuan</span></button>
    <button id="themebtn" class="iconbtn" type="button"></button>
    <button data-cmd="/exit" class="danger" title="Tutup claude-code-mini (percakapan tetap tersimpan)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 17l5-5-5-5"/><path d="M15 12H4"/></svg><span>Keluar</span></button>
  </div>
</header>
<div id="banner" class="banner" hidden></div>
<div id="toast" class="toast" role="status" aria-live="polite"></div>
<div id="notice" class="notice" hidden><span id="noticeText"></span><span id="noticeCopy"></span>
  <button id="noticeClose" class="iconbtn" title="Tutup" aria-label="Tutup">×</button></div>
<div id="drop"><div>Lepaskan untuk melampirkan</div></div>
<div id="lightbox" role="dialog" aria-label="Pratinjau gambar"><img alt=""></div>
<div id="body">
<aside id="side" aria-label="Riwayat obrolan">
  <div class="side-inner">
  <div class="side-head"><span class="grow">Riwayat obrolan</span>
    <button id="sidenew" title="Mulai percakapan baru (konteks lama dibuang)">+ Baru</button>
    <button id="sidehide" class="iconbtn"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M9 4v16"/><path d="M16 9l-3 3 3 3"/></svg></button></div>
  <input id="sesssearch" type="search" placeholder="Cari percakapan…" aria-label="Cari percakapan">
  <nav id="sessions"></nav>
  </div>
</aside>
<div id="pane">
<main id="main"><div id="chat"></div></main>
<div id="dockwrap">
<button id="tobottom" type="button" hidden title="Ke pesan terbaru" aria-label="Ke pesan terbaru"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5v14"/><path d="M6 13l6 6 6-6"/></svg></button>
<div id="dock"><div class="inner">
  <div id="working" hidden aria-live="polite"><div class="spin"></div><div class="txt" id="workingText"></div>
    <button id="stop" class="danger" title="Hentikan Claude (Esc)">■ Stop</button></div>
  <div class="rows" id="rows"></div>
  <div id="chips"></div>
  <div class="composer">
    <div id="sugg" hidden></div>
    <button id="attach" class="iconbtn" title="Lampirkan file atau gambar (bisa juga diseret ke jendela atau ditempel)" aria-label="Lampirkan file"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 11.5l-8.6 8.6a5 5 0 0 1-7.1-7.1l8.6-8.6a3.5 3.5 0 0 1 5 5l-8.6 8.6a2 2 0 0 1-2.8-2.8l7.9-7.9"/></svg></button>
    <input id="fileinput" type="file" multiple hidden>
    <textarea id="input" rows="1" aria-label="Pesan" autofocus></textarea>
    <button id="send" class="primary" title="Kirim (Enter)" aria-label="Kirim"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5"/><path d="M5 12l7-7 7 7"/></svg></button>
  </div>
  <footer>
    <label><span>Mode</span><select id="mode" title="Mode izin (Shift+Tab untuk ganti)" aria-label="Mode izin"></select></label>
    <label><span>Model</span><select id="model" title="Model Claude" aria-label="Model"></select></label>
    <label title="Seberapa keras Claude berpikir: makin tinggi makin teliti, tapi lebih lambat dan lebih mahal"><span>Effort</span><select id="effort" aria-label="Effort"></select></label>
    <span class="fstat"><span id="goal" class="pill"></span><span id="ctx" class="pill"></span><span id="cost" class="pill"></span>
      <button id="actbtn" type="button" title="Aksi proyek (.claude-code-mini.json / t3.json): setup, dev, test…" hidden>▶ Aksi</button>
      <button id="notifybtn" class="iconbtn" type="button"></button>
      <span id="conn">menyambung…</span></span>
  </footer>
  <div id="actmenu" class="menu" role="menu" hidden></div>
</div></div>
</div>
</div>
<aside id="changes" aria-label="Perubahan file">
  <div class="chg-inner">
    <div class="side-head"><span>Perubahan</span><span class="grow"></span>
      <button id="chgrefresh" class="iconbtn" title="Muat ulang" aria-label="Muat ulang"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 4v5h-5"/></svg></button>
      <button id="chgclose" class="iconbtn" title="Tutup (Esc)" aria-label="Tutup">×</button></div>
    <div class="chg-tabs" role="tablist">
      <button data-view="turn" title="File yang diubah giliran terakhir Claude">Giliran terakhir</button>
      <button data-view="uncommitted" title="Semua perubahan yang belum di-commit">Belum di-commit</button>
      <button data-view="branch" title="Seluruh branch dibanding main/master">Branch</button>
    </div>
    <div class="chg-sum" id="chgsum"></div>
    <div id="chglist"></div>
    <div class="chg-hint">Klik nomor baris untuk merujuknya di pesan (mis. minta Claude mengubah baris itu).</div>
    <div class="chg-foot">
      <button id="chgcommit" class="primary" title="Commit semua perubahan; pesan commit ditulis Claude (/commit)">✓ Commit</button>
      <button id="chgpr" title="Push branch dan buat pull request GitHub (/pr, butuh gh)">⇡ Buat PR</button>
      <button id="chgask" title="Minta Claude me-review perubahan ini">🔍 Review oleh Claude</button>
    </div>
  </div>
</aside>
</div>
<script>
(() => {
"use strict";
const TOKEN = __CCM_TOKEN__;
const $ = (id) => document.getElementById(id);
const chat = $("chat"), main = $("main"), input = $("input"), sugg = $("sugg");
const st = { busy: false, asking: false, tasks: [], modes: {}, cycle: [], models: {}, efforts: {}, name: "", mode: "", model: "", effort: "" };
const tools = new Map(), asks = new Map(), sent = [];
let lastSeq = 0, lastLog = null, es = null, closed = false, histIdx = -1, replaying = true;
let suggItems = [], suggIdx = 0, suggTimer = null;
const BIG_PASTE = 32 * 1024;  // tempelan teks sebesar ini jadi lampiran .txt (prompt tetap ringkas), seperti T3 Code
let pasteSeq = 0, pasteInline = false;

if (location.search) history.replaceState(null, "", location.pathname);  // token tidak terlihat di address bar

function post(action, body) {
  return fetch("/api/" + action, { method: "POST", headers: { "Content-Type": "application/json", "X-CCMini-Token": TOKEN },
    body: JSON.stringify(body || {}) })
    .then(r => r.json().catch(() => ({})).then(j => r.ok ? j : Object.assign({ ok: false, failed: true, error: "ditolak (" + r.status + ")" }, j)))
    .catch(() => ({ ok: false, failed: true, error: "tidak tersambung ke claude-code-mini" }));
}
function mk(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
function nearBottom() { return main.scrollHeight - main.scrollTop - main.clientHeight < 160; }
function jump() { const sb = main.style.scrollBehavior; main.style.scrollBehavior = "auto"; main.scrollTop = main.scrollHeight; main.style.scrollBehavior = sb; }
function toBottom(stick) { if (stick) jump(); else if (!nearBottom()) { $("tobottom").hidden = false; $("tobottom").classList.add("new"); } }
function add(node, isLog) {
  const stick = nearBottom();
  const empty = chat.querySelector(".empty");
  if (empty) empty.remove();
  chat.appendChild(node);
  lastLog = isLog ? node : null;
  toBottom(stick);
  return node;
}
main.addEventListener("scroll", () => {  // tombol "ke pesan terbaru" muncul saat layar digulir ke atas
  const near = nearBottom(), b = $("tobottom");
  b.hidden = near;
  if (near) b.classList.remove("new");
}, { passive: true });
$("tobottom").onclick = () => { main.scrollTop = main.scrollHeight; input.focus({ preventScroll: true }); };
const IDEAS = [
  ["Jelaskan proyek ini", "Struktur folder, teknologi, dan cara menjalankannya",
   "Jelaskan struktur proyek ini: teknologi yang dipakai, folder penting, dan cara menjalankannya."],
  ["Cari bug", "Periksa kode dan tunjukkan masalah yang paling berisiko",
   "Periksa kode di proyek ini dan tunjukkan bug atau masalah yang paling berisiko, urut dari yang terpenting."],
  ["Tulis test", "Tambahkan test untuk bagian yang belum teruji",
   "Cari bagian kode yang belum punya test, lalu tulis test-nya dan jalankan."],
  ["Ringkas perubahan", "Rangkum perubahan git terakhir dalam beberapa poin",
   "Ringkas perubahan terakhir di repo ini (git log dan diff) dalam beberapa poin."],
];
function emptyState() {
  const d = mk("div", "empty");
  d.appendChild(mk("div", "big", "✻"));
  d.appendChild(mk("h2", null, "Apa yang mau dikerjakan?"));
  d.appendChild(mk("p", null, "Claude bekerja langsung di folder proyekmu: membaca, mengedit, dan menjalankan command."));
  const ideas = mk("div", "ideas");
  IDEAS.forEach(([head, sub, prompt]) => {
    const b = mk("button"); b.type = "button";
    b.appendChild(mk("b", null, head)); b.appendChild(mk("span", null, sub));
    b.onclick = () => { input.value = prompt; autosize(); input.focus(); input.setSelectionRange(prompt.length, prompt.length); };
    ideas.appendChild(b);
  });
  d.appendChild(ideas);
  const tips = mk("small");
  [["Enter", " kirim · "], ["/", " perintah · "], ["@", " file · "], ["!", " command · "], ["Ctrl+V", " tempel gambar, atau seret file ke sini"]]
    .forEach(([k, t]) => { tips.appendChild(mk("kbd", null, k)); tips.appendChild(document.createTextNode(t)); });
  d.appendChild(tips);
  return d;
}

// ---------- tema: neon gelap (bawaan), neon terang, atau ikuti sistem ----------
const ICON_MOON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a7 7 0 1 0 10.5 10.5z"/></svg>';
const ICON_SUN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
const ICON_AUTO = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>';
const THEMES = { dark: ["Tema: neon gelap", ICON_MOON], light: ["Tema: neon terang", ICON_SUN], auto: ["Tema: ikuti sistem", ICON_AUTO] };
const sysLight = window.matchMedia("(prefers-color-scheme: light)");
function themeMode() { try { const t = localStorage.getItem("ccmini.theme"); return THEMES[t] ? t : "dark"; } catch (e) { return "dark"; } }
function applyTheme() {
  const mode = themeMode(), b = $("themebtn");
  document.documentElement.dataset.theme = mode === "auto" ? (sysLight.matches ? "light" : "dark") : mode;
  b.innerHTML = THEMES[mode][1];
  b.title = THEMES[mode][0] + " (klik untuk ganti)"; b.setAttribute("aria-label", b.title);
}
$("themebtn").onclick = () => {
  const order = ["dark", "light", "auto"], next = order[(order.indexOf(themeMode()) + 1) % order.length];
  try { localStorage.setItem("ccmini.theme", next); } catch (e) {}
  applyTheme(); toast(THEMES[next][0]);
};
sysLight.addEventListener("change", applyTheme);
function links(root) { root.querySelectorAll("a[href]").forEach(a => { a.target = "_blank"; a.rel = "noopener noreferrer"; }); }

// ---------- menyalin: tombol salin + /copy ----------
const ICON_COPY = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15h-.5A1.5 1.5 0 0 1 3 13.5v-9A1.5 1.5 0 0 1 4.5 3h9A1.5 1.5 0 0 1 15 4.5V5"/></svg>';
const ICON_OK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
const answers = [];  // teks asli (Markdown) jawaban Claude, untuk "/copy"
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch (e) {  // tanpa Clipboard API: textarea tersembunyi + execCommand
    const ta = mk("textarea"); ta.value = text; ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;top:0;left:0;opacity:0;pointer-events:none";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e2) { ok = false; }
    ta.remove();
    return ok;
  }
}
function copyBtn(tip, getText) {
  const b = mk("button", "cpy"); b.type = "button"; b.innerHTML = ICON_COPY;
  b.dataset.tip = tip; b.setAttribute("aria-label", tip);
  b.onclick = async (e) => {
    e.stopPropagation();
    const ok = await copyText(getText());
    b.innerHTML = ok ? ICON_OK : ICON_COPY; b.classList.toggle("ok", ok); b.classList.toggle("fail", !ok);
    b.dataset.tip = ok ? "Disalin" : "Gagal menyalin";
    clearTimeout(b._t);
    b._t = setTimeout(() => { b.innerHTML = ICON_COPY; b.classList.remove("ok", "fail"); b.dataset.tip = tip; }, 1600);
  };
  return b;
}
function toast(text) {
  const t = $("toast"); t.textContent = text; t.classList.add("on");
  clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove("on"), 1800);
}
function codeText(pre) { return pre.textContent.replace(/\n$/, ""); }  // tanpa Enter di akhir: aman ditempel di terminal
function copyCmd(text) {  // "/copy" / "/copy N" diketik di kolom pesan: disalin di browser, tidak dikirim ke Claude
  const m = text.match(/^\/copy(?:\s+(\S+))?$/i);
  if (!m) return false;
  let what = "Jawaban terakhir Claude", val = answers[answers.length - 1];
  if (m[1]) {
    const pre = /^\d+$/.test(m[1]) ? chat.querySelector('pre[data-copy="' + m[1] + '"]') : null;
    what = "Blok kode " + m[1]; val = pre ? codeText(pre) : undefined;
  }
  if (val === undefined) toast(m[1] ? "Blok kode " + m[1] + " tidak ada (lihat nomor di tombol salin tiap blok kode)" : "Belum ada jawaban Claude untuk disalin");
  else copyText(val).then(ok => toast(ok ? "✓ " + what + " disalin" : "Gagal menyalin: pakai tombol salin di blok kodenya"));
  return true;
}

// ---------- sidebar riwayat obrolan ----------
let sessTimer = null, sessCurrent = "";
const sideWide = () => window.matchMedia("(min-width: 860px)").matches;
const sideOpen = () => document.body.classList.contains("side-open");
const SIDE_KEY = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘B" : "Ctrl+B";
function setSide(open, remember) {
  document.body.classList.toggle("side-open", open);
  ["histbtn", "sidetoggle"].forEach(id => $(id).setAttribute("aria-pressed", open ? "true" : "false"));
  const tip = (open ? "Sembunyikan" : "Tampilkan") + " riwayat obrolan (" + SIDE_KEY + ")";
  ["sidetoggle", "sidehide"].forEach(id => { $(id).title = tip; $(id).setAttribute("aria-label", tip); });
  $("side").inert = !open;  // tersembunyi: isinya tidak bisa difokus lewat Tab
  $("side").setAttribute("aria-hidden", open ? "false" : "true");
  if (remember) { try { localStorage.setItem("ccmini.side", open ? "1" : "0"); } catch (e) { /* tanpa storage */ } }
  if (open) loadSessions();
}
const ICON_EDIT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17v3z"/></svg>';
const ICON_TRASH = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>';
let sessItems = [];
async function loadSessions() {
  if (!sideOpen()) return;
  const r = await post("sessions");
  if (!r || !Array.isArray(r.items)) return;
  sessCurrent = r.current || ""; sessItems = r.items;
  renderSessions();
}
function renderSessions() {
  const nav = $("sessions"), q = $("sesssearch").value.trim().toLowerCase();
  if (nav.querySelector(".rename")) return;  // sedang mengetik nama baru
  nav.textContent = "";
  const items = q ? sessItems.filter(it => it.title.toLowerCase().includes(q)) : sessItems;
  if (!items.length) {
    nav.appendChild(mk("div", "sess-empty", q ? "Tidak ada percakapan yang cocok." : "Belum ada percakapan di folder ini."));
    return;
  }
  let last = "";
  items.forEach(it => {
    const g = q ? "" : sessGroup(it.ts);
    if (g && g !== last) { nav.appendChild(mk("div", "sess-group", g)); last = g; }
    nav.appendChild(sessRow(it));
  });
}
function sessGroup(ts) {  // Hari ini / Kemarin / 7 hari terakhir / Lebih lama
  if (!ts) return "";
  const d = new Date(), start = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() / 1000;
  if (ts >= start) return "Hari ini";
  if (ts >= start - 86400) return "Kemarin";
  if (ts >= start - 6 * 86400) return "7 hari terakhir";
  return "Lebih lama";
}
function iconBtn(svg, tip, fn, cls) {
  const b = mk("button", "iconbtn" + (cls ? " " + cls : "")); b.type = "button"; b.innerHTML = svg;
  b.title = tip; b.setAttribute("aria-label", tip);
  b.onclick = (e) => { e.stopPropagation(); fn(); };
  return b;
}
function sessRow(it) {
  const cur = it.id === sessCurrent;
  const row = mk("div", "sess" + (cur ? " on" : ""));
  const open = mk("button", "open"); open.type = "button"; open.title = it.title;
  open.appendChild(mk("span", "t", it.title));
  open.appendChild(mk("span", "w", it.when + (it.branch ? " · ⎇ " + it.branch : "")));
  if (cur) open.setAttribute("aria-current", "true");
  open.onclick = () => { if (it.id !== sessCurrent) goConversation("/resume " + it.id, row); };
  const acts = mk("div", "acts");
  acts.appendChild(iconBtn(ICON_EDIT, "Ganti nama", () => startRename(row, it)));
  const del = iconBtn(ICON_TRASH, cur ? "Percakapan yang sedang dibuka tidak bisa dihapus" : "Hapus percakapan",
    () => deleteSession(it), "del");
  del.disabled = cur;
  acts.appendChild(del);
  row.append(open, acts);
  return row;
}
function startRename(row, it) {
  const inp = mk("input", "rename"); inp.value = it.title; inp.maxLength = 100; inp.setAttribute("aria-label", "Nama percakapan");
  row.querySelector(".open").hidden = true; row.querySelector(".acts").hidden = true;
  row.prepend(inp); inp.focus(); inp.select();
  let done = false;
  const finish = async (save) => {
    if (done) return;
    done = true;
    const title = inp.value.trim();
    inp.remove();
    if (save && title && title !== it.title) {
      const r = await post("rename", { id: it.id, title });
      if (r.ok) { it.title = title; toast("✓ Nama percakapan diubah"); } else toast(r.error || "Gagal mengganti nama");
    }
    renderSessions();
  };
  inp.onkeydown = (e) => {
    if (e.key === "Enter") { e.preventDefault(); finish(true); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(false); }
  };
  inp.onblur = () => finish(true);
}
async function deleteSession(it) {
  if (!confirm('Hapus percakapan "' + it.title + '"?\n\nPercakapan ini dihapus permanen dan tidak bisa dikembalikan.')) return;
  const r = await post("delete", { id: it.id });
  if (r.ok) { sessItems = sessItems.filter(x => x.id !== it.id); renderSessions(); toast("✓ Percakapan dihapus"); }
  else toast(r.error || "Gagal menghapus");
}
function refreshSessions() { clearTimeout(sessTimer); sessTimer = setTimeout(loadSessions, 300); }
let switchTimer = null;
function switching(on) {  // umpan balik langsung saat pindah / mulai percakapan, sampai lembar barunya datang
  chat.classList.toggle("switching", on);
  clearTimeout(switchTimer);
  if (on) switchTimer = setTimeout(() => chat.classList.remove("switching"), 8000);
}
function goConversation(cmd, item) {
  if (!guard(cmd.split(" ")[0])) return;
  if (item) { document.querySelectorAll("#sessions .sess.on").forEach(b => b.classList.remove("on")); item.classList.add("on"); }
  if (!st.busy) switching(true);  // saat Claude bekerja perintahnya antre, jadi layar belum berganti
  post("send", { text: cmd });
  if (!sideWide()) setSide(false, false);
}
function banner(text, kind) {
  const b = $("banner");
  b.hidden = !text; b.textContent = text || ""; b.className = "banner" + (kind ? " " + kind : "");
}
function title() {
  const pre = asks.size ? ([...asks.values()].some(a => a.ev.kind === "questions") ? "❓ " : "🔐 ") : st.busy ? "⏳ " : "";
  document.title = pre + (st.name ? st.name + " · " : "") + "claude-code-mini";
}

// ---------- notifikasi: Claude selesai / minta izin saat tab tidak dilihat ----------
const ICON_BELL = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 16v-5a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/></svg>';
const ICON_BELL_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 16v-5a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/><path d="M3 3l18 18"/></svg>';
const notifyOn = () => { try { return localStorage.getItem("ccmini.notify") !== "0"; } catch (e) { return true; } };
let audioCtx = null;
function unlockAudio() {  // browser baru mengizinkan suara setelah ada klik / ketikan
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === "suspended") audioCtx.resume();
  } catch (e) { /* tanpa suara */ }
}
function chime() {  // dua nada pendek dan pelan
  if (!audioCtx) return;
  const t = audioCtx.currentTime;
  [880, 1320].forEach((f, i) => {
    const o = audioCtx.createOscillator(), g = audioCtx.createGain(), s0 = t + i * 0.13;
    o.type = "sine"; o.frequency.value = f;
    g.gain.setValueAtTime(0.0001, s0); g.gain.exponentialRampToValueAtTime(0.07, s0 + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, s0 + 0.26);
    o.connect(g); g.connect(audioCtx.destination); o.start(s0); o.stop(s0 + 0.3);
  });
}
function notify(head, body) {
  if (replaying) return;  // event lama yang diputar ulang saat tab (ter)sambung: bukan kejadian baru
  if (!notifyOn() || (!document.hidden && document.hasFocus())) return;  // sedang dilihat: tidak perlu
  chime();
  if ("Notification" in window && Notification.permission === "granted") {
    try {
      const n = new Notification(head, { body: body || "", tag: "claude-code-mini" });
      n.onclick = () => { window.focus(); n.close(); };
    } catch (e) { /* tidak didukung */ }
  }
}
function askNotify() {
  unlockAudio();
  if (notifyOn() && "Notification" in window && Notification.permission === "default") {
    try { Notification.requestPermission(); } catch (e) { /* tidak didukung */ }
  }
}
function notifyUI() {
  const b = $("notifybtn"), on = notifyOn();
  b.innerHTML = on ? ICON_BELL : ICON_BELL_OFF; b.classList.toggle("off", !on);
  b.title = "Notifikasi + bunyi saat Claude selesai atau minta izin (kalau tab ini tidak dilihat): " + (on ? "aktif" : "mati");
  b.setAttribute("aria-label", b.title); b.setAttribute("aria-pressed", on ? "true" : "false");
}

// ---------- lampiran: tombol 📎, seret ke jendela, tempel ----------
const ATT_HEAD = "📎 Lampiran dari user (baca dengan tool Read):";
const pending = [];
function renderChips() {
  const c = $("chips");
  c.textContent = "";
  pending.forEach((a, i) => {
    const ch = mk("div", "chip" + (a.state === "busy" ? " busy" : a.state === "err" ? " err" : ""));
    if (a.url) { const im = mk("img"); im.src = a.url; im.alt = ""; ch.appendChild(im); }
    ch.appendChild(mk("span", "n", a.state === "busy" ? "Mengunggah " + a.name + "…" : a.state === "err" ? a.name + ": " + a.error : a.name));
    const x = mk("button", null, "×"); x.type = "button"; x.title = "Lepas lampiran"; x.setAttribute("aria-label", "Lepas " + a.name);
    x.onclick = () => { pending.splice(i, 1); if (a.url) URL.revokeObjectURL(a.url); renderChips(); };
    ch.appendChild(x);
    c.appendChild(ch);
  });
}
function addFiles(files) {
  [...files].forEach(f => {
    if (f.size > 25 * 1024 * 1024) {  // jangan memuat file raksasa ke memori hanya untuk ditolak server
      pending.push({ name: f.name || "file", state: "err", error: "terlalu besar (maks 25 MB)", url: "" }); renderChips();
      return;
    }
    const a = { name: f.name || "gambar.png", state: "busy", url: (f.type || "").startsWith("image/") ? URL.createObjectURL(f) : "" };
    pending.push(a); renderChips();
    const rd = new FileReader();
    rd.onload = async () => {
      const r = await post("upload", { name: a.name, data: rd.result });
      if (r.ok) Object.assign(a, { state: "ok", path: r.path, name: r.name, image: r.image });
      else Object.assign(a, { state: "err", error: r.error || "gagal diunggah" });
      renderChips();
    };
    rd.onerror = () => { Object.assign(a, { state: "err", error: "tidak bisa dibaca" }); renderChips(); };
    rd.readAsDataURL(f);
  });
}

function showImage(src, name) {
  const lb = $("lightbox"), im = lb.querySelector("img");
  im.src = src; im.alt = name || ""; lb.classList.add("on");
}
$("lightbox").onclick = () => $("lightbox").classList.remove("on");

// ---------- streaming: jawaban yang sedang ditulis ----------
function dropDraft() { const d = chat.querySelector(".reply.draft"); if (d) d.remove(); }
function showUpdate(text) {
  if (!text) return;
  $("noticeText").textContent = "⬆ " + text;
  const c = $("noticeCopy"); c.textContent = "";
  c.appendChild(copyBtn("Salin perintah", () => "claude-code-mini --update"));
  $("notice").hidden = false;
}

// ---------- event dari claude-code-mini ----------
const H = {
  user(ev) {  // lampiran tampil sebagai label kecil, bukan daftar path
    const d = mk("div", "user"), text = ev.text || "";
    const i = text.startsWith(ATT_HEAD) ? 0 : text.indexOf("\n\n" + ATT_HEAD);
    if (i < 0) d.textContent = text;
    else {
      if (i > 0) d.appendChild(document.createTextNode(text.slice(0, i)));
      const att = mk("div", "att");
      text.slice(i).split("\n").filter(l => l.startsWith("- ")).forEach(l => {
        const img = / \(gambar\)$/.test(l), path = l.slice(2).replace(/ \(gambar\)$/, "");
        const name = path.split(/[\\/]/).pop();
        const span = mk("span", null, (img ? "🖼 " : "📄 ") + name); span.title = path;
        if (!img) { att.appendChild(span); return; }
        const im = mk("img"); im.alt = name; im.title = name + " (klik untuk memperbesar)"; im.loading = "lazy";
        im.src = "/upload?p=" + encodeURIComponent(path);
        im.onerror = () => im.replaceWith(span);  // file sudah dihapus / bukan lampiran tersimpan: label saja
        im.onclick = () => showImage(im.src, name);
        att.appendChild(im);
      });
      d.appendChild(att);
    }
    add(d);
    jump();  // pesan sendiri selalu terlihat, walau layar sedang digulir ke atas
  },
  draft(ev) {  // teks yang sedang ditulis Claude; diganti jawaban final (event assistant)
    let d = chat.querySelector(".reply.draft");
    const stick = nearBottom();
    if (!d) { d = mk("div", "reply draft"); d.appendChild(mk("div", "md")); add(d); }
    d.firstChild.innerHTML = ev.html; links(d.firstChild);
    toBottom(stick);
  },
  update(ev) { showUpdate(ev.text); },
  models(ev) { st.models = ev.models || {}; st.modelInfo = ev.model_info || {}; selects(); },
  reset(ev) {  // percakapan berganti: lembar baru, bukan lanjut di bawah percakapan sebelumnya
    switching(false);
    chat.textContent = ""; tools.clear(); asks.clear(); lastLog = null; answers.length = 0;
    if (ev.kind === "resume") {
      const t = mk("div", "convtitle"); t.appendChild(mk("span", null, ev.title || "Percakapan sebelumnya")); chat.appendChild(t);
    } else chat.appendChild(emptyState());
    main.scrollTop = 0;
    if (chat.animate) chat.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }],
      { duration: 240, easing: "ease-out" });
    title();
  },
  assistant(ev) {
    const box = mk("div", "reply"), d = mk("div", "md");
    d.innerHTML = ev.html; links(d);
    d.querySelectorAll("pre").forEach(pre => {
      const wrap = mk("div", "codewrap");
      pre.replaceWith(wrap); wrap.appendChild(pre);
      const n = pre.dataset.copy;
      wrap.appendChild(copyBtn(n ? "Salin kode · /copy " + n : "Salin kode", () => codeText(pre)));
    });
    box.appendChild(d);
    if (ev.text) {
      answers.push(ev.text);
      const acts = mk("div", "acts");
      acts.appendChild(copyBtn("Salin jawaban · /copy", () => ev.text));
      box.appendChild(acts);
    }
    add(box);
  },
  copy(ev) { copyText(ev.text).then(ok => toast(ok ? "✓ " + ev.what + " disalin" : "Gagal menyalin: pakai tombol salin di blok kodenya")); },
  thinking(ev) {
    const d = mk("details", "thinking");
    d.appendChild(mk("summary", null, "✻ Berpikir…"));
    d.appendChild(mk("div", null, ev.text));
    add(d);
  },
  tool(ev) {
    const card = mk("div", "tool run" + (ev.nested ? " nested" : ""));
    const head = mk("div", "head");
    head.appendChild(mk("span", "dot", "●"));
    head.appendChild(mk("span", "name", ev.name));
    if (ev.summary) head.appendChild(mk("span", "sum", ev.summary));
    if (ev.copy) head.appendChild(copyBtn("Salin command", () => ev.copy));
    card.appendChild(head);
    if (ev.detail) { const pre = mk("pre", "detail"); pre.innerHTML = ev.detail; card.appendChild(pre); }
    tools.set(ev.id, card);
    add(card);
  },
  tool_result(ev) {
    const box = mk("div", "result" + (ev.error ? " err" : ""));
    box.appendChild(mk("pre", null, "⎿  " + ev.summary));
    if (ev.full) {
      const d = mk("details");
      d.appendChild(mk("summary", null, "Lihat output lengkap"));
      d.appendChild(mk("pre", null, ev.full));
      box.appendChild(d);
    }
    const card = tools.get(ev.id);
    if (!card) { add(box); return; }
    const stick = nearBottom();
    card.classList.remove("run");
    if (ev.error) card.classList.add("err");
    card.appendChild(box);
    toBottom(stick);
  },
  log(ev) {
    if (lastLog && lastLog === chat.lastElementChild) {
      const stick = nearBottom();
      lastLog.insertAdjacentHTML("beforeend", ev.html);
      toBottom(stick);
      return;
    }
    const pre = mk("pre", "log");
    pre.innerHTML = ev.html;
    add(pre, true);
  },
  ask(ev) {
    if (ev.kind === "questions") { questionsCard(ev); return; }
    notify("🔐 Claude minta izin", (st.name ? st.name + ": " : "") + (ev.title || "pertanyaan menunggu jawaban"));
    const card = mk("div", "ask");
    card.appendChild(mk("div", "title", ev.title));
    if (ev.body) {
      const plan = ev.kind === "plan";
      const b = mk(plan ? "div" : "pre", "body" + (plan ? " md" : ""));
      b.innerHTML = ev.body;
      if (plan) links(b);
      card.appendChild(b);
    }
    const opts = mk("div", "opts");
    ev.options.forEach((o, i) => {
      const btn = mk("button");
      btn.dataset.value = o.value;
      btn.appendChild(mk("kbd", null, String(i + 1)));
      btn.appendChild(mk("span", null, o.label));
      if (o.note) btn.appendChild(mk("small", null, "(" + o.note + ")"));
      btn.onclick = () => choose(ev.id, o);
      opts.appendChild(btn);
    });
    card.appendChild(opts);
    card.appendChild(mk("div", "keyhint", "↑↓ pindah · Enter pilih · atau tekan 1–" + ev.options.length));
    asks.set(ev.id, { card, ev });
    add(card);
    if (!input.value) opts.firstChild.focus({ preventScroll: true });
    title();
  },
  answered(ev) {
    const a = asks.get(ev.id);
    if (!a) return;
    asks.delete(ev.id);
    a.card.classList.add("done");
    if (a.ev.kind === "questions") {  // tandai pilihan yang terkirim (juga di tab lain / setelah reload)
      a.card.querySelectorAll(".q").forEach(qd => {
        const ans = (ev.answers || {})[qd.dataset.q];
        const picked = ans == null ? [] : ans.split(", ");
        qd.querySelectorAll(".opts button").forEach(b => b.classList.toggle("chosen", picked.includes(b.dataset.label)));
      });
    }
    a.card.querySelectorAll(".opts button").forEach(b => {
      b.disabled = true;
      if (b.dataset.value === String(ev.value)) b.classList.add("chosen");
    });
    const r = a.card.querySelector(".reason");
    if (r) r.remove();
    a.card.appendChild(mk("div", "answer", "→ " + ev.label));
    if (document.activeElement === document.body || a.card.contains(document.activeElement)) input.focus({ preventScroll: true });
    title();
  },
  status(s) {
    // daftar riwayat diperbarui saat percakapan berganti (/clear, lanjutkan) atau giliran selesai (judul & urutan)
    if (s.session !== st.session || (st.busy && !s.busy)) refreshSessions();
    if (st.busy && !s.busy && !s.asking) notify("✓ Claude selesai", st.name || "claude-code-mini");
    st.session = s.session;
    st.busy = s.busy; st.asking = s.asking; st.tasks = s.tasks || []; st.mode = s.mode; st.model = s.model; st.effort = s.effort || "";
    $("working").hidden = !(s.busy || s.asking);
    $("workingText").textContent = s.working || (s.asking ? "Menunggu jawabanmu…" : "Claude bekerja…");
    const rows = $("rows");
    rows.textContent = "";
    (s.pending || []).forEach(t => rows.appendChild(mk("div", null, "⏳ dibaca Claude setelah langkah ini: " + t)));
    (s.queued || []).forEach(t => rows.appendChild(mk("div", null, "⏳ setelah giliran selesai: " + t)));
    (s.tasks || []).forEach(t => rows.appendChild(mk("div", null, t)));
    selects();
    $("ctx").textContent = s.ctx == null ? "" : "konteks " + s.ctx + "%";
    $("ctx").style.setProperty("--pct", s.ctx == null ? 0 : Math.min(100, s.ctx));
    $("ctx").classList.toggle("high", s.ctx != null && s.ctx >= 80);
    $("cost").textContent = s.cost || "";
    $("goal").textContent = s.goal || "";
    const narrow = window.innerWidth < 640;
    input.placeholder = s.busy
      ? (narrow ? "Pesan susulan… (Esc = hentikan)" : "Ketik pesan susulan… Enter = kirim (dibaca Claude setelah langkah ini) · Esc = hentikan")
      : (narrow ? "Ketik pesan…" : "Ketik pesan… Enter kirim · Shift+Enter baris baru · / perintah · @ file · ! command");
    title();
  },
  fatal(ev) { banner(ev.text, "err"); },
  bye() {
    closed = true;
    if (es) es.close();
    banner("claude-code-mini sudah berhenti. Jalankan lagi dari terminal untuk melanjutkan percakapan.", "err");
    $("conn").textContent = "berhenti"; $("conn").classList.add("lost");
    input.disabled = true; $("send").disabled = true; $("working").hidden = true;
  },
};

function handle(ev) {
  if (ev.type === "hello") {
    chat.textContent = ""; chat.appendChild(emptyState());
    tools.clear(); asks.clear(); lastLog = null; lastSeq = 0; replaying = true;
    st.modes = ev.modes || {}; st.cycle = ev.cycle || []; st.models = ev.models || {}; st.efforts = ev.efforts || {};
    st.modelInfo = ev.model_info || {};
    st.name = ev.name || "";
    $("repo").textContent = "📂 " + ev.repo; $("repo").title = ev.repo;
    showUpdate(ev.update);
    title();
    return;
  }
  if (ev.type === "ready") { replaying = false; return; }
  if (ev.seq) { if (ev.seq <= lastSeq) return; lastSeq = ev.seq; }
  if (!["draft", "status", "update", "copy", "models"].includes(ev.type)) dropDraft();
  const f = H[ev.type];
  if (f) f(ev);
}

function connect() {
  es = new EventSource("/events?t=" + encodeURIComponent(TOKEN));
  es.onopen = () => { $("conn").textContent = "terhubung"; $("conn").classList.remove("lost"); if (!closed) banner(""); };
  es.onerror = () => {
    if (closed) return;
    $("conn").textContent = "terputus"; $("conn").classList.add("lost");
    banner(es.readyState === 2
      ? "Koneksi ke claude-code-mini terputus dan tidak bisa disambung lagi. Kalau claude-code-mini dijalankan ulang, buka URL baru yang dicetak di terminal."
      : "Koneksi ke claude-code-mini terputus — mencoba lagi…", "err");
  };
  es.onmessage = (e) => {
    let ev;
    try { ev = JSON.parse(e.data); } catch (err) { return; }
    try { handle(ev); } catch (err) { console.error(err); }
  };
}

// ---------- AskUserQuestion: Claude bertanya pilihan ganda ----------
function questionsCard(ev) {
  notify("❓ Claude bertanya", (st.name ? st.name + ": " : "") + ((ev.questions[0] || {}).question || ""));
  const card = mk("div", "ask questions");
  card.appendChild(mk("div", "title", ev.title));
  const qs = ev.questions || [], single = qs.length === 1 && !qs[0].multi;
  const blocks = qs.map((q) => {
    const qd = mk("div", "q");
    qd.dataset.q = q.question;
    const head = mk("div", "qhead");
    if (q.header) head.appendChild(mk("span", "chip", q.header));
    head.appendChild(mk("strong", null, q.question));
    if (q.multi) head.appendChild(mk("span", "multi", "boleh pilih lebih dari satu"));
    qd.appendChild(head);
    const opts = mk("div", "opts");
    q.options.forEach((o, i) => {
      const btn = mk("button");
      btn.type = "button";
      btn.dataset.label = o.label;
      btn.appendChild(mk("span", "tick", "✓"));
      btn.appendChild(mk("kbd", null, String(i + 1)));
      btn.appendChild(mk("span", null, o.label));
      if (o.description) btn.appendChild(mk("small", null, o.description));
      btn.onclick = () => pick(qd, q, btn);
      opts.appendChild(btn);
    });
    qd.appendChild(opts);
    const other = mk("input", "other");
    other.placeholder = "Lainnya: ketik jawabanmu sendiri…";
    other.oninput = () => { if (!q.multi && other.value.trim()) opts.querySelectorAll("button").forEach(b => b.classList.remove("chosen")); refresh(); };
    other.onkeydown = (e) => {
      if (e.key === "Enter") { e.preventDefault(); if (ready()) submit(); }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); other.value = ""; other.blur(); refresh(); }
    };
    qd.appendChild(other);
    card.appendChild(qd);
    return { qd, q, opts, other };
  });
  const actions = mk("div", "qactions");
  const send = mk("button", "primary", "Kirim jawaban");
  send.type = "button";
  const skip = mk("button", null, "Biarkan Claude memutuskan");
  skip.type = "button";
  const hint = mk("span", "hint", "");
  card.appendChild(mk("div", "keyhint", "↑↓ pindah · Enter/Spasi pilih · angka 1–9 · Tab ke tombol Kirim"));
  actions.append(send, skip, hint);
  card.appendChild(actions);
  const answerOf = (b) => {
    const picked = [...b.opts.querySelectorAll("button.chosen")].map(x => x.dataset.label);
    const own = b.other.value.trim();
    if (own) picked.push(own);
    return picked.join(", ");
  };
  const ready = () => blocks.every(b => answerOf(b));
  function refresh() {
    const left = blocks.filter(b => !answerOf(b)).length;
    send.disabled = left > 0;
    hint.textContent = left ? (qs.length > 1 ? left + " pertanyaan belum dijawab" : "pilih jawaban dulu") : "";
  }
  function submit() {
    if (!ready()) return;
    const answers = {};
    blocks.forEach(b => { answers[b.q.question] = answerOf(b); });
    post("answer", { id: ev.id, value: JSON.stringify(answers) });
  }
  function pick(qd, q, btn) {
    if (card.classList.contains("done")) return;
    const b = blocks.find(x => x.qd === qd);
    if (q.multi) btn.classList.toggle("chosen");
    else {
      b.opts.querySelectorAll("button").forEach(x => x.classList.toggle("chosen", x === btn));
      b.other.value = "";
    }
    refresh();
    if (single) { submit(); return; }
    if (!q.multi) {  // lanjut ke pertanyaan berikutnya yang belum dijawab
      const next = blocks.find(x => !answerOf(x));
      if (next) (next.opts.firstChild || next.other).focus({ preventScroll: true });
      else send.focus({ preventScroll: true });
    }
  }
  send.onclick = submit;
  skip.onclick = () => post("answer", { id: ev.id, value: "skip" });
  card.pickKey = (n) => {  // tombol 1-9: pilihan di pertanyaan pertama yang belum dijawab
    const b = blocks.find(x => !answerOf(x)) || blocks[blocks.length - 1];
    const btn = b && b.opts.children[n - 1];
    if (btn) btn.click();
  };
  refresh();
  asks.set(ev.id, { card, ev });
  add(card);
  if (!input.value && blocks[0]) (blocks[0].opts.firstChild || blocks[0].other).focus({ preventScroll: true });
  title();
}

// ---------- pertanyaan izin / pilihan ----------
function choose(id, o) {
  const a = asks.get(id);
  if (!a) return;
  if (o.value === "no" && a.ev.reason) {
    if (a.card.querySelector(".reason")) { a.card.querySelector(".reason input").focus(); return; }
    const row = mk("div", "reason");
    const inp = mk("input");
    inp.placeholder = a.ev.reason;
    const go = mk("button", "primary", "Kirim");
    const submit = () => post("answer", { id, value: "no", reason: inp.value.trim() });
    go.onclick = submit;
    inp.onkeydown = (e) => {
      if (e.key === "Enter") { e.preventDefault(); submit(); }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); row.remove(); }
    };
    row.appendChild(inp); row.appendChild(go);
    a.card.appendChild(row);
    inp.focus();
    return;
  }
  post("answer", { id, value: o.value });
}

// ---------- kolom chat ----------
function autosize() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight + 2, window.innerHeight * 0.4) + "px";
}
function guard(cmd) {
  const word = cmd.split(/\s/)[0].toLowerCase();
  if (["/clear", "/resume", "/exit", "/quit"].includes(word) && (st.busy || st.tasks.length))
    return confirm("Claude masih bekerja atau ada tugas background; " + word + " akan menghentikannya. Lanjut?");
  return true;
}
function send() {
  let text = input.value.trim();
  if (pending.some(a => a.state === "busy")) { toast("Tunggu sebentar, lampiran masih diunggah…"); return; }
  const files = pending.filter(a => a.state === "ok");
  if (!text && !files.length) return;
  askNotify();  // izin notifikasi diminta saat ada klik/ketikan (aturan browser)
  if (files.length) {
    if (/^[\/!]/.test(text) || (text.startsWith("#") && !text.startsWith("##"))) {
      toast("Lampiran tidak bisa dikirim bersama /perintah, !command, atau # catatan"); return;
    }
    text = (text || "Lihat lampiran berikut.") + "\n\n" + ATT_HEAD + "\n"
      + files.map(a => "- " + a.path + (a.image ? " (gambar)" : "")).join("\n");
    pending.forEach(a => { if (a.url) URL.revokeObjectURL(a.url); });
    pending.length = 0; renderChips();
  } else {
    if (!guard(text)) return;
    if (copyCmd(text)) { sent.push(text); histIdx = -1; input.value = ""; autosize(); hideSugg(); return; }
  }
  const typed = input.value;
  post("send", { text }).then(r => {
    if (!r.failed) return;  // tidak sampai ke claude-code-mini: kembalikan ketikannya, jangan hilang diam-diam
    if (!input.value) { input.value = typed; autosize(); }
    toast("Pesan tidak terkirim: " + r.error);
  });
  sent.push(text); histIdx = -1;
  input.value = ""; autosize(); hideSugg();
}
document.querySelectorAll("[data-cmd]").forEach(b => b.onclick = () => {
  const cmd = b.dataset.cmd;
  if (cmd === "/exit" && !confirm("Tutup claude-code-mini? Percakapan tetap tersimpan dan bisa dilanjutkan nanti.")) return;
  if (cmd === "/clear") { goConversation(cmd); return; }
  if (!guard(cmd)) return;
  post("send", { text: cmd });
});
$("send").onclick = send;
$("stop").onclick = () => post("stop");
function pickSetting(action, body) {
  post(action, body).then(r => { if (r.ok === false) { toast("Tidak bisa diganti: " + (r.error || "ditolak")); selects(); } });
}
$("mode").onchange = (e) => pickSetting("mode", { mode: e.target.value });
$("model").onchange = (e) => pickSetting("model", { model: e.target.value });
$("effort").onchange = (e) => pickSetting("effort", { effort: e.target.value });

function selects() {
  const m = $("mode"), want = st.cycle.slice();
  if (st.mode && !want.includes(st.mode)) want.push(st.mode);
  if (m.dataset.sig !== want.join()) {
    m.textContent = "";
    want.forEach(k => { const o = mk("option", null, st.modes[k] || k); o.value = k; m.appendChild(o); });
    m.dataset.sig = want.join();
  }
  m.value = st.mode;
  m.classList.toggle("yolo", st.mode === "bypassPermissions");
  const md = $("model"), entries = Object.entries(st.models);
  if (st.model && !entries.some(([, v]) => v === st.model)) entries.push([st.model, st.model]);
  const sig = entries.map(e => e.join("=") + ((st.modelInfo || {})[e[1]] || {}).label).join();
  if (md.dataset.sig !== sig) {
    md.textContent = "";
    entries.forEach(([k, v]) => {
      const info = (st.modelInfo || {})[v] || {};
      const o = mk("option", null, info.label || (k === v ? v : k + " · " + v)); o.value = v; o.title = k + " · " + v; md.appendChild(o);
    });
    md.dataset.sig = sig;
  }
  md.value = st.model;
  md.title = "Model Claude: " + st.model;
  const ok = ((st.modelInfo || {})[st.model] || {}).efforts || [];  // level effort yang didukung model ini
  const ef = $("effort"), levels = Object.keys(st.efforts).filter(k => !k || !ok.length || ok.includes(k));
  if (st.effort && !levels.includes(st.effort)) levels.push(st.effort);
  if (ef.dataset.sig !== levels.join()) {
    ef.textContent = "";
    levels.forEach(k => { const o = mk("option", null, st.efforts[k] || k); o.value = k; ef.appendChild(o); });
    ef.dataset.sig = levels.join();
  }
  ef.value = st.effort;
}

// saran /perintah dan @path
function hideSugg() { sugg.hidden = true; suggItems = []; }
function scheduleSugg() { clearTimeout(suggTimer); suggTimer = setTimeout(updateSugg, 90); }
async function updateSugg() {
  const before = input.value.slice(0, input.selectionStart);
  const word = (before.match(/(?<!\S)\S*$/) || [""])[0];
  if (!((word.startsWith("/") && before.trimStart() === word) || word.startsWith("@"))) { hideSugg(); return; }
  const r = await post("complete", { text: before });
  if (input.value.slice(0, input.selectionStart) !== before) return;  // sudah berubah lagi
  suggItems = r.items || []; suggIdx = 0;
  if (!suggItems.length) { hideSugg(); return; }
  sugg.textContent = "";
  suggItems.forEach((it, i) => {
    const d = mk("div", i === 0 ? "on" : null);
    d.appendChild(document.createTextNode(it.label));
    if (it.meta) d.appendChild(mk("span", null, it.meta));
    d.onmousedown = (e) => { e.preventDefault(); applySugg(it); };
    sugg.appendChild(d);
  });
  sugg.hidden = false;
}
function moveSugg(d) {
  suggIdx = (suggIdx + d + suggItems.length) % suggItems.length;
  [...sugg.children].forEach((c, i) => c.classList.toggle("on", i === suggIdx));
  sugg.children[suggIdx].scrollIntoView({ block: "nearest" });
}
function applySugg(it) {
  const pos = input.selectionStart, before = input.value.slice(0, pos), after = input.value.slice(pos);
  const word = (before.match(/(?<!\S)\S*$/) || [""])[0], start = before.length - word.length;
  input.value = before.slice(0, start) + it.value + after;
  const np = start + it.value.length;
  input.setSelectionRange(np, np);
  hideSugg(); autosize(); input.focus();
  if (it.value.endsWith("/") || it.value.endsWith("\\")) scheduleSugg();  // folder: lanjut ke isinya
}

input.addEventListener("input", () => { if (histIdx >= 0 && input.value !== sent[histIdx]) histIdx = -1; autosize(); scheduleSugg(); });
input.addEventListener("blur", () => setTimeout(hideSugg, 150));
input.addEventListener("keydown", (e) => {
  if (!sugg.hidden && suggItems.length) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); moveSugg(e.key === "ArrowDown" ? 1 : -1); return; }
    if (e.key === "Tab" || (e.key === "Enter" && !e.shiftKey)) {
      const it = suggItems[suggIdx];
      const word = (input.value.slice(0, input.selectionStart).match(/(?<!\S)\S*$/) || [""])[0];
      if (!it.label.startsWith(word)) hideSugg();  // saran sudah basi (ketikan lebih cepat dari jawabannya)
      else if (!(e.key === "Enter" && word === it.label)) { e.preventDefault(); applySugg(it); return; }
    }
    if (e.key === "Escape") { e.preventDefault(); hideSugg(); return; }
  }
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); return; }
  if (e.key === "Tab" && e.shiftKey) { e.preventDefault(); post("mode", { mode: "cycle" }); return; }
  if (e.key === "Escape") { if (st.busy || st.asking) { e.preventDefault(); post("stop"); } return; }
  if (e.key === "ArrowUp" && sent.length && (!input.value || (histIdx >= 0 && input.value === sent[histIdx]))) {
    e.preventDefault(); histIdx = histIdx < 0 ? sent.length - 1 : Math.max(0, histIdx - 1);
    input.value = sent[histIdx]; autosize();
  } else if (e.key === "ArrowDown" && histIdx >= 0 && input.selectionStart === input.value.length) {
    e.preventDefault(); histIdx += 1;
    input.value = histIdx < sent.length ? sent[histIdx] : ""; if (histIdx >= sent.length) histIdx = -1; autosize();
  }
});
document.addEventListener("keydown", (e) => {
  const t = e.target, typing = t === input || t.tagName === "INPUT" || t.tagName === "SELECT";
  if (typing) return;
  if (e.key === "Escape" && (st.busy || st.asking)) { e.preventDefault(); post("stop"); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;  // Ctrl/⌘+2 = pindah tab browser, bukan jawaban izin
  if (/^[1-9]$/.test(e.key) && asks.size) {
    const a = [...asks.values()].pop();
    if (a.ev.kind === "questions") { e.preventDefault(); a.card.pickKey(Number(e.key)); return; }
    const o = a.ev.options[Number(e.key) - 1];
    if (o) { e.preventDefault(); choose(a.ev.id, o); }
    return;
  }
  if (e.key.length === 1 && e.key !== " " && t.tagName !== "BUTTON") input.focus();  // mengetik di mana saja -> kolom pesan
});

$("histbtn").onclick = () => setSide(!sideOpen(), true);
$("sidetoggle").onclick = () => setSide(!sideOpen(), true);
$("sidehide").onclick = () => setSide(false, true);
document.addEventListener("keydown", (e) => {  // Ctrl+B / ⌘B: tampilkan/sembunyikan sidebar (juga saat mengetik)
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "b") {
    e.preventDefault(); setSide(!sideOpen(), sideWide());
  }
});
$("sidenew").onclick = () => goConversation("/clear");
document.addEventListener("click", (e) => {  // layar sempit: sidebar menutupi halaman, klik di luarnya = tutup
  if (sideOpen() && !sideWide() && !$("side").contains(e.target) && !e.target.closest("#histbtn, #sidetoggle")) setSide(false, false);
});
{
  const savedOpen = () => { try { return localStorage.getItem("ccmini.side") !== "0"; } catch (e) { return true; } };
  document.body.classList.add("no-anim");
  setSide(sideWide() && savedOpen(), false);
  requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.remove("no-anim")));
  // jendela dilebarkan/disempitkan: lebar = sidebar mengikuti pilihan terakhir, sempit = ditutup (jadi overlay)
  window.matchMedia("(min-width: 860px)").addEventListener("change", (e) => setSide(e.matches && savedOpen(), false));
}

$("sesssearch").addEventListener("input", renderSessions);
$("sesssearch").addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); e.target.value = ""; renderSessions(); }
});
$("notifybtn").onclick = () => {
  try { localStorage.setItem("ccmini.notify", notifyOn() ? "0" : "1"); } catch (e) { /* tanpa storage */ }
  notifyUI(); askNotify();
  toast(notifyOn() ? "🔔 Notifikasi aktif (saat tab ini tidak dilihat)" : "🔕 Notifikasi mati");
};
notifyUI();
document.addEventListener("pointerdown", unlockAudio, { once: true });
$("noticeClose").onclick = () => { $("notice").hidden = true; };
$("attach").onclick = () => $("fileinput").click();
$("fileinput").onchange = (e) => { addFiles(e.target.files); e.target.value = ""; input.focus(); };
document.addEventListener("paste", (e) => {
  const cd = e.clipboardData, plain = cd ? cd.getData("text/plain") : "";
  const fs = plain.trim() ? [] : [...((cd && cd.files) || [])];  // teks + gambar sekaligus (Excel, Numbers): pakai teksnya
  if (fs.length) {  // gambar/screenshot/file di clipboard: jadi lampiran, di mana pun kursor berada
    e.preventDefault(); addFiles(fs); input.focus();
    toast("📎 " + (fs.length > 1 ? fs.length + " file" : (fs[0].type || "").startsWith("image/") ? "Gambar" : "File") + " ditempel sebagai lampiran");
    return;
  }
  const t = e.target, typing = t === input || t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT";
  const text = cd ? cd.getData("text/plain") : "";
  if (text.length >= BIG_PASTE && (t === input || !typing) && !pasteInline) {  // tempelan raksasa: jadi lampiran .txt
    e.preventDefault(); pasteSeq++;
    addFiles([new File([text], "tempelan-" + pasteSeq + ".txt", { type: "text/plain" })]); input.focus();
    toast("📎 Teks panjang (" + Math.round(text.length / 1024) + " KB) dilampirkan sebagai file · Ctrl+Shift+V = tempel langsung");
    return;
  }
  if (!typing && text) {  // tempel teks saat fokus di luar kolom pesan: masuk ke kolom pesan
    e.preventDefault(); input.focus();
    input.setRangeText(text, input.selectionStart, input.selectionEnd, "end"); autosize();
  }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && $("lightbox").classList.contains("on")) { e.stopPropagation(); $("lightbox").classList.remove("on"); } }, true);
{
  let depth = 0;
  const hasFiles = (e) => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
  window.addEventListener("dragenter", (e) => { if (hasFiles(e)) { e.preventDefault(); depth++; document.body.classList.add("dragging"); } });
  window.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
  window.addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; document.body.classList.remove("dragging"); } });
  window.addEventListener("drop", (e) => {
    depth = 0; document.body.classList.remove("dragging");
    if (!hasFiles(e) || !e.dataTransfer.files.length) return;
    e.preventDefault(); addFiles(e.dataTransfer.files); input.focus();
  });
}

// ---------- panel Perubahan: diff per giliran / belum di-commit / branch + commit & PR (diadopsi dari T3 Code) ----------
const chg = { view: "turn", open: false, loading: false, hasTurn: false, git: "" };
function chgOpen() { return document.body.classList.contains("chg-open"); }
function setChanges(open, view) {
  if (view) chg.view = view;
  if (open && innerWidth < 1400 && sideOpen()) setSide(false, false);  // layar sedang: beri ruang untuk chat + diff
  document.body.classList.toggle("chg-open", open);
  $("gitbtn").setAttribute("aria-pressed", open ? "true" : "false");
  $("changes").inert = !open; $("changes").setAttribute("aria-hidden", open ? "false" : "true");
  if (open) loadChanges();
}
function diffBody(path, text) {  // satu file: baris berwarna + nomor baris baru yang bisa diklik
  const box = mk("div", "dl");
  let newNo = 0, oldNo = 0;
  text.replace(/\n$/, "").split("\n").forEach(line => {
    if (/^(diff --git|index |--- |\+\+\+ |new file|deleted file|old mode|new mode|similarity|Binary files)/.test(line)) {
      if (line.startsWith("Binary files")) { const d = mk("div", "h"); d.appendChild(mk("span", "n", "")); d.appendChild(mk("span", "c", "(file biner)")); box.appendChild(d); }
      return;
    }
    const row = mk("div"), n = mk("span", "n"), c = mk("span", "c", line || " ");
    const hm = /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line);
    if (hm) { oldNo = +hm[1]; newNo = +hm[2]; row.className = "h"; }
    else if (line.startsWith("+")) { row.className = "a"; n.textContent = newNo; n.dataset.ln = newNo++; }
    else if (line.startsWith("-")) { row.className = "r"; n.textContent = oldNo++; n.dataset.old = "1"; }
    else if (line.startsWith("\\")) { /* \ No newline at end of file */ }
    else { n.textContent = newNo; n.dataset.ln = newNo++; oldNo++; }
    if (n.dataset.ln) {
      n.title = "Rujuk " + path + ":" + n.dataset.ln + " di pesan";
      n.onclick = () => insertRef(path + ":" + n.dataset.ln);
    }
    row.appendChild(n); row.appendChild(c); box.appendChild(row);
  });
  return box;
}
function insertRef(ref) {  // seperti komentar review inline T3 Code: rujukan baris masuk ke kolom pesan
  const s = input.selectionStart, before = input.value.slice(0, s);
  const tok = (before && !/\s$/.test(before) ? " " : "") + "`" + ref + "` ";
  input.setRangeText(tok, s, input.selectionEnd, "end"); autosize(); input.focus();
  toast("📍 " + ref + " dirujuk di pesan");
}
function splitDiff(text, files) {  // urutan diff git = urutan numstat (sama-sama urut path)
  const parts = (text || "").split(/\n(?=diff --git )/).filter(p => p.trim());
  const map = new Map();
  if (parts.length === files.length) files.forEach((f, i) => map.set(f.path, parts[i]));
  else parts.forEach(p => { const f = files.find(f => p.includes(" b/" + f.path + "\n") || p.includes(" b/" + f.path)); if (f && !map.has(f.path)) map.set(f.path, p); });
  return map;
}
async function loadChanges() {
  if (!chgOpen() || chg.loading) return;
  chg.loading = true;
  document.querySelectorAll(".chg-tabs button").forEach(b => b.classList.toggle("on", b.dataset.view === chg.view));
  const list = $("chglist"), sum = $("chgsum");
  sum.textContent = "memuat…";
  try {
    const r = await post("changes", { view: chg.view });
    list.textContent = "";
    if (!r.ok) { sum.textContent = r.branch ? "⎇ " + r.branch : ""; list.appendChild(mk("div", "chg-empty", r.error || "Tidak bisa membaca perubahan.")); return; }
    sum.textContent = "";
    sum.appendChild(document.createTextNode((r.branch ? "⎇ " + r.branch + " · " : "") + r.label + " · " + r.files.length + " file "));
    sum.appendChild(mk("span", "add", "+" + r.add)); sum.appendChild(document.createTextNode(" "));
    sum.appendChild(mk("span", "del", "−" + r.del));
    if (!r.files.length) { list.appendChild(mk("div", "chg-empty", "Tidak ada perubahan.")); return; }
    const parts = splitDiff(r.diff, r.files);
    r.files.forEach((f, i) => {
      const d = mk("details", "df"), s = mk("summary");
      s.appendChild(mk("span", "st " + f.status, f.status));
      const p = mk("span", "p", f.path); p.title = f.path; s.appendChild(p);
      if (f.binary) s.appendChild(mk("span", "del", "biner"));
      else { s.appendChild(mk("span", "add", "+" + f.add)); s.appendChild(mk("span", "del", "−" + f.del)); }
      d.appendChild(s);
      d.open = r.files.length <= 8 || i === 0;
      let filled = false;
      const fill = () => { if (filled) return; filled = true; d.appendChild(diffBody(f.path, parts.get(f.path) || "")); };
      if (d.open) fill();
      d.addEventListener("toggle", () => { if (d.open) fill(); });
      list.appendChild(d);
    });
    if (r.truncated) list.appendChild(mk("div", "chg-empty", "… diff terlalu besar, sebagian dipotong. Persempit dengan /diff <file>."));
  } finally { chg.loading = false; }
}
document.querySelectorAll(".chg-tabs button").forEach(b => b.onclick = () => { chg.view = b.dataset.view; loadChanges(); });
$("gitbtn").onclick = () => setChanges(!chgOpen(), chgOpen() ? null : (chg.hasTurn ? "turn" : "uncommitted"));
$("chgclose").onclick = () => setChanges(false);
$("chgrefresh").onclick = () => loadChanges();
$("chgcommit").onclick = () => post("send", { text: "/commit" });
$("chgpr").onclick = () => { if (confirm("Push branch ini ke GitHub dan buat pull request? (Kamu tetap diminta menyetujui judul & deskripsinya dulu.)")) post("send", { text: "/pr" }); };
$("chgask").onclick = () => {
  const what = { turn: "perubahan dari giliran terakhir", uncommitted: "semua perubahan yang belum di-commit", branch: "seluruh perubahan di branch ini dibanding main" }[chg.view];
  post("send", { text: "Review " + what + " (pakai git diff). Cari bug, edge case, dan hal yang perlu dirapikan; jangan ubah file dulu, laporkan temuannya." });
};
document.addEventListener("keydown", (e) => {  // Ctrl+Shift+G: panel Perubahan · Esc: tutup panel
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && !e.altKey && e.key.toLowerCase() === "g" && !$("gitbtn").hidden) {
    e.preventDefault(); setChanges(!chgOpen(), chgOpen() ? null : (chg.hasTurn ? "turn" : "uncommitted"));
  }
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "v") { pasteInline = true; setTimeout(() => { pasteInline = false; }, 400); }
  if (e.key === "Escape" && chgOpen() && !st.busy && !st.asking && !asks.size) { setChanges(false); }
});
H.changes = (ev) => {  // kartu "N file berubah" di bawah jawaban giliran itu
  chg.hasTurn = true;
  const card = mk("div", "changes-card");
  card.appendChild(mk("span", null, "📝 " + ev.files.length + " file berubah"));
  card.appendChild(mk("span", "add", "+" + ev.add)); card.appendChild(mk("span", "del", "−" + ev.del));
  const names = mk("span", "files", ev.files.map(f => f.path).join(", ")); names.title = ev.files.map(f => f.status + " " + f.path).join("\n");
  card.appendChild(names);
  const b = mk("button", null, "Lihat perubahan"); b.onclick = () => setChanges(true, "turn"); card.appendChild(b);
  const c = mk("button", null, "Commit"); c.title = "Commit semua perubahan (/commit)"; c.onclick = () => post("send", { text: "/commit" }); card.appendChild(c);
  add(card);
  if (!replaying && chgOpen()) loadChanges();
};
H.open_changes = (ev) => { if (!replaying) setChanges(true, ev.view || "uncommitted"); };
{
  const baseStatus = H.status;
  H.status = (s) => {
    baseStatus(s);
    const g = s.git || "";
    $("gitbtn").hidden = !s.is_git;
    if (g !== chg.git) {
      chg.git = g;
      $("gittext").textContent = g || "Perubahan";
      $("gitbtn").classList.toggle("dirty", g.includes("±"));
      if (chgOpen() && !st.busy) loadChanges();
    }
  };
}
// ---------- panah ↑/↓ di kartu izin / pertanyaan: pindah pilihan, Enter/Spasi = pilih ----------
document.addEventListener("keydown", (e) => {
  if (!["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key) || e.ctrlKey || e.metaKey || e.altKey) return;
  const t = e.target, typing = t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT";
  let card = t.closest ? t.closest(".ask:not(.done)") : null;
  if (!card) {  // fokus di luar kartu (mis. setelah klik di halaman): panah langsung ke kartu yang menunggu
    if (typing || !asks.size) return;
    card = [...asks.values()].pop().card;
    const first = card.querySelector(".opts button:not(:disabled)");
    if (first) { e.preventDefault(); first.focus(); first.scrollIntoView({ block: "nearest" }); }
    return;
  }
  if (typing && !["ArrowUp", "ArrowDown"].includes(e.key)) return;  // ←/→ di kolom teks = geser kursor teks
  const items = [...card.querySelectorAll(".opts button:not(:disabled), input.other, .reason input")];
  const i = items.indexOf(t);
  if (i < 0) return;
  const j = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1
    : Math.max(0, Math.min(items.length - 1, i + (e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 1)));
  e.preventDefault();
  items[j].focus(); items[j].scrollIntoView({ block: "nearest" });
});

// ---------- menu Aksi proyek (/run) ----------
document.body.appendChild($("actmenu"));  // di luar dock: backdrop-filter dock menjadi acuan position:fixed
let actItems = [];
async function loadActions() {
  const r = await post("actions", {});
  actItems = (r && r.items) || [];
  $("actbtn").hidden = !actItems.length;
}
$("actbtn").onclick = (e) => {
  e.stopPropagation();
  const m = $("actmenu");
  if (!m.hidden) { m.hidden = true; return; }
  m.textContent = "";
  actItems.forEach((a, i) => {
    const b = mk("button"); b.setAttribute("role", "menuitem");
    b.appendChild(mk("span", null, "▶ " + a.name)); b.appendChild(mk("small", null, a.command));
    b.onclick = () => { m.hidden = true; post("send", { text: "/run " + (i + 1) }); };
    m.appendChild(b);
  });
  m.appendChild(mk("div", "menu-note", "Dari " + (actItems[0] && actItems[0].source || "file aksi") + " · output ikut dikirim ke Claude"));
  m.hidden = false;
  const r = $("actbtn").getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8)) + "px";
  m.style.top = Math.max(8, r.top - m.offsetHeight - 6) + "px";
};
document.addEventListener("click", (e) => { if (!$("actmenu").hidden && !$("actmenu").contains(e.target)) $("actmenu").hidden = true; });

applyTheme();
chat.appendChild(emptyState());
autosize();
setChanges(false);
connect();
loadActions();
})();
</script>
</body>
</html>
'''

GUI_LOCKED_HTML = r'''<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>claude-code-mini</title>
<style>body{font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif;background:#06070d;color:#e8ebff;display:flex;
align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px;box-sizing:border-box}
div{max-width:560px}b{color:#00e5ff;text-shadow:0 0 14px rgba(0,229,255,.5)}code{color:#ff2bd6}</style></head>
<body><div><p><b>✻ claude-code-mini</b></p>
<p>Halaman ini butuh token. Buka lewat URL lengkap yang dicetak di terminal saat menjalankan
<code>claude-code-mini --gui</code> (alamat yang berakhiran <code>/?t=…</code>).</p></div></body></html>
'''

_HTML_CONSOLE: Any = None
_MD: Any = None


def segments_html(segments: Any) -> str:
    """Segment rich -> HTML. Warna standar jadi kelas c0..c15 (warnanya mengikuti tema terang/gelap halaman)."""
    out = []
    for seg in segments:
        text, style, control = seg.text, seg.style, seg.control
        if control or not text:
            continue
        t = htmllib.escape(text, quote=False)
        if not style:
            out.append(t)
            continue
        cls, css = [], []
        for flag, c in (("bold", "b"), ("dim", "d"), ("italic", "i"), ("underline", "u"), ("strike", "s")):
            if getattr(style, flag):
                cls.append(c)
        for prefix, color in (("c", style.color), ("bg", style.bgcolor)):
            if color is None or color.is_default:
                continue
            if color.number is not None and color.number < 16:
                cls.append(f"{prefix}{color.number}")
            else:
                r, g, b = color.get_truecolor()
                css.append(f"{'color' if prefix == 'c' else 'background'}:#{r:02x}{g:02x}{b:02x}")
        attrs = (f' class="{" ".join(cls)}"' if cls else "") + (f' style="{";".join(css)}"' if css else "")
        out.append(f"<span{attrs}>{t}</span>" if attrs else t)
    return "".join(out)


def rich_html(renderable: Any, width: int = GUI_WIDTH) -> str:
    """Renderable rich (diff, todo, panel) -> HTML untuk browser."""
    global _HTML_CONSOLE
    if _HTML_CONSOLE is None:
        _HTML_CONSOLE = Console(file=io.StringIO(), force_terminal=True, color_system="truecolor", width=width,
                                highlight=False, legacy_windows=False)
    c = _HTML_CONSOLE
    return segments_html(c.render(renderable, c.options.update(width=width)))


UPLOAD_MAX = 25 * 1024 * 1024
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


def save_upload(name: str, data: str) -> dict[str, Any]:
    """Simpan lampiran dari browser (base64) ke UPLOAD_DIR/<waktu-acak>/<nama aman>. Return path-nya untuk pesan."""
    try:
        raw = base64.b64decode(data.split(",", 1)[-1], validate=False)
    except (ValueError, TypeError):
        return {"ok": False, "error": "Isi file rusak."}
    if len(raw) > UPLOAD_MAX:
        return {"ok": False, "error": f"File terlalu besar (maks {UPLOAD_MAX // 1024 // 1024} MB)."}
    base = re.sub(r"[^\w.\- ]", "_", Path(name.replace("\\", "/")).name).strip(" .") or "lampiran"
    stem, ext = os.path.splitext(base)
    safe = stem[:80] + ext[:12]
    try:
        path = upload_folder() / safe
        path.write_bytes(raw)
    except OSError as e:
        return {"ok": False, "error": f"Gagal menyimpan: {e}"}
    return {"ok": True, "path": str(path), "name": safe, "size": len(raw), "image": ext.lower() in IMAGE_EXTS}


IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".bmp": "image/bmp"}


ATT_HEAD = "📎 Lampiran dari user (baca dengan tool Read):"  # sama dengan ATT_HEAD di JavaScript GUI
ATTACH_EXTS = set(IMAGE_TYPES) | {".pdf"}


def fmt_size(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{max(1, round(n / 1024))} KB"


def upload_folder() -> Path:
    folder = UPLOAD_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def store_attachment(src: Path) -> Path | None:
    """Salin file yang dilampirkan dari terminal ke UPLOAD_DIR (boleh dibaca Claude, dan tetap ada walau aslinya
    dipindah). None kalau terlalu besar atau tidak bisa dibaca."""
    try:
        if src.stat().st_size > UPLOAD_MAX:
            return None
        if src.resolve().is_relative_to(UPLOAD_DIR.resolve()):
            return src
        name = re.sub(r"[^\w.\- ]", "_", src.name).strip(" .") or "lampiran"
        dest = upload_folder() / name
        shutil.copyfile(src, dest)
        return dest
    except (OSError, ValueError):
        return None


def clipboard_blocked() -> bool:
    """Tes (CCMINI_CLIPBOARD=osc52/none) tidak boleh membaca clipboard asli komputer."""
    return os.environ.get("CCMINI_CLIPBOARD", "").lower() in ("osc52", "none")


def clipboard_image() -> Path | None:
    """Gambar di clipboard sistem -> file PNG di UPLOAD_DIR. None kalau clipboard tidak berisi gambar atau tidak
    terjangkau (mis. lewat SSH). CCMINI_CLIPBOARD_IMAGE=<file> (tes): "clipboard" dibaca dari file itu."""
    fake = os.environ.get("CCMINI_CLIPBOARD_IMAGE")
    if fake is None and clipboard_blocked():
        return None
    dest: Path | None = None
    try:
        dest = upload_folder() / f"tempel-{time.strftime('%H%M%S')}.png"
        if fake is not None:
            if fake and Path(fake).is_file():
                shutil.copyfile(fake, dest)
        elif sys.platform == "darwin":
            for cls in ("PNGf", "TIFF"):  # screenshot = PNG; gambar yang disalin dari aplikasi lain kadang hanya TIFF
                out = dest if cls == "PNGf" else dest.with_suffix(".tiff")
                esc = str(out).replace("\\", "\\\\").replace('"', '\\"')
                args = ["osascript"]
                for line in (f"set d to the clipboard as «class {cls}»",
                             f'set f to open for access POSIX file "{esc}" with write permission',
                             "set eof f to 0", "write d to f", "close access f"):
                    args += ["-e", line]
                r = subprocess.run(args, capture_output=True, timeout=15)
                if r.returncode == 0 and out.is_file() and out.stat().st_size > 0:
                    if out != dest:
                        subprocess.run(["sips", "-s", "format", "png", str(out), "--out", str(dest)],
                                       capture_output=True, timeout=30)
                        out.unlink(missing_ok=True)
                    break
        elif WINDOWS:
            ps = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
                  "$i = [Windows.Forms.Clipboard]::GetImage(); "
                  "if ($i) { $i.Save($env:CCMINI_PASTE_OUT, [Drawing.Imaging.ImageFormat]::Png) }")
            subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command", ps],
                           env={**os.environ, "CCMINI_PASTE_OUT": str(dest)}, capture_output=True, timeout=20)
        else:
            for probe, grab in ((["wl-paste", "--list-types"], ["wl-paste", "--type", "image/png"]),
                                (["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"],
                                 ["xclip", "-selection", "clipboard", "-t", "image/png", "-o"])):
                if not shutil.which(probe[0]):
                    continue
                r = subprocess.run(probe, capture_output=True, timeout=5)
                if r.returncode == 0 and b"image/png" in r.stdout:
                    g = subprocess.run(grab, capture_output=True, timeout=15)
                    if g.returncode == 0 and g.stdout.startswith(b"\x89PNG"):
                        dest.write_bytes(g.stdout)
                        break
        if dest.is_file() and 0 < dest.stat().st_size <= UPLOAD_MAX:
            return dest
    except (OSError, subprocess.SubprocessError):
        pass
    if dest is not None:  # tidak ada gambar: jangan tinggalkan folder kosong
        with contextlib.suppress(OSError):
            dest.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            dest.parent.rmdir()
    return None


def clipboard_text() -> str:
    """Teks di clipboard sistem ("" kalau kosong / tidak terjangkau)."""
    if clipboard_blocked():
        return ""
    if sys.platform == "darwin":
        cmds = [["pbpaste"]]
    elif WINDOWS:
        cmds = [["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); Get-Clipboard -Raw"]]
    else:
        cmds = [["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "-b", "-o"]]
    for cmd in cmds:
        if not shutil.which(cmd[0]):
            continue
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            r = subprocess.run(cmd, capture_output=True, timeout=10)
            if r.returncode == 0 and r.stdout:
                return r.stdout.decode("utf-8", "replace")[:200_000].rstrip("\r\n") if WINDOWS else \
                    r.stdout.decode("utf-8", "replace")[:200_000]
    return ""


def read_upload_image(raw: str) -> tuple[bytes, str] | None:
    """Isi + Content-Type sebuah gambar lampiran, hanya kalau file-nya benar-benar di dalam UPLOAD_DIR."""
    try:
        path, root = Path(raw).resolve(), UPLOAD_DIR.resolve()
        ctype = IMAGE_TYPES.get(path.suffix.lower())
        if not raw or ctype is None or not path.is_relative_to(root) or not path.is_file():
            return None
        if path.stat().st_size > UPLOAD_MAX:
            return None
        return path.read_bytes(), ctype
    except (OSError, ValueError):
        return None


def clean_uploads(days: int = 14) -> None:
    """Hapus folder lampiran lama milik claude-code-mini sendiri (UPLOAD_DIR/*), bukan file lain."""
    limit = time.time() - days * 86400
    with contextlib.suppress(OSError):
        for d in UPLOAD_DIR.iterdir():
            with contextlib.suppress(OSError):
                if d.is_dir() and d.stat().st_mtime < limit:
                    shutil.rmtree(d, ignore_errors=True)


def md_html(text: str, copy_nums: list[int] | None = None) -> str:
    """Markdown jawaban Claude -> HTML. HTML mentah di teksnya di-escape (tidak dijalankan browser). copy_nums: nomor
    /copy tiap blok kode sesuai urutannya (0 = tanpa nomor), ditaruh di <pre data-copy="N"> untuk tombol Salin."""
    global _MD
    if _MD is None:
        from markdown_it import MarkdownIt

        _MD = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(["table", "strikethrough"])
    html = _MD.render(text)
    if copy_nums:
        nums = iter(copy_nums)  # isi blok kode di-escape, jadi "<pre><code" hanya muncul sebagai tag blok kode

        def tag(m: re.Match) -> str:
            n = next(nums, 0)
            return f'<pre data-copy="{n}"><code' if n else m.group(0)

        html = re.sub(r"<pre><code", tag, html)
    return html


class _NullFile(io.TextIOBase):
    def write(self, s: str) -> int:
        return len(s)


class WebConsole(Console):
    """`console` di mode GUI: setiap console.print dikirim ke browser sebagai potongan HTML (event "log"),
    tidak ke terminal. Warna, panel, dan diff rich tetap terlihat."""

    def __init__(self, emit: Any):
        super().__init__(file=_NullFile(), record=True, force_terminal=True, color_system="truecolor",
                         width=GUI_WIDTH, highlight=False, legacy_windows=False)
        self._emit = emit

    def print(self, *objects: Any, **kwargs: Any) -> None:
        super().print(*objects, **kwargs)
        with self._record_buffer_lock:
            segments = list(self._record_buffer)
            del self._record_buffer[:]
        html = segments_html(segments)
        if html.strip():
            self._emit("log", {"html": html})


class WebHub:
    """Event dari UI ke semua tab browser (Server-Sent Events). Riwayatnya disimpan, jadi tab yang baru dibuka atau
    di-reload langsung menampilkan percakapan yang sedang berjalan. Aman dipanggil dari thread lain."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.log: deque[dict[str, Any]] = deque(maxlen=5000)
        self.clients: set[asyncio.Queue] = set()
        self.seq = 0
        self.status: dict[str, Any] | None = None

    def emit(self, kind: str, data: dict[str, Any] | None = None) -> None:
        loop = self.loop
        if loop is None or loop.is_closed():
            return
        ev = {"type": kind, **(data or {})}
        try:
            same = asyncio.get_running_loop() is loop
        except RuntimeError:
            same = False
        if same:
            self._push(ev)
        else:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._push, ev)

    def reset(self) -> None:
        """Percakapan berganti: tab yang dibuka/di-reload sesudah ini hanya memutar ulang percakapan yang baru."""
        self.log.clear()

    def _push(self, ev: dict[str, Any]) -> None:
        self.seq += 1
        ev["seq"] = self.seq
        if ev["type"] == "status":
            self.status = ev
        elif ev["type"] not in ("draft", "update", "models"):  # sementara: tidak diputar ulang di tab baru
            self.log.append(ev)
        for q in list(self.clients):
            q.put_nowait(ev)

    def close(self) -> None:
        for q in list(self.clients):
            q.put_nowait(None)


class _NoKeys:
    """Pengganti KeyWatcher di mode GUI (tombol dibaca di browser, bukan di terminal)."""

    def start(self, *args: Any) -> None:
        pass

    pause = resume = stop = start

    def take_typeahead(self) -> str:
        return ""


class WebPrompt:
    """Pengganti PromptInput di mode GUI: pesan datang dari browser (POST /api/send), bukan dari keyboard."""

    def __init__(self, ui: "WebUI"):
        self.ui = ui
        self.repo = ui.repo
        self.commands: dict[str, str] = dict(LOCAL_COMMANDS)
        self.interactive = True  # giliran jalan sebagai task: browser tetap bisa mengirim pesan susulan
        self.queue: deque[str] = deque()  # ketikan saat Claude bekerja yang menunggu giliran selesai
        self.inbox: asyncio.Queue | None = None
        self._paths = PromptInput(ui)  # dipakai untuk melengkapi @path

    def _box(self) -> asyncio.Queue:
        if self.inbox is None:
            self.inbox = asyncio.Queue()
        return self.inbox

    def active(self) -> bool:
        return False

    def submit(self, text: str) -> None:
        self._box().put_nowait(text)

    async def read(self, prefill: str = "") -> str:
        box = self._box()
        while True:
            err, self.ui.turn_error = self.ui.turn_error, None
            if err is not None:
                raise err
            if self.queue and not self.ui.busy():  # antrean dari saat Claude bekerja
                text = self.queue.popleft()
                self.ui.show_user(text)
                return text
            item = await box.get()
            if item is DRAIN:
                continue
            if isinstance(item, BaseException):
                raise item
            if self.ui.busy():  # tiba saat loop utama sibuk (pemilih /resume, sambung ulang) dan giliran sudah jalan
                self.queue.append(item)
                continue
            self.ui.show_user(item)
            return item

    def drain(self) -> None:
        if self.queue and not self.ui.busy():
            self._box().put_nowait(DRAIN)

    async def run_above(self, func: Any) -> Any:
        return func()

    async def above(self, func: Any) -> Any:
        r = func()
        return await r if inspect.isawaitable(r) else r

    def abort(self, err: BaseException) -> None:
        self._box().put_nowait(err)

    def stop(self) -> None:
        pass

    def path_matches(self, text: str) -> list[str]:
        return self._paths.path_matches(text)


class WebUI(UI):
    """UI untuk mode --gui. Pesan, tool, dan pertanyaan izin dikirim ke browser sebagai event terstruktur;
    output lain (console.print) sebagai potongan HTML lewat WebConsole."""

    gui = True

    def __init__(self, repo: Path, args: argparse.Namespace, hub: WebHub):
        self.hub = hub
        self.waiters: dict[str, asyncio.Future] = {}
        self.ask_seq = 0
        super().__init__(repo, args)
        self.prompt = WebPrompt(self)  # type: ignore[assignment]
        self.keys = _NoKeys()  # type: ignore[assignment]
        self.draft_idx: Any = None  # blok teks yang sedang mengalir (streaming)
        self.draft_text = ""
        self.draft_sent = 0.0

    async def check_session(self, sid: str) -> str:
        """"" kalau sid percakapan di folder ini dan SDK-nya mendukung ganti nama/hapus; kalau tidak, pesan salahnya."""
        if rename_session is None or delete_session is None:
            return "SDK terlalu lama untuk fitur ini. Jalankan: claude-code-mini --update"
        infos = await asyncio.to_thread(session_infos, self.repo, 500)
        return "" if any(s.session_id == sid for s in infos) else "Percakapan itu tidak ada di folder ini."

    def on_stream(self, msg: Any) -> None:
        """Teks jawaban yang sedang ditulis -> event "draft" (paling sering ~12x per detik). Jawaban finalnya tetap
        datang lewat show_text dan menggantikan draf ini di browser."""
        if msg.parent_tool_use_id:  # sub-agent: tidak dialirkan
            return
        ev = msg.event or {}
        kind = ev.get("type")
        if kind == "content_block_start":
            block = ev.get("content_block") or {}
            self.draft_idx = ev.get("index") if block.get("type") == "text" else None
            self.draft_text = ""
        elif kind == "content_block_delta" and ev.get("index") == self.draft_idx:
            delta = ev.get("delta") or {}
            if delta.get("type") == "text_delta":
                self.draft_text += delta.get("text") or ""
                now = time.monotonic()
                if now - self.draft_sent >= 0.08:
                    self.draft_sent = now
                    self.hub.emit("draft", {"html": md_html(self.draft_text)})
        elif kind == "content_block_stop" and ev.get("index") == self.draft_idx:
            if self.draft_text.strip():
                self.hub.emit("draft", {"html": md_html(self.draft_text)})
            self.draft_idx, self.draft_text = None, ""

    # --- tampilan ---
    def spin_start(self, tool: str | None = None) -> None:
        self.current_tool = tool  # spinner digambar browser dari event status

    def spin_stop(self) -> None:
        pass

    def new_view(self, kind: str, session_id: str | None) -> None:
        """Lembar baru di browser: riwayat SSE dikosongkan, layar dibersihkan (event "reset"), lalu isi percakapan yang
        dilanjutkan dikirim ulang dari transkripnya: pesan, jawaban (dengan tombol salin) dan kartu tool."""
        title = ""
        if session_id:
            info = next((s for s in session_infos(self.repo, 500) if s.session_id == session_id), None)
            title = clip(session_title(info), 120) if info else ""
        self.hub.reset()
        self.hub.emit("reset", {"kind": kind, "session": session_id or "", "title": title})
        if kind == "resume" and session_id:
            with contextlib.suppress(Exception):
                self.replay_history(session_id)

    def replay_history(self, session_id: str, limit: int = 400) -> None:
        if get_session_messages is None:
            return
        msgs = [m for m in get_session_messages(session_id, directory=str(self.repo))
                if not m.parent_tool_use_id and m.type in ("user", "assistant")][-limit:]
        for m in msgs:
            content = m.message.get("content") if isinstance(m.message, dict) else None
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else (content or [])
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                kind = b.get("type")
                if kind == "text" and (b.get("text") or "").strip():
                    text = b["text"]
                    if m.type == "assistant":
                        self.show_text(text)
                    elif text.lstrip().startswith(COMPACT_PREFIX):
                        console.print("[dim]─── percakapan ini pernah dipadatkan (compact): pesan sebelum titik ini "
                                      "diringkas ───[/]")
                    elif not internal_user_text(text):  # obrolan internal (/goal, hook) tidak ditampilkan
                        shown = visible_user_text(text)  # tanpa isi file @mention / konteks yang disisipkan
                        if shown:
                            self.hub.emit("user", {"text": shown})
                elif kind == "tool_use" and m.type == "assistant":
                    name, inp = b.get("name") or "", b.get("input") or {}
                    self.tool_names[b.get("id", "")] = name
                    summary, _ = self.describe_tool(name, inp)
                    cmd = inp.get("command", "") if name in ("Bash", "PowerShell") else ""
                    self.hub.emit("tool", {"id": b.get("id", ""), "name": TOOL_LABEL.get(name, name), "summary": summary,
                                           "detail": "", "nested": False, "copy": cmd if isinstance(cmd, str) else ""})
                elif kind == "tool_result" and m.type == "user":
                    block = ToolResultBlock(tool_use_id=b.get("tool_use_id", ""), content=b.get("content"),
                                            is_error=bool(b.get("is_error")))
                    msg = self.result_summary(block)
                    if msg is not None:
                        self.hub.emit("tool_result", {"id": block.tool_use_id, "summary": msg,
                                                      "error": bool(block.is_error), "full": "", "nested": False})

    def show_text(self, text: str) -> None:
        nums = [n for _, n in self.remember_answer(text)]
        self.hub.emit("assistant", {"html": md_html(text, nums), "text": text.strip("\n")})

    def show_thinking(self, text: str) -> None:
        self.hub.emit("thinking", {"text": clip(text, 20000)})

    def show_user(self, text: str, gap: bool = True) -> None:
        self.hub.emit("user", {"text": text})

    def print_tool_use(self, block: ToolUseBlock, nested: bool) -> None:
        summary, detail = self.describe_tool(block.name, block.input or {})
        cmd = (block.input or {}).get("command", "") if block.name in ("Bash", "PowerShell") else ""
        self.hub.emit("tool", {"id": block.id, "name": TOOL_LABEL.get(block.name, block.name), "summary": summary,
                               "detail": rich_html(detail) if detail is not None else "", "nested": nested,
                               "copy": cmd if isinstance(cmd, str) else ""})

    def print_tool_result(self, block: ToolResultBlock, nested: bool) -> None:
        name = self.tool_names.get(block.tool_use_id, "")
        msg = self.result_summary(block)
        if msg is None:
            return
        full = "" if name in ("Read", "Edit", "MultiEdit", "Write", "NotebookEdit") else self.result_text(block).strip("\n")
        if full.strip() == msg.strip() or (not block.is_error and len(full.splitlines()) <= 4 and len(full) <= 720):
            full = ""  # ringkasannya sudah memuat semuanya
        self.hub.emit("tool_result", {"id": block.tool_use_id, "summary": msg, "error": bool(block.is_error),
                                      "full": clip(full, 30000), "nested": nested})

    # --- pertanyaan (izin, rencana, pilihan) ---
    async def ask_web(self, kind: str, title: str, body: str = "", options: Any = (),
                      reason: str | None = None) -> tuple[str | None, str]:
        """Tampilkan pertanyaan di browser dan tunggu jawabannya: (nilai pilihan atau None kalau dibatalkan, alasan)."""
        self.ask_seq += 1
        qid = f"q{self.ask_seq}"
        fut = asyncio.get_running_loop().create_future()
        self.waiters[qid] = fut
        opts = [{"value": o[0], "label": o[1], "note": o[2] if len(o) > 2 else ""} for o in options]
        self.hub.emit("ask", {"id": qid, "kind": kind, "title": title, "body": body, "options": opts, "reason": reason})
        try:
            value, why = await fut
        except BaseException:  # mesin Claude mati / sesi disambung ulang saat kartu terbuka: tutup kartunya
            self.hub.emit("answered", {"id": qid, "value": None, "label": "Dibatalkan"})
            raise
        finally:
            self.waiters.pop(qid, None)
        label = next((o["label"] for o in opts if o["value"] == value), "Dibatalkan")
        self.hub.emit("answered", {"id": qid, "value": value, "label": label + (f" · {why}" if why else "")})
        return value, why

    def answer(self, qid: str, value: Any, why: str = "") -> bool:
        fut = self.waiters.get(str(qid))
        if fut is None or fut.done():
            return False
        fut.set_result((None if value is None else str(value), str(why or "")))
        return True

    def cancel_questions(self) -> bool:
        pending = [f for f in self.waiters.values() if not f.done()]
        for fut in pending:
            fut.set_result((None, ""))
        return bool(pending)

    def models_payload(self) -> dict[str, Any]:
        return {"models": dict(MODEL_ALIASES),
                "model_info": {v: {"label": model_label(v), "efforts": MODEL_INFO.get(v, {}).get("efforts") or []}
                               for v in MODEL_ALIASES.values()}}

    def models_changed(self) -> None:
        self.hub.emit("models", self.models_payload())

    async def ask_questions_web(self, inp: dict[str, Any]) -> Any:
        """AskUserQuestion di browser: kartu pilihan per pertanyaan; jawabannya JSON {pertanyaan: jawaban}."""
        qs = self.questions_of(inp)
        self.ask_seq += 1
        qid = f"q{self.ask_seq}"
        fut = asyncio.get_running_loop().create_future()
        self.waiters[qid] = fut
        self.hub.emit("ask", {"id": qid, "kind": "questions", "title": "❓ Claude bertanya", "body": "",
                              "options": [], "questions": qs, "reason": None})
        try:
            value, _ = await fut
        except BaseException:
            self.hub.emit("answered", {"id": qid, "value": None, "label": "Dibatalkan"})
            raise
        finally:
            self.waiters.pop(qid, None)
        answers: dict[str, str] = {}
        if value not in (None, "skip"):
            with contextlib.suppress(ValueError, TypeError):
                raw = json.loads(value)
                texts = {q["question"] for q in qs}
                if isinstance(raw, dict):
                    answers = {str(k): oneline(str(v))[:2000] for k, v in raw.items() if k in texts and str(v).strip()}
        if value is None:
            self.hub.emit("answered", {"id": qid, "value": None, "label": "Dibatalkan"})
            return self.cancelled("Pertanyaan Claude")
        if not answers:
            self.hub.emit("answered", {"id": qid, "value": "skip", "label": "Claude memutuskan sendiri"})
            return PermissionResultDeny(message=SKIP_ANSWER_MSG)
        self.hub.emit("answered", {"id": qid, "value": "", "answers": answers, "label": " · ".join(answers.values())})
        return self.questions_result(inp, answers)

    async def can_use_tool(self, tool: str, inp: dict[str, Any], ctx: ToolPermissionContext) -> Any:
        if tool == "AskUserQuestion":
            return await self.ask_questions_web(inp)
        if tool in self.session_allow:
            return PermissionResultAllow()
        if tool == "ExitPlanMode":
            ans, why = await self.ask_web(
                "plan", "📋 Rencana dari Claude", md_html(await self.plan_text(inp) or "(rencana kosong)"),
                [("1", "Ya, mulai dan auto-terima edit"), ("2", "Ya, tapi tanya dulu setiap edit"),
                 ("no", "Tidak, lanjut merencanakan")], reason="Apa yang perlu diubah dari rencananya?")
            return self.cancelled("Persetujuan rencana") if ans is None else self.plan_answer(ans, why)
        title, body, suggestions, rules, where = self.permission_view(tool, inp, ctx)
        note = (f"disimpan di {where}" if where else "") if rules else "sampai claude-code-mini ditutup"
        ans, why = await self.ask_web(
            "permission", f"🔐 {title}", rich_html(body),
            [("yes", "Ya"), ("always", f"Ya, dan jangan tanya lagi untuk {rules or tool}", note),
             ("no", "Tidak, dan beri tahu Claude harus bagaimana")],
            reason="Kasih tahu Claude harus gimana (opsional)")
        return self.cancelled(f"Izin {tool}") if ans is None else self.permission_answer(tool, ans, suggestions, rules, why)

    def cancelled(self, what: str) -> PermissionResultDeny:
        console.print(f"[yellow]✗ {what} dibatalkan[/]")
        if self.fg_active:
            self.interrupted = True
        return PermissionResultDeny(message="User membatalkan permintaan ini.", interrupt=self.fg_active)

    def busy(self) -> bool:
        return super().busy() or self.shell_proc is not None  # !command yang sedang jalan juga "sibuk"

    def interrupt_turn(self) -> bool:
        if self.cancel_questions():  # pertanyaan izin yang menunggu dibatalkan (sekaligus menghentikan giliran)
            return True
        if self.shell_proc is not None:  # !command yang sedang jalan: Stop / Esc mematikannya
            self.shell_stopped = True
            threading.Thread(target=kill_tree, args=(self.shell_proc,), daemon=True).start()
            return True
        return super().interrupt_turn()

    async def choose(self, title: str, labels: list[str]) -> int | None:
        value, _ = await self.ask_web("choice", title, "", [(str(i), lab) for i, lab in enumerate(labels)]
                                      + [("cancel", "Batal")])
        return int(value) if value and value.isdigit() else None

    async def pick_session(self, exclude: str | None = None) -> str | None:
        sessions = session_list(self.repo, exclude)
        if not sessions:
            return None
        i = await self.choose("Lanjutkan percakapan lama di folder ini:", [label for _, label in sessions])
        return sessions[i][0] if i is not None else None

    # --- status untuk browser ---
    def status_snapshot(self) -> dict[str, Any]:
        auto = self.auto_running()
        if self.fg_active:
            working = self.status_text().plain
        elif auto:
            working = f"✻ Claude menanggapi tugas background… ({fmt_dur(time.monotonic() - self.auto_start)} · esc untuk berhenti)"
        elif self.shell_proc is not None:
            working = "! command sedang berjalan… (esc untuk berhenti)"
        else:
            working = ""
        g = self.goal
        return {
            "busy": self.busy() or auto, "working": working, "asking": bool(self.waiters),
            "mode": self.args.mode, "mode_label": MODE_LABEL.get(self.args.mode, self.args.mode), "model": self.args.model, "effort": self.args.effort or "",
            "cost": f"${self.cost_total:.4f}", "ctx": None if self.ctx_pct is None else round(self.ctx_pct),
            "goal": (f"🎯 {clip(oneline(g.condition), 60)} · {g.checks} cek" + (" · ⏸ dijeda" if g.paused else "")) if g else "",
            "pending": [label for _, label in list(self.sent_pending)], "queued": list(self.prompt.queue),
            "tasks": [self.task_line(t, 160).plain.strip() for t in self.running_bg()],
            "session": self.session_id or "",
            "git": self.git_badge(), "is_git": self.git_top not in (None, False),
        }

    async def show_turn_changes(self, files: list[dict[str, Any]]) -> None:
        """GUI: kartu "N file berubah" dengan tombol ke panel Perubahan dan Commit."""
        self.hub.emit("changes", {"files": [{"path": f["path"], "status": f["status"]} for f in files[:200]],
                                  "add": sum(f["add"] for f in files), "del": sum(f["del"] for f in files)})

    def hello(self) -> dict[str, Any]:
        return {"repo": str(self.repo), "name": self.repo.name or str(self.repo), "modes": MODE_LABEL,
                "cycle": MODE_CYCLE, **self.models_payload(), "efforts": EFFORT_LABEL, "windows": WINDOWS,
                "update": update_notice() or ""}

    def completions(self, text: str) -> list[dict[str, str]]:
        """Saran untuk kolom chat: /perintah di awal baris, @path di mana saja."""
        word = re.search(r"(?<!\S)\S*$", text).group(0)  # type: ignore[union-attr]
        if word.startswith("/") and text.lstrip() == word:
            return [{"value": c + " ", "label": c, "meta": clip(self.prompt.commands.get(c) or "", 70)}
                    for c in sorted(self.prompt.commands) if c.startswith(word)][:60]
        if word.startswith("@"):
            with contextlib.suppress(OSError, RuntimeError):
                return [{"value": m, "label": m.strip(), "meta": ""} for m in self.prompt.path_matches(word)][:60]
        return []

    async def handle_api(self, action: str, body: dict[str, Any]) -> dict[str, Any]:
        if action == "send":
            text = str(body.get("text") or "").strip()
            if not text:
                return {"ok": False}
            if self.busy():  # Claude bekerja: pesan susulan / antre / perintah ringan, sama seperti di terminal
                self.submit_while_busy(text)
            else:
                self.prompt.submit(text)  # gemanya dicetak saat pesan diambil loop utama (WebPrompt.read)
        elif action == "stop":
            self.interrupt_turn()
        elif action == "answer":
            return {"ok": self.answer(str(body.get("id")), body.get("value"), str(body.get("reason") or ""))}
        elif action == "mode":
            mode = str(body.get("mode") or "")
            if mode == "cycle":
                self.cycle_mode()
            elif mode in MODES:
                self.args.mode = mode
                if self.client:
                    asyncio.ensure_future(self._call(self.client.set_permission_mode(mode)))
        elif action == "model":
            model = str(body.get("model") or "")
            alias = model.lower() if model.lower() in MODEL_ALIASES else next(
                (k for k, v in MODEL_ALIASES.items() if v == model), None)
            model = MODEL_ALIASES.get(model.lower(), model)
            if model and model != self.args.model:
                try:
                    if self.client:
                        await self.client.set_model(model)
                    self.args.model = model
                    self.args.model_alias = alias
                    console.print(f"[green]✓ Model diganti ke {model}[/]")
                except Exception as e:
                    console.print(f"[red]✗ Gagal mengganti model: {e}[/]")
        elif action == "effort":
            level = str(body.get("effort") or "")
            if level not in EFFORTS and level != "":
                return {"ok": False, "error": "effort tidak dikenal"}
            if level != (self.args.effort or ""):
                if not self.client:
                    return {"ok": False, "error": "Claude belum tersambung"}
                return {"ok": await set_effort(self.client, self, level)}
        elif action == "complete":
            return {"items": self.completions(str(body.get("text") or ""))}
        elif action == "rename":  # sidebar: ganti nama percakapan
            sid, title = str(body.get("id") or ""), oneline(str(body.get("title") or ""))[:100]
            err = await self.check_session(sid)
            if err or not title:
                return {"ok": False, "error": err or "Nama tidak boleh kosong."}
            try:
                await asyncio.to_thread(rename_session, sid, title, str(self.repo))
            except Exception as e:
                return {"ok": False, "error": f"Gagal mengganti nama: {e}"}
        elif action == "delete":  # sidebar: hapus percakapan (browser sudah minta konfirmasi)
            sid = str(body.get("id") or "")
            err = await self.check_session(sid)
            if not err and sid == self.session_id:
                err = "Percakapan yang sedang dibuka tidak bisa dihapus. Pindah atau mulai percakapan baru dulu."
            if err:
                return {"ok": False, "error": err}
            try:
                await asyncio.to_thread(delete_session, sid, str(self.repo))
            except Exception as e:
                return {"ok": False, "error": f"Gagal menghapus: {e}"}
        elif action == "changes":  # panel Perubahan: daftar file + diff (giliran terakhir / belum di-commit / branch)
            view = str(body.get("view") or "uncommitted")
            data = await asyncio.to_thread(collect_changes, self, view if view in DIFF_VIEWS else "uncommitted")
            data.setdefault("files", [])
            return data
        elif action == "actions":  # menu Aksi: script proyek dari .claude-code-mini.json / t3.json
            acts, src = await asyncio.to_thread(load_actions, self.repo)
            return {"items": [{"name": str(a["name"])[:80], "command": clip(str(a["command"]), 160), "source": src}
                              for a in acts]}
        elif action == "upload":  # lampiran dari browser -> file di UPLOAD_DIR, dibaca Claude dengan Read
            return await asyncio.to_thread(save_upload, str(body.get("name") or ""), str(body.get("data") or ""))
        elif action == "sessions":  # sidebar riwayat: percakapan di folder ini, terbaru dulu
            infos = await asyncio.to_thread(session_infos, self.repo, 60)
            return {"current": self.session_id or "", "items": [
                {"id": s.session_id, "title": clip(session_title(s), 120), "when": ago(s.last_modified),
                 "ts": epoch_seconds(s.last_modified), "branch": s.git_branch or ""} for s in infos]}
        else:
            return {"ok": False, "error": "unknown action"}
        return {"ok": True}


def build_web_app(ui: WebUI, hub: WebHub, token: str, cookie: str, launch: list[str] | None = None) -> Any:
    from starlette.applications import Starlette
    from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
    from starlette.routing import Route

    loopback = {"127.0.0.1", "localhost", "::1"}
    secure_headers = {
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                    "img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
                                    "form-action 'none'"),
    }

    def host_ok(request: Any) -> bool:
        host = (request.headers.get("host") or "").lower()
        name = host[1:host.find("]")] if host.startswith("[") else host.rsplit(":", 1)[0]
        if name not in loopback:  # tolak DNS rebinding: nama host harus loopback
            return False
        origin = request.headers.get("origin")
        if origin and (urllib.parse.urlsplit(origin).hostname or "") not in loopback:
            return False
        return True

    def token_ok(value: Any) -> bool:
        return bool(value) and secrets.compare_digest(str(value).encode(), token.encode())

    async def page(request: Any) -> Any:
        if not host_ok(request):
            return PlainTextResponse("forbidden", status_code=403)
        via_url = token_ok(request.query_params.get("t"))
        code = str(request.query_params.get("c") or "")
        if launch and code and secrets.compare_digest(code.encode(), launch[0].encode()):
            launch.clear()  # kode peluncuran hanya berlaku untuk satu kali buka
            via_url = True
        if not (via_url or token_ok(request.cookies.get(cookie))):
            return HTMLResponse(GUI_LOCKED_HTML, status_code=403, headers=secure_headers)
        html = GUI_HTML.replace("__CCM_TOKEN__", json.dumps(token))
        resp = HTMLResponse(html, headers=secure_headers)
        if via_url:  # reload tanpa token di URL tetap bisa (cookie ini tidak dikirim ke situs lain)
            resp.set_cookie(cookie, token, httponly=True, samesite="strict", path="/")
        return resp

    async def events(request: Any) -> Any:
        if not (host_ok(request) and (token_ok(request.query_params.get("t")) or token_ok(request.cookies.get(cookie)))):
            return PlainTextResponse("forbidden", status_code=403)
        q: asyncio.Queue = asyncio.Queue()
        hub.clients.add(q)

        def sse(ev: dict[str, Any]) -> str:  # ASCII saja: surrogate yang terpotong di output tool tidak memutus stream
            return "data: " + json.dumps(ev) + "\n\n"

        async def gen() -> Any:
            try:
                yield sse({"type": "hello", **ui.hello()})
                for ev in list(hub.log):
                    yield sse(ev)
                if hub.status:  # tanpa seq lama: kalau tidak, browser membuangnya sebagai event basi
                    yield sse({**hub.status, "seq": 0})
                yield sse({"type": "ready"})  # akhir putar ulang: mulai dari sini event adalah kejadian baru
                while True:
                    try:
                        ev = await asyncio.wait_for(q.get(), 15)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                        continue
                    if ev is None:
                        break
                    yield sse(ev)
            finally:
                hub.clients.discard(q)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    async def api(request: Any) -> Any:
        if not (host_ok(request) and token_ok(request.headers.get("x-ccmini-token"))):
            return JSONResponse({"ok": False, "error": "forbidden"}, status_code=403)
        try:
            size = int(request.headers.get("content-length") or 0)
        except ValueError:
            size = 0
        if size > UPLOAD_MAX * 3 // 2:  # base64 dari file 25 MB ~ 34 MB; lebih dari itu ditolak sebelum dibaca
            return JSONResponse({"ok": False, "error": f"File terlalu besar (maks {UPLOAD_MAX // 1024 // 1024} MB)."},
                                status_code=413)
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        return JSONResponse(await ui.handle_api(request.path_params["action"], body))

    async def upload_file(request: Any) -> Any:
        """Pratinjau gambar lampiran di gelembung pesan. Hanya file gambar di dalam UPLOAD_DIR, dengan Content-Type
        tetap dari ekstensinya (bukan HTML/SVG: tidak ada yang bisa dijalankan browser dari sini)."""
        if not (host_ok(request) and (token_ok(request.cookies.get(cookie)) or token_ok(request.query_params.get("t")))):
            return PlainTextResponse("forbidden", status_code=403)
        data = await asyncio.to_thread(read_upload_image, request.query_params.get("p") or "")
        if data is None:
            return PlainTextResponse("not found", status_code=404)
        return Response(data[0], media_type=data[1], headers={
            "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'", "Content-Disposition": "inline"})

    return Starlette(routes=[Route("/", page), Route("/events", events), Route("/upload", upload_file),
                             Route("/api/{action}", api, methods=["POST"])])


async def start_web_server(make_app: Any, port: int) -> tuple[Any, asyncio.Task, int]:
    """Jalankan uvicorn di event loop ini, di 127.0.0.1. Kalau port terpakai, coba port berikutnya.
    make_app(port) membuat aplikasinya setelah port-nya pasti."""
    import socket

    import uvicorn

    class QuietServer(uvicorn.Server):  # Ctrl+C diurus script ini sendiri, bukan uvicorn
        def install_signal_handlers(self) -> None:
            pass

        @contextlib.contextmanager
        def capture_signals(self) -> Any:
            yield

    sock = None
    for cand in [port, *range(port + 1, port + 20), 0] if port else [0]:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if not WINDOWS:  # di Windows SO_REUSEADDR malah membolehkan dua proses memakai port yang sama
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", cand))
        except OSError:
            s.close()
            continue
        sock = s
        break
    if sock is None:
        raise OSError("tidak ada port kosong untuk GUI")
    config = uvicorn.Config(make_app(sock.getsockname()[1]), log_level="warning", access_log=False, lifespan="off", timeout_graceful_shutdown=1)
    server = QuietServer(config)
    task = asyncio.ensure_future(server.serve(sockets=[sock]))
    for _ in range(200):
        if server.started or task.done():
            break
        await asyncio.sleep(0.05)
    if task.done():
        task.result()  # lempar error start-nya
    return server, task, sock.getsockname()[1]


def open_browser(url: str) -> bool:
    """Buka GUI sebagai jendela aplikasi (Edge/Chrome --app: tanpa address bar & tab); kalau tidak ada, browser bawaan."""
    cands: list[Path] = []
    if WINDOWS:
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if base:
                cands += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                          Path(base) / "Google/Chrome/Application/chrome.exe"]
    elif sys.platform == "darwin":
        cands += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                  Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                  Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    else:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return False  # server tanpa layar: buka lewat SSH tunnel
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
            found = shutil.which(name)
            if found:
                cands.append(Path(found))
    for exe in cands:
        if exe.is_file():
            try:
                subprocess.Popen([str(exe), f"--app={url}"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=not WINDOWS)
                return True
            except OSError:
                continue
    try:
        import webbrowser

        return webbrowser.open(url)
    except Exception:
        return False


async def status_ticker(ui: WebUI, hub: WebHub) -> None:
    """Kirim status (spinner, mode, biaya, antrean, tugas background) ke browser setiap kali berubah."""
    last = None
    while True:
        try:
            snap = ui.status_snapshot()
        except Exception:
            snap = last
        if snap != last:
            hub.emit("status", snap)
            last = snap
        await asyncio.sleep(0.25)


def run_gui(repo: Path, args: argparse.Namespace, resume_id: str | None, continue_last: bool) -> WebUI:
    """Mode --gui: server web lokal + sesi Claude di event loop yang sama, sampai /exit atau Ctrl+C di terminal."""
    global console
    term = console
    hub = WebHub()
    ui = WebUI(repo, args, hub)
    token = secrets.token_urlsafe(24)

    async def main_coro() -> None:
        global console
        hub.loop = asyncio.get_running_loop()
        server = task = None
        try:
            # cookie per port: dua GUI di port berbeda tidak saling menimpa
            launch = [secrets.token_urlsafe(18)]
            server, task, port = await start_web_server(
                lambda p: build_web_app(ui, hub, token, f"ccmini_{p}", launch), args.port)
            url = f"http://127.0.0.1:{port}/?t={token}"
            # Browser dibuka dengan kode sekali pakai: baris perintah proses browser bisa dilihat proses lain (ps),
            # token permanennya tidak ikut di sana. URL ber-token hanya dicetak di terminal ini.
            opened = not args.no_browser and open_browser(f"http://127.0.0.1:{port}/?c={launch[0]}")
            term.print(f"[bold cyan]✻ claude-code-mini GUI[/] · 📂 {rich_escape(str(repo))}")
            term.print(f"  {url}", soft_wrap=True, highlight=False)
            term.print("[dim]  " + ("Browser sudah dibuka. " if opened else "Buka URL di atas di browser. ")
                       + "Biarkan terminal ini terbuka; Ctrl+C (atau /exit di GUI) untuk berhenti.[/]")
            if not opened:
                term.print(f"[dim]  Di server: jalankan di komputermu  ssh -L {port}:127.0.0.1:{port} user@server  "
                           "lalu buka URL itu di browser.[/]", soft_wrap=True)
            stopping = False

            def request_stop() -> None:  # Ctrl+C pertama: tutup sesi dengan rapi; kedua: paksa
                nonlocal stopping
                if stopping:
                    return
                stopping = True
                term.print("\n[dim]Menutup GUI… (Ctrl+C sekali lagi untuk memaksa)[/]")
                release()
                with contextlib.suppress(ValueError):
                    signal.signal(signal.SIGINT, signal.default_int_handler)
                ui.prompt.abort(EOFError())

            release = on_ctrl_c(asyncio.get_running_loop(), request_stop)
            console = WebConsole(hub.emit)
            ticker = asyncio.ensure_future(status_ticker(ui, hub))
            await asyncio.to_thread(clean_uploads)

            async def update_watch() -> None:  # versi baru terdeteksi saat GUI jalan -> beri tahu browser
                note = update_notice(await asyncio.to_thread(check_for_update))
                if note:
                    hub.emit("update", {"text": note})

            asyncio.ensure_future(update_watch())
            try:
                rid, cont = resume_id, continue_last
                if cont and not rid:  # -c: lembar riwayat percakapan terakhir ikut ditampilkan
                    latest = await asyncio.to_thread(session_infos, repo, 1)
                    if latest:
                        ui.new_view("resume", latest[0].session_id)
                if rid:
                    ui.new_view("resume", rid)
                while True:
                    action = await session(ui, rid, cont)
                    cont = False
                    done, rid = after_session(ui, action, repo)
                    if done:
                        break
            except BaseException as e:
                if not isinstance(e, (KeyboardInterrupt, asyncio.CancelledError)):
                    text = explain_error(e, args.buffer_mb) if isinstance(e, Exception) else str(e)
                    hub.emit("fatal", {"text": f"claude-code-mini berhenti karena error: {text}"})
                raise
            finally:
                ticker.cancel()
        finally:
            console = term
            hub.emit("bye", {})
            await asyncio.sleep(0.3)
            hub.close()
            if server is not None:
                server.should_exit = True
                with contextlib.suppress(BaseException):
                    await asyncio.wait_for(task, 5)

    try:
        asyncio.run(main_coro())
    except KeyboardInterrupt:
        console = term
        term.print("\n[dim]GUI dihentikan.[/]")
    return ui


def after_session(ui: UI, action: Any, repo: Path) -> tuple[bool, str | None]:
    """Sesudah satu proses Claude selesai: (selesai?, session id untuk proses berikutnya)."""
    if action == "exit":
        return True, None
    if action == "clear":
        had_goal, cost = ui.goal, ui.cost_total
        ui.reset()
        ui.cost_base = cost  # biaya yang sudah keluar di sesi ini tetap terhitung (seperti saat /resume)
        ui.pending_context.clear()  # output !command / catatan milik percakapan lama
        ui.new_view("clear", None)
        if had_goal or not getattr(ui, "gui", False):  # GUI: lembar baru yang kosong sudah cukup jelas
            console.print("[dim]✻ Percakapan baru dimulai (konteks lama dibuang"
                          + (f' · goal "{rich_escape(clip(oneline(had_goal.condition), 60))}" ikut dibatalkan'
                             if had_goal else "") + ")[/]")
        return False, None
    if isinstance(action, tuple) and action[0] == "resume":
        cost, had_goal = ui.cost_total, ui.goal
        ui.reset()
        ui.cost_base = cost
        ui.pending_context.clear()
        ui.new_view("resume", action[1])
        console.print("[dim]✻ Percakapan lama dilanjutkan"
                      + (f' · goal "{rich_escape(clip(oneline(had_goal.condition), 60))}" tetap tersimpan di percakapan tadi'
                         if had_goal else "") + "[/]")
        return False, action[1]
    # action == "recover": sambung ulang otomatis, lanjutkan percakapan yang sama
    ui.failures += 1
    if ui.failures > MAX_RECOVERY:
        console.print(f"[red]✗ Gagal pulih setelah {MAX_RECOVERY}x percobaan. Script dihentikan.[/]")
        sys.exit(1)
    ui.on_reconnect()
    if ui.session_id:
        console.print(
            f"[yellow]🔄 Menyambung ulang ({ui.failures}/{MAX_RECOVERY})… percakapan dilanjutkan, "
            "konteks tetap ada.[/]\n[dim]Tugas terakhir terhenti. Ketik 'lanjutkan' untuk meneruskan, "
            "atau beri instruksi lain.[/]"
        )
    else:
        console.print(f"[yellow]🔄 Menyambung ulang ({ui.failures}/{MAX_RECOVERY})… "
                      "(percakapan baru, sesi lama belum sempat tersimpan)[/]")
    return False, ui.session_id


def main() -> None:
    if "--setup" in sys.argv[1:]:  # biasanya sudah ditangani bootstrap(); ini cadangan kalau main() dipanggil langsung
        setup()
        return
    p = argparse.ArgumentParser(prog="claude-code-mini",
                                description="claude-code-mini: Claude Code versi mini via API key (Claude Agent SDK)")
    p.add_argument("repo", nargs="?", default=".", help="folder repo yang dikerjakan (default: folder sekarang)")
    p.add_argument("--model", default=DEFAULT_MODEL,
                   help=f"model Claude atau alias {'/'.join(MODEL_ALIASES)} (default: {DEFAULT_MODEL})")
    p.add_argument("--mode", default="acceptEdits", choices=MODES, help="mode izin awal (default: acceptEdits)")
    p.add_argument("--effort", choices=EFFORTS, help="seberapa keras Claude berpikir (default: bawaan model)")
    p.add_argument("--budget", type=float, help="batas biaya maksimal dalam USD, mis. 5")
    p.add_argument("--yolo", action="store_true", help="semua tool jalan tanpa tanya izin - hati-hati!")
    p.add_argument("-c", "--continue", dest="cont", action="store_true", help="lanjutkan percakapan terakhir")
    p.add_argument("-r", "--resume", nargs="?", const="", metavar="SESSION_ID",
                   help="lanjutkan percakapan lama (tanpa ID = pilih dari daftar)")
    p.add_argument("-p", "--print", metavar="PROMPT",
                   help="jalankan satu prompt lalu keluar (exit code: 0 sukses, 1 error, 3 goal belum selesai)")
    p.add_argument("--buffer-mb", type=int, default=DEFAULT_BUFFER_MB,
                   help=f"batas ukuran output tool dalam MB (default: {DEFAULT_BUFFER_MB})")
    p.add_argument("--setup", action="store_true",
                   help="pasang/update library & perintah `claude-code-mini`")
    p.add_argument("--update", action="store_true",
                   help="update ke versi terbaru dari GitHub (script + library)")
    p.add_argument("--set-key", action="store_true",
                   help="simpan / ganti API key (rotate); key dicek dulu ke Anthropic dan tidak tampil di layar")
    p.add_argument("--doctor", action="store_true",
                   help="periksa instalasi: versi, library, perintah, PATH, API key, koneksi")
    p.add_argument("--version", action="store_true", help="tampilkan versi claude-code-mini, SDK, dan Claude Code")
    p.add_argument("--gui", action="store_true",
                   help="buka tampilan GUI di browser (server lokal di 127.0.0.1, tanpa library tambahan)")
    p.add_argument("--port", type=int, default=GUI_PORT,
                   help=f"port GUI (default: {GUI_PORT}; kalau terpakai, dipilih port lain)")
    p.add_argument("--no-browser", action="store_true",
                   help="GUI: jangan buka browser otomatis (mis. di server; buka URL-nya lewat SSH tunnel)")
    p.add_argument("-w", "--worktree", nargs="?", const="", metavar="NAMA",
                   help="kerjakan di git worktree terpisah (branch ccm/NAMA, folder kerja utama tidak tersentuh); "
                        "nama yang sudah ada = lanjutkan worktree itu")
    args = p.parse_args()
    if args.update:  # biasanya sudah ditangani bootstrap()
        update_self()
    if args.print is not None and not args.print.strip():
        p.error("-p butuh isi prompt, mis. -p \"jalankan test\"")
    if args.gui and args.print:
        p.error("--gui tidak bisa digabung dengan -p")
    if args.yolo:
        args.mode = "bypassPermissions"
    args.model_alias = args.model.lower() if args.model.lower() in MODEL_ALIASES else None
    args.model = MODEL_ALIASES.get(args.model.lower(), args.model)

    repo = Path(args.repo).expanduser().resolve()
    if not repo.is_dir():
        sys.exit(f"Folder tidak ditemukan: {repo}")
    args.worktree_info = None
    if args.worktree is not None:
        if not shutil.which("git"):
            sys.exit("--worktree butuh git.")
        repo, info = setup_worktree(repo, args.worktree)
        args.worktree_info = info
        console.print(f"[green]🌿 Worktree {'baru ' if info['created'] else ''}{rich_escape(info['name'])}[/] · branch "
                      f"[cyan]{rich_escape(info['branch'])}[/] [dim](dari {rich_escape(info['base'])})[/]\n"
                      f"[dim]   📂 {rich_escape(str(repo))}[/]")
        if info["created"]:
            run_worktree_setup(repo)

    key_note = resolve_api_key()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print(
            "[red]ANTHROPIC_API_KEY belum di-set.[/] Script ini sengaja hanya jalan pakai API key "
            "supaya tidak memakai kuota subscription."
        )
        console.print("Simpan sekali (key tidak tampil di layar):")
        console.print(f"  [bold]{rich_escape(key_hint())}[/]", soft_wrap=True)
        sys.exit(1)
    if key_note:
        Console(stderr=True).print(f"[dim]{rich_escape(key_note)}[/]")

    if not args.print and not args.gui:
        console.print(
            Panel.fit(
                f"[bold]✻ claude-code-mini[/] [dim](Claude Code via API key)[/]\n"
                f"📂 {repo}\n"
                f"🤖 {args.model} · mode: {args.mode}"
                + (f" · effort: {args.effort}" if args.effort else "")
                + (f" · budget: ${args.budget}" if args.budget else "")
                + "\n[dim]? bantuan · ! shell · @ file · # memori · Esc menghentikan Claude[/]",
                border_style="cyan",
            )
        )
    if args.mode == "bypassPermissions":
        console.print("[bold red]⚠ Mode YOLO: Claude bisa menjalankan command apa pun tanpa bertanya.[/]")
        if hasattr(os, "geteuid") and os.geteuid() == 0 and not os.environ.get("IS_SANDBOX"):
            console.print(
                "[yellow]Catatan: Claude Code menolak mode YOLO kalau dijalankan sebagai root/sudo.[/]\n"
                "[dim]Jalankan sebagai user biasa, atau kalau ini memang container/VM sekali pakai: "
                "IS_SANDBOX=1 claude-code-mini … --yolo[/]"
            )

    if not args.print:
        note = update_notice()
        if note and not args.gui:
            console.print(f"[yellow]⬆ {note}[/]")
        threading.Thread(target=check_for_update, daemon=True).start()  # hasilnya dipakai saat start berikutnya / GUI

    keep_awake()
    resume_id: str | None = None
    continue_last = args.cont
    if args.resume is not None:
        rid = args.resume
        if rid and args.repo == "." and Path(rid).expanduser().is_dir():  # `-r ~/proyek`: itu folder, bukan ID
            repo, rid = Path(rid).expanduser().resolve(), ""
        if rid and list_sessions is not None and rid not in {s.session_id for s in session_infos(repo, 500)}:
            sys.exit(f"✗ Percakapan {rid} tidak ada di folder ini ({repo}).\n"
                     f"  Pilih dari daftarnya dengan: {self_command()} {quote_arg(str(repo))} --resume")
        resume_id = rid or pick_session(repo)
        if not resume_id:
            sys.exit(0)

    ui: UI | None = None
    try:
        if args.gui:
            ui = run_gui(repo, args, resume_id, continue_last)
        else:
            ui = UI(repo, args)
            if resume_id:
                show_history(resume_id, repo)
            while True:
                action = asyncio.run(session(ui, resume_id, continue_last))
                continue_last = False
                done, resume_id = after_session(ui, action, repo)
                if done:
                    break
    except WrongAuthSource as e:
        console.print(
            f"\n[bold red]✗ Dihentikan: Claude memakai auth '{e}', bukan ANTHROPIC_API_KEY.[/]\n"
            "Biar tidak memotong kuota subscription / salah tagihan, cek lagi environment variable-nya."
        )
        sys.exit(1)
    except CLINotFoundError:
        console.print("[red]Binary Claude Code tidak ditemukan.[/] Coba pasang ulang: "
                      f"{self_command()} --setup")
        sys.exit(1)
    except StartFailed as e:
        console.print(
            f"[red]✗ Mesin Claude Code gagal start:[/] {clip(str(e), 300)}\n"
            "[dim]Cek: koneksi internet/proxy ke api.anthropic.com, ANTHROPIC_API_KEY valid, "
            f"lalu update dengan: {self_command()} --setup\n"
            "Detail error dari mesin Claude (kalau ada) tampil di atas pesan ini.[/]"
        )
        sys.exit(1)
    except ClaudeSDKError as e:
        console.print(f"[red]Error SDK: {e}[/]")
        sys.exit(1)
    except KeyboardInterrupt:
        if args.print:  # dihentikan sebelum giliran selesai (mis. saat menyambung): bukan sukses
            sys.exit(130)

    if ui is None:
        return
    gui = " --gui" if args.gui else ""
    if ui.session_id and not args.print:
        console.print(f"[dim]Total biaya: ${ui.cost_total:.4f} · Lanjutkan nanti dengan:[/]"
                      + ("  [dim](goal aktif ikut dipulihkan)[/]" if ui.goal else ""))
        console.print(f"  {self_command()} {quote_arg(str(repo))}{gui} --resume {ui.session_id}", soft_wrap=True)
    elif not args.print:
        console.print("[dim]Sampai jumpa 👋[/]")
    wt = args.worktree_info
    if wt and not args.print:
        console.print(f"[dim]🌿 Pekerjaan ada di branch {rich_escape(wt['branch'])} (worktree {rich_escape(wt['name'])}) · "
                      f"lanjutkan: {self_command()} {quote_arg(wt['top'])} --worktree {wt['name']} · gabungkan: /pr "
                      f"atau git merge {rich_escape(wt['branch'])}[/]", soft_wrap=True)
    if ui.exit_code:
        sys.exit(ui.exit_code)


if __name__ == "__main__":
    main()
