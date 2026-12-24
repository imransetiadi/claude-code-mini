
# ---------- ideas adopted from jcode (https://github.com/1jehuang/jcode) ----------
# 1. a notice when the prompt cache had gone cold · 2. a guard for dangerous shell commands · 3. a nudge when Claude
# stops with todos unfinished (/poke) · 4. /btw side questions · 5. per-reply and per-conversation statistics ·
# 6. /catchup · 7. a notice when another GUI conversation changes a file this one has read.
try:
    from claude_agent_sdk import HookMatcher
except ImportError:  # old SDK: no PreToolUse hooks -> the guard only works through permission prompts
    HookMatcher = None  # type: ignore[assignment,misc]

CACHE_TTL = 300  # seconds: the default lifetime of Anthropic's prompt cache
CACHE_COLD_MIN = 4096  # tokens written to the cache in the first call of a turn before "cold" is worth a notice
EDIT_TOOLS = ("Edit", "MultiEdit", "Write", "NotebookEdit")
POKE_MAX = 2  # nudges per message from the user
WRITE_SNAPSHOT_MAX = 2_000_000  # bytes: larger files are not read to count a Write's changed lines


# ---------- 1. prompt cache ----------
def cache_cold_tokens(usage: Any) -> int:
    """Tokens of context written to the prompt cache again in a turn's first API call, when almost nothing could be
    read from it (the cache had expired); 0 when the cache was warm or the turn was too small to matter."""
    if not isinstance(usage, dict):
        return 0
    try:
        written = int(usage.get("cache_creation_input_tokens") or 0)
        read = int(usage.get("cache_read_input_tokens") or 0)
    except (TypeError, ValueError):
        return 0
    return written if written >= CACHE_COLD_MIN and read < written * 0.1 else 0


def cache_notice(ui: Any, tokens: int, idle: float, model: str) -> str:
    price = price_in(model)  # written to the cache again instead of read from it
    dollars = tokens * price * (CACHE_WRITE_SHARE - cache_read_share(model)) / 1e6
    extra = f" (~${dollars:.3f} {T('more', 'lebih mahal')})" if price else ""
    why = (T(f"{fmt_dur(idle)} since the last reply", f"{fmt_dur(idle)} sejak jawaban terakhir") if idle >= CACHE_TTL
           else T("dropped early by the API", "dibuang lebih awal oleh API"))
    return T(f"[cyan]❄ The prompt cache had gone cold[/] [dim]({why}): Claude re-read {fmt_tokens(tokens)} tokens of "
             f"context at full price{extra}. Replies less than 5 minutes apart reuse the cache.[/]",
             f"[cyan]❄ Prompt cache sudah dingin[/] [dim]({why}): Claude membaca ulang {fmt_tokens(tokens)} token "
             f"konteks dengan harga penuh{extra}. Balasan yang berjarak kurang dari 5 menit memakai cache lagi.[/]")


def check_cache(ui: Any, msg: Any) -> None:
    """After a result: was the cache cold in this turn's first API call? Expected cases are left out: the first turn
    of a Claude process, after /compact and after a model switch."""
    first, ui.cache_first = ui.cache_first, None
    if msg.num_turns == 0 or first is None:
        return
    now = time.monotonic()
    prev, ui.cache_prev_end = ui.cache_prev_end, now
    expected, ui.cache_expected = ui.cache_expected, False
    model, ui.cache_model = ui.cache_model, ui.args.model
    if not prev or expected or model != ui.args.model or os.environ.get("CCMINI_NO_CACHE_NOTICE"):
        return
    tokens = cache_cold_tokens(first)
    if tokens:
        console.print(cache_notice(ui, tokens, now - prev, ui.args.model))


# ---------- 2. dangerous command guard (danger_reason: 59_guard.py) ----------
def guard_enabled(args: Any) -> bool:
    if getattr(args, "no_guard", False) or os.environ.get("CCMINI_GUARD", "").lower() in ("0", "off", "no"):
        return False
    return load_prefs().get("guard", True) is not False


