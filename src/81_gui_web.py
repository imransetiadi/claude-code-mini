class WebHub:
    """Event dari UI ke semua tab browser (Server-Sent Events). Riwayatnya disimpan, jadi tab yang baru dibuka atau
    di-reload langsung menampilkan percakapan yang sedang berjalan. Aman dipanggil dari thread lain."""

    LOG_MAX_EVENTS = 12000  # about 600 questions with their steps
    LOG_MAX_BYTES = 8 * 1024 * 1024  # per percakapan: banyak percakapan panjang tetap hemat memori

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.log: deque[dict[str, Any]] = deque()
        self.log_bytes = 0
        self.trimmed = 0  # event awal yang dibuang dari riwayat putar ulang
        self.trimmed_to = 0  # seq of the newest event that was dropped: a page that saw it can go on from what is left
        self.clients: set[asyncio.Queue] = set()
        self.seq = 0
        self.status: dict[str, Any] | None = None

    @staticmethod
    def ev_size(ev: dict[str, Any]) -> int:
        return 64 + sum(len(v) for v in ev.values() if isinstance(v, str))

    def emit(self, kind: str, data: dict[str, Any] | None = None) -> None:
        loop = self.loop
        if loop is None or loop.is_closed():
            return
        ev = {"type": kind, **(data or {})}
        try:
            same = asyncio.get_running_loop() is loop
        except RuntimeError:
            same = False
        if same:
            self._push(ev)
        else:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._push, ev)

    def reset(self) -> None:
        """Percakapan berganti: tab yang dibuka/di-reload sesudah ini hanya memutar ulang percakapan yang baru."""
        self.log.clear()
        self.log_bytes = self.trimmed = 0

    def _push(self, ev: dict[str, Any]) -> None:
        self.seq += 1
        ev["seq"] = self.seq
        if ev["type"] == "status":
            self.status = ev
        elif ev["type"] not in ("draft", "update", "models", "lang"):  # sementara: tidak diputar ulang di tab baru (hello membawa bahasanya)
            self.log.append(ev)
            self.log_bytes += self.ev_size(ev)
            while self.log and (len(self.log) > self.LOG_MAX_EVENTS or self.log_bytes > self.LOG_MAX_BYTES):
                old = self.log.popleft()  # paling lama dibuang dulu
                self.log_bytes -= self.ev_size(old)
                self.trimmed_to = old["seq"]
                self.trimmed += 1
        for q in list(self.clients):
            q.put_nowait(ev)

    def missed(self, after: int | None) -> list[dict[str, Any]] | None:
        """What a page that has everything up to seq `after` still needs, or None: it has to draw the conversation anew."""
        if after is None or not self.trimmed_to <= after <= self.seq:
            return None
        return [ev for ev in self.log if ev["seq"] > after]

    def close(self) -> None:
        for q in list(self.clients):
            q.put_nowait(None)


class _NoKeys:
    """Pengganti KeyWatcher di mode GUI (tombol dibaca di browser, bukan di terminal)."""

    def start(self, *args: Any) -> None:
        pass

    pause = resume = stop = start

    def take_typeahead(self) -> str:
        return ""


