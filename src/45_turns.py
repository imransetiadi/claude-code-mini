# ---------- loop utama ----------
async def pump(client: ClaudeSDKClient, ui: UI) -> None:
    """Satu-satunya pembaca pesan dari mesin Claude. Jalan terus selama sesi - juga saat user
    sedang mengetik di prompt - jadi progres agent/command background tetap tampil dan
    giliran otomatis (Claude menanggapi tugas yang selesai) tidak menumpuk di antrean."""
    err: BaseException
    try:
        async for msg in client.receive_messages():
            await ui.dispatch(msg)
        err = ClaudeSDKError(T("Claude Code engine stopped (connection closed)",
                               "mesin Claude Code berhenti (koneksi tertutup)"))
    except asyncio.CancelledError:
        raise
    except Exception as e:
        err = e
    ui.on_pump_error(err)


def on_ctrl_c(loop: asyncio.AbstractEventLoop, callback: Any) -> Any:
    """Ctrl+C -> callback di event loop, tanpa memutus await yang sedang berjalan. Mengembalikan fungsi pelepasnya.
    Windows: event loop-nya tidak mendukung add_signal_handler, jadi lewat signal.signal + call_soon_threadsafe."""
    try:
        loop.add_signal_handler(signal.SIGINT, callback)
        return lambda: loop.remove_signal_handler(signal.SIGINT)
    except (NotImplementedError, RuntimeError, ValueError):
        pass
    try:
        old = signal.signal(signal.SIGINT, lambda *_: loop.call_soon_threadsafe(callback))
    except ValueError:  # bukan thread utama
        return lambda: None
    return lambda: signal.signal(signal.SIGINT, old)


async def run_turn(client: ClaudeSDKClient, ui: UI, prompt: str, label: str | None = None,
                   quiet: bool = False) -> None:
    """Kirim satu prompt dan tunggu hasilnya. quiet=True untuk perintah lokal cepat (cek status /goal).

    Dipanggil dari task giliran (mode interaktif, ui.turn_task) -> prompt tetap aktif: spinner tampil di
    toolbar dan Esc/Ctrl+C ditangani key binding prompt. Selain itu (-p, pipe, cek goal saat start):
    spinner Live + KeyWatcher + SIGINT seperti biasa."""
    loop = asyncio.get_running_loop()
    if ui.pump_error:
        raise ui.pump_error

    fut = loop.create_future()
    tui = ui.turn_task is not None or getattr(ui, "gui", False)  # GUI: Esc/Stop di browser, Ctrl+C menutup GUI
    release_ctrl_c = None if tui else on_ctrl_c(loop, ui.interrupt_turn)

    # Snapshot pohon kerja git sebelum giliran (tanpa menyentuh index/commit user) -> "/diff turn" sesudahnya.
    track = (not quiet and not ui.args.print and not getattr(ui, "turn_diff_off", False)
             and not prompt.lstrip().startswith("/") and turn_diff_enabled() and ui.git_root() is not None)
    before = None
    if track:
        last = getattr(ui, "turn_diff_task", None)
        if last is not None and not last.done():  # perubahan giliran sebelumnya dicatat dulu, sebelum giliran ini mengubah file
            await asyncio.wait({last}, timeout=SNAPSHOT_SLOW)
        t0 = time.monotonic()
        before = await asyncio.to_thread(git_snapshot, ui.repo)
        if time.monotonic() - t0 > SNAPSHOT_SLOW:  # repo raksasa / folder besar yang tidak di-.gitignore
            ui.turn_diff_off, before = True, None
            await ui.say(T(f"[dim]📝 Per-turn change summaries are off for this session: reading the folder through git "
                           f"took >{SNAPSHOT_SLOW:.0f}s (check .gitignore). /diff still works.[/]",
                           f"[dim]📝 Ringkasan perubahan per giliran dimatikan untuk sesi ini: membaca isi folder lewat git "
                           f"butuh >{SNAPSHOT_SLOW:.0f} detik (cek .gitignore). /diff tetap bisa dipakai.[/]"))

    ui.begin_turn(label)
    ui.quiet_turn, ui.turn_prompt, ui.tui_turn = quiet, prompt, tui
    if not quiet:
        ui.turn_seq += 1
    if quiet:
        ui.verb = T("Checking goal status", "Mengecek status goal")
    ui.turn_future, ui.echo_seen, ui.fg_active = fut, False, True
    if not tui:
        ui.keys.start(loop, ui.interrupt_turn)
        ui.spin_start()
    try:
        await client.query(prompt)
        ui.cli_busy = True
        await fut  # diselesaikan oleh pump() saat hasil giliran kita datang
    finally:
        ui.fg_active = False
        ui.turn_future = None
        ui.tui_turn = False
        ui.spin_stop()
        ui.keys.stop()
        if release_ctrl_c is not None:
            release_ctrl_c()
    if before:  # di latar: giliran sudah selesai, prompt tidak boleh tetap "sibuk" menunggu git (lambat di Windows)
        ui.turn_diff_task = asyncio.ensure_future(record_turn_changes(ui, before, label or prompt))
    if not quiet:
        if tui:  # di latar: hitungan konteks bisa makan beberapa detik (paling lama 5), padahal gilirannya sudah selesai
            ui.ctx_task = asyncio.ensure_future(ui.refresh_context(client))
        else:
            await ui.refresh_context(client)


