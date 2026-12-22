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
    claude-code-mini --rollback                  # kembali ke versi sebelum update terakhir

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
from typing import Any, NamedTuple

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
# Below 0.3: a new series of the SDK may change what this app builds on; it is allowed in once it has been tested.
REQUIREMENTS = ["claude-agent-sdk>=0.2.178,<0.3", "rich>=13,<16", "prompt_toolkit>=3.0.40,<4"]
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


SETTINGS_NOTES: list[str] = []  # damaged settings files that were set aside in this run (session() tells the user)


def read_settings(path: Path) -> tuple[dict[str, Any], str]:
    """A settings file (prefs.json, config.json) and what is wrong with it: "" (nothing, or no file yet), "damaged"
    (not valid JSON) or "unreadable" (no permission, a disk error)."""
    for attempt in range(3):
        try:
            raw = path.read_bytes()
            break
        except FileNotFoundError:
            return {}, ""
        except OSError:  # Windows: another claude-code-mini is replacing the file right now
            if attempt == 2:
                return {}, "unreadable"
            time.sleep(0.02)
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except ValueError:
        data = None
    if isinstance(data, dict):
        return data, ""
    return {}, "damaged" if raw.strip() else ""


def set_aside(path: Path) -> Path | None:
    """Keep a damaged settings file under another name, so that starting over doesn't destroy what was in it."""
    path = path.resolve()
    kept = path.with_name(f"{path.stem}.damaged-{time.strftime('%Y%m%d-%H%M%S')}{path.suffix}")
    try:
        os.replace(path, kept)
    except OSError:
        return None
    SETTINGS_NOTES.append(T(f"{tilde(path)} was damaged, so your saved settings couldn't be read. The old file is kept as "
                            f"{kept.name}; fix it and rename it back, or set things again.",
                            f"{tilde(path)} rusak, jadi setelan tersimpanmu tidak bisa dibaca. File lamanya disimpan sebagai "
                            f"{kept.name}; perbaiki lalu ganti namanya kembali, atau atur ulang setelannya."))
    return kept


_SETTINGS_LOCK = threading.Lock()


def write_settings(path: Path, changes: dict[str, Any]) -> None:
    """Change some keys of a settings file. The new file replaces the old one in one step, so a crash or a full disk
    never leaves half a file; a file that can't be read is never overwritten."""
    with _SETTINGS_LOCK:
        _write_settings(path, changes)


def _write_settings(path: Path, changes: dict[str, Any]) -> None:
    data, problem = read_settings(path)
    if problem == "unreadable" or (problem == "damaged" and set_aside(path) is None):
        raise OSError(T(f"can't read {path}", f"{path} tidak bisa dibaca"))
    path = path.resolve()  # a link (dotfiles) stays a link
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.new")
    try:
        # for this user only: prefs.json can hold a notification address with a token in it
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write(json.dumps({**data, **changes}, indent=2) + "\n")
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:  # Windows: another process has the file open for a moment
                if attempt == 4:
                    raise
                time.sleep(0.05)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def read_config() -> dict[str, Any]:
    return read_settings(CONFIG_FILE)[0]


def write_config(**changes: Any) -> None:
    write_settings(CONFIG_FILE, changes)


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
        return KEY_FILE.read_text(encoding="utf-8-sig").strip()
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
            print(T("→ The old virtualenv is unusable (Python too old / broken), recreating it …",
                    "→ Virtualenv lama tidak bisa dipakai (Python terlalu lama / rusak), dibuat ulang …"), flush=True)
            shutil.rmtree(VENV_DIR, ignore_errors=True)
    if not VENV_PY.exists():
        print(T(f"→ Creating a virtualenv at {VENV_DIR} …", f"→ Membuat virtualenv di {VENV_DIR} …"), flush=True)
        try:
            r = subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], capture_output=True, text=True)
        except KeyboardInterrupt:  # venv setengah jadi (tanpa pip) jangan ditinggal
            shutil.rmtree(VENV_DIR, ignore_errors=True)
            raise
        if r.returncode != 0 or not VENV_PY.exists():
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
    if WINDOWS:  # an earlier update with a window open: pip couldn't delete the engine that was running (about 300 MB)
        for left in (VENV_DIR / "Lib" / "site-packages").glob("~*"):
            shutil.rmtree(left, ignore_errors=True)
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
                       # Python has the .exe (a zip with a script in it) on sys.path, and importlib.metadata keeps every zip
                       # there open: then --update can't replace the file for as long as the app runs (WinError 32).
                       "    sys.path[:] = [p for p in sys.path if not p.lower().endswith('.exe')]\n"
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


