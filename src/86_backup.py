# ---------- backup and restore: settings, saved prompts and conversations in one file (--backup, --restore, the GUI) ----------
# The file is a zip: manifest.json, settings.json, usage.jsonl and conversations/p<number>/<id>.jsonl (as Claude Code keeps
# them). It never holds the API key or anything else that works as a password. A file that is restored may come from anywhere:
# every name and value is checked, nothing that is here is replaced, and settings that make Claude ask less need a yes.
BACKUP_FORMAT = 1
BACKUP_TMP = DATA_DIR / "backup-tmp"  # the GUI's downloads and uploads; cleaned up after a day at the latest
_SID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
SESSION_NAME = re.compile(rf"{_SID}\.jsonl")
BACKUP_ENTRY = re.compile(rf"conversations/(p\d{{1,5}})/({_SID})\.jsonl")
RESTORE_MAX_FILES, RESTORE_MAX_BYTES, RESTORE_MAX_LINE = 100_000, 8 * 1024 ** 3, 256 * 1024 ** 2
BACKUP_GONE = b"[secret removed from the backup]"
# Formats that are always a key or token, also when they stand in the middle of a conversation: Anthropic, OpenAI, GitHub, GitLab,
# Slack, AWS, npm, Google, a Telegram bot, a private key. Not next to other base64 characters: that is part of a picture.
SECRET_FORMATS = re.compile(
    rb"(?<![A-Za-z0-9+/_-])(?:sk-ant-[A-Za-z0-9_-]{10,}|sk-[A-Za-z0-9_-]{32,}|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,}"
    rb"|glpat-[A-Za-z0-9_-]{20,}|xox[abeoprs]-[A-Za-z0-9-]{10,}|(?:AKIA|ASIA)[0-9A-Z]{16}|npm_[A-Za-z0-9]{36}|AIza[0-9A-Za-z_-]{35}"
    rb"|\d{8,10}:[A-Za-z0-9_-]{35})(?![A-Za-z0-9+/=])|-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----[^\"]*?-----END [A-Z ]{0,30}PRIVATE KEY-----")
# Lines of a conversation file that aren't messages but are kept. The others belong to the old computer: its file checkpoints
# (/rewind would restore, or delete, files from them), permission mode, folder moves.
SYSTEMS = {"win32": "Windows", "darwin": "macOS", "linux": "Linux"}
SESSION_LINES = {"custom-title", "ai-title", "last-prompt", "summary", "tag", "cost-state", "content-replacement", "tools-used"}


class BackupError(Exception):
    """The file can't be made or restored; the text says why."""


