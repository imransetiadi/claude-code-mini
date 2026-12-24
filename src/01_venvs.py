# ---------- the libraries: installed beside the ones in use, never into them ----------
# An update puts the new libraries in a virtualenv of its own, starts the new version with it once, and only then switches
# over. So whatever goes wrong before that (no internet, a full disk, a computer that is switched off, a version that doesn't
# run here), the installed version is still complete and starts as before.
#   venv, venv-2, …   the virtualenvs. Most files of a new one are hard links to the one before it, so it takes little time and
#                     only the space of what is really new.
#   venvs.json        {git blob SHA of a claude-code-mini.py: the name of its virtualenv}. The app looks itself up in here, so
#                     putting the new claude-code-mini.py in place switches the app and its libraries in one step.
# 1.8.2 and older know only `venv` and change it in place (old_style).
APP_FILE = "claude-code-mini.py"
VENVS_FILE = DATA_DIR / "venvs.json"
PYTHONS = DATA_DIR / "python"  # the Python that the desktop app brings (desktop/lib/setup.js); not there with the other installers
VENV_NAME = re.compile(r"venv(-\d{1,6})?")
IN_USE = ".in-use"  # locked by every process that runs from this virtualenv (macOS, Linux; Windows guards running programs itself)
_HELD: list[Any] = []


def write_file(path: Path, data: bytes, mode: int | None = None) -> None:
    """All at once, and on the disk before it takes the old file's place: a full disk, a missing permission or a power cut
    leaves the old one as it was."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.new")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            with contextlib.suppress(OSError):  # a network folder that can't do this
                os.fsync(f.fileno())
        if mode is not None:
            tmp.chmod(mode)
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def old_style(app: bytes) -> bool:
    """A claude-code-mini.py from before 1.9.0: it always uses `venv`."""
    return b"venvs.json" not in app


def saved_venvs() -> dict[str, str]:
    """venvs.json without the virtualenvs that are gone; the one that was installed last is the last one."""
    try:
        saved = json.loads(VENVS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in saved.items() if isinstance(v, str) and VENV_NAME.fullmatch(v) and (DATA_DIR / v).is_dir()} if isinstance(saved, dict) else {}


def venv_of(app: bytes) -> Path:
    """The virtualenv that this claude-code-mini.py uses."""
    saved = {} if old_style(app) else saved_venvs()
    return DATA_DIR / (saved.get(blob_sha(app)) or next(reversed(saved.values()), "venv"))


def my_venv() -> Path:
    """The virtualenv of this script. For one that isn't installed (a checkout of the repository): the installed version's."""
    saved = saved_venvs()
    if saved:
        with contextlib.suppress(OSError):
            mine = saved.get(blob_sha(Path(__file__).read_bytes()))
            return DATA_DIR / mine if mine else venv_of((DATA_DIR / APP_FILE).read_bytes())
    return DATA_DIR / "venv"


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if WINDOWS else "bin/python")


VENV_DIR = my_venv()
VENV_PY = venv_python(VENV_DIR)


def use_venv(venv: Path) -> None:
    global VENV_DIR, VENV_PY
    VENV_DIR, VENV_PY = venv, venv_python(venv)


def site_packages(venv: Path) -> Path:
    if WINDOWS:
        return venv / "Lib" / "site-packages"
    return next(iter(sorted(venv.glob("lib/python3.*/site-packages"))), venv / "lib" / "site-packages")


def library_versions(venv: Path) -> dict[str, str]:
    """{"sdk": "0.2.203", …}; "" for one that isn't installed (completely)."""
    out = {}
    for key, name in LIBRARIES.items():
        found = [d.name.removesuffix(".dist-info").split("-")[1] for d in site_packages(venv).glob(f"{name.replace('-', '_')}-*.dist-info") if (d / "RECORD").is_file()]
        out[key] = found[0] if len(found) == 1 else ""
    return out


def running_from(venv: Path) -> bool:
    with contextlib.suppress(OSError):
        return os.path.samefile(sys.prefix, venv)
    return False


