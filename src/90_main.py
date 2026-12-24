STDIN_MAX = 1_000_000  # batas isi pipe yang ikut dikirim ke Claude di mode -p (karakter)


def read_piped_stdin() -> str:
    """Isi stdin kalau berupa pipe atau file (`git diff | claude-code-mini -p …`, `… -p "…" < log.txt`).
    Terminal dan /dev/null (NUL) dilewati, jadi -p biasa tidak pernah menunggu ketikan."""
    import stat

    if is_terminal(sys.stdin):
        return ""
    try:
        mode = os.fstat(sys.stdin.fileno()).st_mode
    except (OSError, ValueError, AttributeError):
        return ""
    if not (stat.S_ISFIFO(mode) or stat.S_ISREG(mode)):
        return ""
    try:
        data = sys.stdin.buffer.read(STDIN_MAX * 4 + 1)
    except (OSError, ValueError):
        return ""
    return data.decode("utf-8", "replace").replace("\r\n", "\n")


def print_json_result(out: Any, ui: Any, code: int, error: str | None, started: float) -> None:
    """--output-format json: satu objek JSON di stdout (semua tampilan lain ke stderr)."""
    res = getattr(ui, "last_result", None) if ui is not None else None
    usage = getattr(res, "usage", None) or {}
    data = {
        "type": "result",
        "is_error": code != 0,
        "exit_code": code,
        "result": (getattr(res, "result", None) or "") if res is not None else "",
        "session_id": (getattr(ui, "session_id", None) or "") if ui is not None else "",
        "model": getattr(getattr(ui, "args", None), "model", "") if ui is not None else "",
        "num_turns": getattr(res, "num_turns", 0) if res is not None else 0,
        "duration_ms": int((time.monotonic() - started) * 1000),
        "cost_usd": round(getattr(ui, "cost_total", 0.0), 6) if ui is not None else 0.0,
        "usage": {k: usage.get(k, 0) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                               "cache_creation_input_tokens")} if isinstance(usage, dict) else {},
        "error": error,
    }
    out.write(json.dumps(data, ensure_ascii=False) + "\n")
    out.flush()


def json_error_reason(ui: Any, code: int) -> str:
    """Alasan singkat untuk "error" di output JSON (detailnya tetap di stderr)."""
    if ui is None:
        return T("claude-code-mini stopped before Claude started working (e.g. API key not set); see stderr",
                 "claude-code-mini berhenti sebelum Claude mulai bekerja (mis. API key belum di-set); lihat stderr")
    if code == 3:
        return T("goal not finished, rejected, or cancelled", "goal belum selesai, ditolak, atau dibatalkan")
    if code == 130:
        return T("stopped with Ctrl+C", "dihentikan dengan Ctrl+C")
    if getattr(ui, "perm_unanswerable", False):
        return T("a permission prompt couldn't be asked without a terminal; set up permission rules or use --yolo "
                 "in a sandbox",
                 "ada izin yang tidak bisa ditanyakan tanpa terminal; siapkan aturan izin atau pakai --yolo di sandbox")
    if getattr(ui, "budget_reason", ""):
        return str(ui.budget_reason)
    if getattr(ui, "bg_timed_out", False):
        return T("background tasks didn't finish before the time limit (CCMINI_BG_TIMEOUT)",
                 "tugas background belum selesai saat batas waktu (CCMINI_BG_TIMEOUT) habis")
    if getattr(ui, "api_error", None):
        kind, text = ui.api_error
        return api_failure(text or kind, kind)
    res = getattr(ui, "last_result", None)
    if res is not None and getattr(res, "subtype", "success") != "success":
        return T(f"turn stopped: {res.subtype}", f"giliran berhenti: {res.subtype}")
    return T("turn failed; see stderr", "giliran gagal; lihat stderr")


def arg_budget(value: str) -> float:
    """--budget: a finite amount above 0. `--budget 0` used to mean "no limit" without saying so, and a negative or
    non-numeric amount only failed later as a misleading "the Claude Code engine failed to start"."""
    try:
        amount = float(value)
    except ValueError:
        amount = 0.0
    if not 0 < amount < float("inf"):  # also rejects nan
        raise argparse.ArgumentTypeError(T(f"{value!r} isn't an amount above 0 (e.g. --budget 5; leave --budget out for no limit)",
                                           f"{value!r} bukan angka di atas 0 (mis. --budget 5; tanpa --budget = tanpa batas)"))
    return amount