def _is_amount(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1e9


SETTING_CHECKS: dict[str, Any] = {
    "model": lambda v: isinstance(v, str) and re.fullmatch(r"[\w.:/\[\]-]{1,100}", v) is not None,
    "mode": lambda v: v in REMEMBERED_MODES, "effort": lambda v: v == "" or v in EFFORTS, "on_limit": lambda v: v in LIMIT_MODES,
    **{k: lambda v: isinstance(v, bool) for k in ("vim", "poke", "autoreview", "speak", "guard", "jev")},
    "budget_day": _is_amount, "budget_month": _is_amount,
    "statusline": lambda v: isinstance(v, str) and 0 < len(v) <= 2000 and v.isprintable(),
}


@localized
def _texts_backup() -> None:
    global SETTING_NAMES
    SETTING_NAMES = {
        "language": T("language", "bahasa"), "model": "model", "mode": T("permission mode", "mode izin"), "effort": "effort",
        "on_limit": T("at an API limit", "saat kena limit API"), "vim": T("vim keys", "tombol vim"), "poke": "/poke", "autoreview": "/autoreview",
        "speak": "/speak", "guard": T("ask before dangerous commands (/guard)", "tanya sebelum command berbahaya (/guard)"),
        "jev": T("a second look by Jev, which sends commands to TypeSafe (/jev)", "pemeriksa kedua Jev, yang mengirim command ke TypeSafe (/jev)"),
        "budget_day": T("daily limit ($)", "batas harian ($)"), "budget_month": T("monthly limit ($)", "batas bulanan ($)"),
        "statusline": T("status line command", "command status line")}


def risky_setting(key: str, value: Any) -> bool:
    """Makes Claude ask less, runs a command by itself, or sends something to another company: never taken from a file
    without a yes for exactly this."""
    return key == "statusline" or (key == "jev" and value is True) or (key == "guard" and value is False) or (key == "mode" and value == "auto")


def projects_dir() -> Path:
    return USER_CLAUDE_DIR / "projects"  # where Claude Code keeps every conversation, one folder per project


def project_folder(path: str) -> Path:
    from claude_agent_sdk import project_key_for_directory

    return projects_dir() / project_key_for_directory(path)


# --- making a backup ---
def session_cwd(file: Path) -> str:
    """The folder a conversation ran in: the first one that its lines name."""
    with contextlib.suppress(OSError), file.open("rb") as f:
        for _, raw in zip(range(400), f, strict=False):
            if b'"cwd"' in raw:
                with contextlib.suppress(ValueError, RecursionError):
                    d = json.loads(raw)
                    if isinstance(d, dict) and isinstance(d.get("cwd"), str) and d["cwd"]:
                        return d["cwd"]
    return ""


def backup_projects() -> list[dict[str, Any]]:
    """Every project with saved conversations: [{path, name, bytes, last, files}], the last used one first."""
    out = []
    try:
        folders = [d for d in projects_dir().iterdir() if d.is_dir()]
    except OSError:
        return []
    for d in folders:
        files, path = [], ""
        with contextlib.suppress(OSError):
            for f in d.iterdir():
                if SESSION_NAME.fullmatch(f.name) and f.is_file() and (st := f.stat()).st_size:
                    files.append((f, st.st_size, st.st_mtime))
        for f, _, _ in sorted(files, key=lambda x: -x[2]):
            cwd = session_cwd(f)
            if cwd and re.sub(r"[^A-Za-z0-9]", "-", cwd)[:200] == d.name[:200]:  # not a folder it only visited (cd)
                path = cwd
                break
            path = path or cwd
        if files and path:
            out.append({"path": path, "name": re.split(r"[\\/]", path.rstrip("\\/"))[-1] or path, "bytes": sum(s for _, s, _ in files),
                        "last": max(m for _, _, m in files), "files": files})
    return sorted(out, key=lambda p: -p["last"])


def known_secrets() -> list[bytes]:
    """The exact values this computer uses: the API key, and the notification address (whoever has it can use it)."""
    values = [saved_key(), saved_key(JEV_KEY_ENV), os.environ.get(JEV_KEY_ENV, "").strip(), os.environ.get("ANTHROPIC_API_KEY", "").strip(), str(load_prefs().get("notify_url") or "").strip()]
    return [json.dumps(v)[1:-1].encode() for v in dict.fromkeys(values) if len(v) >= 12]


def without_secrets(line: bytes, exact: list[bytes]) -> tuple[bytes, int]:
    """One line of a conversation without keys and tokens, and how many there were."""
    def clean(raw: bytes) -> tuple[bytes, int]:
        n = 0
        for value in exact:
            n += raw.count(value)
            raw = raw.replace(value, BACKUP_GONE)
        raw, more = SECRET_FORMATS.subn(BACKUP_GONE, raw)
        return raw, n + more

    out, n = clean(line)
    if n and b'"thinking"' in line:  # signed by the API: a changed thinking block would be refused, so it goes as a whole
        with contextlib.suppress(ValueError, RecursionError, AttributeError, TypeError):
            d = json.loads(line)
            blocks = d["message"]["content"]
            kept = [b for b in blocks if b.get("type") != "thinking" or not clean(json.dumps(b, ensure_ascii=False).encode("utf-8", "replace"))[1]]
            if len(kept) < len(blocks):
                d["message"]["content"] = kept or [{"type": "text", "text": BACKUP_GONE.decode()}]
                out = clean(json.dumps(d, separators=(",", ":")).encode() + b"\n")[0]
    return out, n


def left_out() -> list[str]:
    """What a backup never holds, for the user to set up again on the other computer."""
    prefs = load_prefs()
    return [T("your API key: enter it on the other computer with claude-code-mini --set-key",
              "API key-mu: masukkan di komputer lain dengan claude-code-mini --set-key"),
            *([T("the key for Jev: claude-code-mini --set-jev-key", "key untuk Jev: claude-code-mini --set-jev-key")] if saved_key(JEV_KEY_ENV) else []),
            *([T("the phone notification address (/notify): it works like a password", "alamat notifikasi ponsel (/notify): alamat itu seperti kata sandi")]
              if prefs.get("notify_url") else []),
            T("MCP servers (.mcp.json in each project): they often hold tokens", "server MCP (.mcp.json di tiap proyek): sering berisi token"),
            T("your project files, attachments and the file versions for /rewind", "file proyekmu, lampiran, dan versi file untuk /rewind")]


def backup_name() -> str:
    return f"claude-code-mini-backup-{time.strftime('%Y-%m-%d-%H%M')}.zip"


def make_backup(out: Path, folders: set[str] | None = None) -> dict[str, Any]:
    """Write the backup file (only for this user, complete or not at all). folders: only these projects' conversations.
    Returns {path, bytes, projects, conversations, prompts, secrets}."""
    import zipfile

    prefs, exact = load_prefs(), known_secrets()
    settings = {k: prefs[k] for k, ok in SETTING_CHECKS.items() if k in prefs and prefs[k] is not None and ok(prefs[k])}
    secrets_found = 0

    def text(value: Any) -> str:
        nonlocal secrets_found
        raw, n = without_secrets(json.dumps(value, ensure_ascii=False, indent=1).encode("utf-8", "replace"), exact)
        secrets_found += n
        return raw.decode("utf-8")

    prompts = {str(k): str(v) for k, v in prefs["prompts"].items()} if isinstance(prefs.get("prompts"), dict) else {}
    projects = [p for p in backup_projects() if folders is None or p["path"] in folders]
    listed: list[dict[str, Any]] = []
    tmp = out.with_name(f".{out.name}.{os.getpid()}.new")
    try:
        with open(os.open(tmp, os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600), "w+b") as raw, \
                zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
            for i, p in enumerate(projects, 1):
                rows = []
                for file, _, mtime in p["files"]:
                    entry = zipfile.ZipInfo(f"conversations/p{i}/{file.name}", time.localtime(max(mtime, 315619200))[:6])  # a zip starts in 1980
                    entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o600 << 16
                    with file.open("rb") as src, z.open(entry, "w", force_zip64=True) as dst:
                        for line in src:
                            if not line.endswith(b"\n"):  # Claude is writing this line right now
                                try:
                                    json.loads(line)
                                except ValueError:
                                    break
                                line += b"\n"
                            line, n = without_secrets(line, exact)
                            secrets_found += n
                            dst.write(line)
                    rows.append({"id": file.stem, "mtime": int(mtime)})
                listed.append({"id": f"p{i}", "path": p["path"], "sessions": rows})
            with contextlib.suppress(OSError):
                z.writestr("usage.jsonl", COST_LOG.read_text(encoding="utf-8", errors="replace"))
            z.writestr("settings.json", text({"settings": settings, "language": read_config().get("language"), "prompts": prompts,
                                              "pinned": pinned_sessions(), "recent": [p["path"] for p in recent_projects()]}))
            z.writestr("manifest.json", json.dumps({
                "format": BACKUP_FORMAT, "app": VERSION, "created": int(time.time()), "home": str(Path.home()), "system": sys.platform,
                "projects": listed}, indent=1))
            z.writestr("README.txt", T(
                "A backup of claude-code-mini: settings, saved prompts and conversations.\n"
                "Restore it: claude-code-mini --restore FILE, or in the GUI: menu > Back up and restore.\n\n"
                "Keep this file to yourself: conversations hold what you and Claude wrote, and parts of your files.\n"
                "Not in it: ", "Backup claude-code-mini: setelan, prompt simpanan, dan percakapan.\n"
                "Mengembalikannya: claude-code-mini --restore FILE, atau di GUI: menu > Backup dan pulihkan.\n\n"
                "Simpan file ini untuk dirimu sendiri: percakapan memuat tulisanmu, jawaban Claude, dan potongan file-mu.\n"
                "Tidak ada di dalamnya: ") + "; ".join(left_out()) + ".\n")
        try:
            os.link(tmp, out)  # fails when a file with that name appeared in the meantime: never replace one
        except FileExistsError:
            raise BackupError(T(f"{out} already exists.", f"{out} sudah ada.")) from None
        except OSError:  # a disk without links (exFAT)
            if out.exists():
                raise BackupError(T(f"{out} already exists.", f"{out} sudah ada.")) from None
            os.replace(tmp, out)
    except (OSError, zipfile.LargeZipFile) as e:
        raise BackupError(T(f"The backup couldn't be written: {e}", f"Backup tidak bisa ditulis: {e}")) from e
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()
    LOG.info("backup dibuat: %d percakapan dari %d proyek", sum(len(p["files"]) for p in projects), len(projects))
    return {"path": str(out), "bytes": out.stat().st_size, "projects": len(projects), "conversations": sum(len(p["files"]) for p in projects),
            "prompts": len(prompts), "secrets": secrets_found}


# --- reading one ---
def network_path(path: str) -> bool:
    r"""\\server\share: Windows signs in to that server as soon as somebody looks whether the folder is there. A path from a
    file never gets that far; the user can still type one."""
    return re.match(r"[\\/]{2}", path) is not None


def path_parts(path: str) -> list[str]:
    return [x for x in re.split(r"[\\/]+", path) if x not in ("", ".", "..")]


def folder_here(base: Path, parts: list[str]) -> Path | None:
    """The folder with these names below `base`, however this computer spells them: Windows and macOS don't mind capitals, Linux
    does, and macOS may write an é as two characters. None when there is no such folder."""
    def plain(name: str) -> str:
        return unicodedata.normalize("NFC", name).casefold()

    for part in parts:
        try:
            names = os.listdir(base)
        except OSError:
            names = [part]
        found = part if part in names else next((n for n in names if plain(n) == plain(part)), None)
        if found is None:
            return None
        base = base / found
    return base if base.is_dir() else None


def worktree_owner(path: str, projects: list[str]) -> str:
    """The project that a worktree of claude-code-mini (--worktree: .../worktrees/<name>-<hash of its folder>/...) belongs to."""
    if m := re.search(r"[\\/]claude-code-mini[\\/]worktrees[\\/]([^\\/]+)-([0-9a-f]{6})[\\/]", path):
        for project in projects:
            top, parts = project, path_parts(project)  # it may be a folder inside the repository
            while parts:
                if parts.pop() == m[1] and hashlib_short(top) == m[2]:
                    return project
                top = re.sub(r"[\\/]+[^\\/]*$", "", top)
    return ""


def here_paths(projects: list[str], old_home: str, system: str) -> dict[str, str]:
    r"""{folder in the backup: the folder proposed for it here}: the same one when it is here, else the same place in this user's
    home folder. A folder from outside the home folder (D:\work\app) that can't be in the same place here (another system, no such
    drive) gets its own name in the home folder, with the folders above it when two projects have the same name."""
    home, old = Path.home(), [x.lower() for x in path_parts(old_home)]
    out: dict[str, str] = {}
    elsewhere: dict[str, list[str]] = {}
    for path in projects:
        parts = path_parts(path)
        ours = not network_path(path) and Path(path).is_absolute()
        with contextlib.suppress(OSError, ValueError):
            if ours and Path(path).is_dir():
                out[path] = path
                continue
            ours = ours and system == sys.platform and Path(Path(path).anchor).exists()
        if old and [x.lower() for x in parts[:len(old)]] == old:
            below = parts[len(old):]
            out[path] = str(folder_here(home, below) or home.joinpath(*below))
        elif ours:
            out[path] = path
        else:
            elsewhere[path] = [y for x in parts if (y := x.replace(":", "").replace("?", ""))] or ["project"]
    for path, parts in elsewhere.items():
        others = [p for p in elsewhere.values() if [x.lower() for x in p] != [x.lower() for x in parts]]
        n = next((n for n in range(1, len(parts)) if all([x.lower() for x in p[-n:]] != [x.lower() for x in parts[-n:]] for p in others)
                  and str(home.joinpath(*parts[-n:])) not in out.values()), len(parts))
        there = next(filter(None, (folder_here(home, parts[-k:]) for k in range(len(parts), n - 1, -1))), None)
        out[path] = str(there or home.joinpath(*parts[-n:]))
    if system == "win32" != sys.platform:  # c:\\App and C:\\app were one folder there
        first: dict[str, str] = {}
        for path in projects:
            out[path] = out[first.setdefault(path.lower(), path)]
    for path in projects:  # a worktree isn't on the other computer: its conversations go to the project itself
        if not Path(out[path]).is_dir() and not project_folder(path).is_dir() and (owner := worktree_owner(path, projects)):
            out[path] = out[owner]
    return out


def read_backup(path: Path) -> dict[str, Any]:
    """Check a backup file completely and say what is in it; nothing is changed. BackupError when it isn't one, or when
    something in it is not as --backup writes it."""
    import zipfile

    def bad(en: str, idn: str) -> BackupError:
        return BackupError(T(f"This file can't be restored: {en}.", f"File ini tidak bisa dipulihkan: {idn}."))

    def small(z: Any, name: str, limit: int) -> Any:
        info = z.getinfo(name)
        if info.file_size > limit:
            raise bad(f"{name} is too large", f"{name} terlalu besar")
        return json.loads(z.read(info).decode("utf-8"))

    try:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            names = [i.filename for i in infos]
            if "manifest.json" not in names or "settings.json" not in names:
                raise bad("it isn't a backup made by claude-code-mini", "ini bukan backup buatan claude-code-mini")
            if len(infos) > RESTORE_MAX_FILES or sum(i.file_size for i in infos) > RESTORE_MAX_BYTES:
                raise bad("it is too large", "isinya terlalu besar")
            if len(set(names)) != len(names) or any(i.flag_bits & 1 or i.compress_type not in (0, 8) for i in infos):
                raise bad("its list of files is damaged", "daftar isinya rusak")
            manifest, saved = small(z, "manifest.json", 64 * 1024 ** 2), small(z, "settings.json", 16 * 1024 ** 2)
            if not isinstance(manifest, dict) or not isinstance(saved, dict) or not isinstance(manifest.get("format"), int):
                raise bad("its contents are damaged", "isinya rusak")
            if manifest["format"] > BACKUP_FORMAT:
                raise bad("it was made by a newer version; update claude-code-mini first (--update)",
                          "dibuat oleh versi yang lebih baru; perbarui claude-code-mini dulu (--update)")
    except (OSError, ValueError, KeyError, RecursionError, NotImplementedError, RuntimeError, zipfile.BadZipFile) as e:
        raise bad(f"it is damaged or not a backup ({clip(str(e), 120)})", f"rusak atau bukan backup ({clip(str(e), 120)})") from e
    there = {i.filename: i for i in infos}
    home, projects = str(manifest.get("home") or ""), []
    for p in manifest.get("projects") if isinstance(manifest.get("projects"), list) else []:
        if not (isinstance(p, dict) and re.fullmatch(r"p\d{1,5}", str(p.get("id"))) and isinstance(p.get("path"), str) and isinstance(p.get("sessions"), list)):
            continue
        old, rows = p["path"][:4000], []
        if not old.isprintable():
            continue
        for s in p["sessions"]:
            name = f"conversations/{p['id']}/{s.get('id')}.jsonl" if isinstance(s, dict) else ""
            if BACKUP_ENTRY.fullmatch(name) and name in there:
                mtime = s.get("mtime")
                rows.append({"id": s["id"], "entry": name, "bytes": there[name].file_size, "crc": there[name].CRC,
                             "mtime": min(mtime, time.time()) if isinstance(mtime, int) and mtime > 0 else time.time()})
        if rows:
            projects.append({"id": p["id"], "path": old, "sessions": rows})
    system = str(manifest.get("system") or "?")
    targets = here_paths([p["path"] for p in projects], home, system)
    for p in projects:
        p["target"] = targets[p["path"]]
    raw = saved.get("settings") if isinstance(saved.get("settings"), dict) else {}
    prompts = saved.get("prompts") if isinstance(saved.get("prompts"), dict) else {}
    settings = {k: raw[k] for k, ok in SETTING_CHECKS.items() if k in raw and ok(raw[k])}
    if lang_code(saved.get("language")):
        settings["language"] = lang_code(saved.get("language"))
    created = manifest.get("created")
    return {"file": path, "app": clip(oneline(str(manifest.get("app") or "?")), 20), "system": SYSTEMS.get(system) or clip(oneline(system), 20), "moved": system != sys.platform,
            "created": created if isinstance(created, int) and 0 < created < 1e11 else 0, "home": home, "settings": settings,
            "prompts": {name: v[:8000].replace("\r\n", "\n") for k, v in list(prompts.items())[:200]
                        if isinstance(v, str) and v.strip() and (name := "".join(c for c in oneline(k) if c.isprintable())[:60].strip())},
            "pinned": [x for x in saved.get("pinned") or [] if isinstance(x, str)][:200] if isinstance(saved.get("pinned"), list) else [],
            "usage": "usage.jsonl" in there, "projects": projects}


def moved_path(cwd: str, old: str, new: str) -> str:
    """cwd inside the folder `old` -> the same place inside `new`, written the way this computer writes paths."""
    top, here = old.rstrip("\\/"), cwd
    if re.match(r"[A-Za-z]:|\\\\", old):  # Windows: capitals don't count, and / is the same as \
        top, here = top.lower().replace("/", "\\"), cwd.lower().replace("/", "\\")
    if len(here) != len(cwd):  # a letter that is longer in lower case (İ)
        top, here = old.rstrip("\\/"), cwd
    if here == top or here.startswith((top + "/", top + "\\")):
        rest = [x for x in re.split(r"[\\/]+", cwd[len(top):]) if x not in ("", "..")]
        return str(Path(new).joinpath(*rest)) if rest else new
    return cwd


def restored_lines(z: Any, entry: str, sid: str, old: str, new: str) -> Any:
    """The lines of a conversation as they are written here: this folder, this id, without what belongs to the other computer."""
    with z.open(entry) as f:
        while line := f.readline(RESTORE_MAX_LINE):
            try:
                d = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(d, dict) or not (isinstance(d.get("uuid"), str) or d.get("type") in SESSION_LINES):
                continue
            d.pop("permissionMode", None)
            if "sessionId" in d:
                d["sessionId"] = sid
            if isinstance(d.get("cwd"), str):
                cwd = moved_path(d["cwd"], old, new)
                # a folder outside the project: not one of another system, and never a network folder
                d["cwd"] = cwd if network_path(new) or (Path(cwd).is_absolute() and not network_path(cwd)) else new
            yield d.get("uuid"), json.dumps(d, separators=(",", ":")).encode() + b"\n"


def message_ids(file: Path) -> set[str]:
    out = set()
    with file.open("rb") as f:
        for line in f:
            with contextlib.suppress(ValueError, RecursionError):
                d = json.loads(line)
                if isinstance(d, dict) and isinstance(d.get("uuid"), str):
                    out.add(d["uuid"])
    return out


def restore_session(z: Any, row: dict[str, Any], old: str, new: str, busy: set[str]) -> tuple[str, str]:
    """One conversation. (what happened, its id here): "new"; "same" (all of it is here already); "more" (the backup went
    further: its extra messages are added); "copy" (both went on in their own way: the backup's becomes a second one);
    "open" (it is open right now: left alone)."""
    folder = project_folder(new)
    file, sid = folder / f"{row['id']}.jsonl", row["id"]
    if file.exists():
        have = message_ids(file)
        theirs = {u for u, _ in restored_lines(z, row["entry"], sid, old, new) if u}
        if theirs <= have:
            return "same", sid
        if sid in busy:
            return "open", sid
        if have <= theirs:
            with file.open("r+b") as f:
                f.seek(0, os.SEEK_END)
                if f.tell():
                    f.seek(-1, os.SEEK_END)
                    if f.read(1) != b"\n":
                        f.write(b"\n")
                f.writelines(line for u, line in restored_lines(z, row["entry"], sid, old, new) if u and u not in have)
            os.utime(file, (row["mtime"], row["mtime"]))
            return "more", sid
        import uuid

        sid = str(uuid.uuid5(uuid.UUID(sid), f"{row['crc']}-{row['bytes']}"))  # the same one when this backup is restored again
        file = folder / f"{sid}.jsonl"
        if file.exists():
            return "same", sid
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = folder / f".{sid}.restore"
    n = 0
    title = ""
    try:
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600), "wb") as f:
            for _, line in restored_lines(z, row["entry"], sid, old, new):
                f.write(line)
                n += 1
                if line.startswith((b'{"type":"custom-title"', b'{"type":"ai-title"', b'{"type":"last-prompt"')):
                    d = json.loads(line)
                    title = str(d.get("customTitle") or d.get("aiTitle") or title or clip(oneline(str(d.get("lastPrompt") or "")), 80))
            if sid != row["id"] and title:  # two conversations with one title: say which one is the backup's
                f.write(json.dumps({"type": "custom-title", "customTitle": f"{title[:200]} (backup)", "sessionId": sid}, separators=(",", ":")).encode() + b"\n")
        if not n:
            return "empty", sid
        os.utime(tmp, (row["mtime"], row["mtime"]))
        os.replace(tmp, file)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()
    return ("copy" if sid != row["id"] else "new"), sid


