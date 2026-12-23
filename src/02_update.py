

# ---------------------------------------------------------------- releases: what --update and --rollback VERSION install
# Only published releases, and only when the file is exactly the one that was published: its SHA-256 has to be the one
# that GitHub recorded for it, or the one in the release's SHA256SUMS when GitHub's API can't be asked (it answers 60
# questions an hour per address, which an office can use up). So a damaged, cut off or replaced download is never
# installed. It isn't a signature: who can publish releases in the repository decides what is in them.
APP_MAX = 64 * 1024 * 1024
RELEASE_RE = re.compile(r"v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})")


class ReleaseError(Exception):
    """Why a release can't be used, in the user's language."""


def version_key(version: Any) -> tuple[int, ...]:
    """1.10.0 is newer than 1.9.2. Something that isn't a version is older than everything."""
    m = RELEASE_RE.fullmatch(str(version or ""))
    return tuple(int(x) for x in m.groups()) if m else (-1,)


def app_repo() -> str:
    return os.environ.get("CCMINI_REPO") or GITHUB_REPO


def github_url(path: str, api: bool = False) -> str:
    base = (os.environ.get("CCMINI_GITHUB") or "").rstrip("/")  # another server with the same addresses (tests, a mirror)
    if api:
        return f"{base + '/api' if base else 'https://api.github.com'}/repos/{app_repo()}/{path}"
    return f"{base or 'https://github.com'}/{app_repo()}/{path}"


def fetch(url: str, timeout: float, limit: int = APP_MAX, api: bool = False) -> tuple[bytes, str]:
    """(content, the address it finally came from)"""
    import urllib.request

    headers = {"User-Agent": "claude-code-mini", **({"Accept": "application/vnd.github+json"} if api else {})}
    with http_open(urllib.request.Request(url, headers=headers), timeout) as r:
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ReleaseError(T(f"{url} is larger than expected", f"{url} lebih besar dari seharusnya"))
        return data, r.geturl()


def release_info(version: str = "", timeout: float = 20, checksum: bool = True) -> dict[str, str]:
    """{"version", "sha256"} of the newest release, or of `version`. checksum=False: only which version it is."""
    import urllib.error

    missing = ReleaseError(T(f"there is no release {version}" if version else "nothing has been released yet",
                             f"rilis {version} tidak ada" if version else "belum ada rilis"))
    try:
        raw, _ = fetch(github_url(f"releases/tags/v{version}" if version else "releases/latest", api=True), timeout, api=True)
        rel = json.loads(raw)
        tag = str(rel["tag_name"])
        digest = next((str(a.get("digest") or "") for a in rel["assets"] if a.get("name") == APP_FILE), "")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise missing from None
        tag = digest = ""  # too many questions from this address, or a proxy that only lets github.com through
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        tag = digest = ""
    if not RELEASE_RE.fullmatch(tag):  # github.com itself sends .../releases/latest on to .../releases/tag/v1.7.0
        tag = f"v{version}" if version else fetch(github_url("releases/latest"), timeout)[1].rstrip("/").rpartition("/")[2]
        if not RELEASE_RE.fullmatch(tag):
            raise missing
    found = {"version": tag.removeprefix("v"), "sha256": digest.removeprefix("sha256:").lower()}
    if checksum and not re.fullmatch(r"[0-9a-f]{64}", found["sha256"]):
        try:
            sums = fetch(github_url(f"releases/download/{tag}/SHA256SUMS"), timeout, 65536)[0].decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            sums = ""
        m = re.search(rf"^([0-9a-fA-F]{{64}}) [ *]{re.escape(APP_FILE)}\s*$", sums, re.M)
        if not m:
            raise ReleaseError(T(f"the checksum of version {found['version']} can't be fetched right now, so the download couldn't "
                                 "be checked. Try again in an hour",
                                 f"checksum versi {found['version']} sedang tidak bisa diambil, jadi hasil unduhannya tidak bisa "
                                 "diperiksa. Coba lagi satu jam lagi"))
        found["sha256"] = m.group(1).lower()
    return found