def hold_venv() -> None:
    """For as long as this process runs, an update in another window doesn't delete the virtualenv it runs from."""
    if WINDOWS or not VENV_NAME.fullmatch(Path(sys.prefix).name) or not running_from(DATA_DIR / Path(sys.prefix).name):
        return
    import fcntl

    with contextlib.suppress(OSError):
        f = open(Path(sys.prefix) / IN_USE, "ab")  # noqa: SIM115 - open until the process ends
        _HELD.append(f)
        fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)


def drop_venv(venv: Path) -> bool:
    """Delete a virtualenv, unless a program still runs from it. Renamed first: Windows refuses that while something in it is
    open, and it is never half deleted under its own name."""
    gone = venv.with_name(f"{venv.name}.gone{os.getpid()}")
    held = None
    try:
        if not WINDOWS:
            import fcntl

            with contextlib.suppress(FileNotFoundError, PermissionError, IsADirectoryError):
                held = open(venv / IN_USE, "rb")  # noqa: SIM115 - closed below
            if held:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            os.replace(venv, gone)
        except OSError as e:
            if WINDOWS or not disk_full(e):
                raise
            gone = venv  # a full disk on a Mac: a new name needs space, deleting doesn't
    except OSError:
        return False
    finally:
        if held:
            held.close()
    shutil.rmtree(gone, ignore_errors=True)
    return True


def drop_unused_venvs() -> None:
    """What an interrupted update left, and versions from before the last one. Kept: the installed version's, the one for
    --rollback, and what the command starts."""
    for gone in DATA_DIR.glob("venv*.gone*"):
        shutil.rmtree(gone, ignore_errors=True)
    keep = {VENV_DIR.name}
    with contextlib.suppress(OSError):
        keep.add(venv_of((DATA_DIR / APP_FILE).read_bytes()).name)
    for folder in (PREVIOUS_DIR, PREVIOUS_NEXT):
        app, info = read_state(folder)
        if app:
            keep.add(info.get("venv") or venv_of(app).name)
    if REPLACED_FILE.exists():
        keep.add("venv")
    commands = b""
    for command in (LAUNCHER, OLD_LAUNCHER):
        with contextlib.suppress(OSError):
            commands += command.read_bytes()
    for venv in DATA_DIR.glob("venv*"):
        if (VENV_NAME.fullmatch(venv.name) and venv.name not in keep and not venv.is_symlink() and venv.is_dir()
                and not running_from(venv) and str(venv_python(venv)).encode() not in commands):
            drop_venv(venv)


def free_venv() -> Path:
    return next(v for v in (DATA_DIR / ("venv" if n == 1 else f"venv-{n}") for n in itertools.count(1)) if not os.path.lexists(v))


def venv_works(venv: Path) -> bool:
    """Its Python is there and new enough, and it has pip and all the libraries. No: Python was removed or replaced by another
    version, or an update by 1.8.2 or older was cut off."""
    try:
        return subprocess.run([str(venv_python(venv)), "-c", f"import sys, pip; {DEPS_CHECK}; sys.exit(sys.version_info < (3, 10))"],
                              capture_output=True, timeout=120).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def older_python(venv: Path) -> bool:
    """This virtualenv was made with the Python of an earlier desktop app (PYTHONS), and a newer one is running now: go on with
    that one instead of cloning. A virtualenv with any other Python stays with it."""
    try:
        home = re.search(r"^home\s*=\s*(.+)$", (venv / "pyvenv.cfg").read_text(encoding="utf-8"), re.M)
        mine, now = (p.resolve().relative_to(PYTHONS.resolve()).parts[0] for p in (Path(home.group(1).strip()), Path(sys.base_prefix)))  # type: ignore[union-attr]
    except (OSError, ValueError, AttributeError, IndexError):
        return False
    return mine != now