def restore_plan(b: dict[str, Any]) -> dict[str, Any]:
    """The parts that need an answer: settings that are different here, and the ones that make Claude ask less."""
    prefs = {**load_prefs(), "language": lang_code(read_config().get("language"))}
    changes = [{"key": k, "name": SETTING_NAMES[k], "value": v, "here": prefs.get(k), "risky": risky_setting(k, v)}
               for k, v in b["settings"].items() if prefs.get(k) != v]
    mine = prefs.get("prompts") if isinstance(prefs.get("prompts"), dict) else {}
    return {"settings": changes, "prompts": sum(1 for v in b["prompts"].values() if v not in mine.values())}


def restore_backup(b: dict[str, Any], targets: dict[str, str] | None = None, theirs: bool = False, allow: set[str] | None = None,
                   busy: set[str] | None = None) -> dict[str, Any]:
    """Put a checked backup (read_backup) back. targets: {project id: folder here, "" = leave out}; theirs: a setting that is
    different here is replaced too (the old settings file is kept); allow: the risky settings the user agreed to."""
    import zipfile

    result: dict[str, Any] = {k: 0 for k in ("new", "same", "more", "copy", "open", "empty", "settings", "prompts", "usage")}
    result.update(failed=[], kept="", waiting=[])
    prefs, plan = load_prefs(), restore_plan(b)
    change: dict[str, Any] = {}
    language = ""
    for row in plan["settings"]:
        if (row["here"] is not None and not theirs) or (row["risky"] and row["key"] not in (allow or set())):
            continue
        result["settings"] += 1
        if row["key"] == "language":
            language = row["value"]
        else:
            change[row["key"]] = row["value"]
    prompts = dict(prefs["prompts"]) if isinstance(prefs.get("prompts"), dict) else {}
    for name, text in b["prompts"].items():
        if text in prompts.values():
            continue
        free = next(n for n in itertools.chain([name], (f"{name[:54]} ({i})" for i in itertools.count(2))) if n not in prompts)
        prompts[free] = text
        result["prompts"] += 1
    if result["prompts"]:
        change["prompts"] = prompts
    ids: dict[str, str] = {}
    folders = []
    try:
        with zipfile.ZipFile(b["file"]) as z:
            for p in b["projects"]:
                target = (targets or {}).get(p["id"], p["target"]).strip()
                if not target:
                    continue
                new = Path(target).expanduser()
                if not new.is_absolute():
                    result["failed"].append(T(f"{target}: give the whole path of the folder", f"{target}: tulis path lengkap foldernya"))
                    continue
                if sys.platform == "darwin" and new.is_dir():  # as the folder is really spelled: Claude Code's own name for it depends on that
                    new = folder_here(Path(new.anchor), list(new.parts[1:])) or new
                folders.append(str(new))
                if not new.is_dir():
                    result["waiting"] = list(dict.fromkeys([*result["waiting"], str(new)]))
                for row in p["sessions"]:
                    try:
                        what, ids[row["id"]] = restore_session(z, row, p["path"], os.path.realpath(new), busy or set())
                        result[what] += 1
                    except (OSError, zipfile.BadZipFile, EOFError, ValueError) as e:
                        if isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT):
                            raise  # the disk is full: no use in trying the others
                        result["failed"].append(f"{p['path']}: {row['id'][:8]}: {clip(str(e), 200)}")
            if b["usage"]:
                result["usage"] = restore_usage(z)
    except (OSError, zipfile.BadZipFile) as e:
        result["failed"].append(clip(str(e), 300))
    pins = [ids[x] for x in b["pinned"] if x in ids]
    if set(pins) - set(pinned_sessions()):
        change["pinned_sessions"] = list(dict.fromkeys([*pinned_sessions(), *pins]))[:200]
    recent = prefs.get("recent_projects") if isinstance(prefs.get("recent_projects"), list) else []
    more = [f for f in dict.fromkeys(folders) if f not in recent and Path(f).is_dir()]
    if more:
        change["recent_projects"] = [*recent, *more][:RECENT_MAX]
    try:
        if change and PREFS_FILE.exists():
            kept = PREFS_FILE.resolve().with_name(f"prefs.before-restore-{time.strftime('%Y%m%d-%H%M%S')}.json")
            shutil.copy2(PREFS_FILE, kept)
            result["kept"] = tilde(kept)
        if change:
            write_settings(PREFS_FILE, change)
        if language:
            write_config(language=language)
    except OSError as e:
        result["failed"].append(T(f"the settings couldn't be saved: {e}", f"setelan tidak bisa disimpan: {e}"))
    LOG.info("backup dipulihkan: %s", {k: v for k, v in result.items() if isinstance(v, int) and v})
    return result


