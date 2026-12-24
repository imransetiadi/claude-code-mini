
# ---------- aplikasi desktop: ikon yang bisa diklik (macOS, Linux, Windows) ----------
# --setup (dan installer) memasang ikon yang menjalankan `codeboy --app`:
#   macOS   ~/Applications/CodeBoy.app: pilih folder (atau seret folder ke ikonnya), pilih Terminal/GUI,
#           lalu Terminal dibuka. Applet AppleScript dari osacompile (selalu ada di macOS), ikonnya diganti.
#   Linux   ~/.local/share/applications/codeboy.desktop (menu aplikasi; Terminal=true, aksi "GUI" lewat
#           klik kanan). Hanya kalau ada desktop (bukan server lewat SSH).
#   Windows shortcut di Start Menu (biasa + GUI) dan Desktop yang menjalankan codeboy.exe --app.
# --app tanpa folder: jendela pilih folder (macOS osascript, Linux zenity/kdialog, Windows tkinter/PowerShell),
# atau ditanya di terminal kalau tidak ada. Kalau berhenti karena error, jendela terminal ditahan sampai Enter.
# CCMINI_NO_APP=1 melewati pemasangan ikon; --remove-app menghapusnya.
APP_NAME = "CodeBoy"
APP_ID = "local.codeboy.app"
MAC_APP = Path.home() / "Applications" / f"{APP_NAME}.app"
LINUX_APPS = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications"
LINUX_DESKTOP = LINUX_APPS / "codeboy.desktop"
OLD_NAME, OLD_ID = "Claude Code Mini", "local.claude-code-mini.app"  # up to 1.9.0; remove_old_icons() clears those away
APP_ICON_DIR = DATA_DIR / "icons"
WINDOW_FILE = DATA_DIR / "window.json"  # written by the desktop app (desktop/main.js): where it is


def window_app() -> Path | None:
    """The desktop app with its own window, when that is installed. It has its own icon, so --setup makes none."""
    app = read_settings(WINDOW_FILE)[0].get("app")
    return Path(app) if isinstance(app, str) and app and Path(app).exists() else None


def _icon_bytes(size: int) -> bytes:
    import base64

    return base64.b64decode(APP_ICONS[size])


