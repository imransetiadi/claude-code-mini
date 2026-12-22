# ---------- more ideas from jcode: /fork, /autoreview, /wrapped, /speak, idle hibernation (GUI) ----------
AUTOREVIEW_DIFF_MAX = 60_000  # bytes of diff sent for review
HIBERNATE_DEFAULT_MIN = 30.0
SLEEP = object()  # GUI prompt item: an idle conversation's Claude process should stop until the next message


class Hibernate(Exception):
    """Raised by the GUI prompt so the session loop stops its Claude process; the conversation resumes on the next
    message."""


# ---------- /fork: a branch of the conversation ----------
@command("/fork")
async def cmd_fork(client: Any, ui: UI, arg: str) -> Any:
    if not ui.session_id:
        console.print(T("[dim]Nothing to branch yet: send a message first.[/]", "[dim]Belum ada yang bisa dicabangkan: kirim pesan dulu.[/]"))
        return None
    if not confirm_drop_tasks(ui, T("branching the conversation", "mencabangkan percakapan")):
        return None
    return ("branch", ui.session_id)


def after_branch(ui: Any, sid: str) -> tuple[bool, str | None]:
    """after_session for /fork: the same history in view; the next Claude process starts a copy of the conversation."""
    cost = ui.cost_total
    ui.reset()
    ui.cost_base = cost
    ui.pending_context.clear()
    ui.fork_next = True
    ui.new_view("resume", sid)
    console.print(T("[dim]⑂ Branched: you are now in a copy of the conversation. The original stays as it was in the "
                    "history (/resume).[/]",
                    "[dim]⑂ Dicabangkan: sekarang kamu di salinan percakapan ini. Aslinya tetap utuh di riwayat (/resume).[/]"))
    return False, sid


# ---------- /autoreview: a second model looks over each turn's changes ----------
def autoreview_enabled() -> bool:
    env = os.environ.get("CCMINI_AUTOREVIEW", "").strip().lower()
    if env:
        return env not in ("0", "off", "false", "no")
    return bool(load_prefs().get("autoreview", False))


def autoreview_model() -> str:
    return MODEL_ALIASES["haiku"]  # quick and cheap: the review only reads a diff


def autoreview_prompt(label: str, diff: str, cut: bool) -> str:
    return T("Review this change for real bugs only: wrong logic, crashes, security holes, data loss, missed edge "
             "cases. Skip style. Reply in at most 6 short bullet points, each naming the file. If nothing is wrong, reply "
             "exactly: LGTM",
             "Tinjau perubahan ini hanya untuk bug nyata: logika salah, crash, celah keamanan, data hilang, kasus tepi "
             "yang terlewat. Abaikan gaya. Jawab paling banyak 6 butir singkat, masing-masing menyebut filenya. Kalau "
             "tidak ada masalah, jawab persis: LGTM") + \
        f"\n\n{T('The user asked', 'User meminta')}: {clip(oneline(label), 300)}\n\n{fenced(diff, 'diff')}" + \
        (T("\n(the diff was truncated)", "\n(diff dipotong)") if cut else "")


async def autoreview_job(ui: Any, turn: tuple[str, str, str]) -> None:
    a, b, label = turn
    try:
        diff, cut = await asyncio.to_thread(git_diff_text, ui.repo, a, b, (), AUTOREVIEW_DIFF_MAX)
        if not diff.strip():
            return
        answer, cost = await btw_ask(ui, autoreview_prompt(label, diff, cut), model=autoreview_model(), fork=False, tools=False)
    except WrongAuthSource:
        await ui.say(T("[red]✗ Auto-review stopped: Claude Code wasn't using ANTHROPIC_API_KEY.[/]",
                       "[red]✗ Review otomatis dihentikan: Claude Code tidak memakai ANTHROPIC_API_KEY.[/]"))
        return
    except Exception as e:
        await ui.say(T(f"[yellow]⚠ Auto-review failed: {rich_escape(clip(str(e), 700))}[/]",
                       f"[yellow]⚠ Review otomatis gagal: {rich_escape(clip(str(e), 700))}[/]"))
        return
    if cost > 0:
        ui.cost_base += cost
        log_cost(cost, autoreview_model(), ui.repo)
    if re.fullmatch(r"\W*LGTM\W*", answer, re.I):  # only LGTM: "LGTM, except …" is a finding
        await ui.say(T(f"[green]🔎 Auto-review: no problems found[/] [dim]· {model_name(autoreview_model())} · ${cost:.4f}[/]",
                       f"[green]🔎 Review otomatis: tidak ada masalah[/] [dim]· {model_name(autoreview_model())} · ${cost:.4f}[/]"))
        return
    await ui.say(Panel(Markdown(answer or T("(no answer)", "(tidak ada jawaban)")),
                       title=T("🔎 Auto-review of the last changes", "🔎 Review otomatis perubahan terakhir"),
                       title_align="left", border_style="yellow",
                       subtitle=f"{model_name(autoreview_model())} · ${cost:.4f}", subtitle_align="right"))