def restore_usage(z: Any) -> int:
    """The cost log (/cost, daily and monthly limits): rows that aren't here yet, only the fields and types it has."""
    def key(r: dict[str, Any]) -> tuple[Any, ...]:
        return round(float(r["t"])), round(float(r["cost"]), 6), str(r.get("model")), str(r.get("repo"))

    have, new = {key(r) for r in cost_rows()}, []
    with z.open("usage.jsonl") as f:
        while (line := f.readline(10_000)) and len(new) < COST_LOG_KEEP_LINES:
            with contextlib.suppress(ValueError, TypeError, AttributeError, OverflowError):
                d = json.loads(line)
                if not (_is_amount(d["cost"]) and 0 < d["t"] <= time.time() + 86400 and isinstance(d["model"], str) and isinstance(d["repo"], str)):
                    continue
                row = {"t": int(d["t"]), "cost": round(float(d["cost"]), 6), "model": d["model"][:100], "repo": d["repo"][:200],
                       **{k: d[k] for k in ("in", "out", "cw", "cr") if isinstance(d.get(k), int) and 0 < d[k] < 1e12}}
                if key(row) not in have:
                    have.add(key(row))
                    new.append(json.dumps(row))
    if new:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(COST_LOG, "a", encoding="utf-8") as out:
            out.write("".join(x + "\n" for x in new))
    return len(new)


