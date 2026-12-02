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
        return "claude-code-mini berhenti sebelum Claude mulai bekerja (mis. API key belum di-set); lihat stderr"
    if code == 3:
        return "goal belum selesai, ditolak, atau dibatalkan"
    if code == 130:
        return "dihentikan dengan Ctrl+C"
    if getattr(ui, "perm_unanswerable", False):
        return "ada izin yang tidak bisa ditanyakan tanpa terminal; siapkan aturan izin atau pakai --yolo di sandbox"
    if getattr(ui, "bg_timed_out", False):
        return "tugas background belum selesai saat batas waktu (CCMINI_BG_TIMEOUT) habis"
    res = getattr(ui, "last_result", None)
    if res is not None and getattr(res, "subtype", "success") != "success":
        return f"giliran berhenti: {res.subtype}"
    return "giliran gagal; lihat stderr"


def main() -> None:
    started = time.monotonic()
    if "--setup" in sys.argv[1:]:  # biasanya sudah ditangani bootstrap(); ini cadangan kalau main() dipanggil langsung
        setup()
        return
    p = argparse.ArgumentParser(prog="claude-code-mini",
                                description="claude-code-mini: Claude Code versi mini via API key (Claude Agent SDK)")
    p.add_argument("repo", nargs="?", default=".", help="folder repo yang dikerjakan (default: folder sekarang)")
    p.add_argument("--model", default=DEFAULT_MODEL,
                   help=f"model Claude atau alias {'/'.join(MODEL_ALIASES)} (default: {DEFAULT_MODEL})")
    p.add_argument("--mode", default="acceptEdits", choices=MODES, help="mode izin awal (default: acceptEdits)")
    p.add_argument("--effort", choices=EFFORTS, help="seberapa keras Claude berpikir (default: bawaan model)")
    p.add_argument("--budget", type=float, help="batas biaya maksimal dalam USD, mis. 5")
    p.add_argument("--on-limit", choices=sorted(LIMIT_ALIASES), metavar="{otomatis,manual,tanya}",
                   help="kalau kena limit API: lanjut otomatis saat reset, manual, atau tanya dulu (bawaan: pilihan "
                        "terakhir dari /limit, atau tanya)")
    p.add_argument("--lang", choices=sorted(LANG_ALIASES), metavar="{en,id}",
                   help="interface language for this run: en (English, default) or id (Indonesian); "
                        "/language remembers a choice")
    p.add_argument("--yolo", action="store_true", help="semua tool jalan tanpa tanya izin - hati-hati!")
    p.add_argument("-c", "--continue", dest="cont", action="store_true", help="lanjutkan percakapan terakhir")
    p.add_argument("-r", "--resume", nargs="?", const="", metavar="SESSION_ID",
                   help="lanjutkan percakapan lama (tanpa ID = pilih dari daftar)")
    p.add_argument("-p", "--print", metavar="PROMPT",
                   help="jalankan satu prompt lalu keluar (exit code: 0 sukses, 1 error, 3 goal belum selesai)")
    p.add_argument("--output-format", choices=["text", "json"], default="text",
                   help="mode -p: text (bawaan) atau json (satu objek JSON di stdout: jawaban, biaya, session id, exit "
                        "code; tampilan lain ke stderr)")
    p.add_argument("--buffer-mb", type=int, default=DEFAULT_BUFFER_MB,
                   help=f"batas ukuran output tool dalam MB (default: {DEFAULT_BUFFER_MB})")
    p.add_argument("--setup", action="store_true",
                   help="pasang/update library & perintah `claude-code-mini`")
    p.add_argument("--update", action="store_true",
                   help="update ke versi terbaru dari GitHub (script + library)")
    p.add_argument("--set-key", action="store_true",
                   help="simpan / ganti API key (rotate); key dicek dulu ke Anthropic dan tidak tampil di layar")
    p.add_argument("--doctor", action="store_true",
                   help="periksa instalasi: versi, library, perintah, PATH, API key, koneksi")
    p.add_argument("--bundle", action="store_true",
                   help="dengan --doctor: simpan hasilnya + log ke file zip untuk laporan bug (API key disensor)")
    p.add_argument("--user-settings", action="store_true",
                   help="muat juga setelan user dari ~/.claude (skill, agent, perintah, hook, MCP, CLAUDE.md user); "
                        "bawaan: hanya setelan proyek. Sama dengan CCMINI_USER_SETTINGS=1")
    p.add_argument("--version", action="store_true", help="tampilkan versi claude-code-mini, SDK, dan Claude Code")
    p.add_argument("--gui", action="store_true",
                   help="buka tampilan GUI di browser (server lokal di 127.0.0.1, tanpa library tambahan)")
    p.add_argument("--port", type=int, default=GUI_PORT,
                   help=f"port GUI (default: {GUI_PORT}; kalau terpakai, dipilih port lain)")
    p.add_argument("--no-browser", action="store_true",
                   help="GUI: jangan buka browser otomatis (mis. di server; buka URL-nya lewat SSH tunnel)")
    p.add_argument("--host", metavar="ALAMAT",
                   help="GUI: buka akses dari HP / komputer lain: tailscale (disarankan, terenkripsi), IP tertentu, atau "
                        "0.0.0.0 (semua jaringan). Bawaan: hanya komputer ini (127.0.0.1)")
    p.add_argument("--allow-host", action="append", metavar="NAMA",
                   help="GUI dengan --host: nama host tambahan yang diterima, mis. nama MagicDNS Tailscale")
    p.add_argument("-w", "--worktree", nargs="?", const="", metavar="NAMA",
                   help="kerjakan di git worktree terpisah (branch ccm/NAMA, folder kerja utama tidak tersentuh); "
                        "nama yang sudah ada = lanjutkan worktree itu")
    args = p.parse_args()
    setup_logging()
    with contextlib.suppress(Exception):
        flags = sorted(a.split("=")[0] for a in sys.argv[1:] if a.startswith("-"))  # nama opsi saja, tanpa isi prompt
        LOG.info("start %s · Python %s · %s · opsi: %s", blob_sha(Path(__file__).read_bytes())[:7],
                 sys.version.split()[0], sys.platform, " ".join(flags) or "-")
    if args.update:  # biasanya sudah ditangani bootstrap()
        update_self()
    if args.output_format == "json" and args.print is None:
        p.error("--output-format json hanya untuk -p")
    args.stdin_text = ""
    if args.print is not None:
        piped = read_piped_stdin()
        if args.print.strip() in ("", "-"):  # `… | claude-code-mini -p -`: seluruh prompt dari pipe
            args.print, piped = piped.strip(), ""
        args.stdin_text = piped if piped.strip() else ""
    if args.print is not None and not args.print.strip():
        p.error("-p butuh isi prompt, mis. -p \"jalankan test\" (atau -p - untuk membaca prompt dari pipe)")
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
        if json_out is not None:
            ui = ui_ref[0] if ui_ref else None
            if ui is not None and not code:
                code = ui.exit_code or 0
            if error is None and code:
                error = json_error_reason(ui, code)
            print_json_result(json_out, ui, code, error, started)