def app_sha256(data: bytes) -> str:
    """As published: line ends that git or an editor changed on Windows don't count."""
    import hashlib

    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def download_release(info: dict[str, str]) -> bytes:
    """claude-code-mini.py of this release, checked against its SHA-256."""
    import hashlib

    data, _ = fetch(github_url(f"releases/download/v{info['version']}/{APP_FILE}"), 120)
    if hashlib.sha256(data).hexdigest() != info["sha256"]:
        raise ReleaseError(T("the download isn't the file that was published (its SHA-256 is different). It was damaged or changed on "
                             "the way; try again, or use another network",
                             "hasil unduhannya bukan file yang dirilis (SHA-256-nya berbeda). File itu rusak atau diubah di jalan; "
                             "coba lagi, atau pakai jaringan lain"))
    if app_version(data) != info["version"] or b"def bootstrap" not in data:
        raise ReleaseError(T(f"the file in release {info['version']} isn't that version of claude-code-mini",
                             f"file di rilis {info['version']} bukan claude-code-mini versi itu"))
    return data


def download_ref(ref: str) -> bytes:
    """CCMINI_REF: a branch or commit, for trying out something that isn't released. There is no checksum for those."""
    import ast

    data, _ = fetch(f"https://raw.githubusercontent.com/{app_repo()}/{ref}/{APP_FILE}", 60)
    ast.parse(data.decode("utf-8"))
    if b"def bootstrap" not in data:
        raise ReleaseError(T("that isn't claude-code-mini.py", "itu bukan claude-code-mini.py"))
    return data


@contextlib.contextmanager
def one_update_at_a_time(wait_for: bool = True) -> Any:
    """Only one update at a time (two windows, or the GUI's button and a terminal). The system lets go of the lock by itself
    when the process ends. Yields whether this one has it; without it, it says so and stops (wait_for=False: goes on)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(DATA_DIR / "update.lock", "ab") as f:
        mine = True
        try:
            if msvcrt is not None:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            mine = False
            if wait_for:
                _say("!", T("Another update is already running. Wait until it is done.",
                            "Update lain sedang berjalan. Tunggu sampai selesai."), "yellow")
                sys.exit(1)
        yield mine


# While an update runs, this file says to which version. When it is still there and no update runs, one was cut off.
UNFINISHED = DATA_DIR / "update-unfinished.json"


@contextlib.contextmanager
def unfinished(version: str) -> Any:
    with contextlib.suppress(OSError):
        UNFINISHED.write_text(json.dumps({"version": version}), encoding="utf-8")
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            UNFINISHED.unlink()


def interrupted_update() -> str:
    """At the start of the app: what to say when the last update was cut off, once ("" = nothing). Deletes what it left."""
    try:
        version = str(json.loads(UNFINISHED.read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""

    def clean() -> None:
        with contextlib.suppress(OSError), one_update_at_a_time(wait_for=False) as mine:
            if mine:
                drop_unused_venvs()
                (DATA_DIR / f".{APP_FILE}.new").unlink(missing_ok=True)

    try:
        with one_update_at_a_time(wait_for=False) as mine:
            if not mine:  # it is running right now
                return ""
            UNFINISHED.unlink()
    except OSError:
        return ""
    threading.Thread(target=clean, name="update-clean", daemon=True).start()
    if version == VERSION or not RELEASE_RE.fullmatch(version):
        return ""  # it was cut off after the new version was in place
    LOG.info("update ke %s terputus; tetap %s", version, VERSION)
    return T(f"Version {version} isn't installed: its update was cut off (the computer or the window was closed). Nothing is broken, "
             f"this is still version {VERSION}.",
             f"Versi {version} belum terpasang: update-nya terputus (komputer atau jendelanya tertutup). Tidak ada yang rusak, ini "
             f"masih versi {VERSION}.")


def update_self() -> None:
    """--update: the newest release from GitHub, then the --setup of that version, which installs its libraries beside the ones
    in use, tries it, and only then puts it in place. Only Python's own library, like --setup."""
    setup_windows_console()
    with one_update_at_a_time():
        sys.exit(_update_self())