def restore_words(r: dict[str, Any]) -> list[str]:
    """What restore_backup did, one line each."""
    n = r["new"] + r["copy"] + r["more"]
    out = [T(f"{n} conversations restored", f"{n} percakapan dipulihkan")]
    if r["more"]:
        out.append(T(f"{r['more']} of them were here already and got the messages that were missing",
                     f"{r['more']} di antaranya sudah ada di sini dan dilengkapi pesan yang belum ada"))
    if r["copy"]:
        out.append(T(f"{r['copy']} of them went on differently here, so the backup's is a second conversation beside yours",
                     f"{r['copy']} di antaranya sudah berlanjut lain di sini, jadi versi backup menjadi percakapan kedua di samping punyamu"))
    if r["same"]:
        out.append(T(f"{r['same']} conversations were here already", f"{r['same']} percakapan memang sudah ada di sini"))
    if r["open"]:
        out.append(T(f"{r['open']} are open right now and were left alone: close them and restore again",
                     f"{r['open']} sedang terbuka dan tidak disentuh: tutup dulu lalu pulihkan lagi"))
    for key, en, idn in (("settings", "settings", "setelan"), ("prompts", "saved prompts", "prompt simpanan"), ("usage", "rows of the cost log", "baris catatan biaya")):
        if r[key]:
            out.append(T(f"{r[key]} {en} restored", f"{r[key]} {idn} dipulihkan"))
    if r["kept"]:
        out.append(T(f"your settings from before are kept in {r['kept']}", f"setelanmu yang tadi disimpan di {r['kept']}"))
    return out