async def turn_job(client: ClaudeSDKClient, ui: UI, to_send: str, label: str) -> None:
    """Giliran user di mode interaktif: jalan sebagai task supaya prompt tetap bisa dipakai (pesan susulan,
    antrean perintah). Error diteruskan ke loop prompt lewat prompt.abort."""
    try:
        ui.poke_count = 0
        if not ui.first_prompt:
            ui.first_prompt = clip(oneline(label), 80)
        await run_turn(client, ui, to_send, label)
        await goal_after_turn(client, ui)
        while await poke_after_turn(client, ui):  # Claude stopped with todos left: nudge it (at most POKE_MAX times)
            pass
        autoreview_after_turn(ui)  # /autoreview: a second model looks over the changes, in the background
    except asyncio.CancelledError:
        raise
    except Exception as e:  # WrongAuthSource / mesin Claude mati -> loop utama yang menangani (recover)
        ui.prompt.abort(e)
    finally:
        ui.on_turn_finished()


async def ask_limit_mode(ui: UI, when: str) -> str:
    """Kena limit dan mode "tanya": lanjut otomatis saat reset, selalu otomatis (diingat), atau manual."""
    opts = [("otomatis", T(f"Continue automatically when the limit resets ({when})",
                           f"Lanjut otomatis saat limit reset ({when})")),
            ("selalu", T("Always continue automatically after a limit (don't ask again)",
                         "Selalu lanjut otomatis kalau kena limit (jangan tanya lagi)")),
            ("manual", T("I'll continue myself later (notify me at reset)",
                         "Saya lanjutkan sendiri nanti (diberi tahu saat reset)"))]
    if getattr(ui, "gui", False):
        value, _ = await ui.ask_web("choice", T("API limit reached. How should we continue?",
                                                "Kena limit API. Lanjutkan bagaimana?"),
                                    T(f"Limit resets {when}.", f"Limit reset {when}."), opts)
    else:
        def pick() -> str:
            console.print(T("[yellow]How should we continue?[/]", "[yellow]Lanjutkan bagaimana?[/]"))
            raw = choose_menu([f"[bold]{i + 1}[/] {label}" for i, (_, label) in enumerate(opts)],
                              T("[yellow]Choose[/] [dim]\\[1/2/3, Enter=1][/] › ",
                                "[yellow]Pilih[/] [dim]\\[1/2/3, Enter=1][/] › ")).strip().lower()
            if raw == CANCEL:
                return "manual"
            if raw in ("", "1"):
                return "otomatis"
            return {"2": "selalu", "3": "manual"}.get(raw, LIMIT_ALIASES.get(raw, "manual"))
        value = await ui.prompt.above(pick)
    if value == "selalu":
        ui.limit_mode = "otomatis"
        save_pref("on_limit", "otomatis")
        await ui.say(T("[dim]Saved: after a limit, Claude continues automatically at reset (change: /limit ask / manual).[/]",
                       "[dim]Tersimpan: kalau kena limit, Claude lanjut otomatis saat reset (ubah: /limit tanya / manual).[/]"))
        return "otomatis"
    return value if value in ("otomatis", "manual") else "manual"


def resets_at(at: float, guess: bool) -> str:
    """ "resets 14:05", or "resets around 14:05" when the API didn't say when."""
    return T("resets around", "reset sekitar") + " " + fmt_clock(at) if guess else T("resets", "reset") + " " + fmt_clock(at)