def clone_venv(src: Path, dst: Path) -> None:
    """A second virtualenv with the same libraries. Hard links are safe here: pip and Python never write into a file that is
    there, they put a new one in its place. A disk without hard links (exFAT) gets copies."""
    def link(a: str, b: str) -> None:
        try:
            os.link(a, b)
        except OSError:
            shutil.copy2(a, b)

    def skip(folder: str, names: list[str]) -> list[str]:
        programs = Path(folder) == src / ("Scripts" if WINDOWS else "bin")  # pip.exe and the like have the old path in them
        return [n for n in names if n.startswith("~") or n == IN_USE
                or (programs and not n.lower().startswith("python") and not n.lower().endswith(".dll"))]

    shutil.copytree(src, dst, symlinks=True, ignore=skip, copy_function=link)


def create_venv(venv: Path) -> str:
    """A new, empty virtualenv. Returns "" or why it couldn't be made."""
    print(T(f"→ Creating a virtualenv at {venv} …", f"→ Membuat virtualenv di {venv} …"), flush=True)
    r = subprocess.run([sys.executable, "-m", "venv", str(venv)], capture_output=True, text=True, errors="replace")
    if r.returncode == 0 and venv_python(venv).exists():
        return ""
    detail = (r.stdout + r.stderr).strip()
    if detail:
        print(detail[-600:])
    if disk_full(detail):
        return no_space()
    if WINDOWS:
        return T("the virtualenv couldn't be created. Use Python from python.org or:\n"
                 "    winget install -e --id Python.Python.3.13\nthen run this again with that Python",
                 "virtualenv gagal dibuat. Pakai Python dari python.org atau:\n"
                 "    winget install -e --id Python.Python.3.13\nlalu ulangi dengan Python itu")
    return T("the virtualenv couldn't be created. On Ubuntu/Debian, install the venv package first:\n"
             "    sudo apt install -y python3-venv\nthen run this again",
             "virtualenv gagal dibuat. Di Ubuntu/Debian pasang dulu paket venv:\n"
             "    sudo apt install -y python3-venv\nlalu ulangi")


def disk_full(text: Any) -> bool:
    if isinstance(text, OSError) and text.errno in (errno.ENOSPC, errno.EDQUOT):
        return True
    return re.search(r"no space left|not enough space|errno 28\b|winerror 112\b|disk quota exceeded", str(text), re.I) is not None


def no_space() -> str:
    try:
        free = f"{shutil.disk_usage(DATA_DIR).free / 1024 ** 2:,.0f} MB"
    except OSError:
        free = "?"
    return T(f"the disk is full ({free} free; it needs about 1 GB for a moment)", f"disk penuh (sisa {free}; sementara butuh sekitar 1 GB)")


# what pip says without -q when nothing is wrong
PIP_CHATTER = re.compile(r"\s*(?:Collecting|Downloading|Using cached|Requirement already|Installing|Successfully|Looking in|Attempting|"
                         r"Found existing|Uninstalling|Preparing|Getting|Building|Created|Stored|Obtaining|Processing)\b|\s*$")


def pip_progress(venv: Path) -> list[str]:
    """The desktop app draws a bar while the engine is downloaded (CCMINI_PROGRESS): "Progress 1024 of 2048" lines, which pip
    has since 24.1. Otherwise -q: only warnings and errors."""
    found = [d.name.removesuffix(".dist-info").split("-")[1].split(".") for d in site_packages(venv).glob("pip-*.dist-info")]
    new = any(v[0].isdigit() and (int(v[0]), int(re.sub(r"\D.*", "", v[1]) or 0)) >= (24, 1) for v in found if len(v) > 1)
    return ["--progress-bar", "raw"] if os.environ.get("CCMINI_PROGRESS") and new else ["-q"]