def waiting_words(r: dict[str, Any]) -> str:
    """The conversations that nobody will find yet: their project isn't on this computer, or it is somewhere else."""
    if not r["waiting"]:
        return ""
    where = ", ".join(tilde(Path(x)) for x in r["waiting"][:10]) + (" …" if len(r["waiting"]) > 10 else "")
    return T(f"Project folders that aren't here yet: {where}. The conversations of these projects show up once you open claude-code-mini in that folder. "
             "Is the project somewhere else? Restore the file again and give its folder",
             f"Folder proyek yang belum ada di sini: {where}. Percakapan proyek ini muncul begitu claude-code-mini dibuka di folder itu. "
             "Proyeknya ada di tempat lain? Pulihkan file ini lagi dan isi foldernya")


def setting_words(row: dict[str, Any], b: dict[str, Any]) -> str:
    def say(v: Any) -> str:
        return {True: T("on", "nyala"), False: T("off", "mati"), None: T("not set", "belum diatur"), "": "auto"}.get(v, str(v))

    if row["key"] == "statusline" and b["moved"]:
        return f"{row['name']}: {row['value']}" + T(f" (made for {b['system']}, it may not work here)", f" (dibuat untuk {b['system']}, belum tentu jalan di sini)")
    return f"{row['name']}: {say(row['value'])}" + (T(f" (here: {say(row['here'])})", f" (di sini: {say(row['here'])})") if row["here"] is not None else "")