def arg_whole(low: int, high: int) -> Any:
    """A whole number from low to high (--port, --buffer-mb): out-of-range values are refused when the command line is
    read, with the allowed range, instead of surfacing later as a traceback or an engine error."""
    def parse(value: str) -> int:
        try:
            n = int(value)
        except ValueError:
            n = low - 1
        if not low <= n <= high:
            raise argparse.ArgumentTypeError(T(f"{value!r} isn't a whole number from {low} to {high}",
                                               f"{value!r} bukan bilangan bulat dari {low} sampai {high}"))
        return n
    return parse


def main() -> None:
    started = time.monotonic()
    if "--setup" in sys.argv[1:]:  # biasanya sudah ditangani bootstrap(); ini cadangan kalau main() dipanggil langsung
        setup()
        return
    p = argparse.ArgumentParser(prog="claude-code-mini",
                                description=T("claude-code-mini: a mini Claude Code that runs on an API key "
                                              "(Claude Agent SDK)",
                                              "claude-code-mini: Claude Code versi mini via API key (Claude Agent SDK)"))
    p.add_argument("repo", nargs="?", default=".", help=T("repo folder to work in (default: current folder)",
                                                          "folder repo yang dikerjakan (default: folder sekarang)"))
    p.add_argument("--model",
                   help=T(f"Claude model or alias {'/'.join(MODEL_FAMILIES)}, an older version such as opus-5.5, or a full id "
                          f"(default: your last choice, or {DEFAULT_MODEL})",
                          f"model Claude atau alias {'/'.join(MODEL_FAMILIES)}, versi lama seperti opus-5.5, atau id lengkap "
                          f"(default: pilihan terakhirmu, atau {DEFAULT_MODEL})"))
    p.add_argument("--mode", choices=MODES,
                   help=T(f"initial permission mode (default: your last choice, or {DEFAULT_MODE})",
                          f"mode izin awal (default: pilihan terakhirmu, atau {DEFAULT_MODE})"))
    p.add_argument("--effort", choices=[*EFFORTS, "auto"],
                   help=T("how hard Claude thinks; auto = the model's default (default: your last choice, or auto)",
                          "seberapa keras Claude berpikir; auto = bawaan model (default: pilihan terakhirmu, atau auto)"))
    p.add_argument("--budget", type=arg_budget, help=T("maximum cost in USD, e.g. 5", "batas biaya maksimal dalam USD, mis. 5"))
    p.add_argument("--on-limit", choices=sorted(LIMIT_ALIASES),
                   metavar=T("{auto,manual,ask}", "{otomatis,manual,tanya}"),
                   help=T("on API limit: continue automatically on reset, manual, or ask first (default: your last "
                          "choice from /limit, or ask)",
                          "kalau kena limit API: lanjut otomatis saat reset, manual, atau tanya dulu (bawaan: pilihan "
                          "terakhir dari /limit, atau tanya)"))
    p.add_argument("--lang", choices=sorted(LANG_ALIASES), metavar="{en,id}",
                   help="interface language for this run: en (English, default) or id (Indonesian); "
                        "/language remembers a choice")
    p.add_argument("--yolo", action="store_true", help=T("run every tool without asking for permission - be careful!",
                                                         "semua tool jalan tanpa tanya izin - hati-hati!"))
    p.add_argument("--no-guard", action="store_true",
                   help=T("don't ask before dangerous commands such as rm -rf ~ (the guard is on in every mode, --yolo too)",
                          "jangan tanya sebelum command berbahaya seperti rm -rf ~ (penjaga aktif di semua mode, juga --yolo)"))
    p.add_argument("-c", "--continue", dest="cont", action="store_true",
                   help=T("continue the last conversation", "lanjutkan percakapan terakhir"))
    p.add_argument("-r", "--resume", nargs="?", const="", metavar="SESSION_ID",
                   help=T("resume an earlier conversation (no ID = pick from a list)",
                          "lanjutkan percakapan lama (tanpa ID = pilih dari daftar)"))
    p.add_argument("-p", "--print", metavar="PROMPT",
                   help=T("run one prompt and exit (exit code: 0 success, 1 error, 3 goal not finished)",
                          "jalankan satu prompt lalu keluar (exit code: 0 sukses, 1 error, 3 goal belum selesai)"))
    p.add_argument("--queue", metavar="FILE",
                   help=T("run every task in FILE (one per line) with -p, one after another, then print a summary; "
                          "with --worktree each task gets its own branch",
                          "jalankan tiap tugas di FILE (satu per baris) dengan -p, satu per satu, lalu cetak ringkasannya; "
                          "dengan --worktree tiap tugas dapat branch sendiri"))
    p.add_argument("--output-format", choices=["text", "json"], default="text",
                   help=T("-p mode: text (default) or json (one JSON object on stdout: answer, cost, session id, exit "
                          "code; everything else to stderr)",
                          "mode -p: text (bawaan) atau json (satu objek JSON di stdout: jawaban, biaya, session id, exit "
                          "code; tampilan lain ke stderr)"))
    p.add_argument("--buffer-mb", type=arg_whole(1, 4096), default=DEFAULT_BUFFER_MB,
                   help=T(f"max tool output size in MB (default: {DEFAULT_BUFFER_MB})",
                          f"batas ukuran output tool dalam MB (default: {DEFAULT_BUFFER_MB})"))
    p.add_argument("--setup", action="store_true",
                   help=T("install/update the libraries & the `claude-code-mini` command",
                          "pasang/update library & perintah `claude-code-mini`"))
    p.add_argument("--update", action="store_true",
                   help=T("update to the latest version from GitHub (script + libraries)",
                          "update ke versi terbaru dari GitHub (script + library)"))
    p.add_argument("--rollback", nargs="?", const="", metavar="VERSION",
                   help=T("go back to the version from before the last update, or to one release (--rollback 1.5.0)",
                          "kembali ke versi sebelum update terakhir, atau ke satu rilis (--rollback 1.5.0)"))
    p.add_argument("--backup", nargs="?", const="", metavar="FILE",
                   help=T("save your settings, saved prompts and conversations in one file (default: in your home folder); "
                          "the API key is never in it",
                          "simpan setelan, prompt simpanan, dan percakapan dalam satu file (bawaan: di folder home); API key "
                          "tidak pernah ikut"))
    p.add_argument("--restore", metavar="FILE",
                   help=T("put a backup back, also on another computer; shows what is in it and asks first",
                          "kembalikan sebuah backup, juga di komputer lain; isinya ditampilkan dan ditanya dulu"))
    p.add_argument("--map", action="append", metavar=T("OLD=NEW", "LAMA=BARU"),
                   help=T("with --restore: the conversations of the folder OLD belong to the folder NEW on this computer",
                          "dengan --restore: percakapan dari folder LAMA menjadi milik folder BARU di komputer ini"))
    p.add_argument("--set-key", action="store_true",
                   help=T("save / replace the API key (rotate); the key is checked with Anthropic first and never "
                          "shown on screen",
                          "simpan / ganti API key (rotate); key dicek dulu ke Anthropic dan tidak tampil di layar"))
    p.add_argument("--set-jev-key", action="store_true",
                   help=T("save the key for Jev, the optional second look at risky commands (/jev); never shown on screen",
                          "simpan key untuk Jev, pemeriksa kedua yang opsional untuk command berisiko (/jev); tidak tampil di layar"))
    p.add_argument("--doctor", action="store_true",
                   help=T("check the install: versions, libraries, command, PATH, API key, connection",
                          "periksa instalasi: versi, library, perintah, PATH, API key, koneksi"))
    p.add_argument("--bundle", action="store_true",
                   help=T("with --doctor: save the results + logs to a zip file for a bug report (API key redacted)",
                          "dengan --doctor: simpan hasilnya + log ke file zip untuk laporan bug (API key disensor)"))
    p.add_argument("--user-settings", action="store_true",
                   help=T("also load user settings from ~/.claude (skills, agents, commands, hooks, MCP, user "
                          "CLAUDE.md); default: project settings only. Same as CCMINI_USER_SETTINGS=1",
                          "muat juga setelan user dari ~/.claude (skill, agent, perintah, hook, MCP, CLAUDE.md user); "
                          "bawaan: hanya setelan proyek. Sama dengan CCMINI_USER_SETTINGS=1"))
    p.add_argument("--version", action="store_true",
                   help=T("show the versions of claude-code-mini, the SDK, and Claude Code",
                          "tampilkan versi claude-code-mini, SDK, dan Claude Code"))
    p.add_argument("--app", action="store_true",
                   help=T("started from the app icon: pick a folder in a window if none is given, keep the window "
                          "open on errors",
                          "dijalankan dari ikon aplikasi: pilih folder lewat jendela kalau belum diberikan, jendela "
                          "tetap terbuka kalau error"))
    p.add_argument("--remove-app", action="store_true",
                   help=T("remove the app icon made by --setup (the command stays)",
                          "hapus ikon aplikasi buatan --setup (perintahnya tetap ada)"))
    p.add_argument("--gui", action="store_true",
                   help=T("open the GUI in the browser (local server on 127.0.0.1, no extra libraries)",
                          "buka tampilan GUI di browser (server lokal di 127.0.0.1, tanpa library tambahan)"))
    p.add_argument("--port", type=arg_whole(0, 65535), default=GUI_PORT,
                   help=T(f"GUI port (default: {GUI_PORT}; if taken, another port is picked)",
                          f"port GUI (default: {GUI_PORT}; kalau terpakai, dipilih port lain)"))
    p.add_argument("--no-browser", action="store_true",
                   help=T("GUI: don't open the browser automatically (e.g. on a server; open the URL over an SSH tunnel)",
                          "GUI: jangan buka browser otomatis (mis. di server; buka URL-nya lewat SSH tunnel)"))
    p.add_argument("--host", metavar=T("ADDRESS", "ALAMAT"),
                   help=T("GUI: allow access from a phone / other computer: tailscale (recommended, encrypted), a "
                          "specific IP, or 0.0.0.0 (all networks). Default: this computer only (127.0.0.1)",
                          "GUI: buka akses dari HP / komputer lain: tailscale (disarankan, terenkripsi), IP tertentu, atau "
                          "0.0.0.0 (semua jaringan). Bawaan: hanya komputer ini (127.0.0.1)"))
    p.add_argument("--allow-host", action="append", metavar=T("NAME", "NAMA"),
                   help=T("GUI with --host: an extra host name to accept, e.g. a Tailscale MagicDNS name",
                          "GUI dengan --host: nama host tambahan yang diterima, mis. nama MagicDNS Tailscale"))
    p.add_argument("-w", "--worktree", nargs="?", const="", metavar=T("NAME", "NAMA"),
                   help=T("work in a separate git worktree (branch ccm/NAME, the main working folder is untouched); "
                          "an existing name = continue that worktree",
                          "kerjakan di git worktree terpisah (branch ccm/NAMA, folder kerja utama tidak tersentuh); "
                          "nama yang sudah ada = lanjutkan worktree itu"))
    args = p.parse_args()
    setup_logging()
    with contextlib.suppress(Exception):
        flags = sorted(a.split("=")[0] for a in sys.argv[1:] if a.startswith("-"))  # nama opsi saja, tanpa isi prompt
        LOG.info("start %s · Python %s · %s · opsi: %s", blob_sha(Path(__file__).read_bytes())[:7],
                 sys.version.split()[0], sys.platform, " ".join(flags) or "-")
    if args.update:  # biasanya sudah ditangani bootstrap()
        update_self()
    if args.remove_app:  # biasanya sudah ditangani bootstrap()
        remove_desktop_app()
    if args.app:
        prepare_app_launch(args)
    if args.output_format == "json" and args.print is None:
        p.error(T("--output-format json only works with -p", "--output-format json hanya untuk -p"))
    args.stdin_text = ""
    if args.print is not None:
        piped = read_piped_stdin()
        if args.print.strip() in ("", "-"):  # `… | claude-code-mini -p -`: seluruh prompt dari pipe
            args.print, piped = piped.strip(), ""
        args.stdin_text = piped if piped.strip() else ""
    if args.print is not None and not args.print.strip():
        p.error(T("-p needs a prompt, e.g. -p \"run the tests\" (or -p - to read the prompt from a pipe)",
                  "-p butuh isi prompt, mis. -p \"jalankan test\" (atau -p - untuk membaca prompt dari pipe)"))
    json_out = None
    if args.output_format == "json":  # stdout hanya untuk JSON; tampilan biasa (rich, peringatan) ke stderr
        json_out, sys.stdout = sys.stdout, sys.stderr
    ui_ref: list[Any] = []
    code, error = 0, None
    try:
        _run(args, p, ui_ref)
    except SystemExit as e:
        if e.code not in (None, 0):
            LOG.info("keluar dengan kode %s", e.code if isinstance(e.code, int) else 1)
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        error = e.code if isinstance(e.code, str) else None
        raise
    except BaseException as e:
        code, error = 1, f"{type(e).__name__}: {e}"
        if not isinstance(e, KeyboardInterrupt):
            LOG.exception("berhenti karena error tak terduga")
        raise
    finally:
        _APP_EXIT[:] = [130 if isinstance(sys.exc_info()[1], KeyboardInterrupt) else code]
        if json_out is not None:
            ui = ui_ref[0] if ui_ref else None
            if ui is not None and not code:
                code = ui.exit_code or 0
            if error is None and code:
                error = json_error_reason(ui, code)
            print_json_result(json_out, ui, code, error, started)