async def limit_flow(ui: UI, reset_at: float, kind: str, guess: bool = False) -> None:
    """Giliran berhenti karena limit: tunggu sampai limit reset, lalu lanjut otomatis (kirim "lanjutkan") atau beri
    tahu user. Batal sendiri kalau user sudah mengirim pesan lain sebelum reset."""
    me = asyncio.current_task()
    try:
        for _ in range(100):  # tunggu giliran benar-benar selesai (ringkasan "✗ Berhenti" tercetak dulu)
            if not ui.busy():
                break
            await asyncio.sleep(0.1)
        seq = ui.turn_seq
        ui.limit_at, ui.limit_kind, ui.limit_auto = reset_at, kind, False
        when = fmt_clock(reset_at)
        resets, left = resets_at(reset_at, guess), fmt_dur(reset_at - time.time())
        await ui.say(T(f"[yellow]⏸ Hit the {kind}[/] [dim]· {resets} (in {left})[/]",
                       f"[yellow]⏸ Kena {kind}[/] [dim]· {resets} ({left} lagi)[/]"))
        mode = ui.limit_mode
        if mode == "otomatis" and ui.limit_streak >= LIMIT_MAX_AUTO:
            await ui.say(T(f"[yellow]⚠ Continued automatically {ui.limit_streak}x and still hit the limit; continuing manually this time.[/]",
                           f"[yellow]⚠ Sudah {ui.limit_streak}x lanjut otomatis dan tetap kena limit; kali ini dilanjutkan manual.[/]"))
            mode = "manual"
        if mode == "tanya":
            mode = await ask_limit_mode(ui, when)
            if ui.turn_seq != seq:
                return
        ui.limit_auto = mode == "otomatis"
        if ui.limit_auto:
            await ui.say(T(f"[cyan]▶ Claude will continue automatically when the limit resets ({when})[/] [dim]· "
                           "/limit manual = don't · /limit now = try now · or send any message[/]",
                           f"[cyan]▶ Claude lanjut otomatis saat limit reset ({when})[/] [dim]· /limit manual = jangan · "
                           "/limit sekarang = coba sekarang · atau kirim pesan apa saja[/]"))
        else:
            await ui.say(T(f"[dim]You'll be notified when the limit resets ({when}); send any message (e.g. 'continue') to "
                           "resume · /limit auto = continue on its own at reset[/]",
                           f"[dim]Kamu diberi tahu saat limit reset ({when}); ketik 'lanjutkan' untuk melanjutkan · "
                           "/limit otomatis = lanjut sendiri saat reset[/]"))
        while time.time() < reset_at + LIMIT_MARGIN:
            if ui.turn_seq != seq:
                return  # user sudah melanjutkan / mengirim pesan lain
            await asyncio.sleep(min(1.0, max(0.05, reset_at + LIMIT_MARGIN - time.time())))
        if ui.turn_seq != seq:
            return
        if ui.limit_auto:
            ui.limit_streak += 1
            await ui.say(T("[cyan]▶ Limit has reset — Claude is continuing[/]",
                           "[cyan]▶ Limit sudah reset — Claude melanjutkan[/]"))
            ui.notify_done(T("Limit reset — Claude is continuing", "Limit reset — Claude melanjutkan"))
            ui.prompt.queue.append(LIMIT_CONTINUE)
            ui.prompt.drain()
        else:
            await ui.say(T("[green]✓ Limit has reset[/] [dim]· send any message (e.g. 'continue') to resume[/]",
                           "[green]✓ Limit sudah reset[/] [dim]· ketik 'lanjutkan' untuk melanjutkan[/]"))
            ui.notify_done(T("Limit has reset", "Limit sudah reset"))
    finally:
        if ui.limit_task is me:
            ui.limit_task, ui.limit_at, ui.limit_kind, ui.limit_auto = None, 0.0, "", False