# --- the command line ---
def backup_cli(arg: str) -> None:
    out = Path(arg).expanduser() if arg else Path.home() / backup_name()
    if arg.endswith(("/", "\\")) and not out.is_dir():
        sys.exit(T(f"✗ There is no folder {out}.", f"✗ Tidak ada folder {out}."))
    if out.is_dir():
        out = out / backup_name()
    if out.exists():
        sys.exit(T(f"✗ {out} already exists. Give another name.", f"✗ {out} sudah ada. Pakai nama lain."))
    console.print(T("[dim]→ Making the backup …[/]", "[dim]→ Membuat backup …[/]"))
    try:
        r = make_backup(out)
    except BackupError as e:
        sys.exit(f"✗ {e}")
    console.print(T(f"[green]✓ Backup saved:[/] {rich_escape(r['path'])} [dim]({fmt_size(r['bytes'])})[/]",
                    f"[green]✓ Backup disimpan:[/] {rich_escape(r['path'])} [dim]({fmt_size(r['bytes'])})[/]"), soft_wrap=True)
    console.print(T(f"  {r['conversations']} conversations from {r['projects']} projects, {r['prompts']} saved prompts, and your settings.",
                    f"  {r['conversations']} percakapan dari {r['projects']} proyek, {r['prompts']} prompt simpanan, dan setelanmu."))
    console.print(T("  Not in it:", "  Tidak ada di dalamnya:"))
    for x in left_out():
        console.print(f"  [dim]·[/] {rich_escape(x)}")
    if r["secrets"]:
        console.print(T(f"[yellow]  {r['secrets']} keys or tokens inside conversations were removed too.[/]",
                        f"[yellow]  {r['secrets']} key atau token di dalam percakapan juga dihapus.[/]"))
    console.print(T("[dim]  Keep the file to yourself: conversations can still hold private things you typed or that Claude read.\n"
                    "  On the other computer: claude-code-mini --restore FILE[/]",
                    "[dim]  Simpan file ini untuk dirimu sendiri: percakapan masih bisa memuat hal pribadi yang kamu ketik atau dibaca Claude.\n"
                    "  Di komputer lain: claude-code-mini --restore FILE[/]"))


def map_targets(b: dict[str, Any], pairs: list[str]) -> dict[str, str]:
    """--map OLD=NEW: OLD is a folder of the backup or one above it; an empty NEW leaves that project out."""
    out = {}
    for p in b["projects"]:
        for pair in pairs:
            old, sep, new = pair.partition("=")
            if not sep or not old:
                sys.exit(T(f"✗ --map needs OLD=NEW, not {pair!r}.", f"✗ --map butuh LAMA=BARU, bukan {pair!r}."))
            there = moved_path(p["path"], old.rstrip("\\/") or old, "\0")
            if there != p["path"]:
                out[p["id"]] = str(Path(new).expanduser().resolve()) + there[1:] if new else ""
    return out


def restore_cli(file: str, pairs: list[str]) -> None:
    def yes(question: str) -> bool:
        try:
            return input(question + T(" [y/N] ", " [y/T] ")).strip().lower() in ("y", "yes", "ya")
        except EOFError:
            print()
            return False

    try:
        b = read_backup(Path(file).expanduser())
    except BackupError as e:
        sys.exit(f"✗ {e}")
    plan, targets = restore_plan(b), map_targets(b, pairs)
    when = f"{datetime.fromtimestamp(b['created']):%Y-%m-%d %H:%M}" if b["created"] else "?"
    console.print(T(f"[bold]Backup from {when}[/] [dim](claude-code-mini {rich_escape(b['app'])}, {rich_escape(b['system'])})[/]",
                    f"[bold]Backup dari {when}[/] [dim](claude-code-mini {rich_escape(b['app'])}, {rich_escape(b['system'])})[/]"))
    for p in b["projects"]:
        to = targets.get(p["id"], p["target"])
        note = T(" [dim](left out)[/]", " [dim](tidak ikut)[/]") if not to else "" if Path(to).is_dir() else T(
            " [yellow](this folder isn't here yet)[/]", " [yellow](folder ini belum ada di sini)[/]")
        console.print(f"  {len(p['sessions'])} × [cyan]{rich_escape(p['path'])}[/]" + (f" → {rich_escape(to)}" if to and to != p["path"] else "") + note, soft_wrap=True)
    if any((to := targets.get(p["id"], p["target"])) and not Path(to).is_dir() for p in b["projects"]):
        console.print(T("[dim]  Conversations show up when you open claude-code-mini in their folder. Is a project somewhere else here? "
                        "Add --map \"OLD FOLDER=NEW FOLDER\".[/]",
                        "[dim]  Percakapan muncul saat claude-code-mini dibuka di foldernya. Proyeknya ada di tempat lain di sini? "
                        "Tambahkan --map \"FOLDER LAMA=FOLDER BARU\".[/]"))
    if plan["prompts"]:
        console.print(T(f"  {plan['prompts']} saved prompts", f"  {plan['prompts']} prompt simpanan"))
    if new := [r for r in plan["settings"] if r["here"] is None and not r["risky"]]:
        console.print(T("  Settings that you haven't set here: ", "  Setelan yang belum kamu atur di sini: ") + rich_escape("; ".join(setting_words(x, b) for x in new)))
    console.print(T("[yellow]  Only restore a file you made yourself: Claude reads restored conversations when you continue them.[/]",
                    "[yellow]  Pulihkan hanya file buatanmu sendiri: Claude membaca percakapan yang dipulihkan saat kamu melanjutkannya.[/]"))
    if not yes(T("Restore it? Nothing that is here gets deleted.", "Pulihkan? Tidak ada yang dihapus di sini.")):
        sys.exit(T("Nothing was changed.", "Tidak ada yang diubah."))
    differ = [r for r in plan["settings"] if r["here"] is not None and not r["risky"]]
    theirs = False
    if differ:
        for r in differ:
            console.print(f"  · {rich_escape(setting_words(r, b))}")
        theirs = yes(T("Use the backup's settings where they differ?", "Pakai setelan dari backup untuk yang berbeda?"))
    allow = set()
    for r in plan["settings"]:
        if r["risky"] and (r["here"] is None or theirs or not differ):
            words = setting_words(r, b)
            if yes(T(f"This sends commands to another company. Take it too? {words}", f"Ini mengirim command ke perusahaan lain. Ikut dipakai? {words}")
                   if r["key"] == "jev" else
                   T(f"This makes Claude ask less or runs a command by itself. Take it too? {words}",
                     f"Ini membuat Claude lebih jarang bertanya atau menjalankan command sendiri. Ikut dipakai? {words}")):
                allow.add(r["key"])
    r = restore_backup(b, targets, theirs, allow)
    for line in restore_words(r):
        console.print(f"[green]✓[/] {rich_escape(line)}")
    if r["waiting"]:
        console.print(f"[yellow]! {rich_escape(waiting_words(r))}: --map \"{T('OLD FOLDER=NEW FOLDER', 'FOLDER LAMA=FOLDER BARU')}\"[/]", soft_wrap=True)
    for line in r["failed"][:20]:
        console.print(f"[red]✗ {rich_escape(line)}[/]")
    if not os.environ.get("ANTHROPIC_API_KEY") and not saved_key():
        console.print(T("Next: save your API key with [bold]claude-code-mini --set-key[/]", "Berikutnya: simpan API key dengan [bold]claude-code-mini --set-key[/]"))
    sys.exit(1 if r["failed"] else 0)


