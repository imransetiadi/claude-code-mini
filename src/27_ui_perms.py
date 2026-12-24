# Alasan izin dari Claude Code yang hanya mengulang "perlu persetujuan" (tidak menambah informasi): disembunyikan.
GENERIC_PERM_REASON = re.compile(r"^(this )?(command|tool|operation|action)?\s*(requires?|needs?) (user )?(approval|permission|confirmation)\.?$", re.I)
PERM_REASON_ID = {
    "this command contains multiple operations": "command ini berisi beberapa operasi",
    "path is outside allowed working directories": "path di luar folder yang diizinkan",
}


def perm_reason(reason: Any) -> str:
    """Alasan izin yang layak ditampilkan (bahasa Indonesia bila dikenal), atau "" kalau generik/kosong."""
    text = str(reason or "").strip()
    if not text or GENERIC_PERM_REASON.match(text):
        return ""
    return T(text, PERM_REASON_ID.get(text.rstrip(".").lower(), text))  # English: the engine's own text


class UIPermissionMixin:
    """Bagian UI: izin tool (can_use_tool), AskUserQuestion, dan persetujuan rencana (mode plan)."""

    # ---------- izin tool ----------
    @staticmethod
    def describe_suggestions(suggestions: list[PermissionUpdate]) -> tuple[str, str]:
        """Ubah saran izin dari Claude Code jadi teks: (aturan, tempat disimpan)."""
        where_map = {
            "localSettings": ".claude/settings.local.json",
            "projectSettings": ".claude/settings.json",
            "userSettings": "~/.claude/settings.json",
            "session": T("this session", "sesi ini"),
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
            return self.cancelled(T("Plan approval", "Persetujuan rencana") if tool == "ExitPlanMode"
                                  else T(f"{tool} permission", f"Izin {tool}"))

        def question() -> Any:
            self.bell("ask")
            if tool == "ExitPlanMode":
                return self.ask_plan(inp)
            if tool == "AskUserQuestion":
                return self.ask_questions(inp)
            return self.ask_tool(tool, inp, ctx)

        return await self.run_question(question)

    async def run_question(self, question: Any) -> Any:
        """Run a question for the user in the terminal (a permission, a plan, a dangerous command): above the prompt
        when it is active, otherwise with the spinner paused and Ctrl+C cancelling the question."""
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

    async def ask_danger(self, cmd: str, why: str) -> tuple[bool, str]:
        """Dangerous command guard (/guard): (run it?, what to tell Claude otherwise)."""
        if not is_terminal(sys.stdin):  # -p in a script or CI: nobody can approve it
            jev = isinstance(why, JevDoubt)
            console.print(T(f"[yellow]✗ {'Command blocked after a doubt from Jev' if jev else 'Dangerous command blocked'}: it "
                            f"{why}.[/] [dim]Nobody can approve it without a terminal. Turn "
                            f"{'Jev off with CCMINI_JEV=off' if jev else 'the guard off with --no-guard or CCMINI_GUARD=off'} if "
                            "this is intended.[/]",
                            f"[yellow]✗ {'Command diblokir karena Jev ragu' if jev else 'Command berbahaya diblokir'}: command ini "
                            f"{why}.[/] [dim]Tidak ada yang bisa menyetujuinya tanpa terminal. Matikan "
                            f"{'Jev dengan CCMINI_JEV=off' if jev else 'penjaganya dengan --no-guard atau CCMINI_GUARD=off'} "
                            "kalau memang disengaja.[/]"))
            return False, T(f"Blocked: this command {why}, and no user is present to approve it.",
                            f"Diblokir: command ini {why}, dan tidak ada user yang bisa menyetujuinya.")

        def question() -> tuple[bool, str]:
            self.bell("ask")
            console.print(danger_panel(cmd, why))
            lines = [T("Yes, run it this once", "Ya, jalankan sekali ini"),
                     *([jev_again()] if isinstance(why, JevDoubt) else []),
                     T("No, and tell Claude what to do instead", "Tidak, dan beri tahu Claude harus bagaimana")]
            n = len(lines)
            keys = "/".join(str(i + 1) for i in range(n))
            ans = choose_menu([f"[bold]{i}[/] {line}" for i, line in enumerate(lines, 1)],
                              T(f"[red]Run it?[/] [dim]\\[{keys}, Enter={n}][/] › ", f"[red]Jalankan?[/] [dim]\\[{keys}, Enter={n}][/] › "),
                              default=n - 1).strip().lower()
            if n == 3 and ans == "2":
                self.jev_ok.add(cmd)
                return True, ""
            if ans in ("1", "y", "ya", "yes"):
                return True, ""
            why_not = "" if ans == CANCEL else ask(T("[dim]Tell Claude what to do instead (optional, Enter to skip):[/] ",
                                                     "[dim]Kasih tahu Claude harus gimana (opsional, Enter untuk lewati):[/] "))
            return False, "" if why_not == CANCEL else why_not

        return await self.run_question(question)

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
            console.print(T(f"[yellow]✗ {what} denied: no terminal to answer.[/] "
                            "[dim]Set up permission rules in .claude/settings.json, or use --yolo in a sandbox.[/]",
                            f"[yellow]✗ {what} ditolak: tidak ada terminal untuk menjawab.[/] "
                            "[dim]Siapkan aturan izin di .claude/settings.json, atau pakai --yolo di sandbox.[/]"))
            why = T("No user can approve this request (running without a terminal).",
                    "Tidak ada user yang bisa menyetujui permintaan ini (berjalan tanpa terminal).")
        else:
            console.print(T(f"[yellow]✗ {what} cancelled (Ctrl+C)[/]", f"[yellow]✗ {what} dibatalkan (Ctrl+C)[/]"))
            why = T("The user cancelled this request (Ctrl+C).", "User membatalkan permintaan ini (Ctrl+C).")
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
        reason = perm_reason(getattr(ctx, "decision_reason", None))
        if reason:
            body.append(Text(T(f"Reason: {reason}", f"Alasan: {reason}"), style="dim"))
        if getattr(ctx, "blocked_path", None):
            body.append(Text(T(f"Outside the allowed directories: {ctx.blocked_path}",
                               f"Di luar folder yang diizinkan: {ctx.blocked_path}"), style="dim"))
        title = getattr(ctx, "title", None) or T("Claude needs your permission", "Claude minta izin")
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
        lines = [T("[bold]1[/] Yes", "[bold]1[/] Ya")]
        if rules:
            lines.append(T(f"[bold]2[/] Yes, and don't ask again for [bold]{rich_escape(rules)}[/]",
                           f"[bold]2[/] Ya, dan jangan tanya lagi untuk [bold]{rich_escape(rules)}[/]")
                         + (T(f" [dim](saved in {rich_escape(where)})[/]", f" [dim](disimpan di {rich_escape(where)})[/]")
                            if where else ""))
        else:
            lines.append(T(f"[bold]2[/] Yes, and don't ask again for [bold]{rich_escape(tool)}[/] "
                           "[dim](until you exit)[/]",
                           f"[bold]2[/] Ya, dan jangan tanya lagi untuk [bold]{rich_escape(tool)}[/] "
                           "[dim](sampai script ditutup)[/]"))
        lines.append(T("[bold]3[/] No, and tell Claude what to do differently",
                       "[bold]3[/] Tidak, dan beri tahu Claude harus bagaimana"))
        ans = choose_menu(lines, T("[yellow]Choose[/] [dim]\\[1/2/3, Enter=1][/] › ",
                                   "[yellow]Pilih[/] [dim]\\[1/2/3, Enter=1][/] › ")).strip().lower()
        if ans == CANCEL:
            return self.cancelled(T(f"{tool} permission", f"Izin {tool}"))
        why = ""
        if ans not in ("", "1", "y", "ya", "yes", "2", "a", "always", "selalu"):
            why = ask(T("[dim]Tell Claude what to do differently (optional, Enter to skip):[/] ",
                        "[dim]Kasih tahu Claude harus gimana (opsional, Enter untuk lewati):[/] "))
            ans, why = "no", ("" if why == CANCEL else why)
        return self.permission_answer(tool, ans, suggestions, rules, why)

    def permission_note(self, text: str) -> None:
        """What a permission answer changed from now on."""
        console.print(f"[dim]✓ {rich_escape(text)}[/]")

    def permission_answer(self, tool: str, ans: str, suggestions: list[Any], rules: str, why: str = "") -> Any:
        """Jawaban izin -> hasil untuk Claude Code. ans: "1"/"yes" = ya, "2"/"always" = jangan tanya lagi, lainnya = tidak."""
        if ans in ("", "1", "y", "ya", "yes"):
            return PermissionResultAllow()
        if ans in ("2", "a", "always", "selalu"):
            if rules:
                self.permission_note(T(f"Rule added: {rules}", f"Aturan ditambahkan: {rules}"))
                for s in suggestions:  # saran bisa ikut mengganti mode (mis. acceptEdits) -> sinkronkan footer
                    if s.type == "setMode" and s.mode:
                        self.args.mode = s.mode
                return PermissionResultAllow(updated_permissions=suggestions)
            self.session_allow.add(tool)
            self.permission_note(T(f"{tool} allowed without asking until you exit.",
                                   f"{tool} diizinkan tanpa tanya sampai keluar dari script."))
            return PermissionResultAllow()
        return PermissionResultDeny(message=why or T(f"The user denied the use of {tool}. Ask what to do instead.",
                                                     f"User menolak penggunaan {tool}. Tanyakan alternatifnya."))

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
        console.print(T("[yellow]? Claude asked a question, but there is no terminal to answer: Claude was told to "
                        "decide on its own.[/]",
                        "[yellow]? Claude bertanya, tapi tidak ada terminal untuk menjawab: Claude diminta "
                        "memutuskan sendiri.[/]"))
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
            choices.append(Text.assemble((f"{n + 1}. ", "bold"), (T("Other", "Lainnya"), "bold"),
                                         (T("  type your own answer", "  ketik jawabanmu sendiri"), "dim")))
            title = T("❓ Claude asks", "❓ Claude bertanya") + (f" ({i}/{len(qs)})" if len(qs) > 1 else "") + \
                    (f" · {rich_escape(q['header'])}" if q["header"] else "")
            console.print(Panel(Text(q["question"], style="bold"), title=title, title_align="left", border_style="cyan"))
            hint = (T(f"1-{n + 1}, several allowed e.g. 1,3", f"1-{n + 1}, boleh beberapa mis. 1,3") if q["multi"]
                    else f"1-{n + 1}, Enter=1") + T(", or just type your answer", ", atau langsung ketik jawabanmu")
            while True:
                ans = choose_menu(choices, T(f"[cyan]Answer[/] [dim]\\[{hint}][/] › ", f"[cyan]Jawab[/] [dim]\\[{hint}][/] › "),
                                  multi=q["multi"])
                if ans == CANCEL:
                    return self.cancelled(T("Claude's question", "Pertanyaan Claude"))
                picks = [1] if not ans and n else self.parse_choice(ans, n, q["multi"])
                if picks is None and re.fullmatch(r"[\d,\s]+", ans):
                    console.print(T(f"[yellow]Pick a number 1-{n + 1}", f"[yellow]Pilih nomor 1-{n + 1}")
                                  + ("" if q["multi"] else T(" (just one)", " (satu saja)")) + ".[/]")
                    continue
                if picks is None:  # teks bebas = jawaban sendiri
                    answer = ans
                else:
                    labels = [opts[k - 1]["label"] for k in picks if k <= n]
                    if n + 1 in picks:
                        own = ask(T("[dim]Your answer:[/] ", "[dim]Jawabanmu:[/] "), raw=True)
                        if own == CANCEL:
                            return self.cancelled(T("Claude's question", "Pertanyaan Claude"))
                        if own:
                            labels.append(own)
                    answer = ", ".join(labels)
                if answer:
                    break
                console.print(T("[yellow]The answer is empty. Pick a number or type your answer.[/]",
                                "[yellow]Jawabannya kosong. Pilih nomor atau ketik jawabanmu.[/]"))
            answers[q["question"]] = answer
            console.print(f"[dim]  → {rich_escape(answer)}[/]")
        return self.questions_result(inp, answers)

    def ask_plan(self, inp: dict[str, Any]) -> Any:
        console.print(Panel(Markdown(inp.get("plan") or T("(empty plan)", "(rencana kosong)")),
                            title=T("📋 Claude's plan", "📋 Rencana dari Claude"), title_align="left", border_style="cyan"))
        ans = choose_menu([T("[bold]1[/] Yes, start and auto-accept edits", "[bold]1[/] Ya, mulai dan auto-terima edit"),
                           T("[bold]2[/] Yes, but ask before each edit", "[bold]2[/] Ya, tapi tanya dulu setiap edit"),
                           T("[bold]3[/] No, keep planning", "[bold]3[/] Tidak, lanjut merencanakan")],
                          T("[yellow]Approve the plan?[/] [dim]\\[1/2/3, Enter=1][/] › ",
                            "[yellow]Setujui rencana?[/] [dim]\\[1/2/3, Enter=1][/] › ")).strip().lower()
        if ans == CANCEL:
            return self.cancelled(T("Plan approval", "Persetujuan rencana"))
        if ans in ("", "1", "y", "ya", "yes", "2"):
            return self.plan_answer(ans)
        why = ask(T("[dim]What should change in the plan?[/] ", "[dim]Apa yang perlu diubah dari rencananya?[/] "))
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
        return PermissionResultDeny(message=why or T("The user hasn't approved this plan yet. Ask what needs to change.",
                                                     "User belum setuju dengan rencana ini. Tanyakan apa yang perlu diubah."))