def launcher_parts(exe: Path) -> tuple[bytes, dict[str, bytes]]:
    """What a launcher .exe made by pip consists of: the program with the path of the Python it starts, and the small
    script in the zip after it. Two that do the same thing are never equal byte for byte: the zip has the time in it."""
    import io
    import zipfile

    data = exe.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return data[:min(i.header_offset for i in z.infolist())], {i.filename: z.read(i) for i in z.infolist()}


def install_windows_launcher(new: Path, dst: Path) -> None:
    """Put the claude-code-mini.exe that pip made in ~/.local/bin, unless the one there already does the same. Up to 1.6.0
    the app keeps that file open while it runs, so replacing it fails as long as a window is open; and it rarely changes."""
    import zipfile

    with contextlib.suppress(OSError, ValueError, zipfile.BadZipFile):
        if launcher_parts(new) == launcher_parts(dst):
            return
    replace_file(new, dst)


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
    src, dst = Path(__file__).resolve(), DATA_DIR / "claude-code-mini.py"
    # Folder data bisa dicapai lewat symlink/junction ($HOME dipindah, /tmp di macOS): bandingkan file-nya, bukan teksnya.
    same = dst.exists() and os.path.samefile(src, dst)
    stage_previous(replaced=same)
    if not install_deps():
        rollback_hint()
        sys.exit(1)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not same:
        tmp = dst.with_name(".claude-code-mini.py.copy")
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)  # salinan yang terputus di tengah tidak meninggalkan script terpotong
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if WINDOWS:
            install_windows_launcher(build_windows_launcher(dst), LAUNCHER)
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
        if WINDOWS and isinstance(e, PermissionError):
            print(T("  Close every claude-code-mini window that is still open, then try again.",
                    "  Tutup dulu semua jendela claude-code-mini yang masih terbuka, lalu ulangi."))
        print(T(f"  You can still run it with: {quote_arg(str(VENV_PY))} {quote_arg(str(dst))} <repo-folder>",
                f"  Tetap bisa dijalankan dengan: {quote_arg(str(VENV_PY))} {quote_arg(str(dst))} <folder-repo>"))
        sys.exit(1)
    _say("✓", T(f"Libraries installed ({VENV_DIR})", f"Library terpasang ({VENV_DIR})"), "green")
    _say("✓", T(f"Created the claude-code-mini command ({LAUNCHER} → {dst})",
                f"Perintah claude-code-mini dibuat ({LAUNCHER} → {dst})"), "green")
    kept = commit_previous()
    if kept:
        _say("✓", T(f"The version you had is kept ({kept}). Go back to it with: claude-code-mini --rollback",
                    f"Versi yang tadi terpasang disimpan ({kept}). Kembali ke sana dengan: claude-code-mini --rollback"), "green")
        print(T("  Windows that are still open keep using the old version: close and reopen them.",
                "  Jendela yang masih terbuka tetap memakai versi lama: tutup lalu buka lagi."))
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
VERSION = "1.6.2"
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
                    text = redact(prefs.read_text(encoding="utf-8", errors="replace"))
                    # the notification address holds an ntfy topic or a bot token: never in a bug report
                    text = re.sub(r'("notify_url"\s*:\s*)"[^"]*"', r'\1"(redacted)"', text)
                    z.writestr("prefs.json", text)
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
        stage_previous()
        replace_app(data)
        _say("✓", T("claude-code-mini updated to the latest version.",
                    "claude-code-mini diperbarui ke versi terbaru."), "green")
    with contextlib.suppress(OSError):
        UPDATE_FILE.write_text(json.dumps({"checked": time.time(), "remote": new_sha}), encoding="utf-8")
    sys.exit(subprocess.call([sys.executable, str(dst), "--setup"], env={**os.environ, "CCMINI_LANG": LANG}))