async def print_limit_retry(client: ClaudeSDKClient, ui: UI) -> None:
    """-p: giliran berhenti karena limit. Mode otomatis -> tunggu reset lalu kirim "lanjutkan" (maks LIMIT_MAX_AUTO x);
    selain itu tampilkan jam reset dan cara melanjutkan."""
    tries = 0
    while ui.limit_hit is not None:
        reset_at, kind, guess = ui.limit_hit
        resets = resets_at(reset_at, guess)
        if ui.limit_mode != "otomatis" or tries >= LIMIT_MAX_AUTO:
            console.print(T(f"[yellow]⏸ Hit the {kind}[/] [dim]· {resets}[/]", f"[yellow]⏸ Kena {kind}[/] [dim]· {resets}[/]"))
            if ui.session_id:
                console.print(T("[dim]Continue after the reset with:[/]", "[dim]Lanjutkan setelah reset dengan:[/]"))
                console.print(f"  {self_command()} {quote_arg(str(ui.repo))} --resume {ui.session_id} -p {LIMIT_CONTINUE}",
                              soft_wrap=True)
            if ui.limit_mode != "otomatis":
                console.print(T("[dim](or use --on-limit auto to wait and continue on its own)[/]",
                                "[dim](atau pakai --on-limit otomatis supaya menunggu dan lanjut sendiri)[/]"))
            return
        tries += 1
        wait = max(0.0, reset_at - time.time()) + LIMIT_MARGIN
        console.print(T(f"[yellow]⏸ Hit the {kind}[/] [dim]· {resets}, waiting for that ({fmt_dur(wait)}), "
                        f"then continuing automatically ({tries}/{LIMIT_MAX_AUTO})[/]",
                        f"[yellow]⏸ Kena {kind}[/] [dim]· {resets}, ditunggu dulu ({fmt_dur(wait)}), lalu "
                        f"lanjut otomatis ({tries}/{LIMIT_MAX_AUTO})[/]"), soft_wrap=True)
        await asyncio.sleep(wait)
        await run_turn(client, ui, LIMIT_CONTINUE, LIMIT_CONTINUE)


async def goal_check(client: ClaudeSDKClient, ui: UI, why: str) -> None:
    """Tanya status goal ke Claude Code lewat perintah lokal "/goal" (tanpa panggilan API, hampir seketika).
    Jawabannya diterjemahkan oleh UI.on_goal_reply sesuai `why`. HANYA dipanggil dari loop prompt / jalur -p,
    tidak pernah dari pembaca pesan (pump), supaya tidak saling tunggu."""
    if ui.pump_error or ui.cli_busy:
        return
    ui.goal_cmd, ui.goal_why = "status", why
    ui.auto_during_quiet = False
    try:
        await asyncio.wait_for(run_turn(client, ui, "/goal", quiet=True), 20)
    except asyncio.TimeoutError:
        ui.goal_late = True  # jawabannya mungkin masih datang; on_goal_reply tetap mengenalinya
        if ui.auto_during_quiet or ui.cli_busy:
            await ui.say(T("[dim]Couldn't check the goal status yet: Claude Code is running an automatic turn · "
                           "type /goal later to check.[/]",
                           "[dim]Status goal belum bisa dicek: Claude Code sedang menjalankan giliran otomatis · "
                           "ketik /goal nanti untuk mengecek.[/]"))
        else:
            await ui.say(T("[yellow]⚠ Couldn't check the goal status (Claude Code didn't respond) · type /goal to "
                           "try again.[/]",
                           "[yellow]⚠ Status goal tidak bisa dicek (Claude Code tidak menjawab) · ketik /goal untuk "
                           "mencoba lagi.[/]"))
    finally:
        ui.goal_cmd = ui.goal_why = None


async def goal_after_turn(client: ClaudeSDKClient, ui: UI) -> None:
    """Setelah giliran user selesai dan ada goal aktif: pastikan statusnya ke Claude Code."""
    g, res = ui.goal, ui.last_result
    if res is None or res.num_turns == 0 or ui.cli_busy:
        return  # jawaban lokal (/goal, /compact) / giliran otomatis sudah mulai -> tidak perlu dicek
    if not g:
        if ui.goal_dirty and not ui.interrupted:  # umpan balik Stop hook berkurung yang tidak dikenal: goal siapa?
            ui.goal_dirty = False
            await goal_check(client, ui, "after_turn")
        return
    if ui.interrupted or res.terminal_reason in ("aborted_streaming", "aborted_tools"):
        g.paused, g.pause_cause = True, stop_cause(ui)  # Esc / Ctrl+C / batas biaya: goal tetap aktif di Claude Code
        await ui.say(T(f"[yellow]⏸ Goal paused · {g.pause_cause} · send a message to continue, /goal clear to "
                       "cancel[/]",
                       f"[yellow]⏸ Goal dijeda · {g.pause_cause} · kirim pesan untuk melanjutkan, /goal clear untuk "
                       "membatalkan[/]"))
        return
    if ui.turn_capped or ui.running_bg():
        return  # batas cek sudah dijelaskan / penilaian ditunda selama ada tugas background
    failed = res.is_error or res.subtype != "success"
    ui.goal_err = res.subtype if failed else ""
    await goal_check(client, ui, "after_error" if failed else "after_turn")