def guard_hooks(ui: Any) -> dict[str, Any] | None:
    """PreToolUse hook on shell commands: runs in every permission mode (also auto, dontAsk and --yolo), before the
    engine's own permission check, so a dangerous command is always shown to the user first."""
    if HookMatcher is None:
        return None

    async def hook(data: Any, tool_use_id: Any, context: Any) -> dict[str, Any]:
        if not guard_enabled(ui.args):
            return {}
        cmd = (data.get("tool_input") or {}).get("command") if isinstance(data, dict) else None
        own, problem = await asyncio.to_thread(guard_rules, ui.repo)
        if problem and problem != getattr(ui, "guard_problem", ""):
            console.print(f"[yellow]⚠ {rich_escape(problem)}[/]")
        ui.guard_problem = problem
        why = danger_reason(cmd, ui.repo, own) or await jev_danger(ui, cmd)
        if not why:
            return {}
        LOG.info("guard: %s: %s", why, clip(oneline(str(cmd)), 200))
        ok, reason = await ui.ask_danger(str(cmd), why)
        out: dict[str, Any] = {"hookEventName": "PreToolUse"}
        if ok:
            if ui.args.mode == "plan":  # approved, but plan mode keeps its own rules
                return {}
            out.update(permissionDecision="allow", permissionDecisionReason="approved by the user")
        else:
            out.update(permissionDecision="deny", permissionDecisionReason=reason or T(
                f"The user did not allow this command because it {why}. Find a safer way, or ask the user.",
                f"User tidak mengizinkan command ini karena {why}. Cari cara yang lebih aman, atau tanyakan ke user."))
        return {"hookSpecificOutput": out}

    return {"PreToolUse": [HookMatcher(matcher="Bash|PowerShell", hooks=[hook], timeout=86400)]}


def danger_title(why: str) -> str:
    if isinstance(why, JevDoubt):
        return T("⚠ Jev has a doubt: check this command before it runs", "⚠ Jev ragu: periksa dulu command ini sebelum jalan")
    return T("⚠ Dangerous command: check it before it runs", "⚠ Command berbahaya: periksa dulu sebelum jalan")


def danger_text(why: str) -> str:
    if isinstance(why, JevDoubt):
        return T(f"This command {why}. Jev is {why.sure:.0%} sure; it can be wrong.",
                 f"Command ini {why}. Jev yakin {why.sure:.0%}; ia bisa keliru.")
    if isinstance(why, OwnRule):
        return T(f"This command {why}.", f"Command ini {why}.")
    return T(f"This command {why}. It can't be undone.", f"Command ini {why}. Tidak bisa dibatalkan.")


def danger_panel(cmd: str, why: str) -> Any:
    return Panel(Group(Text(clip(cmd, 2000), style="bold"), Text(danger_text(why), style="red")),
                 title=danger_title(why), title_align="left", border_style="red")


@command("/guard")
async def cmd_guard(client: Any, ui: UI, arg: str) -> Any:
    word = arg.strip().lower()
    if word in ("on", "nyala", "off", "mati"):
        save_pref("guard", word in ("on", "nyala"))
    state = guard_enabled(ui.args)
    console.print(T(f"🛡 Dangerous command guard: [bold]{'on' if state else 'off'}[/]",
                    f"🛡 Penjaga command berbahaya: [bold]{'nyala' if state else 'mati'}[/]")
                  + T(" [dim]· asks before commands like rm -rf ~, git reset --hard, git push --force or terraform destroy, "
                      "in every mode including --yolo · /guard on|off (saved)[/]",
                      " [dim]· bertanya dulu sebelum command seperti rm -rf ~, git reset --hard, git push --force atau "
                      "terraform destroy, di semua mode termasuk --yolo · /guard on|off (tersimpan)[/]"))
    own, problem = await asyncio.to_thread(guard_rules, ui.repo)
    if problem:
        console.print(f"[yellow]⚠ {rich_escape(problem)}[/]")
    elif own:
        console.print(T("[dim]This project also asks before:[/] ", "[dim]Proyek ini juga bertanya sebelum:[/] ")
                      + " · ".join(f"[cyan]{rich_escape(c)}[/]" for c, _ in own))
    else:
        console.print(T('[dim]Commands of your own to ask about, for everyone in this project: "guard": ["./deploy.sh prod"] in '
                        ".claude-code-mini.json (* = anything).[/]",
                        '[dim]Command milikmu sendiri yang harus ditanya dulu, untuk semua orang di proyek ini: "guard": '
                        '["./deploy.sh prod"] di .claude-code-mini.json (* = apa saja).[/]'))
    if HookMatcher is None:
        console.print(T("[yellow]The installed SDK has no hooks; run claude-code-mini --update.[/]",
                        "[yellow]SDK yang terpasang belum punya hook; jalankan claude-code-mini --update.[/]"))


