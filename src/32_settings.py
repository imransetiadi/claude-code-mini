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
            data = json.loads((USER_CLAUDE_DIR / "settings.json").read_text(encoding="utf-8-sig"))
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