async def wait_background(ui: UI) -> None:
    """Mode -p: tunggu tugas background (dan tanggapan otomatis Claude) selesai sebelum keluar."""
    if not ui.running_bg() and not ui.cli_busy:
        return
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    release_ctrl_c = on_ctrl_c(loop, stop.set)
    ui.begin_turn(None)
    ui.waiting_bg, ui.fg_active = True, True
    ui.keys.start(loop, stop.set)
    ui.spin_start()
    quiet_since: float | None = None
    started = time.monotonic()
    try:
        limit = float(os.environ.get("CCMINI_BG_TIMEOUT", "1800") or 0)  # detik; 0 = tunggu tanpa batas
    except ValueError:
        limit = 1800.0
    try:
        while not stop.is_set() and not ui.pump_error:
            if limit and time.monotonic() - started > limit:  # mis. dev server di background: tidak akan selesai
                ui.bg_timed_out = True
                break
            if ui.running_bg() or ui.cli_busy:
                quiet_since = None
            elif quiet_since is None:
                quiet_since = time.monotonic()
            elif time.monotonic() - quiet_since > 2.5:  # beri waktu CLI memulai giliran tanggapan
                break
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(stop.wait(), 0.25)
    finally:
        ui.fg_active = ui.waiting_bg = False
        ui.spin_stop()
        ui.keys.stop()
        release_ctrl_c()
    if stop.is_set() and ui.running_bg():
        console.print(T("[yellow]⏹ Stopped waiting for background tasks.[/]",
                        "[yellow]⏹ Berhenti menunggu tugas background.[/]"))
    elif getattr(ui, "bg_timed_out", False):
        console.print(T(f"[yellow]⏹ {many(len(ui.running_bg()), 'background task')} still running after "
                        f"{fmt_dur(limit)}: stopped waiting.[/] [dim](set the limit with CCMINI_BG_TIMEOUT, "
                        "in seconds; 0 = no limit)[/]",
                        f"[yellow]⏹ {len(ui.running_bg())} tugas background masih berjalan setelah "
                        f"{fmt_dur(limit)}: berhenti menunggu.[/] [dim](batasnya bisa diatur dengan CCMINI_BG_TIMEOUT, "
                        "dalam detik; 0 = tanpa batas)[/]"))


def confirm_drop_tasks(ui: UI, action: str) -> bool:
    """Giliran yang sedang jalan / tugas background ikut mati kalau proses Claude ditutup (/exit, /clear, /resume)
    -> tanya dulu. GUI: browser sudah menanyakannya sebelum mengirim perintah."""
    if getattr(ui, "gui", False):
        return True
    n = len(ui.running_bg())
    if ui.busy() or ui.auto_running():
        lead = T("Claude is still working" + (f" and {many(n, 'background task')} {'is' if n == 1 else 'are'} running" if n else ""),
                 "Claude masih bekerja" + (f" dan {n} tugas background berjalan" if n else ""))
    elif n:
        lead = T(f"{many(n, 'background task')} still running", f"Masih ada {n} tugas background berjalan")
    else:
        return True
    if not is_terminal(sys.stdin):  # stdin sudah habis (pipe): tidak ada yang bisa menjawab -> lanjut, jangan berputar
        return True
    ans = ask(T(f"[yellow]{lead}; {action} will stop them. Continue?[/] [dim]\\[y/N][/] › ",
                f"[yellow]{lead}; {action} akan menghentikannya. Lanjut?[/] [dim]\\[y/N][/] › "))
    return ans in ("y", "ya", "yes")