# ---------------------------------------------------------------- the version before the last update (--rollback)
# previous/       the app file and library versions from before the last update that changed something
# previous-next/  the same, taken when an update starts; becomes previous/ when that update is done. When an update fails
#                 halfway it stays, so --rollback goes back to what worked, not to something half new.
# rolled-back/    the version that --rollback installed. 1.5.0 and older don't keep what their --update replaces, so the
#                 --setup of the newer version takes it from here.
PREVIOUS_DIR = DATA_DIR / "previous"
PREVIOUS_NEXT = DATA_DIR / "previous-next"
ROLLED_BACK = DATA_DIR / "rolled-back"
REPLACED_FILE = DATA_DIR / ".claude-code-mini.py.old"  # left by the installers, which replace the app before --setup runs
LIBRARIES = {"sdk": "claude-agent-sdk", "rich": "rich", "prompt_toolkit": "prompt_toolkit"}


def app_version(data: bytes) -> str:
    m = re.search(rb'^VERSION = "([\w.-]{1,40})"', data, re.M)
    return m.group(1).decode() if m else "?"


def describe_version(info: dict[str, str]) -> str:
    return f"{info.get('version') or '?'}, claude-agent-sdk {info.get('sdk') or '?'}"


def installed_state() -> tuple[bytes, dict[str, str]]:
    """The installed app file and its library versions; (b"", {}) when nothing is installed yet."""
    app = DATA_DIR / "claude-code-mini.py"
    try:
        data = app.read_bytes()
    except OSError:
        return b"", {}
    facts = install_facts()
    return data, {"version": app_version(data), "sha": blob_sha(data), **{k: facts.get(k, "") for k in LIBRARIES}}