def _update_self() -> int:
    ref = (os.environ.get("CCMINI_REF") or "").strip()
    dst, new = DATA_DIR / APP_FILE, DATA_DIR / f".{APP_FILE}.new"
    have = dst.read_bytes() if dst.exists() else b""
    mine, data = app_version(have), b""
    try:
        if ref and not RELEASE_RE.fullmatch(ref):
            print(T(f"→ Downloading claude-code-mini.py from {ref} (CCMINI_REF; not a release, so there is no checksum) …",
                    f"→ Mengunduh claude-code-mini.py dari {ref} (CCMINI_REF; bukan rilis, jadi tidak ada checksum) …"), flush=True)
            data = download_ref(ref)
            version, same, older = f"{app_version(data)} ({ref})", have and blob_sha(have) == blob_sha(data), False
        else:
            print(T("→ Looking for the newest release …", "→ Mencari rilis terbaru …"), flush=True)
            info = release_info(ref.removeprefix("v"))
            version, same = info["version"], app_sha256(have) == info["sha256"]
            older = not ref and version_key(mine) > version_key(version)
            if not (same or older):
                print(T(f"→ Downloading version {version} …", f"→ Mengunduh versi {version} …"), flush=True)
                data = download_release(info)
                _say("✓", T(f"Checked: this is the file that was published (SHA-256 {info['sha256'][:16]}…).",
                            f"Diperiksa: ini file yang dirilis (SHA-256 {info['sha256'][:16]}…)."), "green")
    except Exception as e:
        _say("✗", T(f"Couldn't get the newest version: {e}. Nothing was changed.",
                    f"Versi terbaru tidak bisa diambil: {e}. Tidak ada yang diubah."), "red")
        return 1
    if same:
        _say("✓", T(f"Version {version} is the newest one and already installed. Libraries are still checked and updated.",
                    f"Sudah versi terbaru ({version}). Library tetap diperiksa dan diperbarui."), "green")
    elif older:
        _say("✓", T(f"The installed version ({mine}) is newer than the newest release ({version}), so it stays. Libraries are still "
                    f"checked and updated. To get the release instead: claude-code-mini --rollback {version}",
                    f"Versi yang terpasang ({mine}) lebih baru dari rilis terbaru ({version}), jadi dibiarkan. Library tetap diperiksa "
                    f"dan diperbarui. Untuk memakai versi rilis: claude-code-mini --rollback {version}"), "green")
    if not ref:
        remember_latest(version)
    env = {**os.environ, "CCMINI_LANG": LANG, "CCMINI_UPDATING": "1"}
    if same or older:
        return subprocess.call([sys.executable, str(dst), "--setup"], env=env)
    try:
        try:
            write_file(new, data)
        except OSError as e:
            not_installed(app_version(data), mine if have else "", no_space() if disk_full(e) else str(e))
            return 1
        code = subprocess.call([sys.executable, str(new), "--setup"], env=env)
    finally:
        with contextlib.suppress(OSError):
            new.unlink()
    if code == 0:
        _say("✓", T(f"claude-code-mini updated to version {version}" + (f" (from {mine})." if have else "."),
                    f"claude-code-mini diperbarui ke versi {version}" + (f" (dari {mine})." if have else ".")), "green")
    return code


def not_installed(version: str, installed: str, why: str) -> None:
    """The last line when --setup or --update stops: what went wrong, and what the user has now."""
    if not installed:
        _say("✗", T(f"claude-code-mini wasn't installed: {why}.", f"claude-code-mini belum terpasang: {why}."), "red")
    elif installed == version:
        _say("✗", T(f"The libraries weren't updated: {why}. Nothing was changed: version {installed} starts with the ones it had.",
                    f"Library tidak diperbarui: {why}. Tidak ada yang diubah: versi {installed} tetap jalan dengan library yang tadi."), "red")
    else:
        _say("✗", T(f"Version {version} wasn't installed: {why}. Nothing was changed: you still have version {installed}.",
                    f"Versi {version} tidak jadi dipasang: {why}. Tidak ada yang diubah: kamu tetap memakai versi {installed}."), "red")


def remember_latest(version: str, checked: float | None = None) -> None:
    """The newest release, for the notice at the next start (update_notice)."""
    with contextlib.suppress(OSError):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        UPDATE_FILE.write_text(json.dumps({"checked": time.time() if checked is None else checked, "latest": version}), encoding="utf-8")


