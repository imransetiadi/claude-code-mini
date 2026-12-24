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
        self.refused: set[str] = set()  # tool_use_id of the steps you said no to: their "error" is no news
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
        self.btw_tasks: set[asyncio.Task] = set()  # /btw questions still being answered
        self.catchup_seen: dict[str, float] = {}  # /catchup: when each other GUI conversation was last reported
        self.catchup_since = time.monotonic()  # /catchup: background tasks that finished after this
        self.last_activity = 0.0  # time.time() of the last finished turn (/catchup in other conversations)
        self.was_connected = False  # a Claude process has run in this conversation (GuiApp.stops_everything)
        self.stuck, self.stuck_n = "", 0  # GUI: why this conversation stopped, until it is reopened (GuiApp.slot_stuck)
        self.budget_reason = ""  # a /budget limit stopped or refused work in this run (--output-format json)
        self.budget_step = asyncio.Event()  # Claude finished a step: look at the cost now (budget_watch)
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
        # prompt cache notice (jcode): end of the previous API turn in this process, first call's usage of this turn
        self.cache_prev_end = 0.0
        self.cache_first: dict[str, Any] | None = None
        self.cache_expected = False  # /compact or a model switch: a cold cache is expected, no notice
        self.cache_model = self.args.model
        self.edit_pending: dict[str, tuple[str, dict[str, Any], str | None, str]] = {}  # tool id -> edit in progress

    def reset(self) -> None:
        """Mulai percakapan baru dari nol (awal script, /clear, /resume)."""
        self.tool_names: dict[str, str] = {}
        self.cost_base = 0.0  # biaya dari proses sebelumnya (sebelum auto-recovery / /resume)
        self.cost_live = 0.0  # what the running turn has cost so far (budget_watch); part of cost_proc once it ends
        self.cost_proc = 0.0  # pengeluaran proses yang sedang jalan (total_cost_usd - cost_offset, kumulatif)
        self.header_shown = False
        self.session_id: str | None = None
        self.failures = 0
        self.checkpoints: list[tuple[str, str]] = []  # (uuid pesan user, isi prompt) untuk /rewind
        self.ctx_pct: float | None = None
        self.goal: Goal | None = None  # goal aktif (/goal); hilang saat /clear & /resume, tetap saat sambung ulang
        self.last_goal: Goal | None = None
        self.plan_file: str | None = None  # file rencana yang terakhir ditulis Claude di plan mode (~/.claude/plans/…)
        self.todos: list[dict[str, Any]] = []  # Claude's plan (59_plan.py), shown in the GUI and used by /poke
        self.poke_sig: tuple | None = None  # unfinished todos at the last nudge: never nudge twice for the same list
        self.poke_count = 0  # nudges since the user's last message
        self.edit_stats: dict[str, Any] = {"add": 0, "del": 0, "files": set()}  # lines changed by Claude's file tools
        self.token_stats = {"in": 0, "out": 0, "cache": 0}  # this conversation's tokens (in = new + cache read + written)
        self.read_paths: dict[str, float] = {}  # files Claude read in this conversation (conflict notices in the GUI)
        self.first_prompt = ""  # first message, as a name for this conversation in /catchup and conflict notices

    def on_reconnect(self) -> None:
        """Proses baru setelah error (atau CLI me-reset hitungannya): biaya proses lama disimpan, hitungan baru dari 0."""
        self.cost_base += self.cost_proc
        self.cost_proc = self.cost_live = 0.0
        self.cost_offset = 0.0
        self.cost_seen = False

    @property
    def cost_total(self) -> float:
        return self.cost_base + self.cost_proc

    def turn_usage(self, usage: Any) -> dict[str, int]:
        """Token giliran ini (mesin melaporkan usage per giliran, tidak kumulatif seperti total_cost_usd), sebagai
        bilangan bulat; angka yang tidak terbaca = 0."""
        keys = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        now = {}
        for k in keys:
            try:
                now[k] = int((usage or {}).get(k) or 0)
            except (TypeError, ValueError, AttributeError):
                now[k] = 0
        return now

    def bell(self, kind: str = "done") -> None:
        """Bunyi bel terminal (Claude selesai / menunggu jawaban) kalau gilirannya sudah lama: kemungkinan user
        sedang di jendela lain. Hanya di terminal interaktif; matikan dengan CCMINI_NO_BELL=1. Notifikasi ponsel
        (/notify) ikut dikirim dari sini, juga di GUI dan mode -p."""
        long_turn = time.monotonic() - getattr(self, "turn_start", time.monotonic()) >= BELL_AFTER
        if kind == "ask":
            phone_notify(self, "ask", T("Claude needs your answer.", "Claude butuh jawabanmu."))
        elif long_turn:
            dur = fmt_dur(time.monotonic() - self.turn_start)
            phone_notify(self, "done", T(f"Claude finished after {dur} · session ${self.cost_total:.2f}",
                                         f"Claude selesai setelah {dur} · sesi ${self.cost_total:.2f}"))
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
        self.budget_stop = ""  # this turn was stopped because a /budget limit is used up: the explanation
        self.stopping = False  # Esc / Ctrl+C sudah ditekan untuk giliran ini
        self.waiting_bg = False
        self.turn_checks = 0  # cek goal (penolakan pemeriksa) di giliran ini
        self.turn_capped = False  # batas Stop hook tercapai di giliran ini
        self.goal_note = ""  # teks spinner sementara, mis. "pemeriksa menilai goal…"
        self.last_result: ResultMessage | None = None
        self.api_error: tuple[str, str] | None = None  # (jenis, teks) error API terakhir di giliran ini
        self.retrying: tuple[int, int, float, str] | None = None  # the engine waits to call the API again (on_api_retry)
        self.retry_noted = False  # this turn's "trying again" line has been printed
        self.limit_event: LimitHit | None = None  # rate_limit_event "rejected"
        self.limit_hit: LimitHit | None = None  # giliran ini berhenti karena limit
        # (goal.paused sengaja TIDAK di-reset di sini: giliran "/goal" (status) harus tetap melihatnya;
        #  jeda dicabut di classify() begitu prompt user benar-benar diproses Claude)

    def turn_stats(self) -> list[str]:
        """How long the turn has been running and what Claude has written so far: ["13s", "↓ 1.2k tokens"]."""
        bits = [fmt_dur(time.monotonic() - self.turn_start)]
        tokens = sum(list(self.out_tokens.values()))
        if tokens:
            bits.append(T(f"↓ {fmt_tokens(tokens)} tokens", f"↓ {fmt_tokens(tokens)} token"))
        return bits

    def status_text(self) -> Text:
        bits = self.turn_stats()
        if self.goal:
            bits.append(self.goal_note or T(f"🎯 goal · {self.goal.checks} check{'' if self.goal.checks == 1 else 's'}", f"🎯 goal · {self.goal.checks} cek"))
        bits.append(T("esc to interrupt", "esc untuk berhenti"))
        t = Text()
        if self.waiting_bg:
            n = len(self.running_bg())
            t.append(T(f"Waiting for {many(n, 'background task')} to finish…", f"Menunggu {n} tugas background selesai…") if n
                     else T("Waiting for Claude to respond…", "Menunggu Claude menanggapi…"), style="cyan")
        else:
            retry = self.retry_text()
            t.append(retry or f"{self.verb}…", style="yellow" if retry else "cyan")
            agent = self.active_fg_agent()
            if retry:
                pass  # what Claude was doing matters less than why nothing happens
            elif agent:  # sub-agent foreground sedang bekerja -> tampilkan progresnya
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
        """The line under the prompt. In a narrow terminal the parts that matter least go, whole, instead of cutting the end off."""
        mode, parts = self.args.mode, []  # (text, style, when it goes: 1 first, 0 = stays)
        parts.append(("  " + MODE_LABEL.get(mode, mode), "bold red" if mode == "bypassPermissions" else "magenta", 0))
        if mode in MODE_CYCLE:
            parts.append((" (shift+tab)", "dim", 2))
        vim = vim_insert_mode()
        if vim is not None:
            parts.append(("  ·  " + ("-- INSERT --" if vim else "-- NORMAL --"), "green" if vim else "bold yellow", 0))
        parts.append(("  ·  " + self.args.model.replace("claude-", ""), "dim", 5))
        if self.args.effort:
            parts.append((f" · effort {self.args.effort}", "dim", 4))
        if self.ctx_pct is not None:
            parts.append((T(f" · context {self.ctx_pct:.0f}%", f" · konteks {self.ctx_pct:.0f}%"), "dim", 0))
        parts.append((f" · ${self.cost_total:.4f}", "dim", 0))
        g = self.goal
        if g:
            dur = fmt_dur(time.monotonic() - g.set_at)
            parts.append((T(f"  ·  🎯 goal · {dur} · {many(g.checks, 'check')}", f"  ·  🎯 goal · {dur} · {g.checks} cek")
                          + (" ⏸" if g.paused else ""), "yellow" if g.paused else "cyan", 0))
            parts.append((" (/goal)", "dim", 3))
        runs = [r for r in PARALLEL_RUNS if r.proc.poll() is None]
        if runs:
            parts.append((T(f"  ·  ⧉ {len(runs)} parallel", f"  ·  ⧉ {len(runs)} paralel"), "cyan", 0))
            parts.append((" (/paralel)", "dim", 3))
        n = len(self.running_bg())
        if n:
            parts.append((f"  ·  ⧗ {n} background", "yellow", 0))
            parts.append((" (/tasks)", "dim", 3))
        elif not g:
            parts.append((T(" · ? for help", " · ? untuk bantuan"), "dim", 1))
        if self.ci_status:
            parts.append((f"  ·  CI {self.ci_status}", "red" if ("gagal" in self.ci_status or "failed" in self.ci_status) else "cyan", 0))
        if self.limit_at:
            parts.append((f"  ·  ⏸ {self.limit_label()}", "yellow", 0))
            parts.append((" (/limit)", "dim", 3))
        badge = self.git_badge()
        if badge:
            parts.append((f"  ·  {badge}", "green" if "±" not in badge else "yellow", 0))
        width = max(shutil.get_terminal_size().columns - 1, 20)
        for step in range(1, 6):
            if sum(cell_len(text) for text, _, _ in parts) <= width:
                break
            parts = [p for p in parts if p[2] != step]
        return Text.assemble(*((text, style) for text, style, _ in parts))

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
                lines.append(Text(f"  {self.auto_text()}", style="cyan"))
            lines += self.queue_rows()
            lines += self.task_rows(width)
            for line in lines:
                line.truncate(width, overflow="ellipsis")
            return ANSI(to_ansi(Text("\n").join(lines), width + 1))
        except Exception:
            return ""

    def auto_text(self) -> str:
        """The status line while Claude works on its own (a background task finished, a goal goes on)."""
        dur = fmt_dur(time.monotonic() - self.auto_start)
        what = self.retry_text() or T("✻ Claude is responding to a background task…", "✻ Claude menanggapi tugas background…")
        return f"{what} ({dur} · {T('esc to interrupt', 'esc untuk berhenti')})"

    def cycle_mode(self) -> None:
        """Shift+Tab: default -> acceptEdits -> plan (dari mode lain balik ke default)."""
        cur = self.args.mode
        new = MODE_CYCLE[(MODE_CYCLE.index(cur) + 1) % len(MODE_CYCLE)] if cur in MODE_CYCLE else "default"
        self.args.mode = new
        remember_choice(self, "mode", new)
        if self.client:
            asyncio.ensure_future(self.push_mode(new, cur))

    async def push_mode(self, mode: str, before: str) -> None:
        """Tell the engine about a new permission mode. When it doesn't take it, the screen must not keep showing it."""
        try:
            await self.client.set_permission_mode(mode)  # type: ignore[union-attr]
        except Exception as e:
            if self.args.mode == mode:
                self.args.mode = before
            await self.say(T(f"[red]✗ Couldn't switch the mode to {mode}; it is still {before}: {rich_escape(str(e) or type(e).__name__)}[/]",
                             f"[red]✗ Mode tidak bisa diganti ke {mode}; masih {before}: {rich_escape(str(e) or type(e).__name__)}[/]"))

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

    def working(self) -> bool:
        """busy() as the GUI shows it: the short goal check (e.g. right after opening an old conversation) isn't Claude
        working. It must not announce "Claude is done", nor make a click on another conversation open it in parallel."""
        checking = self.fg_active and self.quiet_turn and getattr(self, "shell_proc", None) is None
        return (self.busy() and not checking) or self.auto_running()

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
                    desc = rich_escape(clip(oneline(t.desc), 60))
                    console.print(T(f"[yellow]⏹ Stopping #{t.num} {desc}…[/]", f"[yellow]⏹ Menghentikan #{t.num} {desc}…[/]"))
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
                    remember_choice(self, "mode", arg)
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
            err = rich_escape(str(e) or type(e).__name__)
            self.note(T(f"[red]✗ {rich_escape(name)} failed: {err}[/]", f"[red]✗ {rich_escape(name)} gagal: {err}[/]"))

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
            err = rich_escape(str(e) or type(e).__name__)
            self.note(T(f"[red]✗ Couldn't send the follow-up message: {err}[/]", f"[red]✗ Gagal mengirim pesan susulan: {err}[/]"))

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
        if isinstance(msg, (StreamEvent, AssistantMessage, UserMessage, ResultMessage)):
            self.retrying = None  # an answer (or the final error) came through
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
                self.cache_expected = True
                console.print(T("[dim]✻ Conversation compacted[/]", "[dim]✻ Konteks percakapan dipadatkan (compact)[/]"))
            elif msg.subtype == "notification":
                self.on_notification(msg.data)
            elif msg.subtype == "api_retry":
                self.on_api_retry(msg.data)
            return

        parent_id = getattr(msg, "parent_tool_use_id", None)
        nested = bool(parent_id)
        task = self.task_by_tool.get(parent_id) if parent_id else None
        if task is not None and task.background:  # pesan dari agent background
            self.render_bg(task, msg)
            return

        if isinstance(msg, AssistantMessage):
            failed = False
            if msg.error or getattr(msg, "model", "") == "<synthetic>":  # pesan error buatan mesin ("API Error: ...")
                text = " ".join(b.text for b in msg.content if isinstance(b, TextBlock)).strip()
                failed = bool(msg.error) or text.startswith("API Error")
                if failed:
                    self.api_error = (str(msg.error or ""), text)
                    self.spin_stop()
                    self.printed_text = True
                    console.print(Padding(Text(T("⚠ API error: ", "⚠ Error dari API: ")
                                               + (api_error_text(text) or str(msg.error)), style="red"), (0, 0, 0, 4 if nested else 0)))
            usage = getattr(msg, "usage", None) or {}
            if usage.get("output_tokens"):
                key = getattr(msg, "message_id", None) or str(id(msg))
                self.out_tokens[key] = usage["output_tokens"]
            if not nested and self.cache_first is None and ("cache_read_input_tokens" in usage
                                                            or "cache_creation_input_tokens" in usage):
                self.cache_first = dict(usage)  # the turn's first API call: was the prompt cache still warm?
            if self.goal and not nested and getattr(msg, "stop_reason", None) == "end_turn":
                self.goal_note = T("🎯 checker is evaluating the goal…", "🎯 pemeriksa menilai goal…")  # Claude selesai bicara -> Stop hook (pemeriksa) jalan
            for b in msg.content:
                if isinstance(b, TextBlock) and b.text.strip():
                    if failed:
                        continue  # shown above: it isn't Claude's answer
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
                    note_tool_use(self, b.name, b.id, b.input or {}, nested)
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
                    note_tool_result(self, b.tool_use_id, bool(b.is_error),
                                     getattr(msg, "tool_use_result", None) if len(results) == 1 else None)
                    name = self.tool_names.get(b.tool_use_id, "")
                    if name in PLAN_TOOLS and not nested:
                        plan_result(self, name, b.tool_use_id, self.result_text(b), bool(b.is_error))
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

    # ---------- the API can't be reached or is overloaded: the engine tries again by itself ----------
    def on_api_retry(self, data: dict[str, Any]) -> None:
        """A call to the API failed and the engine tries again after a pause. All attempts together take minutes, so the
        status line says what is going on, and from the third attempt on a line stays in the conversation."""
        def num(key: str) -> int:
            try:
                return max(int(data.get(key) or 0), 0)
            except (TypeError, ValueError):
                return 0

        n, most, status = num("attempt"), num("max_retries"), num("error_status")
        kind = str(data.get("error") or "")
        if status == 429 or kind == "rate_limit":
            why = T("The Claude API is limiting requests", "API Claude sedang membatasi permintaan")
        elif status == 529:
            why = T("The Claude API is overloaded", "API Claude sedang penuh")
        elif status:
            why = T(f"The Claude API reports an error ({status})", f"API Claude melaporkan error ({status})")
        else:
            why = T("Can't reach the Claude API", "API Claude tidak bisa dihubungi")
        LOG.warning("API: percobaan ulang %s/%s · status %s · %s", n, most, status or "-", kind)
        self.retrying = (n, most, time.monotonic() + num("retry_delay_ms") / 1000, why)
        if n >= RETRY_NOTE_FROM and not self.retry_noted:
            self.retry_noted = True
            self.spin_stop()
            console.print(T(f"[yellow]⚠ {why}.[/] [dim]Claude keeps trying for a few minutes"
                            + ("" if status else "; check your internet connection or proxy") + ".[/]",
                            f"[yellow]⚠ {why}.[/] [dim]Claude terus mencoba selama beberapa menit"
                            + ("" if status else "; cek koneksi internet atau proxy-mu") + ".[/]"))
            self.spin_start(self.current_tool)

    def retry_text(self) -> str:
        """For the status line while the engine waits to call the API again; "" when it isn't."""
        if self.retrying is None:
            return ""
        n, most, at, why = self.retrying
        left = at - time.monotonic()
        if left < -RETRY_CALL:  # the call has been running for a while: it got through, Claude is just thinking
            return ""
        when = T(f"in {fmt_dur(left)}", f"dalam {fmt_dur(left)}") if left >= 1 else T("now", "sekarang")
        return T(f"⚠ {why} · trying again {when} ({n} of {most})", f"⚠ {why} · dicoba lagi {when} ({n} dari {most})")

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
            self.limit_event = LimitHit(float(reset), kind) if reset else LimitHit(time.time() + LIMIT_DEFAULT_WAIT, kind, guess=True)
        elif status == "allowed_warning" and reset and float(reset) != self.limit_warned:
            self.limit_warned = float(reset)
            used = getattr(info, "utilization", None)
            pct = T(f" ({used * 100:.0f}% used)", f" ({used * 100:.0f}% terpakai)") if isinstance(used, (int, float)) else ""
            console.print(T(f"[yellow]⚠ Approaching the {kind}{pct}[/] [dim]· resets {fmt_clock(float(reset))} · "
                            f"if hit: {LIMIT_MODES[self.limit_mode]} (/limit)[/]",
                            f"[yellow]⚠ Mendekati {kind}{pct}[/] [dim]· reset {fmt_clock(float(reset))} · "
                            f"kalau kena: {LIMIT_MODES[self.limit_mode]} (/limit)[/]"))

    def show_next_step(self, msg: ResultMessage, limited: bool) -> None:
        """After a turn that failed because of the API: what the user can do about it, when that is known."""
        kind, text = self.api_error or ("", "")
        text = f"{msg.result or ''}\n{text}"
        hint = limit_hint(text) if limited else api_error_hint(text, kind)
        if hint:
            console.print(f"[yellow]→ {rich_escape(hint)}[/]")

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
        phone_notify(self, "event", text)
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
        self.budget_stop = ""
        self.api_error = None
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
        if isinstance(msg, AssistantMessage):
            self.budget_step.set()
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
        model, mode, n = data.get("model", "?"), data.get("permissionMode", "?"), len(data.get("tools", []))
        self.connected_note(T(f"Connected · model [bold]{model}[/bold] · mode {mode} · auth: {source} · {n} tools available",
                              f"Terhubung · model [bold]{model}[/bold] · mode {mode} · auth: {source} · {n} tool tersedia"))
        tools = data.get("tools") or []
        if "PowerShell" in tools and "Bash" not in tools:  # Windows tanpa Git Bash
            console.print(T("[dim]  Commands run through PowerShell (Git Bash not found · "
                            "install Git for Windows to use Bash: winget install -e --id Git.Git)[/]",
                            "[dim]  Command dijalankan lewat PowerShell (Git Bash tidak ditemukan · "
                            "pasang Git for Windows untuk memakai Bash: winget install -e --id Git.Git)[/]"))

    def connected_note(self, markup: str) -> None:
        console.print(f"[dim]✓ {markup}[/]")

    def turn_line(self, head: str, stats: list[str]) -> None:
        """ "✓ Done  ·  3 steps · 8.2s · … · cost: $0.02 · session total: $0.11". In a terminal it stays one line where that is
        possible: the session's total goes first (the toolbar shows it too), what doesn't fit then starts on a new line."""
        if getattr(self, "gui", False) or not console.is_terminal:
            if head:
                console.print(head, end="", soft_wrap=True)
            console.print(f"[dim]  ·  {' · '.join(stats)}[/]", soft_wrap=True)
            return
        used = Text.from_markup(head).cell_len + 5
        if self.prompt.interactive and used + cell_len(" · ".join(stats)) > console.width:
            stats = stats[:-1]
        rows, room = [""], console.width - used
        for part in stats:
            more = (" · " if rows[-1] else "") + part
            if rows[-1] and cell_len(rows[-1] + more) > room:
                rows, room, more = [*rows, ""], console.width - 5, part
            rows[-1] += more
        console.print((head + "[dim]  ·  " if head else "[dim]  ·  ") + "\n     ".join(rows) + "[/]", soft_wrap=True)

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
        self.cost_proc, self.cost_live = max(spent, self.cost_proc), 0.0
        usage_now = self.turn_usage(msg.usage)
        log_cost(turn_cost, self.args.model, self.repo, usage_now)
        tokens_in = add_turn_tokens(self, usage_now)
        check_cache(self, msg)
        if msg.num_turns:
            self.last_activity = time.time()
        budget_after_turn(self)
        if self.budget_stop:
            self.budget_stop = budget_over() or self.budget_stop  # with what the turn cost in the end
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
        tokens = (f" · ↑ {fmt_tokens(tokens_in)}" if tokens_in else "") + (
            T(f" · ↓ {fmt_tokens(usage['output_tokens'])} tokens", f" · ↓ {fmt_tokens(usage['output_tokens'])} token")
            if usage.get("output_tokens") else "")
        checks = T(f" · 🎯 {self.turn_checks} check{'' if self.turn_checks == 1 else 's'}", f" · 🎯 {self.turn_checks} cek") if self.turn_checks else ""
        stats = [T(many(msg.num_turns, "step"), f"{msg.num_turns} langkah"),
                 T(f"{msg.duration_ms / 1000:.1f}s", f"{msg.duration_ms / 1000:.1f} detik"),
                 *(x for x in (tokens + checks).split(" · ") if x),
                 T(f"cost: ${turn_cost:.4f}", f"biaya: ${turn_cost:.4f}"),
                 T(f"session total: ${self.cost_total:.4f}", f"total sesi: ${self.cost_total:.4f}")]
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
            failed = limited = False
            if self.budget_stop:
                self.auto_failed = True
                head = T("[red]✗ Auto-response stopped: spending limit used up[/]",
                         "[red]✗ Respons otomatis dihentikan: batas biaya habis[/]")
            elif self.auto_interrupted:
                head = T("[yellow]⏹ Auto-response interrupted[/]", "[yellow]⏹ Respons otomatis dihentikan[/]")
            elif msg.is_error or msg.subtype != "success":
                why = stop_word(msg)
                head = T(f"[red]✗ Auto-response stopped ({why})[/]", f"[red]✗ Respons otomatis berhenti ({why})[/]")
                self.auto_failed = failed = True
                limited = self.note_limit(msg)
            else:
                head = T("[green]✓ Auto-response done[/]", "[green]✓ Respons otomatis selesai[/]")
            self.turn_line(head, stats)
            if failed:
                self.show_next_step(msg, limited)
            if g:  # tidak bisa tanya Claude Code dari sini (jalur pembaca pesan) -> simpulkan dari alurnya
                if self.auto_interrupted or msg.is_error or msg.subtype != "success":
                    g.paused, g.pause_cause = True, (stop_cause(self) if self.auto_interrupted else "error")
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
                self.turn_line(T("[green]✓ Done[/]", "[green]✓ Selesai[/]"), stats)
            return  # jawaban seketika (/goal status, dll): tanpa "✓ Selesai · 0 langkah"
        failed = limited = False
        head = ""  # empty: that line is printed already
        if self.interrupted and self.perm_unanswerable:
            head = T("[yellow]⏹ Turn stopped: a permission couldn't be asked (no terminal)[/]",
                     "[yellow]⏹ Giliran dihentikan: ada izin yang tidak bisa ditanyakan (tanpa terminal)[/]")
        elif self.budget_stop:
            console.print(f"[red]✗ {T('Stopped:', 'Berhenti:')} {rich_escape(self.budget_stop)}[/]")
        elif self.interrupted and self.sent_pending:  # pesan susulan menunggu: Claude Code lanjut ke pesan itu
            head = T("[yellow]⏹ Interrupted by user[/] [dim]· moving on to the follow-up message[/]",
                     "[yellow]⏹ Dihentikan oleh user[/] [dim]· lanjut ke pesan susulan[/]")
        elif self.interrupted:
            head = T("[yellow]⏹ Interrupted by user[/] [dim]· type new instructions, or 'continue'[/]",
                     "[yellow]⏹ Dihentikan oleh user[/] [dim]· ketik instruksi baru, atau 'lanjutkan'[/]")
        elif msg.subtype == "error_max_budget_usd":
            console.print(T(f"[red]✗ Stopped: budget limit ${self.args.budget} reached.[/]",
                            f"[red]✗ Berhenti: batas budget ${self.args.budget} tercapai.[/]"))
        elif msg.is_error or msg.subtype != "success":
            failed, limited = True, self.note_limit(msg)
            head = T(f"[red]✗ Stopped ({'hit a usage limit' if limited else stop_word(msg)})[/]",
                     f"[red]✗ Berhenti ({'kena limit' if limited else stop_word(msg)})[/]")
        elif g and self.turn_capped:
            head = T("[yellow]⏹ Turn force-ended — goal paused[/]", "[yellow]⏹ Giliran diakhiri paksa — goal dijeda[/]")
        else:
            self.limit_streak = 0  # giliran berhasil: hitungan "lanjut otomatis tetap kena limit" mulai lagi
            # Perintah slash yang diteruskan ke Claude (mis. /compact) kadang cuma kirim hasil akhir.
            if not self.printed_text and msg.result and msg.result.strip():
                self.show_text(msg.result)
            head = T("[green]✓ Done[/]", "[green]✓ Selesai[/]")
        self.turn_line(head, stats)
        if failed:
            if msg.result and not (self.api_error and msg.result.strip() == self.api_error[1].strip()):
                console.print(f"[red]{rich_escape(clip(msg.result, 500))}[/]")
            self.show_next_step(msg, limited)
        self.bell()
        n = len(self.running_bg())
        if n:
            console.print(T(f"[yellow]⧗ {many(n, 'background task')} still running[/] [dim]— live progress below the "
                            "prompt, details: /tasks. Claude responds automatically when they finish",
                            f"[yellow]⧗ {n} tugas background masih berjalan[/] [dim]— progresnya tampil live di bawah "
                            "prompt, detail: /tasks. Claude otomatis menanggapi begitu selesai")
                          + (T(" · goal evaluation is deferred until they finish, then Claude continues automatically",
                               " · penilaian goal ditunda sampai tugas selesai, lalu Claude lanjut otomatis") if g else "")
                          + ".[/]")


