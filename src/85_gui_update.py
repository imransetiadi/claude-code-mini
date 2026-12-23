# ---------- the update from the GUI: --update in the background, then a restart that brings every conversation back ----------
RELEASE_PAGE = "https://github.com/{repo}/releases/tag/v{version}"
UPDATE_LOG = DATA_DIR / "update.log"
RESTART_REST = 3.0  # seconds without any work before a restart that waits for Claude: with a /goal the next turn starts by itself
RESTART_PORT_WAIT = 15.0  # the new process waits this long for the old one's port (the open page only knows that address)


def resting(ui: Any) -> bool:
    """Nothing in this conversation would be cut off by a restart: no turn, question, command, message on its way,
    background task or wait for the API limit."""
    return not (ui.working() or ui.busy() or ui.waiters or ui.running_bg() or ui.sent_pending or ui.prompt.queue
                or ui.btw_tasks or ui.limit_at)


class GuiUpdate:
    """The state of the update that the GUI shows in its bar: "" (nothing to say), "available", "running" (--update runs
    as its own process, so the conversations go on and closing the GUI doesn't stop it halfway), "ready" (installed;
    this process still is the old version), "waiting" (restarts when Claude is done), "restarting" or "failed"."""

    def __init__(self, app: "GuiApp"):
        self.app, self.state, self.version, self.line, self.log = app, "", "", "", ""
        self.run = secrets.token_urlsafe(9)  # this process: a page that still shows another one reloads itself
        self.task: asyncio.Task | None = None
        self.waiter: asyncio.Task | None = None
        self.mine = self.installed()[1]
        self.broken: set[str] = set()  # installed files that didn't start here (their sha): never offered for a restart

    @staticmethod
    def allowed() -> bool:
        """Only when the installed command runs: a checkout of the repository isn't what --update replaces."""
        with contextlib.suppress(OSError):
            return bool(os.environ.get("CCMINI_LAUNCHER")) and os.path.samefile(__file__, DATA_DIR / APP_FILE)
        return False

    @staticmethod
    def installed() -> tuple[str, str]:
        try:
            data = (DATA_DIR / APP_FILE).read_bytes()
        except OSError:
            return "", ""
        return app_version(data), blob_sha(data)

    def snapshot(self) -> dict[str, Any]:
        state, version = self.state, self.version
        if not state and newer_version():
            state, version = "available", newer_version()
        return {"state": state, "version": version, "current": VERSION, "line": self.line, "run": self.run, "can": self.allowed(),
                "log": self.log if state == "failed" else "",
                "url": RELEASE_PAGE.format(repo=app_repo(), version=version) if RELEASE_RE.fullmatch(version) else "",
                "waiting": self.busy_titles() if state == "waiting" else []}

    def tell(self) -> None:
        snap = self.snapshot()
        for sl in list(self.app.slots.values()):
            sl.hub.emit("update", snap)

    def set(self, state: str, **facts: Any) -> None:
        self.state = state
        for k, v in facts.items():
            setattr(self, k, v)
        self.tell()

    # --- looking for a new version ---
    def look_on_disk(self) -> bool:
        """--update may also have run in a terminal: then only the restart is left."""
        if self.state in ("", "available", "failed") and self.allowed():
            version, sha = self.installed()
            if sha and sha != self.mine and version_key(version) >= version_key(VERSION) and not self.try_new(sha):
                self.state, self.version = "ready", version
                return True
        return False

    async def watch(self) -> None:
        """At the start and then every hour: a GUI often stays open for days. GitHub is asked at most twice a day."""
        while True:
            before = self.snapshot()
            await asyncio.to_thread(check_for_update)
            await asyncio.to_thread(self.look_on_disk)
            if self.snapshot() != before:
                self.tell()
            await asyncio.sleep(3600)

    async def check(self) -> dict[str, Any]:
        """"Check for updates" in the menu: also when the automatic check is switched off (CCMINI_NO_UPDATE_CHECK)."""
        if self.state in ("running", "waiting", "restarting") or await asyncio.to_thread(self.look_on_disk):
            return {"ok": True, **self.snapshot()}
        try:
            latest = (await asyncio.to_thread(release_info, "", 15, False))["version"]
        except Exception as e:
            return {"ok": False, "error": T(f"Couldn't look for a new version: {e}", f"Versi baru tidak bisa dicek: {e}")}
        await asyncio.to_thread(remember_latest, latest)
        if version_key(latest) > version_key(VERSION):
            self.set("available", version=latest)
        elif self.state in ("available", "failed"):
            self.set("")
        return {"ok": True, **self.snapshot(), "newest": latest}

    # --- installing it ---
    def start(self) -> str:
        if self.state in ("running", "ready", "waiting", "restarting"):
            return ""
        if not self.allowed():
            return T("Only the installed claude-code-mini command can be updated from here.",
                     "Dari sini hanya perintah claude-code-mini yang terpasang yang bisa diperbarui.")
        env = {**os.environ, "CCMINI_LANG": LANG, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
        # its own process group and output file: Ctrl+C here, or a closed window, doesn't leave a half-installed version
        own: dict[str, Any] = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}  # type: ignore[attr-defined]
                               if WINDOWS else {"start_new_session": True})
        try:
            with open(os.open(UPDATE_LOG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as out:
                proc = subprocess.Popen([sys.executable, str(DATA_DIR / APP_FILE), "--update"], stdin=subprocess.DEVNULL, stdout=out,
                                        stderr=subprocess.STDOUT, cwd=DATA_DIR, env=env, **own)
        except OSError as e:
            return T(f"The update couldn't start: {e}", f"Update tidak bisa dimulai: {e}")
        LOG.info("update dari GUI dimulai")
        self.set("running", version=self.version or newer_version(), line="", log="")
        self.task = asyncio.ensure_future(self.follow(proc))
        return ""

    @staticmethod
    def output() -> list[str]:
        try:
            text = UPDATE_LOG.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        return [ln.rstrip() for ln in re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines() if ln.strip()]

    async def follow(self, proc: Any) -> None:
        while proc.poll() is None:
            await asyncio.sleep(0.4)
            line = clip(next((ln for ln in reversed(self.output()) if ln[:1] in "→✓"), "").lstrip("→✓ "), 160)
            line = re.sub(r"[<>=~!]+[\d.]+(?:,[<>=~!]+[\d.]+)*", "", line)  # "rich>=13,<16" -> "rich"
            if line != self.line:
                self.set("running", line=line)
        lines = self.output()
        version, sha = await asyncio.to_thread(self.installed)
        if proc.returncode == 0 and sha != self.mine:
            self.set("running", version=version, line=T("Trying the new version …", "Mencoba versi baru …"))
            broken = await asyncio.to_thread(self.try_new, sha)
            if broken:
                lines += [T(f"✗ Version {version} is installed, but it doesn't start on this computer:",
                            f"✗ Versi {version} terpasang, tapi tidak bisa jalan di komputer ini:"), broken,
                          T("Nothing was restarted, so you can keep working. Go back to the version you had with: claude-code-mini --rollback",
                            "Belum ada yang dimulai ulang, jadi kamu bisa lanjut bekerja. Kembali ke versi tadi dengan: claude-code-mini --rollback")]
        else:
            broken = "" if proc.returncode == 0 else "?"
        LOG.info("update dari GUI selesai: kode %s, terpasang %s", proc.returncode, version)
        if broken:
            why = next((ln for ln in reversed(lines) if ln.startswith("✗")), lines[-1] if lines else "?")
            self.set("failed", line=clip(why.lstrip("✗ "), 300), log="\n".join(lines[-40:]))
        elif sha != self.mine:
            self.set("ready", line="")
        else:  # nothing newer than this version; the libraries were checked
            self.set("", version="", line="")

    def try_new(self, sha: str) -> str:
        """"" when the installed version starts (all its libraries import), otherwise its error."""
        if sha in self.broken:
            return "?"
        try:
            r = subprocess.run([sys.executable, str(DATA_DIR / APP_FILE), "--version"], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120, stdin=subprocess.DEVNULL, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        except (OSError, subprocess.SubprocessError) as e:
            return str(e)  # perhaps only this once (a slow computer): not remembered
        if r.returncode == 0:
            return ""
        self.broken.add(sha)
        return (r.stderr or r.stdout).strip()[-1500:] or f"exit {r.returncode}"

    # --- the restart ---
    def busy_titles(self) -> list[str]:
        out = [sl.ui.slot_title or T("New conversation", "Percakapan baru") for sl in self.app.slots.values() if not resting(sl.ui)]
        return out + [T(f"parallel task #{r.num}", f"tugas paralel #{r.num}") for r in PARALLEL_RUNS if r.proc.poll() is None]

    def restart(self, now: bool) -> str:
        if self.state not in ("ready", "waiting"):
            return T("There is no new version to restart with.", "Tidak ada versi baru untuk dimulai ulang.")
        if now or not self.busy_titles():
            self.go()
        elif self.waiter is None:
            self.set("waiting")
            self.waiter = asyncio.ensure_future(self.wait())
        return ""

    def cancel(self) -> None:
        if self.waiter is not None:
            self.waiter.cancel()
            self.waiter = None
        if self.state == "waiting":
            self.set("ready")

    async def wait(self) -> None:
        rest, told = 0.0, self.busy_titles()
        while rest < RESTART_REST:
            busy = self.busy_titles()
            rest = 0.0 if busy else rest + 0.5
            if busy and busy != told:
                told = busy
                self.set("waiting")
            await asyncio.sleep(0.5)
        self.waiter = None
        self.go()

    def go(self) -> None:
        self.app.handoff = self.app.state()
        self.set("restarting")
        self.app.finish()

    async def api(self, op: str, body: dict[str, Any]) -> dict[str, Any]:
        err = ""
        if op == "check":
            return await self.check()
        if op == "start":
            err = self.start()
        elif op == "restart":
            err = self.restart(bool(body.get("now")))
        elif op == "cancel":
            self.cancel()
        return {"ok": not err, "error": err, **self.snapshot()}


def unsent_messages(ui: "WebUI") -> list[str]:
    """What the user sent while Claude was working and Claude hasn't got yet."""
    return [*(label for _, label in ui.sent_pending), *ui.prompt.queue]


def handoff_row(slot: "GuiSlot") -> dict[str, Any]:
    """What a conversation needs to go on after the restart. Messages that Claude didn't get yet go back to the message
    box; permissions given "until claude-code-mini closes" are asked again."""
    ui = slot.ui
    return {"id": slot.id, "session": ui.session_id or "", "repo": str(ui.repo), "worktree": ui.worktree, "title": ui.slot_title,
            "model": ui.args.model, "alias": ui.args.model_alias, "mode": ui.args.mode, "effort": ui.args.effort, "cost": ui.cost_total + ui.cost_live,
            "context": list(ui.pending_context), "dirs": list(ui.extra_dirs), "unsent": unsent_messages(ui), "cut": ui.working()}


def restart_args(args: argparse.Namespace, state: dict[str, Any]) -> list[str]:
    """The command line of the new process: what this run was started with, but in this folder and on this port."""
    argv = [str(state["repo"]), "--gui", "--no-browser", "--port", str(state["port"]), "--lang", LANG, "--mode", args.mode,
            "--model", args.model_alias or args.model, "--effort", args.effort or "auto", "--buffer-mb", str(args.buffer_mb)]
    for name in ("budget", "on_limit", "host"):
        if getattr(args, name, None):
            argv += ["--" + name.replace("_", "-"), str(getattr(args, name))]
    for name in getattr(args, "allow_host", None) or []:
        argv += ["--allow-host", name]
    return argv + ["--" + name.replace("_", "-") for name in ("no_guard", "user_settings", "app") if getattr(args, name, False)]


def restart_program(args: argparse.Namespace, state: dict[str, Any]) -> None:
    """The GUI has closed: the installed version takes over in this terminal, with the same address and conversations."""
    import atexit
    import tempfile

    fd, name = tempfile.mkstemp(prefix=".restart-", suffix=".json", dir=DATA_DIR)  # only this user can read it: it has the token
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f)
    argv = [sys.executable, str(DATA_DIR / APP_FILE), *restart_args(args, state)]
    env = {**{k: v for k, v in os.environ.items() if k != "CCMINI_BOOTSTRAPPED"}, "CCMINI_RESTART": name}
    LOG.info("mulai ulang sesudah update")
    atexit._run_exitfuncs()  # exec skips them: parallel tasks stop here, not when the new version closes
    sys.stdout.flush()
    sys.stderr.flush()
    if WINDOWS:  # as in _reexec_in_venv: this process stays, so the terminal keeps waiting
        signal.signal(signal.SIGINT, lambda *_: None)
        sys.exit(subprocess.call(argv, env=env))
    os.execve(argv[0], argv, env)


def take_handoff() -> dict[str, Any]:
    """What the version before the restart left for this one ({} on a normal start). Read once, then gone."""
    name = os.environ.pop("CCMINI_RESTART", "")
    for old in DATA_DIR.glob(".restart-*.json"):  # a restart that never got this far
        with contextlib.suppress(OSError):
            if str(old) != name and time.time() - old.stat().st_mtime > 600:
                old.unlink()
    if not name:
        return {}
    path = Path(name)
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        path.unlink()
    except (OSError, ValueError) as e:
        LOG.error("data mulai ulang tidak terbaca: %s", e)
        return {}
    return state if isinstance(state, dict) and isinstance(state.get("slots"), list) and state.get("token") else {}


def restore_slots(app: "GuiApp", again: dict[str, Any]) -> list["GuiSlot"]:
    """The conversations from before the restart, with the same tab ids, so every open page finds its own again."""
    app.closed_cost = float(again.get("closed_cost") or 0)
    rows = [r for r in again["slots"] if isinstance(r, dict) and Path(str(r.get("repo"))).is_dir()]
    made = []
    for row in rows:
        args = copy.copy(app.args)
        args.resume, args.cont, args.worktree_info = None, False, row.get("worktree")
        args.model, args.model_alias, args.mode, args.effort = row["model"], row.get("alias"), row["mode"], row.get("effort")
        slot = GuiSlot(app, int(str(row["id"])[1:]), args, Path(row["repo"]))
        ui = slot.ui
        ui.cost_base, ui.pending_context, ui.extra_dirs = float(row.get("cost") or 0), list(row.get("context") or []), list(row.get("dirs") or [])
        ui.was_connected = True  # an error now stops this conversation, not the whole GUI (stops_everything)
        app.slots[slot.id] = slot
        app.seq = max(app.seq, int(str(row["id"])[1:]))
        made.append((slot, row))
    app.seq = max(app.seq, int(again.get("seq") or 0))
    left = app.budget_left()
    for slot, row in made:
        if left is not None:
            slot.ui.args.budget = round(max(left, 0.01), 4)
        sid = str(row.get("session") or "")
        if sid and find_session(slot.ui.repo, sid) is None:  # stopped before Claude Code saved anything
            sid = ""
        slot.ui.session_id = sid or None  # known before the engine says it: a second restart must not lose the conversation
        slot.task = asyncio.ensure_future(app.run_slot(slot, sid or None, False, row))
    return [slot for slot, _ in made]


def after_restart(slot: "GuiSlot", row: dict[str, Any]) -> None:
    """The first lines in a conversation after the restart (called once its history is on the page)."""
    if row.get("cut"):
        console.print(T("[yellow]⏸ The restart after the update stopped Claude here.[/] [dim]Type 'continue' to carry on.[/]",
                        "[yellow]⏸ Mulai ulang sesudah update menghentikan Claude di sini.[/] [dim]Ketik 'lanjutkan' untuk meneruskan.[/]"))
    if not slot.ui.slot_title:
        slot.ui.slot_title = str(row.get("title") or "")
    if row.get("unsent"):
        slot.hub.emit("prefill", {"text": "\n\n".join(str(x) for x in row["unsent"]), "again": True})