def write_state(folder: Path, data: bytes, info: dict[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "claude-code-mini.py").write_bytes(data)
    (folder / "versions.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")  # last: a state is complete with it


def read_state(folder: Path) -> tuple[bytes, dict[str, str]]:
    try:
        info = json.loads((folder / "versions.json").read_text(encoding="utf-8"))
        data = (folder / "claude-code-mini.py").read_bytes()
    except (OSError, ValueError):
        return b"", {}
    return (data, {str(k): str(v) for k, v in info.items()}) if isinstance(info, dict) and info.get("sha") == blob_sha(data) else (b"", {})


def stage_previous(replaced: bool = False) -> None:
    """Before an update or --setup changes anything. One that was left by a failed update stays: it is the last state
    that worked. replaced: the installed app file may be the new one already (--setup as the last step of --update)."""
    with contextlib.suppress(OSError):
        if not read_state(PREVIOUS_NEXT)[0]:
            data, info = installed_state()
            if REPLACED_FILE.is_file():
                data = REPLACED_FILE.read_bytes()
                info.update(version=app_version(data), sha=blob_sha(data))
            elif replaced:
                old, old_info = read_state(ROLLED_BACK)
                if old and old_info["sha"] != info.get("sha"):
                    data, info = old, old_info
            if data and info.get("sdk"):
                write_state(PREVIOUS_NEXT, data, info)
        REPLACED_FILE.unlink(missing_ok=True)


def commit_previous() -> str:
    """After a successful update: what was there before becomes the version --rollback goes back to. Returns what was
    kept, or "" when nothing changed (then the older one stays)."""
    shutil.rmtree(ROLLED_BACK, ignore_errors=True)
    data, info = read_state(PREVIOUS_NEXT)
    if not data:
        return ""
    try:
        if installed_state()[1] == info:
            info = {}
        else:
            write_state(PREVIOUS_DIR, data, info)
        shutil.rmtree(PREVIOUS_NEXT, ignore_errors=True)
    except OSError:
        return ""
    return describe_version(info) if info else ""


def kept_state(now: dict[str, str]) -> tuple[bytes, dict[str, str]]:
    """What --rollback goes back to: the version from before an update that failed halfway, otherwise the one from before
    the last update. Never what is installed now (`now`): going back to that would change nothing."""
    for folder in (PREVIOUS_NEXT, PREVIOUS_DIR):
        data, info = read_state(folder)
        if data and info != now:
            return data, info
    return b"", {}


def replace_app(data: bytes) -> None:
    """The installed app file, all at once: a full disk or a missing permission leaves the old one as it was."""
    app, tmp = DATA_DIR / "claude-code-mini.py", DATA_DIR / ".claude-code-mini.py.new"
    try:
        tmp.write_bytes(data)
        os.replace(tmp, app)
    except OSError as e:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        _say("✗", T(f"Couldn't write {app}: {e}. claude-code-mini itself wasn't changed; free up space or check the folder's "
                    "permissions, then try again.",
                    f"Tidak bisa menulis {app}: {e}. claude-code-mini sendiri tidak berubah; kosongkan ruang disk atau cek izin "
                    "foldernya, lalu coba lagi."), "red")
        sys.exit(1)


def rollback_hint() -> None:
    if read_state(PREVIOUS_NEXT)[0]:
        print(T("  The version that worked before is kept: claude-code-mini --rollback",
                "  Versi yang tadinya jalan masih disimpan: claude-code-mini --rollback"))


def pip_exact(info: dict[str, str]) -> bool:
    """Exactly these library versions (only the ones that differ from what is installed)."""
    have = install_facts()
    want = [f"{name}=={info[k]}" for k, name in LIBRARIES.items() if info.get(k) and info[k] != have.get(k)]
    if not want:
        return True
    print(T(f"→ Installing {', '.join(want)} …", f"→ Memasang {', '.join(want)} …"), flush=True)
    return subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", *want]).returncode == 0


def rollback(version: str = "") -> None:
    """--rollback: back to the app and library versions from before the last update (run it again to undo that), or to
    one release: --rollback 1.5.0. Only Python's own library, like --setup and --update."""
    import urllib.request

    setup_windows_console()
    now, now_info = installed_state()
    if not now:
        _say("✗", T("claude-code-mini isn't installed yet (--setup), so there is no version to go back to.",
                    "claude-code-mini belum terpasang (--setup), jadi belum ada versi untuk kembali."), "red")
        sys.exit(1)
    if version:
        repo = os.environ.get("CCMINI_REPO") or GITHUB_REPO
        url = f"https://raw.githubusercontent.com/{repo}/v{version}/claude-code-mini.py"
        print(T(f"→ Downloading version {version} …", f"→ Mengunduh versi {version} …"), flush=True)
        try:
            with http_open(urllib.request.Request(url, headers={"User-Agent": "claude-code-mini"}), 60) as r:
                data = r.read()
            if b"def bootstrap" not in data:
                raise ValueError(T("not claude-code-mini.py", "bukan claude-code-mini.py"))
        except Exception as e:
            _say("✗", T(f"Couldn't fetch version {version}: {e}", f"Versi {version} tidak bisa diambil: {e}"), "red")
            print(T(f"  All versions: https://github.com/{repo}/releases", f"  Semua versi: https://github.com/{repo}/releases"))
            sys.exit(1)
        info = {"version": app_version(data), "sha": blob_sha(data)}  # its libraries aren't known: they stay as they are
        if info["sha"] == now_info["sha"]:
            _say("✓", T(f"Version {info['version']} is already installed; nothing was changed.",
                        f"Versi {info['version']} memang sudah terpasang; tidak ada yang diubah."), "green")
            sys.exit(0)
    else:
        data, info = kept_state(now_info)
        if not data:
            _say("!", T(f"No version other than the installed one ({now_info['version']}) is kept, so nothing was changed: an "
                        "earlier version is kept at the next update. To get one release: claude-code-mini --rollback 1.5.0",
                        f"Tidak ada versi lain yang tersimpan selain yang terpasang ({now_info['version']}), jadi tidak ada yang "
                        "diubah: versi lama baru disimpan saat update berikutnya. Untuk mengambil satu rilis: "
                        "claude-code-mini --rollback 1.5.0"), "yellow")
            sys.exit(1)
    if not pip_exact(info):
        _say("✗", T("The libraries couldn't be installed (see above), so nothing was changed in claude-code-mini itself.",
                    "Library-nya tidak bisa dipasang (lihat di atas), jadi claude-code-mini sendiri tidak diubah."), "red")
        sys.exit(1)
    replace_app(data)
    if blob_sha(now) != info["sha"] or any(info.get(k) and info[k] != now_info.get(k) for k in LIBRARIES):
        write_state(PREVIOUS_DIR, now, now_info)  # the way back again
    shutil.rmtree(PREVIOUS_NEXT, ignore_errors=True)
    with contextlib.suppress(OSError):
        write_state(ROLLED_BACK, *installed_state())  # so the next update can be undone, whichever version runs it
    f = install_facts()
    _say("✓", T(f"claude-code-mini is back at version {info['version']} (claude-agent-sdk {f['sdk']}). Close and reopen windows that "
                "are still running.",
                f"claude-code-mini kembali ke versi {info['version']} (claude-agent-sdk {f['sdk']}). Tutup lalu buka lagi jendela "
                "yang masih jalan."), "green")
    print(T("  To the latest version again: claude-code-mini --update", "  Ke versi terbaru lagi: claude-code-mini --update"))
    sys.exit(0)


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
    old = kept_state(installed_state()[1])[1]
    if old:
        row("✓", T("Previous", "Sebelumnya"), T(f"{describe_version(old)} is kept (claude-code-mini --rollback goes back to it)",
                                                f"{describe_version(old)} masih disimpan (kembali ke sana: claude-code-mini --rollback)"))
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
    broken = [p for p in (CONFIG_DIR / "prefs.json", CONFIG_FILE) if read_settings(p)[1]]
    kept = sorted(CONFIG_DIR.glob("*.damaged-*.json"))
    if broken:
        row("!", T("Settings", "Setelan"), T(f"can't read {', '.join(tilde(p) for p in broken)}",
                                             f"{', '.join(tilde(p) for p in broken)} tidak bisa dibaca"),
            T("fix the JSON in it; the next start otherwise keeps it under another name and begins with default settings",
              "perbaiki JSON-nya; kalau tidak, start berikutnya menyimpannya dengan nama lain dan memakai setelan bawaan"))
    elif kept:
        row("!", T("Settings", "Setelan"), T(f"a damaged file was set aside: {tilde(kept[-1])}",
                                             f"ada file rusak yang disisihkan: {tilde(kept[-1])}"),
            T("copy what you still need from it into the current file, then delete it",
              "salin yang masih perlu ke file yang sekarang, lalu hapus"))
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
    if any(a == "--rollback" or a.startswith("--rollback=") for a in sys.argv[1:]):
        rest = " ".join(sys.argv[1:]).partition("--rollback")[2].lstrip(" =").split()
        version = rest[0].removeprefix("v") if rest and not rest[0].startswith("-") else ""  # --rollback --lang en
        if version and not re.fullmatch(r"\d+\.\d+\.\d+", version):
            sys.exit(T(f"✗ --rollback takes a version such as 1.5.0, not {version!r}.",
                       f"✗ --rollback menerima versi seperti 1.5.0, bukan {version!r}."))
        rollback(version)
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