def run_pip(venv: Path, *args: str) -> str:
    """pip in this virtualenv; its messages are passed on. Returns "" when it worked, otherwise why it didn't, in plain words."""
    how = pip_progress(venv)
    p = subprocess.Popen([str(venv_python(venv)), "-m", "pip", "install", *how, "--disable-pip-version-check", "--prefer-binary", *args],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    tail: deque[str] = deque(maxlen=60)
    try:
        for line in p.stdout:  # type: ignore[union-attr]
            if how != ["-q"] and PIP_CHATTER.match(line):
                continue
            print(line, end="", flush=True)
            if not line.startswith("Progress "):
                tail.append(line)
        if p.wait() == 0:
            return ""
    finally:  # also with Ctrl+C: nothing keeps writing into a folder that is about to be deleted
        if p.poll() is None:
            p.kill()
            p.wait()
    said = "".join(tail)
    if disk_full(said):
        return no_space()
    if re.search(r"connection|timed? ?out|getaddrinfo|name resolution|proxy|ssl|incomplete|hash|wheel .*is invalid|not a zip file", said, re.I):
        return T("the libraries couldn't be downloaded: no connection to pypi.org, or it was cut off",
                 "library tidak bisa diunduh: tidak tersambung ke pypi.org, atau koneksinya terputus")
    return T("pip couldn't install the libraries (its message is above)", "pip tidak bisa memasang library (pesannya di atas)")


def libraries_newest(venv: Path) -> bool:
    """pip would change nothing in here. Also when there is no connection but everything this version needs is there. False when
    that can't be found out (a pip from before 23.0)."""
    try:
        r = subprocess.run([str(venv_python(venv)), "-m", "pip", "install", "-q", "--disable-pip-version-check", "--prefer-binary", "--retries", "1",
                            "--dry-run", "--report", "-", "-U", *REQUIREMENTS], capture_output=True, timeout=120)
        newest = r.returncode == 0 and json.loads(r.stdout)["install"] == []
        if newest and re.search(rb"connection|timed out", r.stderr, re.I):
            _say("!", T("pypi.org can't be reached, so newer libraries couldn't be looked for. The ones that are installed fit this version.",
                        "pypi.org tidak bisa dihubungi, jadi library yang lebih baru tidak bisa dicari. Library yang terpasang cocok dengan versi ini."), "yellow")
        return newest
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


def new_venv(*want: str) -> tuple[Path, str]:
    """(a new virtualenv with the libraries `want`, ""), or (what is left of it, why it didn't work). The one in use isn't touched."""
    venv = free_venv()
    try:
        works = venv_works(VENV_DIR)
        if works and not older_python(VENV_DIR):
            clone_venv(VENV_DIR, venv)
        else:
            if os.path.lexists(VENV_DIR) and not works:
                print(T("→ The old virtualenv is unusable (Python too old / broken), making a new one …",
                        "→ Virtualenv lama tidak bisa dipakai (Python terlalu lama / rusak), membuat yang baru …"), flush=True)
            why = create_venv(venv)
            if why:
                return venv, why
        names = ", ".join(w for w in want if not w.startswith("-"))
        if names:
            print(T(f"→ Installing {names} …", f"→ Memasang {names} …"), flush=True)
        return venv, run_pip(venv, *want) if names else ""
    except OSError as e:  # shutil.Error too: a list of what couldn't be copied
        return venv, no_space() if disk_full(e) else str(e)[:300]
    except KeyboardInterrupt:  # don't leave 300 MB behind
        drop_venv(venv)
        raise


def install_deps() -> tuple[Path | None, str]:
    """(the virtualenv with the newest libraries, ""), or (None, why there isn't one). It is the one in use when nothing in it
    has to change; otherwise a new one beside it, which nothing uses yet."""
    if venv_works(VENV_DIR) and not older_python(VENV_DIR) and libraries_newest(VENV_DIR) and (not WINDOWS or launcher_ready(VENV_DIR)):
        return VENV_DIR, ""
    venv, why = new_venv("-U", *REQUIREMENTS)
    try:
        if not why and OPTIONAL_REQUIREMENTS:
            r = subprocess.run([str(venv_python(venv)), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-U",
                                "--only-binary=:all:", *OPTIONAL_REQUIREMENTS], capture_output=True, text=True)
            if r.returncode != 0:
                print(T(f"  ({', '.join(OPTIONAL_REQUIREMENTS)} skipped: no prebuilt package for Python "
                        f"{sys.version_info.major}.{sys.version_info.minor} yet. No problem, CodeBoy "
                        "works normally without it.)",
                        f"  ({', '.join(OPTIONAL_REQUIREMENTS)} dilewati: belum ada paket siap pakai untuk Python "
                        f"{sys.version_info.major}.{sys.version_info.minor} ini. Tidak masalah, CodeBoy tetap "
                        "jalan normal.)"), flush=True)
        if not why and WINDOWS:
            try:
                build_windows_launcher(venv)
            except OSError as e:
                why = no_space() if disk_full(e) else T(f"the codeboy command couldn't be made: {e}", f"perintah codeboy gagal dibuat: {e}")
    except KeyboardInterrupt:
        drop_venv(venv)
        raise
    if why:
        drop_venv(venv)
        return None, why
    return venv, ""


def app_problem(venv: Path, app: Path, engine: bool = True) -> str:
    """"" when this claude-code-mini.py runs with this virtualenv, otherwise its error. Really started, with all its code and
    libraries, and so is the Claude Code engine (engine=False: not that one)."""
    env = {**os.environ, "CCMINI_BOOTSTRAPPED": "1", "PYTHONIOENCODING": "utf-8"}  # BOOTSTRAPPED: with this virtualenv, no other
    bundled = site_packages(venv) / "claude_agent_sdk" / "_bundled" / ("claude.exe" if WINDOWS else "claude")
    for argv in ([str(venv_python(venv)), str(app), "--help"], [str(bundled), "--version"]):
        if argv[0] == str(bundled) and not (engine and bundled.is_file()):
            continue
        try:
            r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, stdin=subprocess.DEVNULL, env=env)
        except (OSError, subprocess.SubprocessError) as e:
            return str(e)
        if r.returncode != 0:
            return (r.stderr or r.stdout).strip()[-1500:] or f"{Path(argv[0]).name}: exit {r.returncode}"
    return ""


