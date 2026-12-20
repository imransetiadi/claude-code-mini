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
import contextvars
import copy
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


def private_dir(path: Path) -> Path:
    """mkdir -p for a folder of ours that holds the user's own content (attachments, pasted screenshots, logs), kept
    readable by this user only (0700). ~/.local/share is world-readable on many Linux systems, so without this another
    account on a shared computer could read them. Windows: per-user profile ACLs already do this; nothing to change."""
    path.mkdir(parents=True, exist_ok=True)
    if not WINDOWS:
        with contextlib.suppress(OSError):
            if path.stat().st_mode & 0o077:
                path.chmod(0o700)
    return path


def private_file(path: Path) -> None:
    """Create a file of ours as 0600 if it doesn't exist yet, and tighten it if it does (prompt history: what the user
    typed can contain secrets, like a shell history, which shells also keep at 0600)."""
    if WINDOWS:
        return
    with contextlib.suppress(OSError):
        if path.exists():
            if path.stat().st_mode & 0o077:
                path.chmod(0o600)
        else:
            os.close(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600))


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


# ---------- language: English (default) or Indonesian ----------
# Every user-visible text is written as T("English", "Indonesian"); T picks by the current language. Texts kept in
# module-level constants are (re)built by functions marked @localized, so /language takes effect immediately.
# Order of precedence: --lang (this run) > CCMINI_LANG > ~/.config/claude-code-mini/config.json > English.
LANGS = {"en": "English", "id": "Bahasa Indonesia"}
LANG_ALIASES = {"en": "en", "english": "en", "inggris": "en", "id": "id", "indonesia": "id", "indonesian": "id",
                "bahasa": "id", "in": "id"}
CONFIG_FILE = CONFIG_DIR / "config.json"


def read_config() -> dict[str, Any]:
    try:
        import json

        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_config(**changes: Any) -> None:
    import json

    data = {**read_config(), **changes}
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_name(".config.json.new")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, CONFIG_FILE)


def lang_code(value: Any) -> str | None:
    return LANG_ALIASES.get(str(value or "").strip().lower())


def detect_lang() -> str:
    argv = sys.argv[1:]
    for i, a in enumerate(argv):  # --lang is read here already, so texts built at import time are right
        if a == "--lang" and i + 1 < len(argv) and lang_code(argv[i + 1]):
            return lang_code(argv[i + 1])  # type: ignore[return-value]
        if a.startswith("--lang=") and lang_code(a.split("=", 1)[1]):
            return lang_code(a.split("=", 1)[1])  # type: ignore[return-value]
    return lang_code(os.environ.get("CCMINI_LANG")) or lang_code(read_config().get("language")) or "en"


LANG = detect_lang()
_LOCALIZED: list[Any] = []


def T(en: str, id_: str) -> str:
    """The text in the current language: T("Done", "Selesai")."""
    return id_ if LANG == "id" else en


def localized(fn: Any) -> Any:
    """Decorator: fn (re)builds module-level texts with T(); run now and again whenever the language changes."""
    _LOCALIZED.append(fn)
    fn()
    return fn


def set_lang(lang: str, save: bool = True) -> None:
    """Switch the language for everything printed from now on (and remember it when save=True)."""
    global LANG
    LANG = lang
    for fn in _LOCALIZED:
        fn()
    if save:
        with contextlib.suppress(OSError):
            write_config(language=lang)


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
        return T(f"Using the new API key ({mask_key(saved)}); this terminal still has the old key in its environment. "
                 "Open a new terminal so other programs use the new key too.",
                 f"Memakai API key baru ({mask_key(saved)}); terminal ini masih membawa key lama di environment-nya. "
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
        return T("user environment variable ANTHROPIC_API_KEY", "environment variable user ANTHROPIC_API_KEY")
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
    where = (T("user environment variable ANTHROPIC_API_KEY", "environment variable user ANTHROPIC_API_KEY")
             if WINDOWS else "~/.config/claude-code-mini/api_key")
    if old:
        print(T(f"Current API key: {mask_key(old)} ({where})", f"API key sekarang: {mask_key(old)} ({where})"))
    elif env:
        print(T(f"API key in this terminal: {mask_key(env)} (not saved permanently)",
                f"API key di terminal ini: {mask_key(env)} (belum tersimpan permanen)"))
    else:
        print(T("No API key saved yet.", "Belum ada API key tersimpan."))
    interactive = is_terminal(sys.stdin)
    if interactive:
        print(T(f"Create a new key at {CONSOLE_KEYS_URL} (it starts with sk-ant-…).",
                f"Buat key baru di {CONSOLE_KEYS_URL} (awalnya sk-ant-…)."))
    key = ""
    for _ in range(3 if interactive else 1):
        try:
            raw = (getpass.getpass(T("Paste the new API key (hidden; empty Enter = cancel): ",
                                     "Tempel API key baru (tidak tampil di layar; Enter kosong = batal): "))
                   if interactive else sys.stdin.readline())
        except (EOFError, KeyboardInterrupt):
            print()
            raw = ""
        k = re.sub(r"\s", "", raw)
        if not k:
            _say("!", T("Cancelled: keeping the old key.", "Dibatalkan: key lama tetap dipakai."), "yellow")
            sys.exit(1)
        if not KEY_RE.match(k):
            _say("!", T("That's not an Anthropic API key (it must start with sk-ant-).",
                        "Itu bukan API key Anthropic (harus diawali sk-ant-)."), "yellow")
            continue
        if k == old:
            _say("✓", T("This key is already saved; nothing changed.",
                        "Key ini sudah yang tersimpan; tidak ada yang diubah."), "green")
            sys.exit(0)
        print(T("→ Checking the key with Anthropic …", "→ Mengecek key ke Anthropic …"), flush=True)
        code = check_api_key(k)
        if code == 200:
            _say("✓", T("Key accepted by Anthropic", "Key diterima Anthropic"), "green")
        elif code in (401, 403):
            _say("!", T(f"Key rejected by Anthropic ({code}): mistyped, deleted, or from another workspace.",
                        f"Key ditolak Anthropic ({code}): salah ketik, sudah dihapus, atau dari workspace lain."),
                 "yellow")
            continue
        else:
            _say("!", T(f"Couldn't verify the key (no connection, code {code}). Saving it anyway.",
                        f"Key belum bisa dicek (tidak tersambung, kode {code}). Key tetap disimpan."), "yellow")
        key = k
        break
    if not key:
        _say("✗", T("Key not changed: keeping the old key.", "Key tidak diganti: key lama tetap dipakai."), "red")
        sys.exit(1)
    try:
        place = store_key(key)
        # Key di environment hanya dianggap "key lama" kalau memang key yang digantikan: sama dengan yang tersimpan,
        # atau belum ada key tersimpan (instalasi manual dengan export). Key lain yang sengaja dipasang di terminal
        # ini (mis. workspace lain lewat direnv) tetap dihormati.
        replaced = [old] + ([env] if not old or env == old else [])
        remember_rotated(*(k for k in replaced if k and k != key))
    except OSError as e:
        _say("✗", T(f"Couldn't save the API key: {e}", f"Gagal menyimpan API key: {e}"), "red")
        sys.exit(1)
    _say("✓", T(f"New API key saved: {mask_key(key)} ({place})",
                f"API key baru disimpan: {mask_key(key)} ({place})"), "green")
    print(T("  claude-code-mini uses the new key right away, also in terminals that are already open.\n"
            "  A claude-code-mini (or GUI) that is already running keeps the old key until you close and reopen it.",
            "  claude-code-mini langsung memakai key baru, juga di terminal yang sudah terbuka.\n"
            "  claude-code-mini (atau GUI) yang sedang jalan masih memakai key lama sampai ditutup dan dibuka lagi."))
    if old or env:
        print(T(f"  Tried it and it works? Delete the old key ({mask_key(old or env)}) at {CONSOLE_KEYS_URL}",
                f"  Sudah dicoba dan jalan? Hapus key lama ({mask_key(old or env)}) di {CONSOLE_KEYS_URL}"))
    found = [] if WINDOWS else startup_key_exports()
    if found:
        spots = ", ".join(f"{tilde(f)}:{n}" for f, n in found)
        _say("!", T(f"The key is also exported manually in {spots}. Other programs that read ANTHROPIC_API_KEY "
                    "still get the key from that line.",
                    f"Key juga di-export manual di {spots}. Program lain yang membaca ANTHROPIC_API_KEY masih "
                    "mendapat key dari baris itu."), "yellow")
        answer = "n"  # Ctrl+C / Ctrl+D di pertanyaan ini = jangan ubah file startup
        if interactive:
            try:
                answer = input(T("  Replace that line so it loads the saved key? [Y/n] ",
                                 "  Ganti baris itu supaya memuat key yang tersimpan? [Y/n] ")).strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
        if interactive and answer in ("", "y", "ya", "yes"):
            try:
                replace_startup_exports(found)
                _say("✓", T("Replaced. New terminals load the saved key.",
                            "Diganti. Terminal baru memuat key yang tersimpan."), "green")
            except OSError as e:
                _say("!", T(f"Couldn't update the file: {e}", f"Gagal mengubah file: {e}"), "yellow")
        else:
            print(T(f"  Replace that line yourself with:\n    {LOAD_KEY_LINE}",
                    f"  Ganti sendiri baris itu dengan:\n    {LOAD_KEY_LINE}"))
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

            print(T("→ The old virtualenv is unusable (Python too old / broken), recreating it …",
                    "→ Virtualenv lama tidak bisa dipakai (Python terlalu lama / rusak), dibuat ulang …"), flush=True)
            shutil.rmtree(VENV_DIR, ignore_errors=True)
    if not VENV_PY.exists():
        print(T(f"→ Creating a virtualenv at {VENV_DIR} …", f"→ Membuat virtualenv di {VENV_DIR} …"), flush=True)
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
                print(T("✗ Couldn't create the virtualenv. Use Python from python.org or:\n"
                        "    winget install -e --id Python.Python.3.13\nthen run this script again with that Python.",
                        "✗ Gagal membuat virtualenv. Pakai Python dari python.org atau:\n"
                        "    winget install -e --id Python.Python.3.13\nlalu jalankan script ini lagi dengan Python itu."))
            else:
                print(T("✗ Couldn't create the virtualenv. On Ubuntu/Debian, install the venv package first:\n"
                        "    sudo apt install -y python3-venv\nthen run this script again.",
                        "✗ Gagal membuat virtualenv. Di Ubuntu/Debian pasang dulu paket venv:\n"
                        "    sudo apt install -y python3-venv\nlalu jalankan script ini lagi."))
            return False
    print(T(f"→ Installing {', '.join(REQUIREMENTS)} …", f"→ Memasang {', '.join(REQUIREMENTS)} …"), flush=True)
    r = subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-U",
                        *REQUIREMENTS])
    if r.returncode != 0:
        print(T("✗ pip install failed (see the messages above). Check your internet connection / proxy and try again.",
                "✗ pip install gagal (lihat pesan di atas). Cek koneksi internet / proxy lalu coba lagi."))
        if WINDOWS:
            print(T("  If it says 'Access is denied' / WinError 5 / 32: close every claude-code-mini window that is "
                    "still running (its library files are in use), then try again.",
                    "  Kalau pesannya 'Access is denied' / WinError 5 / 32: tutup dulu semua jendela claude-code-mini "
                    "yang masih jalan (file library-nya sedang dipakai), lalu ulangi."))
        return False
    if OPTIONAL_REQUIREMENTS:
        r = subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-U",
                            "--only-binary=:all:", *OPTIONAL_REQUIREMENTS], capture_output=True, text=True)
        if r.returncode != 0:
            print(T(f"  ({', '.join(OPTIONAL_REQUIREMENTS)} skipped: no prebuilt package for Python "
                    f"{sys.version_info.major}.{sys.version_info.minor} yet. No problem, claude-code-mini "
                    "works normally without it.)",
                    f"  ({', '.join(OPTIONAL_REQUIREMENTS)} dilewati: belum ada paket siap pakai untuk Python "
                    f"{sys.version_info.major}.{sys.version_info.minor} ini. Tidak masalah, claude-code-mini tetap "
                    "jalan normal.)"), flush=True)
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
                            "Summary: " + T("claude-code-mini command (created by --setup)",
                                            "perintah claude-code-mini (dibuat oleh --setup)") + "\n",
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
        raise OSError((r.stdout + r.stderr).strip()[-500:] or T(f"{exe} was not created", f"{exe} tidak terbentuk"))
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
        _say("✓", T("Claude Code engine: claude.exe bundled with claude-agent-sdk",
                    "Mesin Claude Code: claude.exe bawaan claude-agent-sdk"), "green")
    elif native:
        _say("✓", T("Claude Code engine: claude.exe installed on this computer",
                    "Mesin Claude Code: claude.exe yang terpasang di komputer ini"), "green")
    else:
        _say("!", T("The Claude Code engine (claude.exe) wasn't installed: the claude-agent-sdk package for this "
                    "computer (e.g. Windows ARM64) doesn't include it. Install it once in PowerShell:",
                    "Mesin Claude Code (claude.exe) tidak ikut terpasang: paket claude-agent-sdk untuk komputer ini "
                    "(mis. Windows ARM64) tidak membawanya. Pasang sekali di PowerShell:"), "yellow")
        print(T("    irm https://claude.ai/install.ps1 | iex\n  or use the x64 version of Python, then run --setup again.",
                "    irm https://claude.ai/install.ps1 | iex\n  atau pakai Python versi x64, lalu ulangi --setup."))
    bash = git_bash()
    if bash:
        _say("✓", T(f"Git Bash: {bash} (Claude runs commands through Bash)",
                    f"Git Bash: {bash} (Claude menjalankan command lewat Bash)"), "green")
    else:
        _say("!", T("Git for Windows isn't installed: Claude will run commands through PowerShell.\n"
                    "  Installing Git is recommended (Claude Code works best with Bash), then open a new terminal:",
                    "Git for Windows belum terpasang: Claude akan menjalankan command lewat PowerShell.\n"
                    "  Disarankan pasang Git (Claude Code paling lancar dengan Bash), lalu buka terminal baru:"),
             "yellow")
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
            broken = T(f'claude-code-mini: its virtualenv is broken or missing. '
                       f'Run the installer again or: python3 \\"{dst}\\" --setup',
                       f'claude-code-mini: virtualenv-nya rusak atau hilang. '
                       f'Jalankan lagi installer atau: python3 \\"{dst}\\" --setup')
            tmp.write_text(f'#!/bin/sh\nexport CCMINI_LAUNCHER=1\n'
                           f'[ -x "{VENV_PY}" ] || {{ echo "{broken}" >&2; exit 1; }}\n'
                           f'exec "{VENV_PY}" "{dst}" "$@"\n')
            tmp.chmod(0o755)
            os.replace(tmp, LAUNCHER)
    except OSError as e:
        _say("✗", T(f"Couldn't create the claude-code-mini command: {e}",
                    f"Gagal membuat perintah claude-code-mini: {e}"), "red")
        print(T(f"  You can still run it with: {quote_arg(str(VENV_PY))} {quote_arg(str(dst))} <repo-folder>",
                f"  Tetap bisa dijalankan dengan: {quote_arg(str(VENV_PY))} {quote_arg(str(dst))} <folder-repo>"))
        sys.exit(1)
    _say("✓", T(f"Libraries installed ({VENV_DIR})", f"Library terpasang ({VENV_DIR})"), "green")
    _say("✓", T(f"Created the claude-code-mini command ({LAUNCHER} → {dst})",
                f"Perintah claude-code-mini dibuat ({LAUNCHER} → {dst})"), "green")
    setup_desktop_app()  # ikon aplikasi (05_desktop_app.py)
    if WINDOWS:
        windows_engine_notes()
    if os.environ.get("CCMINI_INSTALLER"):  # install.sh / install.ps1 mengurus PATH, API key dan pesan penutupnya
        return
    paths = os.environ.get("PATH", "").split(os.pathsep)
    if not any(same_dir(p, BIN_DIR) for p in paths):
        if WINDOWS and any(same_dir(p, BIN_DIR) for p in win_user_env("Path").split(";")):
            _say("!", T(f"{BIN_DIR} is in your user PATH, but this terminal hasn't picked it up yet: "
                        "open a new terminal.",
                        f"{BIN_DIR} sudah ada di PATH user, tapi belum terbaca di terminal ini: buka terminal baru."),
                 "yellow")
        elif WINDOWS:
            _say("!", T(f"{BIN_DIR} isn't on your PATH yet. Run this in PowerShell (just once):",
                        f"{BIN_DIR} belum ada di PATH. Jalankan ini di PowerShell (sekali saja):"), "yellow")
            print(f"    {path_hint()}")
        else:
            _say("!", T("~/.local/bin isn't on your PATH yet. Run this (just once):",
                        "~/.local/bin belum ada di PATH. Jalankan ini (sekali saja):"), "yellow")
            print(f"    {path_hint()}")
    if not os.environ.get("ANTHROPIC_API_KEY") and not saved_key():
        _say("!", T("ANTHROPIC_API_KEY isn't set. Save it once with (the key stays hidden):",
                    "ANTHROPIC_API_KEY belum di-set. Simpan sekali dengan (key tidak tampil di layar):"), "yellow")
        print(f"    {key_hint()}")
    example = T(r"C:\path\to\repo", r"C:\path\ke\repo") if WINDOWS else T("/path/to/repo", "/path/ke/repo")
    if not same:
        print(T(f"\nTry: claude-code-mini {example}\n"
                f"Install a new version (after git pull / editing {src.name}) with: "
                f"{PY_CMD} {quote_arg(str(src))} --setup",
                f"\nCoba: claude-code-mini {example}\n"
                f"Versi baru (setelah git pull / edit {src.name}) dipasang dengan: {PY_CMD} {quote_arg(str(src))} --setup"))
    else:
        print(T(f"\nTry: claude-code-mini {example}  ·  libraries updated",
                f"\nCoba: claude-code-mini {example}  ·  library sudah diperbarui"))


# Versi rilis (GitHub Releases, tag vX.Y.Z, CHANGELOG.md). Dinaikkan saat rilis; workflow release memastikan tag dan
# angka ini sama. --update tetap membandingkan isi file (sha), jadi perbaikan di main juga sampai ke user.
VERSION = "1.0.0"
GITHUB_REPO = "imransetiadi/claude-code-mini"
UPDATE_FILE = DATA_DIR / "update-check.json"

# ---------------------------------------------------------------- log ke file (untuk melacak masalah)
# Isi pesan/prompt user TIDAK dicatat: hanya kejadian (start, sambung, error, hasil giliran, limit). API key dan
# folder home disensor sebelum ditulis. Matikan dengan CCMINI_NO_LOG=1; pindahkan dengan CCMINI_LOG_DIR.
LOG_DIR = Path(os.environ.get("CCMINI_LOG_DIR") or DATA_DIR / "logs")
LOG_FILE = LOG_DIR / "claude-code-mini.log"
LOG = logging.getLogger("claude_code_mini")
LOG.addHandler(logging.NullHandler())
LOG.propagate = False
_SECRET_RE = re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}")
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def redact(text: str) -> str:
    """API key Anthropic -> disensor, folder home -> ~ (supaya log dan bundle --doctor aman dibagikan)."""
    text = _SECRET_RE.sub(T("sk-ant-…(redacted)", "sk-ant-…(disensor)"), text)
    home = str(Path.home())
    return text.replace(home, "~") if len(home) > 1 else text


class _RedactFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def setup_logging() -> None:
    """Log berputar: claude-code-mini.log (maks 1 MB) + 3 cadangan. Gagal menulis = diam (log tidak boleh mengganggu)."""
    if os.environ.get("CCMINI_NO_LOG") or any(not isinstance(h, logging.NullHandler) for h in LOG.handlers):
        return
    from logging.handlers import RotatingFileHandler

    class _QuietHandler(RotatingFileHandler):
        def handleError(self, record: logging.LogRecord) -> None:  # mis. Windows: file dipakai proses /paralel lain
            pass

    try:
        if os.environ.get("CCMINI_LOG_DIR"):  # a folder the user chose: created if needed, its permissions left alone
            LOG_DIR.mkdir(parents=True, exist_ok=True)
        else:
            private_dir(LOG_DIR)
        handler = _QuietHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8", delay=True)
    except OSError:
        return
    handler.setFormatter(_RedactFormatter("%(asctime)s [%(process)d] %(levelname)s %(message)s"))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)


def write_doctor_bundle(report: str) -> Path | None:
    """--doctor --bundle: zip berisi hasil --doctor, log, dan prefs.json (semuanya disensor) untuk dilampirkan ke
    laporan bug. Ditulis di folder sekarang."""
    import zipfile

    out = Path.cwd() / f"claude-code-mini-doctor-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    try:
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("doctor.txt", redact(_ANSI_RE.sub("", report)))
            for p in sorted(LOG_DIR.glob("claude-code-mini.log*")) if LOG_DIR.is_dir() else []:
                with contextlib.suppress(OSError):
                    z.writestr(f"logs/{p.name}", redact(p.read_text(encoding="utf-8", errors="replace")))
            prefs = CONFIG_DIR / "prefs.json"
            if prefs.is_file():
                with contextlib.suppress(OSError):
                    z.writestr("prefs.json", redact(prefs.read_text(encoding="utf-8", errors="replace")))
    except OSError:
        return None
    return out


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
    print(T(f"→ Downloading the latest claude-code-mini.py ({ref}) …",
            f"→ Mengunduh claude-code-mini.py terbaru ({ref}) …"), flush=True)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "claude-code-mini"})
        with http_open(req, 60) as r:
            data = r.read()
        ast.parse(data.decode("utf-8"))
        if b"def bootstrap" not in data:
            raise ValueError(T("not claude-code-mini.py", "bukan claude-code-mini.py"))
    except Exception as e:
        _say("✗", T(f"Couldn't fetch the latest version from {url}: {e}",
                    f"Gagal mengambil versi terbaru dari {url}: {e}"), "red")
        sys.exit(1)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    dst = DATA_DIR / "claude-code-mini.py"
    new_sha = blob_sha(data)
    if dst.exists() and blob_sha(dst.read_bytes()) == new_sha:
        _say("✓", T("Already up to date. Libraries are still checked and updated.",
                    "Sudah versi terbaru. Library tetap diperiksa dan diperbarui."), "green")
    else:
        tmp = DATA_DIR / ".claude-code-mini.py.new"
        tmp.write_bytes(data)
        os.replace(tmp, dst)
        _say("✓", T("claude-code-mini updated to the latest version.",
                    "claude-code-mini diperbarui ke versi terbaru."), "green")
    with contextlib.suppress(OSError):
        UPDATE_FILE.write_text(json.dumps({"checked": time.time(), "remote": new_sha}), encoding="utf-8")
    sys.exit(subprocess.call([sys.executable, str(dst), "--setup"], env={**os.environ, "CCMINI_LANG": LANG}))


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
    print(f"claude-code-mini {VERSION} ({f['script'] or '?'}) · Python {sys.version.split()[0]}"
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
    bundle = "--bundle" in sys.argv[1:]
    captured = io.StringIO()
    if bundle:  # semua yang dicetak juga disimpan untuk doctor.txt di dalam zip
        real = sys.stdout

        class _Tee(io.TextIOBase):
            def write(self, s: str) -> int:
                captured.write(s)
                return real.write(s)

            def flush(self) -> None:
                real.flush()

            def isatty(self) -> bool:
                return real.isatty()

            def fileno(self) -> int:
                return real.fileno()

        sys.stdout = _Tee()

    def row(mark: str, label: str, text: str, hint: str = "") -> None:
        nonlocal bad, warn
        bad += mark == "✗"
        warn += mark == "!"
        _say(mark, f"{label:<10} {text}", {"✓": "green", "!": "yellow", "✗": "red"}[mark])
        if hint:
            print(f"             → {hint}")

    print("⚛ claude-code-mini --doctor")
    f = install_facts()
    remote = ""
    offline = os.environ.get("CCMINI_NO_UPDATE_CHECK") or os.environ.get("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")
    with contextlib.suppress(Exception):
        if offline:
            raise RuntimeError(T("version check disabled", "cek versi dimatikan"))
        req = urllib.request.Request(
            f"https://api.github.com/repos/{os.environ.get('CCMINI_REPO') or GITHUB_REPO}/contents/claude-code-mini.py"
            f"?ref={os.environ.get('CCMINI_REF') or 'main'}",
            headers={"User-Agent": "claude-code-mini", "Accept": "application/vnd.github+json"})
        with http_open(req, 8) as r:
            remote = str(json.load(r).get("sha") or "")
    where = tilde(Path(__file__).resolve())
    if remote and f["script"] and not remote.startswith(f["script"]):
        row("!", T("Version", "Versi"), T(f"{VERSION} ({f['script']}, {where}) · a newer version is on GitHub",
                                          f"{VERSION} ({f['script']}, {where}) · ada versi lebih baru di GitHub"),
            "claude-code-mini --update")
    else:
        row("✓", T("Version", "Versi"), f"{VERSION} ({f['script'] or '?'}, {where})"
            + (T(" · same as GitHub", " · sama dengan GitHub") if remote else
               T(" · couldn't compare with GitHub", " · belum bisa dibandingkan dengan GitHub")))
    row("✓", T("System", "Sistem"), f"{platform.system()} {platform.release()} · {platform.machine()} · Python "
                                    f"{sys.version.split()[0]} ({sys.executable})")
    if f["sdk"] and f["rich"] and f["prompt_toolkit"]:
        row("✓", T("Libraries", "Library"),
            f"claude-agent-sdk {f['sdk']} · rich {f['rich']} · prompt_toolkit {f['prompt_toolkit']}")
    else:
        row("✗", T("Libraries", "Library"), T("incomplete in ", "belum lengkap di ") + tilde(VENV_DIR),
            f"{PY_CMD} {quote_arg(os.path.abspath(__file__))} --setup")
    if f["engine"]:
        row("✓", T("Engine", "Mesin"), T(f"Claude Code {f['engine']} (bundled with claude-agent-sdk)",
                                         f"Claude Code {f['engine']} (bawaan claude-agent-sdk)"))
    elif shutil.which("claude"):
        row("✓", T("Engine", "Mesin"), T(f"Claude Code from PATH ({shutil.which('claude')})",
                                         f"Claude Code dari PATH ({shutil.which('claude')})"))
    else:
        row("✗", T("Engine", "Mesin"), T("Claude Code not found", "Claude Code tidak ditemukan"),
            T("run --setup again; on Windows ARM64 install it with: irm https://claude.ai/install.ps1 | iex",
              "jalankan --setup lagi; di Windows ARM64 pasang lewat: irm https://claude.ai/install.ps1 | iex"))
    on_path = any(same_dir(x, BIN_DIR) for x in os.environ.get("PATH", "").split(os.pathsep))
    if LAUNCHER.exists() and on_path:
        row("✓", T("Command", "Perintah"), T(f"{tilde(LAUNCHER)} (on PATH)", f"{tilde(LAUNCHER)} (ada di PATH)"))
    elif LAUNCHER.exists():
        row("!", T("Command", "Perintah"), T(f"{tilde(LAUNCHER)} exists, but {tilde(BIN_DIR)} isn't on PATH",
                                             f"{tilde(LAUNCHER)} ada, tapi {tilde(BIN_DIR)} belum ada di PATH"),
            path_hint())
    else:
        row("✗", T("Command", "Perintah"), T("the claude-code-mini command hasn't been created",
                                             "perintah claude-code-mini belum dibuat"),
            f"{PY_CMD} {quote_arg(os.path.abspath(__file__))} --setup")
    apps = desktop_app_paths()
    if apps:
        row("✓", T("App icon", "Ikon aplikasi"), ", ".join(tilde(p) for p in apps))
    elif WINDOWS or sys.platform == "darwin" or linux_has_desktop():
        row("!", T("App icon", "Ikon aplikasi"), T("not installed", "belum terpasang"),
            f"{PY_CMD} {quote_arg(os.path.abspath(__file__))} --setup")
    env_key, stored =os.environ.get("ANTHROPIC_API_KEY", "").strip(), saved_key()
    key = stored if stored and (not env_key or key_hash(env_key) in rotated_hashes()) else env_key
    if not key:
        row("✗", "API key", T("not set", "belum ada"), key_hint())
    else:
        src = T("saved", "tersimpan") if key == stored else T("from this terminal's environment",
                                                              "dari environment terminal ini")
        code = check_api_key(key)
        if code == 200:
            row("✓", "API key", T(f"{mask_key(key)} ({src}) · accepted by Anthropic",
                                  f"{mask_key(key)} ({src}) · diterima Anthropic"))
        elif code in (401, 403):
            row("✗", "API key", T(f"{mask_key(key)} ({src}) · rejected by Anthropic ({code})",
                                  f"{mask_key(key)} ({src}) · ditolak Anthropic ({code})"),
                T(f"create a new key at {CONSOLE_KEYS_URL}, then: {key_hint()}",
                  f"buat key baru di {CONSOLE_KEYS_URL}, lalu: {key_hint()}"))
        else:
            row("!", "API key", T(f"{mask_key(key)} ({src}) · couldn't check: api.anthropic.com is unreachable "
                                  f"(code {code})",
                                  f"{mask_key(key)} ({src}) · belum bisa dicek: api.anthropic.com tidak terjangkau "
                                  f"(kode {code})"),
                T("check your internet connection, proxy, or firewall", "cek koneksi internet, proxy, atau firewall"))
    if shutil.which("git"):
        row("✓", "Git", T("installed", "terpasang") + (f" · Git Bash: {git_bash()}" if WINDOWS and git_bash() else ""))
    else:
        row("!", "Git", T("not installed (optional; /rewind and branch info need git)",
                          "belum terpasang (opsional; /rewind dan info branch butuh git)"),
            "winget install -e --id Git.Git" if WINDOWS else
            ("xcode-select --install" if sys.platform == "darwin" else "sudo apt install -y git"))
    logs = sorted(LOG_DIR.glob("claude-code-mini.log*")) if LOG_DIR.is_dir() else []
    if os.environ.get("CCMINI_NO_LOG"):
        row("✓", "Log", T("disabled (CCMINI_NO_LOG)", "dimatikan (CCMINI_NO_LOG)"))
    else:
        size = sum(p.stat().st_size for p in logs if p.is_file())
        row("✓", "Log", f"{tilde(LOG_FILE)}" + (f" · {size // 1024} KB" if logs else T(" · none yet", " · belum ada"))
            + ("" if bundle else T(" · attach to bug reports: claude-code-mini --doctor --bundle",
                                   " · lampirkan ke laporan bug: claude-code-mini --doctor --bundle")))
    print()
    if bad:
        _say("✗", T(f"{bad} problem{'s' if bad != 1 else ''} to fix"
                    + (f", {warn} warning{'s' if warn != 1 else ''}" if warn else "") + ".",
                    f"{bad} masalah perlu diperbaiki" + (f", {warn} peringatan" if warn else "") + "."), "red")
    elif warn:
        _say("!", T(f"Usable, with {warn} warning{'s' if warn != 1 else ''}.",
                    f"Bisa dipakai, dengan {warn} peringatan."), "yellow")
    else:
        _say("✓", T("All good.", "Semua beres."), "green")
    if bundle:
        out = write_doctor_bundle(captured.getvalue())
        if out:
            _say("✓", T(f"Bundle for bug reports: {out}", f"Bundle untuk laporan bug: {out}"))
            print(T("  It contains the output above, the logs, and prefs.json; API keys and your home folder are "
                    "redacted.",
                    "  Isinya hasil di atas, log, dan prefs.json; API key dan folder home sudah disensor."))
        else:
            _say("✗", T(f"Couldn't write the bundle in {Path.cwd()}", f"Bundle tidak bisa ditulis di {Path.cwd()}"),
                 "red")
    sys.exit(1 if bad else 0)


def bootstrap() -> None:
    setup_windows_console()
    if sys.version_info < (3, 10):
        sys.exit(T(f"✗ Requires Python 3.10 or newer (this is {sys.version.split()[0]}).",
                   f"✗ Butuh Python 3.10 atau lebih baru (sekarang {sys.version.split()[0]})."))
    if "--setup" in sys.argv[1:]:  # dikerjakan sebelum library berat di-import (lihat setup())
        setup()
        sys.exit(0)
    if "--update" in sys.argv[1:]:
        update_self()
    if "--remove-app" in sys.argv[1:]:
        remove_desktop_app()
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
        sys.exit(T(f"✗ The libraries still can't be imported after installation.\n"
                   f"  Try manually: {quote_arg(str(VENV_PY))} -m pip install -U {reqs}",
                   f"✗ Library masih belum bisa di-import setelah instalasi.\n"
                   f"  Coba manual: {quote_arg(str(VENV_PY))} -m pip install -U {reqs}"))
    if VENV_PY.exists() and Path(sys.prefix).resolve() != VENV_DIR.resolve():
        check = subprocess.run([str(VENV_PY), "-c", DEPS_CHECK], capture_output=True)
        if check.returncode == 0:
            _reexec_in_venv()  # sudah terpasang sebelumnya -> langsung pakai
    print(T("The required libraries (claude-agent-sdk, rich, prompt_toolkit) are missing or need an update.",
            "Library yang dibutuhkan (claude-agent-sdk, rich, prompt_toolkit) belum terpasang / perlu diperbarui."),
          flush=True)
    if not is_terminal(sys.stdin):
        sys.exit(T(f"Run once: {PY_CMD} {quote_arg(sys.argv[0])} --setup\n"
                   f"or install manually: {PY_CMD} -m venv {quote_arg(str(VENV_DIR))} && "
                   f"{quote_arg(str(VENV_PY))} -m pip install -U {reqs}",
                   f"Jalankan sekali: {PY_CMD} {quote_arg(sys.argv[0])} --setup\n"
                   f"atau pasang manual: {PY_CMD} -m venv {quote_arg(str(VENV_DIR))} && "
                   f"{quote_arg(str(VENV_PY))} -m pip install -U {reqs}"))
    try:
        ans = input(T(f"Install automatically to {VENV_DIR}? (no {'admin' if WINDOWS else 'sudo'} needed) [Y/n] ",
                      f"Pasang otomatis ke {VENV_DIR}? (tidak butuh {'admin' if WINDOWS else 'sudo'}) [Y/n] ")
                    ).strip().lower()
    except (EOFError, KeyboardInterrupt):
        sys.exit(1)
    if ans not in ("", "y", "ya", "yes"):
        sys.exit(T("Cancelled.", "Dibatalkan."))
    if not install_deps():
        sys.exit(1)
    _reexec_in_venv()


# ---------- ikon aplikasi (src/app/icon-*.png, dirakit tools/build.py; jangan diedit di sini) ----------
APP_ICON_256 = """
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
P3/+kLPttmzZwv79+y8qKT5ryR+z+M7HjJn/chGQOWkGHc3VNJyp6LHM0Jk9ezZLly4d0qELCwspKyvj1KlTNDc389WvfpUHHnig32pG0WiUn/zkJ7zx
xhtDqHok4vdZ1zW6fC3UnznAyX0bOHPoPTrbG3A400hyZ6Coov9nSlWYUFSGze7k3PGP0SLhy14OjIUCGJ95AEIwb/nDzFvxBYTS940SCmgRjdqqvRz6
4Dec3L8RX2sd6FpsC+7w6D9d13nppZfiDUL72iCjqioPPfQQOTk5zJ07l/z8/CErQ03T4rv5Ej/DnZZL2ao/w2KzxZNgLu/iwGKzUbbqy5w++F4snffC
g97V1RXv1DNYotEo06dP53vf+x4VFRWsWLEinjnYG+ay53/+53/6dSIOFEMZQDQSov70furPHODAtheZOm8ts296gAlFpSgWtfdx1EEognnLv0BHUzXl
m346DIM9+ow7BaBrGtmFc1mw5s9RLZY+TVwhoLmmkn1bXuDYrjfxtzdcSHYRw2v4mEuB559/nry8PBYsWNCrYJtlq+64445L7tlPjN/3Og66flH1W13X
mFyykqz8WcMj/PExh6z82UwuWcGBbb9GJIzfpSrwXuo6NE0jLy+P/Pz8frckq6pKeXk5zz//PD6fb9hr/5spwL7WWvZv/QUn9rzD9IV3Ubryy2RMLO79
OdNBtVhYsPYvOHv0A8NCGmc9CcbX2WI85BOK5uFOy+31ppgavWL7S7zxL3/K3nd/jr+jKbald+Qu11wKJIal+uJSe+/N3gL79+/v9309S5BZrA4ml6xC
VYf/OlVVYXLJaixWx0Xn0J+S2rdvH01NTf2Ox6WUoaIonDp1ih/96Efx5dZIYeQjqPg7mti7+QXe+NeHqdj+EtFIqFcLX9fBnZbLhKLSeObpeGLcKQCh
qHjSJ/Z6M4SAYJePHb/7AVt+/TQttZXdkktGGkVR2LdvH+vWrbvkQ9/fMaqqqvibv/kbNmzY0G/uQKIC0HUNZ3ImmXkzL9vx1/vnQWbeTJyejG4PeiQS
6ddk37hxI9/85jepqqoa8ng0NTWxbt069u3bN2pdf8ykrZbak2z59dPs+N0PCHb5+nzuPOkTx+VGonGlAHRdIy1nCjMW39vr7yPhMB+/9Rx7Nv2EcCgw
JuaYoihs2bKFZ599dtDNKoUQ7Nq1iyeffJLNmzdfsghpt1lT13GlZJPkSR9UxG8wJLnTcaVkd8ujHsgy5t133+XJJ59k165dgx6Pjo4Onn32WbZs2TIm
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
RK5CYII=
"""
APP_ICON_512 = """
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
9re516IvMmFR5s0330wsFhtX+t8YQ0NDA+3t7SOm1oc+HwZ1HR0dtLa2ntPbD4PA8BEWaIaPoYWGYRFieH/09/dn743B37vYfyciw1EAICVruA9g3/fH
tfZDuJDNZG2kA5BKpfjggw/42te+RlVV1biyAEuXLh12Lfpi45zjiiuuYMmSJePu/Xd1dbF582ZSqdSYVzzMVbsxWBAE9PX10dfXN+bXnex7Q6TQdDdL
WRrcSxvt40Kw1rJr165hF48ZiXOO6dOnc+utt5ZE42Ot5bbbbmP69OnjHv9vbm5m586dF+x6i+XeECm04v9EESlhxhja2trYvHnzuF/DWsvtt9/OjBkz
imJRnOE455gxYwa33XbbhBrvzZs3c+LECTW8IheYAgCRCyyVSrFu3Tq6urrGnQVYtGgRK1asKOqCs3ChnEWLFk2o+n/dunVavltkCigAELnAwmGApqam
cQcAyWSSVatWjWs64VRwzlFdXc2qVatIJpPjDgCamprYtWtXSQx3iJQ6vctELjBjDCdPnmTDhg0TWhb3hhtu4Oqrry7KLEAQBFx99dUTWo7ZOcf69es5
efKk0v8iU0ABgMgUCIKA9957b8SpbcMJiwHvvvtuotFooS/nPNFolC9/+csTKv5rb2/n/fffL8oAR6QcKQAQmQLGGPbs2cO2bdsmlN6+4447uOKKK4qq
kQyCgEWLFnH77beP+zWstWzbto09e/ao9y8yRRQAiEyBsMDtnXfeybuBTD5BEDB37lzuueeeMc+Pv5A8z+Oee+5h7ty5457739vby9q1a8ddKCkiY6cA
QGSKGGPYtGkTBw8eHHcjZ63l7rvv5tJLLy2KLEAQBCxcuJC777573JkNYwwHDhzILucrIlNDAYDIFLHW0trayjvvvDPuxjtscO+7776iyAJ4nsd99903
oYAkCALeffddWltbVf0vMoX0bhOZQul0mrfffpvPPvtsQlmA++67j0WLFhU0CxAEAYsXL+a+++6bUO//+PHjvPXWW0WR0RCpJAoARKaQMYa9e/eyfv36
cQcAQRCwYMECVq9eXdAZAdFolNWrVzN//vxxN97GGNavXz/uNRJEZPwUAIhMobDg7Y033uDMmTMTavS+8pWvsGzZsoL0nIMgYPny5dx7770T+lmcOXOG
N954Y9yFkSIyfgoARKZYOOVt06ZN406dO+eor6/nG9/4BrW1tVO6OqBzjtraWv7iL/6C+vr6cX9vay0ffPAB27dv19i/SAHoXScyxYwxdHZ28uqrr9LZ
2Tnunq9zjltuuYVVq1ZN+TWsWrWKW265ZdyNvzGGjo6OCf8MRGT8FACIFIC1ls2bN/Phhx9OKAuQTCb55je/OWWLA4WL/jzwwAPjXvM/vP6GhoYJXb+I
TIzeeSIFEPaAX3755Qn1gIMg4Morr2TNmjUTapBHI9zw54EHHmDx4sUTKvzr6OjgpZdeoqOjQ71/kQJRACBSIMYYNmzYwIYNGybcCN57773cf//9F7Qx
NcZw//33T6jwL3yd9evXs3HjRjX+IgWkAECkQMLlgZ9//nlOnz49oVqAZDLJd77zHVasWHFBhgKCIGDlypV8+9vfnlCmwRjDqVOneOGFF7Tsr0iBKQAQ
KSBjDA0NDaxdu3ZCjWEQBMybN48HH3xw0usBgiDg8ssv54c//CHz5s2b0GsbY1i7di0NDQ1q/EUKTAGASAEZYzh79izPPvssR44cmVBBXBAELFu2jAcf
fJBZs2ZNShAQBAGXXHIJDz744ITXHLDWcuTIEZ577jnN+xcpAgoARArMWsvHH3/Myy+/TDqdntBrOee48847eeihh6ivr59Qgx0EATNnzuShhx7izjvv
nHCBoe/7vPTSS3z88ceq/BcpAnoXihSBdDrNK6+8QmNj44QbR2MM99xzDz/+8Y/HnbIPhxR+8pOfcO+99074nKy1bN++nVdeeWXCQY6ITA4FACJFwFpL
S0sL//Iv/zKhgkDIZAHCIOCRRx5h2bJlOOdG1YMPj1u6dCmPPPIIX/7ylzHGTKj3Hxb+Pfnkk9rxT6SIFH4/0QmaPXs2QB3wnYE/z9HX10cqlSr0aYqM
ytGjR5k2bRpLly6dlNe79NJLWblyJel0miNHjtDT05N9LgwywkY/CAIuvvhiVq9ezUMPPcSSJUsmbV2B559/nueff54gCDT2LyUhFosRj8dzPdUBPAl0
tLa2Fvo0J0QBgEiRMMbg+z6HDh1iyZIlzJkzZ8INsHOOadOmcdNNN3HNNdcA0NXVhe/72VR8IpGgvr6eO++8k+9///v8+Z//OTNmzJiUIsJw34PHH3+c
U6dOqfcvJaMSAoBIoU9ARD4XVso/8cQTPPbYYxMu5IPMeH48HufWW2/lhhtu4MiRI+zdu5e2tjYAZs6cyeLFi5k/fz6JRCKbDZiMazl+/DhPPPEEzc3N
avxFiowCAJEiY61lw4YNPP300/zgBz8gFotNSibAOUc8Hmfx4sVceeWV5w0BTFbDD59ve/zMM8+wceNGNf4iRUjvSpEiFAQBL7zwAq+99tqkru8fNvLp
dBrf97NDAUEQTPr3ee2117Lj/iJSfBQAiBShcMOcX/3qV6xfv76ketDWWtavX8+vfvUrbfUrUsRK51NFpMJYazl27Bh/93d/x0cffVQSQYC1lo8++ohf
/vKXtLS0lMQ5i1QqvTtFipi1lt27d/PYY4+xd+/eom5QrbU0NTXxt3/7t1rtT6QE6B0qUuSstTQ0NPDYY4+xf//+omxYrbXs37+fX/ziF3z44YdFeY4i
ci69S0VKgLWWjRs38sgjj/DJJ58UVQNrreXTTz/l5z//uSr+RUqI3qkiJcIYw8aNG/npT39KQ0MD1tqCFtgZY7DWsmXLFh5++GE2bNiggj+REqIAQKSE
WGtpbGzkr//6r/n9739PKpUqSI/bWovv+7z++us8/PDD7NixQz1/kRKjhYBESkw43v6zn/2MPXv28I1vfIOZM2dO+lz+fN//xIkTPPvsszz77LNa4lek
RCkAEClB1lo6Ojp48skn2b17N9/85je54YYbiMViF2zhHWst/f39bNmyhV//+tds3LgR3/fV+IuUqHIJABzg53pCY5JSrowxpNNp3nvvPXbt2sVXv/pV
vv71r7Nw4UIikciotwAe6XuE36epqYkXX3yR3/3ud5w4caLgNQgiF1Kee9sHymJ5y3IJAAJAW/5JRbLWcurUKX7zm9/w7rvvctddd3HvvfeyePFiqqqq
zlnrfzTCRt8Yw9mzZ9m/fz9vvPEGb775JocPH8Y5p16/VLIUmU5nySv7AEA9FKkE4X1+6NAhnnrqKV5//XVWrFjBTTfdxHXXXUd9fT3JZJJI5PO3fBgQ
DH6P+L5Pd3c37e3tbN26lXXr1rF161ZaW1uzDb/eU1IJ8tznKZQBKCoOZQBEsj3z48eP87vf/Y4333yTmTNncvnll3P55Zdz2WWXMWPGDKqrq6murgag
u7ub7u5uTpw4wYEDB9i/fz8HDhygra2N3t7ebKOvhl8EUABQdNJAX64n9KEllcgYg+d5+L7P0aNHaW5u5r333iMajRKPx/E8L5sNCHcE7OvrI5VKZf9/
+BoilShP29GLAoCi4gOduZ4Iey9TMT1KpBgNHq8PgoCenp6cx6nBF/lcngCggzLJOJdLAJACzuR6QhkAkXPpPSGSX7jK5TDOMMyss1JTLqW8KeB0rif0
YSciImMxUgDgnCuLDEBZBADTp08fNgOgqmURERmrPO3GmRkzZqQu1IJbU6nkA4BYLMaJEycATua8QAUAIiIyBiNkAE62t7eXRV1ZyQcA6XQ6bOBbyDEu
M8IvUkRE5Bx5Oo4pMm1NWXQsS75lbGhoCL88Bpwd+rwqm0VEZCw8zxuuge8l09bQ2NhY6NOcsJIPAAZpIfPLOYcyACIiMhZ5MgC9zrmWQp/fpF1noU9g
ErWRmZ95HmUARERktPK0GWeMMScKfX6TpZwCgG7gcK4nIpFIWYzXiIjIhWWMOWfPjCEOA12FPsfJUhYBwMCypV1AU67n84zniIiIZI1QN9aEAoDiMrDU
rw/sy/W853mqAxARkRFZa/MFAPuAdDlMAYQyCQAG/TKaGGYmQJ6UjoiICJB3yLiHYbLMpaosAoCtW7eGX+4lRyGgMYZoNFro0xQRkSIXjUaHCwA6GQgA
tm/fXujTnBRlEQAMchQ4lOsJFQKKiEg+I2SLDxhjjhb6HCdTuQUAZ4AduZ6IRCKqAxARkWFZa/MFADucc2fG8nrFrmxaxIGNGXwyAcB5uzR4nqc6ABER
GVYkEhmuADAg07b45dSRLJsrGfRLaUR1ACIiMkZ5xv+z2eVymQEAZRQAbNu2LfxyD8MsCBSLxVQHICIi5zHGEIvFhnv6EJm2ZXDReckrmwBgkBPAplxP
5EnviIhIBRthmHiztba93DqQZRUApNNpyNQBfEBm28ZzeJ6XL8ITEZEKFYvFhisU7wc2pNNpv7q6utCnOanKKgAIf3nGmM1kNgc6j4YBRERksDD9P0zb
0Oac+xCgt7d3bC9c5MoqANi+fXv4CzxIphjwPLFYTMMAIiKSNUJ2eBtw2BjDhx9+WOhTnVRlFQBAZhhgYGOgtcB55ZoaBhARkcHydAwD4B3nXFc5Tf8L
ld0VGWPCNQHeBY7nOkbDACIiApk2Ix6PD/f0ceBda21ZTf8LlV0AMGiN5j3AllzHxGIxLQokIiJEIpF8a8Q0kNljpqym/4XKLgCAzDCAtbYLeIthVgXM
E/GJiEiFiMfj+dL/bxljusux9w9lGgAMGgZ4CziS65hEIqG9AUREKpi1lkQiMdzTh4G3y7XxhzINABobG3HOEQTBXjLFgOeJRCIqBhQRqWAjDAevDYKg
yTlXNtv/DlWWAQBAW1sb1toU8CrQPfR5YwxVVVUqBhQRqUAjtAFdwKvW2lRNTU2hT/WCKdsAYPr06QAYYzaQZ00AbRAkIlJ5YrFYvixwozFmI0B3d/fo
X7TElG0AsGPHjvDLE8BL5CgGtNZSVVVV6FMVEZEpZIzJVwcWAC+lUqkT1trBG82VnbINAEIDBRyvMrCT01DxeFxZABGRChKJRPLNBPsUeDUSiZTl3P/B
yjoACCO3dDq9H3g51zGe5ykLICJSIYwxJJPJfEvCv9zb23vAOVeWc/8HK+sAADINvOd5DngRaM51TCKRUBZARKQCRKPRfFP/jgAvJhIJVwmLxZV9ANDQ
0BB+uZPMUMB5PM8jmUxqRoCISBkLK//zrAHzf40xu4wxg9uOslX2AQBkGnhjjG+MeRplAUREKtIoev/POOf8gYXkyl5FBAD9/f0453DObSMzFHD+D8Ja
qqurlQUQESlDxhiqq6vz9f5f9H1/u3OuYraMr4gAYNCUwDTwDHAo13HxeDxfdCgiIiUqkUjkq/w/BDwTiUTS1lq2bNkyhlcuXRURAECmh2+MwfO8HcD/
znVMGCFWSvQnIlIJPM/Ll+F1wL9aa3cC9PX1Ffp0p0zFBABbtmzB8zyCzODOkwyzOmA0GiWZTBb6dEVEZJIkk8l8NV47gKcG2gY++uijQp/ulKmoru6x
Y8eor68nGo2eGvhdr8r1M4hEIqRSKdLpdKFPWUREJiAWi1FXVzdc778f+HkQBG+X+6p/uVRMBiBkjMH3fYwxLwD/L9cx1lpqamq0XbCISAkbxWf5O8AL
1tqyX/Uvl4rKAAC0trZSX1+PtfYs0AbcA5yX8w+Xgezv7y/0KYuIyDhUV1fnG9I9ATzknNsViUTKftW/XCqyixtGe8aYtcDTwx1XXV2dr2pURESKVDwe
p7q6Ot8hT3me9461lkqZ9z9UxWUAIJMFmDFjBsaYwBizB/hjYO7Q4wZmDWTXERARkeLneR51dXXkWc53M/CjIAhO+b5PY2PjGF69fFRkBgDgqquuwjmH
tfYg8N+AjlzHxWIxLRAkIlIiwuncsVhsuEM6jDGP+75/KJFI8KUvfanQp1wwFZkBANi9ezezZ88O/7oPmAncmOvYaDRKEASkUqlCn7aIiOSRTCapqanJ
12n7J+fcE57npZ1zvP3224U+5YKp2AAAMkMB8+fPxzmXBnYDK4EFQ48zxhCNRvF9X1MDRUSKVDwep66uLl/V//vOub8yxpw0xlRk4d9gFR0AQCZatNbi
ed4ZMptBrAJqhh43cAypVKpiC0ZERIpVJBLhoosuyjfu3wL8wBizHTJ7xLS1tRX6tAuq4gOAkydPMmfOHJxzBEFw0GZCx9ty/Ww8z1NRoIhIkbHWUldX
l2/WVh/wC8/znnMDH96D9oipWBUfAEBmKGDWrFkYYxywwxgzF1ie69hIJIK1VusDiIgUAWMMdXV1VFVV5Tvsf1lrH3XO9QEVt+LfcBQADBhUD9APbAeu
Ay7NdWwkEsEYo6JAEZECMsZQU1NDMpnMV/T3HvBfnHOfpdPpip3yl0vFTgPMpaenJxzfPwT8BNif67hwmok2DRIRKZxkMjnSNO39zrmfGGMOAtrufQhl
AAZpa2tjzpw5AFhrjzjnPgPuIMdSweHMAOecMgEiIlMsmUzm2+QHoB34K9/33/A8D+ccW7ZsKfRpFxUFAEO0trYye/bssMjvYzLFI7cC5+0laYwhFosR
BAG+7xf61EVEKkJVVdVI0/26gb8BnvY8zwFs37690KdddBQA5BAGAYAjUw9QBdxEjiGTMAhQJkBE5MIbRePvA//DOfdLY0wKVPQ3HAUAw2htbQ2HA3xg
C1APLAPOyzcpCBARufDCtH+exj8AnnLO/Y0xpssYo8Y/DwUAebS0tISZgF7gAzIbBl3LMEFAPB7HOafhABGRSRQWXtfW1uZr/B3wrDHmR8aYk5FIRGP+
I9AsgBEM2iqyzRjzEPDicMcaY6itrR1pHWoRERmlcKrfCI0/wMvAf3XOtTnn6O3tLfSpFz1lAEbQ0tLCnDlzSCQS+L7fZYzZBFwO5NxCKhwOsNaSSqW0
YqCIyDiFK/yNMM8f4FUyc/2blyxZwsmTJ5X6HwUFAKPQ2tpKfX09nucRBMEZYD0wH7iKHMMBkNlBMBKJ4Pu+9g4QERmjSCSSXeEvT+PvgJeMMT90zh1O
JBK0trbS0NBQ6NMvCQoARqmlpYVZs2bhnMNa2wGsA2YB/45hgoBIJEIsFiOdTmsXQRGRUYrH41x00UX51vaHTMHf/3HOPQg0x+NxfN/XuP8YKAAYg5aW
Fi655JKwUe8C1hljvgAsYZh6Cs/zsjMEVBwoIjI8Y0y20j/Prn4AKeAp4EfGmOMLFizg1KlTFb+971gpABij48ePM2fOHPr6+ohEIj1BELxvjLFkNg+K
5fo/1lri8TjWWnzfV12AiMgQnudRU1NDTU3NSMV+PcDfO+d+Cpz0fZ+uri6N+Y+DAoBxOHbsGHPnzsVaizGm1xizHjgDrCDHssHweXFgNBolCAINCYiI
DIjH46MZ74fM8r4/Ax631nYFQUAymdSY/zhprtoEXX/99QRBQBAEnrX268AvyMwSGFYQBHR3dw/efEhEpOJYa7Mb+ozQ64fM5mwPO+eeN8akrbUa758g
ZQAmKCwONMa42traXf39/Q3AImDhcP8nXDRI2QARqVSxWGy0U/wA3gf+cyqVej1c21/j/ROnAGAStLa2MmvWLPr7+wGOGGPeBS4CriHPzzgSiWRrA9Lp
tGoDRKTshWP9dXV1RKPRkQ7vA/4V+CGwIywM1Hj/5FAAMEnCvQMikQhBEJzxPO9d51wHmWmCtcP9v7A2IJwpoGyAiJQjY0x2I59RjPUDtAKPOeceNcYc
DztIavwnjwKASdTS0sK8efPwfR9jTJ8x5gNgG5nhgEvz/V/P87LDAs451QaISFkIOzl1dXVUV1fjeSM2Ow7YAPwgGo0+GwRBXziDqrGxsdCXU1ZUBHiB
LF++PPu1MWb+wGIVa8gMDeQVBAG9vb309PRod0ERKVnRaJRkMkkikRhNkR9AB/A08Lgx5kj4jxrvvzCUAbhAWltbmT17NsYYnHMd1tp/c859CiwA5uX7
v8YYotEoiUQiHFJQfYCIlIxoNEptbS21tbXEYrHRpPsd0AD82Dn3hDHmZDgcqpT/haMA4AJqbW3li1/8Ir29vRhj0sBu59zbxph+4IsMs2ZAaHAgEKbN
NDQgIsUoTPWHi/nE4/HR7oraDvwj8CNr7QbAN8aQSqXYuXNnoS+rrGkIYIosX74c51yYEYgYY+4iU9l6OxAfzWsEQUB/fz9nz56lv79fwYCIFJy1llgs
RlVVVXYn1FHqB941xvx3Y8w76XQ6FX5Gbt++vdCXVREUAEyxlStXDl4O+AvGmD8FvkdmKeFRCfcV6Ovro7e3V8sLi8iUMsZkpzGHxcuj7O1DJt2/E/gn
4HmgPezxf+lLX+KFF14o9OVVDAUABXDddddl5/4HQYC19nLgW8B/Is8CQrmk02lSqRR9fX309/drPQERuSCMMdnNzcJGfxQV/UMdIjOv/6lIJLJ/8AZp
GuufegoACmj58uXhkADOOQtcY4x5APg6MH+sr5dOp+nv788+FAyIyEQMbvTDxzgafYBm4EVjzDPADudcEASB0v0FpgCgCIT7CQAYYzzn3FLgAeA/MI5A
ADLBgO/7pFIp+vv78X1fswlEJC9jDNZaIpEI0WiUWCxGJBIZb6MPmYb/VeAZYCuQXelMPf7CUwBQJMIgIMwIABHgajLZgD8FrmScszbCFQbD4YJUKpX9
+0D2odCXLyJTzBhzToMfNvphgz+GMf2hAuBT4BVjzIvGmJ1BEGRz/drEp3goACgy119/Pb7vZytprbUmCILLgK8C/xFYCtRM5HuEjX4QBPi+nw0GwkeY
KRgcGChIECkdgxvvwQ2953l4npdt9MO/h8dMUBfQCLwCvJpKpfbFYjEHkEqlqKmpYePGjYX+0cggCgCK2IoVK7J7A6TTaSKRyAzn3L8H7gfuJLOo0Kjn
3IwkbPTD4GBwIDB4+GDonyJSOGHDPfhPa+05Df/gv09CQz9YABwG1gKvGmM2GmNOhJ8XkUiEhoaGQv+IZBgKAErA4GJBAOdcFFg8sJbAncANwCwmMRgQ
ERmGA46TGdP/A/CWc67JGJMCsuudaIy/+CkAKCFLly7lzJkzTJs2DcgsDOR5XhK4wjl3B7AKWAbMBGKFPl8RKRsp4DNgO/AO8G/AHmNMV9gx+aM/+iM2
bdqk8f0SogCgRF1//fWEO2QBYYagZmDjoZXAHwM3khkmuAhlB0Rk9ALgDJl5+5uBzc65D4wxh5xzXeEwgqbylTYFAGVg2bJlwOdjgAMpuAgwA1gMLAGu
GfjzCqCOEfYhEJGK0gN0khnP30Gmp98I7Emn0+2e52Wr+MPhSKX4S58CgDKzcuVKqqqq6OzsPOffgyCw1tqLjTHznHOLyQQCiwYe84FaIAFUoeEDkXLk
A2eBXjK9+8PAPqAJ2GeM2eucOwacNsb4g4t9+/r6iEaj7Nixo9DXIJNIAUCZCwsIw1RdaFCWoJpMNmAaMGfgMZdM9uBiMsMHF5HJGsSB6KBHpNDXJyL4
ZMbow0cf0EGmkT896M9W4Kgx5hjQBnSl0+lua60/9AXPnj1LNBrVbnxlTgFABbr++usxxmSnGA5ljKG/v59oNDq0sbeDHgbVFYgUg4BMZX4w6JENClKp
VCoWi+Wctjt4vY/GxsZCX4dMMQUAco5rr72WdDpNPD6qHYpFpAT09fXheZ569CIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIi
IiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIi
IiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIiIik+D/A2Zuf54sMPYEAAAAAElFTkSuQmCC
"""


# ---------- aplikasi desktop: ikon yang bisa diklik (macOS, Linux, Windows) ----------
# --setup (dan installer) memasang ikon yang menjalankan `claude-code-mini --app`:
#   macOS   ~/Applications/Claude Code Mini.app: pilih folder (atau seret folder ke ikonnya), pilih Terminal/GUI,
#           lalu Terminal dibuka. Applet AppleScript dari osacompile (selalu ada di macOS), ikonnya diganti.
#   Linux   ~/.local/share/applications/claude-code-mini.desktop (menu aplikasi; Terminal=true, aksi "GUI" lewat
#           klik kanan). Hanya kalau ada desktop (bukan server lewat SSH).
#   Windows shortcut di Start Menu (biasa + GUI) dan Desktop yang menjalankan claude-code-mini.exe --app.
# --app tanpa folder: jendela pilih folder (macOS osascript, Linux zenity/kdialog, Windows tkinter/PowerShell),
# atau ditanya di terminal kalau tidak ada. Kalau berhenti karena error, jendela terminal ditahan sampai Enter.
# CCMINI_NO_APP=1 melewati pemasangan ikon; --remove-app menghapusnya.
APP_NAME = "Claude Code Mini"
APP_ID = "local.claude-code-mini.app"
MAC_APP = Path.home() / "Applications" / f"{APP_NAME}.app"
LINUX_APPS = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications"
LINUX_DESKTOP = LINUX_APPS / "claude-code-mini.desktop"
APP_ICON_DIR = DATA_DIR / "icons"


def _icon_bytes(size: int) -> bytes:
    import base64

    return base64.b64decode(APP_ICON_256 if size == 256 else APP_ICON_512)


def icns_bytes() -> bytes:
    """File .icns berisi PNG: ic08/ic13 (256 = 128@2x), ic09/ic14 (512 = 256@2x). Ukuran kecil diturunkan macOS."""
    import struct

    p256, p512 = _icon_bytes(256), _icon_bytes(512)
    body = b"".join(kind + struct.pack(">I", len(data) + 8) + data
                    for kind, data in ((b"ic08", p256), (b"ic13", p256), (b"ic09", p512), (b"ic14", p512)))
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def ico_bytes() -> bytes:
    """File .ico dengan satu gambar PNG 256x256 (didukung sejak Windows Vista; ukuran kecil diturunkan Windows)."""
    import struct

    png = _icon_bytes(256)
    return struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22) + png


def _write_atomic(path: Path, data: bytes, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.new")
    tmp.write_bytes(data)
    if mode is not None:
        tmp.chmod(mode)
    os.replace(tmp, path)


def _applescript_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def mac_applescript(launcher: Path) -> str:
    """Skrip applet macOS. Folder terakhir dibaca dari config.json (diisi `--app`), jadi satu sumber dengan Python."""
    import shlex

    q = _applescript_str
    term, gui, cancel = T("Terminal", "Terminal"), T("GUI (browser)", "GUI (browser)"), T("Cancel", "Batal")
    prompt = q(T("Pick the project folder for Claude Code Mini:", "Pilih folder proyek untuk Claude Code Mini:"))
    ask = f'({q(T("Open ", "Buka "))} & p & {q(T(" in:", " pakai:"))})'
    return f"""-- Dibuat oleh `claude-code-mini --setup`; dibuat ulang setiap --setup (perubahan manual akan hilang).
on run
	set defLoc to path to home folder
	try
		set lastP to do shell script "/usr/bin/plutil -extract app_folder raw -o - " & quoted form of {q(str(CONFIG_FILE))}
		set defLoc to (POSIX file lastP) as alias
	end try
	try
		set f to choose folder with prompt {prompt} default location defLoc
	on error number -128
		return
	end try
	launchIn(POSIX path of f)
end run

on open dropped
	set p to POSIX path of (item 1 of dropped)
	if p does not end with "/" then set p to do shell script "dirname " & quoted form of p
	launchIn(p)
end open

on launchIn(p)
	try
		set r to display dialog {ask} buttons {{{q(cancel)}, {q(gui)}, {q(term)}}} default button {q(term)} cancel button {q(cancel)} with title {q(APP_NAME)} with icon note
	on error number -128
		return
	end try
	set cmd to {q(shlex.quote(str(launcher)))} & " --app " & quoted form of p
	if button returned of r is {q(gui)} then set cmd to cmd & " --gui"
	if application "Terminal" is running then
		tell application "Terminal" to do script cmd
	else
		-- Terminal yang baru dibuka langsung punya satu jendela: pakai itu, jangan buka jendela kedua
		tell application "Terminal" to activate
		repeat 50 times
			tell application "Terminal" to set c to count of windows
			if c > 0 then exit repeat
			delay 0.1
		end repeat
		tell application "Terminal"
			if (count of windows) > 0 then
				do script cmd in window 1
			else
				do script cmd
			end if
		end tell
	end if
	tell application "Terminal" to activate
end launchIn
"""


def _ours_mac(app: Path) -> bool:
    import plistlib

    try:
        with open(app / "Contents" / "Info.plist", "rb") as f:
            return plistlib.load(f).get("CFBundleIdentifier") == APP_ID
    except (OSError, ValueError):
        return False


def install_mac_app(launcher: Path = LAUNCHER, dest: Path = MAC_APP) -> list[Path]:
    import plistlib
    import tempfile

    if dest.exists() and not _ours_mac(dest):
        raise OSError(T(f"{dest} already exists and wasn't made by claude-code-mini",
                        f"{dest} sudah ada dan bukan buatan claude-code-mini"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".ccm-app-") as tmp:
        src, app = Path(tmp) / "launcher.applescript", Path(tmp) / dest.name
        src.write_text(mac_applescript(launcher), encoding="utf-8")
        r = subprocess.run(["osacompile", "-o", str(app), str(src)], capture_output=True, text=True)
        if r.returncode != 0:
            raise OSError(f"osacompile: {(r.stderr or r.stdout).strip()[:300]}")
        res, plist = app / "Contents" / "Resources", app / "Contents" / "Info.plist"
        with open(plist, "rb") as f:
            info = plistlib.load(f)
        icon = info.get("CFBundleIconFile") or "applet"
        for old in res.glob("*.icns"):
            old.unlink()
        (res / "Assets.car").unlink(missing_ok=True)  # ikon bawaan osacompile ada di sini juga (macOS baru)
        (res / (icon if icon.endswith(".icns") else icon + ".icns")).write_bytes(icns_bytes())
        info.pop("CFBundleIconName", None)
        info.update(CFBundleIdentifier=APP_ID, CFBundleName=APP_NAME, CFBundleDisplayName=APP_NAME,
                    CFBundleIconFile=icon,
                    NSAppleEventsUsageDescription=T("Claude Code Mini opens Terminal to run claude-code-mini.",
                                                    "Claude Code Mini membuka Terminal untuk menjalankan claude-code-mini."))
        with open(plist, "wb") as f:
            plistlib.dump(info, f)
        # isi bundle berubah -> tanda tangan ad-hoc ulang (tanpa ini Apple Silicon bisa menolak membukanya)
        subprocess.run(["codesign", "--force", "--deep", "-s", "-", str(app)], capture_output=True)
        if dest.exists():
            shutil.rmtree(dest)
        os.replace(app, dest)
    os.utime(dest)  # Finder/Dock membaca ulang ikonnya
    lsreg = ("/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/"
             "lsregister")
    if Path(lsreg).exists():
        subprocess.run([lsreg, "-f", str(dest)], capture_output=True)
    return [dest]


def desktop_exec_arg(s: str) -> str:
    """Satu argumen untuk baris Exec= file .desktop (spesifikasi freedesktop: kutip ganda + escape)."""
    if s and not any(c in s for c in ' \t\n"\'\\><~|&;$*?#()`%'):
        return s
    return '"' + "".join("\\" + c if c in '"`$\\' else c for c in s).replace("%", "%%") + '"'


def linux_desktop_entry(launcher: Path, icon: Path) -> str:
    exe = desktop_exec_arg(str(launcher))
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name={APP_NAME}",
        "Comment=" + T("Claude Code on an API key: pick a project folder and start",
                       "Claude Code dengan API key: pilih folder proyek lalu mulai"),
        f"Exec={exe} --app %f",
        f"Icon={icon}",
        "Terminal=true",
        "Categories=Development;",
        "Keywords=claude;ai;code;anthropic;",
        "StartupNotify=false",
        "Actions=gui;",
        "",
        "[Desktop Action gui]",
        "Name=" + T("Open in the browser (GUI)", "Buka di browser (GUI)"),
        f"Exec={exe} --app --gui",
        "",
    ])


def linux_has_desktop() -> bool:
    """Ada lingkungan desktop? (Server lewat SSH: tidak perlu ikon.)"""
    if any(os.environ.get(k) for k in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_CURRENT_DESKTOP")):
        return True
    return any(shutil.which(x) for x in ("gnome-shell", "plasmashell", "xfce4-panel", "cinnamon", "mate-panel",
                                         "lxqt-panel", "budgie-panel"))


def install_linux_app(launcher: Path = LAUNCHER, entry: Path = LINUX_DESKTOP, icon_dir: Path = APP_ICON_DIR) -> list[Path]:
    icon = icon_dir / "claude-code-mini.png"
    _write_atomic(icon, _icon_bytes(512))
    _write_atomic(entry, linux_desktop_entry(launcher, icon).encode("utf-8"), 0o755)  # +x: "trusted" di GNOME
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(entry.parent)], capture_output=True)
    return [entry]


def _powershell(script: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    import base64

    enc = base64.b64encode(("[Console]::OutputEncoding = [Text.Encoding]::UTF8\n" + script).encode("utf-16-le"))
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                           "-EncodedCommand", enc.decode()], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env={**os.environ, **(env or {})}, timeout=60)


def win_start_menu() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def win_shortcuts() -> list[tuple[Path, str]]:
    """(file .lnk, argumen). Desktop dicari lewat PowerShell (bisa dialihkan ke OneDrive)."""
    menu = win_start_menu()
    out = [(menu / f"{APP_NAME}.lnk", "--app"), (menu / f"{APP_NAME} (GUI).lnk", "--app --gui")]
    r = _powershell("[Environment]::GetFolderPath('Desktop')")
    desk = r.stdout.strip()
    if r.returncode == 0 and desk and os.environ.get("CCMINI_NO_DESKTOP_ICON") != "1":
        out.append((Path(desk) / f"{APP_NAME}.lnk", "--app"))
    return out


def install_windows_app(launcher: Path = LAUNCHER) -> list[Path]:
    icon = APP_ICON_DIR / "claude-code-mini.ico"
    _write_atomic(icon, ico_bytes())
    made = []
    for lnk, args in win_shortcuts():
        lnk.parent.mkdir(parents=True, exist_ok=True)
        r = _powershell("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:CCM_LNK)\n"
                        "$s.TargetPath = $env:CCM_TARGET; $s.Arguments = $env:CCM_ARGS\n"
                        "$s.IconLocation = $env:CCM_ICON + ',0'; $s.WorkingDirectory = $env:USERPROFILE\n"
                        "$s.Description = $env:CCM_DESC; $s.Save()",
                        {"CCM_LNK": str(lnk), "CCM_TARGET": str(launcher), "CCM_ARGS": args, "CCM_ICON": str(icon),
                         "CCM_DESC": T("Claude Code on an API key", "Claude Code dengan API key")})
        if r.returncode != 0 or not lnk.exists():
            raise OSError(T(f"couldn't create {lnk}: ", f"gagal membuat {lnk}: ") + (r.stderr or r.stdout).strip()[:300])
        made.append(lnk)
    return made


def install_desktop_app() -> list[Path] | None:
    """Pasang ikon aplikasi untuk OS ini. None = dilewati (CCMINI_NO_APP=1 atau Linux tanpa desktop)."""
    if os.environ.get("CCMINI_NO_APP") == "1":
        return None
    if WINDOWS:
        return install_windows_app()
    if sys.platform == "darwin":
        return install_mac_app()
    if linux_has_desktop() or LINUX_DESKTOP.exists():
        return install_linux_app()
    return None


def desktop_app_paths() -> list[Path]:
    """Ikon aplikasi yang sudah terpasang."""
    if WINDOWS:
        menu = win_start_menu()
        return [p for p in (menu / f"{APP_NAME}.lnk", menu / f"{APP_NAME} (GUI).lnk") if p.exists()]
    if sys.platform == "darwin":
        return [MAC_APP] if _ours_mac(MAC_APP) else []
    return [LINUX_DESKTOP] if LINUX_DESKTOP.exists() else []


def remove_desktop_app() -> None:
    """--remove-app: hapus ikon aplikasi (perintah claude-code-mini tetap ada)."""
    setup_windows_console()
    gone: list[Path] = []
    if WINDOWS:
        for lnk, _ in win_shortcuts():
            if lnk.exists():
                lnk.unlink()
                gone.append(lnk)
    elif sys.platform == "darwin":
        if _ours_mac(MAC_APP):
            shutil.rmtree(MAC_APP)
            gone.append(MAC_APP)
    elif LINUX_DESKTOP.exists():
        LINUX_DESKTOP.unlink()
        gone.append(LINUX_DESKTOP)
    shutil.rmtree(APP_ICON_DIR, ignore_errors=True)
    for p in gone:
        _say("✓", T(f"Removed {p}", f"Dihapus: {p}"), "green")
    if not gone:
        _say("✓", T("No app icon was installed.", "Ikon aplikasi memang belum terpasang."), "green")
    sys.exit(0)


def setup_desktop_app() -> None:
    """Bagian --setup: pasang/perbarui ikon aplikasi. Gagal = hanya peringatan (perintahnya tetap jalan)."""
    try:
        made = install_desktop_app()
    except (OSError, subprocess.SubprocessError) as e:
        _say("!", T(f"Couldn't create the app icon: {e}", f"Gagal membuat ikon aplikasi: {e}"), "yellow")
        return
    if not made:
        return
    where = {"darwin": T("Applications folder, Launchpad, Spotlight", "folder Applications, Launchpad, Spotlight")}
    hint = (T("Start menu + desktop", "Start Menu + Desktop") if WINDOWS
            else where.get(sys.platform, T("app menu", "menu aplikasi")))
    _say("✓", T(f"App icon \"{APP_NAME}\" ({hint}): {tilde(made[0])}",
                f"Ikon aplikasi \"{APP_NAME}\" ({hint}): {tilde(made[0])}"), "green")


# ---------- --app: dijalankan dari ikon aplikasi ----------
_APP_EXIT: list[int] = []


def _pause_if_failed() -> None:
    """Dibuka dari ikon: jendela terminal langsung tertutup saat program selesai. Kalau berhenti karena error,
    tahan dulu supaya pesannya sempat dibaca (atexit jalan setelah traceback dicetak)."""
    if _APP_EXIT and _APP_EXIT[0] not in (0, 130) and is_terminal(sys.stdin):
        with contextlib.suppress(EOFError, KeyboardInterrupt, OSError):
            input(T("\nPress Enter to close this window…", "\nTekan Enter untuk menutup jendela ini…"))


def pick_folder_native(start: Path) -> Path | None:
    """Jendela pilih folder bawaan OS. None = dibatalkan; NotImplementedError = tidak ada jendela yang bisa dipakai."""
    title = T("Pick the project folder for Claude Code Mini", "Pilih folder proyek untuk Claude Code Mini")

    def run(cmd: list[str]) -> Path | None:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        path = r.stdout.strip()
        return Path(path) if r.returncode == 0 and path else None

    if sys.platform == "darwin":
        script = (f"POSIX path of (choose folder with prompt {_applescript_str(title)} "
                  f"default location (POSIX file {_applescript_str(str(start))}))")
        return run(["osascript", "-e", script])
    if WINDOWS:
        try:
            import tkinter
            from tkinter import filedialog
        except ImportError:
            r = _powershell("Add-Type -AssemblyName System.Windows.Forms\n"
                            "$d = New-Object System.Windows.Forms.FolderBrowserDialog\n"
                            "$d.Description = $env:CCM_TITLE; $d.SelectedPath = $env:CCM_START\n"
                            "$top = New-Object System.Windows.Forms.Form -Property @{TopMost = $true}\n"
                            "if ($d.ShowDialog($top) -eq 'OK') { $d.SelectedPath }",
                            {"CCM_TITLE": title, "CCM_START": str(start)})
            if r.returncode != 0:
                raise NotImplementedError from None
            return Path(r.stdout.strip()) if r.stdout.strip() else None
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            chosen = filedialog.askdirectory(parent=root, initialdir=str(start), title=title, mustexist=True)
        finally:
            root.destroy()
        return Path(chosen) if chosen else None
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        if shutil.which("zenity"):
            return run(["zenity", "--file-selection", "--directory", f"--title={title}", f"--filename={start}/"])
        if shutil.which("kdialog"):
            return run(["kdialog", "--getexistingdirectory", str(start), "--title", title])
    raise NotImplementedError


def pick_folder(start: Path) -> Path | None:
    with contextlib.suppress(NotImplementedError, OSError):
        return pick_folder_native(start)
    if not is_terminal(sys.stdin):
        return None
    try:
        ans = input(T(f"Project folder [{start}]: ", f"Folder proyek [{start}]: ")).strip().strip('"\'')
    except (EOFError, KeyboardInterrupt):
        return None
    return Path(ans).expanduser() if ans else start


def prepare_app_launch(args: Any) -> None:
    """--app: pilih folder kalau belum diberikan (ikon diklik), ingat folder itu, dan tahan jendela kalau gagal."""
    import atexit

    atexit.register(_pause_if_failed)
    if args.repo == ".":
        last = Path(str(read_config().get("app_folder") or Path.home()))
        chosen = pick_folder(last if last.is_dir() else Path.home())
        if chosen is None:
            _APP_EXIT[:] = [0]
            sys.exit(0)
        args.repo = str(chosen)
    repo = Path(args.repo).expanduser()
    if repo.is_file():  # file diseret ke ikon: pakai foldernya
        repo = repo.parent
    args.repo = str(repo.resolve())
    with contextlib.suppress(OSError):
        write_config(app_folder=args.repo)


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
    sys.exit(T(f"Library 'rich' is not installed. Run: {PY_CMD} claude-code-mini.py --setup",
               f"Library 'rich' belum terpasang. Jalankan: {PY_CMD} claude-code-mini.py --setup"))

# Spinner "detak jantung" saat Claude bekerja: dua denyut (lub-dub) lalu jeda (♥ dan ♡ selebar satu kolom).
# Didaftarkan ke tabel spinner rich (modul internal): kalau tidak ada, pakai spinner bawaan.
SPINNER_NAME = "dots"
with contextlib.suppress(Exception):
    from rich._spinners import SPINNERS as _RICH_SPINNERS
    # garis grafik detak jantung (EKG) yang berjalan: datar, naik-turun tajam, datar lagi
    _ECG = "────╱╲╱──"
    _RICH_SPINNERS.setdefault("ecg", {"interval": 110, "frames": [(_ECG * 2)[i:i + 5] for i in range(len(_ECG))]})
    SPINNER_NAME = "ecg"

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.application import in_terminal, run_in_terminal
    from prompt_toolkit.application.current import get_app, set_app
    from prompt_toolkit.completion import Completer, Completion
    from prompt_toolkit.enums import EditingMode
    from prompt_toolkit.filters import Condition
    from prompt_toolkit.formatted_text import ANSI
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.key_binding.vi_state import InputMode as ViInputMode
    from prompt_toolkit.keys import Keys
    from prompt_toolkit.styles import Style
except ImportError:
    sys.exit(T(f"Library 'prompt_toolkit' is not installed. Run: {PY_CMD} claude-code-mini.py --setup",
               f"Library 'prompt_toolkit' belum terpasang. Jalankan: {PY_CMD} claude-code-mini.py --setup"))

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
    sys.exit(T(f"Library 'claude-agent-sdk' is not installed / too old. Run: {PY_CMD} claude-code-mini.py --setup",
               f"Library 'claude-agent-sdk' belum terpasang / terlalu lama. Jalankan: {PY_CMD} claude-code-mini.py --setup"))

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
        LOG.warning("stderr mesin: %s", clip(line, 500))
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


# Harga cadangan per Mtok (input/output), dipakai kalau keterangan dari mesin tidak memuat harga.
MODEL_PRICES = {
    "claude-fable-5-2": "$8/$40 per Mtok",
    "claude-opus-5-5": "$4/$20 per Mtok",
    "claude-sonnet-5-5": "$2/$10 per Mtok",
    "claude-haiku-5-5": "$0.10/$0.50 per Mtok",
}


def model_base(model: str) -> str:
    """Id model tanpa akhiran varian: 'claude-fable-5-2[1m]' -> 'claude-fable-5-2'."""
    return str(model or "").split("[")[0].strip().lower()


def _model_desc(model: str) -> list[str]:
    info = MODEL_INFO.get(model) or MODEL_INFO.get(model_base(model)) or {}
    return [x.strip() for x in str(info.get("desc") or "").split("·") if x.strip()]


def _desc_price(parts: list[str]) -> str:
    return parts[-1].split(" (")[0] if len(parts) > 1 and "$" in parts[-1] else ""  # tanpa catatan dalam kurung


def model_name(model: str) -> str:
    """Nama model untuk manusia: dari keterangan mesin, atau dari id-nya ('claude-opus-5-5' -> 'Opus 5.5')."""
    parts = _model_desc(model)
    if parts:
        return parts[0]
    m = re.fullmatch(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?", model_base(model))
    return (f"{m[1].capitalize()} {m[2]}" + (f".{m[3]}" if m[3] else "")) if m else ""


def model_price(model: str) -> str:
    """Harga model: dari keterangan mesin, dari entri lain untuk model yang sama, atau dari tabel cadangan."""
    price = _desc_price(_model_desc(model))
    if price:
        return price
    name, base = model_name(model), model_base(model)
    for other in list(MODEL_INFO):
        parts = _model_desc(other)
        if parts and _desc_price(parts) and (model_base(other) == base or (name and parts[0] == name)):
            return _desc_price(parts)
    return next((p for k, p in MODEL_PRICES.items() if base == k or base.startswith(k + "-20")), "")


def model_label(model: str) -> str:
    """Keterangan singkat sebuah model untuk daftar pilihan: 'Sonnet 5.5 · $2/$10 per Mtok'."""
    name = model_name(model)
    if not name:
        return ""
    price = model_price(model)
    return name + (f" · {price}" if price else "")


def model_choices() -> list[tuple[str, str]]:
    """(alias, id) untuk daftar pilihan, satu baris per model: alias yang menunjuk model yang sama digabung
    (mis. 'fable' dan 'claude-fable-5-2[1m]'), alias pendek seperti 'fable' yang ditampilkan."""
    best: dict[str, tuple[str, str]] = {}
    for alias, rid in MODEL_ALIASES.items():
        key = model_base(rid)
        cur = best.get(key)
        if cur is None:
            best[key] = (alias, rid)
        else:
            best[key] = (alias if alias.isalpha() and not cur[0].isalpha() else cur[0],
                         rid if "[" in cur[1] and "[" not in rid else cur[1])
    return list(best.values())
# Batas ukuran satu pesan dari mesin Claude ke script. Bawaan SDK cuma 1 MB, jadi output
# tool yang besar (file panjang, log, gambar) bikin error "exceeded maximum buffer size".
DEFAULT_BUFFER_MB = 64
MAX_RECOVERY = 3  # berapa kali boleh auto-recovery berturut-turut sebelum menyerah
MODES = ["default", "acceptEdits", "plan", "auto", "bypassPermissions", "dontAsk"]
MODE_CYCLE = ["default", "acceptEdits", "plan"]  # urutan Shift+Tab, sama seperti Claude Code
EFFORTS = ["low", "medium", "high", "xhigh", "max"]


@localized
def _texts_modes() -> None:
    global MODE_LABEL, EFFORT_LABEL
    MODE_LABEL = {
        "default": T("? ask before edits & commands", "? tanya dulu sebelum edit & command"),
        "acceptEdits": T("⏵⏵ auto-accept edits", "⏵⏵ auto-terima edit"),
        "plan": "⏸ plan mode",
        "auto": "⏵ auto mode",
        "bypassPermissions": T("⚠ YOLO: no permission checks", "⚠ YOLO: tanpa izin"),
        "dontAsk": "dontAsk",
    }
    EFFORT_LABEL = {"": T("model default", "bawaan model"), "low": T("low · fast", "low · cepat"), "medium": "medium",
                    "high": "high", "xhigh": "xhigh", "max": T("max · most thorough", "max · paling teliti")}


EFFORT_DEFAULT_WORDS = ("auto", "bawaan", "default", "reset")

# Tool yang aman (cuma baca / catatan) -> langsung jalan tanpa tanya.
# Edit file otomatis diizinkan oleh mode "acceptEdits". Sisanya (Bash, dll) ditanya dulu.
AUTO_TOOLS = ["Read", "Glob", "Grep", "TodoWrite", "WebSearch", "WebFetch"]

BELL_AFTER = 30.0  # detik: bunyi bel terminal kalau Claude selesai / bertanya setelah bekerja selama ini
# Tool yang tidak boleh dipakai Claude di sini (kosong: AskUserQuestion dijawab lewat panel pertanyaan).
BLOCKED_TOOLS: list[str] = []
# AskUserQuestion tanpa ada yang bisa menjawab (mode -p tanpa terminal): Claude diminta memutuskan sendiri.
@localized
def _texts_answers() -> None:
    global SKIP_ANSWER_MSG, NO_ANSWER_MSG
    SKIP_ANSWER_MSG = T("The user chose not to answer and left the decision to you. Pick the most sensible option, "
                        "state your choice and a brief reason, then continue.",
                        "User memilih tidak menjawab dan menyerahkan keputusannya kepadamu. Pilih opsi yang paling masuk "
                        "akal, sebutkan pilihanmu dan alasannya singkat, lalu lanjutkan.")
    NO_ANSWER_MSG = T("No user is available to answer this question right now (running without a terminal). Pick the "
                      "most sensible option yourself, state your assumptions in your answer, then continue.",
                      "Tidak ada user yang bisa menjawab pertanyaan ini sekarang (berjalan tanpa terminal). Pilih sendiri "
                      "opsi yang paling masuk akal, sebutkan asumsimu di jawaban, lalu lanjutkan.")


# Riwayat prompt (format prompt_toolkit). Riwayat lama dari versi readline dipindahkan sekali.
HISTORY_FILE = Path.home() / ".claude-code-mini_history"
# Riwayat dari versi lama script ini (dulu bernama "ngoding") ikut dipindahkan sekali.
LEGACY_HISTORY_FILE = Path.home() / ".ngoding_history_v2"  # sudah format prompt_toolkit -> cukup disalin
OLD_HISTORY_FILES = (Path.home() / ".ngoding_history", Path.home() / ".ngoding_history_libedit")  # format readline
MAX_MENTION_BYTES = 200_000  # batas isi satu file yang dilampirkan lewat @mention
MAX_SHELL_CONTEXT = 30_000  # batas output "!command" yang dikirim ke Claude
BIG_PASTE_BYTES = 32 * 1024  # tempelan teks sebesar ini jadi lampiran .txt (sama dengan GUI)


@localized
def _texts_spinner() -> None:
    global SPINNER_VERBS, TOOL_LABEL
    SPINNER_VERBS = (["Thinking", "Tinkering", "Brewing", "Pondering", "Coding", "Musing", "Exploring", "Composing"]
                     if LANG != "id" else
                     ["Berpikir", "Mengulik", "Meracik", "Menimbang", "Ngoding", "Merenung", "Menelusuri", "Menyusun"])
    TOOL_LABEL = {"TodoWrite": "Update Todos", "Edit": "Update", "MultiEdit": "Update",
                  "AskUserQuestion": T("Question", "Pertanyaan")}


MAX_TASK_LINES = 4  # baris tugas background yang tampil live di bawah prompt / spinner
TERMINAL_STATUSES = {"completed", "failed", "stopped", "killed"}
PROMPT_TEXT = "\x1b[1;36m› \x1b[0m"
PT_STYLE = Style.from_dict({"bottom-toolbar": "noreverse"})


@localized
def _texts_commands() -> None:
    global LOCAL_COMMANDS, SHORTCUTS_TEXT
    LOCAL_COMMANDS = {
        "/help": T("show this help",
                   "tampilkan bantuan ini"),
        "/status": T("session info: model, mode, folder, session id",
                     "info sesi: model, mode, folder, session id"),
        "/cost": T("total cost of this session",
                   "total biaya sesi ini"),
        "/context": T("context window usage",
                      "pemakaian context window"),
        "/copy": T("copy Claude's last answer ( /copy 2 = code block number 2 )",
                   "salin jawaban terakhir Claude ( /copy 2 = blok kode nomor 2 )"),
        "/export": T("save this conversation to a Markdown file ( /export name.md )",
                     "simpan percakapan ini ke file Markdown ( /export nama.md )"),
        "/mcp": T("MCP servers in this project (.mcp.json) and their status",
                  "server MCP di proyek ini (.mcp.json) dan statusnya"),
        "/memory": T("memory files (CLAUDE.md) Claude reads ( /memory edit = open in editor · /memory add <note> )",
                     "file memori (CLAUDE.md) yang dibaca Claude ( /memory edit = buka di editor · /memory add <catatan> )"),
        "/model": T("switch model: opus, sonnet, haiku, fable, or a full id",
                    "ganti model: opus, sonnet, haiku, fable, atau id lengkap"),
        "/effort": T("how hard Claude thinks: low, medium, high, xhigh, max ( /effort auto = model default )",
                     "seberapa keras Claude berpikir: low, medium, high, xhigh, max ( /effort auto = bawaan model )"),
        "/mode": T("switch permission mode (or press Shift+Tab)",
                   "ganti mode izin (atau tekan Shift+Tab)"),
        "/allow": T("show allowed tools ( /allow reset = clear session permissions )",
                    "lihat tool yang diizinkan ( /allow reset = hapus izin sesi )"),
        "/permissions": T("saved permission rules, numbered ( /permissions remove 2 = revoke rule 2 )",
                          "aturan izin tersimpan, bernomor ( /permissions hapus 2 = cabut aturan nomor 2 )"),
        "/add-dir": T("let Claude work in another folder too, until the session ends ( /add-dir ../lib )",
                      "izinkan Claude bekerja di folder lain juga, sampai sesi ditutup ( /add-dir ../lib )"),
        "/rename": T("rename this conversation ( /rename Fix login )",
                     "ganti nama percakapan ini ( /rename Perbaikan login )"),
        "/paralel": T("run another task in the background at the same time ( /paralel <task> · --worktree · /paralel = list · /paralel 2 = result )",
                      "jalankan tugas lain bersamaan di latar ( /paralel <tugas> · --worktree · /paralel = daftar · /paralel 2 = hasil )"),
        "/tasks": T("monitor background agents/commands ( /tasks 2 = details & log, /tasks log = log on/off )",
                    "pantau agent/command background ( /tasks 2 = detail & log, /tasks log = on/off log )"),
        "/stop": T("stop background tasks ( /stop 2, /stop all )",
                   "hentikan tugas background ( /stop 2, /stop all )"),
        "/goal": T("keep working until a condition is met (/goal = status, clear = cancel)",
                   "kerja terus sampai kondisi terpenuhi (/goal = status, clear = batal)"),
        "/resume": T("resume an earlier conversation in this folder ( /resume ID = jump straight to it )",
                     "lanjutkan percakapan lama di folder ini ( /resume ID = langsung ke percakapan itu )"),
        "/rewind": T("restore files to how they were before a given prompt",
                     "kembalikan file ke kondisi sebelum prompt tertentu"),
        "/edit": T("edit an earlier message: the conversation (and files) go back to before it, then change it and send again",
                   "edit pesan lama: percakapan (dan file) kembali ke sebelum pesan itu, lalu ubah dan kirim lagi"),
        "/diff": T("show changes: /diff (uncommitted) · /diff turn (last turn) · /diff branch · /diff stat",
                   "lihat perubahan: /diff (belum masuk commit) · /diff turn (giliran terakhir) · /diff branch · /diff stat"),
        "/commit": T("commit all changes; without a message Claude writes it ( /commit <message> )",
                     "commit semua perubahan; tanpa pesan = Claude yang menulis pesannya ( /commit <pesan> )"),
        "/pr": T("push the branch + open a GitHub pull request (title & description by Claude, needs gh) · /pr watch = watch CI",
                 "push branch + buat pull request GitHub (judul & deskripsi ditulis Claude, butuh gh) · /pr watch = pantau CI"),
        "/run": T("project actions from .claude-code-mini.json / t3.json ( /run = list, /run test = run it )",
                  "aksi proyek dari .claude-code-mini.json / t3.json ( /run = daftar, /run test = jalankan )"),
        "/limit": T("when an API limit is hit: continue automatically at reset or manually ( /limit auto · manual · ask · cancel · now )",
                    "kalau kena limit API: lanjut otomatis saat reset atau manual ( /limit otomatis · manual · tanya · batal · sekarang )"),
        "/worktree": T("list worktrees · /worktree remove <name> · /worktree prune (new: claude-code-mini --worktree name)",
                       "daftar worktree · /worktree remove <nama> · /worktree prune (baru: claude-code-mini --worktree nama)"),
        "/statusline": T("your own status line below the prompt: a command's output ( /statusline <command> · off )",
                         "baris status buatanmu di bawah prompt: output sebuah command ( /statusline <command> · off )"),
        "/vim": T("vim mode in the input box: on / off (saved)",
                  "mode vim di kolom ketik: on / off (tersimpan)"),
        "/clear": T("start a new conversation (old context is dropped)",
                    "mulai percakapan baru (konteks lama dibuang)"),
        "/language": T("display language: English or Indonesian ( /language en · /language id )",
                       "tampilan dalam bahasa Inggris atau Indonesia ( /language en · /language id )"),
        "/exit": T("exit",
                   "keluar"),
    }
    SHORTCUTS_TEXT = T("""\
[bold]Shortcuts:[/]
  [cyan]![/][dim]command[/]        run a shell command directly (output goes into Claude's context)
  [cyan]@[/][dim]path[/]           attach a file/folder to the message (Tab to complete)
  [cyan]Ctrl+V[/]          paste an image/screenshot from the clipboard as an attachment (Windows Terminal: [cyan]Alt+V[/]);
                  image files dragged into the terminal become attachments automatically too
  [cyan]#[/][dim] note[/]          save a note to CLAUDE.md (project memory)
  [cyan]Tab[/]             complete /commands and @paths
  [cyan]Shift+Tab[/]       switch permission mode: default → acceptEdits → plan
  [cyan]Esc[/] / [cyan]Ctrl+C[/]    stop Claude while it's working (also while it responds to background tasks)
  [cyan]Ctrl+C 2x[/] / [cyan]Ctrl+D[/]  exit
  end a line with [cyan]\\\\[/] or [cyan]Alt+Enter[/]  multi-line message (a multi-line paste becomes one message automatically)
[bold]Copy:[/] [cyan]/copy[/] Claude's last answer · [cyan]/copy 2[/] code block number 2 (the number is shown below each
  code block: 📋 /copy 2) · goes to the clipboard; over SSH it's sent through the terminal (OSC 52) and the text is shown too
[bold]While Claude works:[/] the input box stays usable.
  [cyan]Enter[/]  sends the message right away; Claude reads it as soon as the current step (tool) finishes
  /commands, !command, # notes  queue until the turn ends ([cyan]↑[/] in an empty box = take it back)
  /tasks /help /status /cost /stop /mode /copy  run immediately
[bold]Background tasks:[/] progress of background agents/commands shows live below the prompt.
  [cyan]/tasks[/] list & progress · [cyan]/tasks 2[/] details, log & output · [cyan]/stop 2[/] stop
[bold]Goal:[/] [cyan]/goal[/] [dim]condition[/]   Claude keeps working until a checker judges the condition met · [cyan]/goal[/] status · [cyan]/goal clear[/] cancel
  write a condition that Claude's output can prove (e.g. "`pytest` exits 0 and `git status` is clean") and cap it,
  e.g. "or stop after 20 turns" · Esc = pause (the goal stays active, send a message to continue) · each check = 1
  small API call · commands not allowed yet are still asked: answer 2 (don't ask again) or use --yolo
[bold]Git:[/] every turn that changes files is summarized (📝 N files changed) · [cyan]/diff turn[/] details · [cyan]/diff[/] uncommitted ·
  [cyan]/diff branch[/] · [cyan]/commit[/] (Claude writes the message) · [cyan]/pr[/] push + pull request · toolbar: ⎇ branch ±files ↑ahead
  session in a separate worktree: [cyan]claude-code-mini --worktree name[/] · [cyan]/run[/] project actions (.claude-code-mini.json / t3.json)
[bold]Long pastes:[/] pasted text ≥ 32 KB automatically becomes a .txt attachment (\\[File #N])
""", """\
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
[bold]Git:[/] tiap giliran yang mengubah file diringkas (📝 N file berubah) · [cyan]/diff turn[/] detailnya · [cyan]/diff[/] belum masuk commit ·
  [cyan]/diff branch[/] · [cyan]/commit[/] (pesan ditulis Claude) · [cyan]/pr[/] push + pull request · toolbar: ⎇ branch ±file ↑ahead
  sesi di worktree terpisah: [cyan]claude-code-mini --worktree nama[/] · [cyan]/run[/] aksi proyek (.claude-code-mini.json / t3.json)
[bold]Tempelan panjang:[/] teks ≥ 32 KB yang ditempel otomatis jadi lampiran .txt (\\[Lampiran #N])
""")
    if WINDOWS:  # Alt+Enter dipakai Windows Terminal untuk layar penuh: tawarkan \ saja
        SHORTCUTS_TEXT = SHORTCUTS_TEXT.replace(T(" or [cyan]Alt+Enter[/]", " atau [cyan]Alt+Enter[/]"), "")


# Nama lain untuk perintah lokal (ditampilkan di /help, tidak ikut di daftar Tab supaya menunya tetap pendek).
COMMAND_ALIASES = {"/quit": "/exit", "/kill": "/stop", "/parallel": "/paralel", "/bahasa": "/language", "/lang": "/language"}

# Kata yang diterima Claude Code untuk membatalkan goal (+ padanan Indonesia yang kita ubah ke "clear").
GOAL_CLEAR_WORDS = {"clear", "stop", "off", "reset", "none", "cancel"}
GOAL_CLEAR_ALIASES = {"batal", "hapus"}

# Perintah lokal yang aman dijalankan saat Claude sedang bekerja (cuma membaca status / tidak menyentuh percakapan).
IMMEDIATE_COMMANDS = {"/help", "/tasks", "/status", "/cost", "/allow", "/stop", "/mode", "/copy", "/limit"}
DRAIN = object()  # hasil khusus prompt: ditutup sementara untuk memproses antrean (bukan ketikan user)


@localized
def _texts_busy() -> None:
    global BUSY_HINT
    BUSY_HINT = T("type a follow-up… Enter = send (Claude reads it after this step) · Esc = stop",
                  "ketik pesan susulan… Enter = kirim (dibaca Claude setelah langkah ini) · Esc = hentikan")


class WrongAuthSource(Exception):
    """Dilempar kalau ternyata yang dipakai bukan ANTHROPIC_API_KEY (mis. login subscription)."""


class StartFailed(Exception):
    """Mesin Claude Code gagal start (crash, timeout, dll)."""


def clip(s: str, width: int = 200) -> str:
    s = s.replace("\t", "    ")
    return s if len(s) <= width else s[: width - 1] + "…"


def command_name(raw: Any) -> str | None:
    """"/name" for a slash command reported by the Claude Code engine, or None for one that isn't meant to be typed:
    its internal plumbing commands start with "__" (e.g. /__remote-workflow) and only clutter Tab, the GUI's "/"
    menu and /help."""
    name = str(raw or "").lstrip("/")
    return None if not name or name.startswith("__") else "/" + name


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
        return T("A new version of claude-code-mini is available. Update with:  claude-code-mini --update",
                 "Versi baru claude-code-mini tersedia. Update dengan:  claude-code-mini --update")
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
                    return T("Windows clipboard", "clipboard Windows")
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
            console.print(T("[yellow]No answer from Claude to copy yet.[/]",
                            "[yellow]Belum ada jawaban Claude untuk disalin.[/]"))
            return None
        return ui.answers[-1].strip("\n"), T("Claude's last answer", "Jawaban terakhir Claude")
    if arg.isdigit() and 1 <= int(arg) <= len(ui.code_blocks):
        return ui.code_blocks[int(arg) - 1], T(f"Code block {int(arg)}", f"Blok kode {int(arg)}")
    have = f"1–{len(ui.code_blocks)}" if ui.code_blocks else T("none yet", "belum ada")
    console.print(T(f"[yellow]Use /copy (last answer) or /copy N (code block number N; available: {have}).[/]",
                    f"[yellow]Pakai /copy (jawaban terakhir) atau /copy N (blok kode nomor N; yang ada: {have}).[/]"))
    return None


def copy_command(ui: Any, arg: str) -> None:
    """/copy di terminal. Kalau cuma lewat OSC 52 (mis. di SSH) atau tidak ada clipboard sama sekali, teksnya juga
    dicetak polos (tanpa bingkai dan tanpa potongan baris) supaya bisa diblok dengan mouse."""
    target = copy_target(ui, arg)
    if target is None:
        return
    text, what = target
    n_lines = text.count(chr(10)) + 1
    size = T(f"{n_lines} line" + ("s" if n_lines != 1 else ""), f"{n_lines} baris")
    how = copy_to_clipboard(text)
    if how and how != "OSC 52":
        console.print(T(f"[green]✓ {what} copied to the clipboard[/] [dim]({size} · {how})[/]",
                        f"[green]✓ {what} disalin ke clipboard[/] [dim]({size} · {how})[/]"))
        return
    if how:
        console.print(T(f"[green]✓ {what} sent to the clipboard through the terminal (OSC 52)[/] [dim]({size})[/]\n"
                        "[dim]  If it didn't arrive (the terminal doesn't support OSC 52 yet), select the text below with "
                        "the mouse:[/]",
                        f"[green]✓ {what} dikirim ke clipboard lewat terminal (OSC 52)[/] [dim]({size})[/]\n"
                        "[dim]  Kalau tidak masuk (terminalnya belum mendukung OSC 52), blok teks di bawah ini dengan mouse:[/]"))
    else:
        console.print(T(f"[yellow]📋 {what}: no clipboard available here, select the text below with the mouse:[/]",
                        f"[yellow]📋 {what}: clipboard tidak tersedia di sini, blok teks di bawah ini dengan mouse:[/]"))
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
        return T("just now", "baru saja")
    n, unit = ((int(d // 60), "minute") if d < 3600 else (int(d // 3600), "hour") if d < 86400
               else (int(d // 86400), "day"))
    if LANG != "id":
        return f"{n} {unit}{'' if n == 1 else 's'} ago"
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
    return T(f"{sec // 3600}h {sec % 3600 // 60:02d}m", f"{sec // 3600}j {sec % 3600 // 60:02d}m")


# ---------------------------------------------------------------- batas pemakaian (limit) API
# Kalau giliran berhenti karena limit (rate limit 429, batas pemakaian bulanan "regain access on ...", server penuh),
# percakapan bisa dilanjutkan otomatis saat limitnya reset, atau manual. Pilihan bawaan: /limit atau --on-limit.
LIMIT_ALIASES = {"ask": "tanya", "auto": "otomatis", "otomatis": "otomatis", "manual": "manual", "tanya": "tanya"}


@localized
def _texts_limit() -> None:
    global LIMIT_MODES, LIMIT_CONTINUE
    # kuncinya nilai mode internal (dibandingkan di tempat lain): jangan diterjemahkan
    LIMIT_MODES = {"tanya": T("ask every time a limit is hit", "tanya setiap kali kena limit"),
                   "otomatis": T("continue automatically when the limit resets", "lanjut otomatis saat limit reset"),
                   "manual": T("notify me at reset, I'll continue myself", "beri tahu saat reset, saya yang melanjutkan")}
    LIMIT_CONTINUE = T("continue", "lanjutkan")  # pesan yang dikirim saat lanjut otomatis


LIMIT_DEFAULT_WAIT = int(os.environ.get("CCMINI_LIMIT_WAIT") or 60)  # 429 tanpa jam reset: limit API per menit
LIMIT_MARGIN = 5  # detik ekstra setelah jam reset, supaya tidak langsung kena lagi
LIMIT_MAX_AUTO = 5  # lanjut otomatis berturut-turut yang masih kena limit -> berhenti, jangan berputar terus
PREFS_FILE = CONFIG_DIR / "prefs.json"


def load_prefs() -> dict[str, Any]:
    try:
        data = json.loads(PREFS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_pref(key: str, value: Any) -> None:
    data = load_prefs()
    data[key] = value
    with contextlib.suppress(OSError):
        PREFS_FILE.parent.mkdir(parents=True, exist_ok=True)
        PREFS_FILE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def limit_mode_default(cli: str | None = None) -> str:
    """--on-limit > CCMINI_ON_LIMIT > pilihan tersimpan (/limit) > "tanya"."""
    for v in (cli, os.environ.get("CCMINI_ON_LIMIT"), load_prefs().get("on_limit")):
        mode = LIMIT_ALIASES.get(str(v or "").strip().lower())
        if mode:
            return mode
    return "tanya"


def parse_limit(text: str, error: str | None = None, now: float | None = None) -> tuple[float, str] | None:
    """(waktu reset sebagai epoch, jenis limit) kalau pesan error berarti kena limit pemakaian; None kalau bukan.
    Kredit habis (billing) TIDAK termasuk: tidak ada jam reset, harus isi saldo dulu."""
    import datetime as _dt
    now = time.time() if now is None else now
    t = text or ""
    low = t.lower()
    m = re.search(r"regain access on (\d{4}-\d{2}-\d{2}) at (\d{1,2}):(\d{2})\s*UTC", t, re.I)
    if m:
        y, mo, d = (int(x) for x in m.group(1).split("-"))
        at = _dt.datetime(y, mo, d, int(m.group(2)), int(m.group(3)), tzinfo=_dt.timezone.utc).timestamp()
        return max(at, now), T("API usage limit", "batas pemakaian API")
    m = re.search(r"usage limit[^|]*\|(\d{9,11})\b", t, re.I)  # format Claude Code: "...limit reached|1735689600"
    if m:
        return max(float(m.group(1)), now), T("usage limit", "batas pemakaian")
    m = re.search(r"resets? (?:at )?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", t, re.I)
    if m and ("limit" in low or error == "rate_limit"):
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
        base = _dt.datetime.fromtimestamp(now).replace(hour=h, minute=int(m.group(2) or 0), second=0, microsecond=0)
        at = base.timestamp()
        return (at if at > now else at + 86400), T("usage limit", "batas pemakaian")
    rate = error == "rate_limit" or bool(re.search(r"\b429\b|rate_limit_error|rate limit", low))
    busy = bool(re.search(r"\b529\b|overloaded", low))
    if not (rate or busy):
        return None
    wait = LIMIT_DEFAULT_WAIT
    m = re.search(r"(?:retry|try again)\s+(?:in|after)\s+(\d+)\s*(s|sec|second|seconds|m|min|minute|minutes)?\b", low)
    if m:
        wait = int(m.group(1)) * (60 if (m.group(2) or "s").startswith("m") else 1)
    return now + wait, (T("API rate limit", "rate limit API") if rate
                        else T("Anthropic servers overloaded", "server Anthropic sedang penuh"))


def fmt_clock(ts: float, now: float | None = None) -> str:
    """Jam lokal untuk waktu reset: "14:05", atau "Sen 3 Des 09:00" kalau bukan hari ini."""
    import datetime as _dt
    now = time.time() if now is None else now
    at, today = _dt.datetime.fromtimestamp(ts), _dt.datetime.fromtimestamp(now)
    if at.date() == today.date():
        return at.strftime("%H:%M:%S") if ts - now < 600 else at.strftime("%H:%M")
    if LANG != "id":  # "Mon Dec 3 09:00"
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return f"{days[at.weekday()]} {months[at.month - 1]} {at.day} {at.strftime('%H:%M')}"
    days = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
    months = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
    return f"{days[at.weekday()]} {at.day} {months[at.month - 1]} {at.strftime('%H:%M')}"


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
        return T(f"{self.checks} check{'' if self.checks == 1 else 's'} · {fmt_dur(end - self.set_at)} · cost ${max(cost, 0.0):.4f}",
                 f"{self.checks} cek · {fmt_dur(end - self.set_at)} · biaya ${max(cost, 0.0):.4f}")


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


@localized
def _texts_status() -> None:
    global STATUS_VIEW
    STATUS_VIEW = {  # status -> (ikon, warna, kata)
        "running": ("⧗", "yellow", T("running", "berjalan")),
        "completed": ("✓", "green", T("done", "selesai")),
        "failed": ("✗", "red", T("failed", "gagal")),
        "stopped": ("⏹", "yellow", T("stopped", "dihentikan")),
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
        return KIND_LABEL.get(self.kind, T("Task", "Tugas"))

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
            bits.append(T(f"{self.tool_uses} tools", f"{self.tool_uses} tool"))
        if self.tokens:
            bits.append(T(f"{fmt_tokens(self.tokens)} tokens", f"{fmt_tokens(self.tokens)} token"))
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
    hint = (T("↑↓ move · space toggle · Enter send", "↑↓ pindah · spasi centang · Enter kirim") if multi
            else T("↑↓ select · Enter send", "↑↓ pilih · Enter kirim")) + T(" · or type", " · atau ketik")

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
                                     display_meta=clip(LOCAL_COMMANDS.get(c) or self.prompt.commands.get(c) or "", 70))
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

        def esc_is_ours() -> bool:  # mode vim: Esc di INSERT = ke NORMAL (milik vim); di NORMAL = hentikan Claude
            buf = get_app().current_buffer
            return not vim_enabled_now() or bool(buf.complete_state) or vim_insert_mode() is False

        def vim_enabled_now() -> bool:
            return get_app().editing_mode == EditingMode.VI

        @kb.add("escape", filter=Condition(esc_is_ours))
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
                ui.note(T("[dim]The clipboard has no image or text that can be pasted here "
                          "(over SSH your computer's clipboard is out of reach: use @path or --gui).[/]",
                          "[dim]Clipboard tidak berisi gambar atau teks yang bisa ditempel di sini "
                          "(lewat SSH clipboard komputermu tidak terjangkau: pakai @path atau --gui).[/]"))

        @kb.add(Keys.BracketedPaste)
        def _bracketed(event: Any) -> None:  # file gambar yang diseret ke terminal (path-nya ditempel) -> lampiran
            data = event.data.replace("\r\n", "\n").replace("\r", "\n")
            event.current_buffer.insert_text(ui.paste_paths(data) or ui.paste_big_text(data) or data)

        @kb.add("up", filter=Condition(lambda: bool(self.queue) and buffer_empty()))
        def _unqueue(event: Any) -> None:  # ↑ di kolom kosong: ambil kembali ketikan terakhir yang masih antre
            event.current_buffer.insert_text(self.queue.pop())

        private_file(HISTORY_FILE)  # like a shell history: only this user can read what was typed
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
            editing_mode=EditingMode.VI if vim_enabled() else EditingMode.EMACS,
        )
        session.app.ttimeoutlen = 0.2  # Esc dikenali lebih cepat (bawaan 0.5 detik)
        session.app.timeoutlen = 0.4  # Esc tidak menunggu 1 detik penuh untuk kemungkinan Alt+Enter (Esc, Enter)
        return session

    def set_vim(self, on: bool) -> None:
        """/vim: ganti mode ketik di prompt yang sudah ada (prompt baru membaca pilihan tersimpan)."""
        if self.session is not None:
            self.session.editing_mode = EditingMode.VI if on else EditingMode.EMACS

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


class UIViewMixin:
    """Bagian UI: format tampilan tool (diff, todo, ringkasan hasil), tampilan pesan, dan event tugas background.
    Digabung ke class UI (30_ui.py); WebUI menimpa sebagian method-nya untuk browser."""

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
            body.append(T(f"… +{len(rows) - max_lines} more diff lines\n", f"… +{len(rows) - max_lines} baris diff lagi\n"),
                        style="dim")
        body.rstrip()
        parts = []
        if adds:
            parts.append(T(f"added {adds} line{'s' if adds != 1 else ''}", f"ditambah {adds} baris"))
        if dels:
            parts.append(T(f"removed {dels} line{'s' if dels != 1 else ''}", f"dihapus {dels} baris"))
        summary = Text(", ".join(parts).capitalize() or T("No changes", "Tanpa perubahan"), style="dim")
        return Group(summary, body)

    @staticmethod
    def write_view(content: str, max_lines: int = 6) -> Text:
        lines = content.splitlines()
        width = len(str(min(len(lines), max_lines))) if lines else 1
        t = Text(T(f"Writing {len(lines)} lines\n", f"Menulis {len(lines)} baris\n"), style="dim")
        for i, line in enumerate(lines[:max_lines], 1):
            t.append(f"{i:>{width}}  ", style="dim")
            t.append(clip(line, 150) + "\n")
        if len(lines) > max_lines:
            t.append(T(f"… +{len(lines) - max_lines} lines\n", f"… +{len(lines) - max_lines} baris\n"), style="dim")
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
                s += T(f", lines {inp.get('offset', 1)}", f", baris {inp.get('offset', 1)}") + (f"+{inp['limit']}" if inp.get("limit") else "")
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
                views.append(Text(T(f"… +{len(edits) - 3} more edits", f"… +{len(edits) - 3} edit lagi"), style="dim"))
            return T(f"{self.rel(path)}, {len(edits)} edit{'s' if len(edits) != 1 else ''}",
                     f"{self.rel(path)}, {len(edits)} edit"), Group(*views)
        if name == "NotebookEdit":
            return self.rel(inp.get("notebook_path", "")), None
        if name in ("Bash", "PowerShell"):  # PowerShell: tool shell Claude Code di Windows tanpa Git Bash
            desc = inp.get("description")
            cmd = inp.get("command", "")
            if full:
                return "", Group(Text(cmd, style="bold"), *([Text(desc, style="dim")] if desc else []))
            extra = T(" (background)", " (latar belakang)") if inp.get("run_in_background") else ""
            return clip(cmd, 300) + extra, (Text(desc, style="dim") if desc else None)
        if name in ("Glob", "Grep"):
            s = f'"{inp.get("pattern", "")}"'
            if inp.get("path"):
                s += T(f" in {self.rel(inp['path'])}", f" di {self.rel(inp['path'])}")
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
            return T(f"{inp.get('delaySeconds', '?')}s · {clip(str(inp.get('reason', '')), 100)}",
                     f"{inp.get('delaySeconds', '?')} detik · {clip(str(inp.get('reason', '')), 100)}"), None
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
            return clip(oneline(str(qs[0].get("question") or "")), 120) if len(qs) == 1 else T(f"{len(qs)} questions", f"{len(qs)} pertanyaan"), None
        return clip(json.dumps(inp, ensure_ascii=False), 400 if full else 160), None

    def on_stream(self, msg: Any) -> None:
        """Potongan jawaban yang sedang ditulis Claude. Terminal: tidak dipakai (jawaban dicetak utuh)."""

    def models_changed(self) -> None:
        """Daftar model dari mesin Claude Code sudah dimuat. GUI: daftar pilihan model diperbarui."""

    def language_changed(self) -> None:
        """/language switched the interface language: refresh texts this UI copied earlier (command help, Tab)."""
        for name, desc in LOCAL_COMMANDS.items():
            self.prompt.commands[name] = desc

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
        body = "\n".join(lines[:6]) + (T(f"\n… +{len(lines) - 6} lines", f"\n… +{len(lines) - 6} baris") if len(lines) > 6 else "")
        console.print(Text(T("✻ Thinking…", "✻ Berpikir…"), style="dim italic"))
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
                parts.append(T("[image]", "[gambar]"))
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
            return "Error: " + clip(text.splitlines()[0] if text else T("failed", "gagal"), 300)
        if name == "TodoWrite":
            return None
        task = self.task_by_tool.get(block.tool_use_id)
        if name == "Read":
            msg = T(f"Read {len(text.splitlines())} lines", f"Membaca {len(text.splitlines())} baris")
        elif name in ("Edit", "MultiEdit", "Write", "NotebookEdit"):
            msg = T("Saved", "Tersimpan")
        elif name in ("Task", "Agent"):
            msg = self.agent_result(text, task)
        elif task is not None and task.background:  # Bash / Monitor yang dijalankan di background
            m = re.search(r"written to: (\S+)", text)
            if m and not task.output_file:
                task.output_file = m.group(1).rstrip(".")
            msg = T(f"Running in the background as #{task.num} · live progress shown, details: /tasks {task.num}",
                    f"Berjalan di background sebagai #{task.num} · progres tampil live, detail: /tasks {task.num}")
        else:
            lines = text.splitlines() or [T("(no output)", "(tidak ada output)")]
            shown = [clip(x, 180) for x in lines[:4]]
            if len(lines) > 4:
                shown.append(T(f"… +{len(lines) - 4} lines", f"… +{len(lines) - 4} baris"))
            msg = "\n   ".join(shown)
        return msg

    @staticmethod
    def agent_result(text: str, task: BgTask | None) -> str:
        """Hasil tool Agent: 'Selesai (3 tool · 12.3k token · 8s)' + awal laporannya (tanpa metadata internal)."""
        if text.startswith("Async agent launched"):
            num = T(f" as #{task.num}", f" sebagai #{task.num}") if task else ""
            return T(f"Running in the background{num} · live progress below the prompt, details: /tasks",
                     f"Berjalan di background{num} · progres tampil live di bawah prompt, detail: /tasks")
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
        head = T(f"Done ({tools} tool uses · {fmt_tokens(tokens)} tokens · {fmt_dur(dur)})",
                 f"Selesai ({tools} tool · {fmt_tokens(tokens)} token · {fmt_dur(dur)})")
        shown = [clip(x, 180) for x in lines[:3]] + ([T(f"… +{len(lines) - 3} lines", f"… +{len(lines) - 3} baris")] if len(lines) > 3 else [])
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
                                                      kind=TASK_KIND.get(ttype, ttype or T("task", "tugas")),
                                                      desc=msg.description or "")
                if parent:
                    parent.note(T(f"▸ started #{t.num} {t.label.lower()}: {clip(t.desc, 80)}",
                                      f"▸ memulai #{t.num} {t.label.lower()}: {clip(t.desc, 80)}"))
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
                self.tasks[tid] = BgTask(id=tid, num=self.task_seq, kind=TASK_KIND.get(ttype, ttype or T("task", "tugas")),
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
        line = Text.assemble((f"{icon} ", style), (f"#{t.num} ", "bold"), (T(f"Background {t.label.lower()} {word}: ", f"{t.label} background {word}: "), style),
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
                    first = (self.result_text(b).strip().splitlines() or [T("failed", "gagal")])[0]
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


class UIGoalMixin:
    """Bagian UI: /goal (jawaban Claude Code diterjemahkan, umpan balik pemeriksa, jeda) dan notifikasi mesin."""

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
            self.goal_line(T(f"⚠ {'Goal not set' if cmd == 'set' else '/goal refused'}: {clip(oneline(head), 400)}",
                             f"⚠ {'Goal tidak diset' if cmd == 'set' else '/goal ditolak'}: {clip(oneline(head), 400)}"), "yellow")
            return True
        if cmd == "set":
            if not head.startswith("Goal set:"):
                return False  # teks lain (mis. jawaban giliran otomatis yang masih jalan): tampilkan biasa, tetap tunggu
            self.goal_cmd = self.goal_why = None
            cond = head[len("Goal set:"):].strip()
            self.goal = Goal(condition=cond, cost_at_set=self.cost_total)
            self.goal_line(T(f"🎯 Goal set: {cond}", f"🎯 Goal ditetapkan: {cond}"), "bold cyan")
            if not self.goal_explained:
                self.goal_explained = True
                console.print(Text(T("   Claude starts working on it right away. Each time it wants to stop, a checker (a small "
                                     "model, billed per check) evaluates the condition — also after your later messages. "
                                     "Esc = pause · /goal = status · /goal clear = cancel.",
                                     "   Claude langsung mengerjakannya. Tiap kali ia mau berhenti, pemeriksa (model kecil, kena "
                                     "biaya per cek) menilai kondisinya — juga setelah pesan-pesanmu berikutnya. "
                                     "Esc = jeda · /goal = status · /goal clear = batal."), style="dim"))
                console.print(Text(T("   The checker only reads the conversation: write a condition that can be proven from "
                                     "Claude's output (e.g. `pytest` exits 0, `git status` is clean) and bound it, e.g. \"or stop "
                                     "after 20 turns\" — there is no built-in turn limit.",
                                     "   Pemeriksa cuma membaca percakapan: tulis kondisi yang bisa dibuktikan dari output Claude "
                                     "(mis. `pytest` exit 0, `git status` bersih) dan batasi, mis. \"atau berhenti setelah "
                                     "20 giliran\" — tidak ada batas giliran bawaan."), style="dim"))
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
            last = clip(oneline(g.last_reason), 200) if g.last_reason else T("not evaluated yet", "belum dinilai")
            if why is None:  # diketik user: /goal
                self.goal_line(T(f"🎯 Goal active: {g.condition}", f"🎯 Goal aktif: {g.condition}"), "bold cyan")
                spent = max(self.cost_total - g.cost_at_set, 0.0)
                bits = [T(f"running {fmt_dur(time.monotonic() - g.set_at)}", f"berjalan {fmt_dur(time.monotonic() - g.set_at)}"),
                        T(f"checked {g.checks}x", f"dicek {g.checks}x"),
                        T(f"last check: {last}", f"cek terakhir: {last}"),
                        T(f"cost since set ${spent:.4f}", f"biaya sejak diset ${spent:.4f}")]
                if turns is not None and turns != g.checks:
                    bits.append(T(f"(Claude Code: {turns} turns evaluated)", f"(Claude Code: {turns} giliran dinilai)"))
                if g.paused:
                    bits.append(T(f"⏸ paused ({g.pause_cause})", f"⏸ dijeda ({g.pause_cause})"))
                if fresh:
                    bits.append(T("(only just recorded here: check count & duration start from zero)",
                                  "(baru tercatat di sini: hitungan cek & durasi mulai dari nol)"))
                console.print(Text("   " + " · ".join(bits), style="dim"))
            elif why == "auto_error":
                pass  # goal selamat dari error giliran otomatis; pesan user yang barusan melanjutkannya
            elif why in ("after_turn", "print"):
                g.paused, g.pause_cause = True, T("checker gave no verdict", "pemeriksa tidak menilai")
                self.goal_line(T("⏸ Goal still active: the turn ended without a checker verdict (checker failed/timed out?) "
                                 f"· last check: {last} · send a message to continue, /goal clear to cancel",
                                 "⏸ Goal masih aktif: giliran berakhir tanpa keputusan pemeriksa (pemeriksa gagal/timeout?) "
                                 f"· cek terakhir: {last} · kirim pesan untuk melanjutkan, /goal clear untuk membatalkan"), "yellow")
            elif why == "after_error":
                g.paused, g.pause_cause = True, "error"
                self.goal_line(T("⏸ Goal paused · the turn ended with an error · send a message to continue, "
                                 "/goal clear to cancel",
                                 "⏸ Goal dijeda · giliran berakhir karena error · kirim pesan untuk melanjutkan, "
                                 "/goal clear untuk membatalkan"), "yellow")
            elif why == "startup":
                self.goal_line(T(f"🎯 Active goal restored from this conversation: {self.goal_cond(g.condition)} "
                                 "(check count & duration start from zero)",
                                 f"🎯 Goal aktif dipulihkan dari percakapan ini: {self.goal_cond(g.condition)} "
                                 "(hitungan cek & durasi mulai dari nol)"), "cyan")
            elif why == "recovered":
                self.goal_line(T(f"🎯 Goal still active after reconnecting: {self.goal_cond(g.condition)} "
                                 "· send a message to continue",
                                 f"🎯 Goal masih aktif setelah sambung ulang: {self.goal_cond(g.condition)} "
                                 "· kirim pesan untuk melanjutkan"), "cyan")
            return True
        if head.startswith("Goal cleared:"):  # konfirmasi pembatalan, apa pun yang tercatat di sini
            self.goal_cmd = self.goal_why = None
            cond = head[len("Goal cleared:"):].strip()
            if g:
                g.end(self.cost_total)
                self.last_goal, self.goal = g, None
            self.goal_line(T(f"🎯 Goal cleared: {self.goal_cond(cond)}", f"🎯 Goal dibatalkan: {self.goal_cond(cond)}"), "cyan")
            return True
        if head.startswith("No goal set"):
            self.goal_cmd = self.goal_why = None
            stale = ""
            if g and (cmd == "clear" or why is None):  # Claude Code bilang tidak ada goal -> status lokal yang tersisa dibuang
                g.end(self.cost_total)
                self.last_goal, self.goal = g, None
                stale = T(" (the goal still recorded here was no longer active in Claude Code)",
                          " (goal yang masih tercatat di sini ternyata sudah tidak aktif di Claude Code)")
            if cmd == "clear":
                self.goal_line(T("No active goal.", "Tidak ada goal aktif.") + stale, "dim")
            elif why is None:  # diketik user: /goal
                lg = self.last_goal
                last = (T(f" Last goal: {self.goal_cond(lg.condition)} · ended {ago(lg.ended_at)} · "
                          f"{lg.stats(self.cost_total)}.",
                          f" Goal terakhir: {self.goal_cond(lg.condition)} · berakhir {ago(lg.ended_at)} · "
                          f"{lg.stats(self.cost_total)}.") if lg else "")
                console.print(Text(T(f"No active goal yet.{stale}{last} Usage: /goal <condition>",
                                     f"Belum ada goal aktif.{stale}{last} Pakai: /goal <kondisi>"), style="dim"))
            elif why in ("after_turn", "print"):
                if g:
                    self.goal_finish(inferred=False)
            elif why in ("after_error", "auto_error"):
                if g:
                    g.end(self.cost_total)
                    self.last_goal, self.goal = g, None
                    self.goal_failed = True
                    self.goal_line(T(f"✗ Goal cleared automatically by Claude Code after an error ({self.goal_err or 'error'}): "
                                     f"{self.goal_cond(g.condition)} · run /goal again to continue",
                                     f"✗ Goal dihapus otomatis oleh Claude Code setelah error ({self.goal_err or 'error'}): "
                                     f"{self.goal_cond(g.condition)} · jalankan /goal lagi untuk melanjutkan"), "red")
            elif why == "recovered":
                if g:
                    self.goal = None
                    self.goal_line(T(f"🎯 Goal lost after reconnecting: {self.goal_cond(g.condition)} "
                                     "· run /goal again if you still need it",
                                     f"🎯 Goal hilang setelah sambung ulang: {self.goal_cond(g.condition)} "
                                     "· jalankan /goal lagi kalau masih perlu"), "yellow")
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
        self.goal_line(T(f"🎯 Goal ended: {self.goal_cond(g.condition)} · {g.stats(self.cost_total)}",
                         f"🎯 Goal berakhir: {self.goal_cond(g.condition)} · {g.stats(self.cost_total)}"), "bold cyan")
        console.print(Text(T("   the checker judged the condition met — or impossible to reach; see Claude's last answer above.",
                             "   pemeriksa menilai kondisinya terpenuhi — atau mustahil dicapai; lihat jawaban terakhir Claude di atas.")
                           + (T(" (inferred: the automatic turn ended without the checker objecting — type /goal to confirm)",
                                " (disimpulkan: giliran otomatis berakhir tanpa penolakan pemeriksa — ketik /goal untuk memastikan)")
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
                self.goal_line(T(f"🎯 Goal still active in Claude Code: {self.goal_cond(g.condition)}",
                                 f"🎯 Goal masih aktif di Claude Code: {self.goal_cond(g.condition)}"), "cyan")
            else:  # tanpa kurung, atau kurung yang bukan goal kita (mis. "[npm run lint]: ..." dari Stop hook user)
                self.goal_line(T(f"⚑ Stop hook feedback: {clip(flat, 300)}", f"⚑ Umpan balik Stop hook: {clip(flat, 300)}"), "yellow")
                if bracket is not None:
                    self.goal_dirty = True  # bisa jadi goal yang tidak tercatat di sini -> cek ke Claude Code setelah giliran
                return
        g.checks += 1
        self.turn_checks += 1
        g.last_reason = reason or ""
        g.paused, g.pause_cause = False, ""
        self.goal_line(T(f"🎯 Goal check #{g.checks} · not met yet · {clip(oneline(reason or '(no reason given)'), 200)}",
                         f"🎯 Cek goal #{g.checks} · belum terpenuhi · {clip(oneline(reason or '(tanpa alasan)'), 200)}"), "cyan")

    def on_notification(self, data: dict[str, Any]) -> None:
        """Pemberitahuan dari Claude Code (mis. batas Stop hook / goal)."""
        text = str(data.get("text") or data.get("content") or "").strip()
        if data.get("key") == "stop-hook-block-cap":
            m = re.search(r"(\d+) consecutive", text)
            n = T(f"{m.group(1)} times in a row" if m else "repeatedly", f"{m.group(1)}x" if m else "berkali-kali")
            g = self.goal
            self.turn_capped = True
            if g:
                g.paused, g.pause_cause = True, "cap"
                self.goal_note = ""
                self.goal_line(T(f"⏸ Goal paused: Claude was judged short of the goal {n} without using any tool. "
                                 "Usually the condition can't be proven from the conversation, or it needs input from you. "
                                 "Send a message to continue, /goal clear to cancel "
                                 "(limit: CLAUDE_CODE_STOP_HOOK_BLOCK_CAP).",
                                 f"⏸ Goal dijeda: {n} berturut-turut Claude dinilai belum memenuhi goal tanpa memakai tool. "
                                 "Biasanya kondisinya tidak bisa dibuktikan dari percakapan atau butuh input darimu. "
                                 "Kirim pesan untuk melanjutkan, /goal clear untuk membatalkan "
                                 "(batas: CLAUDE_CODE_STOP_HOOK_BLOCK_CAP)."), "yellow")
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
            await self.say(T(f"[yellow]⚠ Context is {self.ctx_pct:.0f}% full. Type /compact to summarize it.[/]",
                             f"[yellow]⚠ Konteks sudah {self.ctx_pct:.0f}% terpakai. Ketik /compact untuk meringkas.[/]"))


# Alasan izin dari Claude Code yang hanya mengulang "perlu persetujuan" (tidak menambah informasi): disembunyikan.
GENERIC_PERM_REASON = re.compile(r"^(this )?(command|tool|operation|action)?\s*(requires?|needs?) (user )?(approval|permission|confirmation)\.?$", re.I)
PERM_REASON_ID = {
    "this command contains multiple operations": "command ini berisi beberapa operasi",
    "path is outside allowed working directories": "path di luar folder yang diizinkan",
}


def perm_reason(reason: Any) -> str:
    """Alasan izin yang layak ditampilkan (bahasa Indonesia bila dikenal), atau "" kalau generik/kosong."""
    text = str(reason or "").strip()
    if not text or GENERIC_PERM_REASON.match(text):
        return ""
    return T(text, PERM_REASON_ID.get(text.rstrip(".").lower(), text))  # English: the engine's own text


class UIPermissionMixin:
    """Bagian UI: izin tool (can_use_tool), AskUserQuestion, dan persetujuan rencana (mode plan)."""

    # ---------- izin tool ----------
    @staticmethod
    def describe_suggestions(suggestions: list[PermissionUpdate]) -> tuple[str, str]:
        """Ubah saran izin dari Claude Code jadi teks: (aturan, tempat disimpan)."""
        where_map = {
            "localSettings": ".claude/settings.local.json",
            "projectSettings": ".claude/settings.json",
            "userSettings": "~/.claude/settings.json",
            "session": T("this session", "sesi ini"),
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
            return self.cancelled(T("Plan approval", "Persetujuan rencana") if tool == "ExitPlanMode"
                                  else T(f"{tool} permission", f"Izin {tool}"))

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
            console.print(T(f"[yellow]✗ {what} denied: no terminal to answer.[/] "
                            "[dim]Set up permission rules in .claude/settings.json, or use --yolo in a sandbox.[/]",
                            f"[yellow]✗ {what} ditolak: tidak ada terminal untuk menjawab.[/] "
                            "[dim]Siapkan aturan izin di .claude/settings.json, atau pakai --yolo di sandbox.[/]"))
            why = T("No user can approve this request (running without a terminal).",
                    "Tidak ada user yang bisa menyetujui permintaan ini (berjalan tanpa terminal).")
        else:
            console.print(T(f"[yellow]✗ {what} cancelled (Ctrl+C)[/]", f"[yellow]✗ {what} dibatalkan (Ctrl+C)[/]"))
            why = T("The user cancelled this request (Ctrl+C).", "User membatalkan permintaan ini (Ctrl+C).")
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
        reason = perm_reason(getattr(ctx, "decision_reason", None))
        if reason:
            body.append(Text(T(f"Reason: {reason}", f"Alasan: {reason}"), style="dim"))
        if getattr(ctx, "blocked_path", None):
            body.append(Text(T(f"Outside the allowed directories: {ctx.blocked_path}",
                               f"Di luar folder yang diizinkan: {ctx.blocked_path}"), style="dim"))
        title = getattr(ctx, "title", None) or T("Claude needs your permission", "Claude minta izin")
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
        lines = [T("[bold]1[/] Yes", "[bold]1[/] Ya")]
        if rules:
            lines.append(T(f"[bold]2[/] Yes, and don't ask again for [bold]{rich_escape(rules)}[/]",
                           f"[bold]2[/] Ya, dan jangan tanya lagi untuk [bold]{rich_escape(rules)}[/]")
                         + (T(f" [dim](saved in {rich_escape(where)})[/]", f" [dim](disimpan di {rich_escape(where)})[/]")
                            if where else ""))
        else:
            lines.append(T(f"[bold]2[/] Yes, and don't ask again for [bold]{rich_escape(tool)}[/] "
                           "[dim](until you exit)[/]",
                           f"[bold]2[/] Ya, dan jangan tanya lagi untuk [bold]{rich_escape(tool)}[/] "
                           "[dim](sampai script ditutup)[/]"))
        lines.append(T("[bold]3[/] No, and tell Claude what to do differently",
                       "[bold]3[/] Tidak, dan beri tahu Claude harus bagaimana"))
        ans = choose_menu(lines, T("[yellow]Choose[/] [dim]\\[1/2/3, Enter=1][/] › ",
                                   "[yellow]Pilih[/] [dim]\\[1/2/3, Enter=1][/] › ")).strip().lower()
        if ans == CANCEL:
            return self.cancelled(T(f"{tool} permission", f"Izin {tool}"))
        why = ""
        if ans not in ("", "1", "y", "ya", "yes", "2", "a", "always", "selalu"):
            why = ask(T("[dim]Tell Claude what to do differently (optional, Enter to skip):[/] ",
                        "[dim]Kasih tahu Claude harus gimana (opsional, Enter untuk lewati):[/] "))
            ans, why = "no", ("" if why == CANCEL else why)
        return self.permission_answer(tool, ans, suggestions, rules, why)

    def permission_answer(self, tool: str, ans: str, suggestions: list[Any], rules: str, why: str = "") -> Any:
        """Jawaban izin -> hasil untuk Claude Code. ans: "1"/"yes" = ya, "2"/"always" = jangan tanya lagi, lainnya = tidak."""
        if ans in ("", "1", "y", "ya", "yes"):
            return PermissionResultAllow()
        if ans in ("2", "a", "always", "selalu"):
            if rules:
                console.print(T(f"[dim]✓ Rule added: {rich_escape(rules)}[/]", f"[dim]✓ Aturan ditambahkan: {rich_escape(rules)}[/]"))
                for s in suggestions:  # saran bisa ikut mengganti mode (mis. acceptEdits) -> sinkronkan footer
                    if s.type == "setMode" and s.mode:
                        self.args.mode = s.mode
                return PermissionResultAllow(updated_permissions=suggestions)
            self.session_allow.add(tool)
            console.print(T(f"[dim]✓ {rich_escape(tool)} allowed without asking until you exit.[/]",
                            f"[dim]✓ {rich_escape(tool)} diizinkan tanpa tanya sampai keluar dari script.[/]"))
            return PermissionResultAllow()
        return PermissionResultDeny(message=why or T(f"The user denied the use of {tool}. Ask what to do instead.",
                                                     f"User menolak penggunaan {tool}. Tanyakan alternatifnya."))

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
        console.print(T("[yellow]? Claude asked a question, but there is no terminal to answer: Claude was told to "
                        "decide on its own.[/]",
                        "[yellow]? Claude bertanya, tapi tidak ada terminal untuk menjawab: Claude diminta "
                        "memutuskan sendiri.[/]"))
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
            choices.append(Text.assemble((f"{n + 1}. ", "bold"), (T("Other", "Lainnya"), "bold"),
                                         (T("  type your own answer", "  ketik jawabanmu sendiri"), "dim")))
            title = T("❓ Claude asks", "❓ Claude bertanya") + (f" ({i}/{len(qs)})" if len(qs) > 1 else "") + \
                    (f" · {rich_escape(q['header'])}" if q["header"] else "")
            console.print(Panel(Text(q["question"], style="bold"), title=title, title_align="left", border_style="cyan"))
            hint = (T(f"1-{n + 1}, several allowed e.g. 1,3", f"1-{n + 1}, boleh beberapa mis. 1,3") if q["multi"]
                    else f"1-{n + 1}, Enter=1") + T(", or just type your answer", ", atau langsung ketik jawabanmu")
            while True:
                ans = choose_menu(choices, T(f"[cyan]Answer[/] [dim]\\[{hint}][/] › ", f"[cyan]Jawab[/] [dim]\\[{hint}][/] › "),
                                  multi=q["multi"])
                if ans == CANCEL:
                    return self.cancelled(T("Claude's question", "Pertanyaan Claude"))
                picks = [1] if not ans and n else self.parse_choice(ans, n, q["multi"])
                if picks is None and re.fullmatch(r"[\d,\s]+", ans):
                    console.print(T(f"[yellow]Pick a number 1-{n + 1}", f"[yellow]Pilih nomor 1-{n + 1}")
                                  + ("" if q["multi"] else T(" (just one)", " (satu saja)")) + ".[/]")
                    continue
                if picks is None:  # teks bebas = jawaban sendiri
                    answer = ans
                else:
                    labels = [opts[k - 1]["label"] for k in picks if k <= n]
                    if n + 1 in picks:
                        own = ask(T("[dim]Your answer:[/] ", "[dim]Jawabanmu:[/] "), raw=True)
                        if own == CANCEL:
                            return self.cancelled(T("Claude's question", "Pertanyaan Claude"))
                        if own:
                            labels.append(own)
                    answer = ", ".join(labels)
                if answer:
                    break
                console.print(T("[yellow]The answer is empty. Pick a number or type your answer.[/]",
                                "[yellow]Jawabannya kosong. Pilih nomor atau ketik jawabanmu.[/]"))
            answers[q["question"]] = answer
            console.print(f"[dim]  → {rich_escape(answer)}[/]")
        return self.questions_result(inp, answers)

    def ask_plan(self, inp: dict[str, Any]) -> Any:
        console.print(Panel(Markdown(inp.get("plan") or T("(empty plan)", "(rencana kosong)")),
                            title=T("📋 Claude's plan", "📋 Rencana dari Claude"), title_align="left", border_style="cyan"))
        ans = choose_menu([T("[bold]1[/] Yes, start and auto-accept edits", "[bold]1[/] Ya, mulai dan auto-terima edit"),
                           T("[bold]2[/] Yes, but ask before each edit", "[bold]2[/] Ya, tapi tanya dulu setiap edit"),
                           T("[bold]3[/] No, keep planning", "[bold]3[/] Tidak, lanjut merencanakan")],
                          T("[yellow]Approve the plan?[/] [dim]\\[1/2/3, Enter=1][/] › ",
                            "[yellow]Setujui rencana?[/] [dim]\\[1/2/3, Enter=1][/] › ")).strip().lower()
        if ans == CANCEL:
            return self.cancelled(T("Plan approval", "Persetujuan rencana"))
        if ans in ("", "1", "y", "ya", "yes", "2"):
            return self.plan_answer(ans)
        why = ask(T("[dim]What should change in the plan?[/] ", "[dim]Apa yang perlu diubah dari rencananya?[/] "))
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
        return PermissionResultDeny(message=why or T("The user hasn't approved this plan yet. Ask what needs to change.",
                                                     "User belum setuju dengan rencana ini. Tanyakan apa yang perlu diubah."))


class UIInputMixin:
    """Bagian UI: !command, # catatan, lampiran (gambar ditempel, file diseret) dan @mention."""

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
            deadline = time.monotonic() + 600
            while True:
                try:
                    out, err = proc.communicate(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    if self.shell_stopped and proc.poll() is not None:
                        # Stop: shell-nya sudah mati, tapi proses cucu yang lolos dari kill (mis. baru saja dijalankan
                        # shell saat taskkill) masih memegang pipe output -> jangan menunggu sampai ia selesai.
                        out, err = "", ""
                        break
                    if time.monotonic() > deadline:
                        raise
            code = proc.returncode
            if self.shell_stopped:
                err = (err + "\n" if err else "") + T("stopped by user", "dihentikan user")
        except KeyboardInterrupt:
            if proc is not None:
                kill_tree(proc)
            console.print(T("[yellow]  ⎿ cancelled[/]", "[yellow]  ⎿ dibatalkan[/]"))
            return
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            out, err, code = "", T("timed out after 600 seconds", "timeout setelah 600 detik"), -1
        except (OSError, ValueError) as e:
            console.print(T(f"[red]  ⎿ Couldn't run the command: {rich_escape(str(e))}[/]",
                            f"[red]  ⎿ Command tidak bisa dijalankan: {rich_escape(str(e))}[/]"))
            return
        finally:
            self.shell_proc = None
        combined = (out + ("\n" if out and err else "") + err).rstrip("\n")
        lines = combined.splitlines() or [T("(no output)", "(tidak ada output)")]
        shown = "\n    ".join(clip(x, 200) for x in lines[:30])
        if len(lines) > 30:
            shown += T(f"\n    … +{len(lines) - 30} lines", f"\n    … +{len(lines) - 30} baris")
        console.print(Text(f"  ⎿ {shown}", style="red" if code else "dim"))
        if code:
            console.print(f"[dim]  exit code {code}[/]")
        if len(combined) > MAX_SHELL_CONTEXT:
            combined = T("…(truncated)…\n", "…(dipotong)…\n") + combined[-MAX_SHELL_CONTEXT:]
        self.pending_context.append(
            f"<bash-input>{cmd}</bash-input>\n<bash-output exit_code=\"{code}\">\n{combined}\n</bash-output>"
        )
        console.print(T("[dim]  (the output will be sent to Claude with your next message)[/]",
                        "[dim]  (output akan ikut dikirim ke Claude bersama pesan berikutnya)[/]"))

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
            console.print(T(f"[red]✗ Couldn't write CLAUDE.md: {rich_escape(str(e))}[/]",
                            f"[red]✗ Gagal menulis CLAUDE.md: {rich_escape(str(e))}[/]"))
            return
        console.print(T("[green]✓ Saved to project memory[/] [dim](CLAUDE.md)[/]",
                        "[green]✓ Disimpan ke memori proyek[/] [dim](CLAUDE.md)[/]"))
        self.pending_context.append(T(f"(The user added a note to CLAUDE.md; follow it from now on: {note})",
                                      f"(User menambahkan catatan ke CLAUDE.md, ikuti mulai sekarang: {note})"))

    # ---------- lampiran: gambar ditempel (Ctrl+V) atau file diseret ke terminal ----------
    ATT_TOKEN_RE = re.compile(r"\[(?:Gambar|Lampiran|Image|File) #(\d+)\]")  # both languages

    def add_attachment(self, path: Path) -> str:
        """Daftarkan file lampiran; mengembalikan token yang ditaruh di ketikan user, mis. "[Gambar #1]"."""
        self.att_seq += 1
        self.attachments[self.att_seq] = path
        img = path.suffix.lower() in IMAGE_TYPES
        return T(f"[{'Image' if img else 'File'} #{self.att_seq}]", f"[{'Gambar' if img else 'Lampiran'} #{self.att_seq}]")

    def paste_image(self) -> str | None:
        """Gambar di clipboard -> token lampiran (None kalau clipboard tidak berisi gambar)."""
        path = clipboard_image()
        if path is None:
            return None
        tok = self.add_attachment(path)
        size = fmt_size(path.stat().st_size)
        self.note(T(f"[dim]📎 {tok} pasted from the clipboard ({size}) · delete it from your message "
                    "to cancel[/]",
                    f"[dim]📎 {tok} ditempel dari clipboard ({size}) · hapus teksnya dari pesan "
                    "untuk membatalkan[/]"))
        return tok

    def paste_big_text(self, data: str) -> str | None:
        """Tempelan teks raksasa (log, dump) -> lampiran .txt, supaya kolom ketik dan riwayat input tetap ringan
        (T3 Code melakukan hal yang sama mulai 32 KB). None kalau tempelannya biasa saja."""
        if len(data.encode("utf-8", "replace")) < BIG_PASTE_BYTES:
            return None
        try:
            path = upload_folder() / T(f"paste-{self.att_seq + 1}.txt", f"tempelan-{self.att_seq + 1}.txt")
            path.write_text(data, encoding="utf-8", errors="replace")
        except OSError:
            return None
        tok = self.add_attachment(path)
        size = fmt_size(len(data.encode('utf-8', 'replace')))
        self.note(T(f"[dim]📎 {tok}: long text ({size}, "
                    f"{data.count(chr(10)) + 1} lines) attached as a file · delete it from your message to cancel[/]",
                    f"[dim]📎 {tok}: teks panjang ({size}, "
                    f"{data.count(chr(10)) + 1} baris) dilampirkan sebagai file · hapus teksnya dari pesan untuk membatalkan[/]"))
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
                self.note(T(f"[yellow]📎 {rich_escape(f.name)} can't be attached (max "
                            f"{UPLOAD_MAX // 1024 // 1024} MB).[/]",
                            f"[yellow]📎 {rich_escape(f.name)} tidak bisa dilampirkan (maks "
                            f"{UPLOAD_MAX // 1024 // 1024} MB).[/]"))
                return None
            toks.append(self.add_attachment(stored))
        if not toks:
            return None
        names = rich_escape(', '.join(f.name for f in files))
        self.note(T(f"[dim]📎 {' '.join(toks)}: {names} attached · delete them from your message "
                    "to cancel[/]",
                    f"[dim]📎 {' '.join(toks)}: {names} dilampirkan · hapus "
                    "teksnya dari pesan untuk membatalkan[/]"))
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
            console.print(T(f"[dim]  ⎿ Attaching {rich_escape(f.name)}[/]", f"[dim]  ⎿ Melampirkan {rich_escape(f.name)}[/]"))
        return (prompt + "\n\n" + ATT_HEAD + "\n"
                + "\n".join(f"- {f}" + (T(" (image)", " (gambar)") if f.suffix.lower() in IMAGE_TYPES else "") for f in used))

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
                        console.print(T(f"[dim]  ⎿ @{raw}: binary file, only its path is mentioned[/]",
                                        f"[dim]  ⎿ @{raw}: file biner, cuma path-nya yang disebut[/]"))
                        continue
                    text = data[:MAX_MENTION_BYTES].decode("utf-8", "replace")
                    cut = T("\n…(truncated)…", "\n…(dipotong)…") if len(data) > MAX_MENTION_BYTES else ""
                    blocks.append(f'<file path="{raw}">\n{text}{cut}\n</file>')
                    console.print(T(f"[dim]  ⎿ Attaching @{raw} ({len(text.splitlines())} lines)[/]",
                                    f"[dim]  ⎿ Melampirkan @{raw} ({len(text.splitlines())} baris)[/]"))
                elif p.is_dir():
                    names = sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir()
                                   if x.name not in (".git", "node_modules", "__pycache__"))
                    blocks.append(f'<directory path="{raw}">\n' + "\n".join(names[:300]) + "\n</directory>")
                    console.print(T(f"[dim]  ⎿ Attaching the listing of @{raw} ({len(names)} items)[/]",
                                    f"[dim]  ⎿ Melampirkan isi folder @{raw} ({len(names)} item)[/]"))
            except OSError:
                continue
        if not blocks:
            return prompt
        return (prompt + T("\n\nFiles/folders the user mentioned with @ (already attached, no need to read them again):\n",
                           "\n\nFile/folder yang disebut user dengan @ (sudah dilampirkan, tidak perlu dibaca ulang):\n")
                + "\n".join(blocks))


class UI(UIViewMixin, UIGoalMixin, UIPermissionMixin, UIInputMixin):
    """UI terminal. Method-nya dibagi ke beberapa file: 24_ui_view, 26_ui_goal, 27_ui_perms, 28_ui_input (mixin)."""

    def __init__(self, repo: Path, args: argparse.Namespace):
        self.repo = repo
        self.args = args
        self.client: ClaudeSDKClient | None = None
        self.spinner = Spinner(SPINNER_NAME, style="red")  # detak jantung: Claude sedang bekerja
        self.live: Live | None = None  # spinner + baris progres tugas background di bawahnya
        self.spinning = False
        self.session_allow: set[str] = set()
        self.extra_dirs: list[str] = []  # /add-dir: folder tambahan untuk Claude (ikut dipakai saat menyambung ulang)
        self.flag_settings: dict[str, Any] = {}  # pengaturan sesi yang dikirim lewat apply_flag_settings
        self.keys = KeyWatcher()
        self.prompt = PromptInput(self)
        self.pending_context: list[str] = []
        self.shell_proc: Any = None  # !command yang sedang jalan (GUI: bisa dihentikan dengan Stop)
        self.shell_stopped = False
        self.attachments: dict[int, Path] = {}  # lampiran yang ditempel/diseret: nomor di token "[Gambar #N]" -> file
        self.att_seq = 0
        self.last_ctrl_c = 0.0
        self.auth_source = T("(shown after the first message)", "(muncul setelah pesan pertama)")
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
        self.ci_status = ""  # /pr watch: "#12 jalan" / "#12 gagal" / "#12 hijau"
        # Kena limit API: lanjut otomatis saat reset atau manual (/limit, --on-limit)
        self.limit_mode = limit_mode_default(getattr(args, "on_limit", None))
        self.limit_task: asyncio.Task | None = None  # menunggu limit reset
        self.limit_at = 0.0  # jam reset yang sedang ditunggu (epoch; 0 = tidak menunggu)
        self.limit_kind = ""
        self.limit_auto = False  # saat reset: kirim "lanjutkan" sendiri
        self.limit_streak = 0  # lanjut otomatis berturut-turut yang kena limit lagi
        self.limit_warned = 0.0  # peringatan "mendekati limit" terakhir (jam reset-nya)
        self.turn_seq = 0  # nomor giliran user; berubah = user sudah melanjutkan sendiri
        sl = statusline_setting(args)  # /statusline atau statusLine di ~/.claude/settings.json (--user-settings)
        self.statusline: StatusLine | None = StatusLine(sl[0], repo) if sl else None
        self.memory_watch: tuple[Path, bytes] | None = None  # /memory edit tanpa menunggu editor (GUI, open -t)
        self.begin_turn(None)
        self.reset()
        self.attach(None)

    def attach(self, client: ClaudeSDKClient | None) -> None:
        """Proses Claude baru (awal, /clear, /resume, auto-recovery): status giliran & tugas mulai dari nol."""
        self.client = client
        self.flag_settings = {}  # proses baru: effort & folder tambahan sudah ikut lewat opsi saat menyambung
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
        self.api_error: tuple[str, str] | None = None  # (jenis, teks) error API terakhir di giliran ini
        self.limit_event: tuple[float, str] | None = None  # rate_limit_event "rejected": (jam reset, jenis)
        self.limit_hit: tuple[float, str] | None = None  # giliran ini berhenti karena limit: (jam reset, jenis)
        # (goal.paused sengaja TIDAK di-reset di sini: giliran "/goal" (status) harus tetap melihatnya;
        #  jeda dicabut di classify() begitu prompt user benar-benar diproses Claude)

    def status_text(self) -> Text:
        bits = [fmt_dur(time.monotonic() - self.turn_start)]
        tokens = sum(list(self.out_tokens.values()))
        if tokens:
            bits.append(T(f"↓ {fmt_tokens(tokens)} tokens", f"↓ {fmt_tokens(tokens)} token"))
        if self.goal:
            bits.append(self.goal_note or T(f"🎯 goal · {self.goal.checks} check{'' if self.goal.checks == 1 else 's'}", f"🎯 goal · {self.goal.checks} cek"))
        bits.append(T("esc to interrupt", "esc untuk berhenti"))
        t = Text()
        if self.waiting_bg:
            n = len(self.running_bg())
            t.append(T(f"Waiting for {n} background task(s) to finish…", f"Menunggu {n} tugas background selesai…") if n
                     else T("Waiting for Claude to respond…", "Menunggu Claude menanggapi…"), style="cyan")
        else:
            t.append(f"{self.verb}…", style="cyan")
            agent = self.active_fg_agent()
            if agent:  # sub-agent foreground sedang bekerja -> tampilkan progresnya
                t.append(f" Agent: {clip(agent.desc, 40)}", style="bold")
                prog = [T(f"{agent.tool_uses} tool uses", f"{agent.tool_uses} tool")] if agent.tool_uses else []
                if agent.tokens:
                    prog.append(T(f"{fmt_tokens(agent.tokens)} tokens", f"{fmt_tokens(agent.tokens)} token"))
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
            rows.append(Text(T(f"    … +{len(running) - MAX_TASK_LINES} more background tasks · /tasks",
                                f"    … +{len(running) - MAX_TASK_LINES} tugas background lagi · /tasks"), style="dim"))
        return rows

    def footer(self) -> Text:
        mode = self.args.mode
        t = Text("  ")
        t.append(MODE_LABEL.get(mode, mode), style="bold red" if mode == "bypassPermissions" else "magenta")
        if mode in MODE_CYCLE:
            t.append(" (shift+tab)", style="dim")
        vim = vim_insert_mode()
        if vim is not None:
            t.append("  ·  " + ("-- INSERT --" if vim else "-- NORMAL --"), style="green" if vim else "bold yellow")
        extra = [self.args.model.replace("claude-", "") + (f" · effort {self.args.effort}" if self.args.effort else "")]
        if self.ctx_pct is not None:
            extra.append(T(f"context {self.ctx_pct:.0f}%", f"konteks {self.ctx_pct:.0f}%"))
        extra.append(f"${self.cost_total:.4f}")
        t.append("  ·  " + " · ".join(extra), style="dim")
        g = self.goal
        if g:
            dur = fmt_dur(time.monotonic() - g.set_at)
            t.append(T(f"  ·  🎯 goal · {dur} · {g.checks} check{'' if g.checks == 1 else 's'}", f"  ·  🎯 goal · {dur} · {g.checks} cek")
                     + (" ⏸" if g.paused else ""), style="yellow" if g.paused else "cyan")
            t.append(" (/goal)", style="dim")
        runs = [r for r in PARALLEL_RUNS if r.proc.poll() is None]
        if runs:
            t.append(T(f"  ·  ⧉ {len(runs)} parallel", f"  ·  ⧉ {len(runs)} paralel"), style="cyan")
            t.append(" (/paralel)", style="dim")
        n = len(self.running_bg())
        if n:
            t.append(f"  ·  ⧗ {n} background", style="yellow")
            t.append(" (/tasks)", style="dim")
        elif not g:
            t.append(T(" · ? for help", " · ? untuk bantuan"), style="dim")
        if self.ci_status:
            t.append(f"  ·  CI {self.ci_status}", style="red" if ("gagal" in self.ci_status or "failed" in self.ci_status) else "cyan")
        if self.limit_at:
            t.append(f"  ·  ⏸ {self.limit_label()}", style="yellow")
            t.append(" (/limit)", style="dim")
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
        names = ", ".join(Path(f["path"]).name for f in files[:4]) + (T(f", +{len(files) - 4} more", f", +{len(files) - 4} lagi") if len(files) > 4 else "")
        await self.say(T(f"[cyan]📝 {len(files)} {'file' if len(files) == 1 else 'files'} changed[/] [green]+{add}[/] [red]−{dele}[/] "
                         f"[dim]· {rich_escape(names)} · /diff turn for details · /commit to commit[/]",
                         f"[cyan]📝 {len(files)} file berubah[/] [green]+{add}[/] [red]−{dele}[/] "
                         f"[dim]· {rich_escape(names)} · /diff turn untuk detail · /commit untuk commit[/]"))

    def queue_rows(self) -> list[Text]:
        """Pesan susulan yang belum dibaca Claude + ketikan yang antre sampai giliran selesai (toolbar)."""
        rows: list[Text] = []
        pending = [label for _, label in list(self.sent_pending)]
        queued = list(self.prompt.queue)
        for what, items in ((T("read by Claude after this step", "dibaca Claude setelah langkah ini"), pending),
                            (T("after the turn ends", "setelah giliran selesai"), queued)):
            for text in items[:2]:
                rows.append(Text.assemble(("  ⏳ ", "yellow"), (f"{what}: ", "dim"), (clip(oneline(text), 70), "")))
            if len(items) > 2:
                rows.append(Text(T(f"     … +{len(items) - 2} more", f"     … +{len(items) - 2} lagi"), style="dim"))
        if queued:
            rows[-1].append(T("  (↑ on an empty prompt = take back)", "  (↑ di kolom kosong = ambil kembali)"), style="dim")
        return rows

    def toolbar(self) -> Any:
        """Toolbar di bawah prompt: mode/model/biaya, spinner saat Claude bekerja, pesan yang antre,
        progres live tugas background."""
        try:
            width = max(shutil.get_terminal_size().columns - 1, 20)
            lines = [self.footer()]
            if self.statusline is not None:
                custom = self.statusline.get(lambda: statusline_payload(self))
                if custom:
                    lines.append(Text("  ") + Text.from_ansi(custom))
            if self.fg_active:  # giliran kita jalan dengan prompt aktif: spinner di sini (bukan Live)
                self.spinner.update(text=self.status_text())
                lines.append(self.spinner.render(time.monotonic()))  # type: ignore[arg-type]
            elif self.auto_running():
                dur = fmt_dur(time.monotonic() - self.auto_start)
                lines.append(Text(T(f"  ✻ Claude is responding to a background task… ({dur}"
                                    " · esc to interrupt)",
                                    f"  ✻ Claude menanggapi tugas background… ({dur}"
                                    " · esc untuk berhenti)"), style="cyan"))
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
        asyncio.ensure_future(self.say(T("[yellow]⏹ Stopping Claude's automatic response…[/]",
                                         "[yellow]⏹ Menghentikan respons otomatis Claude…[/]")))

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
                    console.print(T(f"[yellow]⏹ Stopping #{t.num} {clip(oneline(t.desc), 60)}…[/]",
                                    f"[yellow]⏹ Menghentikan #{t.num} {clip(oneline(t.desc), 60)}…[/]"))
                if targets and client is not None:
                    asyncio.ensure_future(stop_bg(client, self, targets))
            elif name == "/mode" and arg in MODES:
                prev, self.args.mode = self.args.mode, arg

                async def apply_mode() -> None:  # mesin bisa menolak (mis. bypassPermissions tanpa --yolo)
                    try:
                        await client.set_permission_mode(arg)  # type: ignore[union-attr]
                    except Exception as e:  # pesan sama dengan jalur biasa (loop prompt): "✗ /mode gagal: …"
                        self.args.mode = prev
                        err = rich_escape(clip(oneline(str(e) or type(e).__name__), 300))
                        self.note(T(f"[red]✗ /mode failed: {err}[/]", f"[red]✗ /mode gagal: {err}[/]"))
                        return
                    self.note(T(f"[green]✓ Permission mode changed to {arg}[/]", f"[green]✓ Mode izin diganti ke {arg}[/]"))  # baru setelah mesin menerimanya

                if client is not None:
                    asyncio.ensure_future(apply_mode())
                else:
                    console.print(T(f"[green]✓ Permission mode changed to {arg}[/]", f"[green]✓ Mode izin diganti ke {arg}[/]"))
            elif client is not None:
                await handle_command(text, client, self)

        try:
            await self.prompt.above(job)
        except Exception as e:
            self.note(T(f"[red]✗ {name} failed: {e}[/]", f"[red]✗ {name} gagal: {e}[/]"))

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
                raise ClaudeSDKError(T("the Claude engine is not running", "mesin Claude tidak aktif"))
            await self.client.query(to_send)
        except Exception as e:
            with contextlib.suppress(ValueError):
                self.sent_pending.remove(entry)
            self.note(T(f"[red]✗ Couldn't send the follow-up message: {e}[/]", f"[red]✗ Gagal mengirim pesan susulan: {e}[/]"))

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
                self.note(T(f"{lead}[dim]goal status check skipped[/]", f"{lead}[dim]cek status goal dilewati[/]"))
                if fut is not None and not fut.done():
                    fut.set_result(None)
                return True
            self.interrupted = True
            self.spin_stop()
            self.note(T(f"{lead}[yellow]⏹ Stopping Claude…[/]", f"{lead}[yellow]⏹ Menghentikan Claude…[/]"))
            if self.client:
                asyncio.ensure_future(self._call(self.client.interrupt()))
            return True
        if self.auto_running() and not self.auto_interrupted:
            self.interrupt_auto()
            return True
        return False

    async def confirm_exit_above(self) -> None:
        """Ctrl+D saat Claude bekerja: tanya dulu di atas prompt; kalau ya, prompt ditutup (loop utama keluar)."""
        if await self.prompt.above(lambda: confirm_drop_tasks(self, T("exiting", "keluar"))):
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
            self.note(T("[yellow]⚠ Follow-up message not processed by Claude:[/] ",
                        "[yellow]⚠ Pesan susulan tidak diproses Claude:[/] ") + rich_escape(clip(oneline(label), 80)))
        self.sent_pending.clear()
        fut.set_result(self.last_result)

    # ---------- pesan dari SDK ----------
    def render(self, msg: Any) -> None:
        if isinstance(msg, StreamEvent):
            self.on_stream(msg)
            return
        if isinstance(msg, RateLimitEvent):
            self.on_rate_limit(msg.rate_limit_info)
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
                console.print(T("[dim]✻ Conversation compacted[/]", "[dim]✻ Konteks percakapan dipadatkan (compact)[/]"))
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
                console.print(T(f"[red]⚠ API error: {msg.error}[/]", f"[red]⚠ Error dari API: {msg.error}[/]"))
            if msg.error or getattr(msg, "model", "") == "<synthetic>":  # pesan error buatan mesin ("API Error: ...")
                text = " ".join(b.text for b in msg.content if isinstance(b, TextBlock))
                if msg.error or text.startswith("API Error"):
                    self.api_error = (str(msg.error or ""), text)
            usage = getattr(msg, "usage", None) or {}
            if usage.get("output_tokens"):
                key = getattr(msg, "message_id", None) or str(id(msg))
                self.out_tokens[key] = usage["output_tokens"]
            if self.goal and not nested and getattr(msg, "stop_reason", None) == "end_turn":
                self.goal_note = T("🎯 checker is evaluating the goal…", "🎯 pemeriksa menilai goal…")  # Claude selesai bicara -> Stop hook (pemeriksa) jalan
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
                    # Gema dari prompt user sendiri (bukan notifikasi otomatis) -> titik untuk /rewind dan /edit
                    self.checkpoints.append((msg.uuid, self.checkpoint_label))
                    self.on_checkpoint(msg.uuid, self.checkpoint_label)
                    self.checkpoint_label = None
        elif isinstance(msg, ResultMessage):
            self.on_result(msg)

    # ---------- limit API ----------
    def on_rate_limit(self, info: Any) -> None:
        """rate_limit_event dari mesin: "rejected" = limit tercapai (dipakai saat giliran berhenti), "allowed_warning" =
        hampir habis (diberi tahu sekali per jendela limit)."""
        status, reset = getattr(info, "status", ""), getattr(info, "resets_at", None)
        kind = {"five_hour": T("5-hour limit", "limit 5 jam"), "seven_day": T("weekly limit", "limit mingguan"),
                "seven_day_opus": T("weekly Opus limit", "limit mingguan Opus"),
                "seven_day_sonnet": T("weekly Sonnet limit", "limit mingguan Sonnet")}.get(
            getattr(info, "rate_limit_type", None) or "", T("usage limit", "batas pemakaian"))
        if status == "rejected":
            LOG.warning("kena %s, reset %s", kind, reset)
            self.limit_event = (float(reset), kind) if reset else (time.time() + LIMIT_DEFAULT_WAIT, kind)
        elif status == "allowed_warning" and reset and float(reset) != self.limit_warned:
            self.limit_warned = float(reset)
            used = getattr(info, "utilization", None)
            pct = T(f" ({used * 100:.0f}% used)", f" ({used * 100:.0f}% terpakai)") if isinstance(used, (int, float)) else ""
            console.print(T(f"[yellow]⚠ Approaching the {kind}{pct}[/] [dim]· resets {fmt_clock(float(reset))} · "
                            f"if hit: {LIMIT_MODES[self.limit_mode]} (/limit)[/]",
                            f"[yellow]⚠ Mendekati {kind}{pct}[/] [dim]· reset {fmt_clock(float(reset))} · "
                            f"kalau kena: {LIMIT_MODES[self.limit_mode]} (/limit)[/]"))

    def note_limit(self, msg: ResultMessage) -> bool:
        """Giliran gagal: kalau penyebabnya limit, catat jam reset-nya dan (mode interaktif) mulai menunggu."""
        if self.interrupted:
            return False
        kind, text = self.api_error or ("", "")
        hit = parse_limit(f"{msg.result or ''}\n{text}", kind) or self.limit_event
        if hit is None:
            return False
        self.limit_hit = hit
        if not self.args.print and (self.prompt.interactive or getattr(self, "gui", False)):
            old = self.limit_task
            if old is not None and not old.done():
                old.cancel()
            self.limit_task = asyncio.ensure_future(limit_flow(self, *hit))
        return True

    def limit_label(self) -> str:
        left = fmt_dur(self.limit_at - time.time())
        if self.limit_auto:
            return T(f"limit · auto-continue in {left}", f"limit · lanjut otomatis {left}")
        return T(f"limit resets in {left}", f"limit reset {left}")

    def on_checkpoint(self, uuid: str, label: str) -> None:
        """Prompt user tercatat (uuid-nya diketahui). GUI: tombol "Edit dari sini" di gelembungnya."""

    def notify_done(self, text: str) -> None:
        """Kejadian di latar (mis. CI selesai): terminal berbunyi sekali (GUI: notifikasi browser)."""
        if not (os.environ.get("CCMINI_NO_BELL") or self.args.print or not is_terminal(sys.stdout)):
            console.bell()

    def print_auto_header(self) -> None:
        self.auto_header = False
        console.print()
        if self.bg_finished:
            console.print(T("[cyan]✻ Background task finished — Claude is responding to the result[/] [dim](esc to interrupt)[/]",
                            "[cyan]✻ Tugas background selesai — Claude menanggapi hasilnya[/] [dim](esc untuk menghentikan)[/]"))
        elif self.goal:
            console.print(T("[cyan]✻ Claude is continuing the goal automatically[/] [dim](esc to interrupt)[/]",
                            "[cyan]✻ Claude melanjutkan goal secara otomatis[/] [dim](esc untuk menghentikan)[/]"))
        else:
            console.print(T("[cyan]✻ Claude is continuing automatically[/]", "[cyan]✻ Claude melanjutkan secara otomatis[/]"))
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
            console.print(Text(T(f"⚠ Couldn't display {type(msg).__name__}: {e}", f"⚠ Gagal menampilkan {type(msg).__name__}: {e}"),
                               style="dim"))

    def on_pump_error(self, err: BaseException) -> None:
        LOG.error("pembaca pesan berhenti: %s: %s", type(err).__name__, err)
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
            cmd = command_name(c)
            if cmd:
                self.prompt.commands.setdefault(cmd, "")
        if self.header_shown:
            return
        self.header_shown = True
        console.print(T(
            f"[dim]✓ Connected · model [bold]{data.get('model', '?')}[/bold] · "
            f"mode {data.get('permissionMode', '?')} · auth: {source} · "
            f"{len(data.get('tools', []))} tools available[/]",
            f"[dim]✓ Terhubung · model [bold]{data.get('model', '?')}[/bold] · "
            f"mode {data.get('permissionMode', '?')} · auth: {source} · "
            f"{len(data.get('tools', []))} tool tersedia[/]"
        ))
        tools = data.get("tools") or []
        if "PowerShell" in tools and "Bash" not in tools:  # Windows tanpa Git Bash
            console.print(T("[dim]  Commands run through PowerShell (Git Bash not found · "
                            "install Git for Windows to use Bash: winget install -e --id Git.Git)[/]",
                            "[dim]  Command dijalankan lewat PowerShell (Git Bash tidak ditemukan · "
                            "pasang Git for Windows untuk memakai Bash: winget install -e --id Git.Git)[/]"))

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
        LOG.info("giliran selesai: %s · %s langkah · %.1f dtk · $%.4f · model %s", msg.subtype, msg.num_turns,
                 (msg.duration_ms or 0) / 1000, turn_cost, self.args.model)

        if self.result_ours:
            self.last_result = msg
            self.goal_cmd = self.goal_why = None  # jawaban /goal selalu datang di giliran kita sendiri
        self.goal_note = ""
        g = self.goal

        if msg.stop_reason == "refusal":
            console.print(T("[yellow]⚠ Claude declined to continue with this request.[/]",
                            "[yellow]⚠ Claude menolak melanjutkan permintaan ini.[/]"))
        usage = msg.usage or {}
        tokens = (T(f" · ↓ {fmt_tokens(usage['output_tokens'])} tokens", f" · ↓ {fmt_tokens(usage['output_tokens'])} token")
                  if usage.get("output_tokens") else "")
        checks = T(f" · 🎯 {self.turn_checks} check{'' if self.turn_checks == 1 else 's'}", f" · 🎯 {self.turn_checks} cek") if self.turn_checks else ""
        stats = T(f"{msg.num_turns} steps · {msg.duration_ms / 1000:.1f}s{tokens}{checks} · "
                  f"cost: ${turn_cost:.4f} · session total: ${self.cost_total:.4f}",
                  f"{msg.num_turns} langkah · {msg.duration_ms / 1000:.1f} detik{tokens}{checks} · "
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
                head = T("[yellow]⏹ Auto-response interrupted[/]", "[yellow]⏹ Respons otomatis dihentikan[/]")
            elif msg.is_error or msg.subtype != "success":
                head = T(f"[red]✗ Auto-response stopped ({msg.subtype})[/]", f"[red]✗ Respons otomatis berhenti ({msg.subtype})[/]")
                self.auto_failed = True
                self.note_limit(msg)
            else:
                head = T("[green]✓ Auto-response done[/]", "[green]✓ Respons otomatis selesai[/]")
            console.print(f"{head}[dim]  ·  {stats}[/]")
            if g:  # tidak bisa tanya Claude Code dari sini (jalur pembaca pesan) -> simpulkan dari alurnya
                if self.auto_interrupted or msg.is_error or msg.subtype != "success":
                    g.paused, g.pause_cause = True, (T("stopped by user", "dihentikan user") if self.auto_interrupted
                                                     else "error")
                    if not self.auto_interrupted:
                        self.goal_auto_err = msg.subtype  # Claude Code mungkin menghapus goal-nya -> dicek sebelum prompt berikutnya
                    console.print(T(f"[yellow]⏸ Goal paused · {g.pause_cause} · send a message to continue, "
                                    "/goal clear to cancel[/]",
                                    f"[yellow]⏸ Goal dijeda · {g.pause_cause} · kirim pesan untuk melanjutkan, "
                                    "/goal clear untuk membatalkan[/]"))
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
                console.print(T("[green]✓ Done[/]", "[green]✓ Selesai[/]") + f"[dim]  ·  {stats}[/]")
            return  # jawaban seketika (/goal status, dll): tanpa "✓ Selesai · 0 langkah"
        if self.interrupted and self.perm_unanswerable:
            console.print(T("[yellow]⏹ Turn stopped: a permission couldn't be asked (no terminal)[/]",
                            "[yellow]⏹ Giliran dihentikan: ada izin yang tidak bisa ditanyakan (tanpa terminal)[/]"), end="")
        elif self.interrupted and self.sent_pending:  # pesan susulan menunggu: Claude Code lanjut ke pesan itu
            console.print(T("[yellow]⏹ Interrupted by user[/] [dim]· moving on to the follow-up message[/]",
                            "[yellow]⏹ Dihentikan oleh user[/] [dim]· lanjut ke pesan susulan[/]"), end="")
        elif self.interrupted:
            console.print(T("[yellow]⏹ Interrupted by user[/] [dim]· type new instructions, or 'continue'[/]",
                            "[yellow]⏹ Dihentikan oleh user[/] [dim]· ketik instruksi baru, atau 'lanjutkan'[/]"), end="")
        elif msg.subtype == "error_max_budget_usd":
            console.print(T(f"[red]✗ Stopped: budget limit ${self.args.budget} reached.[/]",
                            f"[red]✗ Berhenti: batas budget ${self.args.budget} tercapai.[/]"))
        elif msg.is_error or msg.subtype != "success":
            limited = self.note_limit(msg)
            console.print(T(f"[red]✗ Stopped ({'hit a usage limit' if limited else msg.subtype})[/]",
                            f"[red]✗ Berhenti ({'kena limit' if limited else msg.subtype})[/]"))
            if msg.result and not (self.api_error and msg.result.strip() == self.api_error[1].strip()):
                console.print(f"[red]{rich_escape(clip(msg.result, 500))}[/]")
        elif g and self.turn_capped:
            console.print(T("[yellow]⏹ Turn force-ended — goal paused[/]", "[yellow]⏹ Giliran diakhiri paksa — goal dijeda[/]"), end="")
        else:
            self.limit_streak = 0  # giliran berhasil: hitungan "lanjut otomatis tetap kena limit" mulai lagi
            # Perintah slash yang diteruskan ke Claude (mis. /compact) kadang cuma kirim hasil akhir.
            if not self.printed_text and msg.result and msg.result.strip():
                self.show_text(msg.result)
            console.print(T("[green]✓ Done[/]", "[green]✓ Selesai[/]"), end="")
        console.print(f"[dim]  ·  {stats}[/]")
        self.bell()
        n = len(self.running_bg())
        if n:
            console.print(T(f"[yellow]⧗ {n} background task(s) still running[/] [dim]— live progress below the "
                            "prompt, details: /tasks. Claude responds automatically when they finish",
                            f"[yellow]⧗ {n} tugas background masih berjalan[/] [dim]— progresnya tampil live di bawah "
                            "prompt, detail: /tasks. Claude otomatis menanggapi begitu selesai")
                          + (T(" · goal evaluation is deferred until they finish, then Claude continues automatically",
                               " · penilaian goal ditunda sampai tugas selesai, lalu Claude lanjut otomatis") if g else "")
                          + ".[/]")


# ---------------------------------------------------------------- setelan user (~/.claude), memori, status line, vim
USER_CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
TRUE_WORDS = ("1", "true", "yes", "ya", "on")


def user_settings_enabled(args: Any) -> bool:
    """--user-settings atau CCMINI_USER_SETTINGS=1: muat juga ~/.claude (skill, agent, perintah, hook, MCP, CLAUDE.md
    milik user). Bawaan mati: claude-code-mini hanya memakai setelan proyek, supaya hook / plugin dari instalasi
    Claude Code biasa tidak ikut jalan (dan tidak ikut memakan biaya API) tanpa disengaja."""
    return bool(getattr(args, "user_settings", False)) or \
        os.environ.get("CCMINI_USER_SETTINGS", "").strip().lower() in TRUE_WORDS


def setting_sources(args: Any) -> list[str]:
    return ["user", "project", "local"] if user_settings_enabled(args) else ["project", "local"]


# ---------- /memory: file CLAUDE.md yang dibaca Claude ----------
def memory_files(repo: Path, user: bool) -> list[dict[str, Any]]:
    """File memori yang dimuat Claude Code untuk folder ini, urut dari yang paling umum: memori user (~/.claude),
    CLAUDE.md di folder induk, lalu milik proyek (CLAUDE.md, .claude/CLAUDE.md, CLAUDE.local.md).
    Tiap item: path, label, loaded (False = ada tapi tidak dimuat), exists."""
    out: list[dict[str, Any]] = []
    upath = USER_CLAUDE_DIR / "CLAUDE.md"
    if upath.is_file():
        out.append({"path": upath, "label": T("user memory (all projects)", "memori user (semua proyek)"), "loaded": user,
                    "exists": True})
    try:
        repo = repo.resolve()
    except OSError:
        pass
    parents = [d for d in reversed(repo.parents) if d.parent != d]  # tanpa root "/"
    for d in parents:
        for name in ("CLAUDE.md", "CLAUDE.local.md"):
            p = d / name
            if p.is_file() and p != upath:
                out.append({"path": p, "label": T("parent folder", "folder induk"), "loaded": True, "exists": True})
    project = T("project memory (checked into git)", "memori proyek (ikut di git)")
    for rel, label in (("CLAUDE.md", project), (".claude/CLAUDE.md", project),
                       ("CLAUDE.local.md", T("local memory (this computer only)", "memori lokal (hanya di komputer ini)"))):
        p = repo / rel
        if p.is_file():
            out.append({"path": p, "label": label, "loaded": True, "exists": True})
    return out


def editor_command(path: Path) -> tuple[list[str], bool] | None:
    """Perintah untuk membuka path di editor: ($VISUAL/$EDITOR atau cadangan per OS, menunggu sampai editor ditutup?)."""
    env = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if env:
        try:
            parts = shlex.split(env, posix=not WINDOWS)
        except ValueError:
            parts = [env]
        if parts:
            return [*parts, str(path)], True
    if WINDOWS:
        return ["notepad", str(path)], True
    for name in ("nano", "vim", "vi"):
        if shutil.which(name):
            return [name, str(path)], True
    if sys.platform == "darwin":
        return ["open", "-t", str(path)], False
    return None


# ---------- status line buatan sendiri (seperti statusLine di Claude Code) ----------
STATUSLINE_INTERVAL = 2.0  # detik antar menjalankan ulang command-nya
STATUSLINE_TIMEOUT = 3.0


def statusline_setting(args: Any) -> tuple[str, str] | None:
    """(command, sumber). Sengaja hanya dari setelan milik user sendiri: /statusline (prefs claude-code-mini) atau,
    dengan --user-settings, statusLine di ~/.claude/settings.json. Setelan di repo (.claude/settings*.json) TIDAK
    dipakai: repo hasil clone orang lain tidak boleh bisa menjalankan command di komputermu."""
    pref = load_prefs().get("statusline")
    if isinstance(pref, str) and pref.strip():
        return pref.strip(), "/statusline"
    if user_settings_enabled(args):
        try:
            data = json.loads((USER_CLAUDE_DIR / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        sl = data.get("statusLine") if isinstance(data, dict) else None
        if isinstance(sl, dict) and sl.get("type", "command") == "command" and str(sl.get("command") or "").strip():
            return str(sl["command"]).strip(), "~/.claude/settings.json"
    return None


class StatusLine:
    """Menjalankan command status line di latar (paling sering tiap STATUSLINE_INTERVAL detik) dengan info sesi
    sebagai JSON di stdin (format yang sama dengan statusLine Claude Code); baris pertama output-nya tampil di
    toolbar. Toolbar tidak pernah menunggu command-nya."""

    def __init__(self, cmd: str, cwd: Path):
        self.cmd, self.cwd = cmd, cwd
        self.text = ""
        self.error = ""
        self.last = 0.0
        self.running = False

    def get(self, payload: Any) -> str:
        now = time.monotonic()
        if not self.running and now - self.last >= STATUSLINE_INTERVAL:
            self.running, self.last = True, now
            data = payload() if callable(payload) else payload
            threading.Thread(target=self._run, args=(data,), daemon=True).start()
        return self.text

    def _run(self, data: dict[str, Any]) -> None:
        try:
            r = subprocess.run(shell_command(self.cmd), input=json.dumps(data), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=STATUSLINE_TIMEOUT, cwd=str(self.cwd))
            lines = (r.stdout or "").strip("\n").splitlines()
            self.text = lines[0].rstrip() if lines else ""
            err = (r.stderr or "").strip()
            self.error = f"exit {r.returncode}: {clip(oneline(err), 200)}" if r.returncode and err else ""
        except subprocess.TimeoutExpired:
            self.error = T(f"took more than {STATUSLINE_TIMEOUT:.0f} seconds", f"lebih dari {STATUSLINE_TIMEOUT:.0f} detik")
        except Exception as e:  # command tidak ada, dll.
            self.text, self.error = "", str(e) or type(e).__name__
        finally:
            if self.error:
                LOG.warning("status line: %s", self.error)
            self.running = False


def statusline_payload(ui: Any) -> dict[str, Any]:
    a = ui.args
    alias = getattr(a, "model_alias", None)
    return {
        "hook_event_name": "Status",
        "session_id": ui.session_id or "",
        "cwd": str(ui.repo),
        "model": {"id": a.model, "display_name": (alias or a.model.replace("claude-", "")).capitalize()},
        "workspace": {"current_dir": str(ui.repo), "project_dir": str(ui.repo)},
        "version": ui.cli_version or "",
        "cost": {"total_cost_usd": round(ui.cost_total, 6)},
        "context_window": {"used_percentage": ui.ctx_pct},
        "permission_mode": a.mode,
        "effort": a.effort or "",
        "app": "claude-code-mini",
    }


# ---------- mode vim di kolom ketik ----------
def vim_enabled() -> bool:
    return bool(load_prefs().get("vim"))


def vim_insert_mode() -> bool | None:
    """True = INSERT, False = NORMAL, None = mode vim tidak aktif / tidak ada prompt."""
    try:
        app = get_app()
        if app.editing_mode != EditingMode.VI:
            return None
        return app.vi_state.input_mode != ViInputMode.NAVIGATION
    except Exception:
        return None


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
    return oneline(s.custom_title or s.summary or s.first_prompt or T("(untitled)", "(tanpa judul)"))


def session_list(repo: Path, exclude: str | None = None) -> list[tuple[str, str]]:
    """Percakapan lama di folder ini: [(session id, keterangan satu baris)], terbaru dulu."""
    if list_sessions is None:
        console.print(T("[red]The SDK is too old for /resume. Run: pip install -U claude-agent-sdk[/]",
                        "[red]SDK terlalu lama untuk /resume. Jalankan: pip install -U claude-agent-sdk[/]"))
        return []
    try:
        sessions = [s for s in list_sessions(directory=str(repo), limit=20) if s.session_id != exclude]
    except Exception as e:
        console.print(T(f"[red]Couldn't read the session list: {e}[/]", f"[red]Gagal membaca daftar sesi: {e}[/]"))
        return []
    if not sessions:
        console.print(T("[dim]No earlier conversations in this folder yet.[/]",
                        "[dim]Belum ada percakapan lama di folder ini.[/]"))
    out = []
    for s in sessions:
        branch = f"  ⎇ {s.git_branch}" if s.git_branch else ""
        out.append((s.session_id, f"{ago(s.last_modified)} · {clip(session_title(s), 70)}{branch}"))
    return out


def pick_session(repo: Path, exclude: str | None = None) -> str | None:
    sessions = session_list(repo, exclude)
    if not sessions:
        return None
    console.print(T("[bold]Earlier conversations in this folder:[/]", "[bold]Percakapan lama di folder ini:[/]"))
    lines = []
    for i, (_, label) in enumerate(sessions, 1):
        when, _, rest = label.partition(" · ")
        lines.append(f"[bold]{i:>2}[/] [dim]{when:>14}[/]  {rich_escape(rest)}")
    ans = choose_menu(lines, T("Choose [dim](↑↓ then Enter, or a number · Esc cancel)[/] › ",
                               "Pilih [dim](↑↓ lalu Enter, atau nomor · Esc batal)[/] › ")).strip()
    if ans.isdigit() and 1 <= int(ans) <= len(sessions):
        return sessions[int(ans) - 1][0]
    return None


# Pesan ber-role "user" yang bukan ketikan user: obrolan internal Claude Code (/goal, hook, perintah lokal) dan
# pembungkus seperti <command-name>, <system-reminder>, <local-command-stdout>, <task-notification>, <bash-input>.
# Tag HTML/JSX yang diketik user sendiri (<Button>, <div>) tidak punya tanda hubung di namanya, jadi tetap tampil.
INTERNAL_PREFIXES = ("Stop hook feedback:", "A session-scoped Stop hook is now active", "Goal check-in:", "Caveat:")
INTERNAL_TAG_RE = re.compile(r"<[a-z]+[-_][a-z0-9_-]*[ >]")
COMPACT_PREFIX = "This session is being continued from a previous conversation"
# Teks yang disisipkan app ini sendiri ke pesan user (compose() / mention), ditulis dalam bahasa yang sedang aktif:
# pengenalnya menerima kedua bahasa.
EXTRA_CONTEXT_HEADS = ("\n\nAdditional context from the user:\n", "\n\nKonteks tambahan dari user:\n")
MENTION_HEADS = ("\n\nFiles/folders the user mentioned with @", "\n\nFile/folder yang disebut user dengan @")


def internal_user_text(text: str) -> bool:
    t = text.lstrip()
    return t.startswith(INTERNAL_PREFIXES) or bool(INTERNAL_TAG_RE.match(t))


def visible_user_text(text: str) -> str:
    """Pesan user seperti yang diketiknya: tanpa isi file @mention dan konteks tambahan yang disisipkan compose()
    (daftar lampiran tetap ada; GUI menampilkannya sebagai gambar/label)."""
    for head in EXTRA_CONTEXT_HEADS:
        text = text.split(head, 1)[0]
    i = min((k for k in (text.find(h) for h in MENTION_HEADS) if k >= 0), default=-1)
    if i >= 0:
        j = min((k for k in (text.find("\n\n" + h, i) for h in ATT_HEADS) if k >= 0), default=-1)
        text = text[:i] + (text[j:] if j >= 0 else "")
    return text.strip()


def conversation_markdown(ui: UI, session_id: str) -> str:
    """Percakapan (dari file sesi Claude Code) sebagai Markdown: pesan user, jawaban Claude, dan tool yang dipakai."""
    msgs = get_session_messages(session_id, directory=str(ui.repo)) if get_session_messages else []
    title = next((session_title(x) for x in session_infos(ui.repo) if x.session_id == session_id), "") or ui.repo.name
    out = [f"# {title}", "",
           T(f"*Exported from claude-code-mini · {datetime.now():%Y-%m-%d %H:%M} · folder `{ui.repo}` · "
             f"model {ui.args.model} · session `{session_id}`*",
             f"*Diekspor dari claude-code-mini · {datetime.now():%Y-%m-%d %H:%M} · folder `{ui.repo}` · "
             f"model {ui.args.model} · session `{session_id}`*"), ""]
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
                    out += [T("## 🗜 Summary of the earlier conversation", "## 🗜 Ringkasan percakapan sebelumnya"), "",
                            T("*This conversation was compacted; messages before this point weren't kept in full, "
                              "only the summary below.*",
                              "*Percakapan ini pernah dipadatkan (compact); pesan-pesan sebelum titik ini tidak tersimpan "
                              "utuh, yang ada hanya ringkasan berikut.*"), "", text, ""]
                    last = ""
                    continue
                if m.type == "user":
                    text = visible_user_text(text)
                who = T("## 🧑 You", "## 🧑 Kamu") if m.type == "user" else "## ✻ Claude"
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
                    out += ([f"  - {q} → **{ans}**" for q, ans in pairs] if pairs
                            else [T(f"  - Answer: {oneline(val)}", f"  - Jawaban: {oneline(val)}")])
                    out.append("")
                elif b.get("is_error"):
                    val = b.get("content")
                    val = " ".join(x.get("text", "") for x in val if isinstance(x, dict)) if isinstance(val, list) else str(val or "")
                    out += [f"  - ✗ {clip(oneline(val), 300)}", ""]
    return "\n".join(out).rstrip() + "\n"


def export_conversation(ui: UI, arg: str) -> Path | None:
    """/export [file]: tulis percakapan ini ke file Markdown (bawaan: di folder proyek)."""
    if not ui.session_id:
        console.print(T("[yellow]No conversation to export yet.[/]", "[yellow]Belum ada percakapan untuk diekspor.[/]"))
        return None
    default = T(f"conversation-{datetime.now():%Y%m%d-%H%M%S}.md", f"percakapan-{datetime.now():%Y%m%d-%H%M%S}.md")
    name = arg.strip().strip('"').strip("'")
    try:
        text = conversation_markdown(ui, ui.session_id)
        if "\n## " not in text:  # hanya kepala file: belum ada pesan yang bisa diekspor
            console.print(T("[yellow]No messages in this conversation to export yet.[/]",
                            "[yellow]Belum ada pesan di percakapan ini untuk diekspor.[/]"))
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
        console.print(T(f"[red]✗ Export failed: {rich_escape(str(e) or type(e).__name__)}[/]",
                        f"[red]✗ Gagal mengekspor: {rich_escape(str(e) or type(e).__name__)}[/]"))
        return None
    shown = os.path.relpath(path, ui.repo) if path.is_relative_to(ui.repo) else str(path)
    console.print(T(f"[green]✓ Conversation saved to {rich_escape(shown)}[/] [dim]({len(text.splitlines())} lines)[/]",
                    f"[green]✓ Percakapan disimpan ke {rich_escape(shown)}[/] [dim]({len(text.splitlines())} baris)[/]"))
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
    console.print(T("[dim]─── earlier conversation ───[/]", "[dim]─── percakapan sebelumnya ───[/]"))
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
        err = ClaudeSDKError(T("Claude Code engine stopped (connection closed)",
                               "mesin Claude Code berhenti (koneksi tertutup)"))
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
            await ui.say(T(f"[dim]📝 Per-turn change summaries are off for this session: reading the folder through git "
                           f"took >{SNAPSHOT_SLOW:.0f}s (check .gitignore). /diff still works.[/]",
                           f"[dim]📝 Ringkasan perubahan per giliran dimatikan untuk sesi ini: membaca isi folder lewat git "
                           f"butuh >{SNAPSHOT_SLOW:.0f} detik (cek .gitignore). /diff tetap bisa dipakai.[/]"))

    ui.begin_turn(label)
    ui.quiet_turn, ui.turn_prompt, ui.tui_turn = quiet, prompt, tui
    if not quiet:
        ui.turn_seq += 1
    if quiet:
        ui.verb = T("Checking goal status", "Mengecek status goal")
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


async def ask_limit_mode(ui: UI, when: str) -> str:
    """Kena limit dan mode "tanya": lanjut otomatis saat reset, selalu otomatis (diingat), atau manual."""
    opts = [("otomatis", T(f"Continue automatically when the limit resets ({when})",
                           f"Lanjut otomatis saat limit reset ({when})")),
            ("selalu", T("Always continue automatically after a limit (don't ask again)",
                         "Selalu lanjut otomatis kalau kena limit (jangan tanya lagi)")),
            ("manual", T("I'll continue myself later (notify me at reset)",
                         "Saya lanjutkan sendiri nanti (diberi tahu saat reset)"))]
    if getattr(ui, "gui", False):
        value, _ = await ui.ask_web("choice", T("API limit reached. How should we continue?",
                                                "Kena limit API. Lanjutkan bagaimana?"),
                                    T(f"Limit resets {when}.", f"Limit reset {when}."), opts)
    else:
        def pick() -> str:
            console.print(T("[yellow]How should we continue?[/]", "[yellow]Lanjutkan bagaimana?[/]"))
            raw = choose_menu([f"[bold]{i + 1}[/] {label}" for i, (_, label) in enumerate(opts)],
                              T("[yellow]Choose[/] [dim]\\[1/2/3, Enter=1][/] › ",
                                "[yellow]Pilih[/] [dim]\\[1/2/3, Enter=1][/] › ")).strip().lower()
            if raw == CANCEL:
                return "manual"
            if raw in ("", "1"):
                return "otomatis"
            return {"2": "selalu", "3": "manual"}.get(raw, LIMIT_ALIASES.get(raw, "manual"))
        value = await ui.prompt.above(pick)
    if value == "selalu":
        ui.limit_mode = "otomatis"
        save_pref("on_limit", "otomatis")
        await ui.say(T("[dim]Saved: after a limit, Claude continues automatically at reset (change: /limit ask / manual).[/]",
                       "[dim]Tersimpan: kalau kena limit, Claude lanjut otomatis saat reset (ubah: /limit tanya / manual).[/]"))
        return "otomatis"
    return value if value in ("otomatis", "manual") else "manual"


async def limit_flow(ui: UI, reset_at: float, kind: str) -> None:
    """Giliran berhenti karena limit: tunggu sampai limit reset, lalu lanjut otomatis (kirim "lanjutkan") atau beri
    tahu user. Batal sendiri kalau user sudah mengirim pesan lain sebelum reset."""
    me = asyncio.current_task()
    try:
        for _ in range(100):  # tunggu giliran benar-benar selesai (ringkasan "✗ Berhenti" tercetak dulu)
            if not ui.busy():
                break
            await asyncio.sleep(0.1)
        seq = ui.turn_seq
        ui.limit_at, ui.limit_kind, ui.limit_auto = reset_at, kind, False
        when = fmt_clock(reset_at)
        await ui.say(T(f"[yellow]⏸ Hit the {kind}[/] [dim]· resets {when} (in {fmt_dur(reset_at - time.time())})[/]",
                       f"[yellow]⏸ Kena {kind}[/] [dim]· reset {when} ({fmt_dur(reset_at - time.time())} lagi)[/]"))
        mode = ui.limit_mode
        if mode == "otomatis" and ui.limit_streak >= LIMIT_MAX_AUTO:
            await ui.say(T(f"[yellow]⚠ Continued automatically {ui.limit_streak}x and still hit the limit; continuing manually this time.[/]",
                           f"[yellow]⚠ Sudah {ui.limit_streak}x lanjut otomatis dan tetap kena limit; kali ini dilanjutkan manual.[/]"))
            mode = "manual"
        if mode == "tanya":
            mode = await ask_limit_mode(ui, when)
            if ui.turn_seq != seq:
                return
        ui.limit_auto = mode == "otomatis"
        if ui.limit_auto:
            await ui.say(T(f"[cyan]▶ Claude will continue automatically when the limit resets ({when})[/] [dim]· "
                           "/limit manual = don't · /limit now = try now · or send any message[/]",
                           f"[cyan]▶ Claude lanjut otomatis saat limit reset ({when})[/] [dim]· /limit manual = jangan · "
                           "/limit sekarang = coba sekarang · atau kirim pesan apa saja[/]"))
        else:
            await ui.say(T(f"[dim]You'll be notified when the limit resets ({when}); send any message (e.g. 'continue') to "
                           "resume · /limit auto = continue on its own at reset[/]",
                           f"[dim]Kamu diberi tahu saat limit reset ({when}); ketik 'lanjutkan' untuk melanjutkan · "
                           "/limit otomatis = lanjut sendiri saat reset[/]"))
        while time.time() < reset_at + LIMIT_MARGIN:
            if ui.turn_seq != seq:
                return  # user sudah melanjutkan / mengirim pesan lain
            await asyncio.sleep(min(1.0, max(0.05, reset_at + LIMIT_MARGIN - time.time())))
        if ui.turn_seq != seq:
            return
        if ui.limit_auto:
            ui.limit_streak += 1
            await ui.say(T("[cyan]▶ Limit has reset — Claude is continuing[/]",
                           "[cyan]▶ Limit sudah reset — Claude melanjutkan[/]"))
            ui.notify_done(T("Limit reset — Claude is continuing", "Limit reset — Claude melanjutkan"))
            ui.prompt.queue.append(LIMIT_CONTINUE)
            ui.prompt.drain()
        else:
            await ui.say(T("[green]✓ Limit has reset[/] [dim]· send any message (e.g. 'continue') to resume[/]",
                           "[green]✓ Limit sudah reset[/] [dim]· ketik 'lanjutkan' untuk melanjutkan[/]"))
            ui.notify_done(T("Limit has reset", "Limit sudah reset"))
    finally:
        if ui.limit_task is me:
            ui.limit_task, ui.limit_at, ui.limit_kind, ui.limit_auto = None, 0.0, "", False


async def print_limit_retry(client: ClaudeSDKClient, ui: UI) -> None:
    """-p: giliran berhenti karena limit. Mode otomatis -> tunggu reset lalu kirim "lanjutkan" (maks LIMIT_MAX_AUTO x);
    selain itu tampilkan jam reset dan cara melanjutkan."""
    tries = 0
    while ui.limit_hit is not None:
        reset_at, kind = ui.limit_hit
        if ui.limit_mode != "otomatis" or tries >= LIMIT_MAX_AUTO:
            console.print(T(f"[yellow]⏸ Hit the {kind}[/] [dim]· resets {fmt_clock(reset_at)}[/]",
                            f"[yellow]⏸ Kena {kind}[/] [dim]· reset {fmt_clock(reset_at)}[/]"))
            if ui.session_id:
                console.print(T("[dim]Continue after the reset with:[/]", "[dim]Lanjutkan setelah reset dengan:[/]"))
                console.print(f"  {self_command()} {quote_arg(str(ui.repo))} --resume {ui.session_id} -p {LIMIT_CONTINUE}",
                              soft_wrap=True)
            if ui.limit_mode != "otomatis":
                console.print(T("[dim](or use --on-limit auto to wait and continue on its own)[/]",
                                "[dim](atau pakai --on-limit otomatis supaya menunggu dan lanjut sendiri)[/]"))
            return
        tries += 1
        wait = max(0.0, reset_at - time.time()) + LIMIT_MARGIN
        console.print(T(f"[yellow]⏸ Hit the {kind}[/] [dim]· waiting for the reset at {fmt_clock(reset_at)} ({fmt_dur(wait)}), "
                        f"then continuing automatically ({tries}/{LIMIT_MAX_AUTO})[/]",
                        f"[yellow]⏸ Kena {kind}[/] [dim]· menunggu reset {fmt_clock(reset_at)} ({fmt_dur(wait)}), lalu "
                        f"lanjut otomatis ({tries}/{LIMIT_MAX_AUTO})[/]"), soft_wrap=True)
        await asyncio.sleep(wait)
        await run_turn(client, ui, LIMIT_CONTINUE, LIMIT_CONTINUE)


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
            await ui.say(T("[dim]Couldn't check the goal status yet: Claude Code is running an automatic turn · "
                           "type /goal later to check.[/]",
                           "[dim]Status goal belum bisa dicek: Claude Code sedang menjalankan giliran otomatis · "
                           "ketik /goal nanti untuk mengecek.[/]"))
        else:
            await ui.say(T("[yellow]⚠ Couldn't check the goal status (Claude Code didn't respond) · type /goal to "
                           "try again.[/]",
                           "[yellow]⚠ Status goal tidak bisa dicek (Claude Code tidak menjawab) · ketik /goal untuk "
                           "mencoba lagi.[/]"))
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
        g.paused, g.pause_cause = True, T("stopped by user", "dihentikan user")  # Esc / Ctrl+C: goal tetap aktif di Claude Code
        await ui.say(T("[yellow]⏸ Goal paused · stopped by user · send a message to continue, /goal clear to "
                       "cancel[/]",
                       "[yellow]⏸ Goal dijeda · dihentikan user · kirim pesan untuk melanjutkan, /goal clear untuk "
                       "membatalkan[/]"))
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
        console.print(T("[yellow]⏹ Stopped waiting for background tasks.[/]",
                        "[yellow]⏹ Berhenti menunggu tugas background.[/]"))
    elif getattr(ui, "bg_timed_out", False):
        console.print(T(f"[yellow]⏹ {len(ui.running_bg())} background task(s) still running after "
                        f"{fmt_dur(limit)}: stopped waiting.[/] [dim](set the limit with CCMINI_BG_TIMEOUT, "
                        "in seconds; 0 = no limit)[/]",
                        f"[yellow]⏹ {len(ui.running_bg())} tugas background masih berjalan setelah "
                        f"{fmt_dur(limit)}: berhenti menunggu.[/] [dim](batasnya bisa diatur dengan CCMINI_BG_TIMEOUT, "
                        "dalam detik; 0 = tanpa batas)[/]"))


def confirm_drop_tasks(ui: UI, action: str) -> bool:
    """Giliran yang sedang jalan / tugas background ikut mati kalau proses Claude ditutup (/exit, /clear, /resume)
    -> tanya dulu. GUI: browser sudah menanyakannya sebelum mengirim perintah."""
    if getattr(ui, "gui", False):
        return True
    n = len(ui.running_bg())
    if ui.busy() or ui.auto_running():
        lead = T("Claude is still working" + (f" and {n} background task(s) are running" if n else ""),
                 "Claude masih bekerja" + (f" dan {n} tugas background berjalan" if n else ""))
    elif n:
        lead = T(f"{n} background task(s) still running", f"Masih ada {n} tugas background berjalan")
    else:
        return True
    if not is_terminal(sys.stdin):  # stdin sudah habis (pipe): tidak ada yang bisa menjawab -> lanjut, jangan berputar
        return True
    ans = ask(T(f"[yellow]{lead}; {action} will stop them. Continue?[/] [dim]\\[y/N][/] › ",
                f"[yellow]{lead}; {action} akan menghentikannya. Lanjut?[/] [dim]\\[y/N][/] › "))
    return ans in ("y", "ya", "yes")


def show_tasks(ui: UI, arg: str) -> None:
    """/tasks: daftar tugas background & agent, /tasks N: detail, /tasks log: on/off log di layar."""
    if arg.split()[:1] == ["log"]:
        word = arg.split()[1].lower() if len(arg.split()) > 1 else ""
        ui.bg_log = {"on": True, "nyala": True, "off": False, "mati": False}.get(word, not ui.bg_log)
        console.print(T("[green]✓ On-screen background agent activity log: " + ("on" if ui.bg_log else "off")
                        + "[/] [dim](live progress below the prompt is still shown)[/]",
                        "[green]✓ Log aktivitas agent background di layar: " + ("nyala" if ui.bg_log else "mati")
                        + "[/] [dim](progres live di bawah prompt tetap tampil)[/]"))
        return
    tasks = list(ui.tasks.values())
    if not tasks:
        console.print(T("[dim]No agents or background tasks in this session yet. For example, ask Claude to "
                        "\"run the tests in the background\" or \"use a background agent to …\".[/]",
                        "[dim]Belum ada agent / tugas background di sesi ini. Contoh: minta Claude "
                        "\"jalankan test di background\" atau \"pakai agent background untuk …\".[/]"))
        return
    if arg.lstrip("#").isdigit():
        t = next((x for x in tasks if x.num == int(arg.lstrip("#"))), None)
        if t is None:
            console.print(T(f"[red]Task #{arg.lstrip('#')} doesn't exist.[/] Type /tasks for the list.",
                            f"[red]Tugas #{arg.lstrip('#')} tidak ada.[/] Ketik /tasks untuk daftarnya."))
            return
        show_task_detail(t)
        return
    width = max(console.width - 1, 40)
    running = sum(1 for t in tasks if t.status == "running")
    console.print(T(f"[bold]Agents & background tasks[/] [dim]({running} running, {len(tasks) - running} done)[/]",
                    f"[bold]Agent & tugas background[/] [dim]({running} berjalan, {len(tasks) - running} selesai)[/]"))
    for t in tasks:
        line = ui.task_line(t, width)
        if not t.background:
            line.append(" · foreground", style="dim")
            line.truncate(width, overflow="ellipsis")
        console.print(line)
    console.print(T("[dim]/tasks <no> details, log & output · /stop <no> stop · /tasks log on/off on-screen log[/]",
                    "[dim]/tasks <no> detail, log & output · /stop <no> hentikan · /tasks log on/off log di layar[/]"))


def show_task_detail(t: BgTask) -> None:
    icon, style, word = STATUS_VIEW.get(t.status, ("•", "dim", t.status))
    head = Text.assemble((f"#{t.num} ", "bold"), (f"{t.label} ", "cyan"),
                         (t.desc or T("(no description)", "(tanpa deskripsi)"), "bold"))
    if t.agent_type:
        head.append(f" ({t.agent_type})", style="dim")
    head.append(" · ")
    head.append(f"{icon} {word}", style=style)
    head.append(" · " + " · ".join(t.stats()) + (" · background" if t.background else " · foreground"), style="dim")
    console.print(head)
    if t.prompt:
        console.print(Padding(Text(T("Task: ", "Tugas: ") + clip(oneline(t.prompt), 500), style="dim"), (0, 0, 0, 2)))
    if t.last_tool:
        console.print(Padding(Text(T(f"Last tool: {t.last_tool}", f"Tool terakhir: {t.last_tool}"), style="dim"),
                              (0, 0, 0, 2)))
    if t.log:
        console.print(T("  [bold]Activity[/] [dim](newest at the bottom)[/]", "  [bold]Aktivitas[/] [dim](terbaru di bawah)[/]"))
        for ts, entry in list(t.log)[-20:]:
            console.print(Padding(Text(f"{time.strftime('%H:%M:%S', time.localtime(ts))}  {clip(entry, 220)}",
                                       style="dim"), (0, 0, 0, 4)))
    report = ""
    if t.kind == "agent":
        report = agent_report(t.output_file) if t.output_file and t.status != "running" else ""
        if report:
            console.print(T("  [bold]Agent report[/]", "  [bold]Laporan agent[/]"))
            console.print(Padding(Markdown(clip(report, 4000)), (0, 0, 0, 4)))
    elif t.output_file:
        out = tail_lines(t.output_file, 20)
        console.print(T("  [bold]Latest output[/]", "  [bold]Output terakhir[/]"))
        for line in out or [T("(no output yet)", "(belum ada output)")]:
            console.print(Padding(Text(clip(line, 220), style="dim"), (0, 0, 0, 4)))
        console.print(Padding(Text(T(f"full file: {t.output_file}", f"file lengkap: {t.output_file}"), style="dim"),
                              (0, 0, 0, 2)))
    if t.summary and t.summary != t.desc and not report:
        console.print(Padding(Text(T("Summary: ", "Ringkasan: ") + clip(oneline(t.summary), 400), style="dim"),
                              (0, 0, 0, 2)))
    if t.status == "running" and t.detached:
        console.print(T(f"[dim]  /stop {t.num} to stop it[/]", f"[dim]  /stop {t.num} untuk menghentikan[/]"))


def stop_targets(ui: UI, arg: str) -> list[BgTask]:
    """Tugas background mana yang dimaksud /stop (cetak daftar / kesalahan kalau belum jelas)."""
    running = ui.running_bg()
    if not running:
        console.print(T("[dim]No background tasks are running.[/]", "[dim]Tidak ada tugas background yang sedang berjalan.[/]"))
        return []
    num = arg.lstrip("#")
    if arg == "all":
        return running
    if num.isdigit():
        targets = [t for t in running if t.num == int(num)]
        if not targets:
            console.print(T(f"[red]Task #{num} isn't running.[/] Type /tasks for the list.",
                            f"[red]Tugas #{num} tidak sedang berjalan.[/] Ketik /tasks untuk daftarnya."))
        return targets
    if not arg and len(running) == 1:
        return running
    console.print(T("Running background tasks:", "Tugas background yang berjalan:"))
    for t in running:
        console.print(ui.task_line(t, max(console.width - 1, 40)))
    console.print(T("[dim]Type /stop <no> or /stop all[/]", "[dim]Ketik /stop <no> atau /stop all[/]"))
    return []


async def stop_bg(client: ClaudeSDKClient, ui: UI, targets: list[BgTask]) -> None:
    for t in targets:
        try:
            await client.stop_task(t.id)
        except Exception as e:
            ui.note(T(f"[red]✗ Couldn't stop #{t.num}: {e}[/]", f"[red]✗ Gagal menghentikan #{t.num}: {e}[/]"))


async def stop_tasks(client: ClaudeSDKClient, ui: UI, arg: str) -> None:
    targets = stop_targets(ui, arg)
    for t in targets:
        console.print(T(f"[yellow]⏹ Stopping #{t.num} {clip(oneline(t.desc), 60)}…[/]",
                        f"[yellow]⏹ Menghentikan #{t.num} {clip(oneline(t.desc), 60)}…[/]"))
    await stop_bg(client, ui, targets)


async def show_context(client: ClaudeSDKClient) -> None:
    try:
        u = await asyncio.wait_for(client.get_context_usage(), 15)
    except Exception as e:
        console.print(T(f"[red]Couldn't read context usage: {e}[/]", f"[red]Gagal membaca pemakaian konteks: {e}[/]"))
        return
    pct = float(u.get("percentage", 0))
    filled = int(round(pct / 100 * 30))
    bar = Text("█" * filled, style="red" if pct >= 80 else "yellow" if pct >= 50 else "green")
    bar.append("░" * (30 - filled), style="dim")
    console.print(Text.assemble((T("Context ", "Konteks "), "bold"), bar,
                                T(f"  {u.get('totalTokens', 0):,} / {u.get('maxTokens', 0):,} tokens ({pct:.0f}%)",
                                  f"  {u.get('totalTokens', 0):,} / {u.get('maxTokens', 0):,} token ({pct:.0f}%)")))
    total = max(u.get("maxTokens", 0), 1)
    for c in sorted(u.get("categories", []), key=lambda c: -c.get("tokens", 0)):
        if c.get("tokens"):
            console.print(f"  [dim]●[/] {c['name']:<28} {c['tokens']:>9,}  [dim]{c['tokens'] / total * 100:4.1f}%[/]")
    if u.get("isAutoCompactEnabled"):
        console.print(T("[dim]Auto-compact is on. Type /compact to summarize now.[/]",
                        "[dim]Auto-compact aktif. Ketik /compact untuk meringkas sekarang.[/]"))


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


def usage_stats(days: int = 30, now: float | None = None) -> dict[str, Any]:
    """Data dashboard biaya (GUI): biaya & giliran per hari (lokal), per model, dan per folder proyek."""
    now = now or time.time()
    start = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() - (days - 1) * 86400
    per_day: dict[str, list[float]] = {}
    for i in range(days):
        per_day[datetime.fromtimestamp(start + i * 86400 + 3600).strftime("%Y-%m-%d")] = [0.0, 0]
    models: dict[str, float] = {}
    repos: dict[str, float] = {}
    try:
        lines = COST_LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    for line in lines:
        try:
            row = json.loads(line)
            t, cost = float(row["t"]), float(row["cost"])
        except (ValueError, KeyError, TypeError):
            continue
        if t < start or t > now + 60:
            continue
        day = datetime.fromtimestamp(t).strftime("%Y-%m-%d")
        if day in per_day:
            per_day[day][0] += cost
            per_day[day][1] += 1
        m = str(row.get("model") or "?")
        models[m] = models.get(m, 0.0) + cost
        r = str(row.get("repo") or T("(unnamed)", "(tanpa nama)"))
        repos[r] = repos.get(r, 0.0) + cost
    h = cost_history(now)
    top = lambda d: [{"name": k, "cost": round(v, 4)} for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:8]]
    return {"days": [{"date": d, "cost": round(v[0], 4), "turns": v[1]} for d, v in per_day.items()],
            "models": top(models), "repos": top(repos), "today": round(h["today"], 4), "week": round(h["week"], 4),
            "month": round(h["month"], 4), "turns": h["turns"]}


def show_cost_history() -> None:
    h = cost_history()
    if not h["turns"]:
        return
    console.print(T(f"[dim]On this computer:[/] today [bold]${h['today']:.2f}[/] · 7 days [bold]${h['week']:.2f}[/] · "
                    f"30 days [bold]${h['month']:.2f}[/] [dim]({h['turns']} turns)[/]",
                    f"[dim]Di komputer ini:[/] hari ini [bold]${h['today']:.2f}[/] · 7 hari [bold]${h['week']:.2f}[/] · "
                    f"30 hari [bold]${h['month']:.2f}[/] [dim]({h['turns']} giliran)[/]"))
    top = sorted(h["models"].items(), key=lambda kv: -kv[1])[:4]
    if top:
        console.print(T("[dim]By model (30 days): ", "[dim]Per model (30 hari): ")
                      + " · ".join(f"{m.replace('claude-', '')} ${c:.2f}" for m, c in top) + "[/]")


# ---------- Git: perubahan per giliran, /diff, /commit, /pr, worktree, aksi proyek ----------
# Diadopsi dari alur T3 Code (github.com/pingdotgg/t3code): tiap giliran punya diff sendiri, perubahan bisa
# di-review lalu di-commit / dibuatkan PR dengan pesan yang ditulis Claude, sesi bisa jalan di worktree terpisah,
# dan script proyek (setup/dev/test) bisa dijalankan dari chat.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # hash pohon kosong git (repo tanpa commit)
DIFF_MAX_BYTES = 400_000  # teks diff yang diambil sekali jalan (terminal & GUI)
DIFF_SHOW_LINES = 400  # baris diff yang dicetak di terminal per /diff
SNAPSHOT_SLOW = 3.0  # detik: snapshot sebelum giliran selambat ini -> pelacakan per giliran dimatikan untuk sesi itu
@localized
def _diff_views_texts() -> None:
    global DIFF_VIEWS
    DIFF_VIEWS = {"turn": T("last turn", "giliran terakhir"), "uncommitted": T("uncommitted", "belum masuk commit"),
                  "branch": T("whole branch", "seluruh branch")}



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
        return T("This folder isn't a git repo (run `git init` first).",
                 "Folder ini bukan repo git (jalankan `git init` dulu).")
    if view == "turn":
        if not ui.last_turn:
            return (T("No turn has changed files in this session yet.", "Belum ada giliran yang mengubah file di sesi ini.")
                    + (T(" (tracking is off: CCMINI_NO_TURN_DIFF)", " (pelacakan dimatikan: CCMINI_NO_TURN_DIFF)")
                       if not turn_diff_enabled() else ""))
        a, b, label = ui.last_turn
        return a, b, T(f'last turn · "{clip(oneline(label), 50)}"', f'giliran terakhir · "{clip(oneline(label), 50)}"')
    now = git_snapshot(repo)
    if not now:
        return T("git can't read the folder contents (check `git status`).",
                 "Isi folder tidak bisa dibaca git (cek `git status`).")
    head = git_head(repo)
    if view == "branch":
        base = git_default_base(repo)
        mb = git_out(repo, "merge-base", "HEAD", base, timeout=10) if base and head else None
        if mb and mb.strip():
            return mb.strip(), now, T(f"whole branch vs {base}", f"seluruh branch vs {base}")
    return head or EMPTY_TREE, now, (T("uncommitted", "belum masuk commit")
                                     + (T(" (no commits yet)", " (belum ada commit)") if not head else ""))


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
        console.print(f"[yellow]{rich_escape(data.get('error') or T('Could not read the changes.', 'Tidak bisa membaca perubahan.'))}[/]")
        return
    files = data["files"]
    branch = f" · ⎇ {data['branch']}" if data.get("branch") else ""
    if not files:
        console.print(T(f"[dim]No changes ({rich_escape(data['label'])}){rich_escape(branch)}.[/]",
                        f"[dim]Tidak ada perubahan ({rich_escape(data['label'])}){rich_escape(branch)}.[/]"))
        return
    console.print(T(f"[bold]📝 Changes: {rich_escape(data['label'])}[/][dim]{rich_escape(branch)}[/] · "
                    f"{len(files)} {'file' if len(files) == 1 else 'files'} [green]+{data['add']}[/] [red]−{data['del']}[/]",
                    f"[bold]📝 Perubahan {rich_escape(data['label'])}[/][dim]{rich_escape(branch)}[/] · "
                    f"{len(files)} file [green]+{data['add']}[/] [red]−{data['del']}[/]"))
    for f in files:
        mark, color = STATUS_MARK.get(f["status"], (f["status"], "white"))
        nums = T("binary", "biner") if f.get("binary") else f"[green]+{f['add']}[/] [red]−{f['del']}[/]"
        console.print(f"  [{color}]{mark}[/] {rich_escape(f['path'])}  {nums}")
    if stat_only or not data.get("diff"):
        if not stat_only:
            console.print(T("[dim]  (binary changes only)[/]", "[dim]  (perubahan biner saja)[/]"))
        return
    lines = diff_lines(data["diff"])
    for line in lines[:DIFF_SHOW_LINES]:
        console.print(line, soft_wrap=True, highlight=False)
    if len(lines) > DIFF_SHOW_LINES or data.get("truncated"):
        console.print(T(f"[dim]… diff truncated ({len(lines)}+ lines) · narrow it with /diff <file>, "
                        "or view it in the GUI (Changes panel)[/]",
                        f"[dim]… diff dipotong ({len(lines)} baris+) · persempit dengan /diff <file>, "
                        "atau lihat di GUI (panel Perubahan)[/]"))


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
        console.print(T(f"[yellow]⚠ Claude couldn't write the text: {rich_escape(clip(oneline(str(e)), 200))}[/]",
                        f"[yellow]⚠ Claude tidak bisa menulis teksnya: {rich_escape(clip(oneline(str(e)), 200))}[/]"))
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
                                      [("yes", yes), ("no", T("Edit the text…", "Ubah teksnya…")),
                                       ("cancel", T("Cancel", "Batal"))], reason=edit_hint)
        if value == "yes":
            return text
        if value == "no" and why.strip():
            return why.strip()
        return None
    console.print(Panel(Text(text), title=title, title_align="left", border_style="cyan"))
    ans = choose_menu([f"[bold]1[/] {yes}", T("[bold]2[/] Edit the text", "[bold]2[/] Ubah teksnya"),
                       T("[bold]3[/] Cancel", "[bold]3[/] Batal")],
                      T(f"[bold]{yes}?[/] [dim]\\[1/2/3, Enter=1 · e = edit · n = cancel][/] › ",
                        f"[bold]{yes}?[/] [dim]\\[1/2/3, Enter=1 · e = ubah · n = batal][/] › ")).strip().lower()
    if ans in ("", "1", "y", "ya", "yes"):
        return text
    if ans in ("2", "e", "edit", "ubah"):
        new = ask(f"{edit_hint} › ", raw=True)
        return new.strip() if new not in (CANCEL, "") and new.strip() else None
    return None


async def commit_command(ui: UI, arg: str) -> bool:
    """/commit [pesan]: commit semua perubahan (git add -A). Tanpa pesan: Claude (Haiku) menuliskannya dari diff."""
    repo = ui.repo
    if ui.git_root() is None:
        console.print(T("[yellow]This folder isn't a git repo.[/]", "[yellow]Folder ini bukan repo git.[/]"))
        return False
    porcelain = await asyncio.to_thread(git_out, repo, "status", "--porcelain")
    if not (porcelain or "").strip():
        console.print(T("[dim]Nothing to commit.[/]", "[dim]Tidak ada perubahan yang bisa masuk commit.[/]"))
        return False
    data = await asyncio.to_thread(collect_changes, ui, "uncommitted", (), True)
    print_changes(data, stat_only=True)
    msg = arg.strip()
    if not msg:
        await ui.say(T("[dim]✻ Claude (Haiku) is writing the commit message…[/]",
                       "[dim]✻ Claude (Haiku) menulis pesan commit…[/]"))
        log = await asyncio.to_thread(git_out, repo, "log", "-12", "--format=%s") or T("(no commits yet)",
                                                                                         "(belum ada commit)")
        msg = await quick_text(ui, f"Recent commit subjects:\n{log}\n\nChanged files:\n"
                               + "\n".join(f"{f['status']} {f['path']} +{f['add']} -{f['del']}" for f in data.get("files", []))
                               + f"\n\nDiff:\n{clip(data.get('diff') or '', 60_000)}", COMMIT_SYSTEM) or ""
        if not msg:
            console.print(T("[dim]Write the message yourself: /commit <message>[/]",
                            "[dim]Tulis pesannya sendiri: /commit <pesan>[/]"))
            return False
        msg = await confirm_text(ui, T("Commit message", "Pesan commit"), msg, "Commit",
                                 T("New commit message", "Pesan commit baru")) or ""
        if not msg:
            console.print(T("[dim]Commit canceled.[/]", "[dim]Commit dibatalkan.[/]"))
            return False
    top = ui.git_root() or repo
    add = await asyncio.to_thread(git_run, top, "add", "-A")
    res = add if add.returncode else await asyncio.to_thread(git_run, top, "commit", "-F", "-", stdin=msg + "\n", timeout=120)
    ui.git_badge(force=True)
    if res.returncode:
        console.print(T(f"[red]✗ Commit failed:[/] {rich_escape(clip((res.stderr or res.stdout).strip(), 800))}",
                        f"[red]✗ Commit gagal:[/] {rich_escape(clip((res.stderr or res.stdout).strip(), 800))}"))
        return False
    sha = (await asyncio.to_thread(git_out, repo, "rev-parse", "--short", "HEAD") or "").strip()
    console.print(f"[green]✓ Commit {sha}[/] {rich_escape(clip(msg.splitlines()[0], 90))}")
    ui.pending_context.append(T(f"(Note: the user committed all changes as {sha}: {clip(msg.splitlines()[0], 120)})",
                                f"(Catatan: user meng-commit semua perubahan sebagai {sha}: {clip(msg.splitlines()[0], 120)})"))
    return True


def slugify(text: str, limit: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:limit].rstrip("-") or time.strftime("%Y%m%d-%H%M")


async def pr_command(ui: UI, arg: str) -> None:
    """/pr: (commit dulu kalau ada perubahan) -> branch baru kalau masih di branch utama -> push -> gh pr create.
    Semua langkah keluar (push, membuat PR) ditanyakan dulu."""
    repo = ui.repo
    if ui.git_root() is None:
        console.print(T("[yellow]This folder isn't a git repo.[/]", "[yellow]Folder ini bukan repo git.[/]"))
        return
    if not shutil.which("gh"):
        console.print(T("[yellow]Requires the GitHub CLI (gh), logged in:[/] https://cli.github.com then `gh auth login`",
                        "[yellow]Butuh GitHub CLI (gh) yang sudah login:[/] https://cli.github.com lalu `gh auth login`"))
        return
    if not (await asyncio.to_thread(git_out, repo, "remote") or "").strip():
        console.print(T("[yellow]This repo has no remote yet. Create one first, e.g.:[/] gh repo create --source . --private --push",
                        "[yellow]Repo ini belum punya remote. Buat dulu, mis.:[/] gh repo create --source . --private --push"))
        return
    if (await asyncio.to_thread(git_out, repo, "status", "--porcelain") or "").strip():
        console.print(T("[cyan]There are uncommitted changes; committing first.[/]",
                        "[cyan]Ada perubahan yang belum masuk commit; commit dulu.[/]"))
        if not await commit_command(ui, ""):
            return
    base = await asyncio.to_thread(git_default_base, repo)
    if not base:
        console.print(T("[yellow]Base branch (main/master) not found.[/]", "[yellow]Branch dasar (main/master) tidak ditemukan.[/]"))
        return
    base_name = base.split("/", 1)[1] if base.startswith("origin/") else base
    info = await asyncio.to_thread(git_status_info, repo)
    branch = info.get("branch", "")
    if branch and branch != base_name and not branch.startswith("HEAD "):
        open_pr = await asyncio.to_thread(gh_open_pr, repo, branch)
        if open_pr:  # PR untuk branch ini sudah ada: cukup push commit barunya ke sana
            if not await ask_yes_no(ui, T(f"Branch {branch} already has an open pull request ({open_pr}). Push the new commits to it?",
                                          f"Branch {branch} sudah punya pull request terbuka ({open_pr}). Push commit baru ke sana?"),
                                    T("Yes, push", "Ya, push")):
                console.print(T("[dim]Push canceled.[/]", "[dim]Tidak jadi push.[/]"))
                return
            r = await asyncio.to_thread(git_run, repo, "push", "-u", "origin", branch, timeout=300)
            ui.git_badge(force=True)
            if r.returncode:
                console.print(T(f"[red]✗ Push failed:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 800))}",
                                f"[red]✗ Push gagal:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 800))}"))
                return
            console.print(T(f"[green]✓ New commits pushed to the existing pull request:[/] {rich_escape(open_pr)}",
                            f"[green]✓ Commit baru di-push ke pull request yang sudah ada:[/] {rich_escape(open_pr)}"))
            ui.pending_context.append(T(f"(Note: the user pushed new commits to pull request {open_pr}.)",
                                        f"(Catatan: user mem-push commit baru ke pull request {open_pr}.)"))
            return
    log = await asyncio.to_thread(git_out, repo, "log", "--format=%s%n%b", f"{base}..HEAD") or ""
    if not log.strip():
        console.print(T(f"[dim]No new commits compared to {base}; nothing to open a PR for.[/]",
                        f"[dim]Tidak ada commit baru dibanding {base}; tidak ada yang bisa dijadikan PR.[/]"))
        return
    stat = await asyncio.to_thread(git_out, repo, "diff", "--stat", f"{base}...HEAD") or ""
    diff = await asyncio.to_thread(git_out, repo, "diff", "--no-color", f"{base}...HEAD") or ""
    await ui.say(T("[dim]✻ Claude (Haiku) is writing the PR title & description…[/]",
                   "[dim]✻ Claude (Haiku) menulis judul & deskripsi PR…[/]"))
    text = (await quick_text(ui, f"{('Extra instructions from the user: ' + arg) if arg else ''}\nCommits:\n{clip(log, 8000)}"
                             f"\n\nDiff stat:\n{clip(stat, 4000)}\n\nDiff:\n{clip(diff, 50_000)}", PR_SYSTEM)) or ""
    if not text:
        text = log.strip().splitlines()[0] + "\n\n" + log.strip()
    text = await confirm_text(ui, T(f"Pull request to {base_name}", f"Pull request ke {base_name}"), text,
                              T("Push & create PR", "Push & buat PR"),
                              T("PR title (first line) and description", "Judul (baris pertama) dan deskripsi PR")) or ""
    if not text:
        console.print(T("[dim]PR canceled.[/]", "[dim]PR dibatalkan.[/]"))
        return
    title, _, body = text.partition("\n")
    title, body = title.strip().lstrip("# ").strip(), body.strip()
    if branch in (base_name, "") or branch.startswith("HEAD "):
        new = f"ccm/{slugify(title)}"
        r = await asyncio.to_thread(git_run, repo, "switch", "-c", new)
        if r.returncode:
            console.print(T(f"[red]✗ Couldn't create branch {new}:[/] {rich_escape(clip(r.stderr.strip(), 400))}",
                            f"[red]✗ Gagal membuat branch {new}:[/] {rich_escape(clip(r.stderr.strip(), 400))}"))
            return
        console.print(T(f"[green]✓ New branch {new}[/]", f"[green]✓ Branch baru {new}[/]"))
        branch = new
        # Commit-nya sudah pindah ke branch baru: kembalikan main lokal ke origin/main supaya tidak "maju sendiri"
        # (pull berikutnya bersih). Hanya kalau origin/main memang leluhurnya: tidak ada commit yang hilang.
        if base.startswith("origin/") and git_out(repo, "merge-base", "--is-ancestor", base, new, timeout=10) is not None:
            r = await asyncio.to_thread(git_run, repo, "branch", "-f", base_name, base)
            if not r.returncode:
                console.print(T(f"[dim]  Local {rich_escape(base_name)} reset to {rich_escape(base)} "
                                f"(its commits are now on {rich_escape(new)})[/]",
                                f"[dim]  {rich_escape(base_name)} lokal dikembalikan ke {rich_escape(base)} "
                                f"(commit-nya sekarang ada di {rich_escape(new)})[/]"))
    await ui.say(T(f"[dim]⇡ Pushing {rich_escape(branch)} to origin…[/]", f"[dim]⇡ Push {rich_escape(branch)} ke origin…[/]"))
    r = await asyncio.to_thread(git_run, repo, "push", "-u", "origin", branch, timeout=300)
    if r.returncode:
        console.print(T(f"[red]✗ Push failed:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 800))}",
                        f"[red]✗ Push gagal:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 800))}"))
        return
    r = await asyncio.to_thread(subprocess.run, ["gh", "pr", "create", "--base", base_name, "--head", branch,
                                                 "--title", title, "--body", body or title],
                                cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                stdin=subprocess.DEVNULL, timeout=120)
    ui.git_badge(force=True)
    if r.returncode:
        err = (r.stderr or r.stdout).strip()
        console.print(T(f"[red]✗ Couldn't create the PR:[/] {rich_escape(clip(err, 800))}",
                        f"[red]✗ PR gagal dibuat:[/] {rich_escape(clip(err, 800))}"))
        return
    url = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    console.print(T(f"[green]✓ Pull request created:[/] {rich_escape(url)}", f"[green]✓ Pull request dibuat:[/] {rich_escape(url)}"))
    ui.pending_context.append(T(f"(Note: the user created pull request {url} from branch {branch} into {base_name}.)",
                                f"(Catatan: user membuat pull request {url} dari branch {branch} ke {base_name}.)"))


def gh_open_pr(repo: Path, branch: str) -> str:
    """URL pull request terbuka untuk branch ini, atau "" (tidak ada / gh gagal)."""
    try:
        r = subprocess.run(["gh", "pr", "view", branch, "--json", "url,state", "-q", 'select(.state == "OPEN") | .url'],
                           cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


# --- pantau CI pull request: kalau gagal, Claude diminta memperbaiki (seperti "watch / babysit PR" di T3 Code) ---
PR_WATCH_POLL = 30  # detik antar cek status
PR_WATCH_MAX_FIXES = 3  # perbaikan otomatis maksimal per PR
PR_WATCH_MAX_MIN = 120  # berhenti memantau setelah sekian menit tanpa hasil akhir


def gh_json(repo: Path, *args: str, timeout: float = 60) -> Any:
    try:
        r = subprocess.run(["gh", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode not in (0, 8):  # 8 = gh pr checks: ada check yang masih jalan
        return None
    with contextlib.suppress(ValueError):
        return json.loads(r.stdout or "null")
    return None


def failed_logs(repo: Path, checks: list[dict[str, Any]], limit: int = 12_000) -> str:
    """Potongan log dari check yang gagal (gh run view --log-failed), untuk Claude."""
    out, seen = [], set()
    for c in checks:
        m = re.search(r"/actions/runs/(\d+)", str(c.get("link") or ""))
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        try:
            r = subprocess.run(["gh", "run", "view", m.group(1), "--log-failed"], cwd=repo, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=120)
        except (OSError, subprocess.SubprocessError):
            continue
        lines = [ln for ln in (r.stdout or "").splitlines() if ln.strip()]
        out.append(f"### {c.get('name')}\n" + "\n".join(lines[-120:]))
    text = "\n\n".join(out)
    return text[-limit:] if len(text) > limit else text


async def pr_watch_command(ui: UI, arg: str) -> None:
    """/pr watch [nomor|url] · /pr watch stop"""
    task = getattr(ui, "pr_watch_task", None)
    if arg in ("stop", "berhenti", "off"):
        if task is not None and not task.done():
            task.cancel()
            console.print(T("[dim]Stopped watching CI.[/]", "[dim]Pemantauan CI dihentikan.[/]"))
        else:
            console.print(T("[dim]No CI is being watched.[/]", "[dim]Tidak ada CI yang sedang dipantau.[/]"))
        return
    if not shutil.which("gh"):
        console.print(T("[yellow]Requires the GitHub CLI (gh), logged in.[/]", "[yellow]Butuh GitHub CLI (gh) yang sudah login.[/]"))
        return
    target = arg
    if not target:
        branch = (await asyncio.to_thread(git_status_info, ui.repo)).get("branch", "")
        target = await asyncio.to_thread(gh_open_pr, ui.repo, branch) if branch else ""
        if not target:
            console.print(T("[yellow]This branch has no open pull request yet.[/] Create one with /pr, or give its number: "
                            "/pr watch 12",
                            "[yellow]Branch ini belum punya pull request terbuka.[/] Buat dulu dengan /pr, atau sebutkan nomornya: "
                            "/pr watch 12"))
            return
    if task is not None and not task.done():
        task.cancel()
    ui.pr_watch_task = asyncio.ensure_future(pr_watch_loop(ui, target))  # type: ignore[attr-defined]
    console.print(T(f"[cyan]👀 Watching CI for {rich_escape(target)}[/] [dim](checks every {PR_WATCH_POLL}s; if it fails, Claude is "
                    f"asked to fix it, up to {PR_WATCH_MAX_FIXES}x · /pr watch stop to stop)[/]",
                    f"[cyan]👀 Memantau CI {rich_escape(target)}[/] [dim](cek tiap {PR_WATCH_POLL} detik; kalau gagal, Claude diminta "
                    f"memperbaikinya, maksimal {PR_WATCH_MAX_FIXES}x · /pr watch stop untuk berhenti)[/]"))


async def pr_watch_loop(ui: UI, target: str) -> None:
    repo, fixes, handled, start = ui.repo, 0, set(), time.monotonic()
    ui.ci_status = T("waiting", "menunggu")  # type: ignore[attr-defined]
    try:
        while time.monotonic() - start < PR_WATCH_MAX_MIN * 60:
            pr = await asyncio.to_thread(gh_json, repo, "pr", "view", target, "--json", "number,url,state,headRefOid")
            if not pr:
                await asyncio.sleep(PR_WATCH_POLL)
                continue
            num, sha = pr.get("number"), str(pr.get("headRefOid") or "")
            if pr.get("state") != "OPEN":
                await ui.say(T(f"[dim]👀 PR #{num} is {str(pr.get('state', '')).lower()}; stopped watching CI.[/]",
                               f"[dim]👀 PR #{num} sudah {str(pr.get('state', '')).lower()}; pemantauan CI selesai.[/]"))
                return
            checks = await asyncio.to_thread(gh_json, repo, "pr", "checks", target, "--json", "name,bucket,link") or []
            buckets = {c.get("bucket") for c in checks}
            if not checks or "pending" in buckets:
                ui.ci_status = T(f"#{num} running", f"#{num} jalan")  # type: ignore[attr-defined]
                await asyncio.sleep(PR_WATCH_POLL)
                continue
            failed = [c for c in checks if c.get("bucket") in ("fail", "cancel")]
            if not failed:
                ui.ci_status = T(f"#{num} green", f"#{num} hijau")  # type: ignore[attr-defined]
                await ui.say(T(f"[green]✓ CI for PR #{num} is all green[/] [dim]({len(checks)} checks) · {rich_escape(str(pr.get('url', '')))}[/]",
                               f"[green]✓ CI PR #{num} hijau semua[/] [dim]({len(checks)} check) · {rich_escape(str(pr.get('url', '')))}[/]"))
                ui.notify_done(T(f"CI for PR #{num} is green", f"CI PR #{num} hijau"))
                return
            ui.ci_status = T(f"#{num} failed", f"#{num} gagal")  # type: ignore[attr-defined]
            if sha in handled:  # Claude sedang memperbaiki commit ini; tunggu commit baru
                await asyncio.sleep(PR_WATCH_POLL)
                continue
            if fixes >= PR_WATCH_MAX_FIXES:
                await ui.say(T(f"[yellow]⚠ CI for PR #{num} still fails after {fixes} automatic fixes; stopped watching. "
                               "See the details: gh pr checks[/]",
                               f"[yellow]⚠ CI PR #{num} masih gagal setelah {fixes} perbaikan otomatis; pemantauan berhenti. "
                               "Lihat detailnya: gh pr checks[/]"))
                ui.notify_done(T(f"CI for PR #{num} still failing", f"CI PR #{num} masih gagal"))
                return
            handled.add(sha)
            fixes += 1
            names = ", ".join(str(c.get("name")) for c in failed)
            logs = await asyncio.to_thread(failed_logs, repo, failed)
            await ui.say(T(f"[red]✗ CI for PR #{num} failed:[/] {rich_escape(names)} [dim]· asking Claude to fix it "
                           f"({fixes}/{PR_WATCH_MAX_FIXES})[/]",
                           f"[red]✗ CI PR #{num} gagal:[/] {rich_escape(names)} [dim]· Claude diminta memperbaikinya "
                           f"({fixes}/{PR_WATCH_MAX_FIXES})[/]"))
            ui.prompt.queue.append(T(
                f"CI on pull request #{num} ({pr.get('url')}) failed on commit {sha[:8]}: {names}.\n"
                "Find the cause from the log below, fix it, run the relevant tests locally, then commit and push to "
                "the same branch (git push). Don't open a new PR.\n\n```\n" + (logs or "(couldn't fetch the log)") + "\n```",
                f"CI di pull request #{num} ({pr.get('url')}) gagal di commit {sha[:8]}: {names}.\n"
                "Cari penyebabnya dari log di bawah, perbaiki, jalankan tes yang relevan di lokal, lalu commit dan push ke "
                "branch yang sama (git push). Jangan membuat PR baru.\n\n```\n" + (logs or "(log tidak bisa diambil)") + "\n```"))
            ui.prompt.drain()
            await asyncio.sleep(PR_WATCH_POLL)
        await ui.say(T(f"[yellow]⚠ Stopped watching CI: no final result within {PR_WATCH_MAX_MIN} minutes.[/]",
                       "[yellow]⚠ Pemantauan CI berhenti: tidak ada hasil akhir dalam "
                       f"{PR_WATCH_MAX_MIN} menit.[/]"))
    except asyncio.CancelledError:
        raise
    except Exception as e:
        await ui.say(T(f"[yellow]⚠ Stopped watching CI due to an error: {rich_escape(clip(str(e), 200))}[/]",
                       f"[yellow]⚠ Pemantauan CI berhenti karena error: {rich_escape(clip(str(e), 200))}[/]"))
    finally:
        ui.ci_status = ""  # type: ignore[attr-defined]


# --- /paralel: tugas lain jalan bersamaan sebagai proses claude-code-mini -p di latar (TUI maupun GUI) ---
PARALLEL_DIR = DATA_DIR / "paralel"


@dataclass
class ParallelRun:
    num: int
    task: str
    proc: Any
    log: Path
    sid_file: Path
    repo: Path
    started: float
    worktree: str = ""

    def session(self) -> str:
        with contextlib.suppress(OSError):
            return self.sid_file.read_text(encoding="utf-8").strip()
        return ""


PARALLEL_RUNS: list[ParallelRun] = []


def stop_parallel_runs() -> None:
    for r in PARALLEL_RUNS:
        if r.proc.poll() is None:
            kill_tree(r.proc)


async def parallel_command(ui: UI, arg: str) -> None:
    """/paralel <tugas> · /paralel --worktree <tugas> · /paralel · /paralel <n> · /paralel stop <n>"""
    words = arg.split()
    if not words:  # daftar
        if not PARALLEL_RUNS:
            console.print(T("[dim]No parallel tasks yet. Start one with:[/] /paralel <task> [dim](or /paralel --worktree <task> "
                            "so the files don't clash)[/]",
                            "[dim]Belum ada tugas paralel. Mulai dengan:[/] /paralel <tugas> [dim](atau /paralel --worktree <tugas> "
                            "supaya file-nya tidak bentrok)[/]"))
            return
        console.print(T("[bold]Parallel tasks:[/]", "[bold]Tugas paralel:[/]"))
        for r in PARALLEL_RUNS:
            code = r.proc.poll()
            state = (T("[cyan]running[/] ", "[cyan]jalan[/] ") + fmt_dur(time.monotonic() - r.started)) if code is None else \
                (T("[green]done[/]", "[green]selesai[/]") if code == 0
                 else T(f"[red]stopped (exit {code})[/]", f"[red]berhenti (exit {code})[/]"))
            wt = f" [dim]· worktree {rich_escape(r.worktree)}[/]" if r.worktree else ""
            console.print(f"  [bold]#{r.num}[/] {state}  {rich_escape(clip(oneline(r.task), 70))}{wt}")
        console.print(T("[dim]Results: /paralel <number> · stop: /paralel stop <number>[/]",
                        "[dim]Hasil: /paralel <nomor> · hentikan: /paralel stop <nomor>[/]"))
        return
    if words[0] in ("stop", "hentikan") and len(words) > 1 and words[1].lstrip("#").isdigit():
        r = next((x for x in PARALLEL_RUNS if x.num == int(words[1].lstrip("#"))), None)
        if r is None or r.proc.poll() is not None:
            console.print(T("[dim]That task isn't running.[/]", "[dim]Tugas itu tidak sedang berjalan.[/]"))
            return
        kill_tree(r.proc)
        console.print(T(f"[yellow]⏹ Parallel task #{r.num} stopped.[/]", f"[yellow]⏹ Tugas paralel #{r.num} dihentikan.[/]"))
        return
    if len(words) == 1 and words[0].lstrip("#").isdigit():  # hasil
        r = next((x for x in PARALLEL_RUNS if x.num == int(words[0].lstrip("#"))), None)
        if r is None:
            console.print(T("[yellow]No parallel task with that number.[/] See the list: /paralel",
                            "[yellow]Tidak ada tugas paralel dengan nomor itu.[/] Lihat daftarnya: /paralel"))
            return
        code = r.proc.poll()
        console.print(T(f"[bold]Parallel task #{r.num}[/] · {rich_escape(clip(oneline(r.task), 80))} · ",
                        f"[bold]Tugas paralel #{r.num}[/] · {rich_escape(clip(oneline(r.task), 80))} · ")
                      + (T("still running", "masih jalan") if code is None else f"exit {code}"))
        lines = r.log.read_text(encoding="utf-8", errors="replace").splitlines() if r.log.exists() else []
        for ln in lines[-40:]:
            console.print(Text.from_ansi(ln), soft_wrap=True)
        sid = r.session()
        if sid:
            console.print(T(f"[dim]Continue that conversation interactively:[/] {self_command()} {quote_arg(str(r.repo))} --resume {sid}",
                            f"[dim]Lanjutkan percakapan itu secara interaktif:[/] {self_command()} {quote_arg(str(r.repo))} --resume {sid}"),
                          soft_wrap=True)
        console.print(T(f"[dim]Full log: {rich_escape(str(r.log))}[/]", f"[dim]Log lengkap: {rich_escape(str(r.log))}[/]"),
                      soft_wrap=True)
        return
    worktree = words[0] in ("--worktree", "-w")
    task = arg.split(None, 1)[1].strip() if worktree and len(words) > 1 else ("" if worktree else arg.strip())
    if not task:
        console.print(T("[yellow]Describe the task, e.g.[/] /paralel write tests for the divide function",
                        "[yellow]Tulis tugasnya, mis.[/] /paralel tulis test untuk fungsi bagi"))
        return
    repo, wt_name = ui.repo, ""
    if worktree:
        if ui.git_root() is None:
            console.print(T("[yellow]--worktree requires a git repo.[/]", "[yellow]--worktree butuh repo git.[/]"))
            return
        try:
            repo, info = await asyncio.to_thread(setup_worktree, ui.repo, "paralel-" + time.strftime("%H%M%S"))
        except SystemExit as e:
            console.print(f"[red]✗ {rich_escape(str(e))}[/]")
            return
        if info.get("created"):
            await asyncio.to_thread(run_worktree_setup, repo)
        wt_name = info["name"]
    num = len(PARALLEL_RUNS) + 1
    PARALLEL_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    log, sid_file = PARALLEL_DIR / f"{stamp}-{num}.log", PARALLEL_DIR / f"{stamp}-{num}.session"
    # Tidak ada yang bisa menjawab izin di latar: mode default -> acceptEdits (edit file boleh, command lain sesuai aturan)
    mode = ui.args.mode if ui.args.mode in ("acceptEdits", "plan", "auto", "bypassPermissions", "dontAsk") else "acceptEdits"
    cmd = [sys.executable, str(Path(__file__).resolve()), str(repo), "-p", task, "--model", ui.args.model, "--mode", mode]
    if ui.args.effort:
        cmd += ["--effort", ui.args.effort]
    if getattr(ui.args, "user_settings", False):
        cmd.append("--user-settings")
    if ui.args.budget:
        left = ui.args.budget - ui.cost_total
        if left <= 0:
            console.print(T("[red]This session's budget is used up.[/]", "[red]Budget sesi ini sudah habis.[/]"))
            return
        cmd += ["--budget", f"{left:.4f}"]
    env = {**os.environ, "CCMINI_SESSION_FILE": str(sid_file), "CCMINI_NO_UPDATE_CHECK": "1", "COLUMNS": "120",
           "CCMINI_NO_BELL": "1", "CCMINI_LANG": LANG}  # same language as this session (also after --lang / /language)
    with open(log, "w", encoding="utf-8") as out:
        proc = subprocess.Popen(cmd, cwd=repo, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
                                **({"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)} if WINDOWS
                                   else {"start_new_session": True}))
    run = ParallelRun(num, task, proc, log, sid_file, repo, time.monotonic(), wt_name)
    if not PARALLEL_RUNS:
        atexit.register(stop_parallel_runs)  # keluar dari claude-code-mini: tugas paralel ikut dihentikan
    PARALLEL_RUNS.append(run)
    asyncio.ensure_future(watch_parallel(ui, run))
    console.print(T(f"[cyan]⧉ Parallel task #{num} started[/] [dim](mode {mode}"
                    + (f", worktree {rich_escape(wt_name)}" if wt_name else ", same folder")
                    + "; permissions not already set are denied automatically since no one can answer · results: "
                    + f"/paralel {num})[/]",
                    f"[cyan]⧉ Tugas paralel #{num} dimulai[/] [dim](mode {mode}"
                    + (f", worktree {rich_escape(wt_name)}" if wt_name else ", folder yang sama")
                    + "; izin yang belum diatur otomatis ditolak karena tidak ada yang bisa menjawab · hasil: "
                    + f"/paralel {num})[/]"))


async def watch_parallel(ui: UI, run: ParallelRun) -> None:
    while run.proc.poll() is None:
        await asyncio.sleep(1)
    code = run.proc.returncode
    head = T(f"[green]✓ Parallel task #{run.num} done[/]", f"[green]✓ Tugas paralel #{run.num} selesai[/]") if code == 0 else \
        T(f"[yellow]⚠ Parallel task #{run.num} stopped (exit {code})[/]",
          f"[yellow]⚠ Tugas paralel #{run.num} berhenti (exit {code})[/]")
    await ui.say(T(f"{head} [dim]· {rich_escape(clip(oneline(run.task), 60))} · results: /paralel {run.num}[/]",
                   f"{head} [dim]· {rich_escape(clip(oneline(run.task), 60))} · hasilnya: /paralel {run.num}[/]"))
    ui.notify_done(T(f"Parallel task #{run.num} " + ("done" if code == 0 else "stopped"),
                     f"Tugas paralel #{run.num} " + ("selesai" if code == 0 else "berhenti")))


# --- edit dari sini: percakapan (dan file) kembali ke sebelum sebuah pesan, lalu pesan itu bisa diubah ---
async def edit_command(client: Any, ui: UI, arg: str) -> Any:
    sid = ui.session_id
    if not sid or get_session_messages is None:
        console.print(T("[dim]No conversation to edit yet.[/]", "[dim]Belum ada percakapan yang bisa diedit.[/]"))
        return None
    msgs = await asyncio.to_thread(lambda: list(get_session_messages(sid, directory=str(ui.repo))))
    users = [(m.uuid, visible_user_text(text)) for m in msgs if m.type == "user" and not m.parent_tool_use_id
             for text in [_message_text(m)] if text and not internal_user_text(text) and visible_user_text(text)]
    target = arg.strip()
    if not target:
        recent = users[-10:]
        if not recent:
            console.print(T("[dim]No messages to edit yet.[/]", "[dim]Belum ada pesan yang bisa diedit.[/]"))
            return None
        labels = [clip(oneline(t), 90) for _, t in reversed(recent)]
        if getattr(ui, "gui", False):
            pick = await ui.choose(T("Edit which message?", "Edit pesan yang mana?"), labels)
        else:
            console.print(T("[bold]Edit which message?[/]", "[bold]Edit pesan yang mana?[/]"))
            ans = choose_menu([f"[bold]{i}[/] {rich_escape(lab)}" for i, lab in enumerate(labels, 1)],
                              T("[yellow]Choose[/] [dim]\\[number, Enter=1 · Esc cancel][/] › ",
                                "[yellow]Pilih[/] [dim]\\[nomor, Enter=1 · Esc batal][/] › ")).strip()
            pick = int(ans) - 1 if ans.isdigit() and 1 <= int(ans) <= len(labels) else (0 if ans == "" else None)
        if pick is None:
            return None
        target = list(reversed(recent))[pick][0]
    idx = next((i for i, m in enumerate(msgs) if m.uuid == target), None)
    text = next((t for u, t in users if u == target), None)
    if idx is None or text is None:
        console.print(T("[yellow]That message isn't in this conversation.[/]", "[yellow]Pesan itu tidak ada di percakapan ini.[/]"))
        return None
    can_files = any(u == target for u, _ in ui.checkpoints)
    options = ([("files", T("Restore files too", "Kembalikan file juga"),
                 T("files go back to how they were before that message", "file kembali ke kondisi sebelum pesan itu"))]
               if can_files else []) + \
        [("keep", T("Conversation only", "Percakapan saja"), T("files stay as they are now", "file tetap seperti sekarang")),
         ("cancel", T("Cancel", "Batal"))]
    if getattr(ui, "gui", False):
        value, _ = await ui.ask_web("choice", T("Edit from here: the conversation goes back to before this message",
                                                "Edit dari sini: percakapan kembali ke sebelum pesan ini"),
                                    htmllib.escape(clip(text, 400)), options)
    else:
        console.print(Panel(Text(clip(text, 400)), title=T("Edit from here", "Edit dari sini"), title_align="left",
                            border_style="cyan"))
        ans = choose_menu([f"[bold]{i}[/] {o[1]}" + (f" [dim]({o[2]})[/]" if len(o) > 2 else "") for i, o in enumerate(options, 1)],
                          T("[yellow]Choose[/] [dim]\\[Enter=1 · Esc cancel][/] › ",
                            "[yellow]Pilih[/] [dim]\\[Enter=1 · Esc batal][/] › ")).strip()
        value = options[int(ans) - 1][0] if ans.isdigit() and 1 <= int(ans) <= len(options) else (options[0][0] if ans == "" else None)
    if value not in ("files", "keep"):
        return None
    if value == "files":
        try:
            await client.rewind_files(target)
            console.print(T("[green]✓ Files restored to how they were before that message.[/]",
                            "[green]✓ File dikembalikan ke kondisi sebelum pesan itu.[/]"))
        except Exception as e:
            console.print(T(f"[yellow]⚠ Couldn't restore the files ({rich_escape(clip(str(e), 160))}); only the conversation "
                            "was rewound.[/]",
                            f"[yellow]⚠ File tidak bisa dikembalikan ({rich_escape(clip(str(e), 160))}); percakapannya saja yang "
                            "dikembalikan.[/]"))
    ui.next_prefill = text  # type: ignore[attr-defined]
    if idx == 0:  # pesan pertama: sama dengan percakapan baru
        return "clear"
    ui.fork_at = (msgs[idx - 1].uuid, target)  # type: ignore[attr-defined]
    return ("fork", sid)


def _message_text(m: Any) -> str:
    content = m.message.get("content") if isinstance(m.message, dict) else None
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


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
        raise SystemExit(T(f"--worktree requires a git repo: {repo} isn't a git repo.",
                           f"--worktree butuh repo git: {repo} bukan repo git."))
    name = slugify(name) if name else time.strftime("%Y%m%d-%H%M%S")
    path, branch = worktree_path(top, name), f"ccm/{name}"
    base = (git_out(top, "branch", "--show-current") or "").strip() or "HEAD"
    if path.is_dir() and git_toplevel(path):
        cur = (git_out(path, "branch", "--show-current") or "").strip() or branch
        return path, {"name": name, "branch": cur, "base": base, "created": "", "top": str(top)}
    if not git_head(top):
        raise SystemExit(T("--worktree requires at least one commit in this repo.",
                           "--worktree butuh minimal satu commit di repo ini."))
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = git_out(top, "rev-parse", "--verify", "-q", f"refs/heads/{branch}") is not None
    args = ["worktree", "add", str(path), branch] if exists else ["worktree", "add", "-b", branch, str(path), "HEAD"]
    r = git_run(top, *args, timeout=300)
    if r.returncode:
        raise SystemExit(T(f"✗ Couldn't create the worktree: {(r.stderr or r.stdout).strip()}",
                           f"✗ Worktree gagal dibuat: {(r.stderr or r.stdout).strip()}"))
    sub = path / repo.resolve().relative_to(top) if repo.resolve() != top else path  # mulai di subfolder yang sama
    return (sub if sub.is_dir() else path), {"name": name, "branch": branch, "base": base, "created": "1", "top": str(top)}


def worktree_list(repo: Path) -> list[dict[str, str]]:
    """Semua worktree repo ini (dari repo utama maupun dari dalam worktree): path, branch, utama?, dibuat claude-code-mini?"""
    out = git_out(repo, "worktree", "list", "--porcelain") or ""
    items, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if cur.get("path"):
                items.append(cur)
            cur = {}
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            cur = {"path": val, "branch": "", "main": "" if items else "1"}
        elif key == "branch":
            cur["branch"] = val.replace("refs/heads/", "", 1)
        elif key == "detached":
            cur["branch"] = "(detached)"
    for it in items:
        with contextlib.suppress(OSError, ValueError):
            it["ours"] = "1" if Path(it["path"]).resolve().is_relative_to(WORKTREE_DIR.resolve()) else ""
        it["name"] = Path(it["path"]).name if it.get("ours") else ""
    return items


async def ask_yes_no(ui: UI, question: str, yes: str | None = None, no: str | None = None) -> bool:
    """Pertanyaan ya/tidak di terminal (menu panah) atau di GUI (kartu pilihan)."""
    yes = T("Yes", "Ya") if yes is None else yes
    no = T("Cancel", "Batal") if no is None else no
    if getattr(ui, "gui", False):
        value, _ = await ui.ask_web("choice", question, "", [("yes", yes), ("cancel", no)])
        return value == "yes"
    console.print(f"[yellow]{question}[/]")
    return choose_menu([f"[bold]1[/] {yes}", f"[bold]2[/] {no}"],
                       T("[yellow]Choose[/] [dim]\\[1/2, Enter=1][/] › ",
                         "[yellow]Pilih[/] [dim]\\[1/2, Enter=1][/] › ")).strip() in ("", "1", "y", "ya")


async def worktree_command(ui: UI, arg: str) -> None:
    """/worktree [list] · /worktree remove <nama> [--force] · /worktree prune"""
    top = ui.git_root()
    if top is None:
        console.print(T("[yellow]This folder isn't a git repo.[/]", "[yellow]Folder ini bukan repo git.[/]"))
        return
    sub, _, rest = arg.strip().partition(" ")
    sub = sub.lower()
    if sub in ("remove", "rm", "hapus"):
        words = rest.split()
        force = "--force" in words or "-f" in words
        names = [w for w in words if not w.startswith("-")]
        if not names:
            console.print(T("[yellow]Give its name, e.g.[/] /worktree remove login-feature [dim](see the list: /worktree)[/]",
                            "[yellow]Sebutkan namanya, mis.[/] /worktree remove fitur-login [dim](lihat daftarnya: /worktree)[/]"))
            return
        name = names[0]
        items = await asyncio.to_thread(worktree_list, top)
        wt = next((it for it in items if it.get("ours") and it["name"] == name), None)
        if wt is None:
            console.print(T(f"[yellow]Worktree {rich_escape(name)} doesn't exist (only worktrees created by claude-code-mini can be "
                            "removed from here).[/] [dim]See the list: /worktree[/]",
                            f"[yellow]Worktree {rich_escape(name)} tidak ada (hanya worktree buatan claude-code-mini yang bisa "
                            "dihapus dari sini).[/] [dim]Lihat daftarnya: /worktree[/]"))
            return
        wpath = Path(wt["path"])
        with contextlib.suppress(OSError, ValueError):
            if ui.repo.resolve().is_relative_to(wpath.resolve()):
                console.print(T("[yellow]This session is running in that worktree. Close the session first, then remove it from "
                                "the main repo.[/]",
                                "[yellow]Sesi ini sedang jalan di worktree itu. Tutup sesinya dulu, lalu hapus dari repo utama.[/]"))
                return
        dirty = [x for x in (await asyncio.to_thread(git_out, wpath, "status", "--porcelain") or "").splitlines() if x.strip()]
        if dirty and not force:
            if not await ask_yes_no(ui, T(f"Worktree {name} has {len(dirty)} uncommitted file(s). Discard those changes too?",
                                          f"Worktree {name} punya {len(dirty)} file yang belum masuk commit. Hapus juga perubahan itu?"),
                                    T("Yes, remove it with its changes", "Ya, hapus beserta perubahannya")):
                console.print(T("[dim]Not removed.[/]", "[dim]Tidak jadi dihapus.[/]"))
                return
            force = True
        r = await asyncio.to_thread(git_run, top, "worktree", "remove", *(["--force"] if force else []), str(wpath))
        if r.returncode:
            console.print(T(f"[red]✗ Couldn't remove the worktree:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 400))}",
                            f"[red]✗ Gagal menghapus worktree:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 400))}"))
            return
        await asyncio.to_thread(git_run, top, "worktree", "prune")
        br = wt.get("branch", "")
        console.print(T(f"[green]✓ Worktree {rich_escape(name)} removed.[/]", f"[green]✓ Worktree {rich_escape(name)} dihapus.[/]") + (
            T(f" [dim]Branch {rich_escape(br)} is kept (it has the commits); delete it when you no longer need it: "
              f"git branch -D {rich_escape(br)}[/]",
              f" [dim]Branch {rich_escape(br)} tetap ada (berisi commit-nya); hapus kalau sudah tidak perlu: "
              f"git branch -D {rich_escape(br)}[/]") if br and br != "(detached)" else ""))
        return
    if sub == "prune":
        await asyncio.to_thread(git_run, top, "worktree", "prune")
        console.print(T("[green]✓ Cleaned up records of worktrees whose folders are gone.[/]",
                        "[green]✓ Catatan worktree yang foldernya sudah hilang dibersihkan.[/]"))
        return
    wt = ui.worktree
    if wt:
        console.print(T(f"🌿 This session runs in worktree [bold]{rich_escape(wt['name'])}[/] · branch "
                        f"[cyan]{rich_escape(wt['branch'])}[/] (from {rich_escape(wt['base'])})",
                        f"🌿 Sesi ini jalan di worktree [bold]{rich_escape(wt['name'])}[/] · branch "
                        f"[cyan]{rich_escape(wt['branch'])}[/] (dari {rich_escape(wt['base'])})"))
        console.print(T(f"[dim]  Merge: /pr (push + pull request), or from the main repo: git merge {rich_escape(wt['branch'])}[/]",
                        f"[dim]  Gabungkan: /pr (push + pull request), atau dari repo utama: git merge {rich_escape(wt['branch'])}[/]"))
    items = await asyncio.to_thread(worktree_list, top)
    console.print(T("[bold]Worktrees of this repo:[/]", "[bold]Worktree repo ini:[/]"))
    for it in items:
        here = ""
        with contextlib.suppress(OSError, ValueError):
            here = T(" [green](this session)[/]", " [green](sesi ini)[/]") if ui.repo.resolve().is_relative_to(Path(it["path"]).resolve()) else ""
        label = T("main", "utama") if it.get("main") else (it["name"] if it.get("ours") else T("other", "lainnya"))
        dirty = len([x for x in (await asyncio.to_thread(git_out, Path(it["path"]), "status", "--porcelain") or "").splitlines() if x.strip()])
        console.print(f"  [cyan]{rich_escape(label):<18}[/] {rich_escape(it.get('branch', '')):<28} "
                      f"{('±' + str(dirty)) if dirty else T('clean', 'bersih'):<8} [dim]{rich_escape(it['path'])}[/]{here}", soft_wrap=True)
    console.print(T("[dim]New: ", "[dim]Baru: ") + f"{self_command()} {quote_arg(str(top))} --worktree " + T("name", "nama")
                  + T(" · in the GUI: + New while Claude is working → Separate worktree · remove: /worktree remove <name> · "
                      "clean up records: /worktree prune[/]",
                      " · di GUI: + Baru saat Claude bekerja → "
                      "Worktree terpisah · hapus: /worktree remove <nama> · bersihkan catatan: /worktree prune[/]"), soft_wrap=True)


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
                console.print(T(f"[yellow]⚠ Couldn't read {rich_escape(fname)}: {rich_escape(clip(str(e), 120))}[/]",
                                f"[yellow]⚠ {rich_escape(fname)} tidak bisa dibaca: {rich_escape(clip(str(e), 120))}[/]"))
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
        console.print(T("[dim]No project actions yet. Create a .claude-code-mini.json file in the repo root, e.g.:[/]",
                        "[dim]Belum ada aksi proyek. Buat file .claude-code-mini.json di root repo, mis.:[/]"))
        console.print('[dim]  {"scripts": [{"name": "Test", "command": "pytest -q"},\n'
                      '               {"name": "Setup", "command": "pip install -r requirements.txt", '
                      '"runOnWorktreeCreate": true}]}[/]\n'
                      + T("[dim]  (T3 Code's t3.json is read too)[/]", "[dim]  (t3.json milik T3 Code juga dibaca)[/]"))
        return
    if not arg:
        console.print(T(f"[bold]Project actions[/] [dim]({rich_escape(src)})[/]:", f"[bold]Aksi proyek[/] [dim]({rich_escape(src)})[/]:"))
        for i, a in enumerate(acts, 1):
            console.print(f"  [bold]{i:>2}[/] [cyan]{rich_escape(str(a['name']))}[/]  [dim]{rich_escape(clip(str(a['command']), 90))}[/]")
        console.print(T("[dim]Run one with /run <name or number>; its output is sent to Claude with your next message.[/]",
                        "[dim]Jalankan dengan /run <nama atau nomor>; output-nya ikut dikirim ke Claude di pesan berikutnya.[/]"))
        return
    act = find_action(acts, arg)
    if act is None:
        console.print(T(f"[yellow]Action {rich_escape(arg)} doesn't exist.[/] Type /run for the list.",
                        f"[yellow]Aksi {rich_escape(arg)} tidak ada.[/] Ketik /run untuk daftarnya."))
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
                console.print(T(f"[yellow]⚠ {rich_escape(str(a['name']))} exited with code {r.returncode}[/]",
                                f"[yellow]⚠ {rich_escape(str(a['name']))} selesai dengan exit code {r.returncode}[/]"))
        except (OSError, subprocess.SubprocessError) as e:
            console.print(T(f"[yellow]⚠ {rich_escape(str(a['name']))} failed: {rich_escape(str(e))}[/]",
                            f"[yellow]⚠ {rich_escape(str(a['name']))} gagal: {rich_escape(str(e))}[/]"))


async def show_mcp(client: Any) -> None:
    """/mcp: server MCP yang dimuat mesin Claude Code (dari .mcp.json proyek) dan statusnya."""
    try:
        status = await asyncio.wait_for(client.get_mcp_status(), 10)
    except Exception as e:
        console.print(T(f"[red]✗ Couldn't read MCP status: {rich_escape(str(e) or type(e).__name__)}[/]",
                        f"[red]✗ Gagal membaca status MCP: {rich_escape(str(e) or type(e).__name__)}[/]"))
        return
    servers = [x for x in (status or {}).get("mcpServers") or [] if isinstance(x, dict)]
    if not servers:
        console.print(T("No MCP servers in this project yet.\n[dim]Add them in a .mcp.json file in the project folder "
                        "(Claude Code format), then restart claude-code-mini.[/]",
                        "Belum ada server MCP di proyek ini.\n[dim]Tambahkan lewat file .mcp.json di folder proyek "
                        "(format Claude Code), lalu mulai ulang claude-code-mini.[/]"))
        return
    marks = {"connected": "[green]●[/]", "failed": "[red]✗[/]", "needs-auth": "[yellow]![/]", "pending": "[yellow]…[/]",
             "disabled": "[dim]○[/]"}
    console.print(T("[bold]MCP servers:[/]", "[bold]Server MCP:[/]"))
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


async def apply_flags(client: Any, ui: UI, **changes: Any) -> None:
    """Pengaturan sesi lewat control request "apply_flag_settings" (belum ada method-nya di SDK Python): hanya untuk
    sesi ini, tidak ada yang ditulis ke file. Yang dikirim selalu gabungan semua pengaturan sesi sejauh ini."""
    query = getattr(client, "_query", None)
    if query is None or not hasattr(query, "_send_control_request"):
        raise RuntimeError(T("this SDK doesn't support changing settings mid-session",
                             "SDK ini belum mendukung pengaturan di tengah sesi"))
    merged = {**ui.flag_settings, **changes}
    await asyncio.wait_for(query._send_control_request({"subtype": "apply_flag_settings", "settings": merged}), 10)
    ui.flag_settings = merged


async def set_effort(client: Any, ui: UI, level: str) -> bool:
    """Ganti effort di tengah sesi (berlaku mulai permintaan berikutnya). level "" = bawaan model."""
    try:
        await apply_flags(client, ui, effortLevel=level or None)
    except Exception as e:
        console.print(T(f"[red]✗ Couldn't change effort: {rich_escape(str(e) or type(e).__name__)}[/]",
                        f"[red]✗ Gagal mengganti effort: {rich_escape(str(e) or type(e).__name__)}[/]"))
        return False
    ui.args.effort = level or None
    console.print(T(f"[green]✓ Effort set to {level or 'model default'}[/] [dim](from the next request)[/]",
                    f"[green]✓ Effort diganti ke {level or 'bawaan model'}[/] [dim](mulai permintaan berikutnya)[/]"))
    return True


@localized
def _settings_files_texts() -> None:
    global SETTINGS_FILES
    SETTINGS_FILES = ((".claude/settings.local.json", T("this computer only", "hanya di komputer ini")),
                      (".claude/settings.json", T("checked into git, shared with everyone on this project",
                                                  "ikut di git, dipakai semua orang di proyek ini")))


def permission_rules(repo: Path) -> list[dict[str, str]]:
    """Aturan izin tersimpan di proyek ini, berurutan: [{rule, kind (allow/deny/ask), file, note}]."""
    out = []
    for rel, note in SETTINGS_FILES:
        try:
            perms = json.loads((repo / rel).read_text(encoding="utf-8")).get("permissions") or {}
        except (OSError, ValueError, AttributeError):
            continue
        for kind in ("allow", "ask", "deny"):
            rules = perms.get(kind) if isinstance(perms, dict) else None
            for r in rules if isinstance(rules, list) else []:
                if isinstance(r, str):
                    out.append({"rule": r, "kind": kind, "file": rel, "note": note})
    return out


SETTINGS_RELOAD_WAIT = 2.5  # detik: mesin Claude Code membaca ulang file settings sekitar 1,5 detik setelah berubah


def remove_permission_rule(repo: Path, item: dict[str, str]) -> None:
    """Hapus satu aturan dari file settings-nya (isi lain file itu tidak berubah). Mesin Claude Code membaca ulang
    file ini sendiri, sekitar 1,5 detik kemudian."""
    path = repo / item["file"]
    data = json.loads(path.read_text(encoding="utf-8"))
    rules = data["permissions"][item["kind"]]
    rules.remove(item["rule"])
    tmp = path.with_name(f".{path.name}.claude-code-mini.new")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


async def show_permissions(ui: UI, arg: str) -> None:
    """/permissions: aturan izin tersimpan, bernomor; /permissions hapus N mencabut aturan nomor N."""
    items = permission_rules(ui.repo)
    word, _, rest = arg.partition(" ")
    if word.lower() in ("hapus", "remove", "rm", "delete", "cabut"):
        if not rest.strip().isdigit() or not 1 <= int(rest) <= len(items):
            console.print(T(f"[yellow]Give the number, e.g. /permissions remove 1[/] [dim]({len(items)} rules)[/]",
                            f"[yellow]Tulis nomornya, mis. /permissions hapus 1[/] [dim](ada {len(items)} aturan)[/]"))
            return
        item = items[int(rest) - 1]
        try:
            remove_permission_rule(ui.repo, item)
        except (OSError, ValueError, KeyError) as e:
            console.print(T(f"[red]✗ Couldn't update {rich_escape(item['file'])}: {rich_escape(str(e))}[/]",
                            f"[red]✗ Gagal mengubah {rich_escape(item['file'])}: {rich_escape(str(e))}[/]"))
            return
        if ui.client is not None:  # tunggu mesin membaca ulang file, supaya pesan berikutnya sudah memakai aturan baru
            console.print(T("[dim]  waiting for Claude Code to reload the permission rules…[/]",
                            "[dim]  menunggu Claude Code memuat ulang aturan izin…[/]"))
            await asyncio.sleep(SETTINGS_RELOAD_WAIT)
        console.print(T(f"[green]✓ Rule removed:[/] {rich_escape(item['rule'])} [dim]({item['kind']}, from "
                        f"{rich_escape(item['file'])}; Claude will ask again from now on)[/]",
                        f"[green]✓ Aturan dicabut:[/] {rich_escape(item['rule'])} [dim]({item['kind']}, dari "
                        f"{rich_escape(item['file'])}; Claude akan ditanya lagi mulai sekarang)[/]"))
        return
    labels = {"allow": T("allowed without asking", "boleh tanpa tanya"), "ask": T("always ask", "selalu tanya"),
              "deny": T("denied", "dilarang")}
    if items:
        console.print(T("[bold]Permission rules saved in this project:[/]", "[bold]Aturan izin tersimpan di proyek ini:[/]"))
        for i, it in enumerate(items, 1):
            console.print(f"  [bold]{i:>2}.[/] {rich_escape(it['rule'])}  [dim]{labels[it['kind']]} · {it['file']} "
                          f"({it['note']})[/]")
        console.print(T("[dim]Remove a rule: /permissions remove <number>[/]",
                        "[dim]Cabut satu aturan: /permissions hapus <nomor>[/]"))
    else:
        console.print(T("No permission rules saved in this project yet.\n[dim]Rules are created when you choose "
                        "\"Yes, and don't ask again\" at a permission prompt.[/]",
                        "Belum ada aturan izin tersimpan di proyek ini.\n[dim]Aturan dibuat saat kamu memilih "
                        "\"Ya, dan jangan tanya lagi\" di pertanyaan izin.[/]"))
    if ui.session_allow:
        console.print(T(f"[bold]Allowed for this session:[/] {rich_escape(', '.join(sorted(ui.session_allow)))} "
                        "[dim](cleared when claude-code-mini closes · /allow reset to revoke now)[/]",
                        f"[bold]Izin sesi ini:[/] {rich_escape(', '.join(sorted(ui.session_allow)))} "
                        "[dim](hilang saat claude-code-mini ditutup · /allow reset untuk mencabutnya sekarang)[/]"))


async def add_dir(client: Any, ui: UI, arg: str) -> None:
    """/add-dir <folder>: Claude boleh membaca dan mengedit di folder itu juga, sampai sesi ditutup."""
    if not arg:
        if ui.extra_dirs:
            console.print(T("[bold]Extra folders this session:[/]\n  ", "[bold]Folder tambahan sesi ini:[/]\n  ")
                          + "\n  ".join(rich_escape(d) for d in ui.extra_dirs))
        else:
            console.print(T("No extra folders yet. [dim]Example: /add-dir ../shared-lib[/]",
                            "Belum ada folder tambahan. [dim]Contoh: /add-dir ../lib-bersama[/]"))
        return
    path = ui.abs_path(arg.strip().strip('"').strip("'"))
    try:
        path = path.resolve()
    except OSError:
        pass
    if not path.is_dir():
        console.print(T(f"[yellow]Folder not found: {rich_escape(str(path))}[/]",
                        f"[yellow]Folder tidak ditemukan: {rich_escape(str(path))}[/]"))
        return
    if str(path) in ui.extra_dirs or path == ui.repo.resolve():
        console.print(T(f"[dim]Claude can already use {rich_escape(str(path))}.[/]",
                        f"[dim]{rich_escape(str(path))} sudah bisa dipakai Claude.[/]"))
        return
    dirs = ui.extra_dirs + [str(path)]
    try:
        await apply_flags(client, ui, permissions={"additionalDirectories": [str(UPLOAD_DIR), *dirs]})
    except Exception as e:
        console.print(T(f"[red]✗ Couldn't add the folder: {rich_escape(str(e) or type(e).__name__)}[/]",
                        f"[red]✗ Folder tidak bisa ditambahkan: {rich_escape(str(e) or type(e).__name__)}[/]"))
        return
    ui.extra_dirs = dirs
    console.print(T(f"[green]✓ Claude can now work in {rich_escape(str(path))} too[/] [dim](until "
                    "claude-code-mini closes; in acceptEdits mode, edits there apply right away)[/]",
                    f"[green]✓ Claude sekarang boleh bekerja di {rich_escape(str(path))} juga[/] [dim](sampai "
                    "claude-code-mini ditutup; di mode acceptEdits, edit di sana langsung diterapkan)[/]"))


async def rename_current(ui: UI, arg: str) -> None:
    """/rename <judul>: ganti nama percakapan ini (nama yang tampil di /resume dan sidebar GUI)."""
    title = oneline(arg)[:100]
    sid = ui.session_id
    if not sid:
        console.print(T("[yellow]No conversation to name yet: send the first message first.[/]",
                        "[yellow]Belum ada percakapan untuk diberi nama: kirim pesan pertama dulu.[/]"))
        return
    if not title:
        now = next((session_title(s) for s in session_infos(ui.repo, 200) if s.session_id == sid), "")
        console.print(T(f"This conversation's name: [bold]{rich_escape(now or '(none yet)')}[/]\n[dim]Change it with: "
                        "/rename <new title>[/]",
                        f"Nama percakapan ini: [bold]{rich_escape(now or '(belum ada)')}[/]\n[dim]Ganti dengan: "
                        "/rename <judul baru>[/]"))
        return
    if rename_session is None:
        console.print(T("[red]This SDK doesn't support renaming yet. Update with: claude-code-mini --update[/]",
                        "[red]SDK ini belum mendukung ganti nama. Update dengan: claude-code-mini --update[/]"))
        return
    try:
        await asyncio.to_thread(rename_session, sid, title, str(ui.repo))
    except Exception as e:
        console.print(T(f"[red]✗ Couldn't rename: {rich_escape(str(e))}[/]",
                        f"[red]✗ Gagal mengganti nama: {rich_escape(str(e))}[/]"))
        return
    console.print(T(f"[green]✓ This conversation is now named:[/] {rich_escape(title)}",
                    f"[green]✓ Percakapan ini sekarang bernama:[/] {rich_escape(title)}"))


# ---------------------------------------------------------------- registry slash command
# Tiap perintah lokal punya satu handler async (client, ui, arg) -> hasil untuk loop sesi: None (selesai), "exit",
# "clear", "forward" (kirim ke Claude), "prompt" (kirim sebagai pesan biasa), atau ("resume", id). Keterangannya
# (untuk /help dan Tab) ada di LOCAL_COMMANDS, aliasnya di COMMAND_ALIASES (10_core.py); tes unit memastikan
# ketiganya sinkron.
COMMANDS: dict[str, Any] = {}


def command(name: str) -> Any:
    def register(fn: Any) -> Any:
        COMMANDS[name] = fn
        return fn
    return register


async def handle_command(cmd: str, client: ClaudeSDKClient, ui: UI) -> Any:
    """Return None (selesai), "exit", "clear", "forward" (kirim ke Claude), "prompt", atau ("resume", id)."""
    name, _, arg = cmd.partition(" ")
    name = COMMAND_ALIASES.get(name, name)
    handler = COMMANDS.get(name)
    if handler is not None:
        return await handler(client, ui, arg.strip())
    if name in ui.prompt.commands or (ui.repo / ".claude" / "commands" / f"{name[1:]}.md").exists():
        return "forward"  # /compact, /init, /review, perintah custom dari .claude/commands, skill, dll
    if "/" in name[1:] or "\\" in name[1:]:
        return "prompt"  # path absolut (mis. file yang diseret ke terminal) di awal pesan: kirim sebagai pesan biasa
    console.print(T(f"[red]Unknown command: {rich_escape(name)}[/]. Type /help",
                    f"[red]Perintah tidak dikenal: {rich_escape(name)}[/]. Ketik /help"))
    return None


def command_aliases(name: str) -> list[str]:
    return [a for a, target in COMMAND_ALIASES.items() if target == name]


@command("/exit")
async def cmd_exit(client: Any, ui: UI, arg: str) -> Any:
    return "exit" if confirm_drop_tasks(ui, T("exiting", "keluar")) else None


@command("/clear")
async def cmd_clear(client: Any, ui: UI, arg: str) -> Any:
    return "clear" if confirm_drop_tasks(ui, "/clear") else None


@command("/tasks")
async def cmd_tasks(client: Any, ui: UI, arg: str) -> Any:
    show_tasks(ui, arg)


@command("/stop")
async def cmd_stop(client: Any, ui: UI, arg: str) -> Any:
    await stop_tasks(client, ui, arg)


@command("/help")
async def cmd_help(client: Any, ui: UI, arg: str) -> Any:
    console.print(T("[bold]Commands:[/]", "[bold]Perintah:[/]"))
    for c, desc in LOCAL_COMMANDS.items():
        aliases = command_aliases(c)
        also = T(f" [dim](also {', '.join(aliases)})[/]", f" [dim](juga {', '.join(aliases)})[/]") if aliases else ""
        console.print(f"  [cyan]{c:<12}[/] {desc}{also}")
    forwarded = sorted(c for c in ui.prompt.commands if c not in LOCAL_COMMANDS)
    if forwarded:
        console.print(T("[bold]Claude Code / project commands[/] [dim](passed on to Claude)[/]:",
                        "[bold]Perintah Claude Code / proyek[/] [dim](diteruskan ke Claude)[/]:"))
        console.print("  " + "  ".join(f"[cyan]{c}[/]" for c in forwarded))
    console.print(GUI_SHORTCUTS_TEXT if getattr(ui, "gui", False) else SHORTCUTS_TEXT)


@command("/status")
async def cmd_status(client: Any, ui: UI, arg: str) -> Any:
    args = ui.args
    console.print(
        f"  📂 Folder       {ui.repo}\n"
        f"  🤖 Model        {args.model}\n"
        f"  🧠 Effort       {args.effort or T('model default', 'bawaan model')}\n"
        f"  🔐 Mode         {args.mode}\n"
        f"  🔑 Auth         {ui.auth_source}\n"
        f"  🧾 Session      {ui.session_id or T('(none yet)', '(belum ada)')}\n"
        f"  ⚙️  Claude Code  {ui.cli_version or T('(shown after the first message)', '(muncul setelah pesan pertama)')}\n"
        + T(f"  ⧗ Background   {len(ui.running_bg())} running · {len(ui.tasks)} total this session (/tasks)\n",
            f"  ⧗ Background   {len(ui.running_bg())} berjalan · {len(ui.tasks)} total di sesi ini (/tasks)\n")
        + f"  🎯 Goal         {goal_status_row(ui)}\n"
        + T(f"  🗂  Settings     {' + '.join(setting_sources(args))}",
            f"  🗂  Setelan      {' + '.join(setting_sources(args))}")
        + ("" if user_settings_enabled(args) else T(" (~/.claude not loaded: --user-settings)",
                                                     " (~/.claude tidak dimuat: --user-settings)")) + "\n"
        + T(f"  💰 Cost         ${ui.cost_total:.4f}", f"  💰 Biaya        ${ui.cost_total:.4f}")
        + (f" / budget ${args.budget}" if args.budget else "")
    )


@command("/copy")
async def cmd_copy(client: Any, ui: UI, arg: str) -> Any:
    if getattr(ui, "gui", False):  # biasanya sudah ditangani browser; cadangan: browser yang menyalin
        target = copy_target(ui, arg)
        if target is not None:
            ui.hub.emit("copy", {"text": target[0], "what": target[1]})
    else:
        copy_command(ui, arg)


@command("/cost")
async def cmd_cost(client: Any, ui: UI, arg: str) -> Any:
    if getattr(ui, "gui", False):
        ui.hub.emit("open_usage", {})  # GUI: dashboard biaya dengan grafik
    console.print(T(f"Total cost this session: [bold]${ui.cost_total:.4f}[/]",
                    f"Total biaya sesi ini: [bold]${ui.cost_total:.4f}[/]")
                  + (f" [dim](budget ${ui.args.budget})[/]" if ui.args.budget else ""))
    show_cost_history()


@command("/context")
async def cmd_context(client: Any, ui: UI, arg: str) -> Any:
    await show_context(client)


@command("/model")
async def cmd_model(client: Any, ui: UI, arg: str) -> Any:
    args = ui.args
    if not arg:
        console.print(T(f"Current model: [bold]{args.model}[/]", f"Model sekarang: [bold]{args.model}[/]"))
        for k, v in model_choices():
            desc = model_label(v)
            console.print(f"  [cyan]{k:<7}[/] {v}" + (f" [dim]· {rich_escape(desc)}[/]" if desc else ""))
        console.print(T("[dim]Switch with /model <alias or full id>, e.g. /model sonnet[/]",
                        "[dim]Ganti dengan /model <alias atau id lengkap>, mis. /model sonnet[/]"))
        return
    model = MODEL_ALIASES.get(arg.lower(), arg)
    await client.set_model(model)
    args.model = model
    args.model_alias = arg.lower() if arg.lower() in MODEL_ALIASES else None
    console.print(T(f"[green]✓ Model set to {model}[/]", f"[green]✓ Model diganti ke {model}[/]")
                  + (f" [dim]· {rich_escape(model_label(model))}[/]" if model_label(model) else ""))


@command("/export")
async def cmd_export(client: Any, ui: UI, arg: str) -> Any:
    export_conversation(ui, arg)


@command("/mcp")
async def cmd_mcp(client: Any, ui: UI, arg: str) -> Any:
    await show_mcp(client)


@command("/effort")
async def cmd_effort(client: Any, ui: UI, arg: str) -> Any:
    level = arg.lower()
    if not level:
        console.print(T(f"Current effort: [bold]{ui.args.effort or 'model default'}[/]",
                        f"Effort sekarang: [bold]{ui.args.effort or 'bawaan model'}[/]"))
        console.print(T(f"[dim]Options: {', '.join(EFFORTS)}, or auto (model default)[/]",
                        f"[dim]Pilihan: {', '.join(EFFORTS)}, atau auto (bawaan model)[/]"))
    elif level not in EFFORTS and level not in EFFORT_DEFAULT_WORDS:
        console.print(T(f"[yellow]Unknown effort: {rich_escape(arg)}.[/] Options: {', '.join(EFFORTS)}, auto",
                        f"[yellow]Effort tidak dikenal: {rich_escape(arg)}.[/] Pilihan: {', '.join(EFFORTS)}, auto"))
    else:
        await set_effort(client, ui, "" if level in EFFORT_DEFAULT_WORDS else level)


@command("/mode")
async def cmd_mode(client: Any, ui: UI, arg: str) -> Any:
    if arg not in MODES:
        console.print(T(f"Current mode: [bold]{ui.args.mode}[/]. Options: {', '.join(MODES)}",
                        f"Mode sekarang: [bold]{ui.args.mode}[/]. Pilihan: {', '.join(MODES)}"))
        return
    await client.set_permission_mode(arg)
    ui.args.mode = arg
    console.print(T(f"[green]✓ Permission mode set to {arg}[/]", f"[green]✓ Mode izin diganti ke {arg}[/]"))


@command("/permissions")
async def cmd_permissions(client: Any, ui: UI, arg: str) -> Any:
    await show_permissions(ui, arg)


@command("/add-dir")
async def cmd_add_dir(client: Any, ui: UI, arg: str) -> Any:
    await add_dir(client, ui, arg)


@command("/rename")
async def cmd_rename(client: Any, ui: UI, arg: str) -> Any:
    await rename_current(ui, arg)


@command("/allow")
async def cmd_allow(client: Any, ui: UI, arg: str) -> Any:
    if arg == "reset":
        ui.session_allow.clear()
        console.print(T("[green]✓ Session permissions cleared[/] [dim](rules in .claude/settings*.json are unchanged)[/]",
                        "[green]✓ Izin sesi dihapus[/] [dim](aturan di .claude/settings*.json tidak diubah)[/]"))
        return
    console.print(T(f"[bold]Automatic:[/] {', '.join(AUTO_TOOLS)}", f"[bold]Otomatis:[/] {', '.join(AUTO_TOOLS)}"))
    console.print(T(f"[bold]Session permissions:[/] {', '.join(sorted(ui.session_allow)) or '(none yet)'}",
                    f"[bold]Izin sesi:[/] {', '.join(sorted(ui.session_allow)) or '(belum ada)'}"))
    rules = settings_rules(ui.repo)
    console.print(T("[bold]Saved rules:[/] ", "[bold]Aturan tersimpan:[/] ")
                  + ("\n  " + "\n  ".join(rules) if rules else T("(none yet)", "(belum ada)")))
    if rules:
        console.print(T("[dim]To remove saved rules: /permissions[/]", "[dim]Mencabut aturan tersimpan: /permissions[/]"))


@command("/resume")
async def cmd_resume(client: Any, ui: UI, arg: str) -> Any:
    if arg:  # /resume <session id>: dari sidebar riwayat di GUI, atau diketik langsung
        sid: str | None = arg
        if sid == ui.session_id:
            console.print(T("[dim]That conversation is already open.[/]", "[dim]Percakapan itu sedang dibuka.[/]"))
            sid = None
        elif sid not in {s.session_id for s in session_infos(ui.repo, 500)}:
            console.print(T(f"[yellow]Conversation {rich_escape(clip(arg, 60))} isn't in this folder.[/]",
                            f"[yellow]Percakapan {rich_escape(clip(arg, 60))} tidak ada di folder ini.[/]"))
            sid = None
    elif getattr(ui, "gui", False):
        sid = await ui.pick_session(exclude=ui.session_id)
    else:
        sid = pick_session(ui.repo, exclude=ui.session_id)
    if sid and confirm_drop_tasks(ui, T("switching conversations", "pindah percakapan")):
        return ("resume", sid)
    return None


@command("/rewind")
async def cmd_rewind(client: Any, ui: UI, arg: str) -> Any:
    if not ui.checkpoints:
        console.print(T("[dim]No rewind points in this conversation yet.[/]",
                        "[dim]Belum ada titik rewind di percakapan ini.[/]"))
        return None
    recent = ui.checkpoints[-10:]
    if getattr(ui, "gui", False):
        pick = await ui.choose(T("Restore files to how they were before the prompt:",
                                 "Kembalikan file ke kondisi sebelum prompt:"),
                               [clip(oneline(label), 90) for _, label in reversed(recent)])
        ans = str(pick + 1) if pick is not None else ""
    else:
        console.print(T("[bold]Restore files to how they were before the prompt:[/]",
                        "[bold]Kembalikan file ke kondisi sebelum prompt:[/]"))
        ans = choose_menu([f"[bold]{i:>2}[/] {rich_escape(clip(oneline(label), 90))}" for i, (_, label) in enumerate(reversed(recent), 1)],
                          T("Choose [dim](↑↓ then Enter, or a number · Esc to cancel)[/] › ",
                            "Pilih [dim](↑↓ lalu Enter, atau nomor · Esc batal)[/] › ")).strip()
    if not (ans.isdigit() and 1 <= int(ans) <= len(recent)):
        return None
    idx = len(ui.checkpoints) - int(ans)
    uuid, label = ui.checkpoints[idx]
    try:
        await client.rewind_files(uuid)
    except Exception as e:
        console.print(T(f"[red]✗ Rewind failed: {e}[/]", f"[red]✗ Gagal rewind: {e}[/]"))
        return None
    del ui.checkpoints[idx:]
    console.print(T(f"[green]✓ Files restored to how they were before:[/] {clip(oneline(label), 80)}",
                    f"[green]✓ File dikembalikan ke kondisi sebelum:[/] {clip(oneline(label), 80)}"))
    ui.pending_context.append(T(
        f'(Note: the user used /rewind. All file changes since the message "{clip(oneline(label), 120)}" '
        "have been undone, so the files are back to how they were before that message.)",
        f'(Catatan: user memakai /rewind. Semua perubahan file sejak pesan "{clip(oneline(label), 120)}" '
        "sudah dibatalkan, jadi file kembali ke kondisi sebelum pesan itu.)"
    ))
    return None


@command("/diff")
async def cmd_diff(client: Any, ui: UI, arg: str) -> Any:
    await diff_command(ui, arg)


@command("/commit")
async def cmd_commit(client: Any, ui: UI, arg: str) -> Any:
    await commit_command(ui, arg)


@command("/pr")
async def cmd_pr(client: Any, ui: UI, arg: str) -> Any:
    if arg.split()[:1] in (["watch"], ["pantau"]):
        await pr_watch_command(ui, arg.partition(" ")[2].strip())
    else:
        await pr_command(ui, arg)


@command("/edit")
async def cmd_edit(client: Any, ui: UI, arg: str) -> Any:
    return await edit_command(client, ui, arg)


@command("/run")
async def cmd_run(client: Any, ui: UI, arg: str) -> Any:
    await run_action_command(ui, arg)


@command("/paralel")
async def cmd_parallel(client: Any, ui: UI, arg: str) -> Any:
    await parallel_command(ui, arg)


@command("/worktree")
async def cmd_worktree(client: Any, ui: UI, arg: str) -> Any:
    await worktree_command(ui, arg)


@command("/limit")
async def cmd_limit(client: Any, ui: UI, arg: str) -> Any:
    await limit_command(ui, arg)


@command("/goal")
async def cmd_goal(client: Any, ui: UI, arg: str) -> Any:
    # Dikerjakan Claude Code sendiri; kita cuma menandai jawaban apa yang ditunggu lalu meneruskannya
    # lewat run_turn biasa (spinner, Esc, label /rewind ikut jalan). Jawabannya diterjemahkan di on_goal_reply.
    word = arg.lower()
    if not arg:
        ui.goal_cmd, ui.goal_why = "status", None
    elif word in GOAL_CLEAR_WORDS:
        ui.goal_cmd, ui.goal_why = "clear", None
        if ui.auto_running():  # Claude Code mengantre perintah sampai giliran yang sedang jalan selesai
            ui.interrupt_auto()
            console.print(T("[dim]⏹ Stopped the automatic turn first so /goal clear doesn't queue behind it.[/]",
                            "[dim]⏹ Giliran otomatis dihentikan dulu supaya /goal clear tidak mengantre di belakangnya.[/]"))
    else:
        if ui.goal:
            console.print(T(f"[yellow]🎯 Replacing the previous goal:[/] {rich_escape(ui.goal_cond(ui.goal.condition))} "
                            f"[dim]({ui.goal.stats(ui.cost_total)})[/]",
                            f"[yellow]🎯 Goal sebelumnya akan diganti:[/] {rich_escape(ui.goal_cond(ui.goal.condition))} "
                            f"[dim]({ui.goal.stats(ui.cost_total)})[/]"))
        mode = ui.args.mode
        if mode == "plan":
            console.print(T("[yellow]⚠ Plan mode: Claude can't edit files, so this goal may never be met "
                            "(the checker will keep rejecting until its limit).[/]",
                            "[yellow]⚠ Mode plan: Claude tidak bisa mengedit file, jadi goal ini mungkin tidak pernah "
                            "terpenuhi (pemeriksa akan menolak terus sampai batasnya).[/]"))
        elif mode in ("default", "acceptEdits"):
            what = (T("file edits & commands", "edit file & command") if mode == "default"
                    else T("commands (Bash etc.)", "command (Bash dll.)"))
            console.print(T(f"[yellow]⚠ {mode} mode: {what} not yet allowed still ask first, so the goal can "
                            "stop and wait for your answer — answer 2 (don't ask again) or use --yolo to go "
                            "hands-off.[/]",
                            f"[yellow]⚠ Mode {mode}: {what} yang belum diizinkan tetap ditanya dulu, jadi goal bisa "
                            "berhenti menunggu jawabanmu — jawab 2 (jangan tanya lagi) atau pakai --yolo kalau mau "
                            "lepas tangan.[/]"))
        ui.goal_cmd, ui.goal_why = "set", None
    return "forward"


def goal_status_row(ui: UI) -> str:
    g = ui.goal
    if not g:
        return T("(none)", "(tidak ada)")
    row = f"{rich_escape(clip(oneline(g.condition), 80))} · {g.checks} " + T("checks", "cek")
    if g.paused:
        row += T(f" · ⏸ paused ({g.pause_cause})", f" · ⏸ dijeda ({g.pause_cause})")
    return row + T(" · details: /goal", " · detail: /goal")


async def load_commands(client: ClaudeSDKClient, ui: UI) -> None:
    """Ambil daftar slash command dari Claude Code (bawaan + .claude/commands + skill) untuk Tab & /help."""
    try:
        info = await asyncio.wait_for(client.get_server_info(), 5) or {}
    except Exception:
        return
    for c in info.get("commands", []) or []:
        cmd = command_name(c.get("name") if isinstance(c, dict) else c)
        if cmd:
            desc = c.get("description", "") if isinstance(c, dict) else ""
            ui.prompt.commands.setdefault(cmd, str(desc or ""))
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
            console.print(T(f"[dim]✻ Model {alias} is now {want} (was {ui.args.model}).[/]",
                            f"[dim]✻ Model {alias} sekarang {want} (sebelumnya {ui.args.model}).[/]"))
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
        setting_sources=setting_sources(a),  # CLAUDE.md & .claude/settings*.json repo (+ ~/.claude: --user-settings)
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
    kwargs["add_dirs"] = [*kwargs.get("add_dirs", []), *ui.extra_dirs]  # /add-dir tetap berlaku saat menyambung ulang
    if getattr(ui, "gui", False):
        kwargs["include_partial_messages"] = True  # jawaban mengalir di browser saat ditulis
    if a.effort:
        kwargs["effort"] = a.effort
    if a.budget:
        kwargs["max_budget_usd"] = a.budget
    fork = getattr(ui, "fork_at", None)
    if resume_id and fork:  # /edit: cabang baru dari titik sebelum pesan yang diedit (percakapan aslinya utuh)
        kwargs["resume"], kwargs["fork_session"] = resume_id, True
        kwargs["resume_session_at"], kwargs["resume_drops_turn"] = fork
        ui.fork_at, ui.fork_used = None, True  # type: ignore[attr-defined]
    elif resume_id:
        kwargs["resume"] = resume_id  # lanjutkan percakapan yang sama (auto-recovery / --resume)
    elif continue_last:
        kwargs["continue_conversation"] = True
    return ClaudeAgentOptions(**kwargs)


def explain_error(e: Exception, buffer_mb: int) -> str:
    text = str(e) or type(e).__name__
    if "maximum buffer size" in text:
        return T(
            f"Tool output is too large for the buffer ({buffer_mb} MB), e.g. a very long file/log.\n"
            "  Tip: run again with a larger --buffer-mb, or ask Claude to read the "
            "file in parts / trim the output (e.g. `| tail -200`).",
            f"Output tool terlalu besar untuk buffer ({buffer_mb} MB), mis. file/log yang sangat panjang.\n"
            "  Tips: jalankan ulang dengan --buffer-mb lebih besar, atau minta Claude membaca "
            "file per bagian / memotong output (mis. `| tail -200`)."
        )
    return text


def compose(ui: UI, prompt: str) -> str:
    """Gabungkan output '!command' / catatan yang tertunda + lampiran @file ke pesan user."""
    check_memory_watch(ui)  # /memory edit tanpa menunggu editor: Claude diberi tahu kalau file-nya berubah
    prompt = ui.expand_mentions(prompt)
    prompt = ui.expand_attachments(prompt, getattr(ui, "mention_files", None))
    if ui.pending_context:
        # Teks user tetap di depan supaya judul sesi (/resume) = apa yang user ketik.
        prompt += T("\n\nAdditional context from the user:\n", "\n\nKonteks tambahan dari user:\n") + "\n\n".join(ui.pending_context)
        ui.pending_context.clear()
    return prompt




async def limit_command(ui: UI, arg: str) -> None:
    """/limit · /limit otomatis|manual|tanya · /limit batal · /limit sekarang"""
    word = arg.strip().lower()
    task = ui.limit_task
    waiting = bool(ui.limit_at) and task is not None and not task.done()
    if not word:
        console.print(T(f"[bold]On API limit:[/] {limit_word(ui.limit_mode)} [dim]({LIMIT_MODES[ui.limit_mode]})[/]",
                        f"[bold]Kalau kena limit API:[/] {ui.limit_mode} [dim]({LIMIT_MODES[ui.limit_mode]})[/]"))
        if waiting:
            console.print(T(f"[yellow]⏸ Waiting for the {rich_escape(ui.limit_kind)} to reset at {fmt_clock(ui.limit_at)}[/] "
                            f"[dim]({fmt_dur(ui.limit_at - time.time())} left) · "
                            + ("continues automatically on reset" if ui.limit_auto else "continue manually") + "[/]",
                            f"[yellow]⏸ Menunggu {rich_escape(ui.limit_kind)} reset {fmt_clock(ui.limit_at)}[/] "
                            f"[dim]({fmt_dur(ui.limit_at - time.time())} lagi) · "
                            + ("lanjut otomatis saat reset" if ui.limit_auto else "dilanjutkan manual") + "[/]"))
        for mode, desc in LIMIT_MODES.items():
            console.print(f"  [cyan]/limit {limit_word(mode)}[/] [dim]— {desc}[/]")
        console.print(T("  [cyan]/limit cancel[/] [dim]— stop waiting[/]   [cyan]/limit now[/] [dim]— try to continue "
                        "right now[/]",
                        "  [cyan]/limit batal[/] [dim]— berhenti menunggu[/]   [cyan]/limit sekarang[/] [dim]— coba lanjutkan "
                        "sekarang juga[/]"))
        return
    if word in LIMIT_ALIASES:
        mode = LIMIT_ALIASES[word]
        ui.limit_mode = mode
        save_pref("on_limit", mode)
        note = ""
        if waiting and mode != "tanya":
            ui.limit_auto = mode == "otomatis"
            note = (T(f" · Claude continues automatically on reset ({fmt_clock(ui.limit_at)})",
                      f" · Claude lanjut otomatis saat reset ({fmt_clock(ui.limit_at)})") if ui.limit_auto
                    else T(" · you'll be notified on reset", " · kamu diberi tahu saat reset"))
        console.print(T(f"[green]✓ On limit: {LIMIT_MODES[mode]}[/][dim]{note} · saved for next sessions[/]",
                        f"[green]✓ Kalau kena limit: {LIMIT_MODES[mode]}[/][dim]{note} · tersimpan untuk sesi berikutnya[/]"))
        return
    if word in ("batal", "stop", "off", "cancel"):
        if not waiting:
            console.print(T("[dim]Not waiting for a limit reset.[/]", "[dim]Tidak sedang menunggu limit reset.[/]"))
            return
        task.cancel()  # type: ignore[union-attr]
        ui.limit_task, ui.limit_at, ui.limit_auto = None, 0.0, False
        console.print(T("[dim]Stopped waiting for the limit reset. Type 'continue' anytime to try again.[/]",
                        "[dim]Berhenti menunggu limit reset. Ketik 'lanjutkan' kapan saja untuk mencoba lagi.[/]"))
        return
    if word in ("sekarang", "now", "lanjut", "continue"):
        if waiting:
            task.cancel()  # type: ignore[union-attr]
            ui.limit_task, ui.limit_at, ui.limit_auto = None, 0.0, False
        if ui.busy():
            console.print(T("[dim]Claude is already working; nothing to continue.[/]",
                            "[dim]Claude sedang bekerja; tidak perlu dilanjutkan.[/]"))
            return
        ui.prompt.queue.append(LIMIT_CONTINUE)
        ui.prompt.drain()
        return
    console.print(T("[yellow]/limit options:[/] auto · manual · ask · cancel · now",
                    "[yellow]Pilihan /limit:[/] otomatis · manual · tanya · batal · sekarang"))


def limit_word(mode: str) -> str:
    """Kata /limit untuk mode itu dalam bahasa sekarang (nilai yang disimpan tetap tanya/otomatis/manual)."""
    return T({"tanya": "ask", "otomatis": "auto"}.get(mode, mode), mode)
def open_with_system(path: Path) -> bool:
    """Buka file dengan aplikasi bawaan sistem (dipakai GUI: tidak ada terminal untuk editor teks)."""
    try:
        if WINDOWS:
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-t", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            return False
    except OSError:
        return False
    return True


def memory_target(ui: UI, files: list[dict[str, Any]], which: str) -> Path | None:
    w = which.strip().lower()
    if not w:
        return ui.repo / "CLAUDE.md"
    if w.isdigit():
        n = int(w)
        return files[n - 1]["path"] if 1 <= n <= len(files) else None
    return {"proyek": ui.repo / "CLAUDE.md", "project": ui.repo / "CLAUDE.md",
            "lokal": ui.repo / "CLAUDE.local.md", "local": ui.repo / "CLAUDE.local.md",
            "user": USER_CLAUDE_DIR / "CLAUDE.md"}.get(w)


async def memory_edit(ui: UI, files: list[dict[str, Any]], which: str) -> None:
    path = memory_target(ui, files, which)
    if path is None:
        console.print(T(f"[yellow]Choose a number 1–{len(files)}, or project · local · user[/] [dim](/memory for the list)[/]",
                        f"[yellow]Pilih nomor 1–{len(files)}, atau proyek · lokal · user[/] [dim](/memory untuk daftarnya)[/]"))
        return
    created = not path.exists()
    try:
        before = path.read_bytes() if not created else b""
        if created:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# {path.name}\n\n", encoding="utf-8")
            before = path.read_bytes()
    except OSError as e:
        console.print(f"[red]✗ {rich_escape(str(path))}: {rich_escape(str(e))}[/]")
        return
    shown = rich_escape(ui.rel(str(path)) if path.is_relative_to(ui.repo) else tilde(path))
    if getattr(ui, "gui", False):
        opened = open_with_system(path)
        console.print(T((f"[green]✓ Opened {shown} in this computer's text editor.[/]" if opened else
                         f"Memory file: [bold]{shown}[/]") +
                        " [dim]Save it, then send a message: Claude is told if the contents changed.[/]",
                        (f"[green]✓ {shown} dibuka di editor teks komputer ini.[/]" if opened else
                         f"File memori: [bold]{shown}[/]") +
                        " [dim]Simpan, lalu kirim pesan: Claude diberi tahu kalau isinya berubah.[/]"))
        ui.memory_watch = (path, before)  # type: ignore[attr-defined]
        return
    cmd = editor_command(path)
    if cmd is None:
        console.print(T(f"[yellow]No text editor found.[/] Set EDITOR (e.g. export EDITOR=nano), or open it yourself: {shown}",
                        f"[yellow]Tidak ada editor teks.[/] Set EDITOR (mis. export EDITOR=nano), atau buka sendiri: {shown}"))
        return
    argv, waits = cmd
    try:
        if waits:
            await asyncio.to_thread(subprocess.call, argv)
        else:
            subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        console.print(T(f"[red]✗ Couldn't open editor {rich_escape(argv[0])}: {rich_escape(str(e))}[/] "
                        "[dim](set EDITOR to another editor)[/]",
                        f"[red]✗ Editor {rich_escape(argv[0])} tidak bisa dibuka: {rich_escape(str(e))}[/] "
                        "[dim](set EDITOR ke editor lain)[/]"))
        return
    if not waits:
        console.print(T(f"[green]✓ Opened {shown} in the editor.[/] [dim]Save it, then send a message: Claude is told if "
                        "the contents changed.[/]",
                        f"[green]✓ {shown} dibuka di editor.[/] [dim]Simpan, lalu kirim pesan: Claude diberi tahu kalau "
                        "isinya berubah.[/]"))
        ui.memory_watch = (path, before)  # type: ignore[attr-defined]
        return
    memory_changed(ui, path, before, created)


def memory_changed(ui: UI, path: Path, before: bytes, created: bool = False) -> bool:
    """Setelah diedit: kalau isinya berubah, Claude diberi tahu di pesan berikutnya. File baru yang tidak diisi dihapus."""
    try:
        after = path.read_bytes()
    except OSError:
        return False
    shown = ui.rel(str(path)) if path.is_relative_to(ui.repo) else tilde(path)
    if after == before:
        if created:
            with contextlib.suppress(OSError):
                path.unlink()
        console.print(T(f"[dim]{rich_escape(shown)} unchanged.[/]", f"[dim]{rich_escape(shown)} tidak berubah.[/]"))
        return False
    console.print(T(f"[green]✓ {rich_escape(shown)} saved.[/] [dim]Claude reads the new contents with the next message.[/]",
                    f"[green]✓ {rich_escape(shown)} disimpan.[/] [dim]Claude membaca isi barunya di pesan berikutnya.[/]"))
    ui.pending_context.append(T(f"(The user changed the memory file {path}. Re-read that file and follow it from now on.)",
                                f"(User mengubah file memori {path}. Baca ulang file itu dan ikuti isinya mulai sekarang.)"))
    return True


def check_memory_watch(ui: Any) -> None:
    """GUI / editor yang tidak ditunggu: cek sekali sebelum pesan berikutnya dikirim."""
    watch = getattr(ui, "memory_watch", None)
    if watch:
        ui.memory_watch = None
        with contextlib.suppress(Exception):
            memory_changed(ui, *watch)


@command("/language")
async def cmd_language(client: Any, ui: UI, arg: str) -> Any:
    """/language [en|id]: interface language for the terminal and the GUI, remembered for next time."""
    code = lang_code(arg) if arg else None
    if not arg:
        console.print(T(f"Language: [bold]{LANGS[LANG]}[/]. Switch with /language en or /language id",
                        f"Bahasa: [bold]{LANGS[LANG]}[/]. Ganti dengan /language en atau /language id"))
        return None
    if code is None:
        console.print(T(f"[yellow]Unknown language: {rich_escape(arg)}.[/] Choose en (English) or id (Indonesian).",
                        f"[yellow]Bahasa tidak dikenal: {rich_escape(arg)}.[/] Pilih en (Inggris) atau id (Indonesia)."))
        return None
    set_lang(code)
    ui.language_changed()
    console.print(T(f"[green]✓ Language: {LANGS[code]}[/] [dim](remembered for next time)[/]",
                    f"[green]✓ Bahasa: {LANGS[code]}[/] [dim](diingat untuk berikutnya)[/]"))
    return None


@command("/memory")
async def cmd_memory(client: Any, ui: UI, arg: str) -> Any:
    word, _, rest = arg.partition(" ")
    w = word.lower()
    user = user_settings_enabled(ui.args)
    files = memory_files(ui.repo, user)
    if w in ("add", "tambah"):
        if rest.strip():
            ui.add_memory(rest.strip())
        else:
            console.print(T("[yellow]Write the note, e.g. /memory add use pytest, not unittest[/]",
                            "[yellow]Tulis catatannya, mis. /memory add pakai pytest, bukan unittest[/]"))
        return None
    if w in ("edit", "ubah", "buka", "open"):
        await memory_edit(ui, files, rest)
        return None
    if w:
        console.print(T("[yellow]/memory options:[/] (empty) list · edit [number|project|local|user] · add <note>",
                        "[yellow]Pilihan /memory:[/] (kosong) daftar · edit [nomor|proyek|lokal|user] · add <catatan>"))
        return None
    if files:
        console.print(T("[bold]Memory Claude reads in this folder:[/]", "[bold]Memori yang dibaca Claude di folder ini:[/]"))
        for i, f in enumerate(files, 1):
            p: Path = f["path"]
            try:
                n = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
            except OSError:
                n = 0
            shown = ui.rel(str(p)) if p.is_relative_to(ui.repo) else tilde(p)
            state = "" if f["loaded"] else T(" · [yellow]not loaded[/] [dim](enable with --user-settings)[/]",
                                             " · [yellow]tidak dimuat[/] [dim](aktifkan dengan --user-settings)[/]")
            console.print(T(f"  [bold]{i:>2}.[/] {rich_escape(shown)}  [dim]{f['label']} · {n} lines[/]{state}",
                            f"  [bold]{i:>2}.[/] {rich_escape(shown)}  [dim]{f['label']} · {n} baris[/]{state}"))
    else:
        console.print(T("No memory files (CLAUDE.md) for this folder yet.",
                        "Belum ada file memori (CLAUDE.md) untuk folder ini."))
    if not any(f["path"] == ui.repo / "CLAUDE.md" for f in files):
        console.print(T("[dim]/memory edit creates a new CLAUDE.md · # note adds one line[/]",
                        "[dim]/memory edit membuat CLAUDE.md baru · # catatan menambah satu baris[/]"))
    console.print(T("[dim]Open in editor: /memory edit [number] · add a note: /memory add <note> (or # note)[/]",
                    "[dim]Buka di editor: /memory edit [nomor] · tambah catatan: /memory add <catatan> (atau # catatan)[/]"))
    return None


@command("/statusline")
async def cmd_statusline(client: Any, ui: UI, arg: str) -> Any:
    word = arg.strip()
    if getattr(ui, "gui", False) and word:
        console.print(T("[dim]Note: the status line only shows in the terminal (saved for the next terminal session).[/]",
                        "[dim]Catatan: status line hanya tampil di terminal (disimpan untuk sesi terminal berikutnya).[/]"))
    if not word:
        cur = statusline_setting(ui.args)
        if cur:
            console.print(T(f"[bold]Status line:[/] {rich_escape(cur[0])} [dim](from {cur[1]})[/]",
                            f"[bold]Status line:[/] {rich_escape(cur[0])} [dim](dari {cur[1]})[/]"))
            sl = getattr(ui, "statusline", None)
            if sl is not None and sl.error:
                console.print(f"  [red]✗ {rich_escape(sl.error)}[/]")
            elif sl is not None and sl.text:
                console.print(Text.assemble(T("  showing: ", "  tampil: "), Text.from_ansi(sl.text)))
        else:
            console.print(T("No status line yet.", "Belum ada status line."))
        console.print(T("[dim]Set: /statusline <command> · turn off: /statusline off · the command receives session info "
                        "as JSON on stdin (model, cwd, cost.total_cost_usd, context_window.used_percentage, …) and "
                        "the first line of its output shows below the prompt, e.g.\n"
                        "  /statusline jq -r '\"\\(.model.display_name) · $\\(.cost.total_cost_usd)\"'[/]",
                        "[dim]Atur: /statusline <command> · matikan: /statusline off · command-nya menerima info sesi "
                        "sebagai JSON di stdin (model, cwd, cost.total_cost_usd, context_window.used_percentage, …) dan "
                        "baris pertama output-nya tampil di bawah prompt, mis.\n"
                        "  /statusline jq -r '\"\\(.model.display_name) · $\\(.cost.total_cost_usd)\"'[/]"))
        return None
    if word.lower() in ("off", "hapus", "mati", "reset", "remove"):
        save_pref("statusline", None)
        cur = statusline_setting(ui.args)
        ui.statusline = StatusLine(cur[0], ui.repo) if cur else None
        console.print(T("[green]✓ Status line turned off[/]", "[green]✓ Status line dimatikan[/]")
                      + (T(f" [dim](now using {cur[1]})[/]", f" [dim](sekarang memakai {cur[1]})[/]") if cur else ""))
        return None
    save_pref("statusline", word)
    ui.statusline = StatusLine(word, ui.repo)
    console.print(T(f"[green]✓ Status line set:[/] {rich_escape(word)} [dim](saved; shows below the prompt, "
                    "refreshed every few seconds)[/]",
                    f"[green]✓ Status line diatur:[/] {rich_escape(word)} [dim](tersimpan; tampil di bawah prompt, "
                    "diperbarui tiap beberapa detik)[/]"))
    return None


@command("/vim")
async def cmd_vim(client: Any, ui: UI, arg: str) -> Any:
    word = arg.strip().lower()
    if getattr(ui, "gui", False):
        console.print(T("[dim]Vim mode is only for the terminal input box.[/]",
                        "[dim]Mode vim hanya untuk kolom ketik di terminal.[/]"))
        return None
    if word in ("on", "nyala", "1"):
        on = True
    elif word in ("off", "mati", "0"):
        on = False
    elif not word:
        on = not vim_enabled()
    else:
        console.print(T("[yellow]/vim options:[/] on · off (no argument = toggle)",
                        "[yellow]Pilihan /vim:[/] on · off (tanpa argumen = ganti)"))
        return None
    save_pref("vim", on)
    ui.prompt.set_vim(on)
    console.print(T("[green]✓ Vim mode on[/] [dim](Esc = NORMAL mode, i = INSERT; Esc in NORMAL mode or Ctrl+C "
                    "stops Claude; saved for next sessions)[/]",
                    "[green]✓ Mode vim nyala[/] [dim](Esc = mode NORMAL, i = INSERT; Esc di mode NORMAL atau Ctrl+C "
                    "menghentikan Claude; tersimpan untuk sesi berikutnya)[/]") if on else
                  T("[green]✓ Vim mode off[/] [dim](back to normal keys)[/]",
                    "[green]✓ Mode vim mati[/] [dim](kembali ke tombol biasa)[/]"))
    return None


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
            if getattr(ui, "fork_used", False) and resume_id:  # /edit ditolak mesin: lanjutkan percakapannya biasa
                ui.fork_used = False  # type: ignore[attr-defined]
                console.print(T(f"[yellow]⚠ Couldn't take the conversation back to that point ({rich_escape(clip(str(e), 160))}); "
                                "continuing as usual.[/]",
                                f"[yellow]⚠ Percakapan tidak bisa dikembalikan ke titik itu ({rich_escape(clip(str(e), 160))}); "
                                "dilanjutkan seperti biasa.[/]"))
                return ("resume", resume_id)
            LOG.error("mesin gagal start: %s: %s", type(e).__name__, e)
            raise StartFailed(str(e) or type(e).__name__) from e
        ui.fork_used = False  # type: ignore[attr-defined]
        LOG.info("mesin tersambung%s", f" (lanjut percakapan {resume_id})" if resume_id else
                 " (lanjut percakapan terakhir)" if continue_last else "")
        ui.attach(client)
        reader = asyncio.ensure_future(pump(client, ui))
        await load_commands(client, ui)

        # Goal (/goal) hidup di proses Claude Code: dipulihkan saat --resume/-c dan saat sambung ulang
        # ke sesi yang sama; hilang kalau proses baru dimulai tanpa sesi.
        if ui.goal and not resume_id:
            console.print(T(f"[yellow]🎯 Goal lost because the Claude process restarted without a session:[/] "
                            f"{rich_escape(ui.goal_cond(ui.goal.condition))} [dim]· run /goal again if you still need it[/]",
                            f"[yellow]🎯 Goal hilang karena proses Claude dimulai ulang tanpa sesi:[/] "
                            f"{rich_escape(ui.goal_cond(ui.goal.condition))} [dim]· jalankan /goal lagi kalau masih perlu[/]"))
            ui.goal = None
        elif resume_id or continue_last:
            try:
                await goal_check(client, ui, "recovered" if ui.goal else "startup")
            except WrongAuthSource:
                raise
            except Exception as e:
                ui.spin_stop()
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{explain_error(e, ui.args.buffer_mb)}")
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
                piped = getattr(ui.args, "stdin_text", "")
                if piped:  # `git diff | claude-code-mini -p "review"`: isi pipe ikut dikirim di belakang prompt
                    cut = len(piped) > STDIN_MAX
                    piped = piped[:STDIN_MAX] + (T("\n…(truncated)…", "\n…(dipotong)…") if cut else "")
                    console.print(T(f"[dim]  ⎿ Piped input attached ({len(piped.splitlines())} lines"
                                    + (", truncated" if cut else "") + ")[/]",
                                    f"[dim]  ⎿ Input dari pipe dilampirkan ({len(piped.splitlines())} baris"
                                    + (", dipotong" if cut else "") + ")[/]"))
                    to_send += T(f"\n\nPiped input (stdin):\n<stdin>\n{piped.rstrip()}\n</stdin>",
                                 f"\n\nInput dari pipe (stdin):\n<stdin>\n{piped.rstrip()}\n</stdin>")
            await run_turn(client, ui, to_send, raw)
            await print_limit_retry(client, ui)
            main_result, main_interrupted = ui.last_result, ui.interrupted  # dicek ulang di bawah untuk exit code
            await goal_after_turn(client, ui)
            await wait_background(ui)
            if (ui.goal and not ui.goal.paused and not ui.cli_busy and ui.last_result is not None
                    and ui.last_result.num_turns > 0):  # ada giliran yang dinilai -> pastikan statusnya
                await goal_check(client, ui, "print")
            if ui.goal:  # belum selesai (dijeda / batas cek): beri tahu cara melanjutkan + exit code khusus
                console.print(T(f"[yellow]⏸ Goal not finished (paused):[/] {rich_escape(ui.goal_cond(ui.goal.condition))}",
                                f"[yellow]⏸ Goal belum selesai (dijeda):[/] {rich_escape(ui.goal_cond(ui.goal.condition))}"))
                if ui.session_id:
                    console.print(T("[dim]Continue with:[/]", "[dim]Lanjutkan dengan:[/]"))
                    console.print(f"  {self_command()} {quote_arg(str(ui.repo))} --resume {ui.session_id}", soft_wrap=True)
                ui.exit_code = 3
            elif ui.goal_refused or ui.goal_failed:  # ditolak / dihapus setelah error: jangan terlihat seperti sukses
                ui.exit_code = 3
            elif main_interrupted:  # Ctrl+C = 130; izin yang tak bisa ditanyakan (tanpa terminal) = gagal biasa
                ui.exit_code = 1 if ui.perm_unanswerable else 130
            elif main_result is not None and (main_result.is_error or main_result.subtype != "success"):
                ui.exit_code = 1  # error / budget habis: jangan terlihat sukses di script & CI
            elif ui.pump_error is not None:  # mesin Claude mati saat menunggu tugas background
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{explain_error(ui.pump_error, ui.args.buffer_mb)}")  # type: ignore[arg-type]
                ui.exit_code = 1
            elif getattr(ui, "auto_failed", False) or getattr(ui, "bg_timed_out", False):
                ui.exit_code = 1  # tanggapan otomatis gagal / tugas background tidak selesai: bukan sukses
            return "exit"

        prefill = getattr(ui, "next_prefill", "") or ""  # /edit: teks pesan yang diedit siap diubah
        ui.next_prefill = ""  # type: ignore[attr-defined]
        if prefill and getattr(ui, "gui", False):
            ui.hub.emit("prefill", {"text": prefill})
            prefill = ""
        while True:
            try:
                prompt = await ui.prompt.read(prefill)
            except EOFError:
                if ui.exit_confirmed or confirm_drop_tasks(ui, T("exiting", "keluar")):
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
                console.print(T("[dim](press Ctrl+C again to exit"
                                + (f" — {n} background tasks will stop too" if n else "") + ")[/]",
                                "[dim](tekan Ctrl+C sekali lagi untuk keluar"
                                + (f" — {n} tugas background akan ikut berhenti" if n else "") + ")[/]"))
                continue
            except WrongAuthSource:
                raise
            except Exception as e:  # mesin Claude mati saat user di prompt (dilempar lewat prompt.abort)
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{explain_error(e, ui.args.buffer_mb)}")
                return "recover"
            prefill = ""
            if ui.pump_error is not None:
                if isinstance(ui.pump_error, WrongAuthSource):
                    raise ui.pump_error
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{explain_error(ui.pump_error, ui.args.buffer_mb)}")  # type: ignore[arg-type]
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
                    console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{explain_error(e, ui.args.buffer_mb)}")
                    return "recover"
            if prompt.startswith("/"):
                if prompt.lower().split() in [["/goal", w] for w in GOAL_CLEAR_ALIASES]:
                    prompt = "/goal clear"  # padanan Indonesia -> kata yang dimengerti Claude Code
                try:
                    action = await handle_command(prompt, client, ui)
                except WrongAuthSource:
                    raise
                except Exception as e:  # mesin menolak (/mode, /model) atau argumen yang aneh: sesi tetap jalan
                    console.print(T(f"[red]✗ {rich_escape(prompt.split()[0])} failed: "
                                    f"{rich_escape(clip(oneline(str(e) or type(e).__name__), 300))}[/]",
                                    f"[red]✗ {rich_escape(prompt.split()[0])} gagal: "
                                    f"{rich_escape(clip(oneline(str(e) or type(e).__name__), 300))}[/]"))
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
                    console.print(T(f"[red]✗ Couldn't prepare the message: {rich_escape(str(e) or type(e).__name__)}[/]",
                                    f"[red]✗ Pesan tidak bisa disiapkan: {rich_escape(str(e) or type(e).__name__)}[/]"))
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
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{explain_error(e, ui.args.buffer_mb)}")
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
            console.print(T(f"[dim]⏹ {n} background tasks stopped because the Claude process closed.[/]",
                            f"[dim]⏹ {n} tugas background dihentikan karena proses Claude ditutup.[/]"))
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


@localized
def _gui_shortcuts_text() -> None:
    global GUI_SHORTCUTS_TEXT
    GUI_SHORTCUTS_TEXT = T("""\
[bold]In the GUI:[/]
  [cyan]Enter[/] send · [cyan]Shift+Enter[/] new line · [cyan]Esc[/] stop Claude · [cyan]Shift+Tab[/] switch permission mode
  [cyan]![/][dim]command[/], [cyan]@[/][dim]path[/], [cyan]#[/][dim] note[/], /command: same as in the terminal ([cyan]Tab[/] completes / and @)
  While Claude works: plain messages are read after the current step; /commands, !commands, # notes are queued
  (↑ in an empty box = last message) · permission prompts: click a button or press 1/2/3
[bold]Copy:[/] copy buttons on code blocks, on Claude's answers and on command (Bash) cards · or type
  [cyan]/copy[/] (last answer) / [cyan]/copy 2[/] (code block number 2)
[bold]History:[/] conversations in this folder are listed in the left sidebar; click one to continue it ·
  [cyan]+ New[/] = new conversation · search box above the list · ✎ rename · 🗑 delete (hover an item) ·
  hide/show: the panel button at the top left, or [cyan]Ctrl+B[/] (⌘B on Mac)
[bold]Attachments:[/] the 📎 button, drag files onto the page, or paste an image ([cyan]Ctrl+V[/]); Claude reads them with Read
[bold]Notifications:[/] the 🔔 button at the bottom: a sound + notification when Claude finishes or asks for permission while this tab is in the background
[bold]Claude asks:[/] click an option (keys 1-9), type your own answer under Other, or Let Claude decide
[bold]Theme:[/] the moon/sun button in the top bar: dark, light, or follow the system · images in messages can be clicked to enlarge
[bold]Effort:[/] the Effort setting in the bottom bar (or [cyan]/effort high[/]) · [cyan]/export[/] saves the conversation to a Markdown file
[bold]Background tasks:[/] progress shows at the bottom · [cyan]/tasks[/] details & logs · [cyan]/stop 2[/] stop one
[bold]Goal:[/] [cyan]/goal[/] [dim]condition[/] keeps working until it is met · [cyan]/goal[/] status · [cyan]/goal clear[/] cancel
[bold]Changes (git):[/] the ⎇ branch button in the top bar or [cyan]Ctrl+Shift+G[/]: diff of the last turn / uncommitted / branch ·
  click a line number to reference it in your message · Commit button (Claude writes the message) and Create PR · an "N files changed" card after each turn
[bold]Parallel conversations:[/] [cyan]+ New[/] or clicking history while Claude is still working = a new conversation next to it; the
  running one is not stopped · switch via the [cyan]Running[/] list in the sidebar (the number on the sidebar button) · ✕ = close
[bold]Project actions:[/] the ▶ Actions button in the bottom bar (scripts from .claude-code-mini.json / t3.json) or [cyan]/run[/]
[bold]Long pastes:[/] text ≥ 32 KB becomes a .txt attachment automatically · [cyan]Ctrl+Shift+V[/] = paste inline
""", """\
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
[bold]Tema:[/] tombol bulan/matahari di bar atas: gelap, terang, atau ikuti sistem · gambar di pesan bisa diklik untuk diperbesar
[bold]Effort:[/] pilihan Effort di bar bawah (atau [cyan]/effort high[/]) · [cyan]/export[/] simpan percakapan ke file Markdown
[bold]Tugas background:[/] progres tampil di bawah · [cyan]/tasks[/] detail & log · [cyan]/stop 2[/] hentikan
[bold]Goal:[/] [cyan]/goal[/] [dim]kondisi[/] kerja terus sampai terpenuhi · [cyan]/goal[/] status · [cyan]/goal clear[/] batal
[bold]Perubahan (git):[/] tombol ⎇ branch di bar atas atau [cyan]Ctrl+Shift+G[/]: diff giliran terakhir / belum masuk commit / branch ·
  klik nomor baris untuk merujuknya di pesan · tombol Commit (pesan ditulis Claude) dan Buat PR · kartu "N file berubah" tiap giliran
[bold]Percakapan paralel:[/] [cyan]+ Baru[/] atau klik riwayat saat Claude masih bekerja = percakapan baru di sebelahnya, yang
  sedang jalan tidak dihentikan · pindah lewat daftar [cyan]Sedang berjalan[/] di sidebar (angka di tombol Riwayat) · ✕ = tutup
[bold]Aksi proyek:[/] tombol ▶ Aksi di bar bawah (script dari .claude-code-mini.json / t3.json) atau [cyan]/run[/]
[bold]Tempelan panjang:[/] teks ≥ 32 KB otomatis jadi lampiran .txt · [cyan]Ctrl+Shift+V[/] = tempel langsung
""")


# Huruf Geist & Geist Mono (Vercel, SIL Open Font License 1.1), variabel, dipangkas ke Latin + simbol UI.
# Disajikan server GUI di /font/<nama>.woff2 supaya GUI tetap jalan tanpa internet.
GUI_FONTS = {
    "geist": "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",
    "geist-mono": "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",
}


GUI_HTML = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>claude-code-mini</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns=%22http://www.w3.org/2000/svg%22%20viewBox=%220%200%20512%20512%22%20role=%22img%22%20aria-label=%22claude-code-mini%22%3E%3Crect%20x=%224%22%20y=%224%22%20width=%22504%22%20height=%22504%22%20rx=%22112%22%20fill=%22%23181818%22%20stroke=%22%23313131%22%20stroke-width=%228%22/%3E%3Cg%20transform=%22translate%2851.2%2051.2%29%20scale%281.6%29%22%3E%3Cmask%20id=%22ca%22%20maskUnits=%22userSpaceOnUse%22%20x=%220%22%20y=%220%22%20width=%22256%22%20height=%22256%22%3E%3Crect%20width=%22256%22%20height=%22256%22%20fill=%22%23fff%22/%3E%3Cg%20fill=%22%23000%22%3E%3Ccircle%20cx=%22128%22%20cy=%2243.2%22%20r=%2217%22/%3E%3Ccircle%20cx=%22201.4%22%20cy=%22170.4%22%20r=%2217%22/%3E%3Ccircle%20cx=%2254.6%22%20cy=%22170.4%22%20r=%2217%22/%3E%3C/g%3E%3Cpath%20d=%22M252%20128A124%2030%200%200%201%204%20128%22%20fill=%22none%22%20stroke=%22%23000%22%20stroke-width=%2223%22/%3E%3C/mask%3E%3Cmask%20id=%22cb%22%20maskUnits=%22userSpaceOnUse%22%20x=%220%22%20y=%220%22%20width=%22256%22%20height=%22256%22%3E%3Crect%20width=%22256%22%20height=%22256%22%20fill=%22%23fff%22/%3E%3Cg%20transform=%22translate%28128%20128%29%20scale%280.8%29%20translate%28-128%20-128%29%22%20fill=%22none%22%20stroke=%22%23000%22%20stroke-width=%2230%22%3E%3Cellipse%20cx=%22128%22%20cy=%22128%22%20rx=%22106%22%20ry=%2240%22%20transform=%22rotate%2890%20128%20128%29%22/%3E%3Cellipse%20cx=%22128%22%20cy=%22128%22%20rx=%22106%22%20ry=%2240%22%20transform=%22rotate%2830%20128%20128%29%22/%3E%3Cellipse%20cx=%22128%22%20cy=%22128%22%20rx=%22106%22%20ry=%2240%22%20transform=%22rotate%28150%20128%20128%29%22/%3E%3C/g%3E%3Cg%20fill=%22%23000%22%3E%3Ccircle%20cx=%22128%22%20cy=%22128%22%20r=%2225%22/%3E%3Ccircle%20cx=%22128%22%20cy=%2243.2%22%20r=%2217%22/%3E%3Ccircle%20cx=%22201.4%22%20cy=%22170.4%22%20r=%2217%22/%3E%3Ccircle%20cx=%2254.6%22%20cy=%22170.4%22%20r=%2217%22/%3E%3C/g%3E%3C/mask%3E%3Cg%20mask=%22url%28%23cb%29%22%3E%3Cpath%20d=%22M252%20128A124%2030%200%200%200%204%20128%22%20fill=%22none%22%20stroke=%22%238AB4FF%22%20stroke-width=%2211%22%20stroke-linecap=%22round%22/%3E%3C/g%3E%3Cg%20mask=%22url%28%23ca%29%22%3E%3Cg%20transform=%22translate%28128%20128%29%20scale%280.8%29%20translate%28-128%20-128%29%22%20fill=%22none%22%20stroke=%22%23EDEDED%22%20stroke-width=%2215%22%3E%3Cellipse%20cx=%22128%22%20cy=%22128%22%20rx=%22106%22%20ry=%2240%22%20transform=%22rotate%2890%20128%20128%29%22/%3E%3Cellipse%20cx=%22128%22%20cy=%22128%22%20rx=%22106%22%20ry=%2240%22%20transform=%22rotate%2830%20128%20128%29%22/%3E%3Cellipse%20cx=%22128%22%20cy=%22128%22%20rx=%22106%22%20ry=%2240%22%20transform=%22rotate%28150%20128%20128%29%22/%3E%3C/g%3E%3C/g%3E%3Cg%20fill=%22%238AB4FF%22%3E%3Ccircle%20cx=%22128%22%20cy=%22128%22%20r=%2219%22/%3E%3Ccircle%20cx=%22128%22%20cy=%2243.2%22%20r=%2211%22/%3E%3Ccircle%20cx=%22201.4%22%20cy=%22170.4%22%20r=%2211%22/%3E%3Ccircle%20cx=%2254.6%22%20cy=%22170.4%22%20r=%2211%22/%3E%3C/g%3E%3Cpath%20d=%22M252%20128A124%2030%200%200%201%204%20128%22%20fill=%22none%22%20stroke=%22%238AB4FF%22%20stroke-width=%2211%22%20stroke-linecap=%22round%22/%3E%3C/g%3E%3C/svg%3E">
<script nonce="__CCM_NONCE__">(function(){var T=window.CCM_THEMES={dark:["dark","neon"],midnight:["dark","flat"],synthwave:["dark","neon"],aurora:["dark","neon"],contrast:["dark","flat"],light:["light","flat"],paper:["light","flat"]};function g(k){try{return localStorage.getItem(k)}catch(e){return null}}window.ccmTheme=function(m){var t=m;if(t==="auto"){var s=matchMedia("(prefers-color-scheme: light)").matches?"light":"dark";t=g("ccmini.theme."+s);if(!T[t]||T[t][0]!==s)t=s}if(!T[t])t="dark";var d=document.documentElement;d.dataset.theme=t;d.dataset.fx=T[t][1];return t};window.ccmTheme(g("ccmini.theme")||"dark")})();</script>
<style>
/* Sistem desain: aturan Part B dari github.com/imransetiadi/ai-design-skills (landing-page-design).
   Huruf Geist (satu keluarga; Geist Mono hanya untuk kode/data), skala teks Tailwind dengan gaya bernama,
   spasi 2/4/8/12/16/24/32/40/48/64, radius Tailwind (+ rumus radius bertumpuk), border selalu keliling, ikon
   Phosphor, gerak cubic-bezier(0.22,1,0.36,1) hanya pada transform/opacity.
   Tema gelap (bawaan) = "neon luar angkasa": latar ruang angkasa biru-hitam dengan bintang dan nebula, aksen biru
   neon yang berpendar (glow) pada fokus, tombol utama, dan elemen aktif. Tema terang tetap datar. */
@font-face { font-family: "Geist"; src: url("/font/geist.woff2") format("woff2"); font-weight: 100 900; font-style: normal; font-display: swap; }
@font-face { font-family: "Geist Mono"; src: url("/font/geist-mono.woff2") format("woff2"); font-weight: 100 900; font-style: normal; font-display: swap; }
:root {
  color-scheme: dark;
  /* luar angkasa: biru-hitam pekat, panel biru malam; semua teks lolos kontras WCAG AA di atas --raised */
  --bg:#02040C; --panel:#091127; --raised:#0E1A38; --hover:#14244B; --active:#1A2F5E; --code:#050B1D;
  --glass:rgba(5,10,28,.72);
  --text:#E8F3FF; --muted:#9DB4D9; --faint:#8399C2;
  --border:rgba(77,170,255,.16); --border2:rgba(77,170,255,.30);
  --accent:#38BDFF; --accent-soft:rgba(56,189,255,.14); --accent-line:rgba(56,189,255,.62);
  --primary:#2BA6FF; --primary-fg:#00101F;
  --ok:#34F5C5; --err:#FF5C8A; --warn:#FFC857; --link:#6FD0FF;
  --hero-from:#9AF6FF; --hero-to:#5B7CFF;
  /* neon effects (themes with data-fx="neon"): glow colour as "r,g,b" so each rule picks its own alpha, the glass
     panels, the primary-button gradient and the sky behind the page. A neon theme only has to redefine these. */
  --fx:56,189,255; --fx-hi:120,220,255; --fx2:91,124,255; --fx-b:43,166,255; --fx-link:111,208,255;
  --fx-panel:9,17,39; --fx-raised:14,26,56; --fx-side:6,12,30; --fx-code:#BFE8FF;
  --fx-grad:linear-gradient(135deg, #22E6FF 0%, #2BA6FF 45%, #5B7CFF 100%);
  --fx-sky:
    radial-gradient(1100px 620px at 88% -12%, rgba(56,120,255,.22), transparent 62%),
    radial-gradient(900px 560px at -8% 108%, rgba(34,230,255,.12), transparent 60%),
    radial-gradient(700px 420px at 50% 120%, rgba(150,100,255,.10), transparent 65%),
    radial-gradient(ellipse at 50% 40%, #060D24 0%, #02040C 72%);
  --dim:.72;  /* opacity of dim text (.d); light themes need more to stay at 4.5:1 */
  --shadow:0 16px 48px rgba(0,0,0,.65), 0 0 32px rgba(var(--fx),.08);
  --glow:0 0 0 1px rgba(var(--fx),.40), 0 0 16px rgba(var(--fx),.40), 0 0 40px rgba(var(--fx),.16);
  --glow-soft:0 0 0 1px rgba(var(--fx),.22), 0 0 20px rgba(var(--fx),.14);
  --c0:#E8F3FF; --c1:#FF5C8A; --c2:#34F5C5; --c3:#FFC857; --c4:#38BDFF; --c5:#B794FF; --c6:#22E6FF; --c7:#9DB4D9; --c8:#6F84AD; --c9:#FF8FB0; --c10:#7DFADB; --c11:#FFE08A; --c12:#8AD8FF; --c13:#D2BDFF; --c14:#8AF3FF; --c15:#FFFFFF;
  --sans: "Geist", ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: "Geist Mono", ui-monospace, "SF Mono", SFMono-Regular, Menlo, "Cascadia Mono", Consolas, "Liberation Mono", monospace;
  --ease: cubic-bezier(0.22, 1, 0.36, 1);
  --t-ui: 300ms var(--ease);     /* warna & opacity saat hover (min 200ms) */
  --t-move: 500ms var(--ease);   /* posisi & tata letak */
}
:root[data-theme="light"] {
  color-scheme: light;
  --bg:#FFFFFF; --panel:#FAFAFA; --raised:#F4F4F5; --hover:#EBEBEC; --active:#E2E2E4; --code:#F7F7F5;
  --glass:rgba(255,255,255,.86);
  --text:#0A0A0A; --muted:#52525B; --faint:#6B6B73;
  --border:rgba(0,0,0,.08); --border2:rgba(0,0,0,.14);
  --accent:#1D4ED8; --accent-soft:rgba(29,78,216,.08); --accent-line:rgba(29,78,216,.5);
  --primary:#0A0A0A; --primary-fg:#FFFFFF;
  --ok:#166534; --err:#B91C1C; --warn:#92400E; --link:#1D4ED8;
  --hero-from:#000000; --hero-to:#666666;
  --shadow:0 12px 32px rgba(0,0,0,.12);
  --glow:none; --glow-soft:none; --dim:.86;
  --c0:#0A0A0A; --c1:#DC2626; --c2:#15803D; --c3:#B45309; --c4:#2563EB; --c5:#7E22CE; --c6:#0E7490; --c7:#52525B; --c8:#8A8A93; --c9:#EF4444; --c10:#16A34A; --c11:#CA8A04; --c12:#3B82F6; --c13:#9333EA; --c14:#0891B2; --c15:#0A0A0A;
}
/* ---------------------------------------------------------------- more themes (picked from the theme menu in the top bar)
   A theme is a set of colour tokens; data-fx on <html> says whether the neon effects (starry sky, glow, glass) apply.
   Every text colour is checked against --raised and --bg for WCAG AA (4.5:1). */
/* Midnight: flat neutral dark, no stars and no glow, for long sessions or when the neon is too much */
:root[data-theme="midnight"] {
  color-scheme: dark;
  --bg:#0A0A0B; --panel:#111113; --raised:#18181B; --hover:#222226; --active:#2C2C31; --code:#0F0F11;
  --glass:rgba(10,10,11,.82);
  --text:#EDEDEF; --muted:#A1A1AA; --faint:#8E8E98;
  --border:rgba(255,255,255,.09); --border2:rgba(255,255,255,.17);
  --accent:#8AB4FF; --accent-soft:rgba(138,180,255,.12); --accent-line:rgba(138,180,255,.5);
  --primary:#EDEDEF; --primary-fg:#0A0A0B;
  --ok:#4ADE80; --err:#F87171; --warn:#FBBF24; --link:#8AB4FF;
  --hero-from:#FFFFFF; --hero-to:#8E8E98;
  --shadow:0 16px 48px rgba(0,0,0,.6);
  --glow:none; --glow-soft:none; --dim:.76;
  --c0:#EDEDEF; --c1:#F87171; --c2:#4ADE80; --c3:#FBBF24; --c4:#8AB4FF; --c5:#C4A7FF; --c6:#67E8F9; --c7:#A1A1AA; --c8:#8E8E98; --c9:#FCA5A5; --c10:#86EFAC; --c11:#FDE68A; --c12:#BFD4FF; --c13:#DDD0FF; --c14:#A5F3FC; --c15:#FFFFFF;
}
/* Synthwave: neon again, in sunset pink and violet over a deep purple night */
:root[data-theme="synthwave"] {
  color-scheme: dark;
  --bg:#0B0416; --panel:#160A2A; --raised:#1F0F3A; --hover:#2B1650; --active:#381D66; --code:#0E061C;
  --glass:rgba(14,6,28,.72);
  --text:#F7ECFF; --muted:#C7AEE2; --faint:#AC90CC;
  --border:rgba(255,110,220,.16); --border2:rgba(255,110,220,.30);
  --accent:#FF6AD5; --accent-soft:rgba(255,106,213,.14); --accent-line:rgba(255,106,213,.62);
  --primary:#FF6AD5; --primary-fg:#1A0320;
  --ok:#5CFFC8; --err:#FF6B88; --warn:#FFD166; --link:#FF9CE3;
  --hero-from:#FFB3EC; --hero-to:#8F7DFF;
  --fx:255,106,213; --fx-hi:255,170,235; --fx2:124,108,255; --fx-b:255,106,213; --fx-link:255,156,227;
  --fx-panel:22,10,42; --fx-raised:31,15,58; --fx-side:14,6,28; --fx-code:#FFD0F3;
  --fx-grad:linear-gradient(135deg, #FFB86B 0%, #FF6AD5 48%, #8F7DFF 100%);
  --fx-sky:
    radial-gradient(1100px 620px at 88% -12%, rgba(255,80,200,.22), transparent 62%),
    radial-gradient(900px 560px at -8% 108%, rgba(124,108,255,.18), transparent 60%),
    radial-gradient(700px 420px at 50% 120%, rgba(255,150,80,.12), transparent 65%),
    radial-gradient(ellipse at 50% 40%, #150830 0%, #0B0416 72%);
  --c0:#F7ECFF; --c1:#FF6B88; --c2:#5CFFC8; --c3:#FFD166; --c4:#8F9BFF; --c5:#FF6AD5; --c6:#6FE8FF; --c7:#C7AEE2; --c8:#9C82BC; --c9:#FF9DB1; --c10:#9DFFE0; --c11:#FFE39A; --c12:#B8C0FF; --c13:#FFA6E8; --c14:#A8F2FF; --c15:#FFFFFF;
}
/* Aurora: neon in northern-lights green and teal over a polar night */
:root[data-theme="aurora"] {
  color-scheme: dark;
  --bg:#020A0C; --panel:#071A1C; --raised:#0B2628; --hover:#103436; --active:#154346; --code:#041113;
  --glass:rgba(3,14,16,.72);
  --text:#E6FFF8; --muted:#9CCFC4; --faint:#82B6AB;
  --border:rgba(60,240,190,.16); --border2:rgba(60,240,190,.30);
  --accent:#3CF0BE; --accent-soft:rgba(60,240,190,.14); --accent-line:rgba(60,240,190,.6);
  --primary:#2FE0B0; --primary-fg:#00140F;
  --ok:#7CFF9B; --err:#FF6B8B; --warn:#FFD166; --link:#7AF5D6;
  --hero-from:#B5FFE9; --hero-to:#4FA8FF;
  --fx:60,240,190; --fx-hi:150,255,225; --fx2:79,168,255; --fx-b:47,224,176; --fx-link:122,245,214;
  --fx-panel:7,26,28; --fx-raised:11,38,40; --fx-side:4,17,19; --fx-code:#C6FFEE;
  --fx-grad:linear-gradient(135deg, #B5FF7A 0%, #3CF0BE 45%, #4FA8FF 100%);
  --fx-sky:
    radial-gradient(1200px 520px at 80% -10%, rgba(60,240,190,.20), transparent 62%),
    radial-gradient(900px 480px at 10% -6%, rgba(120,100,255,.14), transparent 60%),
    radial-gradient(800px 460px at 40% 115%, rgba(79,168,255,.10), transparent 65%),
    radial-gradient(ellipse at 50% 40%, #051A1C 0%, #020A0C 72%);
  --c0:#E6FFF8; --c1:#FF6B8B; --c2:#7CFF9B; --c3:#FFD166; --c4:#6FB6FF; --c5:#C3A6FF; --c6:#3CF0BE; --c7:#9CCFC4; --c8:#74A69B; --c9:#FF9DB1; --c10:#B0FFC2; --c11:#FFE39A; --c12:#A6D2FF; --c13:#DCCBFF; --c14:#9BFAE0; --c15:#FFFFFF;
}
/* High contrast: black and white with a yellow accent and solid borders, for low vision or a washed-out screen */
:root[data-theme="contrast"] {
  color-scheme: dark;
  --bg:#000000; --panel:#000000; --raised:#0D0D0D; --hover:#262626; --active:#333333; --code:#000000;
  --glass:#000000;
  --text:#FFFFFF; --muted:#E8E8E8; --faint:#D0D0D0;
  --border:rgba(255,255,255,.55); --border2:rgba(255,255,255,.9);
  --accent:#FFE600; --accent-soft:rgba(255,230,0,.2); --accent-line:#FFE600;
  --primary:#FFE600; --primary-fg:#000000;
  --ok:#5CFF8A; --err:#FF9A9A; --warn:#FFD24A; --link:#9CD3FF;
  --hero-from:#FFFFFF; --hero-to:#FFE600;
  --shadow:0 0 0 2px #FFFFFF;
  --glow:none; --glow-soft:none; --dim:.92;
  --c0:#FFFFFF; --c1:#FF9A9A; --c2:#5CFF8A; --c3:#FFD24A; --c4:#9CD3FF; --c5:#E3B8FF; --c6:#7DF3FF; --c7:#E8E8E8; --c8:#D0D0D0; --c9:#FFB8B8; --c10:#A6FFC0; --c11:#FFE899; --c12:#C4E4FF; --c13:#EFD6FF; --c14:#B5F8FF; --c15:#FFFFFF;
}
:root[data-theme="contrast"] :is(button, select, input, textarea, a, summary):focus-visible { outline-width: 3px; }
:root[data-theme="contrast"] .md a { text-decoration: underline; }
/* Paper: warm light, like a printed page, easier on the eyes than pure white in daylight */
:root[data-theme="paper"] {
  color-scheme: light;
  --bg:#FBF7EE; --panel:#F6F0E2; --raised:#EFE7D6; --hover:#E7DDC8; --active:#DDD1B8; --code:#F3ECDC;
  --glass:rgba(251,247,238,.88);
  --text:#2B2118; --muted:#5A4C3D; --faint:#685944;
  --border:rgba(70,50,20,.13); --border2:rgba(70,50,20,.24);
  --accent:#A84A08; --accent-soft:rgba(168,74,8,.10); --accent-line:rgba(168,74,8,.5);
  --primary:#2B2118; --primary-fg:#FBF7EE;
  --ok:#3A6419; --err:#A8231C; --warn:#7F4C00; --link:#94410A;
  --hero-from:#2B2118; --hero-to:#8A6B45;
  --shadow:0 12px 32px rgba(60,40,10,.16);
  --glow:none; --glow-soft:none; --dim:.88;
  --c0:#2B2118; --c1:#A8231C; --c2:#3A6419; --c3:#7F4C00; --c4:#1F4FA8; --c5:#7A2A9A; --c6:#0B6570; --c7:#5A4C3D; --c8:#685944; --c9:#C0392B; --c10:#4C7A22; --c11:#8F5A00; --c12:#2A5FC0; --c13:#8E3BB0; --c14:#0E7480; --c15:#2B2118;
}
* { box-sizing: border-box; }
html, body { height: 100%; margin: 0; }
@supports (height: 100dvh) { body { height: 100dvh; } }  /* layar ponsel: bilah alamat tidak memotong kolom pesan */
/* Body 3: 16/24 regular */
body { color: var(--text); background: var(--bg); font: 400 16px/24px var(--sans); display: flex; flex-direction: column;
  -webkit-font-smoothing: antialiased; text-rendering: optimizeLegibility; }
h1, h2, h3, h4 { text-wrap: balance; } p, li { text-wrap: pretty; }
::selection { background: var(--accent-soft); color: var(--text); }
* { scrollbar-width: thin; scrollbar-color: var(--border2) transparent; }
::-webkit-scrollbar { width: 8px; height: 8px; } ::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--border2); border-radius: 9999px; }
::-webkit-scrollbar-thumb:hover { background: var(--faint); }
.skip { position: fixed; left: 16px; top: 8px; z-index: 90; padding: 8px 12px; border-radius: 8px; background: var(--primary); color: var(--primary-fg);
  font: 600 14px/20px var(--sans); text-decoration: none; transform: translateY(-64px); transition: transform var(--t-move); }
.skip:focus { transform: none; outline: 2px solid var(--accent); outline-offset: 2px; }
header { position: relative; display: flex; align-items: center; gap: 12px; padding: 8px 16px; background: var(--glass);
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); border-bottom: 1px solid var(--border); flex-wrap: wrap; z-index: 6; }
/* Title 4: 14/20 medium */
.brand { font: 600 14px/20px var(--sans); display: flex; align-items: center; gap: 8px; white-space: nowrap; }
/* logo atom: orbit mengikuti warna teks, inti & elektron warna aksen */
.logo { display: block; flex: none; color: var(--text); } .logo .lo { fill: none; stroke: currentColor; } .logo .la { fill: var(--accent); } .logo .lr { fill: none; stroke: var(--accent); }
.brand .logo { width: 20px; height: 20px; }
.repo { color: var(--muted); font: 400 12px/16px var(--mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; flex: 1; }
.actions { display: flex; gap: 4px; flex-wrap: wrap; align-items: center; }
/* Button-sm: 14/20 semibold · tombol utama 8px × 12px */
button { font: 500 14px/20px var(--sans); border: 1px solid var(--border2); background: var(--raised); color: var(--text);
  border-radius: 8px; padding: 8px 12px; cursor: pointer;
  transition: background-color var(--t-ui), border-color var(--t-ui), color var(--t-ui), opacity var(--t-ui), transform var(--t-ui); }
button:hover:not(:disabled) { background: var(--hover); border-color: var(--border2); }
button:active:not(:disabled) { transform: scale(0.98); }
button:disabled { opacity: .5; cursor: default; }
button:focus-visible, select:focus-visible, textarea:focus-visible, input:focus-visible, a:focus-visible, summary:focus-visible {
  outline: 2px solid var(--accent); outline-offset: 2px; }
button.primary { background: var(--primary); color: var(--primary-fg); border-color: var(--primary); font-weight: 600; }
button.primary:hover:not(:disabled) { background: var(--primary); border-color: var(--primary); opacity: .88; }
button.danger { color: var(--err); }
button.danger:hover:not(:disabled) { border-color: var(--err); background: var(--hover); }
.actions button { display: inline-flex; align-items: center; gap: 8px; padding: 4px 12px; }
.actions button svg { width: 16px; height: 16px; flex: none; }
main { flex: 1; overflow-y: auto; position: relative; scroll-behavior: smooth; }
#chat { max-width: 960px; margin: 0 auto; padding: 24px 16px 32px; display: flex; flex-direction: column; gap: 12px;
  transition: opacity var(--t-ui); }
#chat > * { animation: rise var(--t-move) both; }
@keyframes rise { from { opacity: 0; transform: translateY(8px); } }
/* pindah percakapan: lembar lama meredup, lembar baru masuk dengan halus */
#chat.switching { opacity: .4; pointer-events: none; }
/* Caption 5: 12/16 regular */
.convtitle { display: flex; align-items: center; gap: 12px; color: var(--faint); font: 400 12px/16px var(--sans); margin: 0 0 8px; }
.convtitle::before, .convtitle::after { content: ""; flex: 1; height: 1px; background: var(--border2); }
.convtitle span { max-width: 70%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* layar kosong: sambutan + saran pembuka */
.empty { color: var(--muted); text-align: center; margin: 64px auto 0; max-width: 680px; }
.empty .big { display: flex; justify-content: center; } .empty .big .logo { width: 64px; height: 64px; }
/* Heading 4: 30/36 semibold, gradien hanya pada teks judul utama */
.empty h2 { margin: 16px 0 4px; font: 600 30px/36px var(--sans); text-wrap: balance;
  background: linear-gradient(90deg, var(--hero-from), var(--hero-to)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.empty p { margin: 0 0 24px; text-wrap: pretty; }
.empty .ideas { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; text-align: left; }
.empty .ideas button { display: flex; flex-direction: column; gap: 2px; text-align: left; padding: 12px 16px; border-radius: 12px;
  background: var(--panel); border-color: var(--border); }
.empty .ideas button:hover { background: var(--raised); border-color: var(--border2); transform: translateY(-2px); }
.empty .ideas b { font: 500 14px/20px var(--sans); color: var(--text); }
.empty .ideas span { font: 400 12px/16px var(--sans); color: var(--muted); }
.empty small { display: block; margin-top: 16px; color: var(--faint); font: 400 12px/16px var(--sans); }
.empty kbd, .hintkeys kbd { font: 400 12px/16px var(--mono); padding: 0 4px; border-radius: 4px; border: 1px solid var(--border2); background: var(--raised); color: var(--muted); }
.user { align-self: flex-end; max-width: 85%; border-radius: 16px 16px 4px 16px; padding: 8px 16px; white-space: pre-wrap; overflow-wrap: anywhere;
  background: var(--raised); border: 1px solid var(--border2); }
.md { overflow-wrap: anywhere; }
.md > :first-child { margin-top: 0; } .md > :last-child { margin-bottom: 0; }
.md h1 { font: 600 24px/32px var(--sans); } .md h2 { font: 600 20px/28px var(--sans); } .md h3 { font: 500 18px/28px var(--sans); }
.md h4, .md h5, .md h6 { font: 500 16px/24px var(--sans); }
.md pre { background: var(--code); padding: 12px 16px; border-radius: 12px; overflow: auto; font: 400 14px/20px var(--mono); border: 1px solid var(--border); }
.md code { font: 400 14px/20px var(--mono); background: var(--raised); color: var(--text); padding: 0 4px; border-radius: 4px; border: 1px solid var(--border); }
.md pre code { background: none; padding: 0; color: inherit; border: 0; }
.md table { border-collapse: collapse; display: block; overflow-x: auto; font-size: 14px; line-height: 20px; }
.md th, .md td { border: 1px solid var(--border2); padding: 4px 12px; }
.md th { background: var(--raised); font-weight: 500; }
.md a { color: var(--link); text-underline-offset: 4px; }
.md blockquote { margin: 0; padding: 8px 16px; border: 1px solid var(--border); border-radius: 8px; background: var(--panel); color: var(--muted); }
.md hr { border: 0; height: 1px; background: var(--border2); }
.md em, .md i { font-style: normal; color: var(--muted); }
/* tombol salin: blok kode, jawaban Claude, command di kartu Bash */
.codewrap { position: relative; }
.codewrap > pre { padding-right: 48px; }
.cpy { position: relative; display: inline-flex; align-items: center; justify-content: center; flex: none;
  width: 32px; height: 32px; padding: 0; border-radius: 8px; color: var(--muted); background: var(--raised); }
.cpy svg { width: 16px; height: 16px; }
.cpy:hover:not(:disabled) { color: var(--text); }
.cpy.ok { color: var(--ok); border-color: var(--ok); } .cpy.fail { color: var(--err); }
.cpy:hover::after, .cpy:focus-visible::after, .cpy.ok::after, .cpy.fail::after {
  content: attr(data-tip); position: absolute; bottom: calc(100% + 8px); right: 0; z-index: 5; white-space: nowrap;
  background: var(--panel); color: var(--text); border: 1px solid var(--border2); border-radius: 8px; padding: 2px 8px;
  font: 400 12px/16px var(--sans); box-shadow: var(--shadow); pointer-events: none; }
.codewrap > .cpy { position: absolute; top: 8px; right: 8px; opacity: .7; }
.codewrap:hover > .cpy, .codewrap > .cpy:focus-visible, .codewrap > .cpy.ok { opacity: 1; }
.reply { display: flex; flex-direction: column; gap: 4px; }
.reply .acts { display: flex; gap: 4px; opacity: .45; transition: opacity var(--t-ui); }
.reply:hover .acts, .reply .acts:focus-within { opacity: 1; }
.reply .acts .cpy { width: 24px; height: 24px; border-color: transparent; background: none; }
.reply .acts .cpy:hover { border-color: var(--border2); background: var(--raised); }
.reply .acts .cpy::after { right: auto; left: 0; }
.tool .head .cpy { margin-left: auto; align-self: center; width: 24px; height: 24px; opacity: 0; }
.tool:hover .head .cpy, .tool .head .cpy:focus-visible, .tool .head .cpy.ok { opacity: 1; }
.tool .head .cpy::after { bottom: auto; top: 50%; right: calc(100% + 8px); transform: translateY(-50%); }
@media (hover: none) { .tool .head .cpy, .reply .acts, .codewrap > .cpy { opacity: 1; } }
/* Body 5: 14/20 medium */
.toast { position: fixed; left: 50%; bottom: 160px; transform: translate(-50%, 8px); z-index: 50; pointer-events: none;
  background: var(--panel); color: var(--text); border: 1px solid var(--border2); box-shadow: var(--shadow);
  padding: 8px 16px; border-radius: 9999px; font: 500 14px/20px var(--sans); opacity: 0; transition: opacity var(--t-ui), transform var(--t-move); }
.toast.on { opacity: 1; transform: translate(-50%, 0); }
/* sidebar riwayat obrolan: lebarnya berganti tanpa animasi (tidak menganimasikan width), isinya masuk dengan fade + geser */
#body { flex: 1; display: flex; min-height: 0; }
#pane { flex: 1; display: flex; flex-direction: column; min-width: 0; position: relative; }
#side { display: flex; width: 0; flex: none; min-height: 0; overflow: hidden; background: var(--panel); border-right: 0 solid var(--border); }
body.side-open #side { width: 272px; border-right-width: 1px; }
.side-inner { width: 272px; flex: none; display: flex; flex-direction: column; min-height: 0; }
body.side-open .side-inner { animation: slidein var(--t-move) both; }
@keyframes slidein { from { opacity: 0; transform: translateX(-16px); } }
/* Title 4: 14/20 medium, sentence case */
.side-head { display: flex; align-items: center; gap: 8px; padding: 12px 8px 8px 16px; font: 500 14px/20px var(--sans); color: var(--muted); }
.side-head .grow { flex: 1; }
.side-head button { font: 600 12px/16px var(--sans); padding: 4px 8px; }
.side-head .iconbtn { padding: 0; width: 32px; height: 32px; }
.iconbtn { display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px; padding: 0;
  border-color: transparent; background: none; color: var(--muted); flex: none; border-radius: 8px; }
.iconbtn:hover:not(:disabled) { color: var(--text); background: var(--hover); border-color: transparent; }
.iconbtn svg { width: 20px; height: 20px; }
#sidetoggle[aria-pressed="true"] { color: var(--text); background: var(--hover); }
#sessions { flex: 1; overflow-y: auto; padding: 0 8px 16px; display: flex; flex-direction: column; gap: 2px; }
/* Caption 4: 12/16 medium */
.sess-group { font: 500 12px/16px var(--sans); color: var(--faint); padding: 12px 8px 4px; }
.sess { display: flex; align-items: center; border-radius: 8px; border: 1px solid transparent; transition: background-color var(--t-ui), border-color var(--t-ui); }
.sess:hover { background: var(--hover); }
.sess .open { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; text-align: left; background: none;
  border: 1px solid transparent; border-radius: 8px; padding: 8px 4px 8px 8px; }
.sess .open:hover:not(:disabled) { border-color: transparent; background: none; }
.sess .acts { display: flex; padding-right: 4px; opacity: 0; transition: opacity var(--t-ui); }
.sess:hover .acts, .sess:focus-within .acts { opacity: 1; }
.sess .acts .iconbtn { width: 24px; height: 24px; border-radius: 4px; }
.sess .acts .iconbtn svg { width: 16px; height: 16px; }
.sess .acts .del:hover:not(:disabled) { color: var(--err); }
.sess .rename { flex: 1; min-width: 0; margin: 4px 8px; font: 400 14px/20px var(--sans); padding: 4px 8px; border-radius: 4px;
  border: 1px solid var(--accent); background: var(--bg); color: var(--text); }
#sesssearch { margin: 0 12px 8px; padding: 8px 12px; border: 1px solid var(--border2); border-radius: 8px;
  background: var(--bg); color: var(--text); font: 400 14px/20px var(--sans); transition: border-color var(--t-ui); }
#sesssearch:focus { outline: none; border-color: var(--accent-line); }
@media (hover: none) { .sess .acts { opacity: 1; } }
.sess.on { background: var(--active); border-color: var(--border2); }
.sess.on .t { font-weight: 500; }
.sess .t { font: 400 14px/20px var(--sans); color: var(--text); overflow: hidden; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2;
  line-clamp: 2; overflow-wrap: anywhere; }
.sess .w { font: 400 12px/16px var(--sans); color: var(--faint); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sess-empty { color: var(--faint); font: 400 14px/20px var(--sans); padding: 8px 12px; }
#running { padding: 0 8px 8px; margin-bottom: 4px; border-bottom: 1px solid var(--border); display: flex; flex-direction: column; gap: 2px; }
#running .sess-group { padding-top: 4px; }
#runlist { display: flex; flex-direction: column; gap: 2px; }
.rdot { display: inline-block; width: 8px; height: 8px; border-radius: 9999px; margin-right: 8px; vertical-align: 1px; background: var(--faint); }
.rdot.rd-busy { background: var(--accent); animation: shimmer 1.2s var(--ease) infinite; }
.rdot.rd-ask { background: var(--warn); }
/* jumlah percakapan yang terbuka: lencana kecil di pojok tombol sidebar */
#sidetoggle { position: relative; }
#sidetoggle .count { position: absolute; top: -4px; right: -4px; font: 600 12px/16px var(--sans); min-width: 16px; padding: 0 4px; border-radius: 9999px;
  background: var(--accent); color: var(--primary-fg); text-align: center; cursor: pointer; }
#sidetoggle .count.warn { background: var(--warn); color: #000000; }
#gitbtn[aria-pressed="true"] { background: var(--active); border-color: var(--border2); color: var(--text); }
#gitbtn .gitcount { font: 400 12px/16px var(--sans); color: var(--muted); }
/* panel Perubahan (diff per giliran / belum masuk commit / branch), diadopsi dari T3 Code */
#gitbtn span { font: 400 12px/16px var(--mono); max-width: 224px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
#gitbtn.dirty #gittext::after { content: ""; display: inline-block; width: 8px; height: 8px; margin-left: 8px; border-radius: 9999px; background: var(--warn); vertical-align: 1px; }
#changes { display: flex; width: 0; flex: none; min-height: 0; overflow: hidden; background: var(--panel); border-left: 0 solid var(--border); }
body.chg-open #changes { width: min(600px, 48vw); border-left-width: 1px; }
.chg-inner { width: min(600px, 48vw); flex: none; display: flex; flex-direction: column; min-height: 0; }
body.chg-open .chg-inner { animation: slideleft var(--t-move) both; }
@keyframes slideleft { from { opacity: 0; transform: translateX(16px); } }
.chg-tabs { display: flex; gap: 4px; padding: 0 12px 8px; flex-wrap: wrap; }
.chg-tabs button { font: 500 12px/16px var(--sans); padding: 4px 12px; border-radius: 9999px; }
.chg-tabs button.on { background: var(--primary); border-color: var(--primary); color: var(--primary-fg); }
.chg-sum { padding: 0 16px 8px; font: 400 12px/16px var(--mono); color: var(--muted); }
.chg-sum .add, .df .add, .changes-card .add { color: var(--ok); }
.chg-sum .del, .df .del, .changes-card .del { color: var(--err); }
#chglist { flex: 1; overflow: auto; padding: 0 12px 12px; display: flex; flex-direction: column; gap: 8px; }
.df { border: 1px solid var(--border); border-radius: 12px; background: var(--bg); overflow: hidden; flex: none; }
.df > summary { display: flex; gap: 8px; align-items: center; padding: 8px 12px; cursor: pointer; font: 400 12px/16px var(--mono); list-style: none;
  transition: background-color var(--t-ui); }
.df > summary::-webkit-details-marker { display: none; }
.df > summary:hover { background: var(--hover); }
.df .st { font-weight: 600; width: 12px; flex: none; }
.st.A { color: var(--ok); } .st.D { color: var(--err); } .st.M, .st.T { color: var(--warn); }
.df .p { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dl { font: 400 12px/16px var(--mono); overflow-x: auto; background: var(--code); border-top: 1px solid var(--border); padding: 4px 0; }
.dl > div { display: flex; white-space: pre; min-width: max-content; }
.dl .n { width: 48px; flex: none; text-align: right; padding-right: 8px; color: var(--faint); user-select: none; cursor: pointer; }
.dl .n:hover { color: var(--accent); text-decoration: underline; }
.dl .c { padding-right: 12px; }
.dl .a { background: color-mix(in srgb, var(--ok) 14%, transparent); }
.dl .r { background: color-mix(in srgb, var(--err) 14%, transparent); }
.dl .h { color: var(--muted); background: var(--accent-soft); }
.dl .h .n { cursor: default; }
.chg-empty { color: var(--faint); padding: 12px 16px; font: 400 14px/20px var(--sans); }
.chg-loading { display: flex; flex-direction: column; gap: 8px; padding: 0 12px; }
.chg-loading div { height: 32px; border-radius: 12px; background: var(--raised); animation: shimmer 1.6s var(--ease) infinite; }
.chg-loading div:nth-child(2) { height: 96px; } .chg-loading div:nth-child(3) { opacity: .6; }
@keyframes shimmer { 50% { opacity: .45; } }
.chg-hint { color: var(--faint); font: 400 12px/16px var(--sans); padding: 4px 16px 0; }
.chg-foot { display: flex; gap: 8px; padding: 12px; flex-wrap: wrap; }
.changes-card { border: 1px solid var(--border); background: var(--panel); border-radius: 12px;
  padding: 8px 12px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; font: 500 14px/20px var(--sans); }
.changes-card .files { color: var(--muted); font: 400 12px/16px var(--mono); flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.changes-card button { font: 600 12px/16px var(--sans); padding: 4px 8px; border-radius: 4px; }
.menu { position: fixed; z-index: 50; min-width: 224px; max-width: 416px; max-height: 60vh; overflow: auto; background: var(--panel);
  border: 1px solid var(--border2); border-radius: 12px; box-shadow: var(--shadow); padding: 4px; display: flex; flex-direction: column; gap: 2px;
  animation: pop var(--t-move) both; }
@keyframes pop { from { opacity: 0; transform: translateY(8px); } }
.menu[hidden] { display: none; }
.menu button { text-align: left; border-color: transparent; background: none; display: flex; flex-direction: column; gap: 0; padding: 8px 12px; border-radius: 8px; }
.menu button:hover:not(:disabled) { background: var(--hover); }
.menu button small { color: var(--faint); font: 400 12px/16px var(--mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.menu .menu-note { color: var(--faint); font: 400 12px/16px var(--sans); padding: 8px 12px; }
.menu .menu-sep { height: 1px; background: var(--border); margin: 4px 8px; }
.menu button > span { display: inline-flex; align-items: center; gap: 8px; }
.menu button.danger, .menu button.danger small { color: var(--err); }
#moremenu button small { font-family: var(--sans); padding-left: 24px; }
/* panel Mode / Model / Effort (dibuka dari chip ringkasan di footer) */
.setpanel { padding: 12px; gap: 8px; min-width: 288px; }
.setpanel label { display: grid; grid-template-columns: 64px 1fr; align-items: center; gap: 8px; font: 400 12px/16px var(--sans); color: var(--muted); }
.setpanel select { font: 400 14px/20px var(--sans); background: var(--raised); color: var(--text); border: 1px solid var(--border2); border-radius: 8px;
  padding: 4px 8px; min-width: 0; cursor: pointer; }
.setpanel select.yolo { color: var(--err); font-weight: 600; border-color: var(--err); }
.setpanel .menu-note { padding: 4px 0 0; }
@media (max-width: 859px) {
  #changes, body.chg-open #changes { position: fixed; z-index: 40; top: 0; bottom: 0; right: 0; width: min(600px, 96vw);
    transform: translateX(102%); transition: transform var(--t-move); border-left-width: 1px; }
  body.chg-open #changes { transform: none; box-shadow: var(--shadow); }
  .chg-inner { width: 100%; } body.chg-open .chg-inner { animation: none; }
}
@media (max-width: 859px) {  /* layar sempit: sidebar menggeser masuk di atas halaman (full height) */
  #side, body.side-open #side { position: fixed; z-index: 40; top: 0; bottom: 0; left: 0; width: min(304px, 86vw);
    transform: translateX(-102%); transition: transform var(--t-move); border-right-width: 1px; background: var(--glass);
    backdrop-filter: blur(24px); -webkit-backdrop-filter: blur(24px); }
  body.side-open #side { transform: none; box-shadow: var(--shadow); }
  .side-inner { width: 100%; } body.side-open .side-inner { animation: none; }
}
/* Body 6: 14/20, tanpa italic */
details.thinking { color: var(--muted); font: 400 14px/20px var(--sans); border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; background: var(--panel); }
details.thinking summary { cursor: pointer; }
details.thinking div { white-space: pre-wrap; padding: 4px 0 0; }
/* kartu tool: border keliling; status lewat titik warna (bukan garis di satu sisi) */
.tool { position: relative; border: 1px solid var(--border); background: var(--panel); border-radius: 12px; overflow: hidden; }
.tool.nested { margin-left: 24px; }
.tool.err { border-color: color-mix(in srgb, var(--err) 45%, transparent); }
.tool.run { border-color: var(--accent-line); }
.tool .head { display: flex; gap: 8px; align-items: baseline; padding: 8px 12px; font: 400 14px/20px var(--sans); }
.tool .dot { color: var(--ok); } .tool.nested .dot { color: var(--c5); } .tool.err .dot { color: var(--err); }
.tool.run .dot { color: var(--accent); animation: blink 1.6s var(--ease) infinite; }
.tool .name { font-weight: 500; white-space: nowrap; }
.tool .sum { font: 400 12px/16px var(--mono); color: var(--muted); overflow-wrap: anywhere; align-self: center; }
.tool pre, pre.log, .ask pre { margin: 0; font: 400 12px/16px var(--mono); white-space: pre-wrap; overflow-wrap: anywhere; }
.tool .detail { padding: 0 12px 8px 32px; }
.tool .result { border-top: 1px solid var(--border); padding: 8px 12px 8px 32px; color: var(--muted); }
.tool .result.err { color: var(--err); }
.tool details summary { cursor: pointer; font: 500 12px/16px var(--sans); color: var(--accent); margin-top: 4px; }
.tool details pre { max-height: 360px; overflow: auto; background: var(--code); padding: 8px 12px; border-radius: 8px; margin-top: 4px; color: var(--text); border: 1px solid var(--border); }
pre.log { padding: 0 2px; color: var(--muted); }
.tool pre.prose { font: 400 14px/20px var(--sans); white-space: normal; }
.tool .result pre.prose { font-size: 13px; }
.steps { display: flex; flex-direction: column; gap: 8px; }
.steps-head { align-self: flex-start; display: inline-flex; align-items: center; gap: 8px; max-width: 100%; padding: 4px 12px 4px 8px; border-radius: 9999px;
  font: 400 13px/20px var(--sans); color: var(--muted); background: var(--panel); border-color: var(--border); }
.steps-head:hover:not(:disabled) { color: var(--text); }
.steps-head .steps-sum { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.steps-head::before { content: ""; width: 8px; height: 8px; border-radius: 9999px; background: var(--ok); flex: none; order: -1; }
.steps.run .steps-head::before { background: var(--accent); animation: blink 1.6s var(--ease) infinite; }
.steps.err .steps-head::before { background: var(--err); }
.steps-head .caret { transition: transform var(--t-ui); }
.steps.open .steps-head .caret { transform: rotate(90deg); }
.steps-body { display: flex; flex-direction: column; gap: 8px; }
.steps:not(.open) .steps-body { display: none; }
/* akhir giliran: "✓ Selesai · 14.4 detik · $0.18" (rincian di tooltip) */
.donestat { display: flex; gap: 8px; align-items: center; font: 400 12px/16px var(--sans); color: var(--faint); font-variant-numeric: tabular-nums; cursor: default; }
.donestat > span + span::before { content: "·"; margin-right: 8px; }
.donestat .ok { color: var(--ok); font-weight: 500; }
/* kartu tanya (izin / rencana / pertanyaan): radius 16, padding 16 */
.ask { border: 1px solid var(--warn); background: var(--panel); border-radius: 16px; padding: 16px; }
.ask.questions { border-color: var(--accent-line); }
.ask .title { font: 500 16px/24px var(--sans); margin-bottom: 8px; }
.ask .body { background: var(--code); border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; margin: 0 0 12px; max-height: 50vh; overflow: auto; }
.ask .opts { display: flex; flex-direction: column; gap: 8px; }
.ask .opts button { text-align: left; padding: 8px 12px; display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; border-radius: 8px; background: var(--raised); }
.ask .opts kbd { font: 400 12px/16px var(--mono); color: var(--muted); border: 1px solid var(--border2); border-radius: 4px; padding: 0 4px; background: var(--bg); }
.ask .opts small { color: var(--muted); font: 400 12px/16px var(--sans); }
.ask .opts button.chosen { border-color: var(--accent); background: var(--accent-soft); opacity: 1; }
.ask .opts button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; background: var(--hover); }
.ask .keyhint { font: 400 12px/16px var(--sans); color: var(--faint); margin-top: 8px; }
.ask.done { border-color: var(--border); }
.ask.done .opts button:not(.chosen) { display: none; }
.ask .reason { display: flex; gap: 8px; margin-top: 8px; }
.ask .reason input, .ask .q .other { flex: 1; font: 400 14px/20px var(--sans); padding: 8px 12px; border-radius: 8px; border: 1px solid var(--border2);
  background: var(--bg); color: var(--text); min-width: 0; transition: border-color var(--t-ui); }
.ask .reason input:focus, .ask .q .other:focus { outline: none; border-color: var(--accent); }
.ask .q { margin: 0 0 12px; }
.ask .q .qhead { display: flex; gap: 8px; align-items: baseline; margin-bottom: 8px; flex-wrap: wrap; }
.ask .q .chip { font: 600 12px/16px var(--sans); color: var(--accent); border: 1px solid var(--accent-line);
  border-radius: 9999px; padding: 0 8px; background: var(--accent-soft); max-width: none; }
.ask .q .multi { font: 400 12px/16px var(--sans); color: var(--muted); }
.ask .q .opts button .tick { width: 16px; display: inline-block; color: var(--accent); font-weight: 600; }
.ask .q .opts button:not(.chosen) .tick { visibility: hidden; }
.ask .q .other { width: 100%; margin-top: 4px; }
.ask .qactions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.ask .qactions .hint { font: 400 12px/16px var(--sans); color: var(--muted); }
.ask.done .q .other, .ask.done .qactions, .ask.done .q .multi, .ask.done .keyhint { display: none; }
.answer { font: 400 14px/20px var(--sans); color: var(--muted); margin-top: 8px; }
.banner { background: var(--raised); color: var(--text); border-bottom: 1px solid var(--border2); padding: 8px 16px; font: 500 14px/20px var(--sans); text-align: center; }
.banner.err { color: var(--err); border-bottom-color: var(--err); }
#tobottom { position: absolute; right: 24px; bottom: calc(100% + 12px); z-index: 5; width: 40px; height: 40px; padding: 0; border-radius: 9999px;
  display: inline-flex; align-items: center; justify-content: center; background: var(--panel); color: var(--text);
  border-color: var(--border2); box-shadow: var(--shadow); }
#tobottom svg { width: 20px; height: 20px; }
#tobottom.new::after { content: ""; position: absolute; top: 4px; right: 4px; width: 8px; height: 8px; border-radius: 9999px; background: var(--accent); }
#dockwrap { position: relative; }
#dock { background: var(--glass); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); border-top: 1px solid var(--border); }
#dock .inner { max-width: 960px; margin: 0 auto; padding: 8px 16px 12px; }
#working { display: flex; align-items: center; gap: 12px; padding: 0 0 8px; }
/* status bekerja: batang yang berdenyut (bukan spinner bulat) */
/* detak jantung saat Claude bekerja: dua denyut (lub-dub) lalu jeda; hanya transform */
#working .beat { width: 32px; height: 16px; flex: none; color: var(--err); overflow: visible; }
#working .beat polyline { fill: none; stroke: currentColor; stroke-width: 12; stroke-linecap: round; stroke-linejoin: round; }
#working .beat .trace { opacity: .6; }
#working .beat .pulse { stroke-dasharray: 22 100; stroke-dashoffset: 22; animation: ecg 1.3s linear infinite; }
@keyframes ecg { from { stroke-dashoffset: 22; } to { stroke-dashoffset: -100; } }
@media (prefers-reduced-motion: reduce) { #working .beat .pulse { animation: none; stroke-dasharray: none; } }
#working .txt { flex: 1; min-width: 0; font: 400 12px/16px var(--sans); color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
#working button { padding: 4px 8px 4px 12px; font: 600 12px/16px var(--sans); }
#stop kbd { font: 400 12px/16px var(--mono); padding: 0 4px; border-radius: 4px; border: 1px solid currentColor; opacity: .7; }
.rows { font: 400 12px/16px var(--sans); color: var(--muted); padding: 0 2px 8px; }
.rows:empty { display: none; }
.rows div { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* kolom pesan: radius 16, padding 4 -> isi radius 12 */
.composer { position: relative; display: flex; gap: 4px; align-items: flex-end; padding: 4px; border-radius: 16px;
  background: var(--panel); border: 1px solid var(--border2); transition: border-color var(--t-ui); }
.composer:focus-within { border-color: var(--accent-line); }
#attach { height: 40px; width: 40px; border-radius: 12px; }
#attach svg { width: 20px; height: 20px; }
#chips { display: flex; flex-wrap: wrap; gap: 8px; padding: 0 2px 8px; }
#chips:empty { display: none; }
.chip { display: inline-flex; align-items: center; gap: 8px; max-width: 280px; padding: 4px 4px 4px 8px; font: 400 12px/16px var(--sans);
  border: 1px solid var(--border2); border-radius: 8px; background: var(--raised); }
.chip img { width: 32px; height: 32px; object-fit: cover; border-radius: 4px; }
.chip .n { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chip.busy { animation: shimmer 1.2s var(--ease) infinite; } .chip.err { border-color: var(--err); color: var(--err); }
.chip button { border: 0; background: none; padding: 0 4px; color: var(--muted); font-size: 16px; line-height: 16px; }
.chip button:hover:not(:disabled) { color: var(--err); background: none; }
.user .att { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.user .att span { font: 400 12px/16px var(--sans); padding: 2px 8px; border-radius: 8px; background: var(--bg); border: 1px solid var(--border2); }
.user .att img { display: block; max-width: 224px; max-height: 160px; border-radius: 8px; border: 1px solid var(--border2); cursor: zoom-in; object-fit: cover; }
#lightbox { position: fixed; inset: 0; z-index: 70; display: none; align-items: center; justify-content: center; padding: 24px;
  background: rgba(0,0,0,.86); cursor: zoom-out; }
#lightbox.on { display: flex; }
#lightbox img { max-width: 100%; max-height: 100%; border-radius: 12px; }
#drop { position: fixed; inset: 0; z-index: 60; display: none; align-items: center; justify-content: center;
  background: rgba(0,0,0,.6); color: #FFFFFF; font: 500 18px/28px var(--sans); pointer-events: none; }
#drop div { padding: 24px 32px; border: 2px dashed var(--accent); border-radius: 16px; background: var(--panel); color: var(--text); }
body.dragging #drop { display: flex; }
.reply.draft .md::after { content: "▍"; color: var(--accent); animation: caret 1s steps(2, start) infinite; }
@keyframes caret { to { visibility: hidden; } }
.notice { display: flex; align-items: center; justify-content: center; gap: 12px; padding: 4px 16px; font: 500 14px/20px var(--sans);
  background: var(--raised); border-bottom: 1px solid var(--border2); }
.notice[hidden] { display: none; }
.notice .cpy { width: 24px; height: 24px; }
#notifybtn, #themebtn { width: 32px; height: 32px; } #notifybtn svg, #themebtn svg { width: 16px; height: 16px; }
#notifybtn.off { color: var(--faint); }
textarea { flex: 1; resize: none; font: 400 16px/24px var(--sans); padding: 8px; border: 0; background: none; color: var(--text);
  max-height: 40vh; min-height: 40px; }
textarea:focus, textarea:focus-visible { outline: none; }
textarea::placeholder, input::placeholder { color: var(--faint); }
.hintkeys { font: 400 12px/16px var(--sans); color: var(--faint); padding: 8px 4px 0; }
#send { height: 40px; width: 40px; padding: 0; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; }
#send svg { width: 20px; height: 20px; }
#sugg { position: absolute; left: 0; right: 0; bottom: 100%; margin-bottom: 8px; background: var(--panel); border: 1px solid var(--border2);
  border-radius: 12px; box-shadow: var(--shadow); max-height: 280px; overflow: auto; z-index: 5; padding: 4px; }
#sugg div { padding: 8px 12px; font: 400 14px/20px var(--mono); cursor: pointer; display: flex; gap: 16px; border-radius: 8px; }
#sugg div span { color: var(--muted); font-family: var(--sans); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
#sugg div.on { background: var(--hover); color: var(--text); }
/* Caption 5: 12/16 */
footer { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; font: 400 12px/16px var(--sans); color: var(--muted); padding: 8px 2px 0; }
#setbtn { display: inline-flex; align-items: center; gap: 4px; font: 500 12px/16px var(--sans); padding: 4px 8px 4px 12px; border-radius: 9999px;
  max-width: min(420px, 100%); color: var(--text); }
#setbtn #settext { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
#setbtn .ic { color: var(--muted); }
#setbtn.yolo { color: var(--err); border-color: var(--err); font-weight: 600; }
#setbtn[aria-expanded="true"] { background: var(--active); }
footer .pill { display: inline-flex; align-items: center; gap: 8px; padding: 2px 8px; border-radius: 9999px; border: 1px solid var(--border); background: var(--raised); font: 400 12px/16px var(--mono); }
footer .pill:empty { display: none; }
footer button { font: 600 12px/16px var(--sans); padding: 4px 8px; }
#ctx { position: relative; overflow: hidden; }
#ctx::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: calc(var(--pct, 0) * 1%); background: var(--accent-soft); }
#ctx.high::before { background: color-mix(in srgb, var(--err) 18%, transparent); }
#goal { color: var(--accent); }
footer .fstat { display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-left: auto; }  /* pindah baris bersama-sama */

#conn { display: inline-flex; align-items: center; gap: 8px; }
#conn::before { content: ""; width: 8px; height: 8px; border-radius: 9999px; background: var(--ok); }
#conn.lost::before { background: var(--err); }
[hidden] { display: none !important; }
@keyframes blink { 50% { opacity: .3; } }
.b { font-weight: 600; } .d { opacity: .62; } .i { font-style: normal; opacity: .8; } .u { text-decoration: underline; } .s { text-decoration: line-through; }
.c0{color:var(--c0)}.c1{color:var(--c1)}.c2{color:var(--c2)}.c3{color:var(--c3)}.c4{color:var(--c4)}.c5{color:var(--c5)}.c6{color:var(--c6)}.c7{color:var(--c7)}.c8{color:var(--c8)}.c9{color:var(--c9)}.c10{color:var(--c10)}.c11{color:var(--c11)}.c12{color:var(--c12)}.c13{color:var(--c13)}.c14{color:var(--c14)}.c15{color:var(--c15)}.bg0{background:var(--c0)}.bg1{background:var(--c1)}.bg2{background:var(--c2)}.bg3{background:var(--c3)}.bg4{background:var(--c4)}.bg5{background:var(--c5)}.bg6{background:var(--c6)}.bg7{background:var(--c7)}.bg8{background:var(--c8)}.bg9{background:var(--c9)}.bg10{background:var(--c10)}.bg11{background:var(--c11)}.bg12{background:var(--c12)}.bg13{background:var(--c13)}.bg14{background:var(--c14)}.bg15{background:var(--c15)}
@media (max-width: 640px) {
  body { font-size: 14px; line-height: 20px; } textarea { font-size: 16px; } .user { max-width: 96%; } .tool.nested { margin-left: 8px; }
  .tool .detail, .tool .result { padding-left: 12px; } #chat { padding: 16px 12px 24px; } #dock .inner { padding: 8px 12px 12px; }
  .actions button span { display: none; } .actions button { padding: 8px; } .repo { display: none; }
  .empty .ideas { grid-template-columns: 1fr; } .empty { margin-top: 32px; } .empty h2 { font-size: 24px; line-height: 32px; }
 header { gap: 8px; padding: 8px 12px; flex-wrap: nowrap; } .actions { flex-wrap: nowrap; gap: 4px; margin-left: auto; }
  #tobottom { right: 12px; }
}
@media (max-width: 640px) {  /* ponsel: tanpa scroll horizontal; Riwayat = tombol panel di kiri, logo menggantikan nama */
  .brand .name { display: none; }
  #gitbtn .gitcount { display: none; } #setbtn { max-width: 100%; }
  .hintkeys { display: none; }  /* layar sentuh: tanpa pintasan keyboard */
  header .actions button { padding: 4px; min-width: 32px; min-height: 32px; justify-content: center; }
  #changes .chg-foot button span { display: inline; }
  footer { gap: 8px; } footer .fstat { margin-left: 0; }
}
@media (max-width: 460px) { .brand .name { display: none; } }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition-property: opacity !important; transition-duration: 200ms !important; }
  main { scroll-behavior: auto; }
}
/* ---- UI/UX Pro Max: aksesibilitas, ikon, umpan balik, label AI ---- */
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
.ic { width: 16px; height: 16px; flex: none; vertical-align: -3px; }
#stop, #actbtn, .chg-foot button, .changes-card .lead, .repo { display: inline-flex; align-items: center; gap: 8px; }
.repo .ic { color: var(--faint); }
.ask .title { display: flex; align-items: center; gap: 8px; } .ask .title .ic { width: 20px; height: 20px; color: var(--warn); }
.ask.questions .title .ic { color: var(--accent); }
#goal .ic { color: var(--accent); }
.user .att span { display: inline-flex; align-items: center; gap: 4px; }
/* teks panjang tetap enak dibaca: 65-75 karakter per baris; kode & tabel boleh lebih lebar */
.md p, .md li, .md blockquote, .md h1, .md h2, .md h3, .md h4 { max-width: 72ch; }
/* angka (biaya, token, waktu, jumlah) tidak bergeser saat berubah */
footer .pill, #working .txt, .sess .w, .chg-sum, .changes-card, .toast, .rows { font-variant-numeric: tabular-nums; }
/* target klik minimal 24x24 CSS px (WCAG 2.2 AA) */
.chip button { min-width: 24px; min-height: 24px; display: inline-flex; align-items: center; justify-content: center; }
/* label pembicara: jawaban AI selalu ditandai "Claude" */
.uacts { align-self: flex-end; display: flex; gap: 4px; height: 24px; margin: -10px 0 -26px; position: relative; z-index: 1; opacity: 0; transition: opacity var(--t-ui); }
.user:hover + .uacts, .uacts:hover, .uacts:focus-within { opacity: 1; }
@media (hover: none) { .uacts { opacity: 1; } }
.uacts .cpy { width: 24px; height: 24px; border-color: transparent; background: none; }
.uacts .cpy::after { right: 0; }
#ci.fail { color: var(--err); border-color: var(--err); }
#limit { color: var(--warn); border-color: var(--warn); font-variant-numeric: tabular-nums; }
.speaker { display: flex; align-items: center; gap: 8px; font: 500 14px/20px var(--sans); color: var(--muted); margin-top: 4px; }
.speaker .logo { width: 20px; height: 20px; }
.reply .acts .cpy.wide { width: auto; padding: 0 8px; gap: 4px; font: 500 12px/16px var(--sans); }
.reply .acts .retry { width: auto; padding: 0 8px; gap: 4px; font: 500 12px/16px var(--sans); }
.retryrow { display: flex; gap: 8px; align-items: center; color: var(--muted); font: 400 14px/20px var(--sans); }
.retryrow button { display: inline-flex; align-items: center; gap: 8px; }
/* toast: konfirmasi hilang sendiri (3 detik); error tetap sampai ditutup */
.toast { display: inline-flex; align-items: center; gap: 8px; transition: opacity 200ms var(--ease), transform 200ms var(--ease); }
.toast.on { transition-duration: 300ms, 500ms; }
.toast .ic { color: var(--ok); }
#errtoast { pointer-events: auto; border-color: var(--err); bottom: 216px; padding-right: 4px; max-width: min(640px, 92vw); white-space: normal; }
#errtoast .ic { color: var(--err); }
#errtoast .iconbtn { width: 32px; height: 32px; }
/* dashboard biaya: angka utama, kolom harian (satu seri, tanpa legenda), rincian model & proyek, tabel */
#usage { border: 1px solid var(--border2); border-radius: 16px; background: var(--panel); color: var(--text); padding: 24px;
  width: min(760px, 94vw); max-height: 88vh; overflow: auto; box-shadow: var(--shadow); }
#usage::backdrop { background: rgba(0,0,0,.6); }
#usage[open] { animation: pop var(--t-move) both; }
#usage .uhead { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 16px; }
#usage h2 { margin: 0; font: 600 18px/28px var(--sans); }
#usage h3 { margin: 24px 0 8px; font: 500 14px/20px var(--sans); color: var(--muted); }
.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.kpi { border: 1px solid var(--border); border-radius: 12px; padding: 12px 16px; background: var(--raised); }
.kpi .l { font: 400 12px/16px var(--sans); color: var(--muted); }
.kpi .v { font: 600 24px/32px var(--sans); font-variant-numeric: tabular-nums; }
.ucol { position: relative; }
.ucol svg { display: block; width: 100%; height: auto; overflow: visible; }
.ucol .grid { stroke: var(--border2); stroke-width: 1; shape-rendering: crispEdges; }
.ucol .axis { fill: var(--muted); font: 400 12px var(--sans); font-variant-numeric: tabular-nums; }
.ucol .bar { fill: var(--accent); }
.ucol .hit { fill: transparent; cursor: default; outline: none; }
.ucol .hit:hover + .bar, .ucol .hit:focus + .bar { fill: var(--text); }
.ucol .hit:focus-visible { stroke: var(--accent); stroke-width: 2; }
.ucol .vlab { fill: var(--text); font: 600 12px var(--sans); font-variant-numeric: tabular-nums; }
.utip { position: absolute; pointer-events: none; background: var(--panel); border: 1px solid var(--border2); border-radius: 8px;
  padding: 4px 8px; font: 400 12px/16px var(--sans); box-shadow: var(--shadow); white-space: nowrap; transform: translate(-50%, -100%); }
.utip b { font-weight: 600; font-variant-numeric: tabular-nums; }
.hbars { display: flex; flex-direction: column; gap: 8px; }
.hbar { display: grid; grid-template-columns: minmax(0, 200px) 1fr 72px; gap: 12px; align-items: center; font: 400 14px/20px var(--sans); }
.hbar .n { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hbar .track { height: 12px; }
.hbar .fill { height: 12px; min-width: 2px; border-radius: 0 4px 4px 0; background: var(--accent); }
.hbar .c { text-align: right; font-variant-numeric: tabular-nums; }
#usage details { margin-top: 24px; } #usage summary { cursor: pointer; color: var(--accent); font: 500 14px/20px var(--sans); }
#usage table { width: 100%; border-collapse: collapse; margin-top: 8px; font: 400 14px/20px var(--sans); font-variant-numeric: tabular-nums; }
#usage th, #usage td { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--border); } #usage td.r, #usage th.r { text-align: right; }
#usage .empty-u { color: var(--muted); font: 400 14px/20px var(--sans); }
#cost { cursor: pointer; }
@media (max-width: 640px) { .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } .hbar { grid-template-columns: minmax(0, 120px) 1fr 64px; } }
#choice { border: 1px solid var(--border2); border-radius: 16px; background: var(--panel); color: var(--text); padding: 24px; width: min(480px, 92vw); box-shadow: var(--shadow); }
#choice::backdrop { background: rgba(0,0,0,.6); }
#choice[open] { animation: pop var(--t-move) both; }
#choice h2 { margin: 0 0 8px; font: 600 18px/28px var(--sans); }
#choice p { margin: 0 0 16px; color: var(--muted); font: 400 14px/20px var(--sans); }
#choice .opts { display: flex; flex-direction: column; gap: 8px; }
#choice .opts button { text-align: left; display: flex; flex-direction: column; gap: 2px; }
#choice .opts button small { color: var(--muted); font: 400 12px/16px var(--sans); }
#choice .opts button.primary small { color: var(--primary-fg); opacity: .75; }
#sugg div[aria-selected="true"] { background: var(--hover); color: var(--text); }
#lightbox:focus { outline: none; }
@media (prefers-reduced-motion: reduce) { .toast, .toast.on { transform: translate(-50%, 0); } }
/* pilihan di kartu tanya: nomor & teks satu baris, teksnya yang membungkus (bukan nomornya yang terpisah) */
.ask .opts button > span:not(.tick) { flex: 1 1 0; min-width: 0; }
@media (max-width: 640px) {
  header .repo { display: none; }
  .ask .opts button > small { flex-basis: 100%; padding-left: 28px; }
}
/* ================================================================ tema gelap: neon luar angkasa
   Berlaku untuk tema dengan data-fx="neon" (Neon space, Synthwave, Aurora); warnanya dari variabel --fx-* tiap tema.
   Latar: nebula (gradien radial) + dua lapis bintang yang bergeser sangat pelan dan
   berkelip; semuanya di lapisan fixed di belakang isi (z-index -1), tanpa gambar eksternal (CSP 'self'). */
:root[data-fx="neon"] body {
  background: var(--fx-sky);
  background-attachment: fixed;
}
:root[data-fx="neon"] body::before,
:root[data-fx="neon"] body::after {
  content: ""; position: fixed; inset: -50% -50% -50% -50%; z-index: -1; pointer-events: none; will-change: transform, opacity;
}
:root[data-fx="neon"] body::before {  /* bintang kecil, rapat */
  background-image:
    radial-gradient(1px 1px at 23px 41px, rgba(255,255,255,.85), transparent 60%),
    radial-gradient(1px 1px at 97px 163px, rgba(180,225,255,.75), transparent 60%),
    radial-gradient(1px 1px at 151px 77px, rgba(255,255,255,.6), transparent 60%),
    radial-gradient(1px 1px at 211px 199px, rgba(150,210,255,.7), transparent 60%),
    radial-gradient(1px 1px at 61px 227px, rgba(255,255,255,.5), transparent 60%),
    radial-gradient(1.5px 1.5px at 183px 23px, rgba(140,220,255,.9), transparent 60%);
  background-size: 240px 240px;
  animation: stars-drift 220s linear infinite, twinkle 7s ease-in-out infinite;
}
:root[data-fx="neon"] body::after {  /* bintang besar yang bercahaya, jarang */
  background-image:
    radial-gradient(2px 2px at 71px 113px, rgba(120,210,255,.95), transparent 60%),
    radial-gradient(1.5px 1.5px at 333px 287px, rgba(255,255,255,.9), transparent 60%),
    radial-gradient(2.5px 2.5px at 421px 61px, rgba(90,190,255,.8), transparent 60%),
    radial-gradient(1.5px 1.5px at 197px 431px, rgba(200,180,255,.8), transparent 60%);
  background-size: 520px 520px;
  animation: stars-drift 420s linear infinite reverse, twinkle 11s ease-in-out infinite 2s;
  opacity: .8;
}
@keyframes stars-drift { to { transform: translate3d(240px, 120px, 0); } }
@keyframes twinkle { 50% { opacity: .55; } }

:root[data-fx="neon"] ::selection { background: rgba(var(--fx),.32); color: #FFFFFF; }
:root[data-fx="neon"] * { scrollbar-color: rgba(var(--fx),.35) transparent; }
:root[data-fx="neon"] ::-webkit-scrollbar-thumb { background: rgba(var(--fx),.30); }
:root[data-fx="neon"] ::-webkit-scrollbar-thumb:hover { background: rgba(var(--fx),.55); }
:root[data-fx="neon"] :is(button, select, input, a, summary):focus-visible { box-shadow: var(--glow); }
:root[data-fx="neon"] .composer textarea:focus-visible { box-shadow: none; }  /* composer-nya sendiri yang menyala */

/* bar atas & dock: kaca gelap dengan garis neon tipis */
:root[data-fx="neon"] header { border-bottom-color: rgba(var(--fx),.22); box-shadow: 0 1px 0 rgba(var(--fx),.10), 0 12px 32px rgba(0,8,30,.45); }
:root[data-fx="neon"] #dock { border-top-color: rgba(var(--fx),.22); box-shadow: 0 -1px 0 rgba(var(--fx),.10), 0 -12px 32px rgba(0,8,30,.45); }
:root[data-fx="neon"] .logo { filter: drop-shadow(0 0 6px rgba(var(--fx),.55)); }
:root[data-fx="neon"] .brand .name { background: linear-gradient(90deg, var(--text), var(--c12)); -webkit-background-clip: text; background-clip: text; color: transparent; }

/* tombol: tombol utama = gradien neon yang berpendar */
:root[data-fx="neon"] button.primary { background: var(--fx-grad); border-color: rgba(var(--fx-hi),.7);
  color: var(--primary-fg); box-shadow: var(--glow); }
:root[data-fx="neon"] button.primary:hover:not(:disabled) { background: var(--fx-grad); opacity: 1;
  box-shadow: 0 0 0 1px rgba(var(--fx-hi),.6), 0 0 24px rgba(var(--fx),.6), 0 0 56px rgba(var(--fx),.25); }
:root[data-fx="neon"] button:hover:not(:disabled):not(.primary) { border-color: var(--accent-line); }
:root[data-fx="neon"] .iconbtn:hover:not(:disabled) { color: var(--accent); }
:root[data-fx="neon"] .chg-tabs button.on { background: var(--accent-soft); color: var(--accent); border-color: var(--accent-line); box-shadow: var(--glow-soft); }

/* layar kosong: logo melayang dengan halo, judul gradien neon */
:root[data-fx="neon"] .empty .big { position: relative; }
:root[data-fx="neon"] .empty .big::before { content: ""; position: absolute; left: 50%; top: 50%; width: 160px; height: 160px; margin: -80px 0 0 -80px;
  border-radius: 9999px; background: radial-gradient(circle, rgba(var(--fx),.35), rgba(var(--fx2),.12) 45%, transparent 70%); animation: halo 6s var(--ease) infinite; }
:root[data-fx="neon"] .empty .big .logo { position: relative; animation: float 6s var(--ease) infinite; filter: drop-shadow(0 0 14px rgba(var(--fx),.75)); }
@keyframes float { 50% { transform: translateY(-6px); } }
@keyframes halo { 50% { opacity: .55; transform: scale(1.08); } }
:root[data-fx="neon"] .empty h2 { filter: drop-shadow(0 0 18px rgba(var(--fx),.35)); }
:root[data-fx="neon"] .empty .ideas button { background: rgba(var(--fx-panel),.72); backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px); }
:root[data-fx="neon"] .empty .ideas button:hover { border-color: var(--accent-line); box-shadow: var(--glow-soft); background: rgba(var(--fx-raised),.85); }

/* gelembung, kartu, dan panel: kaca biru malam di atas langit berbintang */
:root[data-fx="neon"] .user { background: linear-gradient(135deg, rgba(var(--fx-b),.20), rgba(var(--fx2),.16)); border-color: rgba(var(--fx),.42);
  box-shadow: 0 0 24px rgba(var(--fx),.10); }
:root[data-fx="neon"] .tool, :root[data-fx="neon"] details.thinking, :root[data-fx="neon"] .changes-card {
  background: rgba(var(--fx-panel),.78); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); }
:root[data-fx="neon"] .tool.run { box-shadow: var(--glow-soft); }
:root[data-fx="neon"] .ask { background: rgba(var(--fx-panel),.88); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  box-shadow: 0 0 0 1px rgba(255,200,87,.25), 0 0 28px rgba(255,200,87,.12); }
:root[data-fx="neon"] .ask.questions { box-shadow: var(--glow-soft); }
:root[data-fx="neon"] .ask.done { box-shadow: none; }
:root[data-fx="neon"] .ask .opts button.chosen { box-shadow: var(--glow-soft); }
:root[data-fx="neon"] .md pre, :root[data-fx="neon"] .tool details pre { border-color: rgba(var(--fx),.18); box-shadow: inset 0 0 24px rgba(var(--fx),.05); }
:root[data-fx="neon"] .md code { border-color: rgba(var(--fx),.22); color: var(--fx-code); }
:root[data-fx="neon"] .md pre code { color: inherit; }
:root[data-fx="neon"] .md a { text-shadow: 0 0 12px rgba(var(--fx-link),.45); }
:root[data-fx="neon"] .convtitle::before, :root[data-fx="neon"] .convtitle::after {
  background: linear-gradient(90deg, transparent, rgba(var(--fx),.45), transparent); }

/* kolom pesan: menyala saat dipakai */
:root[data-fx="neon"] .composer { background: rgba(var(--fx-panel),.85); border-color: rgba(var(--fx),.30); }
:root[data-fx="neon"] .composer:focus-within { border-color: rgba(var(--fx-hi),.75); box-shadow: var(--glow); }
:root[data-fx="neon"] #send:not(:disabled) { box-shadow: var(--glow); }
:root[data-fx="neon"] #working .beat { filter: drop-shadow(0 0 4px rgba(255,92,138,.8)); }
:root[data-fx="neon"] .rdot.rd-busy { box-shadow: 0 0 8px var(--accent); }
:root[data-fx="neon"] #conn::before { box-shadow: 0 0 8px var(--ok); }
:root[data-fx="neon"] #conn.lost::before { box-shadow: 0 0 8px var(--err); }
:root[data-fx="neon"] #setbtn, :root[data-fx="neon"] footer .pill { background: rgba(var(--fx-raised),.8); }
:root[data-fx="neon"] .steps-head { background: rgba(var(--fx-panel),.78); }
:root[data-fx="neon"] .reply.draft .md::after { text-shadow: 0 0 8px var(--accent); }

/* sidebar, panel Perubahan, menu, dialog */
:root[data-fx="neon"] #side, :root[data-fx="neon"] #changes { background: rgba(var(--fx-side),.86); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); }
:root[data-fx="neon"] .sess.on { background: var(--accent-soft); border-color: var(--accent-line); box-shadow: var(--glow-soft); }
:root[data-fx="neon"] .menu, :root[data-fx="neon"] #sugg { background: rgba(var(--fx-panel),.94); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
  border-color: rgba(var(--fx),.32); }
:root[data-fx="neon"] #usage, :root[data-fx="neon"] #choice { background: rgba(var(--fx-panel),.94); border-color: rgba(var(--fx),.38);
  box-shadow: var(--shadow), var(--glow-soft); }
:root[data-fx="neon"] #usage::backdrop, :root[data-fx="neon"] #choice::backdrop { background: rgba(1,3,12,.7); backdrop-filter: blur(4px); }
:root[data-fx="neon"] .kpi { background: rgba(var(--fx-raised),.7); }
:root[data-fx="neon"] .kpi .v { color: #FFFFFF; text-shadow: 0 0 16px rgba(var(--fx),.45); }
:root[data-fx="neon"] .ucol .bar { filter: drop-shadow(0 0 4px rgba(var(--fx),.6)); }
:root[data-fx="neon"] .hbar .fill { background: linear-gradient(90deg, var(--primary), var(--c6)); box-shadow: 0 0 10px rgba(var(--fx),.5); }
:root[data-fx="neon"] .toast { background: rgba(var(--fx-panel),.94); border-color: rgba(var(--fx),.38); box-shadow: var(--shadow), var(--glow-soft); }
:root[data-fx="neon"] #tobottom { background: rgba(var(--fx-panel),.9); box-shadow: var(--glow-soft); }
@media (prefers-reduced-motion: reduce) {
  :root[data-fx="neon"] body::before, :root[data-fx="neon"] body::after { animation: none !important; }
}
/* ================================================================ contrast, touch targets, narrow screens
   Found by checking the live page with axe-core and at phone widths. Kept in one block so the reasons stay together. */
/* Small text meets WCAG AA (4.5:1) in both themes. Dimming by opacity stacked on an already muted colour: dim log
   text was 3.0:1 in the light theme, the Copy/Retry row under an answer 2.1:1. */
.d { opacity: var(--dim); }
.reply .acts { opacity: .85; }
.dl .n { color: var(--muted); }             /* line numbers on the tinted added/removed rows */
.sess.on .w { color: var(--muted); }        /* "2 min ago · main" on the selected row */
#stop kbd { opacity: 1; border-color: color-mix(in srgb, currentColor 55%, transparent); }
/* "/" and "@" suggestions: a name never breaks in the middle ("/add-" + "dir"); the description gives way instead */
#sugg div { white-space: nowrap; overflow: hidden; }
#sugg div b { font-weight: 400; flex: none; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
#sugg div span { min-width: 0; }
/* Touch screens: small controls get a comfortable hit area. Icon buttons keep their size and grow an invisible
   margin (the layout does not move); text buttons get taller. */
@media (pointer: coarse) {
  .cpy::before, .chip button::before { content: ""; position: absolute; inset: -8px -2px; }
  .chip button { position: relative; }
  .sess .acts .iconbtn { width: 32px; height: 32px; }
  .side-head button:not(.iconbtn), .chg-tabs button, .changes-card button, #setbtn, .steps-head, #working button,
  footer button.pill, #actbtn { min-height: 36px; }
  .side-head .iconbtn, header .actions .iconbtn, #notifybtn { width: 40px; height: 40px; }
}
/* Phones: the "N files changed" card stacks into summary, file names, then its two buttons side by side (the names
   were squeezed to a few letters, with Commit wrapping alone underneath). */
@media (max-width: 640px) {
  .changes-card .files { order: 2; flex-basis: 100%; }
  .changes-card button { order: 3; flex: 1; }
}
/* Narrow screens: the history and changes panels slide over the page; a scrim shows what is in front and that a
   tap outside closes it. */
#scrim { display: none; }
@media (max-width: 859px) {
  #scrim { display: block; position: fixed; inset: 0; z-index: 39; background: rgba(0,0,0,.5); opacity: 0;
    pointer-events: none; transition: opacity var(--t-ui); }
  body.side-open #scrim, body.chg-open #scrim { opacity: 1; pointer-events: auto; }
}

/* theme menu: a swatch of each theme (background, accent, text), its name, and a tick on the one in use */
:root[data-theme="paper"] .dl .a { background: rgba(92,150,40,.18); }   /* fresher than the olive --ok tint on cream */
:root[data-theme="paper"] .dl .r { background: rgba(200,60,40,.13); }
#thememenu { min-width: 232px; max-height: calc(100vh - 72px); max-height: calc(100dvh - 72px); }
#thememenu button { flex-direction: row; align-items: center; gap: 12px; }
#thememenu button > span.nm { flex: 1; }
#thememenu .sw { flex: none; width: 40px; height: 24px; border-radius: 6px; border: 1px solid var(--border2); display: inline-flex;
  align-items: center; justify-content: center; gap: 4px; }
#thememenu .sw i { width: 8px; height: 8px; border-radius: 9999px; }
#thememenu .sw.auto { background: linear-gradient(105deg, #0A0A0B 0 50%, #FFFFFF 50% 100%); }
#thememenu .tick { flex: none; width: 16px; height: 16px; color: var(--accent); visibility: hidden; }
#thememenu .tick svg { width: 16px; height: 16px; }
#thememenu button[aria-checked="true"] .tick { visibility: visible; }
#thememenu button[aria-checked="true"] { background: var(--accent-soft); }
.menu .menu-head { color: var(--faint); font: 600 12px/16px var(--sans); padding: 8px 12px 4px; }

</style>
</head>
<body>
<header>
  <h1 class="sr-only" id="apptitle">claude-code-mini</h1>
  <button id="sidetoggle" class="iconbtn" aria-controls="side" aria-pressed="false"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40ZM40,56H80V200H40ZM216,200H96V56H216V200Z"/></svg><span id="runcount" class="count" hidden title="Open conversations" data-i18n="title"></span></button>
  <div class="brand"><svg class="logo" viewBox="0 0 256 256" aria-hidden="true"><mask id="lgsa" maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256"><rect width="256" height="256" fill="#fff"/><g fill="#000"><circle cx="128" cy="43.2" r="22"/><circle cx="201.4" cy="170.4" r="22"/><circle cx="54.6" cy="170.4" r="22"/></g><path d="M252 128A124 30 0 0 1 4 128" fill="none" stroke="#000" stroke-width="29"/></mask><mask id="lgsb" maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256"><rect width="256" height="256" fill="#fff"/><g transform="translate(128 128) scale(0.8) translate(-128 -128)" fill="none" stroke="#000" stroke-width="37.5"><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(90 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(30 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(150 128 128)"/></g><g fill="#000"><circle cx="128" cy="128" r="30"/><circle cx="128" cy="43.2" r="22"/><circle cx="201.4" cy="170.4" r="22"/><circle cx="54.6" cy="170.4" r="22"/></g></mask><g mask="url(#lgsb)"><path d="M252 128A124 30 0 0 0 4 128" class="lr" stroke-width="15" stroke-linecap="round"/></g><g mask="url(#lgsa)"><g transform="translate(128 128) scale(0.8) translate(-128 -128)" class="lo" stroke-width="20"><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(90 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(30 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(150 128 128)"/></g></g><g class="la"><circle cx="128" cy="128" r="23"/><circle cx="128" cy="43.2" r="15"/><circle cx="201.4" cy="170.4" r="15"/><circle cx="54.6" cy="170.4" r="15"/></g><path d="M252 128A124 30 0 0 1 4 128" class="lr" stroke-width="15" stroke-linecap="round"/></svg><span class="name">claude-code-mini</span></div>
  <div class="repo" id="repo"></div>
  <div class="actions">
    <button id="gitbtn" hidden title="File changes: per-turn diff, commit, pull request (Ctrl+Shift+G)" aria-controls="changes" aria-pressed="false"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M232,64a32,32,0,1,0-40,31v17a8,8,0,0,1-8,8H96a23.84,23.84,0,0,0-8,1.38V95a32,32,0,1,0-16,0v66a32,32,0,1,0,16,0V144a8,8,0,0,1,8-8h88a24,24,0,0,0,24-24V95A32.06,32.06,0,0,0,232,64ZM64,64A16,16,0,1,1,80,80,16,16,0,0,1,64,64ZM96,192a16,16,0,1,1-16-16A16,16,0,0,1,96,192ZM200,80a16,16,0,1,1,16-16A16,16,0,0,1,200,80Z"/></svg><span id="gittext">Changes</span><span id="gitcount" class="gitcount" hidden></span></button>
    <button id="themebtn" class="iconbtn" type="button" aria-haspopup="menu" aria-expanded="false" aria-controls="thememenu"></button>
    <button id="morebtn" class="iconbtn" type="button" title="More" aria-label="More" aria-haspopup="menu" aria-expanded="false" aria-controls="moremenu" data-i18n="title aria-label"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M140,128a12,12,0,1,1-12-12A12,12,0,0,1,140,128Zm56-12a12,12,0,1,0,12,12A12,12,0,0,0,196,116ZM60,116a12,12,0,1,0,12,12A12,12,0,0,0,60,116Z"/></svg></button>
  </div>
</header>
<a class="skip" href="#input" id="skip" data-i18n="text">Skip to the message box</a>
<div id="sr" class="sr-only" role="status" aria-live="polite" aria-atomic="true"></div>
<div id="banner" class="banner" role="alert" hidden></div>
<div id="toast" class="toast" role="status" aria-live="polite"></div>
<div id="errtoast" class="toast on" role="alert" hidden><svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm0,192a88,88,0,1,1,88-88A88.1,88.1,0,0,1,128,216Zm-8-80V80a8,8,0,0,1,16,0v56a8,8,0,0,1-16,0Zm20,36a12,12,0,1,1-12-12A12,12,0,0,1,140,172Z"/></svg><span id="errtext"></span><button id="errclose" class="iconbtn" type="button" title="Close message" aria-label="Close message" data-i18n="title aria-label"><svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z"/></svg></button></div>
<div id="notice" class="notice" hidden><span id="noticeText"></span><span id="noticeCopy"></span>
  <button id="noticeClose" class="iconbtn" title="Close" aria-label="Close" data-i18n="title aria-label">×</button></div>
<div id="moremenu" class="menu" role="menu" aria-label="More" hidden data-i18n="aria-label"></div>
<div id="thememenu" class="menu" role="menu" aria-label="Theme" hidden data-i18n="aria-label"></div>
<div id="setpanel" class="menu setpanel" role="dialog" aria-label="Mode, model, and effort" hidden data-i18n="aria-label">
  <label><span>Mode</span><select id="mode" title="Permission mode (Shift+Tab to switch)" aria-label="Permission mode" data-i18n="title aria-label"></select></label>
  <label><span>Model</span><select id="model" title="Claude model" aria-label="Model"></select></label>
  <label title="How hard Claude thinks: higher is more thorough, but slower and more expensive" data-i18n="title"><span>Effort</span><select id="effort" aria-label="Effort"></select></label>
  <label><span>Language / Bahasa</span><select id="lang" aria-label="Language / Bahasa"></select></label>
  <div class="menu-note" data-i18n="text">Shift+Tab in the message box = switch mode</div>
</div>
<div id="scrim" aria-hidden="true"></div>
<div id="drop"><div data-i18n="text">Drop to attach</div></div>
<dialog id="usage" aria-labelledby="usagetitle"><div class="uhead"><h2 id="usagetitle" data-i18n="text">Cost, last 30 days</h2>
<form method="dialog"><button class="iconbtn" value="close" aria-label="Close the cost dashboard" title="Close (Esc)" data-i18n="aria-label title"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z"/></svg></button></form></div>
<div id="usagebody" aria-live="polite"><div class="chg-loading"><div></div><div></div><div></div></div></div></dialog>
<dialog id="choice" aria-labelledby="choicetitle"><form method="dialog"><h2 id="choicetitle"></h2><p id="choicebody"></p><div class="opts" id="choiceopts"></div></form></dialog>
<div id="lightbox" role="dialog" aria-modal="true" aria-label="Image preview (Esc or click to close)" tabindex="-1" data-i18n="aria-label"><img alt=""></div>
<div id="body">
<aside id="side" aria-label="Chat history" data-i18n="aria-label">
  <div class="side-inner">
  <div class="side-head"><span class="grow" data-i18n="text">Chat history</span>
    <button id="sidenew" title="Start a new conversation (old context is dropped)" data-i18n="title text">+ New</button>
    <button id="sidehide" class="iconbtn"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40ZM40,152H56a8,8,0,0,0,0-16H40V120H56a8,8,0,0,0,0-16H40V88H56a8,8,0,0,0,0-16H40V56H80V200H40Zm176,48H96V56H216V200Z"/></svg></button></div>
  <input id="sesssearch" type="search" placeholder="Search conversations…" aria-label="Search conversations" data-i18n="placeholder aria-label">
  <div id="running" hidden><div class="sess-group" data-i18n="text">Running</div><div id="runlist"></div></div>
  <nav id="sessions"></nav>
  </div>
</aside>
<div id="pane">
<main id="main"><div id="chat" role="log" aria-label="Conversation" aria-live="off" data-i18n="aria-label"></div></main>
<div id="dockwrap" role="region" aria-label="Message box" data-i18n="aria-label">
<button id="tobottom" type="button" hidden title="Jump to the latest message" aria-label="Jump to the latest message" data-i18n="title aria-label"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M205.66,149.66l-72,72a8,8,0,0,1-11.32,0l-72-72a8,8,0,0,1,11.32-11.32L120,196.69V40a8,8,0,0,1,16,0V196.69l58.34-58.35a8,8,0,0,1,11.32,11.32Z"/></svg></button>
<div id="dock"><div class="inner">
  <div id="working" hidden aria-live="polite"><svg class="beat" viewBox="0 0 256 128" aria-hidden="true"><polyline class="trace" points="8,64 76,64 96,40 116,64 132,64 152,8 176,120 196,64 248,64"/><polyline class="pulse" pathLength="100" points="8,64 76,64 96,40 116,64 132,64 152,8 176,120 196,64 248,64"/></svg><div class="txt" id="workingText"></div>
    <button id="stop" class="danger" title="Stop Claude (Esc)" data-i18n="title"><svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M200,40H56A16,16,0,0,0,40,56V200a16,16,0,0,0,16,16H200a16,16,0,0,0,16-16V56A16,16,0,0,0,200,40Zm0,160H56V56H200V200Z"/></svg><span>Stop</span><kbd>Esc</kbd></button></div>
  <div class="rows" id="rows"></div>
  <div id="chips"></div>
  <div class="composer">
    <div id="sugg" role="listbox" aria-label="Command and file suggestions" hidden data-i18n="aria-label"></div>
    <button id="attach" class="iconbtn" title="Attach files or images (you can also drag them onto the window or paste them)" aria-label="Attach files" data-i18n="title aria-label"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M209.66,122.34a8,8,0,0,1,0,11.32l-82.05,82a56,56,0,0,1-79.2-79.21L147.67,35.73a40,40,0,1,1,56.61,56.55L105,193A24,24,0,1,1,71,159L154.3,74.38A8,8,0,1,1,165.7,85.6L82.39,170.31a8,8,0,1,0,11.27,11.36L192.93,81A24,24,0,1,0,159,47L59.76,147.68a40,40,0,1,0,56.53,56.62l82.06-82A8,8,0,0,1,209.66,122.34Z"/></svg></button>
    <input id="fileinput" type="file" multiple hidden>
    <textarea id="input" rows="1" aria-label="Message to Claude" aria-autocomplete="list" aria-controls="sugg" autofocus data-i18n="aria-label"></textarea>
    <button id="send" class="primary" title="Send (Enter)" aria-label="Send" data-i18n="title aria-label"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M205.66,117.66a8,8,0,0,1-11.32,0L136,59.31V216a8,8,0,0,1-16,0V59.31L61.66,117.66a8,8,0,0,1-11.32-11.32l72-72a8,8,0,0,1,11.32,0l72,72A8,8,0,0,1,205.66,117.66Z"/></svg></button>
  </div>
  <div id="keyhint" class="hintkeys" hidden data-i18n="html"><kbd>Enter</kbd> send · <kbd>Shift+Enter</kbd> new line · <kbd>/</kbd> commands · <kbd>@</kbd> files · <kbd>!</kbd> shell</div>
  <footer role="group" aria-label="Settings and status" data-i18n="aria-label">
    <button id="setbtn" type="button" aria-haspopup="dialog" aria-expanded="false" aria-controls="setpanel"><span id="settext"></span><svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M213.66,101.66l-80,80a8,8,0,0,1-11.32,0l-80-80A8,8,0,0,1,53.66,90.34L128,164.69l74.34-74.35a8,8,0,0,1,11.32,11.32Z"/></svg></button>
    <span class="fstat"><span id="ci" class="pill" title="CI status of the watched pull request (/pr watch)" data-i18n="title"></span><span id="limit" class="pill" role="status" title="Waiting for the API limit to reset · /limit to choose automatic or manual resume" data-i18n="title"></span><span id="goal" class="pill"></span><span id="ctx" class="pill"></span><button id="cost" class="pill" type="button" title="Cost · click for the cost dashboard (/cost)" aria-haspopup="dialog"></button>
      <button id="actbtn" type="button" title="Project actions (.claude-code-mini.json / t3.json): setup, dev, test…" aria-haspopup="menu" aria-expanded="false" aria-controls="actmenu" hidden data-i18n="title"><svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M232.4,114.49,88.32,26.35a16,16,0,0,0-16.2-.3A15.86,15.86,0,0,0,64,39.87V216.13A15.94,15.94,0,0,0,80,232a16.07,16.07,0,0,0,8.36-2.35L232.4,141.51a15.81,15.81,0,0,0,0-27ZM80,215.94V40l143.83,88Z"/></svg><span data-i18n="text">Actions</span></button>
      <button id="notifybtn" class="iconbtn" type="button"></button>
      <span id="conn">connecting…</span></span>
  </footer>
  <div id="actmenu" class="menu" role="menu" aria-label="Project actions" hidden data-i18n="aria-label"></div>
</div></div>
</div>
</div>
<aside id="changes" aria-label="File changes" data-i18n="aria-label">
  <div class="chg-inner">
    <div class="side-head"><span data-i18n="text">Changes</span><span class="grow"></span>
      <button id="chgrefresh" class="iconbtn" title="Reload" aria-label="Reload" data-i18n="title aria-label"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M240,56v48a8,8,0,0,1-8,8H184a8,8,0,0,1,0-16H211.4L184.81,71.64l-.25-.24a80,80,0,1,0-1.67,114.78,8,8,0,0,1,11,11.63A95.44,95.44,0,0,1,128,224h-1.32A96,96,0,1,1,195.75,60L224,85.8V56a8,8,0,1,1,16,0Z"/></svg></button>
      <button id="chgclose" class="iconbtn" title="Close (Esc)" aria-label="Close" data-i18n="title aria-label"><svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z"/></svg></button></div>
    <div class="chg-tabs" role="tablist" aria-label="Change source" data-i18n="aria-label">
      <button data-view="turn" role="tab" aria-selected="false" aria-controls="chglist" title="Files changed in Claude's last turn" data-i18n="title text">Last turn</button>
      <button data-view="uncommitted" role="tab" aria-selected="false" aria-controls="chglist" title="All changes that are not committed yet" data-i18n="title text">Uncommitted</button>
      <button data-view="branch" role="tab" aria-selected="false" aria-controls="chglist" title="The whole branch compared with main/master" data-i18n="title">Branch</button>
    </div>
    <div class="chg-sum" id="chgsum"></div>
    <div id="chglist" role="tabpanel" aria-label="Changed files" data-i18n="aria-label"></div>
    <div class="chg-hint" data-i18n="text">Click a line number to reference it in your message (e.g. to ask Claude to change that line).</div>
    <div class="chg-foot">
      <button id="chgcommit" class="primary" title="Commit all changes; Claude writes the commit message (/commit)" data-i18n="title"><svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M229.66,77.66l-128,128a8,8,0,0,1-11.32,0l-56-56a8,8,0,0,1,11.32-11.32L96,188.69,218.34,66.34a8,8,0,0,1,11.32,11.32Z"/></svg><span>Commit</span></button>
      <button id="chgpr" title="Push the branch and open a GitHub pull request (/pr, needs gh)" data-i18n="title"><svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M104,64A32,32,0,1,0,64,95v66a32,32,0,1,0,16,0V95A32.06,32.06,0,0,0,104,64ZM56,64A16,16,0,1,1,72,80,16,16,0,0,1,56,64ZM88,192a16,16,0,1,1-16-16A16,16,0,0,1,88,192Zm120-31V110.63a23.85,23.85,0,0,0-7-17L163.31,56H192a8,8,0,0,0,0-16H144a8,8,0,0,0-8,8V96a8,8,0,0,0,16,0V67.31L189.66,105a8,8,0,0,1,2.34,5.66V161a32,32,0,1,0,16,0Zm-8,47a16,16,0,1,1,16-16A16,16,0,0,1,200,208Z"/></svg><span data-i18n="text">Create PR</span></button>
      <button id="chgask" title="Ask Claude to review these changes" data-i18n="title"><svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M229.66,218.34l-50.07-50.06a88.11,88.11,0,1,0-11.31,11.31l50.06,50.07a8,8,0,0,0,11.32-11.32ZM40,112a72,72,0,1,1,72,72A72.08,72.08,0,0,1,40,112Z"/></svg><span data-i18n="text">Review with Claude</span></button>
    </div>
  </div>
</aside>
</div>
<script nonce="__CCM_NONCE__">
(() => {
"use strict";
const TOKEN = __CCM_TOKEN__;
const $ = (id) => document.getElementById(id);
const chat = $("chat"), main = $("main"), input = $("input"), sugg = $("sugg");
const st = { busy: false, asking: false, tasks: [], modes: {}, cycle: [], models: {}, efforts: {}, name: "", mode: "", model: "", effort: "", slot: "", slots: [] };
const tools = new Map(), asks = new Map(), sent = [];
let lastSpeaker = "", lastUserText = "", logoSeq = 0;
let lastSeq = 0, lastLog = null, es = null, closed = false, histIdx = -1, replaying = true;
let suggItems = [], suggIdx = 0, suggTimer = null;
const BIG_PASTE = 32 * 1024;  // tempelan teks sebesar ini jadi lampiran .txt (prompt tetap ringkas), seperti T3 Code
let pasteSeq = 0, pasteInline = false;

// ---------- language: English (default) or Indonesian; the server says which (hello / "lang" event) ----------
let LANG = "en";
function t(en, id) { return LANG === "id" ? id : en; }
// static texts in page.html: elements with data-i18n="text|html|<attribute> …" are written in English;
// applyLang() swaps them using this dictionary (English -> Indonesian)
const I18N_ID = {
  "Open conversations": "Percakapan yang sedang terbuka",
  "More": "Menu lainnya",
  "Skip to the message box": "Langsung ke kolom pesan",
  "Close message": "Tutup pesan",
  "Theme": "Tema",
  "Close": "Tutup",
  "Mode, model, and effort": "Mode, model, dan effort",
  "Permission mode (Shift+Tab to switch)": "Mode izin (Shift+Tab untuk ganti)",
  "Permission mode": "Mode izin",
  "How hard Claude thinks: higher is more thorough, but slower and more expensive":
    "Seberapa keras Claude berpikir: makin tinggi makin teliti, tapi lebih lambat dan lebih mahal",
  "Shift+Tab in the message box = switch mode": "Shift+Tab di kolom pesan = ganti mode",
  "Drop to attach": "Lepaskan untuk melampirkan",
  "Cost, last 30 days": "Biaya 30 hari terakhir",
  "Close the cost dashboard": "Tutup dashboard biaya",
  "Close (Esc)": "Tutup (Esc)",
  "Image preview (Esc or click to close)": "Pratinjau gambar (Esc atau klik untuk menutup)",
  "Chat history": "Riwayat obrolan",
  "Start a new conversation (old context is dropped)": "Mulai percakapan baru (konteks lama dibuang)",
  "+ New": "+ Baru",
  "Search conversations…": "Cari percakapan…",
  "Search conversations": "Cari percakapan",
  "Running": "Sedang berjalan",
  "Conversation": "Percakapan",
  "Jump to the latest message": "Ke pesan terbaru",
  "Stop Claude (Esc)": "Hentikan Claude (Esc)",
  "Command and file suggestions": "Saran perintah dan file",
  "Attach files or images (you can also drag them onto the window or paste them)":
    "Lampirkan file atau gambar (bisa juga diseret ke jendela atau ditempel)",
  "Attach files": "Lampirkan file",
  "Message to Claude": "Pesan untuk Claude",
  "Message box": "Kolom pesan",
  "Settings and status": "Pengaturan dan status",
  "Send (Enter)": "Kirim (Enter)",
  "Send": "Kirim",
  "<kbd>Enter</kbd> send · <kbd>Shift+Enter</kbd> new line · <kbd>/</kbd> commands · <kbd>@</kbd> files · <kbd>!</kbd> shell":
    "<kbd>Enter</kbd> kirim · <kbd>Shift+Enter</kbd> baris baru · <kbd>/</kbd> perintah · <kbd>@</kbd> file · <kbd>!</kbd> command",
  "CI status of the watched pull request (/pr watch)": "Status CI pull request yang dipantau (/pr watch)",
  "Waiting for the API limit to reset · /limit to choose automatic or manual resume":
    "Menunggu limit API reset · /limit untuk mengatur lanjut otomatis atau manual",
  "Project actions (.claude-code-mini.json / t3.json): setup, dev, test…": "Aksi proyek (.claude-code-mini.json / t3.json): setup, dev, test…",
  "Actions": "Aksi",
  "Project actions": "Aksi proyek",
  "File changes": "Perubahan file",
  "Changes": "Perubahan",
  "Reload": "Muat ulang",
  "Change source": "Sumber perubahan",
  "Files changed in Claude's last turn": "File yang diubah giliran terakhir Claude",
  "Last turn": "Giliran terakhir",
  "All changes that are not committed yet": "Semua perubahan yang belum masuk commit",
  "Uncommitted": "Belum masuk commit",
  "The whole branch compared with main/master": "Seluruh branch dibanding main/master",
  "Changed files": "Daftar file yang berubah",
  "Click a line number to reference it in your message (e.g. to ask Claude to change that line).":
    "Klik nomor baris untuk merujuknya di pesan (mis. minta Claude mengubah baris itu).",
  "Commit all changes; Claude writes the commit message (/commit)": "Commit semua perubahan; pesan commit ditulis Claude (/commit)",
  "Push the branch and open a GitHub pull request (/pr, needs gh)": "Push branch dan buat pull request GitHub (/pr, butuh gh)",
  "Create PR": "Buat PR",
  "Ask Claude to review these changes": "Minta Claude me-review perubahan ini",
  "Review with Claude": "Review oleh Claude",
};
function applyLang() {
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const en = el._en || (el._en = {});
    el.dataset.i18n.split(" ").forEach(k => {
      if (!(k in en)) en[k] = k === "text" ? el.textContent : k === "html" ? el.innerHTML : el.getAttribute(k);
      const v = t(en[k], I18N_ID[en[k]] || en[k]);
      if (k === "text") el.textContent = v; else if (k === "html") el.innerHTML = v; else el.setAttribute(k, v);
    });
  });
}
// header of the attachment list in a message (same texts as ATT_HEADS in Python); both languages are recognized
const ATT_HEADS = ["📎 Attachments from the user (read them with the Read tool):", "📎 Lampiran dari user (baca dengan tool Read):"];
function attIndex(text) {  // where the attachment list starts (0 = whole message), -1 = no attachments
  let best = -1;
  ATT_HEADS.forEach(h => {
    const i = text.startsWith(h) ? 0 : text.indexOf("\n\n" + h);
    if (i >= 0 && (best < 0 || i < best)) best = i;
  });
  return best;
}
const IMG_MARK = / \((?:gambar|image)\)$/;  // "- path (image)" in the attachment list

if (location.search) history.replaceState(null, "", location.pathname);  // token tidak terlihat di address bar

function post(action, body) {
  return fetch("/api/" + action, { method: "POST", headers: { "Content-Type": "application/json", "X-CCMini-Token": TOKEN },
    body: JSON.stringify(Object.assign({ slot: st.slot }, body || {})) })
    .then(r => r.json().catch(() => ({})).then(j => r.ok ? j : Object.assign({ ok: false, failed: true, error: t("rejected (", "ditolak (") + r.status + ")" }, j)))
    .catch(() => ({ ok: false, failed: true, error: t("not connected to claude-code-mini", "tidak tersambung ke claude-code-mini") }));
}
function refusal(r) {  // why the server did not take a message ("" = it did): not reachable, or refused (e.g. --budget used up)
  return r.failed || (r.ok === false && r.error) ? String(r.error || "").replace(/\.$/, "") : "";
}
function sendCmd(text) {  // a button that sends a command or message for the user: a refusal is shown, never swallowed
  return post("send", { text }).then(r => {
    const why = refusal(r);
    if (why) toast(t("Not sent: ", "Tidak terkirim: ") + why, "err");
    return r;
  });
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
  sealSteps();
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
const IDEAS = () => [
  [t("Explain this project", "Jelaskan proyek ini"), t("Folder structure, tech stack, and how to run it", "Struktur folder, teknologi, dan cara menjalankannya"),
   t("Explain this project's structure: the technologies it uses, the important folders, and how to run it.",
     "Jelaskan struktur proyek ini: teknologi yang dipakai, folder penting, dan cara menjalankannya.")],
  [t("Find bugs", "Cari bug"), t("Review the code and point out the riskiest problems", "Periksa kode dan tunjukkan masalah yang paling berisiko"),
   t("Review the code in this project and point out bugs or problems, the riskiest first.",
     "Periksa kode di proyek ini dan tunjukkan bug atau masalah yang paling berisiko, urut dari yang terpenting.")],
  [t("Write tests", "Tulis test"), t("Add tests for the untested parts", "Tambahkan test untuk bagian yang belum teruji"),
   t("Find the parts of the code that have no tests yet, then write tests for them and run them.",
     "Cari bagian kode yang belum punya test, lalu tulis test untuknya dan jalankan.")],
  [t("Summarize changes", "Ringkas perubahan"), t("Sum up the latest git changes in a few points", "Rangkum perubahan git terakhir dalam beberapa poin"),
   t("Summarize the latest changes in this repo (git log and diff) in a few bullet points.",
     "Ringkas perubahan terakhir di repo ini (git log dan diff) dalam beberapa poin.")],
];
function emptyState() {
  const d = mk("div", "empty");
  const big = mk("div", "big"); big.innerHTML = LOGO; d.appendChild(big);
  d.appendChild(mk("h2", null, t("What should we work on?", "Apa yang mau dikerjakan?")));
  d.appendChild(mk("p", null, t("Claude works right in your project folder: reading, editing, and running commands.",
    "Claude bekerja langsung di folder proyekmu: membaca, mengedit, dan menjalankan command.")));
  const ideas = mk("div", "ideas");
  IDEAS().forEach(([head, sub, prompt]) => {
    const b = mk("button"); b.type = "button";
    b.appendChild(mk("b", null, head)); b.appendChild(mk("span", null, sub));
    b.onclick = () => { input.value = prompt; autosize(); input.focus(); input.setSelectionRange(prompt.length, prompt.length); };
    ideas.appendChild(b);
  });
  d.appendChild(ideas);
  const tips = mk("small");
  [["Enter", t(" send · ", " kirim · ")], ["/", t(" commands · ", " perintah · ")], ["@", t(" files · ", " file · ")], ["!", t(" shell · ", " command · ")],
   ["Ctrl+V", t(" paste an image, or drag files here", " tempel gambar, atau seret file ke sini")]]
    .forEach(([k, t]) => { tips.appendChild(mk("kbd", null, k)); tips.appendChild(document.createTextNode(t)); });
  d.appendChild(tips);
  return d;
}

// ---------- themes: a menu in the top bar; the choice is remembered in this browser ----------
// The list of themes (id -> [colour scheme, effects]) is CCM_THEMES from the page's first script, which also applies
// the saved theme before the first paint (ccmTheme). Here: names, swatches (background, accent, text) and the menu.
const ICON_MOON = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M233.54,142.23a8,8,0,0,0-8-2,88.08,88.08,0,0,1-109.8-109.8,8,8,0,0,0-10-10,104.84,104.84,0,0,0-52.91,37A104,104,0,0,0,136,224a103.09,103.09,0,0,0,62.52-20.88,104.84,104.84,0,0,0,37-52.91A8,8,0,0,0,233.54,142.23ZM188.9,190.34A88,88,0,0,1,65.66,67.11a89,89,0,0,1,31.4-26A106,106,0,0,0,96,56,104.11,104.11,0,0,0,200,160a106,106,0,0,0,14.92-1.06A89,89,0,0,1,188.9,190.34Z"/></svg>';
const ICON_SUN = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M120,40V16a8,8,0,0,1,16,0V40a8,8,0,0,1-16,0Zm72,88a64,64,0,1,1-64-64A64.07,64.07,0,0,1,192,128Zm-16,0a48,48,0,1,0-48,48A48.05,48.05,0,0,0,176,128ZM58.34,69.66A8,8,0,0,0,69.66,58.34l-16-16A8,8,0,0,0,42.34,53.66Zm0,116.68-16,16a8,8,0,0,0,11.32,11.32l16-16a8,8,0,0,0-11.32-11.32ZM192,72a8,8,0,0,0,5.66-2.34l16-16a8,8,0,0,0-11.32-11.32l-16,16A8,8,0,0,0,192,72Zm5.66,114.34a8,8,0,0,0-11.32,11.32l16,16a8,8,0,0,0,11.32-11.32ZM48,128a8,8,0,0,0-8-8H16a8,8,0,0,0,0,16H40A8,8,0,0,0,48,128Zm80,80a8,8,0,0,0-8,8v24a8,8,0,0,0,16,0V216A8,8,0,0,0,128,208Zm112-88H216a8,8,0,0,0,0,16h24a8,8,0,0,0,0-16Z"/></svg>';
const ICON_AUTO = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M208,40H48A24,24,0,0,0,24,64V176a24,24,0,0,0,24,24H208a24,24,0,0,0,24-24V64A24,24,0,0,0,208,40Zm8,136a8,8,0,0,1-8,8H48a8,8,0,0,1-8-8V64a8,8,0,0,1,8-8H208a8,8,0,0,1,8,8Zm-48,48a8,8,0,0,1-8,8H96a8,8,0,0,1,0-16h64A8,8,0,0,1,168,224Z"/></svg>';
const THEMES = {
  dark: [() => t("Neon space", "Neon luar angkasa"), ICON_MOON, ["#02040C", "#38BDFF", "#E8F3FF"]],
  midnight: [() => t("Midnight", "Tengah malam"), ICON_MOON, ["#0A0A0B", "#8AB4FF", "#EDEDEF"]],
  synthwave: [() => "Synthwave", ICON_MOON, ["#0B0416", "#FF6AD5", "#F7ECFF"]],
  aurora: [() => "Aurora", ICON_MOON, ["#020A0C", "#3CF0BE", "#E6FFF8"]],
  contrast: [() => t("High contrast", "Kontras tinggi"), ICON_MOON, ["#000000", "#FFE600", "#FFFFFF"]],
  light: [() => t("Light", "Terang"), ICON_SUN, ["#FFFFFF", "#1D4ED8", "#0A0A0A"]],
  paper: [() => t("Paper", "Kertas"), ICON_SUN, ["#FBF7EE", "#A84A08", "#2B2118"]],
  auto: [() => t("Match the system", "Ikuti sistem"), ICON_AUTO, null],
};
const THEME_GROUPS = () => [[t("Dark", "Gelap"), ["dark", "midnight", "synthwave", "aurora", "contrast"]], [t("Light", "Terang"), ["light", "paper"]], ["", ["auto"]]];
const sysLight = window.matchMedia("(prefers-color-scheme: light)");
function themeMode() { try { const t = localStorage.getItem("ccmini.theme"); return THEMES[t] ? t : "dark"; } catch (e) { return "dark"; } }
function applyTheme() {
  const mode = themeMode(), b = $("themebtn");
  window.ccmTheme(mode);
  b.innerHTML = THEMES[mode][1];
  b.title = t("Theme: ", "Tema: ") + THEMES[mode][0]() + t(" (click to change)", " (klik untuk ganti)"); b.setAttribute("aria-label", b.title);
  document.querySelectorAll("#thememenu [data-theme-id]").forEach(x => x.setAttribute("aria-checked", x.dataset.themeId === mode ? "true" : "false"));
}
function setTheme(mode) {
  try {
    localStorage.setItem("ccmini.theme", mode);
    // "Match the system" switches between the dark and the light theme picked last
    if (mode !== "auto") localStorage.setItem("ccmini.theme." + window.CCM_THEMES[mode][0], mode);
  } catch (e) { /* tanpa storage: tema berlaku sampai halaman dimuat ulang */ }
  if (themeMode() !== mode) { window.ccmTheme(mode); return; }  // storage ditolak browser: tetap terapkan untuk sesi ini
  applyTheme(); announce(t("Theme: ", "Tema: ") + THEMES[mode][0]());
}
function buildThemes() {  // isi menu tema (dibangun ulang saat bahasa berganti)
  const m = $("thememenu"), cur = themeMode();
  m.textContent = "";
  THEME_GROUPS().forEach(([head, ids], gi) => {
    if (gi) m.appendChild(mk("div", "menu-sep"));
    if (head) m.appendChild(mk("div", "menu-head", head));
    ids.forEach(id => {
      const [name, , sw] = THEMES[id], b = mk("button");
      b.type = "button"; b.setAttribute("role", "menuitemradio"); b.setAttribute("aria-checked", id === cur ? "true" : "false"); b.dataset.themeId = id;
      const chip = mk("span", "sw" + (sw ? "" : " auto")); chip.setAttribute("aria-hidden", "true");
      if (sw) { chip.style.background = sw[0]; [sw[1], sw[2]].forEach(c => { const dot = mk("i"); dot.style.background = c; chip.appendChild(dot); }); }
      const tick = mk("span", "tick"); tick.innerHTML = ICON_OK; tick.setAttribute("aria-hidden", "true");
      b.append(chip, mk("span", "nm", name()), tick);
      b.onclick = () => setTheme(id);  // menu tetap terbuka: beberapa tema bisa dicoba berturut-turut (Esc / klik di luar = tutup)
      m.appendChild(b);
    });
  });
}
sysLight.addEventListener("change", applyTheme);
function links(root) { root.querySelectorAll("a[href]").forEach(a => { a.target = "_blank"; a.rel = "noopener noreferrer"; }); }

// ---------- menyalin: tombol salin + /copy ----------
const ICON_COPY = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M216,32H88a8,8,0,0,0-8,8V80H40a8,8,0,0,0-8,8V216a8,8,0,0,0,8,8H168a8,8,0,0,0,8-8V176h40a8,8,0,0,0,8-8V40A8,8,0,0,0,216,32ZM160,208H48V96H160Zm48-48H176V88a8,8,0,0,0-8-8H96V48H208Z"/></svg>';
const ICON_OK = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M229.66,77.66l-128,128a8,8,0,0,1-11.32,0l-56-56a8,8,0,0,1,11.32-11.32L96,188.69,218.34,66.34a8,8,0,0,1,11.32,11.32Z"/></svg>';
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
function copyBtn(tip, getText, label) {  // label: teks di samping ikon (mis. "Salin" di bawah jawaban)
  const b = mk("button", "cpy" + (label ? " wide" : "")); b.type = "button";
  const paint = (svg, text) => { b.innerHTML = svg; if (label) b.appendChild(document.createTextNode(text)); };
  paint(ICON_COPY, label);
  b.dataset.tip = tip; b.setAttribute("aria-label", tip);
  b.onclick = async (e) => {
    e.stopPropagation();
    const ok = await copyText(getText());
    paint(ok ? ICON_OK : ICON_COPY, ok ? t("Copied", "Disalin") : label); b.classList.toggle("ok", ok); b.classList.toggle("fail", !ok);
    b.dataset.tip = ok ? t("Copied", "Disalin") : t("Copy failed", "Gagal menyalin");
    clearTimeout(b._t);
    b._t = setTimeout(() => { paint(ICON_COPY, label); b.classList.remove("ok", "fail"); b.dataset.tip = tip; }, 1600);
  };
  return b;
}
function toast(text, kind) {
  if (kind === "err") {  // error: tetap terlihat sampai ditutup (tidak hilang sebelum sempat dibaca)
    $("errtext").textContent = text; $("errtoast").hidden = false; return;
  }
  const t = $("toast"); t.innerHTML = kind ? icon(kind === "ok" ? "check-circle" : kind) : "";
  t.appendChild(document.createTextNode(text)); t.classList.add("on");
  clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove("on"), 3000);
}
function announce(text) {  // pembaca layar: status penting diumumkan tanpa memindahkan fokus
  const r = $("sr"); r.textContent = ""; clearTimeout(r._t); r._t = setTimeout(() => { r.textContent = text; }, 100);  // juga di tab latar belakang
}
$("errclose").onclick = () => { $("errtoast").hidden = true; input.focus({ preventScroll: true }); };
const COPY_FAILED = () => t("Copy failed: use the copy button on the code block", "Gagal menyalin: pakai tombol salin di blok kodenya");
function codeText(pre) { return pre.textContent.replace(/\n$/, ""); }  // tanpa Enter di akhir: aman ditempel di terminal
function copyCmd(text) {  // "/copy" / "/copy N" diketik di kolom pesan: disalin di browser, tidak dikirim ke Claude
  const m = text.match(/^\/copy(?:\s+(\S+))?$/i);
  if (!m) return false;
  let what = t("Claude's last answer", "Jawaban terakhir Claude"), val = answers[answers.length - 1];
  if (m[1]) {
    const pre = /^\d+$/.test(m[1]) ? chat.querySelector('pre[data-copy="' + m[1] + '"]') : null;
    what = t("Code block ", "Blok kode ") + m[1]; val = pre ? codeText(pre) : undefined;
  }
  if (val === undefined) toast(m[1] ? t("There's no code block " + m[1] + " (see the number on each code block's copy button)",
    "Blok kode " + m[1] + " tidak ada (lihat nomor di tombol salin tiap blok kode)") : t("No answer from Claude to copy yet", "Belum ada jawaban Claude untuk disalin"));
  else copyText(val).then(ok => toast(ok ? what + t(" copied", " disalin") : COPY_FAILED(), ok ? "ok" : "err"));
  return true;
}

// ---------- sidebar riwayat obrolan ----------
let sessTimer = null, sessCurrent = "";
const sideWide = () => window.matchMedia("(min-width: 860px)").matches;
const sideOpen = () => document.body.classList.contains("side-open");
const SIDE_KEY = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘B" : "Ctrl+B";
function setSide(open, remember) {
  document.body.classList.toggle("side-open", open);
  $("sidetoggle").setAttribute("aria-pressed", open ? "true" : "false");
  sideTips();
  $("side").inert = !open;  // tersembunyi: isinya tidak bisa difokus lewat Tab
  $("side").setAttribute("aria-hidden", open ? "false" : "true");
  if (remember) { try { localStorage.setItem("ccmini.side", open ? "1" : "0"); } catch (e) { /* tanpa storage */ } }
  if (open) loadSessions();
}
function sideTips() {
  const open = sideOpen();
  const tip = (open ? t("Hide", "Sembunyikan") : t("Show", "Tampilkan")) + t(" chat history (", " riwayat obrolan (") + SIDE_KEY + ")";
  ["sidetoggle", "sidehide"].forEach(id => { $(id).title = tip; $(id).setAttribute("aria-label", tip); });
}
const ICON_EDIT = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M227.31,73.37,182.63,28.68a16,16,0,0,0-22.63,0L36.69,152A15.86,15.86,0,0,0,32,163.31V208a16,16,0,0,0,16,16H92.69A15.86,15.86,0,0,0,104,219.31L227.31,96a16,16,0,0,0,0-22.63ZM92.69,208H48V163.31l88-88L180.69,120ZM192,108.68,147.31,64l24-24L216,84.68Z"/></svg>';
const LOGO_S = document.querySelector(".brand .logo").outerHTML.replace('class="logo"', 'class="logo" aria-hidden="true"');
const LOGO = '<svg class="logo" viewBox="0 0 256 256" aria-hidden="true"><mask id="lgma" maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256"><rect width="256" height="256" fill="#fff"/><g fill="#000"><circle cx="128" cy="43.2" r="17"/><circle cx="201.4" cy="170.4" r="17"/><circle cx="54.6" cy="170.4" r="17"/></g><path d="M252 128A124 30 0 0 1 4 128" fill="none" stroke="#000" stroke-width="23"/></mask><mask id="lgmb" maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256"><rect width="256" height="256" fill="#fff"/><g transform="translate(128 128) scale(0.8) translate(-128 -128)" fill="none" stroke="#000" stroke-width="30"><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(90 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(30 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(150 128 128)"/></g><g fill="#000"><circle cx="128" cy="128" r="25"/><circle cx="128" cy="43.2" r="17"/><circle cx="201.4" cy="170.4" r="17"/><circle cx="54.6" cy="170.4" r="17"/></g></mask><g mask="url(#lgmb)"><path d="M252 128A124 30 0 0 0 4 128" class="lr" stroke-width="11" stroke-linecap="round"/></g><g mask="url(#lgma)"><g transform="translate(128 128) scale(0.8) translate(-128 -128)" class="lo" stroke-width="15"><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(90 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(30 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(150 128 128)"/></g></g><g class="la"><circle cx="128" cy="128" r="19"/><circle cx="128" cy="43.2" r="11"/><circle cx="201.4" cy="170.4" r="11"/><circle cx="54.6" cy="170.4" r="11"/></g><path d="M252 128A124 30 0 0 1 4 128" class="lr" stroke-width="11" stroke-linecap="round"/></svg>';  // logo atom (layar kosong)
const ICONS = {"folder-simple": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M216,72H130.67L102.93,51.2a16.12,16.12,0,0,0-9.6-3.2H40A16,16,0,0,0,24,64V200a16,16,0,0,0,16,16H216.89A15.13,15.13,0,0,0,232,200.89V88A16,16,0,0,0,216,72Zm0,128H40V64H93.33L123.2,86.4A8,8,0,0,0,128,88h88Z\"/></svg>", "lock-simple": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M208,80H176V56a48,48,0,0,0-96,0V80H48A16,16,0,0,0,32,96V208a16,16,0,0,0,16,16H208a16,16,0,0,0,16-16V96A16,16,0,0,0,208,80ZM96,56a32,32,0,0,1,64,0V80H96ZM208,208H48V96H208V208Z\"/></svg>", "question": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M140,180a12,12,0,1,1-12-12A12,12,0,0,1,140,180ZM128,72c-22.06,0-40,16.15-40,36v4a8,8,0,0,0,16,0v-4c0-11,10.77-20,24-20s24,9,24,20-10.77,20-24,20a8,8,0,0,0-8,8v8a8,8,0,0,0,16,0v-.72c18.24-3.35,32-17.9,32-35.28C168,88.15,150.06,72,128,72Zm104,56A104,104,0,1,1,128,24,104.11,104.11,0,0,1,232,128Zm-16,0a88,88,0,1,0-88,88A88.1,88.1,0,0,0,216,128Z\"/></svg>", "list-checks": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M224,128a8,8,0,0,1-8,8H128a8,8,0,0,1,0-16h88A8,8,0,0,1,224,128ZM128,72h88a8,8,0,0,0,0-16H128a8,8,0,0,0,0,16Zm88,112H128a8,8,0,0,0,0,16h88a8,8,0,0,0,0-16ZM82.34,42.34,56,68.69,45.66,58.34A8,8,0,0,0,34.34,69.66l16,16a8,8,0,0,0,11.32,0l32-32A8,8,0,0,0,82.34,42.34Zm0,64L56,132.69,45.66,122.34a8,8,0,0,0-11.32,11.32l16,16a8,8,0,0,0,11.32,0l32-32a8,8,0,0,0-11.32-11.32Zm0,64L56,196.69,45.66,186.34a8,8,0,0,0-11.32,11.32l16,16a8,8,0,0,0,11.32,0l32-32a8,8,0,0,0-11.32-11.32Z\"/></svg>", "file-text": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M213.66,82.34l-56-56A8,8,0,0,0,152,24H56A16,16,0,0,0,40,40V216a16,16,0,0,0,16,16H200a16,16,0,0,0,16-16V88A8,8,0,0,0,213.66,82.34ZM160,51.31,188.69,80H160ZM200,216H56V40h88V88a8,8,0,0,0,8,8h48V216Zm-32-80a8,8,0,0,1-8,8H96a8,8,0,0,1,0-16h64A8,8,0,0,1,168,136Zm0,32a8,8,0,0,1-8,8H96a8,8,0,0,1,0-16h64A8,8,0,0,1,168,168Z\"/></svg>", "image": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40Zm0,16V158.75l-26.07-26.06a16,16,0,0,0-22.63,0l-20,20-44-44a16,16,0,0,0-22.62,0L40,149.37V56ZM40,172l52-52,80,80H40Zm176,28H194.63l-36-36,20-20L216,181.38V200ZM144,100a12,12,0,1,1,12,12A12,12,0,0,1,144,100Z\"/></svg>", "play": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M232.4,114.49,88.32,26.35a16,16,0,0,0-16.2-.3A15.86,15.86,0,0,0,64,39.87V216.13A15.94,15.94,0,0,0,80,232a16.07,16.07,0,0,0,8.36-2.35L232.4,141.51a15.81,15.81,0,0,0,0-27ZM80,215.94V40l143.83,88Z\"/></svg>", "check": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M229.66,77.66l-128,128a8,8,0,0,1-11.32,0l-56-56a8,8,0,0,1,11.32-11.32L96,188.69,218.34,66.34a8,8,0,0,1,11.32,11.32Z\"/></svg>", "git-pull-request": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M104,64A32,32,0,1,0,64,95v66a32,32,0,1,0,16,0V95A32.06,32.06,0,0,0,104,64ZM56,64A16,16,0,1,1,72,80,16,16,0,0,1,56,64ZM88,192a16,16,0,1,1-16-16A16,16,0,0,1,88,192Zm120-31V110.63a23.85,23.85,0,0,0-7-17L163.31,56H192a8,8,0,0,0,0-16H144a8,8,0,0,0-8,8V96a8,8,0,0,0,16,0V67.31L189.66,105a8,8,0,0,1,2.34,5.66V161a32,32,0,1,0,16,0Zm-8,47a16,16,0,1,1,16-16A16,16,0,0,1,200,208Z\"/></svg>", "magnifying-glass": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M229.66,218.34l-50.07-50.06a88.11,88.11,0,1,0-11.31,11.31l50.06,50.07a8,8,0,0,0,11.32-11.32ZM40,112a72,72,0,1,1,72,72A72.08,72.08,0,0,1,40,112Z\"/></svg>", "stop": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M200,40H56A16,16,0,0,0,40,56V200a16,16,0,0,0,16,16H200a16,16,0,0,0,16-16V56A16,16,0,0,0,200,40Zm0,160H56V56H200V200Z\"/></svg>", "target": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M221.87,83.16A104.1,104.1,0,1,1,195.67,49l22.67-22.68a8,8,0,0,1,11.32,11.32l-96,96a8,8,0,0,1-11.32-11.32l27.72-27.72a40,40,0,1,0,17.87,31.09,8,8,0,1,1,16-.9,56,56,0,1,1-22.38-41.65L184.3,60.39a87.88,87.88,0,1,0,23.13,29.67,8,8,0,0,1,14.44-6.9Z\"/></svg>", "arrow-counter-clockwise": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M224,128a96,96,0,0,1-94.71,96H128A95.38,95.38,0,0,1,62.1,197.8a8,8,0,0,1,11-11.63A80,80,0,1,0,71.43,71.39a3.07,3.07,0,0,1-.26.25L44.59,96H72a8,8,0,0,1,0,16H24a8,8,0,0,1-8-8V56a8,8,0,0,1,16,0V85.8L60.25,60A96,96,0,0,1,224,128Z\"/></svg>", "warning-circle": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm0,192a88,88,0,1,1,88-88A88.1,88.1,0,0,1,128,216Zm-8-80V80a8,8,0,0,1,16,0v56a8,8,0,0,1-16,0Zm20,36a12,12,0,1,1-12-12A12,12,0,0,1,140,172Z\"/></svg>", "check-circle": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M173.66,98.34a8,8,0,0,1,0,11.32l-56,56a8,8,0,0,1-11.32,0l-24-24a8,8,0,0,1,11.32-11.32L112,148.69l50.34-50.35A8,8,0,0,1,173.66,98.34ZM232,128A104,104,0,1,1,128,24,104.11,104.11,0,0,1,232,128Zm-16,0a88,88,0,1,0-88,88A88.1,88.1,0,0,0,216,128Z\"/></svg>", "paperclip": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M209.66,122.34a8,8,0,0,1,0,11.32l-82.05,82a56,56,0,0,1-79.2-79.21L147.67,35.73a40,40,0,1,1,56.61,56.55L105,193A24,24,0,1,1,71,159L154.3,74.38A8,8,0,1,1,165.7,85.6L82.39,170.31a8,8,0,1,0,11.27,11.36L192.93,81A24,24,0,1,0,159,47L59.76,147.68a40,40,0,1,0,56.53,56.62l82.06-82A8,8,0,0,1,209.66,122.34Z\"/></svg>", "map-pin": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M128,64a40,40,0,1,0,40,40A40,40,0,0,0,128,64Zm0,64a24,24,0,1,1,24-24A24,24,0,0,1,128,128Zm0-112a88.1,88.1,0,0,0-88,88c0,31.4,14.51,64.68,42,96.25a254.19,254.19,0,0,0,41.45,38.3,8,8,0,0,0,9.18,0A254.19,254.19,0,0,0,174,200.25c27.45-31.57,42-64.85,42-96.25A88.1,88.1,0,0,0,128,16Zm0,206c-16.53-13-72-60.75-72-118a72,72,0,0,1,144,0C200,161.23,144.53,209,128,222Z\"/></svg>", "git-diff": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M112,152a8,8,0,0,0-8,8v28.69L66.34,151A8,8,0,0,1,64,145.37V95a32,32,0,1,0-16,0v50.38a23.85,23.85,0,0,0,7,17L92.69,200H64a8,8,0,0,0,0,16h48a8,8,0,0,0,8-8V160A8,8,0,0,0,112,152ZM40,64A16,16,0,1,1,56,80,16,16,0,0,1,40,64Zm168,97V110.63a23.85,23.85,0,0,0-7-17L163.31,56H192a8,8,0,0,0,0-16H144a8,8,0,0,0-8,8V96a8,8,0,0,0,16,0V67.31L189.66,105a8,8,0,0,1,2.34,5.66V161a32,32,0,1,0,16,0Zm-8,47a16,16,0,1,1,16-16A16,16,0,0,1,200,208Z\"/></svg>", "info": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm0,192a88,88,0,1,1,88-88A88.1,88.1,0,0,1,128,216Zm16-40a8,8,0,0,1-8,8,16,16,0,0,1-16-16V128a8,8,0,0,1,0-16,16,16,0,0,1,16,16v40A8,8,0,0,1,144,176ZM112,84a12,12,0,1,1,12,12A12,12,0,0,1,112,84Z\"/></svg>", "x": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z\"/></svg>"};
ICONS["pencil-simple"] = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M227.31,73.37,182.63,28.68a16,16,0,0,0-22.63,0L36.69,152A15.86,15.86,0,0,0,32,163.31V208a16,16,0,0,0,16,16H92.69A15.86,15.86,0,0,0,104,219.31L227.31,96a16,16,0,0,0,0-22.63ZM92.69,208H48V163.31l88-88L180.69,120ZM192,108.68,147.31,64l24-24L216,84.68Z"/></svg>';
ICONS["eye"] = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M247.31,124.76c-.35-.79-8.82-19.58-27.65-38.41C194.57,61.26,162.88,48,128,48S61.43,61.26,36.34,86.35C17.51,105.18,9,124,8.69,124.76a8,8,0,0,0,0,6.5c.35.79,8.82,19.57,27.65,38.4C61.43,194.74,93.12,208,128,208s66.57-13.26,91.66-38.34c18.83-18.83,27.3-37.61,27.65-38.4A8,8,0,0,0,247.31,124.76ZM128,192c-30.78,0-57.67-11.19-79.93-33.25A133.47,133.47,0,0,1,25,128,133.33,133.33,0,0,1,48.07,97.25C70.33,75.19,97.22,64,128,64s57.67,11.19,79.93,33.25A133.46,133.46,0,0,1,231.05,128C223.84,141.46,192.43,192,128,192Zm0-112a48,48,0,1,0,48,48A48.05,48.05,0,0,0,128,80Zm0,80a32,32,0,1,1,32-32A32,32,0,0,1,128,160Z"/></svg>';
const icon = (name) => ICONS[name] || "";
const EMOJI_LEAD = /^[\p{Extended_Pictographic}\u2190-\u21FF\u2300-\u23FF\u25A0-\u25FF\u2700-\u27BF\uFE0F\u200D]+\s*/u;  // emoji di awal teks dari server -> diganti ikon SVG
const ICON_X = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z"/></svg>';
const ICON_TRASH = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M216,48H176V40a24,24,0,0,0-24-24H104A24,24,0,0,0,80,40v8H40a8,8,0,0,0,0,16h8V208a16,16,0,0,0,16,16H192a16,16,0,0,0,16-16V64h8a8,8,0,0,0,0-16ZM96,40a8,8,0,0,1,8-8h48a8,8,0,0,1,8,8v8H96Zm96,168H64V64H192ZM112,104v64a8,8,0,0,1-16,0V104a8,8,0,0,1,16,0Zm48,0v64a8,8,0,0,1-16,0V104a8,8,0,0,1,16,0Z"/></svg>';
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
    nav.appendChild(mk("div", "sess-empty", q ? t("No matching conversations.", "Tidak ada percakapan yang cocok.") : t("No conversations in this folder yet.", "Belum ada percakapan di folder ini.")));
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
  if (ts >= start) return t("Today", "Hari ini");
  if (ts >= start - 86400) return t("Yesterday", "Kemarin");
  if (ts >= start - 6 * 86400) return t("Last 7 days", "7 hari terakhir");
  return t("Older", "Lebih lama");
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
  const live = !cur && st.slots.some(x => x.session === it.id);
  open.appendChild(mk("span", "w", it.when + (it.branch ? " · ⎇ " + it.branch : "") + (live ? t(" · open", " · sedang terbuka") : "")));
  if (cur) open.setAttribute("aria-current", "true");
  open.onclick = () => { if (it.id !== sessCurrent) goConversation("/resume " + it.id, row); };
  const acts = mk("div", "acts");
  acts.appendChild(iconBtn(ICON_EDIT, t("Rename", "Ganti nama"), () => startRename(row, it)));
  const del = iconBtn(ICON_TRASH, cur ? t("The open conversation can't be deleted", "Percakapan yang sedang dibuka tidak bisa dihapus") : t("Delete conversation", "Hapus percakapan"),
    () => deleteSession(it), "del");
  del.disabled = cur;
  acts.appendChild(del);
  row.append(open, acts);
  return row;
}
function startRename(row, it) {
  const inp = mk("input", "rename"); inp.value = it.title; inp.maxLength = 100; inp.setAttribute("aria-label", t("Conversation name", "Nama percakapan"));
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
      if (r.ok) { it.title = title; toast(t("Conversation renamed", "Nama percakapan diubah"), "ok"); } else toast(r.error || t("Could not rename", "Gagal mengganti nama"), "err");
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
  if (!confirm(t('Delete conversation "', 'Hapus percakapan "') + it.title
    + t('"?\n\nIt will be deleted permanently and can\'t be restored.', '"?\n\nPercakapan ini dihapus permanen dan tidak bisa dikembalikan.'))) return;
  const r = await post("delete", { id: it.id });
  if (r.ok) { sessItems = sessItems.filter(x => x.id !== it.id); renderSessions(); toast(t("Conversation deleted", "Percakapan dihapus"), "ok"); }
  else toast(r.error || t("Could not delete", "Gagal menghapus"), "err");
}
function refreshSessions() { clearTimeout(sessTimer); sessTimer = setTimeout(loadSessions, 300); }
let switchTimer = null;
function switching(on) {  // umpan balik langsung saat pindah / mulai percakapan, sampai lembar barunya datang
  chat.classList.toggle("switching", on);
  clearTimeout(switchTimer);
  if (on) switchTimer = setTimeout(() => chat.classList.remove("switching"), 8000);
}
function chooseDialog(title, body, options) {  // [{value, label, note}] -> Promise<value | null> (Esc / Batal = null)
  const dlg = $("choice"), opts = $("choiceopts");
  $("choicetitle").textContent = title; $("choicebody").textContent = body || ""; $("choicebody").hidden = !body;
  opts.textContent = "";
  options.forEach(o => {
    const b = mk("button", o.primary ? "primary" : null); b.type = "submit"; b.value = o.value;
    b.appendChild(mk("span", null, o.label)); if (o.note) b.appendChild(mk("small", null, o.note));
    opts.appendChild(b);
  });
  return new Promise(resolve => {
    dlg.returnValue = "";
    dlg.onclose = () => { resolve(dlg.returnValue && dlg.returnValue !== "cancel" ? dlg.returnValue : null); };
    dlg.showModal();
  });
}
async function spawnConversation(resume) {
  let where = "same";
  if (!resume && st.isGit) {
    where = await chooseDialog(t("New conversation while Claude is working", "Percakapan baru selagi Claude bekerja"),
      t("The running conversation keeps going. If both will change files, a separate worktree prevents conflicts.",
        "Percakapan yang sedang berjalan tidak dihentikan. Kalau keduanya akan mengubah file, worktree terpisah mencegah bentrok."),
      [{ value: "same", label: t("In the same folder", "Di folder yang sama"), primary: true,
         note: t("Quick; good for questions or tasks that don't touch the same files", "Cepat; cocok untuk bertanya atau tugas yang tidak mengubah file yang sama") },
       { value: "worktree", label: t("In a separate worktree", "Di worktree terpisah"),
         note: t("Its own folder & branch (ccm/paralel-…); merge it later with /pr or git merge", "Folder & branch sendiri (ccm/paralel-…); gabungkan nanti lewat /pr atau git merge") },
       { value: "cancel", label: t("Cancel", "Batal") }]);
    if (!where) return;
  }
  if (where === "worktree") toast(t("Creating a worktree…", "Membuat worktree…"), "info");
  const r = await post("spawn", resume ? { resume } : where === "worktree" ? { worktree: true } : {});
  if (r.ok) {
    switchSlot(r.slot);
    toast(r.worktree ? t("New conversation in worktree ", "Percakapan baru di worktree ") + r.worktree + " (branch " + r.branch + ")"
      : resume ? t("Conversation opened alongside; the other one keeps running", "Percakapan dibuka berdampingan; yang tadi tetap berjalan")
      : t("New conversation opened; the other one keeps running", "Percakapan baru dibuka; yang tadi tetap berjalan"), "ok");
  } else toast(r.error || t("Couldn't open a new conversation", "Tidak bisa membuka percakapan baru"), "err");
}
function goConversation(cmd, item) {
  const resume = cmd.startsWith("/resume ") ? cmd.slice(8).trim() : "";
  const there = resume && st.slots.find(x => x.session === resume);
  if (there) { switchSlot(there.id); if (!sideWide()) setSide(false, false); return; }  // sudah terbuka di percakapan lain
  if (st.busy || st.asking || st.tasks.length) {  // Claude sedang bekerja: buka percakapan paralel, jangan hentikan
    if (!sideWide()) setSide(false, false);
    spawnConversation(resume);
    return;
  }
  if (!guard(cmd.split(" ")[0])) return;
  if (item) { document.querySelectorAll("#sessions .sess.on").forEach(b => b.classList.remove("on")); item.classList.add("on"); }
  if (!st.busy) switching(true);  // saat Claude bekerja perintahnya antre, jadi layar belum berganti
  sendCmd(cmd).then(r => { if (refusal(r)) { switching(false); loadSessions(); } });  // tidak terkirim: layar tidak dibiarkan meredup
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
const ICON_BELL = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M221.8,175.94C216.25,166.38,208,139.33,208,104a80,80,0,1,0-160,0c0,35.34-8.26,62.38-13.81,71.94A16,16,0,0,0,48,200H88.81a40,40,0,0,0,78.38,0H208a16,16,0,0,0,13.8-24.06ZM128,216a24,24,0,0,1-22.62-16h45.24A24,24,0,0,1,128,216ZM48,184c7.7-13.24,16-43.92,16-80a64,64,0,1,1,128,0c0,36.05,8.28,66.73,16,80Z"/></svg>';
const ICON_BELL_OFF = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M53.92,34.62A8,8,0,1,0,42.08,45.38L58.82,63.8A79.59,79.59,0,0,0,48,104c0,35.34-8.26,62.38-13.81,71.94A16,16,0,0,0,48,200H88.8a40,40,0,0,0,78.4,0h15.44l19.44,21.38a8,8,0,1,0,11.84-10.76ZM128,216a24,24,0,0,1-22.62-16h45.24A24,24,0,0,1,128,216ZM48,184c7.7-13.24,16-43.92,16-80a63.65,63.65,0,0,1,6.26-27.62L168.09,184Zm166-4.73a8.13,8.13,0,0,1-2.93.55,8,8,0,0,1-7.44-5.08C196.35,156.19,192,129.75,192,104A64,64,0,0,0,96.43,48.31a8,8,0,0,1-7.9-13.91A80,80,0,0,1,208,104c0,35.35,8.05,58.59,10.52,64.88A8,8,0,0,1,214,179.25Z"/></svg>';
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
      const n = new Notification(head, { body: body || "", tag: "claude-code-mini", icon: (document.querySelector('link[rel="icon"]') || {}).href });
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
  b.title = t("Notifications + sound when Claude finishes or asks for permission (while this tab is in the background): ",
    "Notifikasi + bunyi saat Claude selesai atau minta izin (kalau tab ini tidak dilihat): ") + (on ? t("on", "aktif") : t("off", "mati"));
  b.setAttribute("aria-label", b.title); b.setAttribute("aria-pressed", on ? "true" : "false");
}

// ---------- lampiran: tombol 📎, seret ke jendela, tempel ----------
const pending = [];
function renderChips() {
  const c = $("chips");
  c.textContent = "";
  pending.forEach((a, i) => {
    const ch = mk("div", "chip" + (a.state === "busy" ? " busy" : a.state === "err" ? " err" : ""));
    if (a.url) { const im = mk("img"); im.src = a.url; im.alt = ""; ch.appendChild(im); }
    ch.appendChild(mk("span", "n", a.state === "busy" ? t("Uploading ", "Mengunggah ") + a.name + "…" : a.state === "err" ? a.name + ": " + a.error : a.name));
    const x = mk("button", null, "×"); x.type = "button"; x.title = t("Remove attachment", "Lepas lampiran"); x.setAttribute("aria-label", t("Remove ", "Lepas ") + a.name);
    x.onclick = () => { pending.splice(i, 1); if (a.url) URL.revokeObjectURL(a.url); renderChips(); };
    ch.appendChild(x);
    c.appendChild(ch);
  });
}
function addFiles(files) {
  [...files].forEach(f => {
    if (f.size > 25 * 1024 * 1024) {  // jangan memuat file raksasa ke memori hanya untuk ditolak server
      pending.push({ name: f.name || "file", state: "err", error: t("too large (max 25 MB)", "terlalu besar (maks 25 MB)"), url: "" }); renderChips();
      return;
    }
    const a = { name: f.name || t("image.png", "gambar.png"), state: "busy", url: (f.type || "").startsWith("image/") ? URL.createObjectURL(f) : "" };
    pending.push(a); renderChips();
    const rd = new FileReader();
    rd.onload = async () => {
      const r = await post("upload", { name: a.name, data: rd.result });
      if (r.ok) Object.assign(a, { state: "ok", path: r.path, name: r.name, image: r.image });
      else Object.assign(a, { state: "err", error: r.error || t("upload failed", "gagal diunggah") });
      renderChips();
    };
    rd.onerror = () => { Object.assign(a, { state: "err", error: t("can't be read", "tidak bisa dibaca") }); renderChips(); };
    rd.readAsDataURL(f);
  });
}

let lightboxOpener = null;
function closeLightbox() {
  $("lightbox").classList.remove("on");
  if (lightboxOpener && document.contains(lightboxOpener)) lightboxOpener.focus(); else input.focus();
  lightboxOpener = null;
}
function showImage(src, name) {
  lightboxOpener = document.activeElement;
  const lb = $("lightbox"), im = lb.querySelector("img");
  im.src = src; im.alt = name || ""; lb.classList.add("on"); lb.focus();
}
$("lightbox").onclick = closeLightbox;

// ---------- streaming: jawaban yang sedang ditulis ----------
function attachEdit(bubble, uuid) {  // "Edit dari sini": percakapan (dan file) kembali ke sebelum pesan ini
  if (!bubble || bubble.dataset.uuid) return;
  bubble.dataset.uuid = uuid;
  const row = mk("div", "uacts");
  const b = mk("button", "cpy edit"); b.type = "button"; b.dataset.tip = t("Edit from here", "Edit dari sini");
  b.setAttribute("aria-label", t("Edit from here: rewind the conversation to before this message, then change it",
    "Edit dari sini: kembalikan percakapan ke sebelum pesan ini, lalu ubah pesannya"));
  b.innerHTML = icon("pencil-simple"); b.onclick = () => sendCmd("/edit " + uuid);
  row.appendChild(b); bubble.after(row);
}
function speaker() {  // jawaban AI selalu ditandai: label "Claude" di awal tiap giliran Claude
  if (lastSpeaker === "claude") return;
  lastSpeaker = "claude";
  const s = mk("div", "speaker"), n = ++logoSeq;
  s.innerHTML = LOGO_S.replace(/lgs/g, "lgs" + n);
  s.appendChild(document.createTextNode("Claude"));
  add(s);
}
function retryBtn(text) {
  const b = mk("button", "cpy retry"); b.type = "button";
  b.title = t("Resend the last request (e.g. if the answer wasn't quite right)", "Kirim ulang permintaan terakhir (mis. kalau jawabannya kurang pas)");
  b.dataset.tip = t("Retry", "Ulangi");
  b.setAttribute("aria-label", t("Retry the last request", "Ulangi permintaan terakhir"));
  b.innerHTML = icon("arrow-counter-clockwise"); b.appendChild(document.createTextNode(t("Retry", "Ulangi")));
  b.onclick = () => { b.remove(); sendCmd(text); };
  return b;
}
function dropDraft() { const d = chat.querySelector(".reply.draft"); if (d) d.remove(); }
function showUpdate(text) {
  if (!text) return;
  $("noticeText").textContent = "⬆ " + text;
  const c = $("noticeCopy"); c.textContent = "";
  c.appendChild(copyBtn(t("Copy command", "Salin perintah"), () => "claude-code-mini --update"));
  $("notice").hidden = false;
}

// ---------- kelompok langkah: kartu tool berturut-turut; yang sudah sukses diciutkan jadi satu baris ----------
let steps = null;  // kelompok yang masih menerima kartu (selama belum ada elemen lain sesudahnya)
const ICON_CARET = '<svg class="ic caret" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M181.66,133.66l-80,80a8,8,0,0,1-11.32-11.32L164.69,128,90.34,53.66a8,8,0,0,1,11.32-11.32l80,80A8,8,0,0,1,181.66,133.66Z"/></svg>';
function stepsGroup() {
  if (steps && steps.el === chat.lastElementChild) return steps;
  const el = mk("div", "steps open"), head = mk("button", "steps-head"), body = mk("div", "steps-body");
  head.type = "button"; head.setAttribute("aria-expanded", "true");
  head.innerHTML = ICON_CARET; head.appendChild(mk("span", "steps-sum"));
  head.onclick = () => { const o = !el.classList.contains("open"); el.classList.toggle("open", o); head.setAttribute("aria-expanded", o ? "true" : "false"); el.dataset.user = "1"; };
  el.append(head, body);
  const stick = nearBottom();
  chat.appendChild(el); lastLog = null;
  toBottom(stick);
  steps = { el, head, body, cards: [] };
  return steps;
}
function stepsSummary(g) {  // "3 langkah · Update ×2 · Bash" (+ "1 gagal" / "berjalan…")
  const counts = new Map();
  g.cards.forEach(c => counts.set(c.dataset.name, (counts.get(c.dataset.name) || 0) + 1));
  const names = [...counts].map(([n, k]) => n + (k > 1 ? " ×" + k : "")).join(" · ");
  const err = g.cards.filter(c => c.classList.contains("err")).length, run = g.cards.some(c => c.classList.contains("run"));
  let s = (g.cards.length === 1 ? names + (g.cards[0].dataset.sum ? " · " + g.cards[0].dataset.sum : "") : g.cards.length + t(" steps · ", " langkah · ") + names);
  if (err) s += " · " + err + t(" failed", " gagal");
  g.head.querySelector(".steps-sum").textContent = s;
  g.el.classList.toggle("err", !!err); g.el.classList.toggle("run", run);
  const open = g.el.classList.contains("open");
  g.head.title = run ? t("Running", "Sedang berjalan")
    : t(open ? "Click to hide the step details" : "Click to show the step details", "Klik untuk " + (open ? "menyembunyikan" : "melihat") + " rincian langkah");
}
function sealSteps() {  // ada elemen lain sesudah kelompok: ciutkan kalau semua langkahnya sukses
  const g = steps;
  if (!g) return;
  steps = null;
  stepsSummary(g);
  if (g.el.dataset.user) return;  // dibuka/ditutup sendiri oleh user: jangan diubah
  const ok = g.cards.every(c => !c.classList.contains("run") && !c.classList.contains("err"));
  g.el.classList.toggle("open", !ok); g.head.setAttribute("aria-expanded", ok ? "false" : "true");
}
function addTool(card) {
  const g = stepsGroup(), stick = nearBottom();
  g.body.appendChild(card); g.cards.push(card); stepsSummary(g);
  toBottom(stick);
}

// ---------- event dari claude-code-mini ----------
const H = {
  user(ev) {  // lampiran tampil sebagai label kecil, bukan daftar path
    lastSpeaker = "user"; lastUserText = ev.text || "";
    setTimeout(() => { if (ev.uuid) attachEdit(chat.querySelector(".user:last-of-type"), ev.uuid); }, 0);
    chat.querySelectorAll(".retry, .retryrow").forEach(x => x.remove());  // giliran baru: tombol ulangi lama tidak relevan
    const d = mk("div", "user"), text = ev.text || "";
    const i = attIndex(text);
    if (i < 0) d.textContent = text;
    else {
      if (i > 0) d.appendChild(document.createTextNode(text.slice(0, i)));
      const att = mk("div", "att");
      text.slice(i).split("\n").filter(l => l.startsWith("- ")).forEach(l => {
        const img = IMG_MARK.test(l), path = l.slice(2).replace(IMG_MARK, "");
        const name = path.split(/[\\/]/).pop();
        const span = mk("span"); span.innerHTML = icon(img ? "image" : "file-text"); span.appendChild(document.createTextNode(name)); span.title = path;
        if (!img) { att.appendChild(span); return; }
        const im = mk("img"); im.alt = name; im.title = name + t(" (click to enlarge)", " (klik untuk memperbesar)"); im.loading = "lazy";
        im.src = "/upload?p=" + encodeURIComponent(path);
        im.onerror = () => im.replaceWith(span);  // file sudah dihapus / bukan lampiran tersimpan: label saja
        im.onclick = () => showImage(im.src, name);
        im.tabIndex = 0; im.setAttribute("role", "button"); im.setAttribute("aria-label", t("Enlarge image ", "Perbesar gambar ") + name);
        im.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); showImage(im.src, name); } };
        att.appendChild(im);
      });
      d.appendChild(att);
    }
    add(d);
    jump();  // pesan sendiri selalu terlihat, walau layar sedang digulir ke atas
  },
  draft(ev) {  // teks yang sedang ditulis Claude; diganti jawaban final (event assistant)
    speaker();
    let d = chat.querySelector(".reply.draft");
    const stick = nearBottom();
    if (!d) { d = mk("div", "reply draft"); d.appendChild(mk("div", "md")); add(d); }
    d.firstChild.innerHTML = ev.html; links(d.firstChild);
    toBottom(stick);
  },
  update(ev) { showUpdate(ev.text); },
  checkpoint(ev) {  // uuid prompt yang baru tercatat -> gelembung terakhir yang cocok dapat tombol Edit
    const bubbles = [...chat.querySelectorAll(".user:not([data-uuid])")];
    const b = bubbles.reverse().find(x => (x.textContent || "").startsWith((ev.text || "").slice(0, 40))) || bubbles[0];
    attachEdit(b, ev.uuid);
  },
  prefill(ev) { input.value = ev.text || ""; autosize(); input.focus(); toast(t("Edit the message, then send it", "Ubah pesannya lalu kirim"), "pencil-simple"); },
  notice(ev) { if (!replaying) { toast(ev.text, "info"); notify(ev.text, st.name || "claude-code-mini"); announce(ev.text); } },
  models(ev) { st.models = ev.models || {}; st.modelInfo = ev.model_info || {}; selects(); },
  lang(ev) {  // the language was switched (from this tab or another): labels from the server + every text on the page
    LANG = ev.lang === "id" ? "id" : "en";
    if (ev.modes) st.modes = ev.modes;
    if (ev.efforts) st.efforts = ev.efforts;
    if (ev.models) st.models = ev.models;
    if (ev.model_info) st.modelInfo = ev.model_info;
    relabel();
  },
  reset(ev) {  // percakapan berganti: lembar baru, bukan lanjut di bawah percakapan sebelumnya
    switching(false);
    chat.textContent = ""; tools.clear(); asks.clear(); lastLog = null; steps = null; answers.length = 0; lastSpeaker = ""; lastUserText = "";
    if (ev.kind === "resume") {
      const ct = mk("div", "convtitle"); ct.appendChild(mk("span", null, ev.title || t("Previous conversation", "Percakapan sebelumnya"))); chat.appendChild(ct);
    } else chat.appendChild(emptyState());
    main.scrollTop = 0;
    if (chat.animate) chat.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }],
      { duration: 240, easing: "ease-out" });
    title();
  },
  assistant(ev) {
    speaker();
    const box = mk("div", "reply"), d = mk("div", "md");
    d.innerHTML = ev.html; links(d);
    d.querySelectorAll("pre").forEach(pre => {
      const wrap = mk("div", "codewrap");
      pre.replaceWith(wrap); wrap.appendChild(pre);
      const n = pre.dataset.copy;
      wrap.appendChild(copyBtn(n ? t("Copy code · /copy ", "Salin kode · /copy ") + n : t("Copy code", "Salin kode"), () => codeText(pre)));
    });
    box.appendChild(d);
    if (ev.text) {
      answers.push(ev.text);
      const acts = mk("div", "acts");
      acts.appendChild(copyBtn(t("Copy answer · /copy", "Salin jawaban · /copy"), () => ev.text, t("Copy", "Salin")));
      if (lastUserText && !lastUserText.startsWith("/")) acts.appendChild(retryBtn(lastUserText));
      box.appendChild(acts);
    }
    add(box);
  },
  copy(ev) { copyText(ev.text).then(ok => toast(ok ? ev.what + t(" copied", " disalin") : COPY_FAILED(), ok ? "ok" : "err")); },
  thinking(ev) {
    speaker();
    const d = mk("details", "thinking");
    d.appendChild(mk("summary", null, t("✻ Thinking…", "✻ Berpikir…")));
    d.appendChild(mk("div", null, ev.text));
    add(d);
  },
  tool(ev) {
    if (!ev.nested) speaker();
    const card = mk("div", "tool run" + (ev.nested ? " nested" : ""));
    card.dataset.name = ev.name || ""; card.dataset.sum = (ev.summary || "").slice(0, 80);
    const head = mk("div", "head");
    head.appendChild(mk("span", "dot", "●"));
    head.appendChild(mk("span", "name", ev.name));
    if (ev.summary) head.appendChild(mk("span", "sum", ev.summary));
    if (ev.copy) head.appendChild(copyBtn(t("Copy command", "Salin command"), () => ev.copy));
    card.appendChild(head);
    if (ev.detail) {  // satu baris (mis. keterangan command) = teks biasa; beberapa baris (diff, kode) = monospace
      const pre = mk("pre", "detail"); pre.innerHTML = ev.detail;
      if (!pre.textContent.trim().includes("\n")) pre.classList.add("prose");
      card.appendChild(pre);
    }
    tools.set(ev.id, card);
    addTool(card);
  },
  tool_result(ev) {
    const box = mk("div", "result" + (ev.error ? " err" : ""));
    const out = mk("pre", null, ev.summary || "");
    if (!(ev.summary || "").includes("\n") && !ev.full) out.classList.add("prose");
    box.appendChild(out);
    if (ev.full) {
      const d = mk("details");
      d.appendChild(mk("summary", null, t("Show full output", "Lihat output lengkap")));
      d.appendChild(mk("pre", null, ev.full));
      box.appendChild(d);
    }
    const card = tools.get(ev.id);
    if (!card) { add(box); return; }
    const stick = nearBottom();
    card.classList.remove("run");
    if (ev.error) card.classList.add("err");
    card.appendChild(box);
    const g = card.closest(".steps");
    if (g) {
      if (steps && steps.el === g) stepsSummary(steps);
      else {  // kelompok sudah ditutup (hasil datang belakangan): perbarui ringkasannya
        const cards = [...g.querySelectorAll(":scope > .steps-body > .tool")];
        stepsSummary({ el: g, head: g.querySelector(".steps-head"), cards });
        if (ev.error && !g.dataset.user) { g.classList.add("open"); g.querySelector(".steps-head").setAttribute("aria-expanded", "true"); }
      }
    }
    toBottom(stick);
  },
  log(ev) {
    // akhir giliran: "✓ Selesai" lalu "  ·  4 langkah · … · biaya: $x · total sesi: $y" (bisa datang sebagai dua event);
    // server text in either language (English: "✓ Done" / "✓ Auto-response done", "12.3s", "cost: $x")
    const tmp = mk("div"); tmp.innerHTML = ev.html;
    const txt = tmp.textContent.trim();
    const head = /^(✓ (?:Selesai|Respons otomatis selesai|Done|Auto-response done))(?:\s+·\s+(.+))?$/s.exec(txt);
    const tail = !head && lastLog && lastLog.classList.contains("donestat") && !lastLog.dataset.full
      && lastLog === chat.lastElementChild && /^·\s+(.+)$/s.exec(txt);
    if (head || tail) {
      const row = head ? mk("div", "donestat") : lastLog;
      if (head) { row.appendChild(mk("span", "ok", head[1])); row.title = head[1]; add(row, true); }
      const stats = head ? head[2] : tail[1];
      if (stats) {
        const parts = stats.split(" · ").map(x => x.trim());
        const dur = parts.find(x => / detik$|^\d+(?:\.\d+)?s$/.test(x));
        const cost = (parts.find(x => /^(?:biaya|cost): /i.test(x)) || "").replace(/^(?:biaya|cost): /i, "");
        [dur, cost.replace(/^\$(\d+\.\d{2})\d*$/, "$$$1")].filter(Boolean).forEach(x => row.appendChild(mk("span", null, x)));
        row.title = row.title + " · " + parts.join(" · ");
        row.dataset.full = "1";
      }
      return;
    }
    if (lastLog && lastLog === chat.lastElementChild) {
      const stick = nearBottom();
      lastLog.insertAdjacentHTML("beforeend", ev.html);
      toBottom(stick);
      return;
    }
    const pre = mk("pre", "log");
    pre.innerHTML = ev.html;
    add(pre, true);
    if (/✗ (Berhenti|Terjadi error|Stopped|Error:)/.test(pre.textContent) && lastUserText && !replaying) {  // pemulihan: kirim ulang
      const row = mk("div", "retryrow"); row.appendChild(mk("span", null, t("This turn stopped because of an error.", "Giliran ini berhenti karena error.")));
      const b = mk("button"); b.type = "button"; b.innerHTML = icon("arrow-counter-clockwise");
      b.appendChild(document.createTextNode(t("Resend the last message", "Kirim ulang pesan terakhir")));
      const again = lastUserText; b.onclick = () => { row.remove(); sendCmd(again); };
      row.appendChild(b); add(row);
    }
  },
  ask(ev) {
    if (ev.kind === "questions") { questionsCard(ev); return; }
    notify(t("🔐 Claude needs permission", "🔐 Claude minta izin"), (st.name ? st.name + ": " : "") + (ev.title || t("a question is waiting for your answer", "pertanyaan menunggu jawaban")));
    const card = mk("div", "ask");
    const head = mk("div", "title"); head.id = "askt-" + ev.id;
    head.innerHTML = icon(ev.kind === "plan" ? "list-checks" : ev.kind === "choice" ? "question" : "lock-simple");
    head.appendChild(document.createTextNode((ev.title || "").replace(EMOJI_LEAD, "")));
    card.appendChild(head);
    card.setAttribute("role", "group"); card.setAttribute("aria-labelledby", head.id);
    if (!replaying) announce((ev.title || "").replace(EMOJI_LEAD, "") + t(". Choose with the up and down arrows, then press Enter.", ". Pilih dengan panah atas bawah lalu Enter."));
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
    card.appendChild(mk("div", "keyhint", t("↑↓ move · Enter select · or press 1–", "↑↓ pindah · Enter pilih · atau tekan 1–") + ev.options.length));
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
    st.lastStatus = s;
    if (st.busy && !s.busy && !s.asking) { notify(t("✓ Claude is done", "✓ Claude selesai"), st.name || "claude-code-mini"); if (!replaying) announce(t("Claude is done", "Claude selesai")); }
    chat.setAttribute("aria-busy", s.busy && !s.asking ? "true" : "false");
    st.session = s.session;
    st.busy = s.busy; st.asking = s.asking; st.tasks = s.tasks || []; st.mode = s.mode; st.model = s.model; st.effort = s.effort || "";
    $("working").hidden = !(s.busy || s.asking);
    $("workingText").textContent = s.working || (s.asking ? t("Waiting for your answer…", "Menunggu jawabanmu…") : t("Claude is working…", "Claude bekerja…"));
    const rows = $("rows");
    rows.textContent = "";
    (s.pending || []).forEach(x => rows.appendChild(mk("div", null, t("⏳ Claude reads this after the current step: ", "⏳ dibaca Claude setelah langkah ini: ") + x)));
    (s.queued || []).forEach(x => rows.appendChild(mk("div", null, t("⏳ after this turn: ", "⏳ setelah giliran selesai: ") + x)));
    (s.tasks || []).forEach(x => rows.appendChild(mk("div", null, x)));
    selects();
    $("ctx").textContent = s.ctx == null ? "" : t("context ", "konteks ") + s.ctx + "%";
    $("ctx").style.setProperty("--pct", s.ctx == null ? 0 : Math.min(100, s.ctx));
    $("ctx").classList.toggle("high", s.ctx != null && s.ctx >= 80);
    st.isGit = !!s.is_git;
    $("ci").innerHTML = s.ci ? icon("eye") : ""; if (s.ci) $("ci").appendChild(document.createTextNode("CI " + s.ci));
    $("ci").classList.toggle("fail", !!s.ci && /gagal|fail/i.test(s.ci));
    $("limit").innerHTML = s.limit ? icon("warning-circle") : ""; if (s.limit) $("limit").appendChild(document.createTextNode(s.limit));
    $("cost").textContent = (s.cost || "") + (s.cost_all ? t(" · all ", " · semua ") + s.cost_all : "");
    $("cost").title = s.cost_all ? t("This conversation's cost · total of all open conversations (--budget applies to the total)",
      "Biaya percakapan ini · total semua percakapan yang terbuka (--budget berlaku untuk totalnya)") : t("This conversation's cost", "Biaya percakapan ini");
    $("goal").innerHTML = s.goal ? icon("target") : ""; if (s.goal) $("goal").appendChild(document.createTextNode(s.goal.replace(EMOJI_LEAD, "")));
    input.placeholder = s.busy ? t("Follow-up message (Claude reads it after the current step)…", "Pesan susulan (dibaca Claude setelah langkah ini)…")
      : t("Type a message…", "Ketik pesan…");
    keyHint();
    title();
  },
  fatal(ev) { banner(ev.text, "err"); },
  bye(ev) {
    if (ev && ev.closed) { const other = st.slots.find(x => x.id !== st.slot); if (other) { switchSlot(other.id); return; } }
    closed = true;
    if (es) es.close();
    banner(t("claude-code-mini has stopped. Run it again from the terminal to continue the conversation.",
      "claude-code-mini sudah berhenti. Jalankan lagi dari terminal untuk melanjutkan percakapan."), "err");
    connLabel("stopped");
    input.disabled = true; $("send").disabled = true; $("working").hidden = true;
  },
};

function handle(ev) {
  if (ev.type === "hello") {
    if (ev.slot) st.slot = ev.slot;
    LANG = ev.lang === "id" ? "id" : "en";  // before anything is drawn
    st.langs = ev.langs || st.langs;
    switching(false);
    chat.textContent = ""; chat.appendChild(emptyState());
    tools.clear(); asks.clear(); lastLog = null; lastSeq = 0; replaying = true; lastSpeaker = ""; lastUserText = "";
    st.modes = ev.modes || {}; st.cycle = ev.cycle || []; st.models = ev.models || {}; st.efforts = ev.efforts || {};
    st.modelInfo = ev.model_info || {};
    st.name = ev.name || "";
    staticLabels();
    $("repo").innerHTML = icon("folder-simple"); $("repo").appendChild(document.createTextNode(ev.repo)); $("repo").title = ev.repo;
    showUpdate(ev.update);
    title();
    return;
  }
  if (ev.type === "ready") { replaying = false; return; }
  if (ev.seq) { if (ev.seq <= lastSeq) return; lastSeq = ev.seq; }
  if (!["draft", "status", "update", "copy", "models", "lang"].includes(ev.type)) dropDraft();
  const f = H[ev.type];
  if (f) f(ev);
}

let connState = "connecting";
function connLabel(state) {  // status koneksi di footer (teksnya mengikuti bahasa)
  if (state) connState = state;
  const c = $("conn");
  c.textContent = { connecting: t("connecting…", "menyambung…"), connected: t("connected", "terhubung"),
    lost: t("disconnected", "terputus"), stopped: t("stopped", "berhenti") }[connState];
  c.classList.toggle("lost", connState === "lost" || connState === "stopped");
}
function connect() {
  es = new EventSource("/events?t=" + encodeURIComponent(TOKEN) + (st.slot ? "&s=" + encodeURIComponent(st.slot) : ""));
  es.onopen = () => { connLabel("connected"); if (!closed) banner(""); };
  es.onerror = () => {
    if (closed) return;
    connLabel("lost");
    banner(es.readyState === 2
      ? t("Lost the connection to claude-code-mini and can't reconnect. If you restart claude-code-mini, open the new URL printed in the terminal.",
        "Koneksi ke claude-code-mini terputus dan tidak bisa disambung lagi. Kalau claude-code-mini dijalankan ulang, buka URL baru yang dicetak di terminal.")
      : t("Lost the connection to claude-code-mini — retrying…", "Koneksi ke claude-code-mini terputus — mencoba lagi…"), "err");
  };
  es.onmessage = (e) => {
    let ev;
    try { ev = JSON.parse(e.data); } catch (err) { return; }
    try { handle(ev); } catch (err) { console.error(err); }
  };
}

// ---------- AskUserQuestion: Claude bertanya pilihan ganda ----------
function questionsCard(ev) {
  notify(t("❓ Claude asks", "❓ Claude bertanya"), (st.name ? st.name + ": " : "") + ((ev.questions[0] || {}).question || ""));
  const card = mk("div", "ask questions");
  const qt = mk("div", "title"); qt.id = "askt-" + ev.id; qt.innerHTML = icon("question");
  qt.appendChild(document.createTextNode((ev.title || "").replace(EMOJI_LEAD, "")));
  card.appendChild(qt); card.setAttribute("role", "group"); card.setAttribute("aria-labelledby", qt.id);
  if (!replaying) announce(t("Claude asks: ", "Claude bertanya: ") + ((ev.questions || [])[0] || {}).question);
  const qs = ev.questions || [], single = qs.length === 1 && !qs[0].multi;
  const blocks = qs.map((q) => {
    const qd = mk("div", "q");
    qd.dataset.q = q.question;
    const head = mk("div", "qhead");
    if (q.header) head.appendChild(mk("span", "chip", q.header));
    head.appendChild(mk("strong", null, q.question));
    if (q.multi) head.appendChild(mk("span", "multi", t("pick one or more", "boleh pilih lebih dari satu")));
    qd.appendChild(head);
    const opts = mk("div", "opts");
    q.options.forEach((o, i) => {
      const btn = mk("button");
      btn.type = "button";
      btn.dataset.label = o.label; btn.setAttribute("aria-pressed", "false");
      btn.appendChild(mk("span", "tick", "✓"));
      btn.appendChild(mk("kbd", null, String(i + 1)));
      btn.appendChild(mk("span", null, o.label));
      if (o.description) btn.appendChild(mk("small", null, o.description));
      btn.onclick = () => pick(qd, q, btn);
      opts.appendChild(btn);
    });
    qd.appendChild(opts);
    const other = mk("input", "other");
    other.placeholder = t("Other: type your own answer…", "Lainnya: ketik jawabanmu sendiri…");
    other.setAttribute("aria-label", t("Other answer for: ", "Jawaban lain untuk: ") + q.question);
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
  const send = mk("button", "primary", t("Send answer", "Kirim jawaban"));
  send.type = "button";
  const skip = mk("button", null, t("Let Claude decide", "Biarkan Claude memutuskan"));
  skip.type = "button";
  const hint = mk("span", "hint", "");
  card.appendChild(mk("div", "keyhint", t("↑↓ move · Enter/Space select · numbers 1–9 · Tab to the Send button", "↑↓ pindah · Enter/Spasi pilih · angka 1–9 · Tab ke tombol Kirim")));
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
    hint.textContent = left ? (qs.length > 1 ? left + t(" unanswered", " pertanyaan belum dijawab") : t("pick an answer first", "pilih jawaban dulu")) : "";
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
    b.opts.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x.classList.contains("chosen") ? "true" : "false"));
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
    inp.placeholder = a.ev.reason; inp.setAttribute("aria-label", a.ev.reason);
    const go = mk("button", "primary", t("Send", "Kirim"));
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
    return confirm(t("Claude is still working or has background tasks; " + word + " will stop them. Continue?",
      "Claude masih bekerja atau ada tugas background; " + word + " akan menghentikannya. Lanjut?"));
  return true;
}
// baris petunjuk tombol di bawah kolom pesan: tampil untuk pengguna baru, hilang setelah beberapa pesan terkirim
const HINT_SENDS = 5;
function hintCount() { try { return Number(localStorage.getItem("ccmini.hintsends") || 0); } catch (e) { return HINT_SENDS; } }
function keyHint() { $("keyhint").hidden = st.busy || hintCount() >= HINT_SENDS || !!input.value; }
function send() {
  let text = input.value.trim();
  if (pending.some(a => a.state === "busy")) { toast(t("One moment, attachments are still uploading…", "Tunggu sebentar, lampiran masih diunggah…")); return; }
  const files = pending.filter(a => a.state === "ok");
  if (!text && !files.length) return;
  askNotify();  // izin notifikasi diminta saat ada klik/ketikan (aturan browser)
  if (files.length) {
    if (/^[\/!]/.test(text) || (text.startsWith("#") && !text.startsWith("##"))) {
      toast(t("Attachments can't be sent with a /command, !command, or # note", "Lampiran tidak bisa dikirim bersama /perintah, !command, atau # catatan")); return;
    }
    text = (text || t("See the attached files.", "Lihat lampiran berikut.")) + "\n\n" + t(ATT_HEADS[0], ATT_HEADS[1]) + "\n"
      + files.map(a => "- " + a.path + (a.image ? t(" (image)", " (gambar)") : "")).join("\n");
    pending.forEach(a => { if (a.url) URL.revokeObjectURL(a.url); a.url = ""; });
    pending.length = 0; renderChips();
  } else {
    if (!guard(text)) return;
    if (copyCmd(text)) { sent.push(text); histIdx = -1; input.value = ""; autosize(); hideSugg(); return; }
  }
  const typed = input.value;
  post("send", { text }).then(r => {
    const why = refusal(r);
    if (!why) return;
    // tidak sampai ke claude-code-mini, atau ditolak (mis. --budget habis): kembalikan ketikan dan lampirannya, jangan hilang diam-diam
    if (!input.value) { input.value = typed; autosize(); }
    if (files.length && !pending.length) { files.forEach(a => pending.push(a)); renderChips(); }
    keyHint();
    toast(t("Message not sent: " + why + ". Your text is back in the message box.",
      "Pesan tidak terkirim: " + why + ". Ketikanmu dikembalikan ke kolom pesan."), "err");
  });
  sent.push(text); histIdx = -1;
  input.value = ""; autosize(); hideSugg();
  try { localStorage.setItem("ccmini.hintsends", String(hintCount() + 1)); } catch (e) { /* tanpa storage */ }
  keyHint();
}
function runCmd(cmd) {
  if (cmd === "/exit") {
    const busy = st.busy || st.asking || st.tasks.length;
    if (!confirm(busy ? t("Claude is still working. Close claude-code-mini and stop its work?\n\nThe conversation stays saved and can be resumed later.",
                          "Claude masih bekerja. Tutup claude-code-mini dan hentikan pekerjaannya?\n\nPercakapan tetap tersimpan dan bisa dilanjutkan nanti.")
                      : t("Close claude-code-mini? The conversation stays saved and can be resumed later.",
                          "Tutup claude-code-mini? Percakapan tetap tersimpan dan bisa dilanjutkan nanti."))) return;
    sendCmd(cmd); return;
  }
  if (cmd === "/clear") { goConversation(cmd); return; }
  if (!guard(cmd)) return;
  sendCmd(cmd);
}
$("send").onclick = send;
$("stop").onclick = () => post("stop");
function pickSetting(action, body) {
  post(action, body).then(r => { if (r.ok === false) { toast(t("Couldn't change it: ", "Tidak bisa diganti: ") + (r.error || t("rejected", "ditolak")), "err"); selects(); } });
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
  md.title = t("Claude model: ", "Model Claude: ") + st.model;
  const ok = ((st.modelInfo || {})[st.model] || {}).efforts || [];  // level effort yang didukung model ini
  const ef = $("effort"), levels = Object.keys(st.efforts).filter(k => !k || !ok.length || ok.includes(k));
  if (st.effort && !levels.includes(st.effort)) levels.push(st.effort);
  if (ef.dataset.sig !== levels.join()) {
    ef.textContent = "";
    levels.forEach(k => { const o = mk("option", null, st.efforts[k] || k); o.value = k; ef.appendChild(o); });
    ef.dataset.sig = levels.join();
  }
  ef.value = st.effort;
  settingsChip();
}

// saran /perintah dan @path
let suggSaid = false;  // daftar saran diumumkan ke pembaca layar sekali saat muncul, tidak di tiap ketukan
function hideSugg() { sugg.hidden = true; suggItems = []; suggSaid = false; input.removeAttribute("aria-activedescendant"); }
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
    d.id = "sugg-" + i; d.setAttribute("role", "option"); d.setAttribute("aria-selected", i === 0 ? "true" : "false");
    d.appendChild(mk("b", null, it.label));
    if (it.meta) d.appendChild(mk("span", null, it.meta));
    d.onmousedown = (e) => { e.preventDefault(); applySugg(it); };
    sugg.appendChild(d);
  });
  sugg.hidden = false;
  input.setAttribute("aria-activedescendant", "sugg-0");
  if (!suggSaid) announce(t("Suggestions available: up and down arrows to move, Tab to accept, Escape to close",
    "Ada saran: panah atas bawah untuk pindah, Tab untuk memilih, Escape untuk menutup"));
  suggSaid = true;
}
function moveSugg(d) {
  suggIdx = (suggIdx + d + suggItems.length) % suggItems.length;
  [...sugg.children].forEach((c, i) => { c.classList.toggle("on", i === suggIdx); c.setAttribute("aria-selected", i === suggIdx ? "true" : "false"); });
  input.setAttribute("aria-activedescendant", "sugg-" + suggIdx);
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

input.addEventListener("input", () => { if (histIdx >= 0 && input.value !== sent[histIdx]) histIdx = -1; autosize(); scheduleSugg(); keyHint(); });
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
  if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    if (e.isComposing || e.keyCode === 229) return;  // Enter untuk memilih kata di IME, bukan mengirim
    if (!e.repeat) send();
    return;
  }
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

$("sidetoggle").onclick = () => setSide(!sideOpen(), true);
$("sidehide").onclick = () => setSide(false, true);
document.addEventListener("keydown", (e) => {  // Ctrl+B / ⌘B: tampilkan/sembunyikan sidebar (juga saat mengetik)
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "b") {
    e.preventDefault(); setSide(!sideOpen(), sideWide());
  }
});
$("sidenew").onclick = () => goConversation("/clear");
document.addEventListener("click", (e) => {  // layar sempit: sidebar menutupi halaman, klik di luarnya = tutup
  if (sideOpen() && !sideWide() && !$("side").contains(e.target) && !e.target.closest("#sidetoggle")) setSide(false, false);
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
  toast(notifyOn() ? t("Notifications on (while this tab is in the background)", "Notifikasi aktif (saat tab ini tidak dilihat)")
    : t("Notifications off", "Notifikasi mati"), "info");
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
    const img = (fs[0].type || "").startsWith("image/");
    toast(t(fs.length > 1 ? fs.length + " files pasted as attachments" : (img ? "Image" : "File") + " pasted as an attachment",
      (fs.length > 1 ? fs.length + " file" : img ? "Gambar" : "File") + " ditempel sebagai lampiran"), "paperclip");
    return;
  }
  const tg = e.target, typing = tg === input || tg.tagName === "INPUT" || tg.tagName === "TEXTAREA" || tg.tagName === "SELECT";
  const text = cd ? cd.getData("text/plain") : "";
  if (text.length >= BIG_PASTE && (tg === input || !typing) && !pasteInline) {  // tempelan raksasa: jadi lampiran .txt
    e.preventDefault(); pasteSeq++;
    addFiles([new File([text], t("paste-", "tempelan-") + pasteSeq + ".txt", { type: "text/plain" })]); input.focus();
    const kb = Math.round(text.length / 1024);
    toast(t("Long text (" + kb + " KB) attached as a file · Ctrl+Shift+V = paste inline",
      "Teks panjang (" + kb + " KB) dilampirkan sebagai file · Ctrl+Shift+V = tempel langsung"), "paperclip");
    return;
  }
  if (!typing && text) {  // tempel teks saat fokus di luar kolom pesan: masuk ke kolom pesan
    e.preventDefault(); input.focus();
    input.setRangeText(text, input.selectionStart, input.selectionEnd, "end"); autosize();
  }
});
document.addEventListener("keydown", (e) => {
  if (!$("lightbox").classList.contains("on")) return;
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeLightbox(); }
  else if (e.key === "Tab") { e.preventDefault(); $("lightbox").focus(); }  // dialog: fokus tetap di dalam
}, true);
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

// ---------- panel Perubahan: diff per giliran / belum masuk commit / branch + commit & PR (diadopsi dari T3 Code) ----------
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
      if (line.startsWith("Binary files")) { const d = mk("div", "h"); d.appendChild(mk("span", "n", "")); d.appendChild(mk("span", "c", t("(binary file)", "(file biner)"))); box.appendChild(d); }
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
      n.title = t("Reference ", "Rujuk ") + path + ":" + n.dataset.ln + t(" in your message", " di pesan");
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
  toast(ref + t(" referenced in your message", " dirujuk di pesan"), "map-pin");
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
  document.querySelectorAll(".chg-tabs button").forEach(b => { const on = b.dataset.view === chg.view; b.classList.toggle("on", on); b.setAttribute("aria-selected", on ? "true" : "false"); b.tabIndex = on ? 0 : -1; });
  const list = $("chglist"), sum = $("chgsum");
  sum.textContent = t("loading…", "memuat…");
  if (!list.children.length || list.querySelector(".chg-empty")) { list.textContent = ""; const sk = mk("div", "chg-loading"); for (let k = 0; k < 3; k++) sk.appendChild(mk("div")); list.appendChild(sk); }
  try {
    const r = await post("changes", { view: chg.view });
    list.textContent = "";
    if (!r.ok) { sum.textContent = r.branch ? "⎇ " + r.branch : ""; list.appendChild(mk("div", "chg-empty", r.error || t("Couldn't read the changes.", "Tidak bisa membaca perubahan."))); return; }
    sum.textContent = "";
    sum.appendChild(document.createTextNode((r.branch ? "⎇ " + r.branch + " · " : "") + r.label + " · " + r.files.length + t(r.files.length === 1 ? " file " : " files ", " file ")));
    sum.appendChild(mk("span", "add", "+" + r.add)); sum.appendChild(document.createTextNode(" "));
    sum.appendChild(mk("span", "del", "−" + r.del));
    if (!r.files.length) { list.appendChild(mk("div", "chg-empty", t("No changes.", "Tidak ada perubahan."))); return; }
    const parts = splitDiff(r.diff, r.files);
    r.files.forEach((f, i) => {
      const d = mk("details", "df"), s = mk("summary");
      s.appendChild(mk("span", "st " + f.status, f.status));
      const p = mk("span", "p", f.path); p.title = f.path; s.appendChild(p);
      if (f.binary) s.appendChild(mk("span", "del", t("binary", "biner")));
      else { s.appendChild(mk("span", "add", "+" + f.add)); s.appendChild(mk("span", "del", "−" + f.del)); }
      d.appendChild(s);
      d.open = r.files.length <= 8 || i === 0;
      let filled = false;
      const fill = () => { if (filled) return; filled = true; d.appendChild(diffBody(f.path, parts.get(f.path) || "")); };
      if (d.open) fill();
      d.addEventListener("toggle", () => { if (d.open) fill(); });
      list.appendChild(d);
    });
    if (r.truncated) list.appendChild(mk("div", "chg-empty", t("… the diff is too large and was cut. Narrow it down with /diff <file>.", "… diff terlalu besar, sebagian dipotong. Persempit dengan /diff <file>.")));
  } finally { chg.loading = false; }
}
document.querySelectorAll(".chg-tabs button").forEach(b => b.onclick = () => { chg.view = b.dataset.view; loadChanges(); });
$("gitbtn").onclick = () => setChanges(!chgOpen(), chgOpen() ? null : (chg.hasTurn ? "turn" : "uncommitted"));
$("chgclose").onclick = () => setChanges(false);
$("scrim").onclick = () => { if (chgOpen()) setChanges(false); };  // narrow screens: tap outside the panel = close (the history panel closes the same way)
$("skip").onclick = (e) => { e.preventDefault(); input.focus(); };
$("chgrefresh").onclick = () => loadChanges();
$("chgcommit").onclick = () => sendCmd("/commit");
$("chgpr").onclick = () => { if (confirm(t("Push this branch to GitHub and open a pull request? (You'll still be asked to approve the title & description first.)",
  "Push branch ini ke GitHub dan buat pull request? (Kamu tetap diminta menyetujui judul & deskripsinya dulu.)"))) sendCmd("/pr"); };
$("chgask").onclick = () => {
  const what = { turn: t("the changes from the last turn", "perubahan dari giliran terakhir"), uncommitted: t("all uncommitted changes", "semua perubahan yang belum masuk commit"),
    branch: t("all changes on this branch compared with main", "seluruh perubahan di branch ini dibanding main") }[chg.view];
  sendCmd("Review " + what + t(" (use git diff). Look for bugs, edge cases, and things to clean up; don't change any files yet, just report what you find.",
    " (pakai git diff). Cari bug, edge case, dan hal yang perlu dirapikan; jangan ubah file dulu, laporkan temuannya."));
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
  const lead = mk("span", "lead"); lead.innerHTML = icon("git-diff"); lead.appendChild(document.createTextNode(ev.files.length + t(ev.files.length === 1 ? " file changed" : " files changed", " file berubah")));
  card.appendChild(lead);
  card.appendChild(mk("span", "add", "+" + ev.add)); card.appendChild(mk("span", "del", "−" + ev.del));
  const names = mk("span", "files", ev.files.map(f => f.path).join(", ")); names.title = ev.files.map(f => f.status + " " + f.path).join("\n");
  card.appendChild(names);
  const b = mk("button", null, t("View changes", "Lihat perubahan")); b.onclick = () => setChanges(true, "turn"); card.appendChild(b);
  const c = mk("button", null, "Commit"); c.title = t("Commit all changes (/commit)", "Commit semua perubahan (/commit)"); c.onclick = () => sendCmd("/commit"); card.appendChild(c);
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
      const m = /^⎇?\s*(.*?)\s*(?:±(\d+))?$/.exec(g) || [], br = m[1] || "", n = m[2] ? Number(m[2]) : 0;
      $("gittext").textContent = br || t("Changes", "Perubahan");  // ikon cabang sudah ada di tombol
      const cnt = $("gitcount"); cnt.hidden = !n; cnt.textContent = n ? n + t(" changed", " berubah") : "";
      $("gitbtn").classList.toggle("dirty", !!n);
      $("gitbtn").title = (br ? "Branch " + br + " · " : "") + (n ? n + t(n === 1 ? " file changed, not committed" : " files changed, not committed", " file berubah, belum di-commit")
        : t("no uncommitted changes", "tidak ada perubahan yang belum di-commit"))
        + t(" · click to see the diff, commit, or create a PR (Ctrl+Shift+G)", " · klik untuk melihat diff, commit, atau buat PR (Ctrl+Shift+G)");
      if (chgOpen() && !st.busy) loadChanges();
    }
  };
}
// ---------- dashboard biaya (/cost): data dari catatan lokal usage.jsonl ----------
const fmtUsd = (v) => v > 0 && v < 0.01 ? "<$0.01" : "$" + (v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(1) : v.toFixed(2));
const fmtDay = (d) => { const [y, m, dd] = d.split("-").map(Number);
  return dd + " " + (LANG === "id" ? ["Jan","Feb","Mar","Apr","Mei","Jun","Jul","Agu","Sep","Okt","Nov","Des"] : ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"])[m - 1]; };
function niceMax(v) { if (v <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); for (const k of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (k * p >= v) return k * p; return 10 * p; }
const fmtTick = (v, max) => "$" + (max >= 10 ? Math.round(v) : max >= 1 ? v.toFixed(1) : v.toFixed(2));  // satu gaya per sumbu
const SVGNS = "http://www.w3.org/2000/svg";
const sv = (tag, attrs, text) => { const e = document.createElementNS(SVGNS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
function dailyChart(days) {
  const W = 640, H = 200, L = 48, R = 8, T = 20, B = 28, ih = H - T - B, n = days.length, band = (W - L - R) / n;
  const bw = Math.min(24, band - 2), max = niceMax(Math.max(...days.map(d => d.cost)));
  const box = mk("div", "ucol"), tip = mk("div", "utip"); tip.hidden = true;
  const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": t("Cost per day, last 30 days", "Biaya per hari, 30 hari terakhir") });
  [0, 0.5, 1].forEach(f => {  // garis bantu tipis + angka sumbu yang bulat
    const y = T + ih - f * ih;
    svg.appendChild(sv("line", { class: "grid", x1: L, x2: W - R, y1: y, y2: y }));
    svg.appendChild(sv("text", { class: "axis", x: L - 8, y: y + 4, "text-anchor": "end" }, fmtTick(max * f, max)));
  });
  const peak = days.reduce((a, d, i) => d.cost > days[a].cost ? i : a, 0);
  days.forEach((d, i) => {
    const x = L + i * band + (band - bw) / 2, h = d.cost > 0 ? Math.max(2, d.cost / max * ih) : 0, y = T + ih - h, r = Math.min(4, h);
    const hit = sv("rect", { class: "hit", x: L + i * band, y: T, width: band, height: ih, tabindex: 0,
      "aria-label": fmtDay(d.date) + ": " + fmtUsd(d.cost) + ", " + d.turns + t(" turns", " giliran") });
    const show = () => { tip.textContent = ""; const b = mk("b", null, fmtUsd(d.cost)); tip.append(b, document.createTextNode(" · " + fmtDay(d.date) + " · " + d.turns + t(" turns", " giliran")));
      const fx = (x + bw / 2) / W; tip.style.left = (fx * 100) + "%"; tip.style.top = ((Math.min(y, T + ih - 8) - 8) / H * 100) + "%";
      tip.style.transform = fx > 0.75 ? "translate(-100%, -100%)" : fx < 0.25 ? "translate(0, -100%)" : "translate(-50%, -100%)";  // tetap di dalam kartu
      tip.hidden = false; };
    hit.addEventListener("pointerenter", show); hit.addEventListener("focus", show);
    hit.addEventListener("pointerleave", () => { tip.hidden = true; }); hit.addEventListener("blur", () => { tip.hidden = true; });
    svg.appendChild(hit);
    // ujung data membulat 4px, dasar persegi
    if (h > 0) svg.appendChild(sv("path", { class: "bar", d: `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + bw - r}Q${x + bw},${y} ${x + bw},${y + r}V${y + h}Z` }));
    else svg.appendChild(sv("g", {}));
    if (i === peak && d.cost > 0) svg.appendChild(sv("text", { class: "vlab", x: x + bw / 2, y: y - 6, "text-anchor": "middle" }, fmtUsd(d.cost)));
    if (i === 0 || i === n - 1 || i === Math.floor(n / 2)) svg.appendChild(sv("text", { class: "axis", x: x + bw / 2, y: H - 8, "text-anchor": "middle" }, fmtDay(d.date)));
  });
  box.append(svg, tip);
  return box;
}
function hbars(items, total) {
  const box = mk("div", "hbars"), max = Math.max(...items.map(i => i.cost), 1e-9);
  items.forEach(it => {
    const row = mk("div", "hbar"), tr = mk("div", "track"), f = mk("div", "fill");
    f.style.width = Math.max(0.5, it.cost / max * 100) + "%"; tr.appendChild(f);
    const n = mk("span", "n", it.name); n.title = it.name;
    row.append(n, tr, mk("span", "c", fmtUsd(it.cost)));
    row.setAttribute("aria-label", it.name + ": " + fmtUsd(it.cost) + (total ? " (" + Math.round(it.cost / total * 100) + "%)" : ""));
    box.appendChild(row);
  });
  return box;
}
async function openUsage() {
  const dlg = $("usage"), body = $("usagebody");
  if (!dlg.open) dlg.showModal();
  const r = await post("usage", {});
  body.textContent = "";
  if (!r || !r.days) { body.appendChild(mk("p", "empty-u", t("Couldn't read the cost data.", "Data biaya tidak bisa dibaca."))); return; }
  const kp = mk("div", "kpis");
  [[t("Today", "Hari ini"), r.today], [t("7 days", "7 hari"), r.week], [t("30 days", "30 hari"), r.month], [t("Turns (30 days)", "Giliran (30 hari)"), r.turns, true]].forEach(([l, v, count]) => {
    const k = mk("div", "kpi"); k.append(mk("div", "l", l), mk("div", "v", typeof v === "number" && count ? String(v) : fmtUsd(v))); kp.appendChild(k);
  });
  body.appendChild(kp);
  if (!r.turns) { body.appendChild(mk("p", "empty-u", t("No costs recorded in the last 30 days. The numbers show up here after your first turn.",
    "Belum ada biaya tercatat 30 hari terakhir. Angkanya muncul di sini setelah giliran pertama."))); return; }
  body.appendChild(mk("h3", null, t("Per day", "Per hari")));
  body.appendChild(dailyChart(r.days));
  body.appendChild(mk("h3", null, "Per model"));
  body.appendChild(hbars(r.models, r.month));
  body.appendChild(mk("h3", null, t("Per project folder", "Per folder proyek")));
  body.appendChild(hbars(r.repos, r.month));
  const det = mk("details"); det.appendChild(mk("summary", null, t("View as a table", "Lihat sebagai tabel")));
  const tb = mk("table"), hd = mk("tr");
  [[t("Date", "Tanggal"), ""], [t("Cost", "Biaya"), "r"], [t("Turns", "Giliran"), "r"]].forEach(([h, c]) => { const th = mk("th", c || null, h); th.scope = "col"; hd.appendChild(th); });
  tb.appendChild(hd);
  r.days.slice().reverse().filter(d => d.turns).forEach(d => { const tr = mk("tr"); tr.append(mk("td", null, fmtDay(d.date) + " " + d.date.slice(0, 4)), mk("td", "r", "$" + d.cost.toFixed(4)), mk("td", "r", String(d.turns))); tb.appendChild(tr); });
  det.appendChild(tb); body.appendChild(det);
  body.appendChild(mk("p", "empty-u", t("From local records on this computer (usage.jsonl), across all conversations and folders. Your official bill is in the Anthropic Console.",
    "Dari catatan lokal di komputer ini (usage.jsonl), semua percakapan dan folder. Tagihan resmi ada di console Anthropic.")));
}
$("cost").onclick = openUsage;
H.open_usage = () => { if (!replaying) openUsage(); };

// ---------- percakapan paralel: beberapa percakapan jalan bersamaan, pindah tanpa menghentikan ----------
const drafts = {}, slotPrev = {};
function switchSlot(id) {
  if (!id || id === st.slot) return;
  drafts[st.slot] = input.value;  // ketikan yang belum dikirim tetap milik percakapannya
  st.slot = id; closed = false;
  if (es) es.close();
  lastSeq = 0; replaying = true;
  Object.assign(st, { busy: false, asking: false, tasks: [] });
  switching(true);
  input.disabled = false; $("send").disabled = false; banner("");
  input.value = drafts[id] || ""; autosize();
  connect(); renderRunning(); loadSessions();
  chg.git = ""; chg.hasTurn = false; if (chgOpen()) loadChanges();
  input.focus({ preventScroll: true });
}
function slotState(x) {
  const wt = x.worktree ? " · worktree " + x.worktree : "";
  const bg = (n) => n + t(n === 1 ? " background task" : " background tasks", " tugas background");
  if (x.asking) return ["rd-ask", t("waiting for your answer", "menunggu jawabanmu") + wt];
  if (x.busy) return ["rd-busy", t("working", "sedang bekerja") + (x.tasks ? " · " + bg(x.tasks) : "") + wt];
  return ["rd-idle", (x.tasks ? bg(x.tasks) + " · " : t("ready · ", "siap · ")) + x.cost + wt];
}
function renderRunning() {
  const many = st.slots.length > 1;
  $("running").hidden = !many;
  const badge = $("runcount");
  badge.hidden = !many; badge.textContent = st.slots.length;
  badge.classList.toggle("warn", st.slots.some(x => x.asking && x.id !== st.slot));
  if (!many) return;
  const list = $("runlist");
  list.textContent = "";
  st.slots.forEach(x => {
    const [kind, what] = slotState(x);
    const cur = x.id === st.slot;
    const row = mk("div", "sess" + (cur ? " on" : ""));
    const open = mk("button", "open"); open.type = "button"; open.title = x.title;
    const tl = mk("span", "t"); tl.appendChild(mk("span", "rdot " + kind)); tl.appendChild(document.createTextNode(x.title));
    open.append(tl, mk("span", "w", what));
    if (cur) open.setAttribute("aria-current", "true");
    open.onclick = () => { switchSlot(x.id); if (!sideWide()) setSide(false, false); };
    const acts = mk("div", "acts");
    acts.appendChild(iconBtn(ICON_X, t("Close this conversation (its process stops; the conversation stays in the history)",
      "Tutup percakapan ini (prosesnya dihentikan, percakapannya tetap tersimpan di riwayat)"), () => closeSlot(x)));
    row.append(open, acts);
    list.appendChild(row);
  });
}
function closeSlot(x) {
  if ((x.busy || x.tasks) && !confirm(t("Claude is still working in this conversation. Close it and stop its process?",
    "Claude masih bekerja di percakapan ini. Tutup dan hentikan prosesnya?"))) return;
  post("close", { id: x.id }).then(r => {
    if (!r.ok) { toast(r.error || t("Couldn't close it", "Tidak bisa ditutup"), "err"); return; }
    st.slots = r.items || st.slots.filter(y => y.id !== x.id);
    if (x.id === st.slot && st.slots.length) switchSlot(st.slots[0].id);
    renderRunning(); loadSessions();
  });
}
async function loadSlots() {
  if (closed) return;  // claude-code-mini sudah berhenti: tidak ada lagi yang ditanya
  const r = await post("slots", {});
  if (!r || !Array.isArray(r.items)) return;
  r.items.forEach(x => {  // percakapan lain selesai / butuh izin: kabari (yang sedang dilihat ditangani status biasa)
    const prev = slotPrev[x.id];
    if (prev && x.id !== st.slot) {
      const waiting = t(": Claude is waiting for your answer", ": Claude menunggu jawabanmu"), other = t("Other conversation, ", "Percakapan lain, ");
      if (!prev.asking && x.asking) { toast(x.title + waiting, "lock-simple"); announce(other + x.title + waiting); notify(t("🔐 Claude needs permission", "🔐 Claude minta izin"), x.title); }
      else if (prev.busy && !x.busy && !x.asking) { toast(x.title + t(": done", ": selesai"), "ok"); announce(other + x.title + t(": done", ": selesai")); notify(t("✓ Claude is done", "✓ Claude selesai"), x.title); }
    }
    slotPrev[x.id] = x;
  });
  const sig = JSON.stringify(r.items);
  if (sig !== st.slotsSig) { st.slotsSig = sig; st.slots = r.items; renderRunning(); if (sideOpen()) renderSessions(); }
}
setInterval(loadSlots, 1500);
$("runcount").onclick = (e) => { e.stopPropagation(); setSide(true, true); };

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
    const nm = mk("span"); nm.innerHTML = icon("play"); nm.appendChild(document.createTextNode(" " + a.name));
    b.appendChild(nm); b.appendChild(mk("small", null, a.command));
    b.onclick = () => { closeActMenu(false); input.focus(); sendCmd("/run " + (i + 1)); };
    m.appendChild(b);
  });
  m.appendChild(mk("div", "menu-note", t("From ", "Dari ") + (actItems[0] && actItems[0].source || t("the actions file", "file aksi"))
    + t(" · the output is sent to Claude too", " · output ikut dikirim ke Claude")));
  m.hidden = false;
  const r = $("actbtn").getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8)) + "px";
  m.style.top = Math.max(8, r.top - m.offsetHeight - 8) + "px";
  $("actbtn").setAttribute("aria-expanded", "true");
  const first = m.querySelector("button"); if (first) first.focus();
};
function closeActMenu(focusBtn) {
  if ($("actmenu").hidden) return;
  $("actmenu").hidden = true; $("actbtn").setAttribute("aria-expanded", "false");
  if (focusBtn) $("actbtn").focus();
}
$("actmenu").addEventListener("keydown", (e) => {
  const items = [...$("actmenu").querySelectorAll("button")], i = items.indexOf(document.activeElement);
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeActMenu(true); }
  else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault(); e.stopPropagation();
    items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
  } else if (e.key === "Tab") closeActMenu(false);
});
document.addEventListener("click", (e) => { if (!$("actmenu").hidden && !$("actmenu").contains(e.target)) closeActMenu(false); });

// ---------- menu ⋯ (percakapan baru, rewind, bantuan, keluar) & panel Mode/Model/Effort ----------
function popup(menu, btn, below) {  // menu melayang di dekat tombolnya: Esc / klik di luar = tutup, panah = pindah
  document.body.appendChild(menu);
  const items = () => [...menu.querySelectorAll("button, select")];
  const close = (focusBtn) => {
    if (menu.hidden) return;
    menu.hidden = true; btn.setAttribute("aria-expanded", "false");
    if (focusBtn) btn.focus();
  };
  const open = () => {
    menu.hidden = false; btn.setAttribute("aria-expanded", "true");
    const r = btn.getBoundingClientRect();
    menu.style.left = Math.max(8, Math.min(below ? r.right - menu.offsetWidth : r.left, innerWidth - menu.offsetWidth - 8)) + "px";
    menu.style.top = (below ? r.bottom + 8 : Math.max(8, r.top - menu.offsetHeight - 8)) + "px";
    const first = items()[0]; if (first) first.focus();
  };
  btn.addEventListener("click", (e) => { e.stopPropagation(); if (menu.hidden) open(); else close(false); });
  menu.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); return; }
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && e.target.tagName === "BUTTON") {
      const list = items(), i = list.indexOf(document.activeElement);
      e.preventDefault(); e.stopPropagation();
      list[(i + (e.key === "ArrowDown" ? 1 : -1) + list.length) % list.length].focus();
    }
  });
  document.addEventListener("click", (e) => { if (!menu.hidden && !menu.contains(e.target)) close(false); });
  return { open, close };
}
const ICON_PLUS = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M224,128a8,8,0,0,1-8,8H136v80a8,8,0,0,1-16,0V136H40a8,8,0,0,1,0-16h80V40a8,8,0,0,1,16,0v80h80A8,8,0,0,1,224,128Z"/></svg>';
const ICON_REWIND = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M232,144a64.07,64.07,0,0,1-64,64H80a8,8,0,0,1,0-16h88a48,48,0,0,0,0-96H51.31l34.35,34.34a8,8,0,0,1-11.32,11.32l-48-48a8,8,0,0,1,0-11.32l48-48A8,8,0,0,1,85.66,45.66L51.31,80H168A64.07,64.07,0,0,1,232,144Z"/></svg>';
const ICON_EXIT = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M120,216a8,8,0,0,1-8,8H48a8,8,0,0,1-8-8V40a8,8,0,0,1,8-8h64a8,8,0,0,1,0,16H56V208h56A8,8,0,0,1,120,216Zm109.66-93.66-40-40a8,8,0,0,0-11.32,11.32L204.69,120H112a8,8,0,0,0,0,16h92.69l-26.35,26.34a8,8,0,0,0,11.32,11.32l40-40A8,8,0,0,0,229.66,122.34Z"/></svg>';
const MORE = () => [
  ["/clear", ICON_PLUS, t("New conversation", "Percakapan baru"), t("Old context is dropped (it stays in the history)", "Konteks lama dibuang (tetap ada di riwayat)")],
  ["/rewind", ICON_REWIND, "Rewind", t("Restore files to before a given prompt", "Kembalikan file ke sebelum prompt tertentu")],
  ["/help", icon("question"), t("Help", "Bantuan"), t("Commands and shortcuts", "Perintah dan pintasan")],
  null,
  ["/exit", ICON_EXIT, t("Quit", "Keluar"), t("Close claude-code-mini; conversations stay saved", "Tutup claude-code-mini; percakapan tetap tersimpan")],
];
const moreMenu = popup($("moremenu"), $("morebtn"), true);
function buildMore() {  // isi menu ⋯ (dibangun ulang saat bahasa berganti)
  $("moremenu").textContent = "";
  MORE().forEach(it => {
    if (!it) { $("moremenu").appendChild(mk("div", "menu-sep")); return; }
    const [cmd, svg, label, sub] = it, b = mk("button", cmd === "/exit" ? "danger" : null);
    b.type = "button"; b.setAttribute("role", "menuitem");
    const nm = mk("span"); nm.innerHTML = svg; nm.appendChild(document.createTextNode(label));
    b.append(nm, mk("small", null, sub));
    b.onclick = () => { moreMenu.close(false); runCmd(cmd); };
    $("moremenu").appendChild(b);
  });
}
buildMore();
popup($("thememenu"), $("themebtn"), true);
$("themebtn").addEventListener("click", () => {  // dibuka: fokus ke tema yang sedang dipakai
  const cur = $("thememenu").hidden ? null : $("thememenu").querySelector('[aria-checked="true"]');
  if (cur) cur.focus();
});
popup($("setpanel"), $("setbtn"), false);
function langSelect() {  // Language / Bahasa: pilihan dari server (hello), bahasa aktif terpilih
  const sel = $("lang"), langs = st.langs || { en: "English", id: "Bahasa Indonesia" };
  const sig = Object.entries(langs).join();
  if (sel.dataset.sig !== sig) {
    sel.textContent = "";
    Object.entries(langs).forEach(([k, v]) => { const o = mk("option", null, v); o.value = k; o.lang = k; sel.appendChild(o); });
    sel.dataset.sig = sig;
  }
  sel.value = LANG;
}
$("lang").onchange = (e) => {
  const code = e.target.value;
  post("lang", { lang: code }).then(r => {  // the server switches every conversation and sends a "lang" event to each tab
    if (r.ok === false) { toast(t("Couldn't change it: ", "Tidak bisa diganti: ") + (r.error || t("rejected", "ditolak")), "err"); langSelect(); return; }
    toast(code === "id" ? "Bahasa: Bahasa Indonesia" : "Language: English", "info");
  });
};
function staticLabels() {  // semua teks yang tidak datang dari server, dalam bahasa aktif
  applyLang();
  buildThemes(); applyTheme(); notifyUI(); sideTips(); buildMore(); langSelect(); connLabel();
  ["mode", "model", "effort"].forEach(id => { $(id).dataset.sig = ""; });  // label opsi bisa berganti walau isinya sama
  selects();
}
function relabel() {  // bahasa berganti tanpa reload: teks statis + bagian yang digambar JS
  staticLabels();
  const empty = chat.querySelector(".empty");
  if (empty) empty.replaceWith(emptyState());
  loadSessions(); renderRunning(); renderChips(); keyHint();
  if (st.lastStatus) { chg.git = null; H.status(st.lastStatus); }  // placeholder, footer, tombol Perubahan
  title();
}
["mode", "model", "effort"].forEach(id => $(id).addEventListener("change", settingsChip));
function settingsChip() {  // ringkasan di footer: "Sonnet 5.5 · auto-terima edit · effort tinggi"
  const label = (sel) => { const o = sel.options[sel.selectedIndex]; return o ? o.textContent : ""; };
  const model = (((st.modelInfo || {})[st.model] || {}).label || label($("model")) || st.model || "").split(" · ")[0];
  const mode = (label($("mode")) || "").replace(/^[^\p{L}\p{N}]+/u, "");
  const bits = [model, mode];
  if (st.effort) bits.push("effort " + (st.efforts[st.effort] || st.effort));  // "effort" is the same word in both languages
  $("settext").textContent = bits.filter(Boolean).join(" · ");
  const b = $("setbtn");
  b.classList.toggle("yolo", st.mode === "bypassPermissions");
  b.title = t("Permission mode, model, effort, and language (click to change) · Shift+Tab = switch mode",
    "Mode izin, model, dan effort (klik untuk ganti) · Shift+Tab = ganti mode");
}

buildThemes();
applyTheme();
langSelect();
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

_GUI_LOCKED_HEAD = r'''<!doctype html>
'''
_GUI_LOCKED_BODY = r'''<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>claude-code-mini</title>
<style>body{font:400 16px/24px system-ui,-apple-system,"Segoe UI",sans-serif;color:#E8F3FF;display:flex;
background:radial-gradient(900px 520px at 85% -10%,rgba(56,120,255,.22),transparent 62%),radial-gradient(ellipse at 50% 40%,#060D24 0%,#02040C 72%);
align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px;box-sizing:border-box}
div{max-width:560px;padding:24px;border:1px solid rgba(56,189,255,.38);border-radius:16px;background:rgba(9,17,39,.92);
box-shadow:0 0 0 1px rgba(56,189,255,.12),0 0 32px rgba(56,189,255,.18)}
b{color:#E8F3FF;font-weight:600}code{font:400 14px/20px ui-monospace,Menlo,Consolas,monospace;color:#BFE8FF}</style></head>
<body><div><p><svg viewBox="0 0 256 256" width="24" height="24" aria-hidden="true" style="vertical-align:-5px;margin-right:8px"><mask id="lka" maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256"><rect width="256" height="256" fill="#fff"/><g fill="#000"><circle cx="128" cy="43.2" r="22"/><circle cx="201.4" cy="170.4" r="22"/><circle cx="54.6" cy="170.4" r="22"/></g><path d="M252 128A124 30 0 0 1 4 128" fill="none" stroke="#000" stroke-width="29"/></mask><mask id="lkb" maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256"><rect width="256" height="256" fill="#fff"/><g transform="translate(128 128) scale(0.8) translate(-128 -128)" fill="none" stroke="#000" stroke-width="37.5"><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(90 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(30 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(150 128 128)"/></g><g fill="#000"><circle cx="128" cy="128" r="30"/><circle cx="128" cy="43.2" r="22"/><circle cx="201.4" cy="170.4" r="22"/><circle cx="54.6" cy="170.4" r="22"/></g></mask><g mask="url(#lkb)"><path d="M252 128A124 30 0 0 0 4 128" fill="none" stroke="#8AB4FF" stroke-width="15" stroke-linecap="round"/></g><g mask="url(#lka)"><g transform="translate(128 128) scale(0.8) translate(-128 -128)" fill="none" stroke="#EDEDED" stroke-width="20"><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(90 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(30 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(150 128 128)"/></g></g><g fill="#8AB4FF"><circle cx="128" cy="128" r="23"/><circle cx="128" cy="43.2" r="15"/><circle cx="201.4" cy="170.4" r="15"/><circle cx="54.6" cy="170.4" r="15"/></g><path d="M252 128A124 30 0 0 1 4 128" fill="none" stroke="#8AB4FF" stroke-width="15" stroke-linecap="round"/></svg><b>claude-code-mini</b></p>
'''


@localized
def _gui_locked_html() -> None:
    """The "needs a token" page (opened without the token URL printed in the terminal)."""
    global GUI_LOCKED_HTML
    GUI_LOCKED_HTML = (_GUI_LOCKED_HEAD + T('<html lang="en">', '<html lang="id">') + _GUI_LOCKED_BODY + T(
        '<p>This page needs a token. Open it with the full URL printed in the terminal when you ran\n'
        '<code>claude-code-mini --gui</code> (the address ending in <code>/?t=…</code>).</p></div></body></html>\n',
        '<p>Halaman ini butuh token. Buka lewat URL lengkap yang dicetak di terminal saat menjalankan\n'
        '<code>claude-code-mini --gui</code> (alamat yang berakhiran <code>/?t=…</code>).</p></div></body></html>\n'))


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
        return {"ok": False, "error": T("The file content is corrupted.", "Isi file rusak.")}
    if len(raw) > UPLOAD_MAX:
        return {"ok": False, "error": T(f"File too large (max {UPLOAD_MAX // 1024 // 1024} MB).",
                                        f"File terlalu besar (maks {UPLOAD_MAX // 1024 // 1024} MB).")}
    base = re.sub(r"[^\w.\- ]", "_", Path(name.replace("\\", "/")).name).strip(" .") or T("attachment", "lampiran")
    stem, ext = os.path.splitext(base)
    safe = stem[:80] + ext[:12]
    try:
        path = upload_folder() / safe
        path.write_bytes(raw)
    except OSError as e:
        return {"ok": False, "error": T(f"Could not save: {e}", f"Gagal menyimpan: {e}")}
    return {"ok": True, "path": str(path), "name": safe, "size": len(raw), "image": ext.lower() in IMAGE_EXTS}


IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".bmp": "image/bmp"}


# Header of the attachment list written into user messages (and parsed back: sidebar, GUI bubbles, /export).
# Written in the current language; parsers accept both (ATT_HEADS). Same texts as ATT_HEADS in the GUI JavaScript.
ATT_HEAD_EN = "📎 Attachments from the user (read them with the Read tool):"
ATT_HEAD_ID = "📎 Lampiran dari user (baca dengan tool Read):"
ATT_HEADS = (ATT_HEAD_EN, ATT_HEAD_ID)


@localized
def _att_head() -> None:
    global ATT_HEAD
    ATT_HEAD = T(ATT_HEAD_EN, ATT_HEAD_ID)


def find_att_head(text: str, start: int = 0) -> int:
    """Index of the blank line before an attachment header (either language) in text from start; -1 if none."""
    found = [i for i in (text.find("\n\n" + h, start) for h in ATT_HEADS) if i >= 0]
    return min(found) if found else -1


ATTACH_EXTS = set(IMAGE_TYPES) | {".pdf"}


def fmt_size(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{max(1, round(n / 1024))} KB"


def upload_folder() -> Path:
    folder = private_dir(UPLOAD_DIR) / f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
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
        name = re.sub(r"[^\w.\- ]", "_", src.name).strip(" .") or T("attachment", "lampiran")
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
        dest = upload_folder() / f"{T('paste', 'tempel')}-{time.strftime('%H%M%S')}.png"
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


# Beberapa percakapan GUI jalan bersamaan di satu event loop. Tiap percakapan (slot) punya Console-nya sendiri
# (event ke tab percakapan itu); `console` global meneruskan ke Console milik task yang sedang jalan.
_CONSOLE_VAR: contextvars.ContextVar = contextvars.ContextVar("ccmini_console", default=None)


class _SlotConsole:
    """`console` di mode GUI: print dll. diteruskan ke WebConsole percakapan yang sedang dikerjakan task ini
    (contextvar; task & asyncio.to_thread mewarisinya), selain itu ke terminal."""

    def __init__(self, fallback: Any):
        self._fallback = fallback

    def __getattr__(self, name: str) -> Any:
        return getattr(_CONSOLE_VAR.get() or self._fallback, name)


class WebHub:
    """Event dari UI ke semua tab browser (Server-Sent Events). Riwayatnya disimpan, jadi tab yang baru dibuka atau
    di-reload langsung menampilkan percakapan yang sedang berjalan. Aman dipanggil dari thread lain."""

    LOG_MAX_EVENTS = 5000
    LOG_MAX_BYTES = 8 * 1024 * 1024  # per percakapan: banyak percakapan panjang tetap hemat memori

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.log: deque[dict[str, Any]] = deque()
        self.log_bytes = 0
        self.trimmed = 0  # event awal yang dibuang dari riwayat putar ulang
        self.clients: set[asyncio.Queue] = set()
        self.seq = 0
        self.status: dict[str, Any] | None = None

    @staticmethod
    def ev_size(ev: dict[str, Any]) -> int:
        return 64 + sum(len(v) for v in ev.values() if isinstance(v, str))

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
        self.log_bytes = self.trimmed = 0

    def _push(self, ev: dict[str, Any]) -> None:
        self.seq += 1
        ev["seq"] = self.seq
        if ev["type"] == "status":
            self.status = ev
        elif ev["type"] not in ("draft", "update", "models", "lang"):  # sementara: tidak diputar ulang di tab baru (hello membawa bahasanya)
            self.log.append(ev)
            self.log_bytes += self.ev_size(ev)
            while self.log and (len(self.log) > self.LOG_MAX_EVENTS or self.log_bytes > self.LOG_MAX_BYTES):
                self.log_bytes -= self.ev_size(self.log.popleft())  # paling lama dibuang dulu
                self.trimmed += 1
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
            if not getattr(self.ui, "slot_title", "") and not item.startswith(("/", "!", "#")):
                self.ui.slot_title = clip(oneline(item), 80)  # judul percakapan di daftar "Sedang berjalan"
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
        self.slot_id = ""  # percakapan paralel di GUI: id slot ini (lihat GuiApp)
        self.slot_title = ""

    async def check_session(self, sid: str) -> str:
        """"" kalau sid percakapan di folder ini dan SDK-nya mendukung ganti nama/hapus; kalau tidak, pesan salahnya."""
        if rename_session is None or delete_session is None:
            return T("The SDK is too old for this feature. Run: claude-code-mini --update",
                     "SDK terlalu lama untuk fitur ini. Jalankan: claude-code-mini --update")
        infos = await asyncio.to_thread(session_infos, self.repo, 500)
        return "" if any(s.session_id == sid for s in infos) else T("That conversation isn't in this folder.",
                                                                 "Percakapan itu tidak ada di folder ini.")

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
        self.slot_title = title
        self.hub.reset()
        self.hub.emit("reset", {"kind": kind, "session": session_id or "", "title": title})
        if kind == "resume" and session_id:
            with contextlib.suppress(Exception):
                self.replay_history(session_id)

    def replay_history(self, session_id: str, limit: int = 400) -> None:
        if get_session_messages is None:
            return
        msgs = [m for m in get_session_messages(session_id, directory=str(self.repo))
                if not m.parent_tool_use_id and m.type in ("user", "assistant")]
        until = getattr(self, "view_until", None)
        if until:  # cabang /edit: tampilkan hanya sampai titik fork
            cut = next((i for i, m in enumerate(msgs) if m.uuid == until), None)
            if cut is not None:
                msgs = msgs[:cut + 1]
        msgs = msgs[-limit:]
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
                        console.print(T("[dim]─── this conversation was compacted: messages before this point were "
                                        "summarized ───[/]",
                                        "[dim]─── percakapan ini pernah dipadatkan (compact): pesan sebelum titik ini "
                                        "diringkas ───[/]"))
                    elif not internal_user_text(text):  # obrolan internal (/goal, hook) tidak ditampilkan
                        shown = visible_user_text(text)  # tanpa isi file @mention / konteks yang disisipkan
                        if shown:
                            self.hub.emit("user", {"text": shown, "uuid": m.uuid or ""})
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
            self.hub.emit("answered", {"id": qid, "value": None, "label": T("Cancelled", "Dibatalkan")})
            raise
        finally:
            self.waiters.pop(qid, None)
        label = next((o["label"] for o in opts if o["value"] == value), T("Cancelled", "Dibatalkan"))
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
        ids = [*MODEL_ALIASES.values(), *([self.args.model] if getattr(self.args, "model", None) else [])]
        return {"models": dict(model_choices()),
                "model_info": {v: {"label": model_label(v),
                                   "efforts": (MODEL_INFO.get(v) or MODEL_INFO.get(model_base(v)) or {}).get("efforts") or []}
                               for v in ids}}

    def models_changed(self) -> None:
        self.hub.emit("models", self.models_payload())

    def language_changed(self) -> None:
        super().language_changed()
        self.hub.emit("lang", {"lang": LANG, "modes": MODE_LABEL, "efforts": EFFORT_LABEL, **self.models_payload()})

    async def ask_questions_web(self, inp: dict[str, Any]) -> Any:
        """AskUserQuestion di browser: kartu pilihan per pertanyaan; jawabannya JSON {pertanyaan: jawaban}."""
        qs = self.questions_of(inp)
        self.ask_seq += 1
        qid = f"q{self.ask_seq}"
        fut = asyncio.get_running_loop().create_future()
        self.waiters[qid] = fut
        self.hub.emit("ask", {"id": qid, "kind": "questions", "title": T("❓ Claude asks", "❓ Claude bertanya"), "body": "",
                              "options": [], "questions": qs, "reason": None})
        try:
            value, _ = await fut
        except BaseException:
            self.hub.emit("answered", {"id": qid, "value": None, "label": T("Cancelled", "Dibatalkan")})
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
            self.hub.emit("answered", {"id": qid, "value": None, "label": T("Cancelled", "Dibatalkan")})
            return self.cancelled(T("Claude's question", "Pertanyaan Claude"))
        if not answers:
            self.hub.emit("answered", {"id": qid, "value": "skip", "label": T("Claude decides", "Claude memutuskan sendiri")})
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
                "plan", T("📋 Claude's plan", "📋 Rencana dari Claude"),
                md_html(await self.plan_text(inp) or T("(empty plan)", "(rencana kosong)")),
                [("1", T("Yes, start and auto-accept edits", "Ya, mulai dan auto-terima edit")),
                 ("2", T("Yes, but ask before each edit", "Ya, tapi tanya dulu setiap edit")),
                 ("no", T("No, keep planning", "Tidak, lanjut merencanakan"))],
                reason=T("What should change in the plan?", "Apa yang perlu diubah dari rencananya?"))
            return self.cancelled(T("Plan approval", "Persetujuan rencana")) if ans is None else self.plan_answer(ans, why)
        title, body, suggestions, rules, where = self.permission_view(tool, inp, ctx)
        note = (T(f"saved in {where}", f"disimpan di {where}") if where else "") if rules else \
            T("until claude-code-mini closes", "sampai claude-code-mini ditutup")
        ans, why = await self.ask_web(
            "permission", f"🔐 {title}", rich_html(body),
            [("yes", T("Yes", "Ya")),
             ("always", T(f"Yes, and don't ask again for {rules or tool}", f"Ya, dan jangan tanya lagi untuk {rules or tool}"),
              note),
             ("no", T("No, and tell Claude what to do instead", "Tidak, dan beri tahu Claude harus bagaimana"))],
            reason=T("Tell Claude what to do instead (optional)", "Kasih tahu Claude harus gimana (opsional)"))
        return self.cancelled(T(f"{tool} permission", f"Izin {tool}")) if ans is None else self.permission_answer(tool, ans, suggestions, rules, why)

    def cancelled(self, what: str) -> PermissionResultDeny:
        console.print(T(f"[yellow]✗ {what} cancelled[/]", f"[yellow]✗ {what} dibatalkan[/]"))
        if self.fg_active:
            self.interrupted = True
        return PermissionResultDeny(message=T("The user cancelled this request.", "User membatalkan permintaan ini."),
                                    interrupt=self.fg_active)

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
                                      + [("cancel", T("Cancel", "Batal"))])
        return int(value) if value and value.isdigit() else None

    async def pick_session(self, exclude: str | None = None) -> str | None:
        sessions = session_list(self.repo, exclude)
        if not sessions:
            return None
        i = await self.choose(T("Resume an earlier conversation in this folder:", "Lanjutkan percakapan lama di folder ini:"),
                              [label for _, label in sessions])
        return sessions[i][0] if i is not None else None

    # --- status untuk browser ---
    def status_snapshot(self) -> dict[str, Any]:
        auto = self.auto_running()
        if self.fg_active:
            working = self.status_text().plain
        elif auto:
            dur = fmt_dur(time.monotonic() - self.auto_start)
            working = T(f"✻ Claude is responding to a background task… ({dur} · esc to interrupt)",
                        f"✻ Claude menanggapi tugas background… ({dur} · esc untuk berhenti)")
        elif self.shell_proc is not None:
            working = T("! command running… (esc to interrupt)", "! command sedang berjalan… (esc untuk berhenti)")
        else:
            working = ""
        esc = r"esc (?:untuk berhenti|to (?:interrupt|stop|cancel))"  # GUI: tombol "Stop Esc" (both languages)
        working = re.sub(rf"\s*·\s*{esc}(?=\))|\s*\({esc}\)", "", working)
        g = self.goal
        return {
            "busy": self.busy() or auto, "working": working, "asking": bool(self.waiters),
            "mode": self.args.mode, "mode_label": MODE_LABEL.get(self.args.mode, self.args.mode), "model": self.args.model, "effort": self.args.effort or "",
            "cost": f"${self.cost_total:.4f}", "ctx": None if self.ctx_pct is None else round(self.ctx_pct),
            "goal": (f"🎯 {clip(oneline(g.condition), 60)} · {g.checks} {T('checks', 'cek')}"
                     + (T(" · ⏸ paused", " · ⏸ dijeda") if g.paused else "")) if g else "",
            "pending": [label for _, label in list(self.sent_pending)], "queued": list(self.prompt.queue),
            "tasks": [self.task_line(t, 160).plain.strip() for t in self.running_bg()],
            "session": self.session_id or "",
            "git": self.git_badge(), "is_git": self.git_top not in (None, False),
            "cost_all": (f"${self.app.total_cost():.4f}" if getattr(self, "app", None) is not None and len(self.app.slots) > 1 else ""),
            "worktree": (self.worktree or {}).get("name", ""), "ci": self.ci_status,
            "limit": self.limit_label() if self.limit_at else "",
        }

    async def show_turn_changes(self, files: list[dict[str, Any]]) -> None:
        """GUI: kartu "N file berubah" dengan tombol ke panel Perubahan dan Commit."""
        self.hub.emit("changes", {"files": [{"path": f["path"], "status": f["status"]} for f in files[:200]],
                                  "add": sum(f["add"] for f in files), "del": sum(f["del"] for f in files)})

    def on_checkpoint(self, uuid: str, label: str) -> None:
        self.hub.emit("checkpoint", {"uuid": uuid, "text": label})

    def notify_done(self, text: str) -> None:
        self.hub.emit("notice", {"text": text})

    def hello(self) -> dict[str, Any]:
        return {"slot": getattr(self, "slot_id", ""), "repo": str(self.repo), "name": self.repo.name or str(self.repo), "modes": MODE_LABEL,
                "cycle": MODE_CYCLE, **self.models_payload(), "efforts": EFFORT_LABEL, "windows": WINDOWS,
                "update": update_notice() or "", "lang": LANG, "langs": LANGS}

    def completions(self, text: str) -> list[dict[str, str]]:
        """Saran untuk kolom chat: /perintah di awal baris, @path di mana saja."""
        word = re.search(r"(?<!\S)\S*$", text).group(0)  # type: ignore[union-attr]
        if word.startswith("/") and text.lstrip() == word:
            # every match (the list scrolls): a cut at 60 in alphabetical order hid the commands from /t… on
            return [{"value": c + " ", "label": c, "meta": clip(self.prompt.commands.get(c) or "", 70)}
                    for c in sorted(self.prompt.commands) if c.startswith(word)][:300]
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
                    console.print(T(f"[green]✓ Model switched to {model}[/]", f"[green]✓ Model diganti ke {model}[/]"))
                except Exception as e:
                    console.print(T(f"[red]✗ Could not switch the model: {e}[/]", f"[red]✗ Gagal mengganti model: {e}[/]"))
        elif action == "lang":  # GUI language menu: every open conversation switches together
            code = lang_code(body.get("lang"))
            if code is None:
                return {"ok": False, "error": T("unknown language", "bahasa tidak dikenal")}
            set_lang(code)
            self.language_changed()
        elif action == "effort":
            level = str(body.get("effort") or "")
            if level not in EFFORTS and level != "":
                return {"ok": False, "error": T("unknown effort", "effort tidak dikenal")}
            if level != (self.args.effort or ""):
                if not self.client:
                    return {"ok": False, "error": T("Claude isn't connected yet", "Claude belum tersambung")}
                return {"ok": await set_effort(self.client, self, level)}
        elif action == "complete":
            return {"items": self.completions(str(body.get("text") or ""))}
        elif action == "rename":  # sidebar: ganti nama percakapan
            sid, title = str(body.get("id") or ""), oneline(str(body.get("title") or ""))[:100]
            err = await self.check_session(sid)
            if err or not title:
                return {"ok": False, "error": err or T("The name can't be empty.", "Nama tidak boleh kosong.")}
            try:
                await asyncio.to_thread(rename_session, sid, title, str(self.repo))
            except Exception as e:
                return {"ok": False, "error": T(f"Could not rename: {e}", f"Gagal mengganti nama: {e}")}
        elif action == "delete":  # sidebar: hapus percakapan (browser sudah minta konfirmasi)
            sid = str(body.get("id") or "")
            err = await self.check_session(sid)
            if not err and sid == self.session_id:
                err = T("The open conversation can't be deleted. Switch to or start another conversation first.",
                        "Percakapan yang sedang dibuka tidak bisa dihapus. Pindah atau mulai percakapan baru dulu.")
            if err:
                return {"ok": False, "error": err}
            try:
                await asyncio.to_thread(delete_session, sid, str(self.repo))
            except Exception as e:
                return {"ok": False, "error": T(f"Could not delete: {e}", f"Gagal menghapus: {e}")}
        elif action == "changes":  # panel Perubahan: daftar file + diff (giliran terakhir / belum masuk commit / branch)
            view = str(body.get("view") or "uncommitted")
            data = await asyncio.to_thread(collect_changes, self, view if view in DIFF_VIEWS else "uncommitted")
            data.setdefault("files", [])
            return data
        elif action == "usage":  # dashboard biaya (30 hari, dari catatan lokal)
            return {"ok": True, **(await asyncio.to_thread(usage_stats))}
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


def build_web_app(app: "GuiApp", token: str, cookie: str, launch: list[str] | None = None,
                  extra_hosts: set[str] | None = None, any_ip: bool = False) -> Any:
    from starlette.applications import Starlette
    from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
    from starlette.routing import Route

    loopback = {"127.0.0.1", "localhost", "::1"}
    def page_headers(nonce: str = "") -> dict[str, str]:
        """Security headers of an HTML page. Scripts run only with this response's nonce (the page's own two inline
        scripts carry it): markup that reaches the page some other way, e.g. through a bug in how tool output or
        Markdown is turned into HTML, cannot run a script or an inline event handler. No nonce (the "needs a token"
        page): no script at all."""
        scripts = f"script-src 'nonce-{nonce}'; " if nonce else ""
        return {
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
            "X-Content-Type-Options": "nosniff", "Cross-Origin-Opener-Policy": "same-origin",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
            "Content-Security-Policy": (f"default-src 'none'; {scripts}style-src 'unsafe-inline'; "
                                        "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
                                        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"),
        }

    allowed = loopback | {h.lower() for h in (extra_hosts or set())}

    def name_ok(name: str) -> bool:
        """Tolak DNS rebinding: nama host harus loopback / host --host / --allow-host. Alamat IP langsung aman
        (rebinding butuh nama domain), jadi dengan --host 0.0.0.0 semua IP diterima."""
        if name in allowed:
            return True
        if any_ip:
            import ipaddress
            with contextlib.suppress(ValueError):
                ipaddress.ip_address(name)
                return True
        return False

    def host_ok(request: Any) -> bool:
        host = (request.headers.get("host") or "").lower()
        name = host[1:host.find("]")] if host.startswith("[") else host.rsplit(":", 1)[0]
        if not name_ok(name):
            return False
        origin = request.headers.get("origin")
        if origin and not name_ok((urllib.parse.urlsplit(origin).hostname or "").lower()):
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
            return HTMLResponse(GUI_LOCKED_HTML, status_code=403, headers=page_headers())
        nonce = secrets.token_urlsafe(18)
        html = GUI_HTML.replace("__CCM_NONCE__", nonce).replace("__CCM_TOKEN__", json.dumps(token))
        resp = HTMLResponse(html, headers=page_headers(nonce))
        if via_url:  # reload tanpa token di URL tetap bisa (cookie ini tidak dikirim ke situs lain)
            resp.set_cookie(cookie, token, httponly=True, samesite="strict", path="/")
        return resp

    async def events(request: Any) -> Any:
        if not (host_ok(request) and (token_ok(request.query_params.get("t")) or token_ok(request.cookies.get(cookie)))):
            return PlainTextResponse("forbidden", status_code=403)
        slot = app.get(request.query_params.get("s"))  # percakapan yang ditampilkan tab ini
        ui, hub = slot.ui, slot.hub
        q: asyncio.Queue = asyncio.Queue()
        hub.clients.add(q)

        def sse(ev: dict[str, Any]) -> str:  # ASCII saja: surrogate yang terpotong di output tool tidak memutus stream
            return "data: " + json.dumps(ev) + "\n\n"

        async def gen() -> Any:
            try:
                yield sse({"type": "hello", **ui.hello()})
                if hub.trimmed:  # riwayat putar ulang dipangkas: beri tahu, percakapan lengkap tetap di Riwayat
                    yield sse({"type": "log", "seq": 0, "html": "<span class='d'>" + T(
                        "… the start of this conversation isn't replayed in this tab (to save memory). Reopen it from "
                        "the history to see all of it.",
                        "… bagian awal percakapan ini tidak ditampilkan ulang di tab ini (hemat memori). Buka lagi dari "
                        "Riwayat untuk melihat semuanya.") + "</span>\n"})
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
            mb = UPLOAD_MAX // 1024 // 1024
            return JSONResponse({"ok": False, "error": T(f"File too large (max {mb} MB).", f"File terlalu besar (maks {mb} MB).")},
                                status_code=413)
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        return JSONResponse(await app.handle_api(request.path_params["action"], body))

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

    async def font(request: Any) -> Any:
        """Huruf GUI (Geist). Tanpa token: isinya publik dan tidak mengandung data user."""
        if not host_ok(request):
            return PlainTextResponse("forbidden", status_code=403)
        name = str(request.path_params.get("name") or "")
        data = GUI_FONTS.get(name[:-6] if name.endswith(".woff2") else "")
        if data is None:
            return PlainTextResponse("not found", status_code=404)
        return Response(base64.b64decode(data), media_type="font/woff2", headers={
            "Cache-Control": "public, max-age=604800, immutable", "X-Content-Type-Options": "nosniff"})

    return Starlette(routes=[Route("/", page), Route("/events", events), Route("/upload", upload_file), Route("/font/{name}", font),
                             Route("/api/{action}", api, methods=["POST"])])


async def start_web_server(make_app: Any, port: int, host: str = "127.0.0.1") -> tuple[Any, asyncio.Task, int]:
    """Jalankan uvicorn di event loop ini, di host (bawaan 127.0.0.1). Kalau port terpakai, coba port berikutnya.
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
    for cand in [port, *range(port + 1, min(port + 20, 65536)), 0] if port else [0]:  # ports stop at 65535
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if not WINDOWS:  # di Windows SO_REUSEADDR malah membolehkan dua proses memakai port yang sama
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, cand))
        except OSError:
            s.close()
            continue
        sock = s
        break
    if sock is None:
        raise OSError(T("no free port for the GUI", "tidak ada port kosong untuk GUI"))
    config = uvicorn.Config(make_app(sock.getsockname()[1]), log_level="warning", access_log=False, lifespan="off", timeout_graceful_shutdown=1,
                            server_header=False)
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


MAX_SLOTS = 8  # percakapan paralel di GUI (tiap percakapan = satu proses Claude Code)


class GuiSlot:
    """Satu percakapan di GUI: UI, aliran event ke browser, Console, dan task loop percakapannya sendiri."""

    def __init__(self, app: "GuiApp", num: int, args: argparse.Namespace, repo: Path | None = None):
        self.app, self.id = app, f"s{num}"
        self.hub = WebHub()
        self.hub.loop = app.loop
        self.ui = WebUI(repo or app.repo, args, self.hub)
        self.ui.slot_id = self.id
        self.ui.app = app  # type: ignore[attr-defined]
        self.console = WebConsole(self.hub.emit)
        self.task: asyncio.Task | None = None


class GuiApp:
    """Beberapa percakapan sekaligus di satu server GUI (seperti "threads" di T3 Code): percakapan baru atau
    percakapan lama bisa dibuka selagi percakapan lain masih bekerja, tanpa menghentikannya."""

    def __init__(self, repo: Path, args: argparse.Namespace, loop: asyncio.AbstractEventLoop):
        self.repo, self.args, self.loop = repo, args, loop
        self.slots: dict[str, GuiSlot] = {}
        self.seq = 0
        self.done = asyncio.Event()
        self.error: BaseException | None = None
        self.closed_cost = 0.0  # biaya percakapan yang sudah ditutup (tetap dihitung untuk --budget)
        self.budget_hit = False

    def total_cost(self) -> float:
        """Biaya semua percakapan GUI di run ini (yang terbuka + yang sudah ditutup)."""
        return self.closed_cost + sum(sl.ui.cost_total for sl in self.slots.values())

    def budget_left(self) -> float | None:
        return None if not self.args.budget else self.args.budget - self.total_cost()

    async def budget_guard(self) -> None:
        """--budget berlaku untuk semua percakapan bersama: begitu totalnya habis, giliran yang jalan dihentikan dan
        pesan baru ditolak (batas per proses dari SDK hanya melihat proses itu sendiri)."""
        while True:
            await asyncio.sleep(1)
            left = self.budget_left()
            if left is None or left > 0 or self.budget_hit:
                continue
            self.budget_hit = True
            for sl in list(self.slots.values()):
                ui = sl.ui
                token = _CONSOLE_VAR.set(sl.console)
                try:
                    if ui.busy() or ui.auto_running():
                        ui.interrupt_turn()
                        ui.interrupt_auto()
                    budget, used = self.args.budget, self.total_cost()
                    console.print(T(f"[red]✗ The ${budget} budget for all conversations is used up (spent ${used:.4f}). "
                                    "The turn was stopped; run again with a larger --budget to continue.[/]",
                                    f"[red]✗ Budget ${budget} untuk semua percakapan sudah habis "
                                    f"(terpakai ${used:.4f}). Giliran dihentikan; jalankan ulang dengan --budget "
                                    "yang lebih besar untuk melanjutkan.[/]"))
                finally:
                    _CONSOLE_VAR.reset(token)

    def get(self, slot_id: Any) -> GuiSlot:
        return self.slots.get(str(slot_id or "")) or next(iter(self.slots.values()))

    def spawn(self, resume_id: str | None = None, cont: bool = False, like: GuiSlot | None = None,
              repo: Path | None = None, worktree: dict[str, str] | None = None) -> GuiSlot:
        """Percakapan baru (atau lanjutan resume_id) dengan model/mode/effort yang sama seperti `like`; repo/worktree:
        percakapan itu jalan di worktree terpisah."""
        self.seq += 1
        args = copy.copy(like.ui.args if like else self.args)
        args.resume, args.cont = None, False
        if worktree is not None:
            args.worktree_info = worktree
        left = self.budget_left()
        if left is not None:  # batas per proses = sisa budget bersama
            args.budget = round(max(left, 0.01), 4)
        slot = GuiSlot(self, self.seq, args, repo)
        self.slots[slot.id] = slot
        slot.task = asyncio.ensure_future(self.run_slot(slot, resume_id, cont))
        return slot

    async def run_slot(self, slot: GuiSlot, rid: str | None, cont: bool) -> None:
        _CONSOLE_VAR.set(slot.console)  # semua output percakapan ini (dan task turunannya) ke tab-nya sendiri
        ui, hub = slot.ui, slot.hub
        ticker = asyncio.ensure_future(status_ticker(ui, hub))
        try:
            if cont and not rid:  # -c: lembar riwayat percakapan terakhir ikut ditampilkan
                latest = await asyncio.to_thread(session_infos, self.repo, 1)
                if latest:
                    ui.new_view("resume", latest[0].session_id)
            if rid:
                ui.new_view("resume", rid)
            while True:
                action = await session(ui, rid, cont)
                cont = False
                done, rid = after_session(ui, action, self.repo)
                if done:  # /exit (tombol Keluar) dari percakapan mana pun menutup seluruh GUI
                    self.finish()
                    return
        except asyncio.CancelledError:
            raise
        except BaseException as e:
            if not isinstance(e, KeyboardInterrupt):
                text = explain_error(e, ui.args.buffer_mb) if isinstance(e, Exception) else str(e)
                hub.emit("fatal", {"text": T(f"claude-code-mini stopped because of an error: {text}",
                                            f"claude-code-mini berhenti karena error: {text}")})
            self.finish(e)
        finally:
            ticker.cancel()

    def finish(self, err: BaseException | None = None) -> None:
        if err is not None and self.error is None:
            self.error = err
        self.done.set()

    async def close_slot(self, slot_id: str) -> str:
        """Tutup satu percakapan (prosesnya dihentikan, percakapannya tetap tersimpan). "" kalau berhasil."""
        slot = self.slots.get(slot_id)
        if slot is None:
            return T("That conversation is already closed.", "Percakapan itu sudah ditutup.")
        if len(self.slots) == 1:
            return T("This is the only open conversation.", "Ini satu-satunya percakapan yang terbuka.")
        del self.slots[slot_id]
        self.closed_cost += slot.ui.cost_total
        if slot.task is not None:
            slot.task.cancel()
            with contextlib.suppress(BaseException):
                await slot.task
        slot.hub.emit("bye", {"closed": True})
        await asyncio.sleep(0.1)
        slot.hub.close()
        return ""

    def summary(self) -> list[dict[str, Any]]:
        out = []
        for sl in self.slots.values():
            ui = sl.ui
            out.append({"id": sl.id, "title": ui.slot_title or T("New conversation", "Percakapan baru"), "session": ui.session_id or "",
                        "worktree": (ui.worktree or {}).get("name", ""),
                        "busy": bool(ui.busy() or ui.auto_running()), "asking": bool(ui.waiters),
                        "tasks": len(ui.running_bg()), "cost": f"${ui.cost_total:.4f}"})
        return out

    async def handle_api(self, action: str, body: dict[str, Any]) -> dict[str, Any]:
        """Aksi tingkat aplikasi (daftar/buka/tutup percakapan); selebihnya diteruskan ke percakapan `body.slot`."""
        if action == "slots":
            return {"ok": True, "items": self.summary()}
        if action == "lang":  # one language for the whole app: every conversation tab switches together
            code = lang_code(body.get("lang"))
            if code is None:
                return {"ok": False, "error": T("unknown language", "bahasa tidak dikenal")}
            set_lang(code)
            for sl in list(self.slots.values()):
                sl.ui.language_changed()
            return {"ok": True, "lang": code}
        if action == "spawn":
            from_slot = self.get(body.get("slot"))
            sid = str(body.get("resume") or "")
            left = self.budget_left()
            if left is not None and left <= 0:
                return {"ok": False, "error": T(f"The ${self.args.budget} budget for all conversations is used up.",
                                                f"Budget ${self.args.budget} untuk semua percakapan sudah habis.")}
            if body.get("worktree") and not sid:  # percakapan baru di worktree sendiri: tidak bentrok file
                if len(self.slots) >= MAX_SLOTS:
                    return {"ok": False, "error": T(f"At most {MAX_SLOTS} parallel conversations. Close one first.",
                                                f"Maksimal {MAX_SLOTS} percakapan paralel. Tutup salah satu dulu.")}
                name = slugify(str(body.get("name") or "")) if body.get("name") else "paralel-" + time.strftime("%H%M%S")
                try:
                    path, info = await asyncio.to_thread(setup_worktree, self.repo, name)
                except SystemExit as e:  # setup_worktree melapor kesalahan lewat SystemExit (dipakai juga oleh CLI)
                    return {"ok": False, "error": str(e).lstrip("✗ ").strip() or T("Could not create the worktree.", "Worktree gagal dibuat.")}
                if info.get("created"):
                    await asyncio.to_thread(run_worktree_setup, path)
                return {"ok": True, "slot": self.spawn(like=from_slot, repo=path, worktree=info).id,
                        "worktree": info["name"], "branch": info["branch"]}
            if sid:
                open_in = next((sl for sl in self.slots.values() if sl.ui.session_id == sid), None)
                if open_in is not None:  # sudah terbuka di percakapan lain: pindah ke sana saja
                    return {"ok": True, "slot": open_in.id}
                if sid not in {x.session_id for x in await asyncio.to_thread(session_infos, self.repo, 500)}:
                    return {"ok": False, "error": T("That conversation isn't in this folder.", "Percakapan itu tidak ada di folder ini.")}
            if len(self.slots) >= MAX_SLOTS:
                return {"ok": False, "error": T(f"At most {MAX_SLOTS} parallel conversations. Close one first.",
                                                f"Maksimal {MAX_SLOTS} percakapan paralel. Tutup salah satu dulu.")}
            return {"ok": True, "slot": self.spawn(sid or None, like=from_slot).id}
        if action == "close":
            err = await self.close_slot(str(body.get("id") or ""))
            return {"ok": not err, "error": err, "items": self.summary()}
        slot = self.get(body.get("slot"))
        if action == "send" and self.budget_hit:
            return {"ok": False, "error": T(f"The ${self.args.budget} budget for all conversations is used up.",
                                                f"Budget ${self.args.budget} untuk semua percakapan sudah habis.")}
        if action == "delete" and any(sl.ui.session_id == str(body.get("id") or "") for sl in self.slots.values()):
            return {"ok": False, "error": T("That conversation is open. Close it from the Running list first.",
                                            "Percakapan itu sedang terbuka. Tutup dulu dari daftar Sedang berjalan.")}
        token = _CONSOLE_VAR.set(slot.console)  # output perintah dari browser ke tab percakapan itu
        try:
            return await slot.ui.handle_api(action, body)
        finally:
            _CONSOLE_VAR.reset(token)


def local_ips() -> list[str]:
    """IPv4 komputer ini yang bisa dihubungi perangkat lain (bukan loopback)."""
    import socket
    ips: list[str] = []
    with contextlib.suppress(OSError):  # IP keluar utama (tidak ada paket yang benar-benar dikirim)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ips.append(s.getsockname()[0])
    with contextlib.suppress(OSError):
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.append(str(info[4][0]))
    ts = tailscale_ip()
    if ts:
        ips.append(ts)
    return [ip for ip in dict.fromkeys(ips) if ip and not ip.startswith("127.")]


def tailscale_ip() -> str:
    exe = shutil.which("tailscale") or ("/Applications/Tailscale.app/Contents/MacOS/Tailscale"
                                        if Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale").exists() else "")
    if not exe:
        return ""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        r = subprocess.run([exe, "ip", "-4"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.split()[0]
    return ""


def gui_bind(args: argparse.Namespace) -> tuple[str, set[str], bool, list[str]]:
    """--host -> (alamat bind, nama host yang diterima, semua IP diterima?, URL IP untuk perangkat lain)."""
    import socket
    host = (getattr(args, "host", None) or "127.0.0.1").strip()
    extra = {h.strip().lower() for h in (getattr(args, "allow_host", None) or []) if h.strip()}
    if host in ("127.0.0.1", "localhost", "::1"):
        return "127.0.0.1", extra, False, []
    if host.lower() == "tailscale":
        host = tailscale_ip()
        if not host:
            raise SystemExit(T("--host tailscale: no Tailscale IP found. Make sure Tailscale is installed and connected "
                               "(tailscale ip -4).",
                               "--host tailscale: IP Tailscale tidak ditemukan. Pastikan Tailscale terpasang dan tersambung "
                               "(tailscale ip -4)."))
    name = socket.gethostname().lower()
    extra |= {host.lower(), name, name.split(".")[0], name.split(".")[0] + ".local"}
    if host == "0.0.0.0":
        return host, extra, True, local_ips()
    return host, extra, False, [host]


def run_gui(repo: Path, args: argparse.Namespace, resume_id: str | None, continue_last: bool) -> WebUI:
    """Mode --gui: server web lokal + percakapan Claude (bisa beberapa sekaligus) di event loop yang sama, sampai
    /exit atau Ctrl+C di terminal."""
    global console
    term = console
    token = secrets.token_urlsafe(24)
    result: list[WebUI] = []

    async def main_coro() -> None:
        global console
        app = GuiApp(repo, args, asyncio.get_running_loop())
        server = task = None
        try:
            console = _SlotConsole(term)  # tiap percakapan menulis ke tab-nya sendiri (lihat GuiApp.run_slot)
            first = app.spawn(resume_id, continue_last)
            result.append(first.ui)
            # cookie per port: dua GUI di port berbeda tidak saling menimpa
            launch = [secrets.token_urlsafe(18)]
            bind, extra, any_ip, lan_ips = gui_bind(args)
            server, task, port = await start_web_server(
                lambda p: build_web_app(app, token, f"ccmini_{p}", launch, extra, any_ip), args.port, bind)
            url = f"http://127.0.0.1:{port}/?t={token}"
            # Browser dibuka dengan kode sekali pakai: baris perintah proses browser bisa dilihat proses lain (ps),
            # token permanennya tidak ikut di sana. URL ber-token hanya dicetak di terminal ini.
            opened = not args.no_browser and open_browser(f"http://127.0.0.1:{port}/?c={launch[0]}")
            term.print(f"[bold cyan]⚛ claude-code-mini GUI[/] · 📂 {rich_escape(str(repo))}")
            term.print(f"  {url}", soft_wrap=True, highlight=False)
            term.print("[dim]  " + (T("The browser is open. ", "Browser sudah dibuka. ") if opened
                                    else T("Open the URL above in a browser. ", "Buka URL di atas di browser. "))
                       + T("Keep this terminal open; Ctrl+C (or /exit in the GUI) to stop.[/]",
                           "Biarkan terminal ini terbuka; Ctrl+C (atau /exit di GUI) untuk berhenti.[/]"))
            if not opened and not lan_ips:
                term.print(T(f"[dim]  On a server: run on your computer  ssh -L {port}:127.0.0.1:{port} user@server  "
                             "then open that URL in a browser.[/]",
                             f"[dim]  Di server: jalankan di komputermu  ssh -L {port}:127.0.0.1:{port} user@server  "
                             "lalu buka URL itu di browser.[/]"), soft_wrap=True)
            if lan_ips:
                term.print(T("[bold]  From a phone / another computer:[/]", "[bold]  Dari HP / komputer lain:[/]"))
                for ip in lan_ips:
                    term.print(f"    http://{ip}:{port}/?t={token}", soft_wrap=True, highlight=False)
                tailnet = any(ip.startswith("100.") for ip in lan_ips)
                term.print(T("[yellow]  ⚠ Anyone with this token URL can control Claude on this computer "
                             "(including running commands). Don't share it." + ("" if tailnet else
                             " The connection is unencrypted HTTP: use it only on a trusted network, or more safely over "
                             "Tailscale (--host tailscale).") + "[/]",
                             "[yellow]  ⚠ Siapa pun yang memegang URL ber-token ini bisa mengendalikan Claude di komputer ini "
                             "(termasuk menjalankan command). Jangan dibagikan." + ("" if tailnet else
                             " Koneksinya HTTP tanpa enkripsi: pakai hanya di jaringan tepercaya, atau lebih aman lewat "
                             "Tailscale (--host tailscale).") + "[/]"), soft_wrap=True)
                if args.mode == "bypassPermissions":
                    term.print(T("[bold red]  ⚠ YOLO mode + network access: commands run without asking. "
                                 "Strongly discouraged.[/]",
                                 "[bold red]  ⚠ Mode YOLO + akses dari jaringan: command dijalankan tanpa bertanya. "
                                 "Sangat tidak disarankan.[/]"), soft_wrap=True)
            stopping = False

            def request_stop() -> None:  # Ctrl+C pertama: tutup semua percakapan dengan rapi; kedua: paksa
                nonlocal stopping
                if stopping:
                    return
                stopping = True
                term.print(T("\n[dim]Closing the GUI… (Ctrl+C again to force)[/]", "\n[dim]Menutup GUI… (Ctrl+C sekali lagi untuk memaksa)[/]"))
                release()
                with contextlib.suppress(ValueError):
                    signal.signal(signal.SIGINT, signal.default_int_handler)
                for sl in list(app.slots.values()):
                    sl.ui.prompt.abort(EOFError())

            release = on_ctrl_c(asyncio.get_running_loop(), request_stop)
            await asyncio.to_thread(clean_uploads)

            async def update_watch() -> None:  # versi baru terdeteksi saat GUI jalan -> beri tahu browser
                note = update_notice(await asyncio.to_thread(check_for_update))
                if note:
                    for sl in list(app.slots.values()):
                        sl.hub.emit("update", {"text": note})

            asyncio.ensure_future(update_watch())
            guard = asyncio.ensure_future(app.budget_guard())
            await app.done.wait()
            guard.cancel()
        finally:
            slots = list(app.slots.values())
            for sl in slots:  # percakapan lain yang masih jalan ikut ditutup (prosesnya dihentikan dengan rapi)
                if sl.task is not None and not sl.task.done():
                    sl.task.cancel()
            await asyncio.gather(*(sl.task for sl in slots if sl.task is not None), return_exceptions=True)
            console = term
            for sl in slots:
                sl.hub.emit("bye", {})
            await asyncio.sleep(0.3)
            for sl in slots:
                sl.hub.close()
            if server is not None:
                server.should_exit = True
                with contextlib.suppress(BaseException):
                    await asyncio.wait_for(task, 5)
            if slots and result and all(sl.ui is not result[0] for sl in slots):
                result[0] = slots[0].ui  # percakapan pertama sudah ditutup: main() melaporkan yang masih terbuka
            for sl in slots:  # percakapan lain yang masih terbuka: cara melanjutkannya (yang utama dicetak main())
                if result and sl.ui is not result[0] and sl.ui.session_id:
                    other = rich_escape(clip(sl.ui.slot_title or sl.id, 50))
                    term.print(T(f"[dim]Other conversation ({other}):[/]  ", f"[dim]Percakapan lain ({other}):[/]  ")
                               + f"{self_command()} {quote_arg(str(repo))} --gui --resume {sl.ui.session_id}",
                               soft_wrap=True)
        if app.error is not None:
            raise app.error

    try:
        asyncio.run(main_coro())
    except KeyboardInterrupt:
        console = term
        term.print(T("\n[dim]GUI stopped.[/]", "\n[dim]GUI dihentikan.[/]"))
    return result[0] if result else WebUI(repo, args, WebHub())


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
            goal = rich_escape(clip(oneline(had_goal.condition), 60)) if had_goal else ""
            console.print(T("[dim]✻ New conversation started (old context dropped"
                            + (f' · goal "{goal}" cancelled too' if had_goal else "") + ")[/]",
                            "[dim]✻ Percakapan baru dimulai (konteks lama dibuang"
                            + (f' · goal "{goal}" ikut dibatalkan' if had_goal else "") + ")[/]"))
        return False, None
    if isinstance(action, tuple) and action[0] == "fork":  # /edit: cabang baru sampai sebelum pesan yang diedit
        cost = ui.cost_total
        fork = getattr(ui, "fork_at", None)
        ui.reset()
        ui.cost_base = cost
        ui.pending_context.clear()
        ui.view_until = fork[0] if fork else None  # type: ignore[attr-defined]
        ui.new_view("resume", action[1])
        ui.view_until = None  # type: ignore[attr-defined]
        console.print(T("[dim]✎ Conversation rewound to before that message (a new branch; the original stays in the "
                        "history). Edit the message and send it.[/]",
                        "[dim]✎ Percakapan dikembalikan ke sebelum pesan itu (cabang baru; percakapan aslinya tetap ada di "
                        "riwayat). Ubah pesannya lalu kirim.[/]"))
        return False, action[1]
    if isinstance(action, tuple) and action[0] == "resume":
        cost, had_goal = ui.cost_total, ui.goal
        ui.reset()
        ui.cost_base = cost
        ui.pending_context.clear()
        ui.new_view("resume", action[1])
        goal = rich_escape(clip(oneline(had_goal.condition), 60)) if had_goal else ""
        console.print(T("[dim]✻ Earlier conversation resumed"
                        + (f' · goal "{goal}" stays saved in the previous conversation' if had_goal else "") + "[/]",
                        "[dim]✻ Percakapan lama dilanjutkan"
                        + (f' · goal "{goal}" tetap tersimpan di percakapan tadi' if had_goal else "") + "[/]"))
        return False, action[1]
    # action == "recover": sambung ulang otomatis, lanjutkan percakapan yang sama
    ui.failures += 1
    if ui.failures > MAX_RECOVERY:
        console.print(T(f"[red]✗ Could not recover after {MAX_RECOVERY} attempts. Stopping.[/]",
                        f"[red]✗ Gagal pulih setelah {MAX_RECOVERY}x percobaan. Script dihentikan.[/]"))
        sys.exit(1)
    ui.on_reconnect()
    if ui.session_id:
        console.print(T(
            f"[yellow]🔄 Reconnecting ({ui.failures}/{MAX_RECOVERY})… the conversation continues, "
            "context is kept.[/]\n[dim]The last task was interrupted. Type 'continue' to carry on, "
            "or give other instructions.[/]",
            f"[yellow]🔄 Menyambung ulang ({ui.failures}/{MAX_RECOVERY})… percakapan dilanjutkan, "
            "konteks tetap ada.[/]\n[dim]Tugas terakhir terhenti. Ketik 'lanjutkan' untuk meneruskan, "
            "atau beri instruksi lain.[/]"
        ))
    else:
        console.print(T(f"[yellow]🔄 Reconnecting ({ui.failures}/{MAX_RECOVERY})… "
                        "(a new conversation; the old session wasn't saved yet)[/]",
                        f"[yellow]🔄 Menyambung ulang ({ui.failures}/{MAX_RECOVERY})… "
                        "(percakapan baru, sesi lama belum sempat tersimpan)[/]"))
    return False, ui.session_id


STDIN_MAX = 1_000_000  # batas isi pipe yang ikut dikirim ke Claude di mode -p (karakter)


def read_piped_stdin() -> str:
    """Isi stdin kalau berupa pipe atau file (`git diff | claude-code-mini -p …`, `… -p "…" < log.txt`).
    Terminal dan /dev/null (NUL) dilewati, jadi -p biasa tidak pernah menunggu ketikan."""
    import stat

    if is_terminal(sys.stdin):
        return ""
    try:
        mode = os.fstat(sys.stdin.fileno()).st_mode
    except (OSError, ValueError, AttributeError):
        return ""
    if not (stat.S_ISFIFO(mode) or stat.S_ISREG(mode)):
        return ""
    try:
        data = sys.stdin.buffer.read(STDIN_MAX * 4 + 1)
    except (OSError, ValueError):
        return ""
    return data.decode("utf-8", "replace").replace("\r\n", "\n")


def print_json_result(out: Any, ui: Any, code: int, error: str | None, started: float) -> None:
    """--output-format json: satu objek JSON di stdout (semua tampilan lain ke stderr)."""
    res = getattr(ui, "last_result", None) if ui is not None else None
    usage = getattr(res, "usage", None) or {}
    data = {
        "type": "result",
        "is_error": code != 0,
        "exit_code": code,
        "result": (getattr(res, "result", None) or "") if res is not None else "",
        "session_id": (getattr(ui, "session_id", None) or "") if ui is not None else "",
        "model": getattr(getattr(ui, "args", None), "model", "") if ui is not None else "",
        "num_turns": getattr(res, "num_turns", 0) if res is not None else 0,
        "duration_ms": int((time.monotonic() - started) * 1000),
        "cost_usd": round(getattr(ui, "cost_total", 0.0), 6) if ui is not None else 0.0,
        "usage": {k: usage.get(k, 0) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                               "cache_creation_input_tokens")} if isinstance(usage, dict) else {},
        "error": error,
    }
    out.write(json.dumps(data, ensure_ascii=False) + "\n")
    out.flush()


def json_error_reason(ui: Any, code: int) -> str:
    """Alasan singkat untuk "error" di output JSON (detailnya tetap di stderr)."""
    if ui is None:
        return T("claude-code-mini stopped before Claude started working (e.g. API key not set); see stderr",
                 "claude-code-mini berhenti sebelum Claude mulai bekerja (mis. API key belum di-set); lihat stderr")
    if code == 3:
        return T("goal not finished, rejected, or cancelled", "goal belum selesai, ditolak, atau dibatalkan")
    if code == 130:
        return T("stopped with Ctrl+C", "dihentikan dengan Ctrl+C")
    if getattr(ui, "perm_unanswerable", False):
        return T("a permission prompt couldn't be asked without a terminal; set up permission rules or use --yolo "
                 "in a sandbox",
                 "ada izin yang tidak bisa ditanyakan tanpa terminal; siapkan aturan izin atau pakai --yolo di sandbox")
    if getattr(ui, "bg_timed_out", False):
        return T("background tasks didn't finish before the time limit (CCMINI_BG_TIMEOUT)",
                 "tugas background belum selesai saat batas waktu (CCMINI_BG_TIMEOUT) habis")
    res = getattr(ui, "last_result", None)
    if res is not None and getattr(res, "subtype", "success") != "success":
        return T(f"turn stopped: {res.subtype}", f"giliran berhenti: {res.subtype}")
    return T("turn failed; see stderr", "giliran gagal; lihat stderr")


def arg_budget(value: str) -> float:
    """--budget: a finite amount above 0. `--budget 0` used to mean "no limit" without saying so, and a negative or
    non-numeric amount only failed later as a misleading "the Claude Code engine failed to start"."""
    try:
        amount = float(value)
    except ValueError:
        amount = 0.0
    if not 0 < amount < float("inf"):  # also rejects nan
        raise argparse.ArgumentTypeError(T(f"{value!r} isn't an amount above 0 (e.g. --budget 5; leave --budget out for no limit)",
                                           f"{value!r} bukan angka di atas 0 (mis. --budget 5; tanpa --budget = tanpa batas)"))
    return amount


def arg_whole(low: int, high: int) -> Any:
    """A whole number from low to high (--port, --buffer-mb): out-of-range values are refused when the command line is
    read, with the allowed range, instead of surfacing later as a traceback or an engine error."""
    def parse(value: str) -> int:
        try:
            n = int(value)
        except ValueError:
            n = low - 1
        if not low <= n <= high:
            raise argparse.ArgumentTypeError(T(f"{value!r} isn't a whole number from {low} to {high}",
                                               f"{value!r} bukan bilangan bulat dari {low} sampai {high}"))
        return n
    return parse


def main() -> None:
    started = time.monotonic()
    if "--setup" in sys.argv[1:]:  # biasanya sudah ditangani bootstrap(); ini cadangan kalau main() dipanggil langsung
        setup()
        return
    p = argparse.ArgumentParser(prog="claude-code-mini",
                                description=T("claude-code-mini: a mini Claude Code that runs on an API key "
                                              "(Claude Agent SDK)",
                                              "claude-code-mini: Claude Code versi mini via API key (Claude Agent SDK)"))
    p.add_argument("repo", nargs="?", default=".", help=T("repo folder to work in (default: current folder)",
                                                          "folder repo yang dikerjakan (default: folder sekarang)"))
    p.add_argument("--model", default=DEFAULT_MODEL,
                   help=T(f"Claude model or alias {'/'.join(MODEL_ALIASES)} (default: {DEFAULT_MODEL})",
                          f"model Claude atau alias {'/'.join(MODEL_ALIASES)} (default: {DEFAULT_MODEL})"))
    p.add_argument("--mode", default="acceptEdits", choices=MODES,
                   help=T("initial permission mode (default: acceptEdits)", "mode izin awal (default: acceptEdits)"))
    p.add_argument("--effort", choices=EFFORTS, help=T("how hard Claude thinks (default: model default)",
                                                       "seberapa keras Claude berpikir (default: bawaan model)"))
    p.add_argument("--budget", type=arg_budget, help=T("maximum cost in USD, e.g. 5", "batas biaya maksimal dalam USD, mis. 5"))
    p.add_argument("--on-limit", choices=sorted(LIMIT_ALIASES),
                   metavar=T("{auto,manual,ask}", "{otomatis,manual,tanya}"),
                   help=T("on API limit: continue automatically on reset, manual, or ask first (default: your last "
                          "choice from /limit, or ask)",
                          "kalau kena limit API: lanjut otomatis saat reset, manual, atau tanya dulu (bawaan: pilihan "
                          "terakhir dari /limit, atau tanya)"))
    p.add_argument("--lang", choices=sorted(LANG_ALIASES), metavar="{en,id}",
                   help="interface language for this run: en (English, default) or id (Indonesian); "
                        "/language remembers a choice")
    p.add_argument("--yolo", action="store_true", help=T("run every tool without asking for permission - be careful!",
                                                         "semua tool jalan tanpa tanya izin - hati-hati!"))
    p.add_argument("-c", "--continue", dest="cont", action="store_true",
                   help=T("continue the last conversation", "lanjutkan percakapan terakhir"))
    p.add_argument("-r", "--resume", nargs="?", const="", metavar="SESSION_ID",
                   help=T("resume an earlier conversation (no ID = pick from a list)",
                          "lanjutkan percakapan lama (tanpa ID = pilih dari daftar)"))
    p.add_argument("-p", "--print", metavar="PROMPT",
                   help=T("run one prompt and exit (exit code: 0 success, 1 error, 3 goal not finished)",
                          "jalankan satu prompt lalu keluar (exit code: 0 sukses, 1 error, 3 goal belum selesai)"))
    p.add_argument("--output-format", choices=["text", "json"], default="text",
                   help=T("-p mode: text (default) or json (one JSON object on stdout: answer, cost, session id, exit "
                          "code; everything else to stderr)",
                          "mode -p: text (bawaan) atau json (satu objek JSON di stdout: jawaban, biaya, session id, exit "
                          "code; tampilan lain ke stderr)"))
    p.add_argument("--buffer-mb", type=arg_whole(1, 4096), default=DEFAULT_BUFFER_MB,
                   help=T(f"max tool output size in MB (default: {DEFAULT_BUFFER_MB})",
                          f"batas ukuran output tool dalam MB (default: {DEFAULT_BUFFER_MB})"))
    p.add_argument("--setup", action="store_true",
                   help=T("install/update the libraries & the `claude-code-mini` command",
                          "pasang/update library & perintah `claude-code-mini`"))
    p.add_argument("--update", action="store_true",
                   help=T("update to the latest version from GitHub (script + libraries)",
                          "update ke versi terbaru dari GitHub (script + library)"))
    p.add_argument("--set-key", action="store_true",
                   help=T("save / replace the API key (rotate); the key is checked with Anthropic first and never "
                          "shown on screen",
                          "simpan / ganti API key (rotate); key dicek dulu ke Anthropic dan tidak tampil di layar"))
    p.add_argument("--doctor", action="store_true",
                   help=T("check the install: versions, libraries, command, PATH, API key, connection",
                          "periksa instalasi: versi, library, perintah, PATH, API key, koneksi"))
    p.add_argument("--bundle", action="store_true",
                   help=T("with --doctor: save the results + logs to a zip file for a bug report (API key redacted)",
                          "dengan --doctor: simpan hasilnya + log ke file zip untuk laporan bug (API key disensor)"))
    p.add_argument("--user-settings", action="store_true",
                   help=T("also load user settings from ~/.claude (skills, agents, commands, hooks, MCP, user "
                          "CLAUDE.md); default: project settings only. Same as CCMINI_USER_SETTINGS=1",
                          "muat juga setelan user dari ~/.claude (skill, agent, perintah, hook, MCP, CLAUDE.md user); "
                          "bawaan: hanya setelan proyek. Sama dengan CCMINI_USER_SETTINGS=1"))
    p.add_argument("--version", action="store_true",
                   help=T("show the versions of claude-code-mini, the SDK, and Claude Code",
                          "tampilkan versi claude-code-mini, SDK, dan Claude Code"))
    p.add_argument("--app", action="store_true",
                   help=T("started from the app icon: pick a folder in a window if none is given, keep the window "
                          "open on errors",
                          "dijalankan dari ikon aplikasi: pilih folder lewat jendela kalau belum diberikan, jendela "
                          "tetap terbuka kalau error"))
    p.add_argument("--remove-app", action="store_true",
                   help=T("remove the app icon made by --setup (the command stays)",
                          "hapus ikon aplikasi buatan --setup (perintahnya tetap ada)"))
    p.add_argument("--gui", action="store_true",
                   help=T("open the GUI in the browser (local server on 127.0.0.1, no extra libraries)",
                          "buka tampilan GUI di browser (server lokal di 127.0.0.1, tanpa library tambahan)"))
    p.add_argument("--port", type=arg_whole(0, 65535), default=GUI_PORT,
                   help=T(f"GUI port (default: {GUI_PORT}; if taken, another port is picked)",
                          f"port GUI (default: {GUI_PORT}; kalau terpakai, dipilih port lain)"))
    p.add_argument("--no-browser", action="store_true",
                   help=T("GUI: don't open the browser automatically (e.g. on a server; open the URL over an SSH tunnel)",
                          "GUI: jangan buka browser otomatis (mis. di server; buka URL-nya lewat SSH tunnel)"))
    p.add_argument("--host", metavar=T("ADDRESS", "ALAMAT"),
                   help=T("GUI: allow access from a phone / other computer: tailscale (recommended, encrypted), a "
                          "specific IP, or 0.0.0.0 (all networks). Default: this computer only (127.0.0.1)",
                          "GUI: buka akses dari HP / komputer lain: tailscale (disarankan, terenkripsi), IP tertentu, atau "
                          "0.0.0.0 (semua jaringan). Bawaan: hanya komputer ini (127.0.0.1)"))
    p.add_argument("--allow-host", action="append", metavar=T("NAME", "NAMA"),
                   help=T("GUI with --host: an extra host name to accept, e.g. a Tailscale MagicDNS name",
                          "GUI dengan --host: nama host tambahan yang diterima, mis. nama MagicDNS Tailscale"))
    p.add_argument("-w", "--worktree", nargs="?", const="", metavar=T("NAME", "NAMA"),
                   help=T("work in a separate git worktree (branch ccm/NAME, the main working folder is untouched); "
                          "an existing name = continue that worktree",
                          "kerjakan di git worktree terpisah (branch ccm/NAMA, folder kerja utama tidak tersentuh); "
                          "nama yang sudah ada = lanjutkan worktree itu"))
    args = p.parse_args()
    setup_logging()
    with contextlib.suppress(Exception):
        flags = sorted(a.split("=")[0] for a in sys.argv[1:] if a.startswith("-"))  # nama opsi saja, tanpa isi prompt
        LOG.info("start %s · Python %s · %s · opsi: %s", blob_sha(Path(__file__).read_bytes())[:7],
                 sys.version.split()[0], sys.platform, " ".join(flags) or "-")
    if args.update:  # biasanya sudah ditangani bootstrap()
        update_self()
    if args.remove_app:  # biasanya sudah ditangani bootstrap()
        remove_desktop_app()
    if args.app:
        prepare_app_launch(args)
    if args.output_format == "json" and args.print is None:
        p.error(T("--output-format json only works with -p", "--output-format json hanya untuk -p"))
    args.stdin_text = ""
    if args.print is not None:
        piped = read_piped_stdin()
        if args.print.strip() in ("", "-"):  # `… | claude-code-mini -p -`: seluruh prompt dari pipe
            args.print, piped = piped.strip(), ""
        args.stdin_text = piped if piped.strip() else ""
    if args.print is not None and not args.print.strip():
        p.error(T("-p needs a prompt, e.g. -p \"run the tests\" (or -p - to read the prompt from a pipe)",
                  "-p butuh isi prompt, mis. -p \"jalankan test\" (atau -p - untuk membaca prompt dari pipe)"))
    json_out = None
    if args.output_format == "json":  # stdout hanya untuk JSON; tampilan biasa (rich, peringatan) ke stderr
        json_out, sys.stdout = sys.stdout, sys.stderr
    ui_ref: list[Any] = []
    code, error = 0, None
    try:
        _run(args, p, ui_ref)
    except SystemExit as e:
        if e.code not in (None, 0):
            LOG.info("keluar dengan kode %s", e.code if isinstance(e.code, int) else 1)
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        error = e.code if isinstance(e.code, str) else None
        raise
    except BaseException as e:
        code, error = 1, f"{type(e).__name__}: {e}"
        if not isinstance(e, KeyboardInterrupt):
            LOG.exception("berhenti karena error tak terduga")
        raise
    finally:
        _APP_EXIT[:] = [130 if isinstance(sys.exc_info()[1], KeyboardInterrupt) else code]
        if json_out is not None:
            ui = ui_ref[0] if ui_ref else None
            if ui is not None and not code:
                code = ui.exit_code or 0
            if error is None and code:
                error = json_error_reason(ui, code)
            print_json_result(json_out, ui, code, error, started)


def _run(args: argparse.Namespace, p: argparse.ArgumentParser, ui_ref: list[Any]) -> None:
    if args.gui and args.print:
        p.error(T("--gui can't be combined with -p", "--gui tidak bisa digabung dengan -p"))
    if (args.host or args.allow_host) and not args.gui:
        p.error(T("--host and --allow-host only work with --gui", "--host dan --allow-host hanya untuk --gui"))
    if args.yolo:
        args.mode = "bypassPermissions"
    args.model_alias = args.model.lower() if args.model.lower() in MODEL_ALIASES else None
    args.model = MODEL_ALIASES.get(args.model.lower(), args.model)

    repo = Path(args.repo).expanduser().resolve()
    if not repo.is_dir():
        sys.exit(T(f"Folder not found: {repo}", f"Folder tidak ditemukan: {repo}"))
    args.worktree_info = None
    if args.worktree is not None:
        if not shutil.which("git"):
            sys.exit(T("--worktree needs git.", "--worktree butuh git."))
        repo, info = setup_worktree(repo, args.worktree)
        args.worktree_info = info
        console.print(T(f"[green]🌿 {'New w' if info['created'] else 'W'}orktree {rich_escape(info['name'])}[/] · branch "
                        f"[cyan]{rich_escape(info['branch'])}[/] [dim](from {rich_escape(info['base'])})[/]\n"
                        f"[dim]   📂 {rich_escape(str(repo))}[/]",
                        f"[green]🌿 Worktree {'baru ' if info['created'] else ''}{rich_escape(info['name'])}[/] · branch "
                        f"[cyan]{rich_escape(info['branch'])}[/] [dim](dari {rich_escape(info['base'])})[/]\n"
                        f"[dim]   📂 {rich_escape(str(repo))}[/]"))
        if info["created"]:
            run_worktree_setup(repo)

    key_note = resolve_api_key()
    if not os.environ.get("ANTHROPIC_API_KEY") and args.app and is_terminal(sys.stdin):
        # dibuka dari ikon: belum ada key -> langsung tanya di jendela ini (seperti --set-key), lalu lanjut
        subprocess.call([sys.executable, os.path.abspath(__file__), "--set-key"], env={**os.environ, "CCMINI_LANG": LANG})
        key_note = resolve_api_key()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print(T(
            "[red]ANTHROPIC_API_KEY is not set.[/] This script deliberately runs on an API key only "
            "so it never uses your subscription quota.",
            "[red]ANTHROPIC_API_KEY belum di-set.[/] Script ini sengaja hanya jalan pakai API key "
            "supaya tidak memakai kuota subscription."
        ))
        console.print(T("Save it once (the key isn't shown on screen):", "Simpan sekali (key tidak tampil di layar):"))
        console.print(f"  [bold]{rich_escape(key_hint())}[/]", soft_wrap=True)
        sys.exit(1)
    if key_note:
        Console(stderr=True).print(f"[dim]{rich_escape(key_note)}[/]")

    if not args.print and not args.gui:
        console.print(
            Panel.fit(
                f"[bold]⚛ claude-code-mini[/] [dim](Claude Code via API key)[/]\n"
                f"📂 {repo}\n"
                f"🤖 {args.model} · mode: {args.mode}"
                + (f" · effort: {args.effort}" if args.effort else "")
                + (f" · budget: ${args.budget}" if args.budget else "")
                + T("\n[dim]? help · ! shell · @ file · # memory · Esc stops Claude[/]",
                    "\n[dim]? bantuan · ! shell · @ file · # memori · Esc menghentikan Claude[/]"),
                border_style="cyan",
            )
        )
    if args.mode == "bypassPermissions":
        console.print(T("[bold red]⚠ YOLO mode: Claude can run any command without asking.[/]",
                        "[bold red]⚠ Mode YOLO: Claude bisa menjalankan command apa pun tanpa bertanya.[/]"))
        if hasattr(os, "geteuid") and os.geteuid() == 0 and not os.environ.get("IS_SANDBOX"):
            console.print(T(
                "[yellow]Note: Claude Code refuses YOLO mode when run as root/sudo.[/]\n"
                "[dim]Run as a regular user, or if this really is a throwaway container/VM: "
                "IS_SANDBOX=1 claude-code-mini … --yolo[/]",
                "[yellow]Catatan: Claude Code menolak mode YOLO kalau dijalankan sebagai root/sudo.[/]\n"
                "[dim]Jalankan sebagai user biasa, atau kalau ini memang container/VM sekali pakai: "
                "IS_SANDBOX=1 claude-code-mini … --yolo[/]"
            ))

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
            sys.exit(T(f"✗ Conversation {rid} isn't in this folder ({repo}).\n"
                       f"  Pick from the list with: {self_command()} {quote_arg(str(repo))} --resume",
                       f"✗ Percakapan {rid} tidak ada di folder ini ({repo}).\n"
                       f"  Pilih dari daftarnya dengan: {self_command()} {quote_arg(str(repo))} --resume"))
        resume_id = rid or pick_session(repo)
        if not resume_id:
            sys.exit(0)

    ui: UI | None = None
    try:
        if args.gui:
            ui = run_gui(repo, args, resume_id, continue_last)
        else:
            ui = UI(repo, args)
            ui_ref.append(ui)
            if resume_id:
                show_history(resume_id, repo)
            while True:
                action = asyncio.run(session(ui, resume_id, continue_last))
                continue_last = False
                done, resume_id = after_session(ui, action, repo)
                if done:
                    break
    except WrongAuthSource as e:
        console.print(T(
            f"\n[bold red]✗ Stopped: Claude is using auth '{e}', not ANTHROPIC_API_KEY.[/]\n"
            "To avoid eating into your subscription quota / being billed wrongly, check your environment variables.",
            f"\n[bold red]✗ Dihentikan: Claude memakai auth '{e}', bukan ANTHROPIC_API_KEY.[/]\n"
            "Biar tidak memotong kuota subscription / salah tagihan, cek lagi environment variable-nya."
        ))
        sys.exit(1)
    except CLINotFoundError:
        console.print(T("[red]Claude Code binary not found.[/] Try reinstalling: ",
                        "[red]Binary Claude Code tidak ditemukan.[/] Coba pasang ulang: ")
                      + f"{self_command()} --setup")
        sys.exit(1)
    except StartFailed as e:
        console.print(T(
            f"[red]✗ The Claude Code engine failed to start:[/] {clip(str(e), 300)}\n"
            "[dim]Check: internet/proxy connection to api.anthropic.com, a valid ANTHROPIC_API_KEY, "
            f"then update with: {self_command()} --setup\n"
            "Error details from the Claude engine (if any) are shown above this message.[/]",
            f"[red]✗ Mesin Claude Code gagal start:[/] {clip(str(e), 300)}\n"
            "[dim]Cek: koneksi internet/proxy ke api.anthropic.com, ANTHROPIC_API_KEY valid, "
            f"lalu update dengan: {self_command()} --setup\n"
            "Detail error dari mesin Claude (kalau ada) tampil di atas pesan ini.[/]"
        ))
        sys.exit(1)
    except ClaudeSDKError as e:
        console.print(T(f"[red]SDK error: {e}[/]", f"[red]Error SDK: {e}[/]"))
        sys.exit(1)
    except KeyboardInterrupt:
        if args.print:  # dihentikan sebelum giliran selesai (mis. saat menyambung): bukan sukses
            sys.exit(130)

    if ui is None:
        return
    LOG.info("selesai · biaya $%.4f%s", ui.cost_total, f" · kode keluar {ui.exit_code}" if ui.exit_code else "")
    report = os.environ.get("CCMINI_SESSION_FILE")  # /paralel: proses induk perlu tahu session id run ini
    if report and ui.session_id:
        with contextlib.suppress(OSError):
            Path(report).write_text(ui.session_id, encoding="utf-8")
    gui = " --gui" if args.gui else ""
    if ui.session_id and not args.print:
        console.print(T(f"[dim]Total cost: ${ui.cost_total:.4f} · Continue later with:[/]",
                        f"[dim]Total biaya: ${ui.cost_total:.4f} · Lanjutkan nanti dengan:[/]")
                      + (T("  [dim](the active goal is restored too)[/]", "  [dim](goal aktif ikut dipulihkan)[/]")
                         if ui.goal else ""))
        console.print(f"  {self_command()} {quote_arg(str(repo))}{gui} --resume {ui.session_id}", soft_wrap=True)
    elif not args.print:
        console.print(T("[dim]Bye 👋[/]", "[dim]Sampai jumpa 👋[/]"))
    wt = args.worktree_info
    if wt and not args.print:
        console.print(T(f"[dim]🌿 The work is on branch {rich_escape(wt['branch'])} (worktree {rich_escape(wt['name'])}) · "
                        f"continue: {self_command()} {quote_arg(wt['top'])} --worktree {wt['name']} · merge: /pr "
                        f"or git merge {rich_escape(wt['branch'])}[/]",
                        f"[dim]🌿 Pekerjaan ada di branch {rich_escape(wt['branch'])} (worktree {rich_escape(wt['name'])}) · "
                        f"lanjutkan: {self_command()} {quote_arg(wt['top'])} --worktree {wt['name']} · gabungkan: /pr "
                        f"atau git merge {rich_escape(wt['branch'])}[/]"), soft_wrap=True)
    if ui.exit_code:
        sys.exit(ui.exit_code)


if __name__ == "__main__":
    main()