# --- the GUI ---
def backup_tmp(name: str = "") -> Path:
    """A file of the GUI's backup sheet; files that nobody needs any more go on the way."""
    private_dir(BACKUP_TMP)
    with contextlib.suppress(OSError):
        for f in BACKUP_TMP.iterdir():
            with contextlib.suppress(OSError):
                if time.time() - f.stat().st_mtime > 86400:
                    f.unlink()
    return BACKUP_TMP / (name or f"{secrets.token_hex(16)}.zip")


def backup_file(fid: Any) -> Path | None:
    f = BACKUP_TMP / f"{fid}.zip"
    return f if re.fullmatch(r"[0-9a-f]{32}", str(fid or "")) and f.is_file() else None


async def receive_backup(request: Any) -> dict[str, Any]:
    """POST /restore: the chosen file, straight to disk (a backup can be larger than the memory should hold)."""
    out, size, good = backup_tmp(), 0, False
    try:
        with open(os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600), "wb") as f:
            async for part in request.stream():
                size += len(part)
                if size > RESTORE_MAX_BYTES:
                    raise BackupError(T("The file is too large.", "File-nya terlalu besar."))
                f.write(part)
        view = await asyncio.to_thread(backup_view, out)
        good = True
        return {"ok": True, "id": out.stem, **view}
    except (BackupError, OSError) as e:
        return {"ok": False, "error": str(e)}
    finally:
        if not good:  # also when the page was closed halfway
            with contextlib.suppress(OSError):
                out.unlink()


def backup_view(file: Path) -> dict[str, Any]:
    b = read_backup(file)
    plan = restore_plan(b)
    return {"created": b["created"], "app": b["app"], "system": b["system"], "prompts": plan["prompts"],
            "settings": [{"key": r["key"], "text": setting_words(r, b), "differs": r["here"] is not None, "risky": r["risky"]} for r in plan["settings"]],
            "projects": [{"id": p["id"], "path": p["path"], "target": p["target"], "there": Path(p["target"]).is_dir(), "count": len(p["sessions"])}
                         for p in b["projects"]]}


async def gui_backup_api(app: "GuiApp", body: dict[str, Any]) -> dict[str, Any]:
    op = str(body.get("op") or "info")
    try:
        if op == "info":
            rows = await asyncio.to_thread(backup_projects)
            return {"ok": True, "left_out": left_out(), "prompts": len(load_prefs().get("prompts") or {}),
                    "projects": [{"path": p["path"], "name": p["name"], "count": len(p["files"]), "size": fmt_size(p["bytes"])} for p in rows]}
        if op == "create":
            chosen = body.get("projects")
            out = backup_tmp()
            r = await asyncio.to_thread(make_backup, out, {str(x) for x in chosen} if isinstance(chosen, list) else None)
            return {"ok": True, "id": out.stem, "name": backup_name(), "size": fmt_size(r["bytes"]), "secrets": r["secrets"], "conversations": r["conversations"]}
        file = backup_file(body.get("id"))
        if op == "restore" and file is not None:
            b = await asyncio.to_thread(read_backup, file)
            targets = {str(k): str(v) for k, v in body["targets"].items()} if isinstance(body.get("targets"), dict) else {}
            allow = {str(x) for x in body["allow"]} if isinstance(body.get("allow"), list) else set()
            busy = {sl.ui.session_id for sl in app.slots.values() if sl.ui.session_id}
            r = await asyncio.to_thread(restore_backup, b, targets, bool(body.get("theirs")), allow, busy)
            with contextlib.suppress(OSError):
                file.unlink()
            return {"ok": True, "lines": restore_words(r), "waiting": waiting_words(r), "failed": r["failed"][:20]}
        if op == "forget" and file is not None:
            file.unlink()
            return {"ok": True}
    except (BackupError, OSError) as e:
        return {"ok": False, "error": str(e)}
    return {"ok": False, "error": T("That file is no longer here. Choose it again.", "File itu sudah tidak ada. Pilih lagi.")}