# ---------- 3. nudge when todos are left unfinished ----------
def poke_enabled() -> bool:
    return load_prefs().get("poke", True) is not False


def poke_due(ui: Any) -> list[dict[str, Any]]:
    """Todo items to nudge Claude about after a turn, or [] when a nudge isn't wanted: the turn failed or was
    stopped, a goal or background task will continue anyway, Claude asked the user something, the user already sent
    something new, or nothing changed since the previous nudge."""
    res = ui.last_result
    if (not poke_enabled() or res is None or res.is_error or res.subtype != "success" or res.num_turns == 0
            or ui.interrupted or ui.goal or ui.running_bg() or ui.cli_busy or ui.sent_pending or ui.prompt.queue
            or ui.poke_count >= POKE_MAX or ui.limit_hit or budget_over()):
        return []
    todo = [t for t in ui.todos if isinstance(t, dict) and t.get("status") != "completed"]
    if not todo:
        return []
    last = (ui.answers[-1] if ui.answers else "").rstrip()
    if last.endswith("?"):
        return []
    sig = tuple((str(t.get("content")), str(t.get("status"))) for t in ui.todos if isinstance(t, dict))
    if sig == ui.poke_sig:
        return []
    ui.poke_sig = sig
    return todo


async def poke_after_turn(client: Any, ui: Any) -> bool:
    todo = poke_due(ui)
    if not todo:
        return False
    n = len(todo)
    if await jev_waits(ui, todo):
        await ui.say(T(f"[dim]⚖ {n} todo item{'' if n == 1 else 's'} still open, but Claude seems to be waiting for you, so it "
                       "wasn't nudged (Jev).[/]",
                       f"[dim]⚖ Masih ada {n} todo, tapi Claude tampaknya menunggu kamu, jadi tidak didorong (Jev).[/]"))
        return False
    if ui.interrupted or ui.sent_pending or ui.prompt.queue:  # you stopped it or wrote something while Jev was asked
        return False
    ui.poke_count += 1
    await ui.say(T(f"[cyan]↻ Claude stopped with {n} todo item{'' if n == 1 else 's'} unfinished. We nudged it to "
                   "continue.[/] [dim]/poke off to stop.[/]",
                   f"[cyan]↻ Claude berhenti dengan {n} todo belum selesai. Kami dorong supaya lanjut.[/] "
                   "[dim]/poke off untuk mematikan.[/]"))
    items = "\n".join(f"- {t.get('content')}" for t in todo[:12])
    prompt = T(f"You stopped with {n} todo item(s) unfinished:\n{items}\n\nContinue with them. If you stopped on "
               "purpose (blocked, need a decision from me, or they're no longer needed), say so briefly and update "
               "the todo list instead.",
               f"Kamu berhenti dengan {n} todo yang belum selesai:\n{items}\n\nLanjutkan. Kalau kamu sengaja berhenti "
               "(terhambat, butuh keputusan dari saya, atau todo itu tidak diperlukan lagi), jelaskan singkat dan "
               "perbarui daftar todo-nya.")
    await run_turn(client, ui, prompt, T(f"(nudge: {n} todo unfinished)", f"(dorongan: {n} todo belum selesai)"))
    return True