def show_tasks(ui: UI, arg: str) -> None:
    """/tasks: daftar tugas background & agent, /tasks N: detail, /tasks log: on/off log di layar."""
    if arg.split()[:1] == ["log"]:
        word = arg.split()[1].lower() if len(arg.split()) > 1 else ""
        ui.bg_log = {"on": True, "nyala": True, "off": False, "mati": False}.get(word, not ui.bg_log)
        console.print(T("[green]✓ On-screen background agent activity log: " + ("on" if ui.bg_log else "off")
                        + "[/] [dim](live progress below the prompt is still shown)[/]",
                        "[green]✓ Log aktivitas agent background di layar: " + ("nyala" if ui.bg_log else "mati")
                        + "[/] [dim](progres live di bawah prompt tetap tampil)[/]"))
        return
    tasks = list(ui.tasks.values())
    if not tasks:
        console.print(T("[dim]No agents or background tasks in this session yet. For example, ask Claude to "
                        "\"run the tests in the background\" or \"use a background agent to …\".[/]",
                        "[dim]Belum ada agent / tugas background di sesi ini. Contoh: minta Claude "
                        "\"jalankan test di background\" atau \"pakai agent background untuk …\".[/]"))
        return
    if arg.lstrip("#").isdigit():
        t = next((x for x in tasks if x.num == int(arg.lstrip("#"))), None)
        if t is None:
            console.print(T(f"[red]Task #{arg.lstrip('#')} doesn't exist.[/] Type /tasks for the list.",
                            f"[red]Tugas #{arg.lstrip('#')} tidak ada.[/] Ketik /tasks untuk daftarnya."))
            return
        show_task_detail(t)
        return
    width = max(console.width - 1, 40)
    running = sum(1 for t in tasks if t.status == "running")
    console.print(T(f"[bold]Agents & background tasks[/] [dim]({running} running, {len(tasks) - running} done)[/]",
                    f"[bold]Agent & tugas background[/] [dim]({running} berjalan, {len(tasks) - running} selesai)[/]"))
    for t in tasks:
        line = ui.task_line(t, width)
        if not t.background:
            line.append(" · foreground", style="dim")
            line.truncate(width, overflow="ellipsis")
        console.print(line)
    console.print(T("[dim]/tasks <no> details, log & output · /stop <no> stop · /tasks log on/off on-screen log[/]",
                    "[dim]/tasks <no> detail, log & output · /stop <no> hentikan · /tasks log on/off log di layar[/]"))


def show_task_detail(t: BgTask) -> None:
    icon, style, word = STATUS_VIEW.get(t.status, ("•", "dim", t.status))
    head = Text.assemble((f"#{t.num} ", "bold"), (f"{t.label} ", "cyan"),
                         (t.desc or T("(no description)", "(tanpa deskripsi)"), "bold"))
    if t.agent_type:
        head.append(f" ({t.agent_type})", style="dim")
    head.append(" · ")
    head.append(f"{icon} {word}", style=style)
    head.append(" · " + " · ".join(t.stats()) + (" · background" if t.background else " · foreground"), style="dim")
    console.print(head)
    if t.prompt:
        console.print(Padding(Text(T("Task: ", "Tugas: ") + clip(oneline(t.prompt), 500), style="dim"), (0, 0, 0, 2)))
    if t.last_tool:
        console.print(Padding(Text(T(f"Last tool: {t.last_tool}", f"Tool terakhir: {t.last_tool}"), style="dim"),
                              (0, 0, 0, 2)))
    if t.log:
        console.print(T("  [bold]Activity[/] [dim](newest at the bottom)[/]", "  [bold]Aktivitas[/] [dim](terbaru di bawah)[/]"))
        for ts, entry in list(t.log)[-20:]:
            console.print(Padding(Text(f"{time.strftime('%H:%M:%S', time.localtime(ts))}  {clip(entry, 220)}",
                                       style="dim"), (0, 0, 0, 4)))
    report = ""
    if t.kind == "agent":
        report = agent_report(t.output_file) if t.output_file and t.status != "running" else ""
        if report:
            console.print(T("  [bold]Agent report[/]", "  [bold]Laporan agent[/]"))
            console.print(Padding(Markdown(clip(report, 4000)), (0, 0, 0, 4)))
    elif t.output_file:
        out = tail_lines(t.output_file, 20)
        console.print(T("  [bold]Latest output[/]", "  [bold]Output terakhir[/]"))
        for line in out or [T("(no output yet)", "(belum ada output)")]:
            console.print(Padding(Text(clip(line, 220), style="dim"), (0, 0, 0, 4)))
        console.print(Padding(Text(T(f"full file: {t.output_file}", f"file lengkap: {t.output_file}"), style="dim"),
                              (0, 0, 0, 2)))
    if t.summary and t.summary != t.desc and not report:
        console.print(Padding(Text(T("Summary: ", "Ringkasan: ") + clip(oneline(t.summary), 400), style="dim"),
                              (0, 0, 0, 2)))
    if t.status == "running" and t.detached:
        console.print(T(f"[dim]  /stop {t.num} to stop it[/]", f"[dim]  /stop {t.num} untuk menghentikan[/]"))