def _run(args: argparse.Namespace, p: argparse.ArgumentParser, ui_ref: list[Any]) -> None:
    if args.gui and args.print:
        p.error(T("--gui can't be combined with -p", "--gui tidak bisa digabung dengan -p"))
    if (args.host or args.allow_host) and not args.gui:
        p.error(T("--host and --allow-host only work with --gui", "--host dan --allow-host hanya untuk --gui"))
    if args.map and args.restore is None:
        p.error(T("--map only works with --restore", "--map hanya untuk --restore"))
    if args.yolo:
        args.mode = "bypassPermissions"
    check_settings()
    if args.backup is not None:
        backup_cli(args.backup)
        return
    if args.restore is not None:
        restore_cli(args.restore, args.map or [])
        return
    start_choices(args)
    args.model, args.model_alias = resolve_model(args.model)

    repo = Path(args.repo).expanduser().resolve()
    if not repo.is_dir():
        sys.exit(T(f"Folder not found: {repo}", f"Folder tidak ditemukan: {repo}"))
    remember_project(repo)
    if args.queue:  # --queue FILE: every line runs as its own -p process, one after another
        if args.print is not None or args.gui:
            sys.exit(T("--queue can't be combined with -p or --gui.", "--queue tidak bisa digabung dengan -p atau --gui."))
        resolve_api_key()
        sys.exit(run_queue_file(args, repo))
    again = take_handoff() if args.gui else {}  # the GUI restarted itself after an update
    args.worktree_info = again.get("worktree")
    if args.worktree is not None:
        if not shutil.which("git"):
            sys.exit(T("--worktree needs git.", "--worktree butuh git."))
        repo, info = setup_worktree(repo, args.worktree)
        args.worktree_info = info
        console.print(T(f"[green]🌿 {'New w' if info['created'] else 'W'}orktree {rich_escape(info['name'])}[/] · branch "
                        f"[cyan]{rich_escape(info['branch'])}[/] [dim](from {rich_escape(info['base'])})[/]\n"
                        f"[dim]   📂 {rich_escape(str(repo))}[/]",
                        f"[green]🌿 Worktree {'baru ' if info['created'] else ''}{rich_escape(info['name'])}[/] · branch "
                        f"[cyan]{rich_escape(info['branch'])}[/] [dim](dari {rich_escape(info['base'])})[/]\n"
                        f"[dim]   📂 {rich_escape(str(repo))}[/]"))
        if info["created"]:  # setup commands come from a file in the repository: ask before the first run
            run_worktree_setup(repo, info.get("top", ""), None if args.print else ask_setup_terminal)

    key_note = resolve_api_key()
    if not os.environ.get("ANTHROPIC_API_KEY") and args.app and is_terminal(sys.stdin):
        # dibuka dari ikon: belum ada key -> langsung tanya di jendela ini (seperti --set-key), lalu lanjut
        subprocess.call([sys.executable, os.path.abspath(__file__), "--set-key"], env={**os.environ, "CCMINI_LANG": LANG})
        key_note = resolve_api_key()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print(T(
            "[red]ANTHROPIC_API_KEY is not set.[/] This script deliberately runs on an API key only "
            "so it never uses your subscription quota.",
            "[red]ANTHROPIC_API_KEY belum di-set.[/] Script ini sengaja hanya jalan pakai API key "
            "supaya tidak memakai kuota subscription."
        ))
        console.print(T("Save it once (the key isn't shown on screen):", "Simpan sekali (key tidak tampil di layar):"))
        console.print(f"  [bold]{rich_escape(key_hint())}[/]", soft_wrap=True)
        sys.exit(1)
    if key_note:
        Console(stderr=True).print(f"[dim]{rich_escape(key_note)}[/]")

    if not args.print and not args.gui:
        console.print(
            Panel.fit(
                f"[bold]⚛ claude-code-mini[/] [dim](Claude Code via API key)[/]\n"
                f"📂 {rich_escape(str(repo))}\n"
                f"🤖 {args.model} · mode: {args.mode}"
                + (f" · effort: {args.effort}" if args.effort else "")
                + (f" · budget: ${args.budget}" if args.budget else "")
                + T("\n[dim]? help · ! shell · @ file · # memory · Esc stops Claude[/]",
                    "\n[dim]? bantuan · ! shell · @ file · # memori · Esc menghentikan Claude[/]"),
                border_style="cyan",
            )
        )
    if args.mode == "bypassPermissions":
        console.print(T("[bold red]⚠ YOLO mode: Claude can run any command without asking.[/]",
                        "[bold red]⚠ Mode YOLO: Claude bisa menjalankan command apa pun tanpa bertanya.[/]"))
        if hasattr(os, "geteuid") and os.geteuid() == 0 and not os.environ.get("IS_SANDBOX"):
            console.print(T(
                "[yellow]Note: Claude Code refuses YOLO mode when run as root/sudo.[/]\n"
                "[dim]Run as a regular user, or if this really is a throwaway container/VM: "
                "IS_SANDBOX=1 claude-code-mini … --yolo[/]",
                "[yellow]Catatan: Claude Code menolak mode YOLO kalau dijalankan sebagai root/sudo.[/]\n"
                "[dim]Jalankan sebagai user biasa, atau kalau ini memang container/VM sekali pakai: "
                "IS_SANDBOX=1 claude-code-mini … --yolo[/]"
            ))

    args.update_note = ""  # for the GUI's bar
    if not args.print:
        note, cut = update_notice(), interrupted_update()
        if args.gui:
            args.update_note = cut
        elif cut:
            console.print(f"[yellow]⚠ {cut}[/] " + T("To try again:", "Untuk mencoba lagi:") + "  claude-code-mini --update")
        elif note:
            console.print(f"[yellow]⬆ {note}[/]")
        threading.Thread(target=check_for_update, daemon=True).start()  # hasilnya dipakai saat start berikutnya / GUI

    keep_awake()
    resume_id: str | None = None
    continue_last = args.cont
    if args.resume is not None:
        rid = args.resume
        if rid and args.repo == "." and Path(rid).expanduser().is_dir():  # `-r ~/proyek`: itu folder, bukan ID
            repo, rid = Path(rid).expanduser().resolve(), ""
        if rid and list_sessions is not None and find_session(repo, rid) is None:
            sys.exit(T(f"✗ Conversation {rid} isn't in this folder ({repo}).\n"
                       f"  Pick from the list with: {self_command()} {quote_arg(str(repo))} --resume",
                       f"✗ Percakapan {rid} tidak ada di folder ini ({repo}).\n"
                       f"  Pilih dari daftarnya dengan: {self_command()} {quote_arg(str(repo))} --resume"))
        resume_id = rid or pick_session(repo)
        if not resume_id:
            sys.exit(0)

    ui: UI | None = None
    try:
        if args.gui:
            ui = run_gui(repo, args, resume_id, continue_last, again)
        else:
            ui = UI(repo, args)
            ui_ref.append(ui)
            if resume_id:
                show_history(resume_id, repo)
            while True:
                action = asyncio.run(session(ui, resume_id, continue_last))
                continue_last = False
                done, resume_id = after_session(ui, action, repo)
                if done:
                    break
    except WrongAuthSource as e:
        console.print(T(
            f"\n[bold red]✗ Stopped: Claude is using auth '{e}', not ANTHROPIC_API_KEY.[/]\n"
            "To avoid eating into your subscription quota / being billed wrongly, check your environment variables.",
            f"\n[bold red]✗ Dihentikan: Claude memakai auth '{e}', bukan ANTHROPIC_API_KEY.[/]\n"
            "Biar tidak memotong kuota subscription / salah tagihan, cek lagi environment variable-nya."
        ))
        sys.exit(1)
    except CLINotFoundError:
        console.print(T("[red]Claude Code binary not found.[/] Try reinstalling: ",
                        "[red]Binary Claude Code tidak ditemukan.[/] Coba pasang ulang: ")
                      + f"{self_command()} --setup")
        sys.exit(1)
    except StartFailed as e:
        console.print(T(
            f"[red]✗ The Claude Code engine failed to start:[/] {rich_escape(clip(str(e), 300))}\n"
            "[dim]Check: internet/proxy connection to api.anthropic.com, a valid ANTHROPIC_API_KEY, "
            f"then update with: {self_command()} --setup\n"
            "Error details from the Claude engine (if any) are shown above this message.[/]",
            f"[red]✗ Mesin Claude Code gagal start:[/] {rich_escape(clip(str(e), 300))}\n"
            "[dim]Cek: koneksi internet/proxy ke api.anthropic.com, ANTHROPIC_API_KEY valid, "
            f"lalu update dengan: {self_command()} --setup\n"
            "Detail error dari mesin Claude (kalau ada) tampil di atas pesan ini.[/]"
        ))
        sys.exit(1)
    except ClaudeSDKError as e:
        console.print(T(f"[red]SDK error: {rich_escape(str(e))}[/]", f"[red]Error SDK: {rich_escape(str(e))}[/]"))
        sys.exit(1)
    except KeyboardInterrupt:
        if args.print:  # dihentikan sebelum giliran selesai (mis. saat menyambung): bukan sukses
            sys.exit(130)

    if ui is None:
        return
    LOG.info("selesai · biaya $%.4f%s", ui.cost_total, f" · kode keluar {ui.exit_code}" if ui.exit_code else "")
    report = os.environ.get("CCMINI_SESSION_FILE")  # /paralel: proses induk perlu tahu session id run ini
    if report and ui.session_id:
        with contextlib.suppress(OSError):
            Path(report).write_text(ui.session_id, encoding="utf-8")
    gui = " --gui" if args.gui else ""
    if ui.session_id and not args.print:
        console.print(T(f"[dim]Total cost: ${ui.cost_total:.4f} · Continue later with:[/]",
                        f"[dim]Total biaya: ${ui.cost_total:.4f} · Lanjutkan nanti dengan:[/]")
                      + (T("  [dim](the active goal is restored too)[/]", "  [dim](goal aktif ikut dipulihkan)[/]")
                         if ui.goal else ""))
        console.print(f"  {self_command()} {quote_arg(str(repo))}{gui} --resume {ui.session_id}", soft_wrap=True)
    elif not args.print:
        console.print(T("[dim]Bye 👋[/]", "[dim]Sampai jumpa 👋[/]"))
    wt = args.worktree_info
    if wt and not args.print:
        console.print(T(f"[dim]🌿 The work is on branch {rich_escape(wt['branch'])} (worktree {rich_escape(wt['name'])}) · "
                        f"continue: {self_command()} {quote_arg(wt['top'])} --worktree {wt['name']} · merge: /pr "
                        f"or git merge {rich_escape(wt['branch'])}[/]",
                        f"[dim]🌿 Pekerjaan ada di branch {rich_escape(wt['branch'])} (worktree {rich_escape(wt['name'])}) · "
                        f"lanjutkan: {self_command()} {quote_arg(wt['top'])} --worktree {wt['name']} · gabungkan: /pr "
                        f"atau git merge {rich_escape(wt['branch'])}[/]"), soft_wrap=True)
    if ui.exit_code:
        sys.exit(ui.exit_code)


if __name__ == "__main__":
    main()