def _run(args: argparse.Namespace, p: argparse.ArgumentParser, ui_ref: list[Any]) -> None:
    if args.gui and args.print:
        p.error("--gui tidak bisa digabung dengan -p")
    if (args.host or args.allow_host) and not args.gui:
        p.error("--host dan --allow-host hanya untuk --gui")
    if args.yolo:
        args.mode = "bypassPermissions"
    args.model_alias = args.model.lower() if args.model.lower() in MODEL_ALIASES else None
    args.model = MODEL_ALIASES.get(args.model.lower(), args.model)

    repo = Path(args.repo).expanduser().resolve()
    if not repo.is_dir():
        sys.exit(f"Folder tidak ditemukan: {repo}")
    args.worktree_info = None
    if args.worktree is not None:
        if not shutil.which("git"):
            sys.exit("--worktree butuh git.")
        repo, info = setup_worktree(repo, args.worktree)
        args.worktree_info = info
        console.print(f"[green]🌿 Worktree {'baru ' if info['created'] else ''}{rich_escape(info['name'])}[/] · branch "
                      f"[cyan]{rich_escape(info['branch'])}[/] [dim](dari {rich_escape(info['base'])})[/]\n"
                      f"[dim]   📂 {rich_escape(str(repo))}[/]")
        if info["created"]:
            run_worktree_setup(repo)

    key_note = resolve_api_key()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print(
            "[red]ANTHROPIC_API_KEY belum di-set.[/] Script ini sengaja hanya jalan pakai API key "
            "supaya tidak memakai kuota subscription."
        )
        console.print("Simpan sekali (key tidak tampil di layar):")
        console.print(f"  [bold]{rich_escape(key_hint())}[/]", soft_wrap=True)
        sys.exit(1)
    if key_note:
        Console(stderr=True).print(f"[dim]{rich_escape(key_note)}[/]")

    if not args.print and not args.gui:
        console.print(
            Panel.fit(
                f"[bold]⚛ claude-code-mini[/] [dim](Claude Code via API key)[/]\n"
                f"📂 {repo}\n"
                f"🤖 {args.model} · mode: {args.mode}"
                + (f" · effort: {args.effort}" if args.effort else "")
                + (f" · budget: ${args.budget}" if args.budget else "")
                + "\n[dim]? bantuan · ! shell · @ file · # memori · Esc menghentikan Claude[/]",
                border_style="cyan",
            )
        )
    if args.mode == "bypassPermissions":
        console.print("[bold red]⚠ Mode YOLO: Claude bisa menjalankan command apa pun tanpa bertanya.[/]")
        if hasattr(os, "geteuid") and os.geteuid() == 0 and not os.environ.get("IS_SANDBOX"):
            console.print(
                "[yellow]Catatan: Claude Code menolak mode YOLO kalau dijalankan sebagai root/sudo.[/]\n"
                "[dim]Jalankan sebagai user biasa, atau kalau ini memang container/VM sekali pakai: "
                "IS_SANDBOX=1 claude-code-mini … --yolo[/]"
            )

    if not args.print:
        note = update_notice()
        if note and not args.gui:
            console.print(f"[yellow]⬆ {note}[/]")
        threading.Thread(target=check_for_update, daemon=True).start()  # hasilnya dipakai saat start berikutnya / GUI

    keep_awake()
    resume_id: str | None = None
    continue_last = args.cont
    if args.resume is not None:
        rid = args.resume
        if rid and args.repo == "." and Path(rid).expanduser().is_dir():  # `-r ~/proyek`: itu folder, bukan ID
            repo, rid = Path(rid).expanduser().resolve(), ""
        if rid and list_sessions is not None and rid not in {s.session_id for s in session_infos(repo, 500)}:
            sys.exit(f"✗ Percakapan {rid} tidak ada di folder ini ({repo}).\n"
                     f"  Pilih dari daftarnya dengan: {self_command()} {quote_arg(str(repo))} --resume")
        resume_id = rid or pick_session(repo)
        if not resume_id:
            sys.exit(0)

    ui: UI | None = None
    try:
        if args.gui:
            ui = run_gui(repo, args, resume_id, continue_last)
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
        console.print(
            f"\n[bold red]✗ Dihentikan: Claude memakai auth '{e}', bukan ANTHROPIC_API_KEY.[/]\n"
            "Biar tidak memotong kuota subscription / salah tagihan, cek lagi environment variable-nya."
        )
        sys.exit(1)
    except CLINotFoundError:
        console.print("[red]Binary Claude Code tidak ditemukan.[/] Coba pasang ulang: "
                      f"{self_command()} --setup")
        sys.exit(1)
    except StartFailed as e:
        console.print(
            f"[red]✗ Mesin Claude Code gagal start:[/] {clip(str(e), 300)}\n"
            "[dim]Cek: koneksi internet/proxy ke api.anthropic.com, ANTHROPIC_API_KEY valid, "
            f"lalu update dengan: {self_command()} --setup\n"
            "Detail error dari mesin Claude (kalau ada) tampil di atas pesan ini.[/]"
        )
        sys.exit(1)
    except ClaudeSDKError as e:
        console.print(f"[red]Error SDK: {e}[/]")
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
        console.print(f"[dim]Total biaya: ${ui.cost_total:.4f} · Lanjutkan nanti dengan:[/]"
                      + ("  [dim](goal aktif ikut dipulihkan)[/]" if ui.goal else ""))
        console.print(f"  {self_command()} {quote_arg(str(repo))}{gui} --resume {ui.session_id}", soft_wrap=True)
    elif not args.print:
        console.print("[dim]Sampai jumpa 👋[/]")
    wt = args.worktree_info
    if wt and not args.print:
        console.print(f"[dim]🌿 Pekerjaan ada di branch {rich_escape(wt['branch'])} (worktree {rich_escape(wt['name'])}) · "
                      f"lanjutkan: {self_command()} {quote_arg(wt['top'])} --worktree {wt['name']} · gabungkan: /pr "
                      f"atau git merge {rich_escape(wt['branch'])}[/]", soft_wrap=True)
    if ui.exit_code:
        sys.exit(ui.exit_code)


if __name__ == "__main__":
    main()
