def open_with_system(path: Path) -> bool:
    """Buka file dengan aplikasi bawaan sistem (dipakai GUI: tidak ada terminal untuk editor teks)."""
    try:
        if WINDOWS:
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-t", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            return False
    except OSError:
        return False
    return True


def memory_target(ui: UI, files: list[dict[str, Any]], which: str) -> Path | None:
    w = which.strip().lower()
    if not w:
        return ui.repo / "CLAUDE.md"
    if w.isdigit():
        n = int(w)
        return files[n - 1]["path"] if 1 <= n <= len(files) else None
    return {"proyek": ui.repo / "CLAUDE.md", "project": ui.repo / "CLAUDE.md",
            "lokal": ui.repo / "CLAUDE.local.md", "local": ui.repo / "CLAUDE.local.md",
            "user": USER_CLAUDE_DIR / "CLAUDE.md"}.get(w)


async def memory_edit(ui: UI, files: list[dict[str, Any]], which: str) -> None:
    path = memory_target(ui, files, which)
    if path is None:
        console.print(f"[yellow]Pilih nomor 1–{len(files)}, atau proyek · lokal · user[/] [dim](/memory untuk daftarnya)[/]")
        return
    created = not path.exists()
    try:
        before = path.read_bytes() if not created else b""
        if created:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# {path.name}\n\n", encoding="utf-8")
            before = path.read_bytes()
    except OSError as e:
        console.print(f"[red]✗ {rich_escape(str(path))}: {rich_escape(str(e))}[/]")
        return
    shown = rich_escape(ui.rel(str(path)) if path.is_relative_to(ui.repo) else tilde(path))
    if getattr(ui, "gui", False):
        opened = open_with_system(path)
        console.print((f"[green]✓ {shown} dibuka di editor teks komputer ini.[/]" if opened else
                       f"File memori: [bold]{shown}[/]") +
                      " [dim]Simpan, lalu kirim pesan: Claude diberi tahu kalau isinya berubah.[/]")
        ui.memory_watch = (path, before)  # type: ignore[attr-defined]
        return
    cmd = editor_command(path)
    if cmd is None:
        console.print(f"[yellow]Tidak ada editor teks.[/] Set EDITOR (mis. export EDITOR=nano), atau buka sendiri: {shown}")
        return
    argv, waits = cmd
    try:
        if waits:
            await asyncio.to_thread(subprocess.call, argv)
        else:
            subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        console.print(f"[red]✗ Editor {rich_escape(argv[0])} tidak bisa dibuka: {rich_escape(str(e))}[/] "
                      "[dim](set EDITOR ke editor lain)[/]")
        return
    if not waits:
        console.print(f"[green]✓ {shown} dibuka di editor.[/] [dim]Simpan, lalu kirim pesan: Claude diberi tahu kalau "
                      "isinya berubah.[/]")
        ui.memory_watch = (path, before)  # type: ignore[attr-defined]
        return
    memory_changed(ui, path, before, created)


def memory_changed(ui: UI, path: Path, before: bytes, created: bool = False) -> bool:
    """Setelah diedit: kalau isinya berubah, Claude diberi tahu di pesan berikutnya. File baru yang tidak diisi dihapus."""
    try:
        after = path.read_bytes()
    except OSError:
        return False
    shown = ui.rel(str(path)) if path.is_relative_to(ui.repo) else tilde(path)
    if after == before:
        if created:
            with contextlib.suppress(OSError):
                path.unlink()
        console.print(f"[dim]{rich_escape(shown)} tidak berubah.[/]")
        return False
    console.print(f"[green]✓ {rich_escape(shown)} disimpan.[/] [dim]Claude membaca isi barunya di pesan berikutnya.[/]")
    ui.pending_context.append(f"(User mengubah file memori {path}. Baca ulang file itu dan ikuti isinya mulai sekarang.)")
    return True


def check_memory_watch(ui: Any) -> None:
    """GUI / editor yang tidak ditunggu: cek sekali sebelum pesan berikutnya dikirim."""
    watch = getattr(ui, "memory_watch", None)
    if watch:
        ui.memory_watch = None
        with contextlib.suppress(Exception):
            memory_changed(ui, *watch)


@command("/language")
async def cmd_language(client: Any, ui: UI, arg: str) -> Any:
    """/language [en|id]: interface language for the terminal and the GUI, remembered for next time."""
    code = lang_code(arg) if arg else None
    if not arg:
        console.print(T(f"Language: [bold]{LANGS[LANG]}[/]. Switch with /language en or /language id",
                        f"Bahasa: [bold]{LANGS[LANG]}[/]. Ganti dengan /language en atau /language id"))
        return None
    if code is None:
        console.print(T(f"[yellow]Unknown language: {rich_escape(arg)}.[/] Choose en (English) or id (Indonesian).",
                        f"[yellow]Bahasa tidak dikenal: {rich_escape(arg)}.[/] Pilih en (Inggris) atau id (Indonesia)."))
        return None
    set_lang(code)
    ui.language_changed()
    console.print(T(f"[green]✓ Language: {LANGS[code]}[/] [dim](remembered for next time)[/]",
                    f"[green]✓ Bahasa: {LANGS[code]}[/] [dim](diingat untuk berikutnya)[/]"))
    return None