def stop_targets(ui: UI, arg: str) -> list[BgTask]:
    """Tugas background mana yang dimaksud /stop (cetak daftar / kesalahan kalau belum jelas)."""
    running = ui.running_bg()
    if not running:
        console.print(T("[dim]No background tasks are running.[/]", "[dim]Tidak ada tugas background yang sedang berjalan.[/]"))
        return []
    num = arg.lstrip("#")
    if arg == "all":
        return running
    if num.isdigit():
        targets = [t for t in running if t.num == int(num)]
        if not targets:
            console.print(T(f"[red]Task #{num} isn't running.[/] Type /tasks for the list.",
                            f"[red]Tugas #{num} tidak sedang berjalan.[/] Ketik /tasks untuk daftarnya."))
        return targets
    if not arg and len(running) == 1:
        return running
    console.print(T("Running background tasks:", "Tugas background yang berjalan:"))
    for t in running:
        console.print(ui.task_line(t, max(console.width - 1, 40)))
    console.print(T("[dim]Type /stop <no> or /stop all[/]", "[dim]Ketik /stop <no> atau /stop all[/]"))
    return []


async def stop_bg(client: ClaudeSDKClient, ui: UI, targets: list[BgTask]) -> None:
    for t in targets:
        try:
            await client.stop_task(t.id)
        except Exception as e:
            ui.note(T(f"[red]✗ Couldn't stop #{t.num}: {rich_escape(str(e))}[/]",
                      f"[red]✗ Gagal menghentikan #{t.num}: {rich_escape(str(e))}[/]"))


async def stop_tasks(client: ClaudeSDKClient, ui: UI, arg: str) -> None:
    targets = stop_targets(ui, arg)
    for t in targets:
        desc = rich_escape(clip(oneline(t.desc), 60))
        console.print(T(f"[yellow]⏹ Stopping #{t.num} {desc}…[/]", f"[yellow]⏹ Menghentikan #{t.num} {desc}…[/]"))
    await stop_bg(client, ui, targets)


async def show_context(client: ClaudeSDKClient) -> None:
    try:
        u = await asyncio.wait_for(client.get_context_usage(), 15)
    except Exception as e:
        console.print(T(f"[red]Couldn't read context usage: {rich_escape(str(e) or type(e).__name__)}[/]",
                        f"[red]Gagal membaca pemakaian konteks: {rich_escape(str(e) or type(e).__name__)}[/]"))
        return
    pct = float(u.get("percentage", 0))
    filled = int(round(pct / 100 * 30))
    bar = Text("█" * filled, style="red" if pct >= 80 else "yellow" if pct >= 50 else "green")
    bar.append("░" * (30 - filled), style="dim")
    console.print(Text.assemble((T("Context ", "Konteks "), "bold"), bar,
                                T(f"  {u.get('totalTokens', 0):,} / {u.get('maxTokens', 0):,} tokens ({pct:.0f}%)",
                                  f"  {u.get('totalTokens', 0):,} / {u.get('maxTokens', 0):,} token ({pct:.0f}%)")))
    total = max(u.get("maxTokens", 0), 1)
    for c in sorted(u.get("categories", []), key=lambda c: -c.get("tokens", 0)):
        if c.get("tokens"):
            console.print(f"  [dim]●[/] {rich_escape(str(c.get('name') or '?')):<28} {c['tokens']:>9,}  [dim]{c['tokens'] / total * 100:4.1f}%[/]")
    if u.get("isAutoCompactEnabled"):
        console.print(T("[dim]Auto-compact is on. Type /compact to summarize now.[/]",
                        "[dim]Auto-compact aktif. Ketik /compact untuk meringkas sekarang.[/]"))


def settings_rules(repo: Path) -> list[str]:
    rules = []
    for f in (repo / ".claude" / "settings.local.json", repo / ".claude" / "settings.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8-sig"))
            rules += [f"{r} [dim]({f.name})[/]" for r in data.get("permissions", {}).get("allow", [])]
        except (OSError, ValueError, AttributeError):
            continue
    return rules


COST_LOG = DATA_DIR / "usage.jsonl"  # satu baris per giliran yang berbiaya: {"t", "cost", "model", "repo"}