def settle(venv: Path) -> None:
    """Have the system write the new files of this virtualenv to the disk now, before anything starts to use them: after a power
    cut they could otherwise be empty. (More than one link: it was there before.)"""
    for folder, _, names in os.walk(venv):
        for name in names:
            with contextlib.suppress(OSError):
                path = os.path.join(folder, name)
                if not os.path.islink(path) and os.lstat(path).st_nlink == 1:
                    with open(path, "r+b") as f:
                        os.fsync(f.fileno())


def switch_to(app: bytes, venv: Path) -> None:
    """The last step of --setup, --update and --rollback: from here on, CodeBoy is this app file with these libraries.
    Until os.replace has put the app file in place, the old version starts, with its own libraries."""
    settle(venv)
    dst = DATA_DIR / APP_FILE
    now = dst.read_bytes() if dst.exists() else b""
    saved = saved_venvs()
    if now and not old_style(now):
        saved.setdefault(blob_sha(now), venv_of(now).name)
    if not old_style(app):
        saved.pop(blob_sha(app), None)
        saved[blob_sha(app)] = venv.name
        write_file(VENVS_FILE, (json.dumps(saved, indent=1) + "\n").encode())
    if app != now:
        write_file(dst, app)
    use_venv(venv)


def make_command(venv: Path) -> None:
    """~/.local/bin/codeboy(.exe), which starts the app with this virtualenv. OSError when it can't be written. The command from
    before the new name (up to 1.9.0) does the same, where it is there: in someone's fingers, scripts and shortcuts."""
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    commands = [LAUNCHER, *([OLD_LAUNCHER] if OLD_LAUNCHER.exists() else [])]
    app, py = DATA_DIR / APP_FILE, venv_python(venv)
    if WINDOWS:
        if not launcher_ready(venv):
            build_windows_launcher(venv)
        for command in commands:
            install_windows_launcher(venv / "Scripts" / "codeboy.exe", command)
        return
    broken = T(f'codeboy: its virtualenv is broken or missing. '
               f'Run the installer again or: python3 \\"{app}\\" --setup',
               f'codeboy: virtualenv-nya rusak atau hilang. '
               f'Jalankan lagi installer atau: python3 \\"{app}\\" --setup')
    for command in commands:
        write_file(command, (f'#!/bin/sh\nexport CCMINI_LAUNCHER=1\n'
                             f'[ -x "{py}" ] || {{ echo "{broken}" >&2; exit 1; }}\n'
                             f'exec "{py}" "{app}" "$@"\n').encode(), 0o755)
