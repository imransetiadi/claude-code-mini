class UIViewMixin:
    """Bagian UI: format tampilan tool (diff, todo, ringkasan hasil), tampilan pesan, dan event tugas background.
    Digabung ke class UI (30_ui.py); WebUI menimpa sebagian method-nya untuk browser."""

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

    def edit_rows(self, path: str, old: str, new: str) -> tuple[list[tuple[int | None, str, str]], int, int]:
        """An edit as rows (line number, "+" / "-" / " " / "⋮", text), plus the lines added and removed."""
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
        return rows, adds, dels

    def edit_view(self, path: str, old: str, new: str, max_lines: int = 14) -> Group:
        rows, adds, dels = self.edit_rows(path, old, new)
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
            body.append(T(f"… +{len(rows) - max_lines} more diff lines\n", f"… +{len(rows) - max_lines} baris diff lagi\n"),
                        style="dim")
        body.rstrip()
        parts = []
        if adds:
            parts.append(T(f"added {adds} line{'s' if adds != 1 else ''}", f"ditambah {adds} baris"))
        if dels:
            parts.append(T(f"removed {dels} line{'s' if dels != 1 else ''}", f"dihapus {dels} baris"))
        summary = Text(", ".join(parts).capitalize() or T("No changes", "Tanpa perubahan"), style="dim")
        return Group(summary, body)

    @staticmethod
    def write_view(content: str, max_lines: int = 6) -> Text:
        lines = content.splitlines()
        width = len(str(min(len(lines), max_lines))) if lines else 1
        t = Text(T(f"Writing {many(len(lines), 'line')}\n", f"Menulis {len(lines)} baris\n"), style="dim")
        for i, line in enumerate(lines[:max_lines], 1):
            t.append(f"{i:>{width}}  ", style="dim")
            t.append(clip(line, 150) + "\n")
        if len(lines) > max_lines:
            t.append(T(f"… +{many(len(lines) - max_lines, 'line')}\n", f"… +{len(lines) - max_lines} baris\n"), style="dim")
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
                s += T(f", lines {inp.get('offset', 1)}", f", baris {inp.get('offset', 1)}") + (f"+{inp['limit']}" if inp.get("limit") else "")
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
                views.append(Text(T(f"… +{len(edits) - 3} more edits", f"… +{len(edits) - 3} edit lagi"), style="dim"))
            return T(f"{self.rel(path)}, {len(edits)} edit{'s' if len(edits) != 1 else ''}",
                     f"{self.rel(path)}, {len(edits)} edit"), Group(*views)
        if name == "NotebookEdit":
            return self.rel(inp.get("notebook_path", "")), None
        if name in ("Bash", "PowerShell"):  # PowerShell: tool shell Claude Code di Windows tanpa Git Bash
            desc = inp.get("description")
            cmd = inp.get("command", "")
            if full:
                return "", Group(Text(cmd, style="bold"), *([Text(desc, style="dim")] if desc else []))
            extra = T(" (background)", " (latar belakang)") if inp.get("run_in_background") else ""
            return clip(cmd, 300) + extra, (Text(desc, style="dim") if desc else None)
        if name in ("Glob", "Grep"):
            s = f'"{inp.get("pattern", "")}"'
            if inp.get("path"):
                s += T(f" in {self.rel(inp['path'])}", f" di {self.rel(inp['path'])}")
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
            return T(f"{inp.get('delaySeconds', '?')}s · {clip(str(inp.get('reason', '')), 100)}",
                     f"{inp.get('delaySeconds', '?')} detik · {clip(str(inp.get('reason', '')), 100)}"), None
        if name == "TodoWrite":
            return "", self.todo_view(inp.get("todos", []))
        if name in PLAN_TOOLS:
            return plan_note(self, name, inp)
        if name == "Skill":
            return inp.get("skill", inp.get("command", "")), None
        if name == "ToolSearch":
            return inp.get("query", ""), None
        if name == "ExitPlanMode":
            return "", None  # rencananya ditampilkan di panel persetujuan
        if name == "AskUserQuestion":  # pertanyaannya tampil di panel pertanyaan
            qs = [q for q in inp.get("questions") or [] if isinstance(q, dict)]
            return clip(oneline(str(qs[0].get("question") or "")), 120) if len(qs) == 1 else T(f"{len(qs)} questions", f"{len(qs)} pertanyaan"), None
        return clip(json.dumps(inp, ensure_ascii=False), 400 if full else 160), None

    def on_stream(self, msg: Any) -> None:
        """Potongan jawaban yang sedang ditulis Claude. Terminal: tidak dipakai (jawaban dicetak utuh)."""

    def models_changed(self) -> None:
        """Daftar model dari mesin Claude Code sudah dimuat. GUI: daftar pilihan model diperbarui."""

    def language_changed(self) -> None:
        """/language switched the interface language: refresh texts this UI copied earlier (command help, Tab)."""
        for name, desc in LOCAL_COMMANDS.items():
            self.prompt.commands[name] = desc

    def new_view(self, kind: str, session_id: str | None) -> None:
        """Percakapan berganti ("clear" = baru, "resume" = lanjutkan). Terminal: cuplikan riwayat di bawah yang lama.
        GUI (WebUI): layar dibersihkan dan isi percakapan yang dilanjutkan ditampilkan lengkap."""
        self.todos = []  # the plan belongs to the conversation that was left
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
        body = "\n".join(lines[:6]) + (T(f"\n… +{many(len(lines) - 6, 'line')}", f"\n… +{len(lines) - 6} baris") if len(lines) > 6 else "")
        console.print(Text(T("✻ Thinking…", "✻ Berpikir…"), style="dim italic"))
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
                parts.append(T("[image]", "[gambar]"))
        return "\n".join(parts)

    def print_tool_result(self, block: ToolResultBlock, nested: bool) -> None:
        no = block.tool_use_id in self.refused  # the engine's text is an instruction for Claude
        msg = T("Not run", "Tidak dijalankan") if no else self.result_summary(block)
        if msg is not None:
            console.print(Padding(Text(f"⎿  {msg}", style="red" if block.is_error and not no else "dim"), (0, 0, 0, 6 if nested else 2)))

    def result_summary(self, block: ToolResultBlock) -> str | None:
        """Ringkasan hasil tool (baris "⎿ …"); None = tidak perlu ditampilkan."""
        name = self.tool_names.get(block.tool_use_id, "")
        if name == "AskUserQuestion":  # pertanyaan & jawabannya (atau "Claude memutuskan sendiri") sudah tampil
            return None
        text = self.result_text(block).strip("\n")
        if block.is_error:
            return "Error: " + clip(text.splitlines()[0] if text else T("failed", "gagal"), 300)
        if name in PLAN_TOOLS:
            return None
        task = self.task_by_tool.get(block.tool_use_id)
        if name == "Read":
            msg = T(f"Read {many(len(text.splitlines()), 'line')}", f"Membaca {len(text.splitlines())} baris")
        elif name in ("Edit", "MultiEdit", "Write", "NotebookEdit"):
            msg = T("Saved", "Tersimpan")
        elif name in ("Task", "Agent"):
            msg = self.agent_result(text, task)
        elif task is not None and task.background:  # Bash / Monitor yang dijalankan di background
            m = re.search(r"written to: (\S+)", text)
            if m and not task.output_file:
                task.output_file = m.group(1).rstrip(".")
            msg = T(f"Running in the background as #{task.num} · live progress shown, details: /tasks {task.num}",
                    f"Berjalan di background sebagai #{task.num} · progres tampil live, detail: /tasks {task.num}")
        else:
            lines = text.splitlines() or [T("(no output)", "(tidak ada output)")]
            shown = [clip(x, 180) for x in lines[:4]]
            if len(lines) > 4:
                shown.append(T(f"… +{many(len(lines) - 4, 'line')}", f"… +{len(lines) - 4} baris"))
            msg = "\n   ".join(shown)
        return msg

    @staticmethod
    def agent_result(text: str, task: BgTask | None) -> str:
        """Hasil tool Agent: 'Selesai (3 tool · 12.3k token · 8s)' + awal laporannya (tanpa metadata internal)."""
        if text.startswith("Async agent launched"):
            num = T(f" as #{task.num}", f" sebagai #{task.num}") if task else ""
            return T(f"Running in the background{num} · live progress below the prompt, details: /tasks",
                     f"Berjalan di background{num} · progres tampil live di bawah prompt, detail: /tasks")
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
        head = T(f"Done ({many(tools, 'tool use')} · {fmt_tokens(tokens)} tokens · {fmt_dur(dur)})",
                 f"Selesai ({tools} tool · {fmt_tokens(tokens)} token · {fmt_dur(dur)})")
        shown = [clip(x, 180) for x in lines[:3]] + ([T(f"… +{many(len(lines) - 3, 'line')}", f"… +{len(lines) - 3} baris")] if len(lines) > 3 else [])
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
                                                      kind=TASK_KIND.get(ttype, ttype or T("task", "tugas")),
                                                      desc=msg.description or "")
                if parent:
                    parent.note(T(f"▸ started #{t.num} {t.label.lower()}: {clip(t.desc, 80)}",
                                      f"▸ memulai #{t.num} {t.label.lower()}: {clip(t.desc, 80)}"))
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
                self.tasks[tid] = BgTask(id=tid, num=self.task_seq, kind=TASK_KIND.get(ttype, ttype or T("task", "tugas")),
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
        line = Text.assemble((f"{icon} ", style), (f"#{t.num} ", "bold"), (T(f"Background {t.label.lower()} {word}: ", f"{t.label} background {word}: "), style),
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
                    first = (self.result_text(b).strip().splitlines() or [T("failed", "gagal")])[0]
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