@command("/poke")
async def cmd_poke(client: Any, ui: UI, arg: str) -> Any:
    word = arg.strip().lower()
    if word in ("on", "nyala", "off", "mati"):
        save_pref("poke", word in ("on", "nyala"))
    on = poke_enabled()
    console.print(T(f"↻ Nudge when todos are left unfinished: [bold]{'on' if on else 'off'}[/] [dim]· at most "
                    f"{POKE_MAX} per message, never while a goal or background task runs · /poke on|off (saved)[/]",
                    f"↻ Dorongan saat todo belum selesai: [bold]{'nyala' if on else 'mati'}[/] [dim]· paling banyak "
                    f"{POKE_MAX}x per pesan, tidak saat goal atau tugas background berjalan · /poke on|off (tersimpan)[/]"))


# ---------- 4. /btw: a side question ----------
async def btw_ask(ui: Any, question: str, model: str | None = None, fork: bool = True, tools: bool = True) -> tuple[str, float]:
    """Ask in a separate Claude process that forks the current conversation (so it knows the context) and may only
    read files. The fork is deleted afterwards, so it doesn't show up in the history."""
    async def deny(tool: str, inp: dict[str, Any], ctx: Any) -> Any:
        return PermissionResultDeny(message=T("Side questions can only read files in the project folder.",
                                              "Pertanyaan sampingan hanya boleh membaca file di folder proyek."))

    a = ui.args
    kwargs: dict[str, Any] = dict(cwd=str(ui.repo), model=model or a.model, system_prompt={"type": "preset", "preset": "claude_code"},
                                  setting_sources=setting_sources(a), allowed_tools=READ_RULES if tools else [],
                                  add_dirs=readable_dirs(ui) if tools else [],
                                  disallowed_tools=["Write", "Edit", "MultiEdit", "NotebookEdit", "Bash", "PowerShell",
                                                    "Task", "Agent", *([] if tools else ["Read", "Glob", "Grep", "WebFetch", "WebSearch", "TodoWrite"])],
                                  permission_mode="default", can_use_tool=deny, max_turns=8 if tools else 3, stderr=on_cli_stderr)
    if ui.session_id and fork:
        kwargs.update(resume=ui.session_id, fork_session=True)
    prompt = T("Side question from the user. Answer briefly. Don't change anything and don't continue the main task; "
               "this answer is not part of it.\n\n",
               "Pertanyaan sampingan dari user. Jawab singkat. Jangan mengubah apa pun dan jangan melanjutkan tugas "
               "utama; jawaban ini bukan bagian darinya.\n\n") + question if fork else question
    client = ClaudeSDKClient(options=ClaudeAgentOptions(**kwargs))
    texts: list[str] = []
    cost, fork_id, failed, kind = 0.0, "", "", ""
    await client.connect()
    try:
        await client.query(prompt)
        async for msg in client.receive_response():
            if isinstance(msg, SystemMessage) and msg.subtype == "init":
                if msg.data.get("apiKeySource") != "ANTHROPIC_API_KEY":  # never bill a subscription
                    raise WrongAuthSource(msg.data.get("apiKeySource", "?"))
                fork_id = msg.data.get("session_id") or fork_id
            elif isinstance(msg, AssistantMessage) and msg.error:
                kind = str(msg.error)  # the text comes again with the result
            elif isinstance(msg, AssistantMessage) and not msg.parent_tool_use_id:
                texts += [b.text for b in msg.content if isinstance(b, TextBlock) and b.text.strip()]
            elif isinstance(msg, ResultMessage):
                cost, fork_id = msg.total_cost_usd or 0.0, msg.session_id or fork_id
                if msg.is_error and msg.subtype == "success":  # an error from the API is not an answer
                    failed = api_failure(msg.result or kind, kind)
                elif msg.is_error and not texts:
                    texts.append(T(f"(stopped: {msg.subtype})", f"(berhenti: {msg.subtype})"))
    finally:
        with contextlib.suppress(Exception):
            await client.disconnect()
        if fork_id and fork_id != ui.session_id and delete_session is not None:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(delete_session, fork_id, str(ui.repo))
    if failed:
        raise RuntimeError(failed)
    return (texts[-1] if texts else ""), cost


