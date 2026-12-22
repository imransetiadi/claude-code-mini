async def catch_up_choices(client: Any, ui: UI, mode: str, model: str, effort: str | None) -> None:
    """The engine takes a second or two to start. A mode, model or effort picked in that time (GUI menus, Shift+Tab)
    must reach it too: otherwise the screen says "ask first" while Claude still edits without asking."""
    if ui.args.mode != mode:
        await ui.push_mode(ui.args.mode, mode)
    try:
        if ui.args.model != model:
            await client.set_model(ui.args.model)
        if (ui.args.effort or "") != (effort or ""):
            await apply_flags(client, ui, effortLevel=ui.args.effort or None)
    except Exception as e:
        err = rich_escape(str(e) or type(e).__name__)
        console.print(T(f"[red]✗ Could not switch the model or effort: {err}[/]", f"[red]✗ Gagal mengganti model atau effort: {err}[/]"))


async def close_engine(client: Any, working: bool, unread: bool = False) -> None:
    """Close the Claude process, and with it what Claude is doing (working). Closing its input isn't enough then: it
    first waits for the command that runs, the SDK ends it after 5 seconds, and on Windows the command goes on alone.
    So Claude is stopped first, as with Esc. unread: Claude would go on with a message it hasn't read yet, and that
    message goes back to the message box; the process is then ended at once."""
    if not working:
        with contextlib.suppress(Exception):
            await client.disconnect()
        return
    process = getattr(getattr(client, "_transport", None), "_process", None)
    tree: WindowsProcessTree | None = None
    if WINDOWS and process is not None:
        with contextlib.suppress(Exception):
            tree = WindowsProcessTree(process.pid)

    async def swallow() -> None:  # nobody reads the messages any more: a full pipe would hold up the answer to interrupt()
        async for _ in client.receive_messages():
            pass

    async def follow() -> None:
        while tree is not None:
            await asyncio.sleep(0.3)
            tree.look()

    helpers = [asyncio.ensure_future(swallow()), asyncio.ensure_future(follow())]
    try:
        with contextlib.suppress(Exception):
            if unread and process is not None:
                process.terminate()
            else:
                await asyncio.wait_for(client.interrupt(), 3)
        with contextlib.suppress(Exception):
            await client.disconnect()
        until = time.monotonic() + 1.5  # what stops by itself (an MCP server, a command that cleans up) may do so
        while tree is not None and tree.left() and time.monotonic() < until:
            await asyncio.sleep(0.1)
    finally:
        for job in helpers:
            job.cancel()
        await asyncio.gather(*helpers, return_exceptions=True)
        if tree is not None:
            with contextlib.suppress(Exception):
                tree.stop()