@command("/memory")
async def cmd_memory(client: Any, ui: UI, arg: str) -> Any:
    word, _, rest = arg.partition(" ")
    w = word.lower()
    user = user_settings_enabled(ui.args)
    files = memory_files(ui.repo, user)
    if w in ("add", "tambah"):
        if rest.strip():
            ui.add_memory(rest.strip())
        else:
            console.print("[yellow]Tulis catatannya, mis. /memory add pakai pytest, bukan unittest[/]")
        return None
    if w in ("edit", "ubah", "buka"):
        await memory_edit(ui, files, rest)
        return None
    if w:
        console.print("[yellow]Pilihan /memory:[/] (kosong) daftar · edit [nomor|proyek|lokal|user] · add <catatan>")
        return None
    if files:
        console.print("[bold]Memori yang dibaca Claude di folder ini:[/]")
        for i, f in enumerate(files, 1):
            p: Path = f["path"]
            try:
                n = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
            except OSError:
                n = 0
            shown = ui.rel(str(p)) if p.is_relative_to(ui.repo) else tilde(p)
            state = "" if f["loaded"] else " · [yellow]tidak dimuat[/] [dim](aktifkan dengan --user-settings)[/]"
            console.print(f"  [bold]{i:>2}.[/] {rich_escape(shown)}  [dim]{f['label']} · {n} baris[/]{state}")
    else:
        console.print("Belum ada file memori (CLAUDE.md) untuk folder ini.")
    if not any(f["path"] == ui.repo / "CLAUDE.md" for f in files):
        console.print("[dim]/memory edit membuat CLAUDE.md baru · # catatan menambah satu baris[/]")
    console.print("[dim]Buka di editor: /memory edit [nomor] · tambah catatan: /memory add <catatan> (atau # catatan)[/]")
    return None


@command("/statusline")
async def cmd_statusline(client: Any, ui: UI, arg: str) -> Any:
    word = arg.strip()
    if getattr(ui, "gui", False) and word:
        console.print("[dim]Catatan: status line hanya tampil di terminal (disimpan untuk sesi terminal berikutnya).[/]")
    if not word:
        cur = statusline_setting(ui.args)
        if cur:
            console.print(f"[bold]Status line:[/] {rich_escape(cur[0])} [dim](dari {cur[1]})[/]")
            sl = getattr(ui, "statusline", None)
            if sl is not None and sl.error:
                console.print(f"  [red]✗ {rich_escape(sl.error)}[/]")
            elif sl is not None and sl.text:
                console.print(Text.assemble("  tampil: ", Text.from_ansi(sl.text)))
        else:
            console.print("Belum ada status line.")
        console.print("[dim]Atur: /statusline <command> · matikan: /statusline off · command-nya menerima info sesi "
                      "sebagai JSON di stdin (model, cwd, cost.total_cost_usd, context_window.used_percentage, …) dan "
                      "baris pertama output-nya tampil di bawah prompt, mis.\n"
                      "  /statusline jq -r '\"\\(.model.display_name) · $\\(.cost.total_cost_usd)\"'[/]")
        return None
    if word.lower() in ("off", "hapus", "mati", "reset"):
        save_pref("statusline", None)
        cur = statusline_setting(ui.args)
        ui.statusline = StatusLine(cur[0], ui.repo) if cur else None
        console.print("[green]✓ Status line dimatikan[/]" + (f" [dim](sekarang memakai {cur[1]})[/]" if cur else ""))
        return None
    save_pref("statusline", word)
    ui.statusline = StatusLine(word, ui.repo)
    console.print(f"[green]✓ Status line diatur:[/] {rich_escape(word)} [dim](tersimpan; tampil di bawah prompt, "
                  "diperbarui tiap beberapa detik)[/]")
    return None


@command("/vim")
async def cmd_vim(client: Any, ui: UI, arg: str) -> Any:
    word = arg.strip().lower()
    if getattr(ui, "gui", False):
        console.print("[dim]Mode vim hanya untuk kolom ketik di terminal.[/]")
        return None
    if word in ("on", "nyala", "1"):
        on = True
    elif word in ("off", "mati", "0"):
        on = False
    elif not word:
        on = not vim_enabled()
    else:
        console.print("[yellow]Pilihan /vim:[/] on · off (tanpa argumen = ganti)")
        return None
    save_pref("vim", on)
    ui.prompt.set_vim(on)
    console.print("[green]✓ Mode vim nyala[/] [dim](Esc = mode NORMAL, i = INSERT; Esc di mode NORMAL atau Ctrl+C "
                  "menghentikan Claude; tersimpan untuk sesi berikutnya)[/]" if on else
                  "[green]✓ Mode vim mati[/] [dim](kembali ke tombol biasa)[/]")
    return None