class WebPrompt:
    """Pengganti PromptInput di mode GUI: pesan datang dari browser (POST /api/send), bukan dari keyboard."""

    def __init__(self, ui: "WebUI"):
        self.ui = ui
        self.repo = ui.repo
        self.commands = CommandTable(LOCAL_COMMANDS)
        self.interactive = True  # giliran jalan sebagai task: browser tetap bisa mengirim pesan susulan
        self.queue: deque[str] = deque()  # ketikan saat Claude bekerja yang menunggu giliran selesai
        self.inbox: asyncio.Queue | None = None
        self._paths = PromptInput(ui)  # dipakai untuk melengkapi @path

    def _box(self) -> asyncio.Queue:
        if self.inbox is None:
            self.inbox = asyncio.Queue()
        return self.inbox

    def active(self) -> bool:
        return False

    def submit(self, text: str) -> None:
        self._box().put_nowait(text)

    async def read(self, prefill: str = "") -> str:
        box = self._box()
        while True:
            err, self.ui.turn_error = self.ui.turn_error, None
            if err is not None:
                raise err
            if self.queue and not self.ui.busy():  # antrean dari saat Claude bekerja
                text = self.queue.popleft()
                self.ui.show_user(text)
                self.ui.awake_since = time.time()
                return text
            item = await box.get()
            if item is DRAIN:
                continue
            if item is SLEEP:  # idle long enough (hibernate_watch): stop the Claude process unless something started
                if hibernate_ready(self.ui, time.time(), hibernate_minutes() * 60):
                    raise Hibernate()
                continue
            if isinstance(item, BaseException):
                raise item
            if self.ui.busy():  # tiba saat loop utama sibuk (pemilih /resume, sambung ulang) dan giliran sudah jalan
                self.queue.append(item)
                continue
            if not getattr(self.ui, "slot_title", "") and not item.startswith(("/", "!", "#")):
                self.ui.slot_title = clip(oneline(item), 80)  # judul percakapan di daftar "Sedang berjalan"
            self.ui.show_user(item)
            self.ui.awake_since = time.time()
            return item

    def drain(self) -> None:
        if self.queue and not self.ui.busy():
            self._box().put_nowait(DRAIN)

    async def run_above(self, func: Any) -> Any:
        return func()

    async def above(self, func: Any) -> Any:
        r = func()
        return await r if inspect.isawaitable(r) else r

    def abort(self, err: BaseException) -> None:
        self._box().put_nowait(err)

    def stop(self) -> None:
        pass

    def path_matches(self, text: str) -> list[str]:
        return self._paths.path_matches(text)