# ---------------------------------------------------------------- the version before the last update (--rollback)
# previous/       the app file from before the last update that changed something, its library versions and which virtualenv
#                 has them: --rollback needs no download as long as that one is there
# previous-next/  the same, written just before an update switches over; becomes previous/ right after that
#   1.8.2 and older write it when their update starts. They replace claude-code-mini.py first and install the libraries after
#   that, so with them it is the version to go back to when that fails or is cut off (replaced_app).
# rolled-back/    the version that --rollback installed. 1.5.0 and older don't keep what their --update replaces, so the
#                 --setup of the newer version takes it from here.
PREVIOUS_DIR = DATA_DIR / "previous"
PREVIOUS_NEXT = DATA_DIR / "previous-next"
ROLLED_BACK = DATA_DIR / "rolled-back"
REPLACED_FILE = DATA_DIR / ".claude-code-mini.py.old"  # left by the installers up to 1.8.2, which replace the app before --setup runs
LIBRARIES = {"sdk": "claude-agent-sdk", "rich": "rich", "prompt_toolkit": "prompt_toolkit"}


def app_version(data: bytes) -> str:
    m = re.search(rb'^VERSION = "([\w.-]{1,40})"', data, re.M)
    return m.group(1).decode() if m else "?"


def describe_version(info: dict[str, str]) -> str:
    return f"{info.get('version') or '?'}, claude-agent-sdk {info.get('sdk') or '?'}"


def installed_state() -> tuple[bytes, dict[str, str]]:
    """The installed app file, its library versions and its virtualenv; (b"", {}) when nothing is installed yet."""
    try:
        data = (DATA_DIR / APP_FILE).read_bytes()
    except OSError:
        return b"", {}
    return data, state_of(data, venv_of(data))


def state_of(data: bytes, venv: Path) -> dict[str, str]:
    return {"version": app_version(data), "sha": blob_sha(data), **library_versions(venv), "venv": venv.name}


def same_state(a: dict[str, str], b: dict[str, str]) -> bool:
    return all(a.get(k) == b.get(k) for k in ("sha", *LIBRARIES))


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


def replaced_app() -> tuple[bytes, dict[str, str]]:
    """The version from before claude-code-mini.py was replaced, when that happened before --setup ran (1.8.2 and older, and
    their installers); otherwise (b"", {})."""
    try:
        now = blob_sha((DATA_DIR / APP_FILE).read_bytes())
    except OSError:
        return b"", {}
    with contextlib.suppress(OSError):
        data = REPLACED_FILE.read_bytes()
        if data and blob_sha(data) != now:
            return data, state_of(data, venv_of(data))
    for folder in (PREVIOUS_NEXT, ROLLED_BACK):
        data, info = read_state(folder)
        if data and info["sha"] != now:
            return data, {"venv": venv_of(data).name, **info}
    return b"", {}


def forget_replaced() -> None:
    for folder in (PREVIOUS_NEXT, ROLLED_BACK):
        shutil.rmtree(folder, ignore_errors=True)
    with contextlib.suppress(OSError):
        REPLACED_FILE.unlink()


def keep_previous() -> None:
    """The switch to another version is done: what write_state put in previous-next/ is what --rollback goes back to."""
    with contextlib.suppress(OSError):
        if read_state(PREVIOUS_NEXT)[0]:
            shutil.rmtree(PREVIOUS_DIR, ignore_errors=True)
            os.replace(PREVIOUS_NEXT, PREVIOUS_DIR)


def kept_state(now: dict[str, str]) -> tuple[bytes, dict[str, str]]:
    """What --rollback goes back to: the version from before the last update. Never what is installed now (`now`): going back
    to that would change nothing."""
    for folder in (PREVIOUS_NEXT, PREVIOUS_DIR):
        data, info = read_state(folder)
        if data and not same_state(info, now):
            return data, info
    return b"", {}


def is_installed(file: Path) -> bool:
    """file is the installed claude-code-mini.py, also through a link or junction ($HOME moved, /tmp on macOS)."""
    with contextlib.suppress(OSError):
        return os.path.samefile(file, DATA_DIR / APP_FILE)
    return False