async def btw_job(ui: Any, question: str) -> None:
    try:
        answer, cost = await btw_ask(ui, question)
    except WrongAuthSource:
        await ui.say(T("[red]✗ /btw stopped: Claude Code wasn't using ANTHROPIC_API_KEY.[/]",
                       "[red]✗ /btw dihentikan: Claude Code tidak memakai ANTHROPIC_API_KEY.[/]"))
        return
    except Exception as e:
        await ui.say(T(f"[red]✗ /btw failed: {rich_escape(clip(str(e), 700))}[/]",
                       f"[red]✗ /btw gagal: {rich_escape(clip(str(e), 700))}[/]"))
        return
    if cost > 0:
        ui.cost_base += cost
        log_cost(cost, ui.args.model, ui.repo)
    title = T("💬 By the way: ", "💬 Ngomong-ngomong: ") + clip(oneline(question), 70)
    await ui.say(Panel(Markdown(answer or T("(no answer)", "(tidak ada jawaban)")), title=rich_escape(title),
                       title_align="left", border_style="magenta",
                       subtitle=f"${cost:.4f}" if cost else None, subtitle_align="right"))


@command("/btw")
async def cmd_btw(client: Any, ui: UI, arg: str) -> Any:
    if not arg.strip():
        console.print(T("[dim]Ask something on the side without interrupting Claude: /btw what does parse_limit do?[/]",
                        "[dim]Tanya sesuatu di samping tanpa mengganggu Claude: /btw parse_limit itu untuk apa?[/]"))
        return None
    over = budget_over()
    if over:
        console.print(f"[red]✗ {rich_escape(over)}[/]")
        return None
    console.print(T("[dim]💬 Asking on the side; Claude keeps working. The answer appears here.[/]",
                    "[dim]💬 Ditanyakan di samping; Claude tetap bekerja. Jawabannya muncul di sini.[/]"))
    task = asyncio.ensure_future(btw_job(ui, arg.strip()))
    ui.btw_tasks.add(task)
    task.add_done_callback(ui.btw_tasks.discard)
    return None


# ---------- 5. statistics ----------
def line_delta(old: str, new: str) -> tuple[int, int]:
    """Lines added and removed going from old to new (a changed line counts once each way)."""
    a, b = (old or "").splitlines(), (new or "").splitlines()
    add = rem = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            rem += i2 - i1
            add += j2 - j1
    return add, rem


def edit_delta(name: str, inp: dict[str, Any], before: str | None) -> tuple[int, int]:
    if name == "Edit":
        return line_delta(str(inp.get("old_string") or ""), str(inp.get("new_string") or ""))
    if name == "MultiEdit":
        add = rem = 0
        for e in inp.get("edits") or []:
            if isinstance(e, dict):
                x, y = line_delta(str(e.get("old_string") or ""), str(e.get("new_string") or ""))
                add, rem = add + x, rem + y
        return add, rem
    if name == "Write":
        return line_delta(before or "", str(inp.get("content") or ""))
    return 0, 0


def note_tool_use(ui: Any, name: str, tool_id: str, inp: dict[str, Any], nested: bool) -> None:
    """Called for each tool call as Claude makes it: todos (/poke), files read (conflict notices) and the content a
    Write replaces (edit statistics)."""
    if name in PLAN_TOOLS and not nested:
        plan_use(ui, name, tool_id, inp)
    path = inp.get("file_path") or inp.get("notebook_path")
    if not path:
        return
    full = file_key(ui, str(path))
    if name == "Read":
        ui.read_paths[full] = time.time()
    elif name in EDIT_TOOLS:
        before = None
        if name == "Write":
            with contextlib.suppress(OSError):
                p = Path(full)
                if p.is_file() and p.stat().st_size <= WRITE_SNAPSHOT_MAX:
                    before = p.read_text(encoding="utf-8", errors="replace")
        ui.edit_pending[tool_id] = (name, inp, before, full)


