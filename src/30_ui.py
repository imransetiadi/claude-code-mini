class UI:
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
        self.auth_source = "(muncul setelah pesan pertama)"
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
            bits.append(f"↓ {fmt_tokens(tokens)} token")
        if self.goal:
            bits.append(self.goal_note or f"🎯 goal · {self.goal.checks} cek")
        bits.append("esc untuk berhenti")
        t = Text()
        if self.waiting_bg:
            n = len(self.running_bg())
            t.append(f"Menunggu {n} tugas background selesai…" if n else "Menunggu Claude menanggapi…", style="cyan")
        else:
            t.append(f"{self.verb}…", style="cyan")
            agent = self.active_fg_agent()
            if agent:  # sub-agent foreground sedang bekerja -> tampilkan progresnya
                t.append(f" Agent: {clip(agent.desc, 40)}", style="bold")
                prog = [f"{agent.tool_uses} tool"] if agent.tool_uses else []
                if agent.tokens:
                    prog.append(f"{fmt_tokens(agent.tokens)} token")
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
            rows.append(Text(f"    … +{len(running) - MAX_TASK_LINES} tugas background lagi · /tasks", style="dim"))
        return rows

    def footer(self) -> Text:
        mode = self.args.mode
        t = Text("  ")
        t.append(MODE_LABEL.get(mode, mode), style="bold red" if mode == "bypassPermissions" else "magenta")
        if mode in MODE_CYCLE:
            t.append(" (shift+tab)", style="dim")
        extra = [self.args.model.replace("claude-", "") + (f" · effort {self.args.effort}" if self.args.effort else "")]
        if self.ctx_pct is not None:
            extra.append(f"konteks {self.ctx_pct:.0f}%")
        extra.append(f"${self.cost_total:.4f}")
        t.append("  ·  " + " · ".join(extra), style="dim")
        g = self.goal
        if g:
            t.append(f"  ·  🎯 goal · {fmt_dur(time.monotonic() - g.set_at)} · {g.checks} cek" + (" ⏸" if g.paused else ""),
                     style="yellow" if g.paused else "cyan")
            t.append(" (/goal)", style="dim")
        runs = [r for r in PARALLEL_RUNS if r.proc.poll() is None]
        if runs:
            t.append(f"  ·  ⧉ {len(runs)} paralel", style="cyan")
            t.append(" (/paralel)", style="dim")
        n = len(self.running_bg())
        if n:
            t.append(f"  ·  ⧗ {n} background", style="yellow")
            t.append(" (/tasks)", style="dim")
        elif not g:
            t.append(" · ? untuk bantuan", style="dim")
        if self.ci_status:
            t.append(f"  ·  CI {self.ci_status}", style="red" if "gagal" in self.ci_status else "cyan")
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
        names = ", ".join(Path(f["path"]).name for f in files[:4]) + (f", +{len(files) - 4} lagi" if len(files) > 4 else "")
        await self.say(f"[cyan]📝 {len(files)} file berubah[/] [green]+{add}[/] [red]−{dele}[/] "
                       f"[dim]· {rich_escape(names)} · /diff turn untuk detail · /commit untuk commit[/]")

    def queue_rows(self) -> list[Text]:
        """Pesan susulan yang belum dibaca Claude + ketikan yang antre sampai giliran selesai (toolbar)."""
        rows: list[Text] = []
        pending = [label for _, label in list(self.sent_pending)]
        queued = list(self.prompt.queue)
        for what, items in (("dibaca Claude setelah langkah ini", pending), ("setelah giliran selesai", queued)):
            for text in items[:2]:
                rows.append(Text.assemble(("  ⏳ ", "yellow"), (f"{what}: ", "dim"), (clip(oneline(text), 70), "")))
            if len(items) > 2:
                rows.append(Text(f"     … +{len(items) - 2} lagi", style="dim"))
        if queued:
            rows[-1].append("  (↑ di kolom kosong = ambil kembali)", style="dim")
        return rows

    def toolbar(self) -> Any:
        """Toolbar di bawah prompt: mode/model/biaya, spinner saat Claude bekerja, pesan yang antre,
        progres live tugas background."""
        try:
            width = max(shutil.get_terminal_size().columns - 1, 20)
            lines = [self.footer()]
            if self.fg_active:  # giliran kita jalan dengan prompt aktif: spinner di sini (bukan Live)
                self.spinner.update(text=self.status_text())
                lines.append(self.spinner.render(time.monotonic()))  # type: ignore[arg-type]
            elif self.auto_running():
                lines.append(Text(f"  ✻ Claude menanggapi tugas background… ({fmt_dur(time.monotonic() - self.auto_start)}"
                                  " · esc untuk berhenti)", style="cyan"))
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
        asyncio.ensure_future(self.say("[yellow]⏹ Menghentikan respons otomatis Claude…[/]"))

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
                    console.print(f"[yellow]⏹ Menghentikan #{t.num} {clip(oneline(t.desc), 60)}…[/]")
                if targets and client is not None:
                    asyncio.ensure_future(stop_bg(client, self, targets))
            elif name == "/mode" and arg in MODES:
                prev, self.args.mode = self.args.mode, arg

                async def apply_mode() -> None:  # mesin bisa menolak (mis. bypassPermissions tanpa --yolo)
                    try:
                        await client.set_permission_mode(arg)  # type: ignore[union-attr]
                    except Exception as e:  # pesan sama dengan jalur biasa (loop prompt): "✗ /mode gagal: …"
                        self.args.mode = prev
                        self.note(f"[red]✗ /mode gagal: {rich_escape(clip(oneline(str(e) or type(e).__name__), 300))}[/]")
                        return
                    self.note(f"[green]✓ Mode izin diganti ke {arg}[/]")  # baru setelah mesin menerimanya

                if client is not None:
                    asyncio.ensure_future(apply_mode())
                else:
                    console.print(f"[green]✓ Mode izin diganti ke {arg}[/]")
            elif client is not None:
                await handle_command(text, client, self)

        try:
            await self.prompt.above(job)
        except Exception as e:
            self.note(f"[red]✗ {name} gagal: {e}[/]")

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
                raise ClaudeSDKError("mesin Claude tidak aktif")
            await self.client.query(to_send)
        except Exception as e:
            with contextlib.suppress(ValueError):
                self.sent_pending.remove(entry)
            self.note(f"[red]✗ Gagal mengirim pesan susulan: {e}[/]")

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
                self.note(f"{lead}[dim]cek status goal dilewati[/]")
                if fut is not None and not fut.done():
                    fut.set_result(None)
                return True
            self.interrupted = True
            self.spin_stop()
            self.note(f"{lead}[yellow]⏹ Menghentikan Claude…[/]")
            if self.client:
                asyncio.ensure_future(self._call(self.client.interrupt()))
            return True
        if self.auto_running() and not self.auto_interrupted:
            self.interrupt_auto()
            return True
        return False

    async def confirm_exit_above(self) -> None:
        """Ctrl+D saat Claude bekerja: tanya dulu di atas prompt; kalau ya, prompt ditutup (loop utama keluar)."""
        if await self.prompt.above(lambda: confirm_drop_tasks(self, "keluar")):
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
            self.note(f"[yellow]⚠ Pesan susulan tidak diproses Claude:[/] {rich_escape(clip(oneline(label), 80))}")
        self.sent_pending.clear()
        fut.set_result(self.last_result)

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
            body.append(f"… +{len(rows) - max_lines} baris diff lagi\n", style="dim")
        body.rstrip()
        parts = []
        if adds:
            parts.append(f"ditambah {adds} baris")
        if dels:
            parts.append(f"dihapus {dels} baris")
        summary = Text(", ".join(parts).capitalize() or "Tanpa perubahan", style="dim")
        return Group(summary, body)

    @staticmethod
    def write_view(content: str, max_lines: int = 6) -> Text:
        lines = content.splitlines()
        width = len(str(min(len(lines), max_lines))) if lines else 1
        t = Text(f"Menulis {len(lines)} baris\n", style="dim")
        for i, line in enumerate(lines[:max_lines], 1):
            t.append(f"{i:>{width}}  ", style="dim")
            t.append(clip(line, 150) + "\n")
        if len(lines) > max_lines:
            t.append(f"… +{len(lines) - max_lines} baris\n", style="dim")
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
                s += f", baris {inp.get('offset', 1)}" + (f"+{inp['limit']}" if inp.get("limit") else "")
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
                views.append(Text(f"… +{len(edits) - 3} edit lagi", style="dim"))
            return f"{self.rel(path)}, {len(edits)} edit", Group(*views)
        if name == "NotebookEdit":
            return self.rel(inp.get("notebook_path", "")), None
        if name in ("Bash", "PowerShell"):  # PowerShell: tool shell Claude Code di Windows tanpa Git Bash
            desc = inp.get("description")
            cmd = inp.get("command", "")
            if full:
                return "", Group(Text(cmd, style="bold"), *([Text(desc, style="dim")] if desc else []))
            extra = " (latar belakang)" if inp.get("run_in_background") else ""
            return clip(cmd, 300) + extra, (Text(desc, style="dim") if desc else None)
        if name in ("Glob", "Grep"):
            s = f'"{inp.get("pattern", "")}"'
            if inp.get("path"):
                s += f" di {self.rel(inp['path'])}"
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
            return f"{inp.get('delaySeconds', '?')} detik · {clip(str(inp.get('reason', '')), 100)}", None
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
            return clip(oneline(str(qs[0].get("question") or "")), 120) if len(qs) == 1 else f"{len(qs)} pertanyaan", None
        return clip(json.dumps(inp, ensure_ascii=False), 400 if full else 160), None

    def on_stream(self, msg: Any) -> None:
        """Potongan jawaban yang sedang ditulis Claude. Terminal: tidak dipakai (jawaban dicetak utuh)."""

    def models_changed(self) -> None:
        """Daftar model dari mesin Claude Code sudah dimuat. GUI: daftar pilihan model diperbarui."""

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
        body = "\n".join(lines[:6]) + (f"\n… +{len(lines) - 6} baris" if len(lines) > 6 else "")
        console.print(Text("✻ Berpikir…", style="dim italic"))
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
                parts.append("[gambar]")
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
            return "Error: " + clip(text.splitlines()[0] if text else "gagal", 300)
        if name == "TodoWrite":
            return None
        task = self.task_by_tool.get(block.tool_use_id)
        if name == "Read":
            msg = f"Membaca {len(text.splitlines())} baris"
        elif name in ("Edit", "MultiEdit", "Write", "NotebookEdit"):
            msg = "Tersimpan"
        elif name in ("Task", "Agent"):
            msg = self.agent_result(text, task)
        elif task is not None and task.background:  # Bash / Monitor yang dijalankan di background
            m = re.search(r"written to: (\S+)", text)
            if m and not task.output_file:
                task.output_file = m.group(1).rstrip(".")
            msg = f"Berjalan di background sebagai #{task.num} · progres tampil live, detail: /tasks {task.num}"
        else:
            lines = text.splitlines() or ["(tidak ada output)"]
            shown = [clip(x, 180) for x in lines[:4]]
            if len(lines) > 4:
                shown.append(f"… +{len(lines) - 4} baris")
            msg = "\n   ".join(shown)
        return msg

    @staticmethod
    def agent_result(text: str, task: BgTask | None) -> str:
        """Hasil tool Agent: 'Selesai (3 tool · 12.3k token · 8s)' + awal laporannya (tanpa metadata internal)."""
        if text.startswith("Async agent launched"):
            num = f" sebagai #{task.num}" if task else ""
            return f"Berjalan di background{num} · progres tampil live di bawah prompt, detail: /tasks"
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
        head = f"Selesai ({tools} tool · {fmt_tokens(tokens)} token · {fmt_dur(dur)})"
        shown = [clip(x, 180) for x in lines[:3]] + ([f"… +{len(lines) - 3} baris"] if len(lines) > 3 else [])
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
                                                      kind=TASK_KIND.get(ttype, ttype or "tugas"),
                                                      desc=msg.description or "")
                if parent:
                    parent.note(f"▸ memulai #{t.num} {t.label.lower()}: {clip(t.desc, 80)}")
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
                self.tasks[tid] = BgTask(id=tid, num=self.task_seq, kind=TASK_KIND.get(ttype, ttype or "tugas"),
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
        line = Text.assemble((f"{icon} ", style), (f"#{t.num} ", "bold"), (f"{t.label} background {word}: ", style),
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
                    first = (self.result_text(b).strip().splitlines() or ["gagal"])[0]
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
                console.print("[dim]✻ Konteks percakapan dipadatkan (compact)[/]")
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
                console.print(f"[red]⚠ Error dari API: {msg.error}[/]")
            if msg.error or getattr(msg, "model", "") == "<synthetic>":  # pesan error buatan mesin ("API Error: ...")
                text = " ".join(b.text for b in msg.content if isinstance(b, TextBlock))
                if msg.error or text.startswith("API Error"):
                    self.api_error = (str(msg.error or ""), text)
            usage = getattr(msg, "usage", None) or {}
            if usage.get("output_tokens"):
                key = getattr(msg, "message_id", None) or str(id(msg))
                self.out_tokens[key] = usage["output_tokens"]
            if self.goal and not nested and getattr(msg, "stop_reason", None) == "end_turn":
                self.goal_note = "🎯 pemeriksa menilai goal…"  # Claude selesai bicara -> Stop hook (pemeriksa) jalan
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
        kind = {"five_hour": "limit 5 jam", "seven_day": "limit mingguan", "seven_day_opus": "limit mingguan Opus",
                "seven_day_sonnet": "limit mingguan Sonnet"}.get(getattr(info, "rate_limit_type", None) or "", "batas pemakaian")
        if status == "rejected":
            self.limit_event = (float(reset), kind) if reset else (time.time() + LIMIT_DEFAULT_WAIT, kind)
        elif status == "allowed_warning" and reset and float(reset) != self.limit_warned:
            self.limit_warned = float(reset)
            used = getattr(info, "utilization", None)
            pct = f" ({used * 100:.0f}% terpakai)" if isinstance(used, (int, float)) else ""
            console.print(f"[yellow]⚠ Mendekati {kind}{pct}[/] [dim]· reset {fmt_clock(float(reset))} · "
                          f"kalau kena: {LIMIT_MODES[self.limit_mode]} (/limit)[/]")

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
        return f"limit · lanjut otomatis {left}" if self.limit_auto else f"limit reset {left}"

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
            console.print("[cyan]✻ Tugas background selesai — Claude menanggapi hasilnya[/] [dim](esc untuk menghentikan)[/]")
        elif self.goal:
            console.print("[cyan]✻ Claude melanjutkan goal secara otomatis[/] [dim](esc untuk menghentikan)[/]")
        else:
            console.print("[cyan]✻ Claude melanjutkan secara otomatis[/]")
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
            console.print(Text(f"⚠ Gagal menampilkan {type(msg).__name__}: {e}", style="dim"))

    def on_pump_error(self, err: BaseException) -> None:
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
            self.prompt.commands.setdefault("/" + str(c).lstrip("/"), "")
        if self.header_shown:
            return
        self.header_shown = True
        console.print(
            f"[dim]✓ Terhubung · model [bold]{data.get('model', '?')}[/bold] · "
            f"mode {data.get('permissionMode', '?')} · auth: {source} · "
            f"{len(data.get('tools', []))} tool tersedia[/]"
        )
        tools = data.get("tools") or []
        if "PowerShell" in tools and "Bash" not in tools:  # Windows tanpa Git Bash
            console.print("[dim]  Command dijalankan lewat PowerShell (Git Bash tidak ditemukan · "
                          "pasang Git for Windows untuk memakai Bash: winget install -e --id Git.Git)[/]")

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

        if self.result_ours:
            self.last_result = msg
            self.goal_cmd = self.goal_why = None  # jawaban /goal selalu datang di giliran kita sendiri
        self.goal_note = ""
        g = self.goal

        if msg.stop_reason == "refusal":
            console.print("[yellow]⚠ Claude menolak melanjutkan permintaan ini.[/]")
        usage = msg.usage or {}
        tokens = f" · ↓ {fmt_tokens(usage['output_tokens'])} token" if usage.get("output_tokens") else ""
        checks = f" · 🎯 {self.turn_checks} cek" if self.turn_checks else ""
        stats = (f"{msg.num_turns} langkah · {msg.duration_ms / 1000:.1f} detik{tokens}{checks} · "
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
                head = "[yellow]⏹ Respons otomatis dihentikan[/]"
            elif msg.is_error or msg.subtype != "success":
                head = f"[red]✗ Respons otomatis berhenti ({msg.subtype})[/]"
                self.auto_failed = True
                self.note_limit(msg)
            else:
                head = "[green]✓ Respons otomatis selesai[/]"
            console.print(f"{head}[dim]  ·  {stats}[/]")
            if g:  # tidak bisa tanya Claude Code dari sini (jalur pembaca pesan) -> simpulkan dari alurnya
                if self.auto_interrupted or msg.is_error or msg.subtype != "success":
                    g.paused, g.pause_cause = True, ("dihentikan user" if self.auto_interrupted else "error")
                    if not self.auto_interrupted:
                        self.goal_auto_err = msg.subtype  # Claude Code mungkin menghapus goal-nya -> dicek sebelum prompt berikutnya
                    console.print(f"[yellow]⏸ Goal dijeda · {g.pause_cause} · kirim pesan untuk melanjutkan, "
                                  "/goal clear untuk membatalkan[/]")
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
                console.print(f"[green]✓ Selesai[/][dim]  ·  {stats}[/]")
            return  # jawaban seketika (/goal status, dll): tanpa "✓ Selesai · 0 langkah"
        if self.interrupted and self.perm_unanswerable:
            console.print("[yellow]⏹ Giliran dihentikan: ada izin yang tidak bisa ditanyakan (tanpa terminal)[/]", end="")
        elif self.interrupted and self.sent_pending:  # pesan susulan menunggu: Claude Code lanjut ke pesan itu
            console.print("[yellow]⏹ Dihentikan oleh user[/] [dim]· lanjut ke pesan susulan[/]", end="")
        elif self.interrupted:
            console.print("[yellow]⏹ Dihentikan oleh user[/] [dim]· ketik instruksi baru, atau 'lanjutkan'[/]", end="")
        elif msg.subtype == "error_max_budget_usd":
            console.print(f"[red]✗ Berhenti: batas budget ${self.args.budget} tercapai.[/]")
        elif msg.is_error or msg.subtype != "success":
            limited = self.note_limit(msg)
            console.print(f"[red]✗ Berhenti ({'kena limit' if limited else msg.subtype})[/]")
            if msg.result and not (self.api_error and msg.result.strip() == self.api_error[1].strip()):
                console.print(f"[red]{rich_escape(clip(msg.result, 500))}[/]")
        elif g and self.turn_capped:
            console.print("[yellow]⏹ Giliran diakhiri paksa — goal dijeda[/]", end="")
        else:
            self.limit_streak = 0  # giliran berhasil: hitungan "lanjut otomatis tetap kena limit" mulai lagi
            # Perintah slash yang diteruskan ke Claude (mis. /compact) kadang cuma kirim hasil akhir.
            if not self.printed_text and msg.result and msg.result.strip():
                self.show_text(msg.result)
            console.print("[green]✓ Selesai[/]", end="")
        console.print(f"[dim]  ·  {stats}[/]")
        self.bell()
        n = len(self.running_bg())
        if n:
            console.print(f"[yellow]⧗ {n} tugas background masih berjalan[/] [dim]— progresnya tampil live di bawah "
                          "prompt, detail: /tasks. Claude otomatis menanggapi begitu selesai"
                          + (" · penilaian goal ditunda sampai tugas selesai, lalu Claude lanjut otomatis" if g else "")
                          + ".[/]")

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
            self.goal_line(f"⚠ {'Goal tidak diset' if cmd == 'set' else '/goal ditolak'}: {clip(oneline(head), 400)}", "yellow")
            return True
        if cmd == "set":
            if not head.startswith("Goal set:"):
                return False  # teks lain (mis. jawaban giliran otomatis yang masih jalan): tampilkan biasa, tetap tunggu
            self.goal_cmd = self.goal_why = None
            cond = head[len("Goal set:"):].strip()
            self.goal = Goal(condition=cond, cost_at_set=self.cost_total)
            self.goal_line(f"🎯 Goal ditetapkan: {cond}", "bold cyan")
            if not self.goal_explained:
                self.goal_explained = True
                console.print(Text("   Claude langsung mengerjakannya. Tiap kali ia mau berhenti, pemeriksa (model kecil, kena "
                                   "biaya per cek) menilai kondisinya — juga setelah pesan-pesanmu berikutnya. "
                                   "Esc = jeda · /goal = status · /goal clear = batal.", style="dim"))
                console.print(Text("   Pemeriksa cuma membaca percakapan: tulis kondisi yang bisa dibuktikan dari output Claude "
                                   "(mis. `pytest` exit 0, `git status` bersih) dan batasi, mis. \"atau berhenti setelah "
                                   "20 giliran\" — tidak ada batas giliran bawaan.", style="dim"))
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
            last = clip(oneline(g.last_reason), 200) if g.last_reason else "belum dinilai"
            if why is None:  # diketik user: /goal
                self.goal_line(f"🎯 Goal aktif: {g.condition}", "bold cyan")
                bits = [f"berjalan {fmt_dur(time.monotonic() - g.set_at)}", f"dicek {g.checks}x",
                        f"cek terakhir: {last}", f"biaya sejak diset ${max(self.cost_total - g.cost_at_set, 0.0):.4f}"]
                if turns is not None and turns != g.checks:
                    bits.append(f"(Claude Code: {turns} giliran dinilai)")
                if g.paused:
                    bits.append(f"⏸ dijeda ({g.pause_cause})")
                if fresh:
                    bits.append("(baru tercatat di sini: hitungan cek & durasi mulai dari nol)")
                console.print(Text("   " + " · ".join(bits), style="dim"))
            elif why == "auto_error":
                pass  # goal selamat dari error giliran otomatis; pesan user yang barusan melanjutkannya
            elif why in ("after_turn", "print"):
                g.paused, g.pause_cause = True, "pemeriksa tidak menilai"
                self.goal_line("⏸ Goal masih aktif: giliran berakhir tanpa keputusan pemeriksa (pemeriksa gagal/timeout?) "
                               f"· cek terakhir: {last} · kirim pesan untuk melanjutkan, /goal clear untuk membatalkan", "yellow")
            elif why == "after_error":
                g.paused, g.pause_cause = True, "error"
                self.goal_line("⏸ Goal dijeda · giliran berakhir karena error · kirim pesan untuk melanjutkan, "
                               "/goal clear untuk membatalkan", "yellow")
            elif why == "startup":
                self.goal_line(f"🎯 Goal aktif dipulihkan dari percakapan ini: {self.goal_cond(g.condition)} "
                               "(hitungan cek & durasi mulai dari nol)", "cyan")
            elif why == "recovered":
                self.goal_line(f"🎯 Goal masih aktif setelah sambung ulang: {self.goal_cond(g.condition)} "
                               "· kirim pesan untuk melanjutkan", "cyan")
            return True
        if head.startswith("Goal cleared:"):  # konfirmasi pembatalan, apa pun yang tercatat di sini
            self.goal_cmd = self.goal_why = None
            cond = head[len("Goal cleared:"):].strip()
            if g:
                g.end(self.cost_total)
                self.last_goal, self.goal = g, None
            self.goal_line(f"🎯 Goal dibatalkan: {self.goal_cond(cond)}", "cyan")
            return True
        if head.startswith("No goal set"):
            self.goal_cmd = self.goal_why = None
            stale = ""
            if g and (cmd == "clear" or why is None):  # Claude Code bilang tidak ada goal -> status lokal yang tersisa dibuang
                g.end(self.cost_total)
                self.last_goal, self.goal = g, None
                stale = " (goal yang masih tercatat di sini ternyata sudah tidak aktif di Claude Code)"
            if cmd == "clear":
                self.goal_line("Tidak ada goal aktif." + stale, "dim")
            elif why is None:  # diketik user: /goal
                lg = self.last_goal
                last = (f" Goal terakhir: {self.goal_cond(lg.condition)} · berakhir {ago(lg.ended_at)} · "
                        f"{lg.stats(self.cost_total)}." if lg else "")
                console.print(Text(f"Belum ada goal aktif.{stale}{last} Pakai: /goal <kondisi>", style="dim"))
            elif why in ("after_turn", "print"):
                if g:
                    self.goal_finish(inferred=False)
            elif why in ("after_error", "auto_error"):
                if g:
                    g.end(self.cost_total)
                    self.last_goal, self.goal = g, None
                    self.goal_failed = True
                    self.goal_line(f"✗ Goal dihapus otomatis oleh Claude Code setelah error ({self.goal_err or 'error'}): "
                                   f"{self.goal_cond(g.condition)} · jalankan /goal lagi untuk melanjutkan", "red")
            elif why == "recovered":
                if g:
                    self.goal = None
                    self.goal_line(f"🎯 Goal hilang setelah sambung ulang: {self.goal_cond(g.condition)} "
                                   "· jalankan /goal lagi kalau masih perlu", "yellow")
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
        self.goal_line(f"🎯 Goal berakhir: {self.goal_cond(g.condition)} · {g.stats(self.cost_total)}", "bold cyan")
        console.print(Text("   pemeriksa menilai kondisinya terpenuhi — atau mustahil dicapai; lihat jawaban terakhir Claude di atas."
                           + (" (disimpulkan: giliran otomatis berakhir tanpa penolakan pemeriksa — ketik /goal untuk memastikan)"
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
                self.goal_line(f"🎯 Goal masih aktif di Claude Code: {self.goal_cond(g.condition)}", "cyan")
            else:  # tanpa kurung, atau kurung yang bukan goal kita (mis. "[npm run lint]: ..." dari Stop hook user)
                self.goal_line(f"⚑ Umpan balik Stop hook: {clip(flat, 300)}", "yellow")
                if bracket is not None:
                    self.goal_dirty = True  # bisa jadi goal yang tidak tercatat di sini -> cek ke Claude Code setelah giliran
                return
        g.checks += 1
        self.turn_checks += 1
        g.last_reason = reason or ""
        g.paused, g.pause_cause = False, ""
        self.goal_line(f"🎯 Cek goal #{g.checks} · belum terpenuhi · {clip(oneline(reason or '(tanpa alasan)'), 200)}", "cyan")

    def on_notification(self, data: dict[str, Any]) -> None:
        """Pemberitahuan dari Claude Code (mis. batas Stop hook / goal)."""
        text = str(data.get("text") or data.get("content") or "").strip()
        if data.get("key") == "stop-hook-block-cap":
            m = re.search(r"(\d+) consecutive", text)
            n = f"{m.group(1)}x" if m else "berkali-kali"
            g = self.goal
            self.turn_capped = True
            if g:
                g.paused, g.pause_cause = True, "cap"
                self.goal_note = ""
                self.goal_line(f"⏸ Goal dijeda: {n} berturut-turut Claude dinilai belum memenuhi goal tanpa memakai tool. "
                               "Biasanya kondisinya tidak bisa dibuktikan dari percakapan atau butuh input darimu. "
                               "Kirim pesan untuk melanjutkan, /goal clear untuk membatalkan "
                               "(batas: CLAUDE_CODE_STOP_HOOK_BLOCK_CAP).", "yellow")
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
            await self.say(f"[yellow]⚠ Konteks sudah {self.ctx_pct:.0f}% terpakai. Ketik /compact untuk meringkas.[/]")

    # ---------- izin tool ----------
    @staticmethod
    def describe_suggestions(suggestions: list[PermissionUpdate]) -> tuple[str, str]:
        """Ubah saran izin dari Claude Code jadi teks: (aturan, tempat disimpan)."""
        where_map = {
            "localSettings": ".claude/settings.local.json",
            "projectSettings": ".claude/settings.json",
            "userSettings": "~/.claude/settings.json",
            "session": "sesi ini",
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
            return self.cancelled("Persetujuan rencana" if tool == "ExitPlanMode" else f"Izin {tool}")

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
            console.print(f"[yellow]✗ {what} ditolak: tidak ada terminal untuk menjawab.[/] "
                          "[dim]Siapkan aturan izin di .claude/settings.json, atau pakai --yolo di sandbox.[/]")
            why = "Tidak ada user yang bisa menyetujui permintaan ini (berjalan tanpa terminal)."
        else:
            console.print(f"[yellow]✗ {what} dibatalkan (Ctrl+C)[/]")
            why = "User membatalkan permintaan ini (Ctrl+C)."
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
        if getattr(ctx, "decision_reason", None):
            body.append(Text(f"Alasan: {ctx.decision_reason}", style="dim"))
        if getattr(ctx, "blocked_path", None):
            body.append(Text(f"Di luar folder yang diizinkan: {ctx.blocked_path}", style="dim"))
        title = getattr(ctx, "title", None) or "Claude minta izin"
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
        lines = ["[bold]1[/] Ya"]
        if rules:
            lines.append(f"[bold]2[/] Ya, dan jangan tanya lagi untuk [bold]{rich_escape(rules)}[/]"
                         + (f" [dim](disimpan di {rich_escape(where)})[/]" if where else ""))
        else:
            lines.append(f"[bold]2[/] Ya, dan jangan tanya lagi untuk [bold]{rich_escape(tool)}[/] "
                         "[dim](sampai script ditutup)[/]")
        lines.append("[bold]3[/] Tidak, dan beri tahu Claude harus bagaimana")
        ans = choose_menu(lines, "[yellow]Pilih[/] [dim]\\[1/2/3, Enter=1][/] › ").strip().lower()
        if ans == CANCEL:
            return self.cancelled(f"Izin {tool}")
        why = ""
        if ans not in ("", "1", "y", "ya", "yes", "2", "a", "always", "selalu"):
            why = ask("[dim]Kasih tahu Claude harus gimana (opsional, Enter untuk lewati):[/] ")
            ans, why = "no", ("" if why == CANCEL else why)
        return self.permission_answer(tool, ans, suggestions, rules, why)

    def permission_answer(self, tool: str, ans: str, suggestions: list[Any], rules: str, why: str = "") -> Any:
        """Jawaban izin -> hasil untuk Claude Code. ans: "1"/"yes" = ya, "2"/"always" = jangan tanya lagi, lainnya = tidak."""
        if ans in ("", "1", "y", "ya", "yes"):
            return PermissionResultAllow()
        if ans in ("2", "a", "always", "selalu"):
            if rules:
                console.print(f"[dim]✓ Aturan ditambahkan: {rich_escape(rules)}[/]")
                for s in suggestions:  # saran bisa ikut mengganti mode (mis. acceptEdits) -> sinkronkan footer
                    if s.type == "setMode" and s.mode:
                        self.args.mode = s.mode
                return PermissionResultAllow(updated_permissions=suggestions)
            self.session_allow.add(tool)
            console.print(f"[dim]✓ {rich_escape(tool)} diizinkan tanpa tanya sampai keluar dari script.[/]")
            return PermissionResultAllow()
        return PermissionResultDeny(message=why or f"User menolak penggunaan {tool}. Tanyakan alternatifnya.")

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
        console.print("[yellow]? Claude bertanya, tapi tidak ada terminal untuk menjawab: Claude diminta "
                      "memutuskan sendiri.[/]")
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
            choices.append(Text.assemble((f"{n + 1}. ", "bold"), ("Lainnya", "bold"), ("  ketik jawabanmu sendiri", "dim")))
            title = "❓ Claude bertanya" + (f" ({i}/{len(qs)})" if len(qs) > 1 else "") + \
                    (f" · {rich_escape(q['header'])}" if q["header"] else "")
            console.print(Panel(Text(q["question"], style="bold"), title=title, title_align="left", border_style="cyan"))
            hint = (f"1-{n + 1}, boleh beberapa mis. 1,3" if q["multi"] else f"1-{n + 1}, Enter=1") + \
                   ", atau langsung ketik jawabanmu"
            while True:
                ans = choose_menu(choices, f"[cyan]Jawab[/] [dim]\\[{hint}][/] › ", multi=q["multi"])
                if ans == CANCEL:
                    return self.cancelled("Pertanyaan Claude")
                picks = [1] if not ans and n else self.parse_choice(ans, n, q["multi"])
                if picks is None and re.fullmatch(r"[\d,\s]+", ans):
                    console.print(f"[yellow]Pilih nomor 1-{n + 1}" + ("" if q["multi"] else " (satu saja)") + ".[/]")
                    continue
                if picks is None:  # teks bebas = jawaban sendiri
                    answer = ans
                else:
                    labels = [opts[k - 1]["label"] for k in picks if k <= n]
                    if n + 1 in picks:
                        own = ask("[dim]Jawabanmu:[/] ", raw=True)
                        if own == CANCEL:
                            return self.cancelled("Pertanyaan Claude")
                        if own:
                            labels.append(own)
                    answer = ", ".join(labels)
                if answer:
                    break
                console.print("[yellow]Jawabannya kosong. Pilih nomor atau ketik jawabanmu.[/]")
            answers[q["question"]] = answer
            console.print(f"[dim]  → {rich_escape(answer)}[/]")
        return self.questions_result(inp, answers)

    def ask_plan(self, inp: dict[str, Any]) -> Any:
        console.print(Panel(Markdown(inp.get("plan") or "(rencana kosong)"), title="📋 Rencana dari Claude",
                            title_align="left", border_style="cyan"))
        ans = choose_menu(["[bold]1[/] Ya, mulai dan auto-terima edit", "[bold]2[/] Ya, tapi tanya dulu setiap edit",
                           "[bold]3[/] Tidak, lanjut merencanakan"],
                          "[yellow]Setujui rencana?[/] [dim]\\[1/2/3, Enter=1][/] › ").strip().lower()
        if ans == CANCEL:
            return self.cancelled("Persetujuan rencana")
        if ans in ("", "1", "y", "ya", "yes", "2"):
            return self.plan_answer(ans)
        why = ask("[dim]Apa yang perlu diubah dari rencananya?[/] ")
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
        return PermissionResultDeny(message=why or "User belum setuju dengan rencana ini. Tanyakan apa yang perlu diubah.")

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
                err = (err + "\n" if err else "") + "dihentikan user"
        except KeyboardInterrupt:
            if proc is not None:
                kill_tree(proc)
            console.print("[yellow]  ⎿ dibatalkan[/]")
            return
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            out, err, code = "", "timeout setelah 600 detik", -1
        except (OSError, ValueError) as e:
            console.print(f"[red]  ⎿ Command tidak bisa dijalankan: {rich_escape(str(e))}[/]")
            return
        finally:
            self.shell_proc = None
        combined = (out + ("\n" if out and err else "") + err).rstrip("\n")
        lines = combined.splitlines() or ["(tidak ada output)"]
        shown = "\n    ".join(clip(x, 200) for x in lines[:30])
        if len(lines) > 30:
            shown += f"\n    … +{len(lines) - 30} baris"
        console.print(Text(f"  ⎿ {shown}", style="red" if code else "dim"))
        if code:
            console.print(f"[dim]  exit code {code}[/]")
        if len(combined) > MAX_SHELL_CONTEXT:
            combined = "…(dipotong)…\n" + combined[-MAX_SHELL_CONTEXT:]
        self.pending_context.append(
            f"<bash-input>{cmd}</bash-input>\n<bash-output exit_code=\"{code}\">\n{combined}\n</bash-output>"
        )
        console.print("[dim]  (output akan ikut dikirim ke Claude bersama pesan berikutnya)[/]")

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
            console.print(f"[red]✗ Gagal menulis CLAUDE.md: {rich_escape(str(e))}[/]")
            return
        console.print("[green]✓ Disimpan ke memori proyek[/] [dim](CLAUDE.md)[/]")
        self.pending_context.append(f"(User menambahkan catatan ke CLAUDE.md, ikuti mulai sekarang: {note})")

    # ---------- lampiran: gambar ditempel (Ctrl+V) atau file diseret ke terminal ----------
    ATT_TOKEN_RE = re.compile(r"\[(?:Gambar|Lampiran) #(\d+)\]")

    def add_attachment(self, path: Path) -> str:
        """Daftarkan file lampiran; mengembalikan token yang ditaruh di ketikan user, mis. "[Gambar #1]"."""
        self.att_seq += 1
        self.attachments[self.att_seq] = path
        return f"[{'Gambar' if path.suffix.lower() in IMAGE_TYPES else 'Lampiran'} #{self.att_seq}]"

    def paste_image(self) -> str | None:
        """Gambar di clipboard -> token lampiran (None kalau clipboard tidak berisi gambar)."""
        path = clipboard_image()
        if path is None:
            return None
        tok = self.add_attachment(path)
        self.note(f"[dim]📎 {tok} ditempel dari clipboard ({fmt_size(path.stat().st_size)}) · hapus teksnya dari pesan "
                  "untuk membatalkan[/]")
        return tok

    def paste_big_text(self, data: str) -> str | None:
        """Tempelan teks raksasa (log, dump) -> lampiran .txt, supaya kolom ketik dan riwayat input tetap ringan
        (T3 Code melakukan hal yang sama mulai 32 KB). None kalau tempelannya biasa saja."""
        if len(data.encode("utf-8", "replace")) < BIG_PASTE_BYTES:
            return None
        try:
            path = upload_folder() / f"tempelan-{self.att_seq + 1}.txt"
            path.write_text(data, encoding="utf-8", errors="replace")
        except OSError:
            return None
        tok = self.add_attachment(path)
        self.note(f"[dim]📎 {tok}: teks panjang ({fmt_size(len(data.encode('utf-8', 'replace')))}, "
                  f"{data.count(chr(10)) + 1} baris) dilampirkan sebagai file · hapus teksnya dari pesan untuk membatalkan[/]")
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
                self.note(f"[yellow]📎 {rich_escape(f.name)} tidak bisa dilampirkan (maks "
                          f"{UPLOAD_MAX // 1024 // 1024} MB).[/]")
                return None
            toks.append(self.add_attachment(stored))
        if not toks:
            return None
        self.note(f"[dim]📎 {' '.join(toks)}: {rich_escape(', '.join(f.name for f in files))} dilampirkan · hapus "
                  "teksnya dari pesan untuk membatalkan[/]")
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
            console.print(f"[dim]  ⎿ Melampirkan {rich_escape(f.name)}[/]")
        return (prompt + "\n\n" + ATT_HEAD + "\n"
                + "\n".join(f"- {f}" + (" (gambar)" if f.suffix.lower() in IMAGE_TYPES else "") for f in used))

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
                        console.print(f"[dim]  ⎿ @{raw}: file biner, cuma path-nya yang disebut[/]")
                        continue
                    text = data[:MAX_MENTION_BYTES].decode("utf-8", "replace")
                    cut = "\n…(dipotong)…" if len(data) > MAX_MENTION_BYTES else ""
                    blocks.append(f'<file path="{raw}">\n{text}{cut}\n</file>')
                    console.print(f"[dim]  ⎿ Melampirkan @{raw} ({len(text.splitlines())} baris)[/]")
                elif p.is_dir():
                    names = sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir()
                                   if x.name not in (".git", "node_modules", "__pycache__"))
                    blocks.append(f'<directory path="{raw}">\n' + "\n".join(names[:300]) + "\n</directory>")
                    console.print(f"[dim]  ⎿ Melampirkan isi folder @{raw} ({len(names)} item)[/]")
            except OSError:
                continue
        if not blocks:
            return prompt
        return (prompt + "\n\nFile/folder yang disebut user dengan @ (sudah dilampirkan, tidak perlu dibaca ulang):\n"
                + "\n".join(blocks))