def undo_half_update() -> None:
    """An update by 1.8.2 or older puts this version in place before its libraries are there. When that was cut off, the version
    before it, which is still complete, comes back and starts instead."""
    if not is_installed(Path(__file__)) or not (PREVIOUS_NEXT.is_dir() or REPLACED_FILE.is_file()):
        return
    with contextlib.suppress(OSError), one_update_at_a_time(wait_for=False) as mine:
        if not mine or blob_sha(Path(__file__).read_bytes()) in saved_venvs():
            return  # running right now, or this version is complete
        before, info = replaced_app()
        if not before:
            return
        write_file(DATA_DIR / APP_FILE, before)
        forget_replaced()
        with contextlib.suppress(OSError):
            UNFINISHED.unlink()
        use_venv(venv_of(before))
        drop_unused_venvs()
        sys.stdout.flush()
        print(T(f"! The update to version {VERSION} was cut off before it was done, so version {info['version']} is back. To try again: "
                "claude-code-mini --update",
                f"! Update ke versi {VERSION} terputus sebelum selesai, jadi versi {info['version']} dipakai lagi. Untuk mencoba lagi: "
                "claude-code-mini --update"), file=sys.stderr, flush=True)
        argv = [sys.executable, str(DATA_DIR / APP_FILE), *sys.argv[1:]]
        if WINDOWS:  # as in _reexec_in_venv
            signal.signal(signal.SIGINT, lambda *_: None)
            sys.exit(subprocess.call(argv))
        os.execv(sys.executable, argv)


def remember_venv(venv: Path) -> None:
    """This script uses this virtualenv from now on (the libraries were installed at its first start, without --setup)."""
    with contextlib.suppress(OSError):
        write_file(VENVS_FILE, (json.dumps({**saved_venvs(), blob_sha(Path(__file__).read_bytes()): venv.name}, indent=1) + "\n").encode())
    use_venv(venv)


def change_version(app: bytes, venv: Path, before: bytes, info: dict[str, str]) -> str:
    """Switch to this app file and virtualenv, and keep what was there before (`before`, `info`) for --rollback. Returns what
    was kept, "" when nothing changed. OSError: nothing was switched."""
    changed = bool(before and info.get("sdk")) and not same_state(info, state_of(app, venv))
    if changed and info["sha"] == blob_sha(app) and not venv_works(DATA_DIR / info["venv"]):
        changed = False  # a repair: what was there didn't run, so --rollback keeps what it had
    if changed:
        write_state(PREVIOUS_NEXT, before, info)
    elif read_state(PREVIOUS_NEXT)[0]:
        shutil.rmtree(PREVIOUS_NEXT, ignore_errors=True)
    switch_to(app, venv)
    if changed:
        keep_previous()
    forget_replaced()
    return describe_version(info) if changed else ""


def setup() -> None:
    """--setup: install or update the libraries, try this version with them, and make it the claude-code-mini command. Until
    all of that has worked, what is installed stays as it is. Only Python's own library: this runs before rich and
    claude-agent-sdk are there."""
    setup_windows_console()
    updating = os.environ.pop("CCMINI_UPDATING", "")  # --update has the lock already
    with contextlib.nullcontext(True) if updating else one_update_at_a_time(wait_for=not is_installed(Path(__file__))) as alone:
        try:
            code = _setup(alone, bool(updating))
        except KeyboardInterrupt:
            print()
            _say("!", T("Cancelled. What was installed is still there, unchanged.", "Dibatalkan. Yang sudah terpasang tidak berubah."), "yellow")
            code = 130
    if code:
        sys.exit(code)


