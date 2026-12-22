

# ---------------------------------------------------------------- releases: what --update and --rollback VERSION install
# Only published releases, and only when the file is exactly the one that was published: its SHA-256 has to be the one
# that GitHub recorded for it, or the one in the release's SHA256SUMS when GitHub's API can't be asked (it answers 60
# questions an hour per address, which an office can use up). So a damaged, cut off or replaced download is never
# installed. It isn't a signature: who can publish releases in the repository decides what is in them.
APP_FILE = "claude-code-mini.py"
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
def one_update_at_a_time() -> Any:
    """Two updates at once (two windows, or the GUI's button and a terminal) would install into the same virtualenv. The
    system lets go of the lock by itself when the process ends."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(DATA_DIR / "update.lock", "ab") as f:
        try:
            if msvcrt is not None:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            _say("!", T("Another update is already running. Wait until it is done.",
                        "Update lain sedang berjalan. Tunggu sampai selesai."), "yellow")
            sys.exit(1)
        yield


def update_self() -> None:
    """--update: the newest release from GitHub into the installation folder, then --setup with that version (which also
    updates the libraries). Only Python's own library, like --setup."""
    setup_windows_console()
    with one_update_at_a_time():
        sys.exit(_update_self())


def _update_self() -> int:
    ref = (os.environ.get("CCMINI_REF") or "").strip()
    dst = DATA_DIR / APP_FILE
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
    else:
        stage_previous()
        replace_app(data)
        _say("✓", T(f"claude-code-mini updated to version {version}" + (f" (from {mine})." if have else "."),
                    f"claude-code-mini diperbarui ke versi {version}" + (f" (dari {mine})." if have else ".")), "green")
    if not ref:
        remember_latest(version)
    return subprocess.call([sys.executable, str(dst), "--setup"], env={**os.environ, "CCMINI_LANG": LANG})


def remember_latest(version: str, checked: float | None = None) -> None:
    """The newest release, for the notice at the next start (update_notice)."""
    with contextlib.suppress(OSError):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        UPDATE_FILE.write_text(json.dumps({"checked": time.time() if checked is None else checked, "latest": version}), encoding="utf-8")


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
    app, tmp = DATA_DIR / APP_FILE, DATA_DIR / f".{APP_FILE}.new"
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
    return subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "--prefer-binary", *want]).returncode == 0


def rollback(version: str = "") -> None:
    """--rollback: back to the app and library versions from before the last update (run it again to undo that), or to
    one release: --rollback 1.5.0. Only Python's own library, like --setup and --update."""
    setup_windows_console()
    now, now_info = installed_state()
    if not now:
        _say("✗", T("claude-code-mini isn't installed yet (--setup), so there is no version to go back to.",
                    "claude-code-mini belum terpasang (--setup), jadi belum ada versi untuk kembali."), "red")
        sys.exit(1)
    if version:
        print(T(f"→ Downloading version {version} …", f"→ Mengunduh versi {version} …"), flush=True)
        try:
            data = download_release(release_info(version))
        except Exception as e:
            _say("✗", T(f"Couldn't fetch version {version}: {e}", f"Versi {version} tidak bisa diambil: {e}"), "red")
            print(T(f"  All versions: https://github.com/{app_repo()}/releases", f"  Semua versi: https://github.com/{app_repo()}/releases"))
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