def icns_bytes() -> bytes:
    """File .icns berisi PNG: ic08/ic13 (256 = 128@2x), ic09/ic14 (512 = 256@2x). Ukuran kecil diturunkan macOS."""
    import struct

    p256, p512 = _icon_bytes(256), _icon_bytes(512)
    body = b"".join(kind + struct.pack(">I", len(data) + 8) + data
                    for kind, data in ((b"ic08", p256), (b"ic13", p256), (b"ic09", p512), (b"ic14", p512)))
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def ico_bytes() -> bytes:
    """File .ico berisi PNG (didukung sejak Windows Vista). Ukuran kecil punya gambar sendiri, supaya tetap jelas di taskbar."""
    import struct

    pictures = {size: _icon_bytes(size) for size in (16, 20, 24, 32, 48, 256)}
    at, head, body = 6 + 16 * len(pictures), struct.pack("<HHH", 0, 1, len(pictures)), b""
    for size, png in pictures.items():
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), at + len(body))
        body += png
    return head + body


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
    prompt = q(T("Pick the project folder for CodeBoy:", "Pilih folder proyek untuk CodeBoy:"))
    ask = f'({q(T("Open ", "Buka "))} & p & {q(T(" in:", " pakai:"))})'
    return f"""-- Dibuat oleh `codeboy --setup`; dibuat ulang setiap --setup (perubahan manual akan hilang).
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


def _ours_mac(app: Path, bundle: str = APP_ID) -> bool:
    import plistlib

    try:
        with open(app / "Contents" / "Info.plist", "rb") as f:
            return plistlib.load(f).get("CFBundleIdentifier") == bundle
    except (OSError, ValueError):
        return False


def install_mac_app(launcher: Path = LAUNCHER, dest: Path = MAC_APP) -> list[Path]:
    import plistlib
    import tempfile

    if dest.exists() and not _ours_mac(dest):
        raise OSError(T(f"{dest} already exists and wasn't made by CodeBoy",
                        f"{dest} sudah ada dan bukan buatan CodeBoy"))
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
                    NSAppleEventsUsageDescription=T("CodeBoy runs in the Terminal app and has to open it.",
                                                    "CodeBoy berjalan di aplikasi Terminal, jadi perlu membukanya."))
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
        "Comment=" + T("A coding assistant on your own API key: pick a project folder and start",
                       "Asisten koding dengan API key-mu sendiri: pilih folder proyek lalu mulai"),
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
    icon = icon_dir / "codeboy.png"
    _write_atomic(icon, _icon_bytes(512))
    _write_atomic(entry, linux_desktop_entry(launcher, icon).encode("utf-8"), 0o755)  # +x: "trusted" di GNOME
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(entry.parent)], capture_output=True)
    return [entry]


def _powershell(script: str, env: dict[str, str] | None = None,
                timeout: float | None = 60) -> subprocess.CompletedProcess[str]:
    """Jalankan script PowerShell. Terlalu lama = returncode 1 (bukan exception). timeout=None untuk jendela yang
    menunggu user."""
    import base64

    enc = base64.b64encode(("[Console]::OutputEncoding = [Text.Encoding]::UTF8\n" + script).encode("utf-16-le"))
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc.decode()]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env={**os.environ, **(env or {})}, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 1, "", T("PowerShell took too long", "PowerShell terlalu lama"))


def win_start_menu() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def win_shortcuts(name: str = APP_NAME) -> list[tuple[Path, str]]:
    """(file .lnk, argumen). Desktop dicari lewat PowerShell (bisa dialihkan ke OneDrive)."""
    menu = win_start_menu()
    out = [(menu / f"{name}.lnk", "--app"), (menu / f"{name} (GUI).lnk", "--app --gui")]
    r = _powershell("[Environment]::GetFolderPath('Desktop')")
    desk = r.stdout.strip()
    if r.returncode == 0 and desk and os.environ.get("CCMINI_NO_DESKTOP_ICON") != "1":
        out.append((Path(desk) / f"{name}.lnk", "--app"))
    return out


def win_icon_file(icon_dir: Path = APP_ICON_DIR) -> Path:
    """Tulis file .ico dan kembalikan path-nya. Namanya ikut isi ikon: Windows menyimpan gambar ikon per path, jadi
    logo baru di path lama tetap tampil dengan gambar lama. File .ico lama ikut ditimpa (tidak dihapus), supaya
    shortcut yang disalin user sendiri (misalnya yang disematkan di taskbar) tetap punya ikon."""
    import hashlib

    data = ico_bytes()
    icon = icon_dir / f"codeboy-{hashlib.sha1(data).hexdigest()[:8]}.ico"
    for path in {icon, icon_dir / "codeboy.ico", *icon_dir.glob("codeboy-*.ico"), *icon_dir.glob("claude-code-mini*.ico")}:
        try:
            _write_atomic(path, data)
        except OSError:
            if path == icon:
                raise
    return icon


def install_windows_app(launcher: Path = LAUNCHER) -> list[Path]:
    icon = win_icon_file()
    made = []
    for lnk, args in win_shortcuts():
        lnk.parent.mkdir(parents=True, exist_ok=True)
        r = _powershell("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:CCM_LNK)\n"
                        "$s.TargetPath = $env:CCM_TARGET; $s.Arguments = $env:CCM_ARGS\n"
                        "$s.IconLocation = $env:CCM_ICON + ',0'; $s.WorkingDirectory = $env:USERPROFILE\n"
                        "$s.Description = $env:CCM_DESC; $s.Save()",
                        {"CCM_LNK": str(lnk), "CCM_TARGET": str(launcher), "CCM_ARGS": args, "CCM_ICON": str(icon),
                         "CCM_DESC": T("A coding assistant on your own API key", "Asisten koding dengan API key-mu sendiri")})
        if r.returncode != 0 or not lnk.exists():
            raise OSError(T(f"couldn't create {lnk}: ", f"gagal membuat {lnk}: ") + (r.stderr or r.stdout).strip()[:300])
        made.append(lnk)
    return made


def remove_old_icons() -> None:
    """The icons that --setup made under the app's first name: the new ones have taken their place."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        if WINDOWS:
            if (win_start_menu() / f"{OLD_NAME}.lnk").exists():
                for lnk, _ in win_shortcuts(OLD_NAME):
                    lnk.unlink(missing_ok=True)
        elif sys.platform == "darwin":
            old = MAC_APP.with_name(f"{OLD_NAME}.app")
            if _ours_mac(old, OLD_ID):
                shutil.rmtree(old)
        else:
            LINUX_DESKTOP.with_name("claude-code-mini.desktop").unlink(missing_ok=True)
            (APP_ICON_DIR / "claude-code-mini.png").unlink(missing_ok=True)


def install_desktop_app() -> list[Path] | None:
    """Pasang ikon aplikasi untuk OS ini. None = dilewati (CCMINI_NO_APP=1 atau Linux tanpa desktop)."""
    if os.environ.get("CCMINI_NO_APP") == "1" or window_app():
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
    window = window_app()
    if window:
        return [window]
    if WINDOWS:
        menu = win_start_menu()
        return [p for p in (menu / f"{APP_NAME}.lnk", menu / f"{APP_NAME} (GUI).lnk") if p.exists()]
    if sys.platform == "darwin":
        return [MAC_APP] if _ours_mac(MAC_APP) else []
    return [LINUX_DESKTOP] if LINUX_DESKTOP.exists() else []


def remove_desktop_app() -> None:
    """--remove-app: hapus ikon aplikasi (perintah codeboy tetap ada)."""
    setup_windows_console()
    window = window_app()
    if window:
        _say("!", T(f"The icon belongs to the desktop app ({window}). Uninstall that like any other program.",
                    f"Ikon ini milik aplikasi desktop ({window}). Copot seperti program lain."), "yellow")
        sys.exit(1)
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
    remove_old_icons()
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


def sharp_windows() -> None:
    """Windows at 125%, 150%, … scaling: without this, windows of this process are drawn small and then enlarged like a
    picture, so they look blurry. Only has an effect before the first window."""
    import ctypes

    with contextlib.suppress(AttributeError, OSError):
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]


def pick_folder_native(start: Path) -> Path | None:
    """Jendela pilih folder bawaan OS. None = dibatalkan; NotImplementedError = tidak ada jendela yang bisa dipakai."""
    title = T("Pick the project folder for CodeBoy", "Pilih folder proyek untuk CodeBoy")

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
                            {"CCM_TITLE": title, "CCM_START": str(start)}, timeout=None)  # memilih folder boleh lama
            if r.returncode != 0:
                raise NotImplementedError from None
            return Path(r.stdout.strip()) if r.stdout.strip() else None
        sharp_windows()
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
    try:
        bootstrap()
    except BrokenPipeError:  # codeboy --doctor | head
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())  # or Python complains once more when it exits
        sys.exit(1)