def _setup(alone: bool, updating: bool) -> int:
    src, dst = Path(__file__).resolve(), DATA_DIR / APP_FILE
    app, same = src.read_bytes(), is_installed(src)
    before, info = replaced_app() if same else (b"", {})
    half = bool(before) and blob_sha(app) not in saved_venvs()  # 1.8.2 or older has put this file in place, but it isn't complete yet
    if not before:
        before, info = installed_state()
    if alone:
        drop_unused_venvs()  # what an update that was cut off left: that makes room
    used, kept = VENV_DIR, ""
    with unfinished(app_version(app)) if before else contextlib.nullcontext():
        venv, why = install_deps()
        try:
            if venv is not None:
                print(T("→ Trying it …", "→ Mencobanya …"), flush=True)
                error = app_problem(venv, src, engine=bool(before))
                if error:
                    print(error)
                    why = T("it doesn't run on this computer", "tidak bisa jalan di komputer ini") + f" ({error.splitlines()[-1][:200]})"
                else:
                    kept = change_version(app, venv, before, info)
        except OSError as e:
            why = no_space() if disk_full(e) else str(e)
        except KeyboardInterrupt:
            if venv != used and VENV_DIR == used:
                drop_venv(venv)
            raise
        if why:
            if venv not in (None, used):
                drop_venv(venv)
            with contextlib.suppress(OSError):
                if half:
                    write_file(dst, before)
                    forget_replaced()
                elif read_state(PREVIOUS_NEXT)[1].get("sha") == blob_sha(dst.read_bytes()):
                    shutil.rmtree(PREVIOUS_NEXT)
            not_installed(app_version(app), info.get("version", "") if before else "", why)
            return 1
        _say("✓", T(f"Libraries installed ({VENV_DIR})", f"Library terpasang ({VENV_DIR})"), "green")
        try:
            make_command(VENV_DIR)
        except OSError as e:
            if not LAUNCHER.exists() or not before:
                _say("✗", T(f"Couldn't create the claude-code-mini command: {e}",
                            f"Gagal membuat perintah claude-code-mini: {e}"), "red")
                print(T(f"  You can still run it with: {quote_arg(str(VENV_PY))} {quote_arg(str(dst))} <repo-folder>",
                        f"  Tetap bisa dijalankan dengan: {quote_arg(str(VENV_PY))} {quote_arg(str(dst))} <folder-repo>"))
                return 1
            _say("!", T(f"The claude-code-mini command couldn't be renewed ({e}). It still works; run claude-code-mini --setup again later.",
                        f"Perintah claude-code-mini tidak bisa diperbarui ({e}). Perintahnya tetap jalan; ulangi claude-code-mini --setup nanti."), "yellow")
        else:
            _say("✓", T(f"Created the claude-code-mini command ({LAUNCHER} → {dst})",
                        f"Perintah claude-code-mini dibuat ({LAUNCHER} → {dst})"), "green")
    if kept:
        _say("✓", T(f"The version you had is kept ({kept}). Go back to it with: claude-code-mini --rollback",
                    f"Versi yang tadi terpasang disimpan ({kept}). Kembali ke sana dengan: claude-code-mini --rollback"), "green")
        print(T("  Windows that are still open keep using the old version: close and reopen them.",
                "  Jendela yang masih terbuka tetap memakai versi lama: tutup lalu buka lagi."))
    drop_unused_venvs()
    setup_desktop_app()  # ikon aplikasi (05_desktop_app.py)
    setup_libs()  # KaTeX and Mermaid (03_page_libs.py)
    if WINDOWS:
        windows_engine_notes()
    if not os.environ.get("CCMINI_INSTALLER"):  # install.sh / install.ps1 mengurus PATH, API key dan pesan penutupnya
        setup_hints(src, first=not (same or updating))
    return 0


def setup_hints(src: Path, first: bool) -> None:
    """The last lines of --setup: what is still missing before the command can be used. first: run from a checkout or download."""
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
    if first:
        print(T(f"\nTry: claude-code-mini {example}\n"
                f"Install a new version (after git pull / editing {src.name}) with: "
                f"{PY_CMD} {quote_arg(str(src))} --setup",
                f"\nCoba: claude-code-mini {example}\n"
                f"Versi baru (setelah git pull / edit {src.name}) dipasang dengan: {PY_CMD} {quote_arg(str(src))} --setup"))
    else:
        print(T(f"\nTry: claude-code-mini {example}  ·  libraries updated",
                f"\nCoba: claude-code-mini {example}  ·  library sudah diperbarui"))

def venv_for_rollback(app: bytes, info: dict[str, str]) -> tuple[Path | None, str]:
    """(a virtualenv for the version to go back to, "") or (None, why there isn't one). The one it had when that is still there:
    no download. Otherwise a new one with exactly the library versions in `info`; without those (--rollback 1.5.0) the
    libraries stay as they are."""
    def fits(venv: Path) -> bool:
        have = library_versions(venv)
        return venv.is_dir() and all(have[k] == info[k] if info.get(k) else have[k] for k in LIBRARIES) and venv_works(venv)

    old = old_style(app)
    had = DATA_DIR / "venv" if old else DATA_DIR / (info.get("venv") or saved_venvs().get(blob_sha(app), "venv"))
    if fits(had):
        return had, ""
    if not old and fits(VENV_DIR):
        return VENV_DIR, ""
    if old and had.exists() and not (had != VENV_DIR and drop_venv(had)):
        return had, ""  # that version can use no other one, and this one is in use: _rollback finds out if they go together
    have = library_versions(VENV_DIR)
    venv, why = new_venv(*(f"{name}=={info[k]}" for k, name in LIBRARIES.items() if info.get(k) and info[k] != have[k]))
    if not why and old and venv != had:
        try:
            os.replace(venv, had)
            venv = had
        except OSError as e:
            why = str(e)
    if why:
        drop_venv(venv)
        return None, why
    return venv, ""