def autoreview_after_turn(ui: Any) -> None:
    """After a turn that changed files (in a git repository): review it in the background. The turn itself is over: the
    prompt doesn't wait, not even for git to work out what changed."""
    if not autoreview_enabled() or ui.interrupted or budget_over():
        return
    task = getattr(ui, "turn_diff_task", None)

    async def job() -> None:
        if task is not None:
            with contextlib.suppress(Exception):
                await asyncio.shield(task)
        turn = ui.last_turn
        if turn and turn != getattr(ui, "reviewed_turn", None):
            ui.reviewed_turn = turn
            await autoreview_job(ui, turn)

    running = asyncio.ensure_future(job())
    ui.btw_tasks.add(running)
    running.add_done_callback(ui.btw_tasks.discard)


@command("/autoreview")
async def cmd_autoreview(client: Any, ui: UI, arg: str) -> Any:
    word = arg.strip().lower()
    if word in ("on", "nyala", "off", "mati"):
        save_pref("autoreview", word in ("on", "nyala"))
    elif word in ("now", "sekarang"):
        if not ui.last_turn:
            console.print(T("[dim]No changes from the last turn to review.[/]", "[dim]Tidak ada perubahan dari giliran terakhir untuk ditinjau.[/]"))
            return None
        console.print(T("[dim]🔎 Reviewing the last turn's changes in the background…[/]", "[dim]🔎 Meninjau perubahan giliran terakhir di latar…[/]"))
        ui.reviewed_turn = ui.last_turn
        job = asyncio.ensure_future(autoreview_job(ui, ui.last_turn))
        ui.btw_tasks.add(job)
        job.add_done_callback(ui.btw_tasks.discard)
        return None
    on = autoreview_enabled()
    console.print(T(f"🔎 Auto-review after each turn that changes files: [bold]{'on' if on else 'off'}[/] [dim]· "
                    f"{model_name(autoreview_model())} reads the diff in the background (costs a little) · /autoreview on|off "
                    "(saved) · /autoreview now[/]",
                    f"🔎 Review otomatis setelah giliran yang mengubah file: [bold]{'nyala' if on else 'mati'}[/] [dim]· "
                    f"{model_name(autoreview_model())} membaca diff-nya di latar (sedikit berbiaya) · /autoreview on|off "
                    "(tersimpan) · /autoreview now[/]"))
    return None


# ---------- /wrapped: a summary of your usage ----------
def usage_rows(since: float = 0.0) -> list[dict[str, Any]]:
    return [r for r in cost_rows() if r["t"] >= since]