class WebUI(UI):
    """UI untuk mode --gui. Pesan, tool, dan pertanyaan izin dikirim ke browser sebagai event terstruktur;
    output lain (console.print) sebagai potongan HTML lewat WebConsole."""

    gui = True

    def __init__(self, repo: Path, args: argparse.Namespace, hub: WebHub):
        self.hub = hub
        self.waiters: dict[str, asyncio.Future] = {}
        self.ask_seq = 0
        super().__init__(repo, args)
        self.prompt = WebPrompt(self)  # type: ignore[assignment]
        self.keys = _NoKeys()  # type: ignore[assignment]
        self.draft_idx: Any = None  # blok teks yang sedang mengalir (streaming)
        self.draft_text = ""
        self.draft_sent, self.draft_wait = 0.0, 0.08  # when the last draft went out, and the pause until the next one
        self.conn_note = ""
        self.step_start: dict[str, float] = {}  # tool call -> when it started
        self.slot_id = ""  # percakapan paralel di GUI: id slot ini (lihat GuiApp)
        self.slot_title = ""

    async def check_session(self, sid: str) -> str:
        """"" kalau sid percakapan di folder ini dan SDK-nya mendukung ganti nama/hapus; kalau tidak, pesan salahnya."""
        if rename_session is None or delete_session is None:
            return T("The SDK is too old for this feature. Run: claude-code-mini --update",
                     "SDK terlalu lama untuk fitur ini. Jalankan: claude-code-mini --update")
        if await asyncio.to_thread(find_session, self.repo, sid) is None:
            return T("That conversation isn't in this folder.", "Percakapan itu tidak ada di folder ini.")
        return ""

    def on_stream(self, msg: Any) -> None:
        """Teks jawaban yang sedang ditulis -> event "draft" (paling sering ~12x per detik). Jawaban finalnya tetap
        datang lewat show_text dan menggantikan draf ini di browser."""
        if msg.parent_tool_use_id:  # sub-agent: tidak dialirkan
            return
        ev = msg.event or {}
        kind = ev.get("type")
        if kind == "content_block_start":
            block = ev.get("content_block") or {}
            self.draft_idx = ev.get("index") if block.get("type") == "text" else None
            self.draft_text = ""
        elif kind == "content_block_delta" and ev.get("index") == self.draft_idx:
            delta = ev.get("delta") or {}
            if delta.get("type") == "text_delta":
                self.draft_text += delta.get("text") or ""
                now = time.monotonic()
                if now - self.draft_sent >= self.draft_wait:
                    self.hub.emit("draft", {"html": md_html(self.draft_text)})
                    self.draft_sent = time.monotonic()
                    # The whole draft is rendered again each time: a long answer gets fewer, still smooth updates, so
                    # rendering never takes more than about a tenth of the time Claude spends writing.
                    self.draft_wait = min(max(0.08, (self.draft_sent - now) * 10, len(self.draft_text) / 200_000), 1.5)
        elif kind == "content_block_stop" and ev.get("index") == self.draft_idx:
            if self.draft_text.strip():
                self.hub.emit("draft", {"html": md_html(self.draft_text)})
            self.draft_idx, self.draft_text = None, ""

    # --- tampilan ---
    def spin_start(self, tool: str | None = None) -> None:
        self.current_tool = tool  # spinner digambar browser dari event status

    def spin_stop(self) -> None:
        pass

    def new_view(self, kind: str, session_id: str | None) -> None:
        """Lembar baru di browser: riwayat SSE dikosongkan, layar dibersihkan (event "reset"), lalu isi percakapan yang
        dilanjutkan dikirim ulang dari transkripnya: pesan, jawaban (dengan tombol salin) dan kartu tool."""
        title = ""
        if session_id:
            info = find_session(self.repo, session_id)
            title = clip(session_title(info), 120) if info else ""
        self.slot_title = title
        self.todos = []  # the plan belongs to the conversation that was left
        self.conn_note = ""
        self.hub.reset()
        history = kind == "resume" and bool(session_id)
        self.hub.emit("reset", {"kind": kind, "session": session_id or "", "title": title, "history": history})
        if history:
            with contextlib.suppress(Exception):
                self.replay_history(str(session_id))
            self.hub.emit("history_end")  # the page draws it now, the newest messages first (gui/app/09_replay.js)

    def replay_history(self, session_id: str) -> None:
        msgs = [m for m in saved_messages(session_id, str(self.repo))
                if not m.parent_tool_use_id and m.type in ("user", "assistant")]
        until = getattr(self, "view_until", None)
        if until:  # cabang /edit: tampilkan hanya sampai titik fork
            cut = next((i for i, m in enumerate(msgs) if m.uuid == until), None)
            if cut is not None:
                msgs = msgs[:cut + 1]
        for m in msgs:
            content = m.message.get("content") if isinstance(m.message, dict) else None
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else (content or [])
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                kind = b.get("type")
                if kind == "text" and (b.get("text") or "").strip():
                    text = b["text"]
                    if m.type == "assistant":
                        self.show_text(text)
                    elif text.lstrip().startswith(COMPACT_PREFIX):
                        console.print(T("[dim]─── this conversation was compacted: messages before this point were "
                                        "summarized ───[/]",
                                        "[dim]─── percakapan ini pernah dipadatkan (compact): pesan sebelum titik ini "
                                        "diringkas ───[/]"))
                    elif not internal_user_text(text):  # obrolan internal (/goal, hook) tidak ditampilkan
                        shown = visible_user_text(text)  # tanpa isi file @mention / konteks yang disisipkan
                        if shown:
                            self.hub.emit("user", {"text": shown, "uuid": m.uuid or ""})
                elif kind == "tool_use" and m.type == "assistant":
                    name, inp = b.get("name") or "", b.get("input") or {}
                    self.tool_names[b.get("id", "")] = name
                    if name in PLAN_TOOLS:
                        plan_use(self, name, b.get("id", ""), inp)
                        continue
                    if name in QUIET_TOOLS:
                        continue
                    summary, _ = self.describe_tool(name, inp)
                    cmd = inp.get("command", "") if name in ("Bash", "PowerShell") else ""
                    self.hub.emit("tool", {"id": b.get("id", ""), "name": TOOL_LABEL.get(name, name), "summary": summary,
                                           "detail": "", "nested": False, "copy": cmd if isinstance(cmd, str) else "",
                                           **step_facts(self, name, inp, history=True)})
                elif kind == "tool_result" and m.type == "user":
                    block = ToolResultBlock(tool_use_id=b.get("tool_use_id", ""), content=b.get("content"),
                                            is_error=bool(b.get("is_error")))
                    name = self.tool_names.get(block.tool_use_id, "")
                    if name in PLAN_TOOLS:
                        plan_result(self, name, block.tool_use_id, self.result_text(block), bool(block.is_error))
                        continue
                    msg = None if name in QUIET_TOOLS else self.result_summary(block)
                    if msg is not None:
                        self.hub.emit("tool_result", {"id": block.tool_use_id, "summary": msg,
                                                      "note": step_note(name, self.result_text(block), bool(block.is_error)),
                                                      "error": bool(block.is_error), "full": "", "nested": False})
        if plan_done(self) < len(self.todos):
            self.hub.emit("plan", {"items": plan_items(self)})

    def show_text(self, text: str) -> None:
        nums = [n for _, n in self.remember_answer(text)]
        self.hub.emit("assistant", {"html": md_html(text, nums), "text": text.strip("\n")})

    def show_thinking(self, text: str) -> None:
        self.hub.emit("thinking", {"text": clip(text, 20000)})

    def show_user(self, text: str, gap: bool = True) -> None:
        self.hub.emit("user", {"text": text})

    def connected_note(self, markup: str) -> None:  # technical: a tooltip on "connected" in the footer, not a line in the chat
        self.conn_note = Text.from_markup(markup).plain

    def permission_note(self, text: str) -> None:  # joins the answered permission
        self.hub.emit("answer_note", {"text": text})

    def print_tool_use(self, block: ToolUseBlock, nested: bool) -> None:
        if block.name in QUIET_TOOLS:
            return
        if block.name in PLAN_TOOLS and not nested:  # drawn as the plan above the message box, not as a step
            self.hub.emit("plan", {"items": plan_items(self)})
            return
        self.step_start[block.id] = time.monotonic()
        summary, detail = self.describe_tool(block.name, block.input or {})
        cmd = (block.input or {}).get("command", "") if block.name in ("Bash", "PowerShell") else ""
        self.hub.emit("tool", {"id": block.id, "name": TOOL_LABEL.get(block.name, block.name), "summary": summary,
                               "detail": rich_html(detail) if detail is not None else "", "nested": nested,
                               "copy": cmd if isinstance(cmd, str) else "", **step_facts(self, block.name, block.input or {})})

    def print_tool_result(self, block: ToolResultBlock, nested: bool) -> None:
        name = self.tool_names.get(block.tool_use_id, "")
        if name in PLAN_TOOLS and not nested:
            self.hub.emit("plan", {"items": plan_items(self)})
            return
        msg = None if name in QUIET_TOOLS else self.result_summary(block)
        secs = time.monotonic() - self.step_start.pop(block.tool_use_id, time.monotonic())
        if msg is None:
            return
        full = "" if name in ("Read", "Edit", "MultiEdit", "Write", "NotebookEdit") else self.result_text(block).strip("\n")
        if full.strip() == msg.strip() or (not block.is_error and len(full.splitlines()) <= 4 and len(full) <= 720):
            full = ""  # ringkasannya sudah memuat semuanya
        self.hub.emit("tool_result", {"id": block.tool_use_id, "summary": msg, "error": bool(block.is_error),
                                      "note": step_note(name, self.result_text(block), bool(block.is_error)),
                                      "took": fmt_dur(secs) if secs >= 2 else "",
                                      "full": clip(full, 30000), "nested": nested})

    # --- pertanyaan (izin, rencana, pilihan) ---
    async def ask_web(self, kind: str, title: str, body: str = "", options: Any = (),
                      reason: str | None = None, facts: dict[str, Any] | None = None) -> tuple[str | None, str]:
        """Tampilkan pertanyaan di browser dan tunggu jawabannya: (nilai pilihan atau None kalau dibatalkan, alasan)."""
        self.ask_seq += 1
        qid = f"q{self.ask_seq}"
        fut = asyncio.get_running_loop().create_future()
        self.waiters[qid] = fut
        opts = [{"value": o[0], "label": o[1], "note": o[2] if len(o) > 2 else ""} for o in options]
        self.hub.emit("ask", {"id": qid, "kind": kind, "title": title, "body": body, "options": opts, "reason": reason,
                              **({"facts": facts} if facts else {})})
        if kind in ("permission", "plan"):
            phone_notify(self, "ask", T("Claude needs your permission.", "Claude butuh izinmu.") if kind == "permission"
                         else T("Claude's plan is waiting for your approval.", "Rencana Claude menunggu persetujuanmu."))
        try:
            value, why = await fut
        except BaseException:  # mesin Claude mati / sesi disambung ulang saat kartu terbuka: tutup kartunya
            self.hub.emit("answered", {"id": qid, "value": None, "label": T("Cancelled", "Dibatalkan")})
            raise
        finally:
            self.waiters.pop(qid, None)
        label = next((o["label"] for o in opts if o["value"] == value), T("Cancelled", "Dibatalkan"))
        self.hub.emit("answered", {"id": qid, "value": value, "label": label + (f" · {why}" if why else "")})
        return value, why

    def answer(self, qid: str, value: Any, why: str = "") -> bool:
        fut = self.waiters.get(str(qid))
        if fut is None or fut.done():
            return False
        fut.set_result((None if value is None else str(value), str(why or "")))
        return True

    def cancel_questions(self) -> bool:
        pending = [f for f in self.waiters.values() if not f.done()]
        for fut in pending:
            fut.set_result((None, ""))
        return bool(pending)

    def models_payload(self) -> dict[str, Any]:
        ids = [*MODEL_ALIASES.values(), *([self.args.model] if getattr(self.args, "model", None) else [])]
        return {"models": dict(model_choices()),
                "model_info": {v: {"label": model_label(v), "older": older_model(v),
                                   "efforts": (MODEL_INFO.get(v) or MODEL_INFO.get(model_base(v)) or {}).get("efforts") or []}
                               for v in ids}}

    def models_changed(self) -> None:
        self.hub.emit("models", self.models_payload())

    def language_changed(self) -> None:
        super().language_changed()
        self.hub.emit("lang", {"lang": LANG, "modes": MODE_LABEL, "efforts": EFFORT_LABEL, **self.models_payload()})

    async def ask_questions_web(self, inp: dict[str, Any]) -> Any:
        """AskUserQuestion di browser: kartu pilihan per pertanyaan; jawabannya JSON {pertanyaan: jawaban}."""
        qs = self.questions_of(inp)
        self.ask_seq += 1
        qid = f"q{self.ask_seq}"
        fut = asyncio.get_running_loop().create_future()
        self.waiters[qid] = fut
        self.hub.emit("ask", {"id": qid, "kind": "questions", "title": T("❓ Claude asks", "❓ Claude bertanya"), "body": "",
                              "options": [], "questions": qs, "reason": None})
        phone_notify(self, "ask", T("Claude has a question for you.", "Claude punya pertanyaan untukmu."))
        try:
            value, _ = await fut
        except BaseException:
            self.hub.emit("answered", {"id": qid, "value": None, "label": T("Cancelled", "Dibatalkan")})
            raise
        finally:
            self.waiters.pop(qid, None)
        answers: dict[str, str] = {}
        if value not in (None, "skip"):
            with contextlib.suppress(ValueError, TypeError):
                raw = json.loads(value)
                texts = {q["question"] for q in qs}
                if isinstance(raw, dict):
                    answers = {str(k): oneline(str(v))[:2000] for k, v in raw.items() if k in texts and str(v).strip()}
        if value is None:
            self.hub.emit("answered", {"id": qid, "value": None, "label": T("Cancelled", "Dibatalkan")})
            return self.cancelled(T("Claude's question", "Pertanyaan Claude"))
        if not answers:
            self.hub.emit("answered", {"id": qid, "value": "skip", "label": T("Claude decides", "Claude memutuskan sendiri")})
            return PermissionResultDeny(message=SKIP_ANSWER_MSG)
        self.hub.emit("answered", {"id": qid, "value": "", "answers": answers, "label": " · ".join(answers.values())})
        return self.questions_result(inp, answers)

    async def can_use_tool(self, tool: str, inp: dict[str, Any], ctx: ToolPermissionContext) -> Any:
        if tool == "AskUserQuestion":
            return await self.ask_questions_web(inp)
        if tool in self.session_allow:
            return PermissionResultAllow()
        if tool == "ExitPlanMode":
            ans, why = await self.ask_web(
                "plan", T("📋 Claude's plan", "📋 Rencana dari Claude"),
                md_html(await self.plan_text(inp) or T("(empty plan)", "(rencana kosong)")),
                [("1", T("Yes, start and auto-accept edits", "Ya, mulai dan auto-terima edit")),
                 ("2", T("Yes, but ask before each edit", "Ya, tapi tanya dulu setiap edit")),
                 ("no", T("No, keep planning", "Tidak, lanjut merencanakan"))],
                reason=T("What should change in the plan?", "Apa yang perlu diubah dari rencananya?"))
            return self.cancelled(T("Plan approval", "Persetujuan rencana")) if ans is None else self.plan_answer(ans, why)
        title, body, suggestions, rules, where = self.permission_view(tool, inp, ctx)
        note = (T(f"saved in {where}", f"disimpan di {where}") if where else "") if rules else \
            T("until claude-code-mini closes", "sampai claude-code-mini ditutup")
        ans, why = await self.ask_web(
            "permission", f"🔐 {title}", rich_html(body),
            [("yes", T("Yes", "Ya")),
             ("always", T(f"Yes, and don't ask again for {rules or tool}", f"Ya, dan jangan tanya lagi untuk {rules or tool}"),
              note),
             ("no", T("No, and tell Claude what to do instead", "Tidak, dan beri tahu Claude harus bagaimana"))],
            reason=T("Tell Claude what to do instead (optional)", "Kasih tahu Claude harus gimana (opsional)"),
            facts=permission_facts(self, tool, inp, ctx))
        self.step_start[getattr(ctx, "tool_use_id", None) or ""] = time.monotonic()  # the time you took to answer isn't the step's
        return self.cancelled(T(f"{tool} permission", f"Izin {tool}")) if ans is None else self.permission_answer(tool, ans, suggestions, rules, why)

    async def ask_danger(self, cmd: str, why: str) -> tuple[bool, str]:
        ans, reason = await self.ask_web(
            "permission", danger_title(why), rich_html(danger_panel(cmd, why).renderable, width=4000),  # the page wraps
            [("yes", T("Yes, run it this once", "Ya, jalankan sekali ini")),
             *([("again", jev_again())] if isinstance(why, JevDoubt) else []),
             ("no", T("No, and tell Claude what to do instead", "Tidak, dan beri tahu Claude harus bagaimana"))],
            reason=T("Tell Claude what to do instead (optional)", "Kasih tahu Claude harus gimana (opsional)"))
        if ans == "again":
            self.jev_ok.add(cmd)
        return ans in ("yes", "again"), reason

    def cancelled(self, what: str) -> PermissionResultDeny:
        console.print(T(f"[yellow]✗ {what} cancelled[/]", f"[yellow]✗ {what} dibatalkan[/]"))
        if self.fg_active:
            self.interrupted = True
        return PermissionResultDeny(message=T("The user cancelled this request.", "User membatalkan permintaan ini."),
                                    interrupt=self.fg_active)

    def busy(self) -> bool:
        return super().busy() or self.shell_proc is not None  # !command yang sedang jalan juga "sibuk"

    def interrupt_turn(self) -> bool:
        if self.cancel_questions():  # pertanyaan izin yang menunggu dibatalkan (sekaligus menghentikan giliran)
            return True
        if self.shell_proc is not None:  # !command yang sedang jalan: Stop / Esc mematikannya
            self.shell_stopped = True
            threading.Thread(target=kill_tree, args=(self.shell_proc,), daemon=True).start()
            return True
        return super().interrupt_turn()

    async def choose(self, title: str, labels: list[str]) -> int | None:
        value, _ = await self.ask_web("choice", title, "", [(str(i), lab) for i, lab in enumerate(labels)]
                                      + [("cancel", T("Cancel", "Batal"))])
        return int(value) if value and value.isdigit() else None

    async def pick_session(self, exclude: str | None = None) -> str | None:
        sessions = session_list(self.repo, exclude)
        if not sessions:
            return None
        i = await self.choose(T("Resume an earlier conversation in this folder:", "Lanjutkan percakapan lama di folder ini:"),
                              [label for _, label in sessions])
        return sessions[i][0] if i is not None else None

    # --- status untuk browser ---
    def status_snapshot(self) -> dict[str, Any]:
        auto = self.auto_running()
        if self.fg_active:
            working = self.status_text().plain
        elif auto:
            working = self.auto_text()
        elif self.shell_proc is not None:
            working = T("! command running… (esc to interrupt)", "! command sedang berjalan… (esc untuk berhenti)")
        else:
            working = ""
        esc = r"esc (?:untuk berhenti|to (?:interrupt|stop|cancel))"  # GUI: tombol "Stop Esc" (both languages)
        working = re.sub(rf"\s*·\s*{esc}(?=\))|\s*\({esc}\)", "", working)
        g = self.goal
        return {
            "busy": self.working(), "working": working, "asking": bool(self.waiters),
            # nothing special to report: the page then says itself what Claude is doing, from the step that is running
            "stats": " · ".join(self.turn_stats()) if self.fg_active and not (
                self.goal or self.waiting_bg or self.retry_text() or self.active_fg_agent()) else "",
            "mode": self.args.mode, "mode_label": MODE_LABEL.get(self.args.mode, self.args.mode), "model": self.args.model, "effort": self.args.effort or "",
            "cost": f"${self.cost_total:.4f}", "ctx": None if self.ctx_pct is None else round(self.ctx_pct),
            "goal": (f"🎯 {clip(oneline(g.condition), 60)} · {g.checks} {T('checks', 'cek')}"
                     + (T(" · ⏸ paused", " · ⏸ dijeda") if g.paused else "")) if g else "",
            "pending": [label for _, label in list(self.sent_pending)], "queued": list(self.prompt.queue),
            "tasks": [self.task_line(t, 160).plain.strip() for t in self.running_bg()],
            "session": self.session_id or "",
            "git": self.git_badge(), "is_git": self.git_top not in (None, False),
            "cost_all": (f"${self.app.total_cost():.4f}" if getattr(self, "app", None) is not None and len(self.app.slots) > 1 else ""),
            "worktree": (self.worktree or {}).get("name", ""), "ci": self.ci_status,
            "limit": self.limit_label() if self.limit_at else "",
            "edits": edits_label(self),
            "sleeping": bool(getattr(self, "sleeping", False)), "stuck": self.stuck, "stuck_n": self.stuck_n,
            "conn": self.conn_note,
        }

    async def show_turn_changes(self, files: list[dict[str, Any]]) -> None:
        """GUI: kartu "N file berubah" dengan tombol ke panel Perubahan dan Commit."""
        self.hub.emit("changes", {"files": [{"path": f["path"], "status": f["status"]} for f in files[:200]],
                                  "add": sum(f["add"] for f in files), "del": sum(f["del"] for f in files)})

    def on_checkpoint(self, uuid: str, label: str) -> None:
        self.hub.emit("checkpoint", {"uuid": uuid, "text": label})

    def notify_done(self, text: str) -> None:
        phone_notify(self, "event", text)
        self.hub.emit("notice", {"text": text})

    def hello(self) -> dict[str, Any]:
        return {"slot": getattr(self, "slot_id", ""), "repo": str(self.repo), "name": self.repo.name or str(self.repo), "modes": MODE_LABEL,
                "cycle": MODE_CYCLE, **self.models_payload(), "efforts": EFFORT_LABEL, "windows": WINDOWS,
                "update": self.app.update.snapshot() if getattr(self, "app", None) else {}, "lang": LANG, "langs": LANGS, "speak": bool(load_prefs().get("speak", False)),
                "katex": f"/lib/{KATEX}/"}

    def completions(self, text: str) -> list[dict[str, str]]:
        """Saran untuk kolom chat: /perintah di awal baris, @path di mana saja."""
        word = LAST_WORD.search(text).group(0)  # type: ignore[union-attr]
        if word.startswith("/") and text.lstrip() == word:
            # every match (the list scrolls): a cut at 60 in alphabetical order hid the commands from /t… on
            return [{"value": it["name"] + " ", "label": it["name"], "meta": clip_words(it["meta"], 240), "group": it["group"],
                     "alias": it["alias"]} for it in menu_items(self.prompt.commands, word)][:300]
        if word.startswith("@"):
            with contextlib.suppress(OSError, RuntimeError):
                return [{"value": m, "label": m.strip(), "meta": ""} for m in self.prompt.path_matches(word)][:60]
        return []

    async def handle_api(self, action: str, body: dict[str, Any]) -> dict[str, Any]:
        if action == "send":
            text = str(body.get("text") or "").strip()
            if not text:
                return {"ok": False}
            if self.busy():  # Claude bekerja: pesan susulan / antre / perintah ringan, sama seperti di terminal
                self.submit_while_busy(text)
            else:
                self.prompt.submit(text)  # gemanya dicetak saat pesan diambil loop utama (WebPrompt.read)
        elif action == "stop":
            self.interrupt_turn()
        elif action == "answer":
            return {"ok": self.answer(str(body.get("id")), body.get("value"), str(body.get("reason") or ""))}
        elif action == "mode":
            mode = str(body.get("mode") or "")
            if mode == "cycle":
                self.cycle_mode()
            elif mode in MODES:
                before, self.args.mode = self.args.mode, mode
                remember_choice(self, "mode", mode)
                if self.client:
                    asyncio.ensure_future(self.push_mode(mode, before))
        elif action == "model":
            model = str(body.get("model") or "")
            model, alias = resolve_model(model)
            alias = alias or next((k for k, v in MODEL_ALIASES.items() if v == model), None)
            if model and model != self.args.model:
                try:
                    if self.client:
                        await self.client.set_model(model)
                    self.args.model = model
                    self.args.model_alias = alias
                    remember_choice(self, "model", alias or model)
                    console.print(T(f"[green]✓ Model switched to {model}[/]", f"[green]✓ Model diganti ke {model}[/]"))
                except Exception as e:
                    err = rich_escape(str(e) or type(e).__name__)
                    console.print(T(f"[red]✗ Could not switch the model: {err}[/]", f"[red]✗ Gagal mengganti model: {err}[/]"))
        elif action == "lang":  # GUI language menu: every open conversation switches together
            code = lang_code(body.get("lang"))
            if code is None:
                return {"ok": False, "error": T("unknown language", "bahasa tidak dikenal")}
            set_lang(code)
            self.language_changed()
        elif action == "effort":
            level = str(body.get("effort") or "")
            if level not in EFFORTS and level != "":
                return {"ok": False, "error": T("unknown effort", "effort tidak dikenal")}
            if level != (self.args.effort or ""):
                return {"ok": await set_effort(self.client, self, level)}
        elif action == "complete":
            return {"items": self.completions(str(body.get("text") or ""))}
        elif action == "rename":  # sidebar: ganti nama percakapan
            sid, title = str(body.get("id") or ""), oneline(str(body.get("title") or ""))[:100]
            err = await self.check_session(sid)
            if err or not title:
                return {"ok": False, "error": err or T("The name can't be empty.", "Nama tidak boleh kosong.")}
            try:
                await asyncio.to_thread(rename_session, sid, title, str(self.repo))
            except Exception as e:
                return {"ok": False, "error": T(f"Could not rename: {e}", f"Gagal mengganti nama: {e}")}
        elif action == "delete":  # sidebar: hapus percakapan (browser sudah minta konfirmasi)
            sid = str(body.get("id") or "")
            err = await self.check_session(sid)
            if not err and sid == self.session_id:
                err = T("The open conversation can't be deleted. Switch to or start another conversation first.",
                        "Percakapan yang sedang dibuka tidak bisa dihapus. Pindah atau mulai percakapan baru dulu.")
            if err:
                return {"ok": False, "error": err}
            try:
                await asyncio.to_thread(delete_session, sid, str(self.repo))
            except Exception as e:
                return {"ok": False, "error": T(f"Could not delete: {e}", f"Gagal menghapus: {e}")}
        elif action == "changes":  # panel Perubahan: daftar file + diff (giliran terakhir / belum masuk commit / branch)
            view = str(body.get("view") or "uncommitted")
            data = await asyncio.to_thread(collect_changes, self, view if view in DIFF_VIEWS else "uncommitted")
            data.setdefault("files", [])
            return data
        elif action == "usage":  # dashboard biaya (30 hari, dari catatan lokal)
            return {"ok": True, **(await asyncio.to_thread(usage_stats))}
        elif action == "actions":  # menu Aksi: script proyek dari .claude-code-mini.json / t3.json
            acts, src = await asyncio.to_thread(load_actions, self.repo)
            return {"items": [{"name": str(a["name"])[:80], "command": clip(str(a["command"]), 160), "source": src}
                              for a in acts]}
        elif action == "upload":  # lampiran dari browser -> file di UPLOAD_DIR, dibaca Claude dengan Read
            return await asyncio.to_thread(save_upload, str(body.get("name") or ""), str(body.get("data") or ""))
        elif action == "sessions":  # sidebar riwayat: percakapan di folder ini, terbaru dulu (limit 0 = semuanya)
            limit = body.get("limit", 60)
            limit = max(0, limit) if isinstance(limit, int) else 60
            pins = await asyncio.to_thread(pinned_sessions)
            infos, more = await asyncio.to_thread(history_page, self.repo, limit, pins)
            return {"current": self.session_id or "", "more": more, "items": [
                {"id": s.session_id, "title": clip(session_title(s), 120), "when": ago(s.last_modified),
                 "ts": epoch_seconds(s.last_modified), "branch": s.git_branch or "", "pinned": s.session_id in pins}
                for s in infos]}
        else:
            extra = await gui_extra_api(self, action, body)
            return extra if extra is not None else {"ok": False, "error": "unknown action"}
        return {"ok": True}