async def session(ui: UI, resume_id: str | None, continue_last: bool = False) -> Any:
    """Satu proses Claude. Return "exit", "clear", "recover" (error), atau ("resume", id)."""
    # asyncio.run (Python 3.11+) membatalkan seluruh sesi saat Ctrl+C; kita mau perilaku klasik:
    # Ctrl+C di pertanyaan singkat = batal menjawab, saat Claude bekerja = hentikan Claude.
    # (GUI: Ctrl+C di terminal menutup GUI dengan rapi, diatur run_gui.)
    if not getattr(ui, "gui", False):
        with contextlib.suppress(ValueError):
            signal.signal(signal.SIGINT, signal.default_int_handler)
    tell_settings_notes()
    client = ClaudeSDKClient(options=build_options(ui, resume_id, continue_last))
    started = (ui.args.mode, ui.args.model, ui.args.effort)  # what this process starts with
    reader: asyncio.Future | None = None
    watch: asyncio.Future | None = None
    try:
        try:
            await client.connect()
        except (CLINotFoundError, WrongAuthSource):
            raise
        except Exception as e:
            if getattr(ui, "fork_used", False) and resume_id:  # /edit ditolak mesin: lanjutkan percakapannya biasa
                ui.fork_used = False  # type: ignore[attr-defined]
                console.print(T(f"[yellow]⚠ Couldn't take the conversation back to that point ({rich_escape(clip(str(e), 160))}); "
                                "continuing as usual.[/]",
                                f"[yellow]⚠ Percakapan tidak bisa dikembalikan ke titik itu ({rich_escape(clip(str(e), 160))}); "
                                "dilanjutkan seperti biasa.[/]"))
                return ("resume", resume_id)
            LOG.error("mesin gagal start: %s: %s", type(e).__name__, e)
            raise StartFailed(str(e) or type(e).__name__) from e
        ui.fork_used = False  # type: ignore[attr-defined]
        LOG.info("mesin tersambung%s", f" (lanjut percakapan {resume_id})" if resume_id else
                 " (lanjut percakapan terakhir)" if continue_last else "")
        ui.attach(client)
        ui.was_connected = True  # type: ignore[attr-defined]
        await catch_up_choices(client, ui, *started)
        reader = asyncio.ensure_future(pump(client, ui))
        watch = asyncio.ensure_future(budget_watch(ui))  # /budget limits also hold in the middle of a turn
        await load_commands(client, ui)

        # Goal (/goal) hidup di proses Claude Code: dipulihkan saat --resume/-c dan saat sambung ulang
        # ke sesi yang sama; hilang kalau proses baru dimulai tanpa sesi.
        if ui.goal and not resume_id:
            console.print(T(f"[yellow]🎯 Goal lost because the Claude process restarted without a session:[/] "
                            f"{rich_escape(ui.goal_cond(ui.goal.condition))} [dim]· run /goal again if you still need it[/]",
                            f"[yellow]🎯 Goal hilang karena proses Claude dimulai ulang tanpa sesi:[/] "
                            f"{rich_escape(ui.goal_cond(ui.goal.condition))} [dim]· jalankan /goal lagi kalau masih perlu[/]"))
            ui.goal = None
        elif resume_id or continue_last:
            try:
                await goal_check(client, ui, "recovered" if ui.goal else "startup")
            except WrongAuthSource:
                raise
            except Exception as e:
                ui.spin_stop()
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{rich_escape(explain_error(e, ui.args.buffer_mb))}")
                return "recover"

        if ui.args.print:  # mode sekali jalan (-p)
            raw = ui.args.print
            if raw.lstrip().startswith("/"):  # perintah slash dikirim apa adanya (tanpa lampiran @file)
                to_send = raw.strip()
                if to_send.lower().split() in [["/goal", w] for w in GOAL_CLEAR_ALIASES]:
                    to_send = "/goal clear"
                if to_send.split()[0] == "/goal":
                    await handle_command(to_send, client, ui)  # tandai jawaban /goal yang ditunggu + peringatan mode
            else:
                to_send = compose(ui, raw)
                piped = getattr(ui.args, "stdin_text", "")
                if piped:  # `git diff | claude-code-mini -p "review"`: isi pipe ikut dikirim di belakang prompt
                    cut = len(piped) > STDIN_MAX
                    piped = piped[:STDIN_MAX] + (T("\n…(truncated)…", "\n…(dipotong)…") if cut else "")
                    console.print(T(f"[dim]  ⎿ Piped input attached ({len(piped.splitlines())} lines"
                                    + (", truncated" if cut else "") + ")[/]",
                                    f"[dim]  ⎿ Input dari pipe dilampirkan ({len(piped.splitlines())} baris"
                                    + (", dipotong" if cut else "") + ")[/]"))
                    to_send += T(f"\n\nPiped input (stdin):\n<stdin>\n{piped.rstrip()}\n</stdin>",
                                 f"\n\nInput dari pipe (stdin):\n<stdin>\n{piped.rstrip()}\n</stdin>")
            over = budget_over()
            if over:  # daily / monthly limit (/budget): unattended runs stop here too
                console.print(f"[red]✗ {rich_escape(over)}[/]")
                ui.exit_code, ui.budget_reason = 1, over
                return "exit"
            await run_turn(client, ui, to_send, raw)
            await print_limit_retry(client, ui)
            main_result, main_interrupted = ui.last_result, ui.interrupted  # dicek ulang di bawah untuk exit code
            over_budget = bool(ui.budget_stop)
            await goal_after_turn(client, ui)
            await wait_background(ui)
            if (ui.goal and not ui.goal.paused and not ui.cli_busy and ui.last_result is not None
                    and ui.last_result.num_turns > 0):  # ada giliran yang dinilai -> pastikan statusnya
                await goal_check(client, ui, "print")
            if ui.goal:  # belum selesai (dijeda / batas cek): beri tahu cara melanjutkan + exit code khusus
                console.print(T(f"[yellow]⏸ Goal not finished (paused):[/] {rich_escape(ui.goal_cond(ui.goal.condition))}",
                                f"[yellow]⏸ Goal belum selesai (dijeda):[/] {rich_escape(ui.goal_cond(ui.goal.condition))}"))
                if ui.session_id:
                    console.print(T("[dim]Continue with:[/]", "[dim]Lanjutkan dengan:[/]"))
                    console.print(f"  {self_command()} {quote_arg(str(ui.repo))} --resume {ui.session_id}", soft_wrap=True)
                ui.exit_code = 3
            elif ui.goal_refused or ui.goal_failed:  # ditolak / dihapus setelah error: jangan terlihat seperti sukses
                ui.exit_code = 3
            elif main_interrupted:  # Ctrl+C = 130; izin yang tak bisa ditanyakan (tanpa terminal) = gagal biasa
                ui.exit_code = 1 if ui.perm_unanswerable or over_budget else 130
            elif main_result is not None and (main_result.is_error or main_result.subtype != "success"):
                ui.exit_code = 1  # error / budget habis: jangan terlihat sukses di script & CI
            elif ui.pump_error is not None:  # mesin Claude mati saat menunggu tugas background
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{rich_escape(explain_error(ui.pump_error, ui.args.buffer_mb))}")  # type: ignore[arg-type]
                ui.exit_code = 1
            elif getattr(ui, "auto_failed", False) or getattr(ui, "bg_timed_out", False):
                ui.exit_code = 1  # tanggapan otomatis gagal / tugas background tidak selesai: bukan sukses
            return "exit"

        prefill = getattr(ui, "next_prefill", "") or ""  # /edit: teks pesan yang diedit siap diubah
        ui.next_prefill = ""  # type: ignore[attr-defined]
        if prefill and getattr(ui, "gui", False):
            ui.hub.emit("prefill", {"text": prefill})
            prefill = ""
        while True:
            try:
                prompt = await ui.prompt.read(prefill)
            except EOFError:
                if ui.exit_confirmed or confirm_drop_tasks(ui, T("exiting", "keluar")):
                    console.print()
                    return "exit"
                prefill = ""
                continue
            except KeyboardInterrupt:
                prefill = ""
                if ui.auto_running():  # Ctrl+C saat Claude menanggapi tugas background -> hentikan dulu
                    ui.interrupt_auto()
                    continue
                now = time.monotonic()
                if now - ui.last_ctrl_c < 2:
                    console.print()
                    return "exit"
                ui.last_ctrl_c = now
                n = len(ui.running_bg())
                console.print(T("[dim](press Ctrl+C again to exit"
                                + (f" — {n} background tasks will stop too" if n else "") + ")[/]",
                                "[dim](tekan Ctrl+C sekali lagi untuk keluar"
                                + (f" — {n} tugas background akan ikut berhenti" if n else "") + ")[/]"))
                continue
            except WrongAuthSource:
                raise
            except Hibernate:  # GUI: idle for a while; the process stops and the conversation resumes on the next message
                LOG.info("percakapan menganggur: proses Claude dihentikan sampai pesan berikutnya")
                return ("sleep", ui.session_id)
            except Exception as e:  # mesin Claude mati saat user di prompt (dilempar lewat prompt.abort)
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{rich_escape(explain_error(e, ui.args.buffer_mb))}")
                return "recover"
            prefill = ""
            if ui.pump_error is not None:
                if isinstance(ui.pump_error, WrongAuthSource):
                    raise ui.pump_error
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{rich_escape(explain_error(ui.pump_error, ui.args.buffer_mb))}")  # type: ignore[arg-type]
                return "recover"
            if not prompt:
                continue
            if prompt == "?":
                prompt = "/help"
            if prompt.startswith("!"):
                if getattr(ui, "gui", False):  # GUI tetap responsif selama command berjalan
                    await asyncio.to_thread(ui.run_shell, prompt[1:].strip())
                else:
                    ui.run_shell(prompt[1:].strip())
                continue
            if prompt.startswith("#") and not prompt.startswith("##") and "\n" not in prompt and prompt[1:].strip():
                ui.add_memory(prompt[1:].strip())
                continue
            if ui.goal and ui.goal_auto_err and not ui.cli_busy:
                # Giliran otomatis tadi berakhir error: Claude Code mungkin sudah menghapus goal-nya. Pastikan dulu,
                # supaya giliran berikutnya tidak melaporkan "goal berakhir" seolah-olah tercapai.
                ui.goal_err, ui.goal_auto_err = ui.goal_auto_err, ""
                try:
                    await goal_check(client, ui, "auto_error")
                except WrongAuthSource:
                    raise
                except Exception as e:
                    ui.spin_stop()
                    console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{rich_escape(explain_error(e, ui.args.buffer_mb))}")
                    return "recover"
            if prompt.startswith("/"):
                if prompt.lower().split() in [["/goal", w] for w in GOAL_CLEAR_ALIASES]:
                    prompt = "/goal clear"  # padanan Indonesia -> kata yang dimengerti Claude Code
                try:
                    action = await handle_command(prompt, client, ui)
                except WrongAuthSource:
                    raise
                except Exception as e:  # mesin menolak (/mode, /model) atau argumen yang aneh: sesi tetap jalan
                    console.print(T(f"[red]✗ {rich_escape(prompt.split()[0])} failed: "
                                    f"{rich_escape(clip(oneline(str(e) or type(e).__name__), 300))}[/]",
                                    f"[red]✗ {rich_escape(prompt.split()[0])} gagal: "
                                    f"{rich_escape(clip(oneline(str(e) or type(e).__name__), 300))}[/]"))
                    continue
                if isinstance(action, tuple) and action[0] == "send":  # the command produced a message (/prompts, /issue)
                    prompt = action[1]
                    if getattr(ui, "gui", False):
                        ui.show_user(prompt)
                    action = "prompt"
                if action not in ("forward", "prompt"):
                    if action is not None:
                        return action
                    continue
                to_send = prompt if action == "forward" else compose(ui, prompt)  # perintah slash tetap di awal pesan
            else:
                try:
                    to_send = compose(ui, prompt)
                except Exception as e:  # lampiran yang tidak bisa dibaca dll.: pesan tidak dikirim, sesi tetap jalan
                    console.print(T(f"[red]✗ Couldn't prepare the message: {rich_escape(str(e) or type(e).__name__)}[/]",
                                    f"[red]✗ Pesan tidak bisa disiapkan: {rich_escape(str(e) or type(e).__name__)}[/]"))
                    continue
            over = budget_over()
            if over:  # daily / monthly limit (/budget) is used up: nothing is sent, the message goes back to the box
                console.print(f"[red]✗ {rich_escape(over)}[/]")
                if getattr(ui, "gui", False):
                    ui.hub.emit("prefill", {"text": prompt})
                else:
                    prefill = prompt
                continue
            if ui.prompt.interactive:
                # Giliran jalan sebagai task: prompt langsung aktif lagi, jadi user bisa mengirim pesan susulan
                # atau mengantrekan perintah selagi Claude bekerja (seperti Claude Code).
                ui.turn_task = asyncio.ensure_future(turn_job(client, ui, to_send, prompt))
                continue
            try:
                await run_turn(client, ui, to_send, prompt)
                await goal_after_turn(client, ui)
            except WrongAuthSource:
                raise
            except Exception as e:  # mesin Claude crash / koneksi putus -> sambung ulang
                ui.spin_stop()
                console.print(T("\n[red]✗ Error:[/] ", "\n[red]✗ Terjadi error:[/] ") + f"{rich_escape(explain_error(e, ui.args.buffer_mb))}")
                return "recover"
            prefill = ui.keys.take_typeahead()
    finally:
        working = ui.pump_error is None and (ui.turn_task is not None or ui.fg_active or ui.cli_busy or bool(ui.running_bg()))
        unread = bool(ui.sent_pending)
        shell = ui.shell_proc
        if shell is not None:  # GUI: a !command still runs (its thread would keep the program open until it ends)
            ui.shell_stopped = True
            await asyncio.to_thread(kill_tree, shell)
        task = ui.turn_task
        if task is not None:  # keluar / /clear / /resume / recover saat giliran masih jalan
            task.cancel()
            with contextlib.suppress(BaseException):
                await task
        ui.prompt.stop()
        ui.spin_stop()
        ui.keys.stop()
        for job in (watch, reader):
            if job is not None:
                job.cancel()
                with contextlib.suppress(BaseException):
                    await job
        n = len(ui.running_bg())
        if n:
            console.print(T(f"[dim]⏹ {n} background tasks stopped because the Claude process closed.[/]",
                            f"[dim]⏹ {n} tugas background dihentikan karena proses Claude ditutup.[/]"))
        await close_engine(client, working, unread)


def keep_awake() -> None:
    """Cegah komputer tidur (sleep) selama claude-code-mini jalan, berhenti otomatis saat keluar.
    macOS: `caffeinate -i`. Windows: SetThreadExecutionState (layar tetap boleh mati)."""
    if os.environ.get("CCMINI_NO_CAFFEINATE"):
        return
    if WINDOWS:
        with contextlib.suppress(Exception):
            import ctypes

            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        return
    if sys.platform != "darwin":
        return
    try:
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def self_command() -> str:
    """Cara menjalankan script ini lagi (untuk petunjuk --resume)."""
    if os.environ.get("CCMINI_LAUNCHER"):
        return "claude-code-mini"
    return f"{PY_CMD} {quote_arg(sys.argv[0])}"