def patch_delta(result: Any) -> tuple[int, int] | None:
    """Lines added and removed according to the engine's own diff of an edit (exact, also for replace_all); None when
    the result doesn't carry one."""
    hunks = result.get("structuredPatch") if isinstance(result, dict) else None
    if not isinstance(hunks, list) or not hunks:  # [] for a new file: count its content instead
        return None
    lines = [str(x) for h in hunks if isinstance(h, dict) for x in h.get("lines") or []]
    return sum(x.startswith("+") for x in lines), sum(x.startswith("-") for x in lines)


def note_tool_result(ui: Any, tool_id: str, is_error: bool, result: Any = None) -> None:
    pending = ui.edit_pending.pop(tool_id, None)
    if pending is None or is_error:
        return
    name, inp, before, full = pending
    add, rem = patch_delta(result) or edit_delta(name, inp, before)
    ui.edit_stats["add"] += add
    ui.edit_stats["del"] += rem
    ui.edit_stats["files"].add(full)
    ui.read_paths[full] = time.time()  # it has the new content now
    notify_conflicts(ui, full, str(inp.get("file_path") or inp.get("notebook_path") or full))


def edits_label(ui: Any) -> str:
    s = ui.edit_stats
    return f"+{s['add']} −{s['del']}" if s["files"] else ""


def tokens_label(ui: Any) -> str:
    s = ui.token_stats
    if not s["in"] and not s["out"]:
        return T("none yet", "belum ada")
    cached = f" · {s['cache'] * 100 // max(s['in'], 1)}% {T('from cache', 'dari cache')}" if s["cache"] else ""
    return f"↑ {fmt_tokens(s['in'])}{cached} · ↓ {fmt_tokens(s['out'])}"


def add_turn_tokens(ui: Any, usage: dict[str, int]) -> int:
    """Count a turn's tokens for the conversation; returns the turn's input tokens (new + cache written + read)."""
    total_in = usage["input_tokens"] + usage["cache_creation_input_tokens"] + usage["cache_read_input_tokens"]
    ui.token_stats["in"] += total_in
    ui.token_stats["out"] += usage["output_tokens"]
    ui.token_stats["cache"] += usage["cache_read_input_tokens"]
    return total_in


# ---------- 6. /catchup ----------
def slot_state(ui: Any) -> str:
    if getattr(ui, "waiters", None):
        return T("waiting for your answer", "menunggu jawabanmu")
    if ui.busy() or ui.auto_running():
        return T("working", "sedang bekerja")
    return T("ready", "siap")