def rollback(version: str = "") -> None:
    """--rollback: back to the app and library versions from before the last update (run it again to undo that), or to
    one release: --rollback 1.5.0. Only Python's own library, like --setup and --update."""
    setup_windows_console()
    with one_update_at_a_time():
        sys.exit(_rollback(version))


def _rollback(version: str) -> int:
    now, now_info = installed_state()
    if not now:
        _say("✗", T("claude-code-mini isn't installed yet (--setup), so there is no version to go back to.",
                    "claude-code-mini belum terpasang (--setup), jadi belum ada versi untuk kembali."), "red")
        return 1
    if version:
        print(T(f"→ Downloading version {version} …", f"→ Mengunduh versi {version} …"), flush=True)
        try:
            data = download_release(release_info(version))
        except Exception as e:
            _say("✗", T(f"Couldn't fetch version {version}: {e}", f"Versi {version} tidak bisa diambil: {e}"), "red")
            print(T(f"  All versions: https://github.com/{app_repo()}/releases", f"  Semua versi: https://github.com/{app_repo()}/releases"))
            return 1
        info = {"version": app_version(data), "sha": blob_sha(data)}  # its libraries aren't known: they stay as they are
        if info["sha"] == now_info["sha"]:
            _say("✓", T(f"Version {info['version']} is already installed; nothing was changed.",
                        f"Versi {info['version']} memang sudah terpasang; tidak ada yang diubah."), "green")
            return 0
    else:
        data, info = kept_state(now_info)
        if not data:
            _say("!", T(f"No version other than the installed one ({now_info['version']}) is kept, so nothing was changed: an "
                        "earlier version is kept at the next update. To get one release: claude-code-mini --rollback 1.5.0",
                        f"Tidak ada versi lain yang tersimpan selain yang terpasang ({now_info['version']}), jadi tidak ada yang "
                        "diubah: versi lama baru disimpan saat update berikutnya. Untuk mengambil satu rilis: "
                        "claude-code-mini --rollback 1.5.0"), "yellow")
            return 1
    new, there = DATA_DIR / f".{APP_FILE}.new", set(DATA_DIR.glob("venv*"))
    venv, why = venv_for_rollback(data, info)
    try:
        if venv is not None:
            write_file(new, data)
            error = app_problem(venv, new)
            if error:
                print(error)
                why = T("it doesn't run on this computer", "tidak bisa jalan di komputer ini") + f" ({error.splitlines()[-1][:200]})"
            else:
                change_version(data, venv, now, now_info)
    except OSError as e:
        why = no_space() if disk_full(e) else str(e)
    finally:
        with contextlib.suppress(OSError):
            new.unlink()
    if why:
        if venv is not None and venv not in there:
            drop_venv(venv)
        _say("✗", T(f"Couldn't go back to version {info['version']}: {why}. Nothing was changed: you still have version {now_info['version']}.",
                    f"Tidak bisa kembali ke versi {info['version']}: {why}. Tidak ada yang diubah: kamu tetap memakai versi {now_info['version']}."), "red")
        return 1
    try:
        make_command(venv)  # type: ignore[arg-type]
    except OSError as e:
        LOG.warning("perintah claude-code-mini tidak bisa diperbarui: %s", e)  # the one there finds the right virtualenv too
    with contextlib.suppress(OSError):
        write_state(ROLLED_BACK, *installed_state())  # so the next update can be undone, whichever version runs it
    drop_unused_venvs()
    sdk = library_versions(VENV_DIR)["sdk"]
    _say("✓", T(f"claude-code-mini is back at version {info['version']} (claude-agent-sdk {sdk}). Close and reopen windows that "
                "are still running.",
                f"claude-code-mini kembali ke versi {info['version']} (claude-agent-sdk {sdk}). Tutup lalu buka lagi jendela "
                "yang masih jalan."), "green")
    print(T("  To the latest version again: claude-code-mini --update", "  Ke versi terbaru lagi: claude-code-mini --update"))
    return 0