def wrapped_stats(rows: list[dict[str, Any]], now: float | None = None) -> dict[str, Any]:
    """Totals, busiest day, longest streak of active days, favourite model, project and hour."""
    now = now or time.time()
    days: dict[str, float] = {}
    hours: dict[int, int] = {}
    models: dict[str, int] = {}
    repos: dict[str, int] = {}
    tok = {"in": 0, "out": 0, "cr": 0, "cw": 0}
    cost = 0.0
    for r in rows:
        try:
            t, c = float(r["t"]), float(r.get("cost") or 0)
        except (KeyError, TypeError, ValueError):
            continue
        d = datetime.fromtimestamp(t)
        key = d.strftime("%Y-%m-%d")
        days[key] = days.get(key, 0.0) + c
        hours[d.hour] = hours.get(d.hour, 0) + 1
        m = cost_model(r)
        models[m] = models.get(m, 0) + 1
        repo = str(r.get("repo") or "?")
        repos[repo] = repos.get(repo, 0) + 1
        cost += c
        for k in tok:
            with contextlib.suppress(TypeError, ValueError):
                tok[k] += int(r.get(k) or 0)
    streak = best = 0
    prev = None
    for key in sorted(days):
        cur = datetime.strptime(key, "%Y-%m-%d").date()
        streak = streak + 1 if prev is not None and (cur - prev).days == 1 else 1
        best, prev = max(best, streak), cur
    top = lambda d: max(d.items(), key=lambda kv: kv[1]) if d else None  # noqa: E731
    total_in = tok["in"] + tok["cr"] + tok["cw"]
    return {"turns": sum(hours.values()), "cost": cost, "days": len(days), "streak": best,
            "busiest": top(days), "model": top(models), "repo": top(repos), "repos": len(repos),
            "hour": top(hours), "tokens_in": total_in, "tokens_out": tok["out"],
            "cache_pct": tok["cr"] * 100 // total_in if total_in else 0, "saved": cache_saving(rows)}


def wrapped_text(s: dict[str, Any], label: str) -> list[tuple[str, str]]:
    if not s["turns"]:
        return []
    rows = [(T("Paid turns", "Giliran berbayar"), f"{s['turns']:,}"),
            (T("Spent", "Biaya"), f"${s['cost']:.2f}"),
            (T("Active days", "Hari aktif"), f"{s['days']} · " + T(f"longest streak {s['streak']} day{'' if s['streak'] == 1 else 's'}",
                                                                 f"beruntun terpanjang {s['streak']} hari"))]
    if s["busiest"]:
        day, c = s["busiest"]
        rows.append((T("Busiest day", "Hari tersibuk"), f"{day} · ${c:.2f}"))
    if s["hour"]:
        h = s["hour"][0]
        rows.append((T("Favourite hour", "Jam favorit"), f"{h:02d}:00–{(h + 1) % 24:02d}:00"))
    if s["model"]:
        rows.append((T("Most used model", "Model terfavorit"), f"{s['model'][0]} · {s['model'][1]:,}×"))
    if s["repo"]:
        rows.append((T("Top project", "Proyek teratas"), f"{s['repo'][0]} · {s['repo'][1]:,}× "
                     + T(f"(of {s['repos']})", f"(dari {s['repos']})")))
    if s["tokens_in"]:
        rows.append((T("Tokens", "Token"), f"↑ {fmt_tokens(s['tokens_in'])} · ↓ {fmt_tokens(s['tokens_out'])} · "
                     + T(f"{s['cache_pct']}% read from cache", f"{s['cache_pct']}% dibaca dari cache")
                     + (T(f" (saved about ${s['saved']:.2f})", f" (hemat sekitar ${s['saved']:.2f})") if s.get("saved", 0) >= 0.005 else "")))
    return rows


WRAPPED_PERIODS = {"week": 7, "minggu": 7, "month": 30, "bulan": 30, "year": 365, "tahun": 365, "all": 0, "semua": 0}


@command("/wrapped")
async def cmd_wrapped(client: Any, ui: UI, arg: str) -> Any:
    words = arg.lower().split()
    days = next((WRAPPED_PERIODS[w] for w in words if w in WRAPPED_PERIODS), 30)
    since = time.time() - days * 86400 if days else 0.0
    label = (T(f"last {days} days", f"{days} hari terakhir") if days else T("all time", "sepanjang waktu"))
    stats = await asyncio.to_thread(lambda: wrapped_stats(usage_rows(since)))
    rows = wrapped_text(stats, label)
    if not rows:
        console.print(T(f"[dim]No paid turns recorded on this computer ({label}).[/]",
                        f"[dim]Belum ada giliran berbayar yang tercatat di komputer ini ({label}).[/]"))
        return None
    table = Table.grid(padding=(0, 2))
    table.add_column(style="dim")
    table.add_column()
    for k, v in rows:
        table.add_row(k, rich_escape(v))
    console.print(Panel(table, title=T(f"🎁 Your claude-code-mini wrapped · {label}", f"🎁 Rekap claude-code-mini kamu · {label}"),
                        title_align="left", border_style="magenta",
                        subtitle=T("/wrapped week|month|year|all · save", "/wrapped minggu|bulan|tahun|semua · simpan"),
                        subtitle_align="right"))
    if any(w in ("save", "simpan") for w in words):
        md = [f"# claude-code-mini wrapped · {label}", ""] + [f"- **{k}:** {v}" for k, v in rows] + [
            "", T("_Only totals from this computer; no messages or code._", "_Hanya angka total dari komputer ini; tanpa pesan atau kode._")]
        out = ui.repo / f"ccmini-wrapped-{datetime.now():%Y%m%d}.md"
        try:
            out.write_text("\n".join(md) + "\n", encoding="utf-8")
            console.print(T(f"[green]✓ Saved to[/] {rich_escape(str(out))}", f"[green]✓ Disimpan ke[/] {rich_escape(str(out))}"))
        except OSError as e:
            console.print(T(f"[red]✗ Couldn't save it: {rich_escape(str(e))}[/]", f"[red]✗ Tidak bisa disimpan: {rich_escape(str(e))}[/]"))
    return None


# ---------- /speak: read answers aloud (GUI) ----------
@command("/speak")
async def cmd_speak(client: Any, ui: UI, arg: str) -> Any:
    if not getattr(ui, "gui", False):
        console.print(T("[dim]/speak works in the GUI (claude-code-mini --gui), which reads answers with the browser's voice.[/]",
                        "[dim]/speak berlaku di GUI (claude-code-mini --gui), yang membacakan jawaban dengan suara browser.[/]"))
        return None
    word = arg.strip().lower()
    if word in ("on", "nyala", "off", "mati"):
        save_pref("speak", word in ("on", "nyala"))
    on = bool(load_prefs().get("speak", False))
    ui.hub.emit("speak", {"on": on})
    console.print(T(f"🔊 Read every answer aloud: [bold]{'on' if on else 'off'}[/] [dim]· the 🔊 Listen button under an "
                    "answer reads just that one · /speak on|off (saved)[/]",
                    f"🔊 Bacakan setiap jawaban: [bold]{'nyala' if on else 'mati'}[/] [dim]· tombol 🔊 Dengar di bawah "
                    "jawaban membacakan jawaban itu saja · /speak on|off (tersimpan)[/]"))
    return None


# ---------- GUI: idle conversations stop their Claude process to save memory ----------
def hibernate_minutes() -> float:
    try:
        return max(float(os.environ.get("CCMINI_HIBERNATE_MIN", HIBERNATE_DEFAULT_MIN)), 0.0)
    except ValueError:
        return HIBERNATE_DEFAULT_MIN


def hibernate_ready(ui: Any, now: float, limit_s: float) -> bool:
    """Nothing would be lost by stopping this conversation's Claude process now."""
    if limit_s <= 0 or getattr(ui, "sleeping", False) or ui.client is None:
        return False
    if ui.busy() or ui.auto_running() or ui.waiters or ui.running_bg() or ui.btw_tasks or ui.goal or ui.prompt.queue:
        return False
    return now - max(ui.last_activity, getattr(ui, "awake_since", 0.0)) >= limit_s


async def hibernate_watch(ui: Any) -> None:
    limit = hibernate_minutes() * 60
    if limit <= 0:
        return
    step = min(60.0, max(limit / 4, 0.5))
    while True:
        await asyncio.sleep(step)
        if hibernate_ready(ui, time.time(), limit):
            ui.prompt.submit(SLEEP)


async def hibernate_wait(ui: Any) -> bool:
    """The process has stopped: wait for the next message (it stays queued and goes to the resumed process). False
    when the GUI is closing (Ctrl+C in the terminal) instead."""
    ui.sleeping = True
    ui.client = None  # model, mode and effort can still be changed: they apply when the conversation wakes up
    box = ui.prompt._box()
    try:
        while True:
            waiting = [await box.get()]
            while not box.empty():
                waiting.append(box.get_nowait())
            if any(isinstance(x, EOFError) for x in waiting):
                return False
            messages = [x for x in waiting if not (x is SLEEP or x is DRAIN or isinstance(x, BaseException))]
            for item in messages:  # back in the queue, in the order they were typed
                box.put_nowait(item)
            if messages:
                return True
    finally:
        ui.sleeping = False
        ui.awake_since = time.time()