def catchup_rows(ui: Any) -> list[str]:
    """What happened elsewhere since you last looked: the other GUI conversations, and (in the terminal) background
    tasks and /paralel runs that finished since your last message."""
    rows: list[str] = []
    seen = ui.catchup_seen
    app = getattr(ui, "app", None)
    if app is not None:
        for sl in app.slots.values():
            o = sl.ui
            if o is ui:
                continue
            new = o.last_activity > seen.get(sl.id, 0)
            seen[sl.id] = time.time()
            title = rich_escape(clip(getattr(o, "slot_title", "") or o.first_prompt or T("New conversation", "Percakapan baru"), 60))
            head = f"[bold]{title}[/] [dim]· {slot_state(o)}" + (f" · {ago(o.last_activity)}" if o.last_activity else "") \
                + f" · ${o.cost_total:.2f}[/]" + (T(" [cyan]new[/]", " [cyan]baru[/]") if new else "")
            rows.append(head)
            if o.answers:
                rows.append("  [dim]" + rich_escape(clip(oneline(o.answers[-1]), 220)) + "[/]")
            if o.edit_stats["files"]:
                rows.append(T(f"  [dim]✏ {len(o.edit_stats['files'])} file(s) edited {edits_label(o)}[/]",
                              f"  [dim]✏ {len(o.edit_stats['files'])} file diedit {edits_label(o)}[/]"))
    since = ui.catchup_since
    for t in ui.tasks.values():
        if t.ended is not None and t.ended > since:
            icon, _, word = STATUS_VIEW.get(t.status, ("•", "dim", t.status))
            rows.append(f"{icon} #{t.num} {rich_escape(clip(oneline(t.desc), 70))} [dim]· {word}"
                        + (f" · {rich_escape(clip(oneline(t.summary), 120))}" if t.summary else "") + "[/]")
    for r in PARALLEL_RUNS:
        if r.ended and r.ended > since:
            rc = getattr(r.proc, "returncode", None)
            word = T("done", "selesai") if rc == 0 else T(f"stopped (exit {rc})", f"berhenti (exit {rc})")
            rows.append(f"⇉ /paralel {r.num} [dim]· {rich_escape(clip(oneline(r.task), 80))} · {word}[/]")
    ui.catchup_since = time.monotonic()
    return rows


@command("/catchup")
async def cmd_catchup(client: Any, ui: UI, arg: str) -> Any:
    rows = catchup_rows(ui)
    if not rows:
        console.print(T("[dim]Nothing new elsewhere: no other conversations, and no background tasks finished since "
                        "you last looked.[/]",
                        "[dim]Tidak ada yang baru di tempat lain: tidak ada percakapan lain, dan tidak ada tugas "
                        "background yang selesai sejak terakhir kamu melihat.[/]"))
        return None
    console.print(T("[bold]Catch up[/]", "[bold]Yang terjadi selagi kamu pergi[/]"))
    for row in rows:
        console.print(row)
    return None


# ---------- 7. another conversation changed a file this one read ----------
def file_key(ui: Any, path: str) -> str:
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = ui.repo / p
    with contextlib.suppress(OSError, RuntimeError):
        p = p.resolve()
    return os.path.normcase(str(p))


def notify_conflicts(ui: Any, full: str, shown: str = "") -> None:
    """GUI with parallel conversations: tell every other conversation that read this file that it changed. Claude
    there gets a note with the user's next message; the user sees it right away. full: the file's key (lower case on
    Windows), shown: its path as Claude wrote it."""
    app = getattr(ui, "app", None)
    if app is None:
        return
    who = clip(getattr(ui, "slot_title", "") or ui.first_prompt or T("another conversation", "percakapan lain"), 50)
    for sl in list(app.slots.values()):
        o = sl.ui
        if o is ui or full not in o.read_paths:
            continue
        del o.read_paths[full]  # once per read: reading it again re-arms the notice
        rel = o.rel(str(ui.abs_path(shown or full)))
        o.pending_context.append(T(
            f"(Note: another conversation (“{who}”) changed {rel} after you read it. Read it again before you edit it, "
            "and check that the change doesn't conflict with your work.)",
            f"(Catatan: percakapan lain (“{who}”) mengubah {rel} setelah kamu membacanya. Baca ulang sebelum "
            "mengeditnya, dan pastikan perubahan itu tidak bentrok dengan pekerjaanmu.)"))
        token = _CONSOLE_VAR.set(sl.console)
        try:
            console.print(T(f"[yellow]⚠ “{rich_escape(who)}” changed {rich_escape(rel)}, which this conversation read.[/] "
                            "[dim]Claude is told with your next message.[/]",
                            f"[yellow]⚠ “{rich_escape(who)}” mengubah {rich_escape(rel)}, yang dibaca percakapan ini.[/] "
                            "[dim]Claude diberi tahu bersama pesanmu berikutnya.[/]"))
        finally:
            _CONSOLE_VAR.reset(token)