def log_cost(cost: float, model: str, repo: Path, usage: Any = None) -> None:
    """Catat biaya satu giliran supaya /cost bisa merangkum pemakaian lintas sesi (hanya di komputer ini). usage:
    token giliran itu dari mesin (input baru, output, ditulis ke cache, dibaca dari cache) untuk statistik cache."""
    if cost <= 0:
        return
    row: dict[str, Any] = {"t": int(time.time()), "cost": round(cost, 6), "model": model, "repo": repo.name}
    if isinstance(usage, dict):
        for key, src in (("in", "input_tokens"), ("out", "output_tokens"), ("cw", "cache_creation_input_tokens"),
                         ("cr", "cache_read_input_tokens")):
            with contextlib.suppress(TypeError, ValueError):
                if int(usage.get(src) or 0) > 0:
                    row[key] = int(usage[src])
    with contextlib.suppress(OSError):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(COST_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        trim_cost_log()  # the log never grows without bound: old rows go once it passes COST_LOG_MAX


def cost_model(row: dict[str, Any]) -> str:
    """Nama model sebuah baris catatan biaya: "Sonnet 5.6"; id bertanggal dan id pendek dari model yang sama sama saja."""
    model = str(row.get("model") or "?")
    return model_name(model) or model


def cost_history(now: float | None = None) -> dict[str, Any]:
    """Jumlah biaya dari catatan lokal: hari ini, 7 hari, 30 hari terakhir, dan per model (30 hari)."""
    now = now or time.time()
    today = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    out: dict[str, Any] = {"today": 0.0, "week": 0.0, "month": 0.0, "models": {}, "turns": 0}
    for row in cost_rows():
        t, cost = row["t"], row["cost"]
        if t < now - 30 * 86400:
            continue
        out["month"] += cost
        out["turns"] += 1
        name = cost_model(row)
        out["models"][name] = out["models"].get(name, 0.0) + cost
        if t >= now - 7 * 86400:
            out["week"] += cost
        if t >= today:
            out["today"] += cost
    return out


def usage_stats(days: int = 30, now: float | None = None) -> dict[str, Any]:
    """Data dashboard biaya (GUI): biaya & giliran per hari (lokal), per model, dan per folder proyek."""
    now = now or time.time()
    start = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() - (days - 1) * 86400
    per_day: dict[str, list[float]] = {}
    for i in range(days):
        per_day[datetime.fromtimestamp(start + i * 86400 + 3600).strftime("%Y-%m-%d")] = [0.0, 0]
    models: dict[str, float] = {}
    repos: dict[str, float] = {}
    for row in cost_rows():
        t, cost = row["t"], row["cost"]
        if t < start or t > now + 60:
            continue
        day = datetime.fromtimestamp(t).strftime("%Y-%m-%d")
        if day in per_day:
            per_day[day][0] += cost
            per_day[day][1] += 1
        m = cost_model(row)
        models[m] = models.get(m, 0.0) + cost
        r = str(row.get("repo") or T("(unnamed)", "(tanpa nama)"))
        repos[r] = repos.get(r, 0.0) + cost
    h = cost_history(now)
    top = lambda d: [{"name": k, "cost": round(v, 4)} for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:8]]
    return {"days": [{"date": d, "cost": round(v[0], 4), "turns": v[1]} for d, v in per_day.items()],
            "models": top(models), "repos": top(repos), "today": round(h["today"], 4), "week": round(h["week"], 4),
            "month": round(h["month"], 4), "turns": h["turns"], "cache": cache_stats(days, now),
            "limits": [{"period": s["period"], "cap": s["cap"], "spent": round(s["spent"], 4), "pct": round(s["pct"], 1)}
                       for s in budget_status(now)]}


def show_cost_history() -> None:
    h = cost_history()
    if not h["turns"]:
        return
    console.print(T(f"[dim]On this computer:[/] today [bold]${h['today']:.2f}[/] · 7 days [bold]${h['week']:.2f}[/] · "
                    f"30 days [bold]${h['month']:.2f}[/] [dim]({many(h['turns'], 'turn')})[/]",
                    f"[dim]Di komputer ini:[/] hari ini [bold]${h['today']:.2f}[/] · 7 hari [bold]${h['week']:.2f}[/] · "
                    f"30 hari [bold]${h['month']:.2f}[/] [dim]({h['turns']} giliran)[/]"))
    top = sorted(h["models"].items(), key=lambda kv: -kv[1])[:4]
    if top:
        console.print(T("[dim]By model (30 days): ", "[dim]Per model (30 hari): ")
                      + " · ".join(f"{rich_escape(m)} ${c:.2f}" for m, c in top) + "[/]")
    line = cache_line()
    if line:
        console.print(line)


