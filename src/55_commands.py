async def show_mcp(client: Any) -> None:
    """/mcp: server MCP yang dimuat mesin Claude Code (dari .mcp.json proyek) dan statusnya."""
    try:
        status = await asyncio.wait_for(client.get_mcp_status(), 10)
    except Exception as e:
        console.print(T(f"[red]✗ Couldn't read MCP status: {rich_escape(str(e) or type(e).__name__)}[/]",
                        f"[red]✗ Gagal membaca status MCP: {rich_escape(str(e) or type(e).__name__)}[/]"))
        return
    servers = [x for x in (status or {}).get("mcpServers") or [] if isinstance(x, dict)]
    if not servers:
        console.print(T("No MCP servers in this project yet.\n[dim]Add them in a .mcp.json file in the project folder "
                        "(Claude Code format), then restart CodeBoy.[/]",
                        "Belum ada server MCP di proyek ini.\n[dim]Tambahkan lewat file .mcp.json di folder proyek "
                        "(format Claude Code), lalu mulai ulang CodeBoy.[/]"))
        return
    marks = {"connected": "[green]●[/]", "failed": "[red]✗[/]", "needs-auth": "[yellow]![/]", "pending": "[yellow]…[/]",
             "disabled": "[dim]○[/]"}
    console.print(T("[bold]MCP servers:[/]", "[bold]Server MCP:[/]"))
    for sv in servers:
        st = str(sv.get("status") or "?")
        tools = sv.get("tools") or []
        line = f"  {marks.get(st, '[dim]?[/]')} [bold]{rich_escape(str(sv.get('name') or '?'))}[/] [dim]· {st}"
        if tools:
            line += f" · {len(tools)} tool"
        if sv.get("scope"):
            line += f" · {rich_escape(str(sv['scope']))}"
        console.print(line + "[/]")
        if sv.get("error"):
            console.print(f"      [red]{rich_escape(clip(oneline(str(sv['error'])), 300))}[/]")


async def apply_flags(client: Any, ui: UI, **changes: Any) -> None:
    """Pengaturan sesi lewat control request "apply_flag_settings" (belum ada method-nya di SDK Python): hanya untuk
    sesi ini, tidak ada yang ditulis ke file. Yang dikirim selalu gabungan semua pengaturan sesi sejauh ini."""
    query = getattr(client, "_query", None)
    if query is None or not hasattr(query, "_send_control_request"):
        raise RuntimeError(T("this SDK doesn't support changing settings mid-session",
                             "SDK ini belum mendukung pengaturan di tengah sesi"))
    merged = {**ui.flag_settings, **changes}
    await asyncio.wait_for(query._send_control_request({"subtype": "apply_flag_settings", "settings": merged}), 10)
    ui.flag_settings = merged


async def set_effort(client: Any, ui: UI, level: str) -> bool:
    """Ganti effort di tengah sesi (berlaku mulai permintaan berikutnya). level "" = bawaan model."""
    try:
        if client is not None:  # GUI, conversation asleep or stopped: the next process starts with it
            await apply_flags(client, ui, effortLevel=level or None)
    except Exception as e:
        console.print(T(f"[red]✗ Couldn't change effort: {rich_escape(str(e) or type(e).__name__)}[/]",
                        f"[red]✗ Gagal mengganti effort: {rich_escape(str(e) or type(e).__name__)}[/]"))
        return False
    ui.args.effort = level or None
    remember_choice(ui, "effort", level)
    console.print(T(f"[green]✓ Effort set to {level or 'model default'}[/] [dim](from the next request)[/]",
                    f"[green]✓ Effort diganti ke {level or 'bawaan model'}[/] [dim](mulai permintaan berikutnya)[/]"))
    return True


@localized
def _settings_files_texts() -> None:
    global SETTINGS_FILES
    SETTINGS_FILES = ((".claude/settings.local.json", T("this computer only", "hanya di komputer ini")),
                      (".claude/settings.json", T("checked into git, shared with everyone on this project",
                                                  "ikut di git, dipakai semua orang di proyek ini")))


def permission_rules(repo: Path) -> list[dict[str, str]]:
    """Aturan izin tersimpan di proyek ini, berurutan: [{rule, kind (allow/deny/ask), file, note}]."""
    out = []
    for rel, note in SETTINGS_FILES:
        try:
            perms = json.loads((repo / rel).read_text(encoding="utf-8-sig")).get("permissions") or {}
        except (OSError, ValueError, AttributeError):
            continue
        for kind in ("allow", "ask", "deny"):
            rules = perms.get(kind) if isinstance(perms, dict) else None
            for r in rules if isinstance(rules, list) else []:
                if isinstance(r, str):
                    out.append({"rule": r, "kind": kind, "file": rel, "note": note})
    return out


SETTINGS_RELOAD_WAIT = 2.5  # detik: mesin Claude Code membaca ulang file settings sekitar 1,5 detik setelah berubah


def remove_permission_rule(repo: Path, item: dict[str, str]) -> None:
    """Hapus satu aturan dari file settings-nya (isi lain file itu tidak berubah). Mesin Claude Code membaca ulang
    file ini sendiri, sekitar 1,5 detik kemudian."""
    path = repo / item["file"]
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    rules = data["permissions"][item["kind"]]
    rules.remove(item["rule"])
    tmp = path.with_name(f".{path.name}.claude-code-mini.new")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


async def show_permissions(ui: UI, arg: str) -> None:
    """/permissions: aturan izin tersimpan, bernomor; /permissions hapus N mencabut aturan nomor N."""
    items = permission_rules(ui.repo)
    word, _, rest = arg.partition(" ")
    if word.lower() in ("hapus", "remove", "rm", "delete", "cabut"):
        if not rest.strip().isdigit() or not 1 <= int(rest) <= len(items):
            console.print(T(f"[yellow]Give the number, e.g. /permissions remove 1[/] [dim]({many(len(items), 'rule')})[/]",
                            f"[yellow]Tulis nomornya, mis. /permissions hapus 1[/] [dim](ada {len(items)} aturan)[/]"))
            return
        item = items[int(rest) - 1]
        try:
            remove_permission_rule(ui.repo, item)
        except (OSError, ValueError, KeyError) as e:
            console.print(T(f"[red]✗ Couldn't update {rich_escape(item['file'])}: {rich_escape(str(e))}[/]",
                            f"[red]✗ Gagal mengubah {rich_escape(item['file'])}: {rich_escape(str(e))}[/]"))
            return
        if ui.client is not None:  # tunggu mesin membaca ulang file, supaya pesan berikutnya sudah memakai aturan baru
            console.print(T("[dim]  waiting for Claude Code to reload the permission rules…[/]",
                            "[dim]  menunggu Claude Code memuat ulang aturan izin…[/]"))
            await asyncio.sleep(SETTINGS_RELOAD_WAIT)
        console.print(T(f"[green]✓ Rule removed:[/] {rich_escape(item['rule'])} [dim]({item['kind']}, from "
                        f"{rich_escape(item['file'])}; Claude will ask again from now on)[/]",
                        f"[green]✓ Aturan dicabut:[/] {rich_escape(item['rule'])} [dim]({item['kind']}, dari "
                        f"{rich_escape(item['file'])}; Claude akan ditanya lagi mulai sekarang)[/]"))
        return
    labels = {"allow": T("allowed without asking", "boleh tanpa tanya"), "ask": T("always ask", "selalu tanya"),
              "deny": T("denied", "dilarang")}
    if items:
        console.print(T("[bold]Permission rules saved in this project:[/]", "[bold]Aturan izin tersimpan di proyek ini:[/]"))
        for i, it in enumerate(items, 1):
            console.print(f"  [bold]{i:>2}.[/] {rich_escape(it['rule'])}  [dim]{labels[it['kind']]} · {it['file']} "
                          f"({it['note']})[/]")
        console.print(T("[dim]Remove a rule: /permissions remove <number>[/]",
                        "[dim]Cabut satu aturan: /permissions hapus <nomor>[/]"))
    else:
        console.print(T("No permission rules saved in this project yet.\n[dim]Rules are created when you choose "
                        "\"Yes, and don't ask again\" at a permission prompt.[/]",
                        "Belum ada aturan izin tersimpan di proyek ini.\n[dim]Aturan dibuat saat kamu memilih "
                        "\"Ya, dan jangan tanya lagi\" di pertanyaan izin.[/]"))
    if ui.session_allow:
        console.print(T(f"[bold]Allowed for this session:[/] {rich_escape(', '.join(sorted(ui.session_allow)))} "
                        "[dim](cleared when CodeBoy closes · /allow reset to revoke now)[/]",
                        f"[bold]Izin sesi ini:[/] {rich_escape(', '.join(sorted(ui.session_allow)))} "
                        "[dim](hilang saat CodeBoy ditutup · /allow reset untuk mencabutnya sekarang)[/]"))


async def add_dir(client: Any, ui: UI, arg: str) -> None:
    """/add-dir <folder>: Claude boleh membaca dan mengedit di folder itu juga, sampai sesi ditutup."""
    if not arg:
        if ui.extra_dirs:
            console.print(T("[bold]Extra folders this session:[/]\n  ", "[bold]Folder tambahan sesi ini:[/]\n  ")
                          + "\n  ".join(rich_escape(d) for d in ui.extra_dirs))
        else:
            console.print(T("No extra folders yet. [dim]Example: /add-dir ../shared-lib[/]",
                            "Belum ada folder tambahan. [dim]Contoh: /add-dir ../lib-bersama[/]"))
        return
    path = ui.abs_path(arg.strip().strip('"').strip("'"))
    try:
        path = path.resolve()
    except OSError:
        pass
    if not path.is_dir():
        console.print(T(f"[yellow]Folder not found: {rich_escape(str(path))}[/]",
                        f"[yellow]Folder tidak ditemukan: {rich_escape(str(path))}[/]"))
        return
    if str(path) in ui.extra_dirs or path == ui.repo.resolve():
        console.print(T(f"[dim]Claude can already use {rich_escape(str(path))}.[/]",
                        f"[dim]{rich_escape(str(path))} sudah bisa dipakai Claude.[/]"))
        return
    dirs = ui.extra_dirs + [str(path)]
    try:
        await apply_flags(client, ui, permissions={"additionalDirectories": [str(UPLOAD_DIR), *dirs]})
    except Exception as e:
        console.print(T(f"[red]✗ Couldn't add the folder: {rich_escape(str(e) or type(e).__name__)}[/]",
                        f"[red]✗ Folder tidak bisa ditambahkan: {rich_escape(str(e) or type(e).__name__)}[/]"))
        return
    ui.extra_dirs = dirs
    console.print(T(f"[green]✓ Claude can now work in {rich_escape(str(path))} too[/] [dim](until "
                    "CodeBoy closes; in acceptEdits mode, edits there apply right away)[/]",
                    f"[green]✓ Claude sekarang boleh bekerja di {rich_escape(str(path))} juga[/] [dim](sampai "
                    "CodeBoy ditutup; di mode acceptEdits, edit di sana langsung diterapkan)[/]"))


async def rename_current(ui: UI, arg: str) -> None:
    """/rename <judul>: ganti nama percakapan ini (nama yang tampil di /resume dan sidebar GUI)."""
    title = oneline(arg)[:100]
    sid = ui.session_id
    if not sid:
        console.print(T("[yellow]No conversation to name yet: send the first message first.[/]",
                        "[yellow]Belum ada percakapan untuk diberi nama: kirim pesan pertama dulu.[/]"))
        return
    if not title:
        info = find_session(ui.repo, sid)
        now = session_title(info) if info else ""
        console.print(T(f"This conversation's name: [bold]{rich_escape(now or '(none yet)')}[/]\n[dim]Change it with: "
                        "/rename <new title>[/]",
                        f"Nama percakapan ini: [bold]{rich_escape(now or '(belum ada)')}[/]\n[dim]Ganti dengan: "
                        "/rename <judul baru>[/]"))
        return
    if rename_session is None:
        console.print(T("[red]This SDK doesn't support renaming yet. Update with: codeboy --update[/]",
                        "[red]SDK ini belum mendukung ganti nama. Update dengan: codeboy --update[/]"))
        return
    try:
        await asyncio.to_thread(rename_session, sid, title, str(ui.repo))
    except Exception as e:
        console.print(T(f"[red]✗ Couldn't rename: {rich_escape(str(e))}[/]",
                        f"[red]✗ Gagal mengganti nama: {rich_escape(str(e))}[/]"))
        return
    console.print(T(f"[green]✓ This conversation is now named:[/] {rich_escape(title)}",
                    f"[green]✓ Percakapan ini sekarang bernama:[/] {rich_escape(title)}"))


# ---------------------------------------------------------------- registry slash command
# Tiap perintah lokal punya satu handler async (client, ui, arg) -> hasil untuk loop sesi: None (selesai), "exit",
# "clear", "forward" (kirim ke Claude), "prompt" (kirim sebagai pesan biasa), atau ("resume", id). Keterangannya
# (untuk /help dan Tab) ada di LOCAL_COMMANDS, aliasnya di COMMAND_ALIASES (10_core.py); tes unit memastikan
# ketiganya sinkron.
COMMANDS: dict[str, Any] = {}


def command(name: str) -> Any:
    def register(fn: Any) -> Any:
        COMMANDS[name] = fn
        return fn
    return register


async def handle_command(cmd: str, client: ClaudeSDKClient, ui: UI) -> Any:
    """Return None (selesai), "exit", "clear", "forward" (kirim ke Claude), "prompt", atau ("resume", id)."""
    name, _, arg = cmd.partition(" ")
    name = COMMAND_ALIASES.get(name, name)
    handler = COMMANDS.get(name)
    if handler is not None or name in ui.prompt.commands:
        command_used(name, arg)
    if handler is not None:
        return await handler(client, ui, arg.strip())
    if name in ui.prompt.commands or (ui.repo / ".claude" / "commands" / f"{name[1:]}.md").exists():
        return "forward"  # /compact, /init, /review, perintah custom dari .claude/commands, skill, dll
    if "/" in name[1:] or "\\" in name[1:]:
        return "prompt"  # path absolut (mis. file yang diseret ke terminal) di awal pesan: kirim sebagai pesan biasa
    unknown_command(ui, name)
    return None


def command_aliases(name: str) -> list[str]:
    return [a for a, target in COMMAND_ALIASES.items() if target == name]


@command("/exit")
async def cmd_exit(client: Any, ui: UI, arg: str) -> Any:
    return "exit" if confirm_drop_tasks(ui, T("exiting", "keluar")) else None


@command("/clear")
async def cmd_clear(client: Any, ui: UI, arg: str) -> Any:
    return "clear" if confirm_drop_tasks(ui, "/clear") else None


@command("/tasks")
async def cmd_tasks(client: Any, ui: UI, arg: str) -> Any:
    show_tasks(ui, arg)


@command("/stop")
async def cmd_stop(client: Any, ui: UI, arg: str) -> Any:
    await stop_tasks(client, ui, arg)


def also_called(name: str) -> str:
    aliases = ", ".join(command_aliases(name))
    return T(f" [dim](also {aliases})[/]", f" [dim](juga {aliases})[/]") if aliases else ""


def help_table(rows: list[tuple[str, str]]) -> Table:
    """Two columns: the names line up, long explanations wrap below themselves."""
    table = Table.grid(padding=(0, 2, 0, 0))
    table.add_column(no_wrap=True, min_width=14)
    table.add_column()
    for name, text in rows:
        table.add_row(Text("  " + name, style="cyan"), text)
    return table


def help_one(ui: UI, name: str) -> None:
    """/help <command>: what it does and how to write it."""
    text, usage = split_usage(ui.prompt.commands.get(name) or "")
    text = text or T("a command of this project or a skill, passed on to Claude", "perintah proyek ini atau skill, diteruskan ke Claude")
    console.print(f"[bold cyan]{rich_escape(name)}[/]{also_called(name)}  {rich_escape(text)}")
    for how in usage.split(" · ") if usage else []:
        console.print(f"  [dim]{rich_escape(how.strip())}[/]")


def help_data(ui: UI) -> dict[str, Any]:
    """What the Help window of the page shows."""
    def row(name: str) -> dict[str, str]:
        text, usage = split_usage(ui.prompt.commands.get(name) or "")
        return {"name": name, "text": text, "usage": usage, "also": ", ".join(command_aliases(name))}

    return {"ok": True, "keys": [{"title": title, "rows": [list(r) for r in rows]} for title, rows in GUI_HELP],
            "commands": [{"title": title, "rows": [row(c) for c in names]} for title, names in menu_groups(ui.prompt.commands)]}


def unknown_command(ui: UI, name: str) -> None:
    """ "Unknown command: /skils", with the names that come close to it."""
    known, word = [*ui.prompt.commands, *COMMAND_ALIASES], name[1:].lower()
    parts = {part: c for c in reversed(known) for part in (*c[1:].split("-"), c[1:])}
    near = [c for c in known if len(word) > 2 and word in c] or [parts[p] for p in difflib.get_close_matches(word, parts, 3, 0.74)]
    near = list(dict.fromkeys(near))[:3]
    hint = T(f"Did you mean {', '.join(near)}?", f"Maksudmu {', '.join(near)}?") if near else T("Type /help", "Ketik /help")
    console.print(T(f"[red]Unknown command: {rich_escape(name)}[/]. {hint}", f"[red]Perintah tidak dikenal: {rich_escape(name)}[/]. {hint}"))


def pick_value(ui: UI, title: str, rows: list[tuple[str, str, str]], current: str) -> str | None:
    """The choices of a setting in the terminal, to pick with the arrow keys: rows = [(value, name, explanation)].
    None = nothing chosen; "" = can't ask here (GUI, no terminal, Claude is working): show the list as text."""
    if getattr(ui, "gui", False) or not arrow_menu_ok() or ui.prompt.active():
        return ""
    wide = max(cell_len(name) for _, name, _ in rows)
    lines = [f"[bold]{i:>2}[/] {rich_escape(name)}{' ' * (wide - cell_len(name))}  [dim]{rich_escape(text)}[/]"
             for i, (_, name, text) in enumerate(rows, 1)]
    here = next((i for i, row in enumerate(rows) if row[0] == current), 0)
    console.print(f"[bold]{title}[/]")
    ans = choose_menu(lines, T("Choose [dim](Esc = leave it)[/] › ", "Pilih [dim](Esc = biarkan)[/] › "), default=here, brief=True).strip()
    if ans in ("", CANCEL):
        return None
    if ans.isdecimal():
        return rows[int(ans) - 1][0] if 1 <= int(ans) <= len(rows) else None
    return ans


@command("/help")
async def cmd_help(client: Any, ui: UI, arg: str) -> Any:
    """/help: every command in one line each · /help <command>: everything about one · /help keys: all the shortcuts."""
    gui, word = getattr(ui, "gui", False), arg.lower().lstrip("/")
    if word in ("keys", "tombol", "shortcuts", "pintasan"):
        if gui:
            ui.hub.emit("open_help", {})
            return
        for title, rows in SHORTCUTS:
            console.print(f"[bold]{title}[/]")
            console.print(help_table(rows))
        return
    if word:
        name = COMMAND_ALIASES.get("/" + word, "/" + word)
        if name in ui.prompt.commands:
            help_one(ui, name)
        else:
            unknown_command(ui, "/" + word)
        return
    if gui:  # a window of its own, with a search box
        ui.hub.emit("open_help", {})
        console.print(T("[dim]The help is open in a window. One command: /help diff[/]", "[dim]Bantuannya terbuka di jendela. Satu perintah: /help diff[/]"))
        return
    forwarded = []
    for title, names in menu_groups(ui.prompt.commands):
        own = [c for c in names if c in LOCAL_COMMANDS]
        forwarded += [c for c in names if c not in LOCAL_COMMANDS]
        if own:
            console.print(f"[bold]{title}[/]")
            console.print(help_table([(c, split_usage(LOCAL_COMMANDS[c])[0] + also_called(c)) for c in own]))
    if forwarded:
        console.print(T("[bold]Claude Code and project commands[/] [dim](passed on to Claude)[/]",
                        "[bold]Perintah Claude Code dan proyek[/] [dim](diteruskan ke Claude)[/]"))
        console.print(Padding(Text("  ".join(sorted(forwarded)), style="cyan"), (0, 0, 0, 2)))
    title, rows = SHORTCUTS[0]
    console.print(f"[bold]{title}[/]")
    console.print(help_table(rows))
    console.print(T("[dim]More:[/] [cyan]/help diff[/] [dim]= the options of one command ·[/] [cyan]/help keys[/] "
                    "[dim]= all shortcuts, goals, background tasks, git[/]",
                    "[dim]Lainnya:[/] [cyan]/help diff[/] [dim]= opsi satu perintah ·[/] [cyan]/help keys[/] "
                    "[dim]= semua pintasan, goal, tugas background, git[/]"))


@command("/status")
async def cmd_status(client: Any, ui: UI, arg: str) -> Any:
    args, files = ui.args, len(ui.edit_stats["files"])
    name, edits = model_name(args.model), edits_label(ui)
    settings = " + ".join(setting_sources(args))
    if not user_settings_enabled(args):
        settings += T(" (~/.claude not loaded: --user-settings)", " (~/.claude tidak dimuat: --user-settings)")
    if edits and files:
        edits += T(f" lines in {files} {'file' if files == 1 else 'files'}", f" baris di {files} file")
    rows = [  # ikon di terminal selalu selebar dua kolom, supaya nilainya rata; GUI memakai huruf lain dan tanpa ikon
        ("📂", "Folder", rich_escape(str(ui.repo))),
        ("🤖", "Model", f"{name} [dim]({rich_escape(args.model)})[/]" if name else rich_escape(args.model)),
        ("🧠", "Effort", args.effort or T("model default", "bawaan model")),
        ("🔐", "Mode", args.mode),
        ("🔑", "Auth", ui.auth_source),
        ("🧾", T("Session", "Sesi"), ui.session_id or T("(none yet)", "(belum ada)")),
        ("🔧", "Claude Code", ui.cli_version or T("(shown after the first message)", "(muncul setelah pesan pertama)")),
        ("⏳", "Background", T(f"{len(ui.running_bg())} running · {len(ui.tasks)} total this session (/tasks)",
                              f"{len(ui.running_bg())} berjalan · {len(ui.tasks)} total di sesi ini (/tasks)")),
        ("🎯", "Goal", goal_status_row(ui)),
        ("📝", T("Edits", "Edit"), edits or T("none yet", "belum ada")),
        ("🔢", T("Tokens", "Token"), tokens_label(ui)),
        ("📋", T("Settings", "Setelan"), settings),
        ("💰", T("Cost", "Biaya"), f"${ui.cost_total:.4f}" + (f" / budget ${args.budget}" if args.budget else "")),
    ]
    if getattr(ui, "gui", False):
        ui.hub.emit("facts", {"rows": [[label, rich_html(Text.from_markup(value))] for _, label, value in rows]})
        return
    table = Table.grid(padding=(0, 1, 0, 0))
    table.add_column(no_wrap=True)
    table.add_column(no_wrap=True, min_width=12)
    table.add_column()  # a long value goes on below itself
    for icon, label, value in rows:
        table.add_row(f"  {icon}", label, value)
    console.print(table)


@command("/copy")
async def cmd_copy(client: Any, ui: UI, arg: str) -> Any:
    if getattr(ui, "gui", False):  # biasanya sudah ditangani browser; cadangan: browser yang menyalin
        target = copy_target(ui, arg)
        if target is not None:
            ui.hub.emit("copy", {"text": target[0], "what": target[1]})
    else:
        copy_command(ui, arg)


@command("/cost")
async def cmd_cost(client: Any, ui: UI, arg: str) -> Any:
    if getattr(ui, "gui", False):
        ui.hub.emit("open_usage", {})  # GUI: dashboard biaya dengan grafik
    console.print(T(f"Total cost this session: [bold]${ui.cost_total:.4f}[/]",
                    f"Total biaya sesi ini: [bold]${ui.cost_total:.4f}[/]")
                  + (f" [dim](budget ${ui.args.budget})[/]" if ui.args.budget else ""))
    show_cost_history()


@command("/context")
async def cmd_context(client: Any, ui: UI, arg: str) -> Any:
    await show_context(client)


@command("/model")
async def cmd_model(client: Any, ui: UI, arg: str) -> Any:
    args = ui.args
    if not arg:
        def about(model: str) -> str:
            old = T("previous version", "versi sebelumnya") if older_model(model) else ""
            return " · ".join(x for x in (model_label(model), old) if x) or model

        rows = [(k, k, about(v)) for k, v in model_choices()]
        now = next((k for k, v in model_choices() if v == args.model), "")
        picked = pick_value(ui, T(f"Model (now {rich_escape(args.model)})", f"Model (sekarang {rich_escape(args.model)})"), rows, now)
        if picked is None or (picked and picked == now):
            return
        arg = picked
    if not arg:
        console.print(T(f"Current model: [bold]{args.model}[/]", f"Model sekarang: [bold]{args.model}[/]"))
        choices = model_choices()
        wide = max(len(k) for k, _ in choices)
        for k, v in choices:
            desc = model_label(v)
            console.print(f"  [cyan]{k:<{wide}}[/] {v}" + (f" [dim]· {rich_escape(desc)}[/]" if desc else "")
                          + (T(" [dim]· previous version[/]", " [dim]· versi sebelumnya[/]") if older_model(v) else ""))
        console.print(T("[dim]Switch with /model <alias or full id>, e.g. /model sonnet or /model opus 5.5[/]",
                        "[dim]Ganti dengan /model <alias atau id lengkap>, mis. /model sonnet atau /model opus 5.5[/]"))
        return
    model, alias = resolve_model(arg)
    await client.set_model(model)
    args.model, args.model_alias = model, alias
    remember_choice(ui, "model", alias or model)
    console.print(T(f"[green]✓ Model set to {model}[/]", f"[green]✓ Model diganti ke {model}[/]")
                  + (f" [dim]· {rich_escape(model_label(model))}[/]" if model_label(model) else ""))


@command("/export")
async def cmd_export(client: Any, ui: UI, arg: str) -> Any:
    export_conversation(ui, arg)


@command("/mcp")
async def cmd_mcp(client: Any, ui: UI, arg: str) -> Any:
    await mcp_command(client, ui, arg)


@command("/effort")
async def cmd_effort(client: Any, ui: UI, arg: str) -> Any:
    level = arg.lower()
    if not level:
        rows = [(e, e, EFFORT_LABEL.get(e, "").partition(" · ")[2]) for e in EFFORTS] + [("auto", "auto", T("the model's own default", "bawaan model"))]
        picked = pick_value(ui, T("Effort: how hard Claude thinks", "Effort: seberapa keras Claude berpikir"), rows, ui.args.effort or "auto")
        if picked is None or (picked and picked == (ui.args.effort or "auto")):
            return
        level = picked.lower()
    if not level:
        console.print(T(f"Current effort: [bold]{ui.args.effort or 'model default'}[/]",
                        f"Effort sekarang: [bold]{ui.args.effort or 'bawaan model'}[/]"))
        console.print(T(f"[dim]Options: {', '.join(EFFORTS)}, or auto (model default)[/]",
                        f"[dim]Pilihan: {', '.join(EFFORTS)}, atau auto (bawaan model)[/]"))
    elif level not in EFFORTS and level not in EFFORT_DEFAULT_WORDS:
        console.print(T(f"[yellow]Unknown effort: {rich_escape(arg)}.[/] Options: {', '.join(EFFORTS)}, auto",
                        f"[yellow]Effort tidak dikenal: {rich_escape(arg)}.[/] Pilihan: {', '.join(EFFORTS)}, auto"))
    else:
        await set_effort(client, ui, "" if level in EFFORT_DEFAULT_WORDS else level)


@command("/mode")
async def cmd_mode(client: Any, ui: UI, arg: str) -> Any:
    if not arg:
        about = {"default": T("ask before edits and commands", "tanya dulu sebelum edit dan command"),
                 "acceptEdits": T("edits files without asking, still asks for commands", "edit file tanpa tanya, command tetap ditanya"),
                 "plan": T("only reads, and shows you a plan first", "hanya membaca, dan menunjukkan rencana dulu"),
                 "auto": T("Claude Code judges what is safe enough to run", "Claude Code menilai apa yang cukup aman dijalankan"),
                 "bypassPermissions": T("no permission questions at all: only in a sandbox", "tanpa pertanyaan izin sama sekali: hanya di sandbox"),
                 "dontAsk": T("refuses what isn't allowed yet instead of asking", "menolak yang belum diizinkan, tanpa bertanya")}
        rows = [(m, m, about.get(m, "")) for m in MODES]
        picked = pick_value(ui, T("Permission mode", "Mode izin"), rows, ui.args.mode)
        if picked is None or (picked and picked == ui.args.mode):
            return
        arg = picked
    if arg not in MODES:
        console.print(T(f"Current mode: [bold]{ui.args.mode}[/]. Options: {', '.join(MODES)}",
                        f"Mode sekarang: [bold]{ui.args.mode}[/]. Pilihan: {', '.join(MODES)}"))
        return
    await client.set_permission_mode(arg)
    ui.args.mode = arg
    remember_choice(ui, "mode", arg)
    console.print(T(f"[green]✓ Permission mode set to {arg}[/]", f"[green]✓ Mode izin diganti ke {arg}[/]"))


@command("/permissions")
async def cmd_permissions(client: Any, ui: UI, arg: str) -> Any:
    await show_permissions(ui, arg)


@command("/add-dir")
async def cmd_add_dir(client: Any, ui: UI, arg: str) -> Any:
    await add_dir(client, ui, arg)


@command("/rename")
async def cmd_rename(client: Any, ui: UI, arg: str) -> Any:
    await rename_current(ui, arg)


@command("/allow")
async def cmd_allow(client: Any, ui: UI, arg: str) -> Any:
    if arg == "reset":
        ui.session_allow.clear()
        console.print(T("[green]✓ Session permissions cleared[/] [dim](rules in .claude/settings*.json are unchanged)[/]",
                        "[green]✓ Izin sesi dihapus[/] [dim](aturan di .claude/settings*.json tidak diubah)[/]"))
        return
    console.print(T(f"[bold]Automatic:[/] {auto_tools_text()}", f"[bold]Otomatis:[/] {auto_tools_text()}"))
    console.print(T(f"[bold]Session permissions:[/] {', '.join(sorted(ui.session_allow)) or '(none yet)'}",
                    f"[bold]Izin sesi:[/] {', '.join(sorted(ui.session_allow)) or '(belum ada)'}"))
    rules = settings_rules(ui.repo)
    console.print(T("[bold]Saved rules:[/] ", "[bold]Aturan tersimpan:[/] ")
                  + ("\n  " + "\n  ".join(rules) if rules else T("(none yet)", "(belum ada)")))
    if rules:
        console.print(T("[dim]To remove saved rules: /permissions[/]", "[dim]Mencabut aturan tersimpan: /permissions[/]"))


@command("/resume")
async def cmd_resume(client: Any, ui: UI, arg: str) -> Any:
    if arg:  # /resume <session id>: dari sidebar riwayat di GUI, atau diketik langsung
        sid: str | None = arg
        if sid == ui.session_id:
            console.print(T("[dim]That conversation is already open.[/]", "[dim]Percakapan itu sedang dibuka.[/]"))
            sid = None
        elif find_session(ui.repo, sid) is None:
            console.print(T(f"[yellow]Conversation {rich_escape(clip(arg, 60))} isn't in this folder.[/]",
                            f"[yellow]Percakapan {rich_escape(clip(arg, 60))} tidak ada di folder ini.[/]"))
            sid = None
    elif getattr(ui, "gui", False):
        sid = await ui.pick_session(exclude=ui.session_id)
    else:
        sid = pick_session(ui.repo, exclude=ui.session_id)
    if sid and confirm_drop_tasks(ui, T("switching conversations", "pindah percakapan")):
        return ("resume", sid)
    return None


@command("/rewind")
async def cmd_rewind(client: Any, ui: UI, arg: str) -> Any:
    if not ui.checkpoints:
        console.print(T("[dim]No rewind points in this conversation yet.[/]",
                        "[dim]Belum ada titik rewind di percakapan ini.[/]"))
        return None
    recent = ui.checkpoints[-10:]
    if getattr(ui, "gui", False):
        pick = await ui.choose(T("Restore files to how they were before the prompt:",
                                 "Kembalikan file ke kondisi sebelum prompt:"),
                               [clip(oneline(label), 90) for _, label in reversed(recent)])
        ans = str(pick + 1) if pick is not None else ""
    else:
        console.print(T("[bold]Restore files to how they were before the prompt:[/]",
                        "[bold]Kembalikan file ke kondisi sebelum prompt:[/]"))
        ans = choose_menu([f"[bold]{i:>2}[/] {rich_escape(clip(oneline(label), 90))}" for i, (_, label) in enumerate(reversed(recent), 1)],
                          T("Choose [dim](↑↓ then Enter, or a number · Esc to cancel)[/] › ",
                            "Pilih [dim](↑↓ lalu Enter, atau nomor · Esc batal)[/] › ")).strip()
    if not (ans.isdigit() and 1 <= int(ans) <= len(recent)):
        return None
    idx = len(ui.checkpoints) - int(ans)
    uuid, label = ui.checkpoints[idx]
    try:
        await client.rewind_files(uuid)
    except Exception as e:
        err = rich_escape(str(e) or type(e).__name__)
        console.print(T(f"[red]✗ Rewind failed: {err}[/]", f"[red]✗ Gagal rewind: {err}[/]"))
        return None
    del ui.checkpoints[idx:]
    console.print(T(f"[green]✓ Files restored to how they were before:[/] {rich_escape(clip(oneline(label), 80))}",
                    f"[green]✓ File dikembalikan ke kondisi sebelum:[/] {rich_escape(clip(oneline(label), 80))}"))
    ui.pending_context.append(T(
        f'(Note: the user used /rewind. All file changes since the message "{clip(oneline(label), 120)}" '
        "have been undone, so the files are back to how they were before that message.)",
        f'(Catatan: user memakai /rewind. Semua perubahan file sejak pesan "{clip(oneline(label), 120)}" '
        "sudah dibatalkan, jadi file kembali ke kondisi sebelum pesan itu.)"
    ))
    return None


@command("/diff")
async def cmd_diff(client: Any, ui: UI, arg: str) -> Any:
    await diff_command(ui, arg)


@command("/commit")
async def cmd_commit(client: Any, ui: UI, arg: str) -> Any:
    await commit_command(ui, arg)


@command("/pr")
async def cmd_pr(client: Any, ui: UI, arg: str) -> Any:
    if arg.split()[:1] in (["watch"], ["pantau"]):
        await pr_watch_command(ui, arg.partition(" ")[2].strip())
    elif arg.split()[:1] in (["review"], ["tinjau"]):
        return await pr_review_command(ui, arg.partition(" ")[2].strip())
    else:
        await pr_command(ui, arg)


@command("/edit")
async def cmd_edit(client: Any, ui: UI, arg: str) -> Any:
    return await edit_command(client, ui, arg)


@command("/run")
async def cmd_run(client: Any, ui: UI, arg: str) -> Any:
    await run_action_command(ui, arg)


@command("/paralel")
async def cmd_parallel(client: Any, ui: UI, arg: str) -> Any:
    await parallel_command(ui, arg)


@command("/worktree")
async def cmd_worktree(client: Any, ui: UI, arg: str) -> Any:
    await worktree_command(ui, arg)


@command("/limit")
async def cmd_limit(client: Any, ui: UI, arg: str) -> Any:
    await limit_command(ui, arg)


@command("/goal")
async def cmd_goal(client: Any, ui: UI, arg: str) -> Any:
    # Dikerjakan Claude Code sendiri; kita cuma menandai jawaban apa yang ditunggu lalu meneruskannya
    # lewat run_turn biasa (spinner, Esc, label /rewind ikut jalan). Jawabannya diterjemahkan di on_goal_reply.
    word = arg.lower()
    if not arg:
        ui.goal_cmd, ui.goal_why = "status", None
    elif word in GOAL_CLEAR_WORDS:
        ui.goal_cmd, ui.goal_why = "clear", None
        if ui.auto_running():  # Claude Code mengantre perintah sampai giliran yang sedang jalan selesai
            ui.interrupt_auto()
            console.print(T("[dim]⏹ Stopped the automatic turn first so /goal clear doesn't queue behind it.[/]",
                            "[dim]⏹ Giliran otomatis dihentikan dulu supaya /goal clear tidak mengantre di belakangnya.[/]"))
    else:
        if ui.goal:
            console.print(T(f"[yellow]🎯 Replacing the previous goal:[/] {rich_escape(ui.goal_cond(ui.goal.condition))} "
                            f"[dim]({ui.goal.stats(ui.cost_total)})[/]",
                            f"[yellow]🎯 Goal sebelumnya akan diganti:[/] {rich_escape(ui.goal_cond(ui.goal.condition))} "
                            f"[dim]({ui.goal.stats(ui.cost_total)})[/]"))
        mode = ui.args.mode
        if mode == "plan":
            console.print(T("[yellow]⚠ Plan mode: Claude can't edit files, so this goal may never be met "
                            "(the checker will keep rejecting until its limit).[/]",
                            "[yellow]⚠ Mode plan: Claude tidak bisa mengedit file, jadi goal ini mungkin tidak pernah "
                            "terpenuhi (pemeriksa akan menolak terus sampai batasnya).[/]"))
        elif mode in ("default", "acceptEdits"):
            what = (T("file edits & commands", "edit file & command") if mode == "default"
                    else T("commands (Bash etc.)", "command (Bash dll.)"))
            console.print(T(f"[yellow]⚠ {mode} mode: {what} not yet allowed still ask first, so the goal can "
                            "stop and wait for your answer — answer 2 (don't ask again) or use --yolo to go "
                            "hands-off.[/]",
                            f"[yellow]⚠ Mode {mode}: {what} yang belum diizinkan tetap ditanya dulu, jadi goal bisa "
                            "berhenti menunggu jawabanmu — jawab 2 (jangan tanya lagi) atau pakai --yolo kalau mau "
                            "lepas tangan.[/]"))
        ui.goal_cmd, ui.goal_why = "set", None
    return "forward"


def goal_status_row(ui: UI) -> str:
    g = ui.goal
    if not g:
        return T("(none)", "(tidak ada)")
    row = f"{rich_escape(clip(oneline(g.condition), 80))} · {g.checks} " + T("checks", "cek")
    if g.paused:
        row += T(f" · ⏸ paused ({g.pause_cause})", f" · ⏸ dijeda ({g.pause_cause})")
    return row + T(" · details: /goal", " · detail: /goal")


async def load_commands(client: ClaudeSDKClient, ui: UI) -> None:
    """Ambil daftar slash command dari Claude Code (bawaan + .claude/commands + skill) untuk Tab & /help."""
    try:
        info = await asyncio.wait_for(client.get_server_info(), 5) or {}
    except Exception:
        return
    for c in info.get("commands", []) or []:
        cmd = command_name(c.get("name") if isinstance(c, dict) else c)
        if cmd:
            ui.prompt.commands.from_engine(cmd, c if isinstance(c, dict) else {})
    await load_models(client, ui, info.get("models"))


async def load_models(client: Any, ui: UI, models: Any) -> None:
    """Daftar model dari mesin Claude Code: alias -> id terbaru, keterangan + harga, level effort yang didukung.
    Kalau user memilih model lewat alias dan mesin memetakannya ke id yang lebih baru, model sesi ikut diganti.
    Mesin yang lebih lama daripada tabel di 10_core.py (mis. belum mengenal Opus 5.6) tidak menurunkan alias ke model
    lama, kecuali alias itu sengaja diatur lewat ANTHROPIC_DEFAULT_<ALIAS>_MODEL."""
    changed = False
    for m in models or []:
        if not isinstance(m, dict):
            continue
        alias, rid = str(m.get("value") or "").lower(), str(m.get("resolvedModel") or "")
        if not alias or alias == "default" or not rid.startswith("claude-"):
            continue
        info = {"alias": alias, "desc": str(m.get("description") or ""),
                "efforts": [e for e in m.get("supportedEffortLevels") or [] if e in EFFORTS]}
        cur = MODEL_ALIASES.get(alias, "")
        if newer_model(cur, rid) and not os.environ.get(f"ANTHROPIC_DEFAULT_{alias.upper()}_MODEL"):
            changed = changed or MODEL_INFO.get(rid) != info
            MODEL_INFO[rid] = info
            continue
        if cur != rid or MODEL_INFO.get(rid) != info:
            changed = True
        if newer_model(rid, cur):  # versi yang digantikan tetap bisa dipilih: /model opus-5.6
            v = model_version(cur)
            for old in [a for a in MODEL_ALIASES if a.startswith(alias + "-")]:
                del MODEL_ALIASES[old]
            MODEL_ALIASES[f"{alias}-{v[1][0]}" + (f".{v[1][1]}" if v[1][1] else "")] = cur  # type: ignore[index]
        MODEL_ALIASES[alias] = rid
        MODEL_INFO[rid] = info
    alias = getattr(ui.args, "model_alias", None)
    want = MODEL_ALIASES.get(alias or "")
    if want and want != ui.args.model:  # alias (mis. "fable") sekarang menunjuk model yang lebih baru
        with contextlib.suppress(Exception):
            await client.set_model(want)
            console.print(T(f"[dim]✻ Model {alias} is now {want} (was {ui.args.model}).[/]",
                            f"[dim]✻ Model {alias} sekarang {want} (sebelumnya {ui.args.model}).[/]"))
            ui.args.model = want
    if changed:
        ui.models_changed()


def readable_dirs(ui: UI) -> list[str]:
    """Folders outside the project that Claude may read without asking: attachments (GUI, or an image pasted in the
    terminal) and /add-dir, which stays in force after a reconnect."""
    dirs = []
    with contextlib.suppress(OSError):
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        dirs.append(str(UPLOAD_DIR))
    return [*dirs, *ui.extra_dirs]


def build_options(ui: UI, resume_id: str | None = None, continue_last: bool = False) -> ClaudeAgentOptions:
    a = ui.args
    kwargs: dict[str, Any] = dict(
        cwd=str(ui.repo),
        max_buffer_size=a.buffer_mb * 1024 * 1024,
        model=a.model,
        system_prompt=plan_system_prompt(a),
        setting_sources=setting_sources(a),  # CLAUDE.md & .claude/settings*.json repo (+ ~/.claude: --user-settings)
        allowed_tools=AUTO_TOOLS,
        disallowed_tools=BLOCKED_TOOLS,
        permission_mode=a.mode,
        can_use_tool=ui.can_use_tool,
        thinking={"type": "adaptive", "display": "summarized"},
        # /rewind: simpan snapshot file + kirim balik uuid tiap prompt user
        enable_file_checkpointing=True,
        extra_args={"replay-user-messages": None},
        env=plan_env(),
        stderr=on_cli_stderr,
    )
    kwargs["add_dirs"] = readable_dirs(ui)
    if getattr(ui, "gui", False):
        kwargs["include_partial_messages"] = True  # jawaban mengalir di browser saat ditulis
    if a.effort:
        kwargs["effort"] = a.effort
    hooks = guard_hooks(ui)  # dangerous command guard (/guard): asks first in every permission mode
    if hooks:
        kwargs["hooks"] = hooks
    if a.budget:
        kwargs["max_budget_usd"] = a.budget
    fork = getattr(ui, "fork_at", None)
    if resume_id and getattr(ui, "fork_next", False):  # /fork: a copy of the conversation; the original stays as it is
        kwargs["resume"], kwargs["fork_session"] = resume_id, True
        ui.fork_next = False  # type: ignore[attr-defined]
    elif resume_id and fork:  # /edit: cabang baru dari titik sebelum pesan yang diedit (percakapan aslinya utuh)
        kwargs["resume"], kwargs["fork_session"] = resume_id, True
        kwargs["resume_session_at"], kwargs["resume_drops_turn"] = fork
        ui.fork_at, ui.fork_used = None, True  # type: ignore[attr-defined]
    elif resume_id:
        kwargs["resume"] = resume_id  # lanjutkan percakapan yang sama (auto-recovery / --resume)
    elif continue_last:
        kwargs["continue_conversation"] = True
    return ClaudeAgentOptions(**kwargs)


def explain_error(e: Exception, buffer_mb: int) -> str:
    text = str(e) or type(e).__name__
    if "maximum buffer size" in text:
        return T(
            f"Tool output is too large for the buffer ({buffer_mb} MB), e.g. a very long file/log.\n"
            "  Tip: run again with a larger --buffer-mb, or ask Claude to read the "
            "file in parts / trim the output (e.g. `| tail -200`).",
            f"Output tool terlalu besar untuk buffer ({buffer_mb} MB), mis. file/log yang sangat panjang.\n"
            "  Tips: jalankan ulang dengan --buffer-mb lebih besar, atau minta Claude membaca "
            "file per bagian / memotong output (mis. `| tail -200`)."
        )
    hint = api_error_hint(text)
    return f"{text}\n  {hint}" if hint else text


KEYS_URL = "https://platform.claude.com/settings/keys"
BILLING_URL = "https://platform.claude.com/settings/billing"
SPEND_LIMITS_URL = "https://platform.claude.com/spending/spend-limits"
RATE_LIMITS_URL = "https://platform.claude.com/spending/rate-limits"
WORKSPACES_URL = "https://platform.claude.com/settings/workspaces"
RETENTION_URL = "https://platform.claude.com/data-controls/retention"


def stop_word(msg: Any) -> str:
    """Why a turn failed, for "✗ Stopped (…)": the engine reports API errors with subtype "success"."""
    return T("API error", "error API") if msg.subtype == "success" else str(msg.subtype)


def api_error_text(text: str) -> str:
    """The API's own words, without the engine's prefix (the line already says that it is an API error)."""
    return re.sub(r"^API Error:\s*", "", (text or "").strip())


def api_failure(text: str, kind: str = "") -> str:
    """For a side job that failed (/btw, a commit message): the error on one line, and what to do about it."""
    text = clip(oneline(api_error_text(text)), 300)
    hint = limit_hint(text) if parse_limit(text, kind) else api_error_hint(f"API Error: {text}", kind)
    return f"{text} → {hint}" if hint else text


def limit_hint(text: str) -> str:
    """How to go on before a spending limit resets; "" for the limits per minute, which only need a short wait. The engine
    passes on the message but not the error code, so the message has to tell the three limits apart."""
    low = (text or "").lower()
    if "regain access on" not in low:
        return ""
    if "workspace" in low:
        return T(f"The spending limit of this key's workspace is used up. To go on sooner, raise it at {WORKSPACES_URL}",
                 f"Batas biaya workspace untuk key ini sudah habis. Untuk lanjut lebih cepat, naikkan di {WORKSPACES_URL}")
    if "tier" in low:
        return T(f"The monthly maximum of your organization's usage tier is used up. To go on sooner, ask for a higher tier at "
                 f"{RATE_LIMITS_URL}",
                 f"Batas bulanan dari usage tier organisasimu sudah habis. Untuk lanjut lebih cepat, minta tier yang lebih "
                 f"tinggi di {RATE_LIMITS_URL}")
    return T(f"The spending limit set for your organization is used up. To go on sooner, raise it at {SPEND_LIMITS_URL}",
             f"Batas biaya yang dipasang untuk organisasimu sudah habis. Untuk lanjut lebih cepat, naikkan di {SPEND_LIMITS_URL}")


def api_error_hint(text: str, kind: str = "") -> str:
    """Petunjuk untuk error API yang penyebabnya jelas dan bisa diatasi user; "" kalau tidak ada. kind: the engine's name
    for the error (AssistantMessage.error)."""
    low = (text or "").lower()
    code = re.search(r"api error: (\d{3})\b", low)
    status = code[1] if code else ""
    if "credit balance is too low" in low:
        return T(f"Your Anthropic account has no credit left. Add credit at {BILLING_URL} and send the message again.",
                 f"Saldo akun Anthropic-mu habis. Isi saldo di {BILLING_URL}, lalu kirim lagi pesannya.")
    if status == "402" or kind == "billing_error":
        return T(f"There is a problem with the payment for your Anthropic account. Check your credit and payment details at "
                 f"{BILLING_URL} and send the message again.",
                 f"Ada masalah pembayaran di akun Anthropic-mu. Cek saldo dan data pembayarannya di {BILLING_URL}, lalu kirim "
                 f"lagi pesannya.")
    if status == "403" and "model" in low:
        return T(f"Your API key isn't allowed to use this model. Pick another one with /model (e.g. /model sonnet), or check "
                 f"what the key's workspace may use at {WORKSPACES_URL}",
                 f"API key-mu tidak punya izin untuk model ini. Pilih yang lain dengan /model (mis. /model sonnet), atau cek "
                 f"model yang boleh dipakai workspace key itu di {WORKSPACES_URL}")
    if status == "403" or "permission_error" in low:  # before the 401 check: the engine calls both "authentication_failed"
        return T(f"Your API key isn't allowed to do this. Check its workspace and limits at {KEYS_URL}, or save another key "
                 f"with: {key_hint()}",
                 f"API key-mu tidak punya izin untuk ini. Cek workspace dan batasnya di {KEYS_URL}, atau simpan key lain "
                 f"dengan: {key_hint()}")
    if kind == "authentication_failed" or status == "401" or "invalid api key" in low or "invalid x-api-key" in low:
        return T(f"Anthropic didn't accept your API key. Save a working one with: {key_hint()}  then start CodeBoy "
                 f"again. Keys: {KEYS_URL}",
                 f"API key-mu ditolak Anthropic. Simpan key yang masih berlaku dengan: {key_hint()}  lalu buka lagi "
                 f"CodeBoy. Daftar key: {KEYS_URL}")
    if kind == "model_not_found" or ("model" in low and (status == "404" or "not_found_error" in low)) \
            or "issue with the selected model" in low:
        return T("This model doesn't exist or your API key can't use it. Pick another one with /model (e.g. /model sonnet), "
                 "or start with --model sonnet.",
                 "Model ini tidak ada atau tidak bisa dipakai API key-mu. Pilih yang lain dengan /model (mis. /model sonnet), "
                 "atau mulai dengan --model sonnet.")
    if re.search(r"unable to connect|connection error|econnrefused|enotfound|etimedout|econnreset|fetch failed", low):
        return T("Couldn't reach api.anthropic.com. Check your internet connection or proxy; codeboy --doctor "
                 "tests the connection.",
                 "Tidak bisa menghubungi api.anthropic.com. Cek koneksi internet atau proxy; codeboy --doctor "
                 "menguji koneksinya.")
    if "retention" in low:  # Opus 5.6 / Fable 5.x: ditolak untuk organisasi dengan zero data retention
        return T("This model only works with 30-day data retention, which is switched off for your organization or workspace. "
                 "Use Opus 5.5, which doesn't need it: /model opus 5.5 (or start with --model opus-5.5). An admin can switch "
                 f"retention on for a workspace at {RETENTION_URL}",
                 "Model ini hanya bisa dipakai dengan retensi data 30 hari, dan itu dimatikan untuk organisasi atau workspace-mu. "
                 "Pakai Opus 5.5 yang tidak membutuhkannya: /model opus 5.5 (atau mulai dengan --model opus-5.5). Admin bisa "
                 f"menyalakan retensi untuk satu workspace di {RETENTION_URL}")
    return ""


def compose(ui: UI, prompt: str) -> str:
    """Gabungkan output '!command' / catatan yang tertunda + lampiran @file ke pesan user."""
    check_memory_watch(ui)  # /memory edit tanpa menunggu editor: Claude diberi tahu kalau file-nya berubah
    prompt = ui.expand_mentions(prompt)
    prompt = ui.expand_attachments(prompt, getattr(ui, "mention_files", None))
    if ui.pending_context:
        # Teks user tetap di depan supaya judul sesi (/resume) = apa yang user ketik.
        prompt += T("\n\nAdditional context from the user:\n", "\n\nKonteks tambahan dari user:\n") + "\n\n".join(ui.pending_context)
        ui.pending_context.clear()
    return prompt




async def limit_command(ui: UI, arg: str) -> None:
    """/limit · /limit otomatis|manual|tanya · /limit batal · /limit sekarang"""
    word = arg.strip().lower()
    task = ui.limit_task
    waiting = bool(ui.limit_at) and task is not None and not task.done()
    if not word:
        console.print(T(f"[bold]On API limit:[/] {limit_word(ui.limit_mode)} [dim]({LIMIT_MODES[ui.limit_mode]})[/]",
                        f"[bold]Kalau kena limit API:[/] {ui.limit_mode} [dim]({LIMIT_MODES[ui.limit_mode]})[/]"))
        if waiting:
            console.print(T(f"[yellow]⏸ Waiting for the {rich_escape(ui.limit_kind)} to reset at {fmt_clock(ui.limit_at)}[/] "
                            f"[dim]({fmt_dur(ui.limit_at - time.time())} left) · "
                            + ("continues automatically on reset" if ui.limit_auto else "continue manually") + "[/]",
                            f"[yellow]⏸ Menunggu {rich_escape(ui.limit_kind)} reset {fmt_clock(ui.limit_at)}[/] "
                            f"[dim]({fmt_dur(ui.limit_at - time.time())} lagi) · "
                            + ("lanjut otomatis saat reset" if ui.limit_auto else "dilanjutkan manual") + "[/]"))
        for mode, desc in LIMIT_MODES.items():
            console.print(f"  [cyan]/limit {limit_word(mode)}[/] [dim]— {desc}[/]")
        console.print(T("  [cyan]/limit cancel[/] [dim]— stop waiting[/]   [cyan]/limit now[/] [dim]— try to continue "
                        "right now[/]",
                        "  [cyan]/limit batal[/] [dim]— berhenti menunggu[/]   [cyan]/limit sekarang[/] [dim]— coba lanjutkan "
                        "sekarang juga[/]"))
        return
    if word in LIMIT_ALIASES:
        mode = LIMIT_ALIASES[word]
        ui.limit_mode = mode
        save_pref("on_limit", mode)
        note = ""
        if waiting and mode != "tanya":
            ui.limit_auto = mode == "otomatis"
            note = (T(f" · Claude continues automatically on reset ({fmt_clock(ui.limit_at)})",
                      f" · Claude lanjut otomatis saat reset ({fmt_clock(ui.limit_at)})") if ui.limit_auto
                    else T(" · you'll be notified on reset", " · kamu diberi tahu saat reset"))
        console.print(T(f"[green]✓ On limit: {LIMIT_MODES[mode]}[/][dim]{note} · saved for next sessions[/]",
                        f"[green]✓ Kalau kena limit: {LIMIT_MODES[mode]}[/][dim]{note} · tersimpan untuk sesi berikutnya[/]"))
        return
    if word in ("batal", "stop", "off", "cancel"):
        if not waiting:
            console.print(T("[dim]Not waiting for a limit reset.[/]", "[dim]Tidak sedang menunggu limit reset.[/]"))
            return
        task.cancel()  # type: ignore[union-attr]
        ui.limit_task, ui.limit_at, ui.limit_auto = None, 0.0, False
        console.print(T("[dim]Stopped waiting for the limit reset. Type 'continue' anytime to try again.[/]",
                        "[dim]Berhenti menunggu limit reset. Ketik 'lanjutkan' kapan saja untuk mencoba lagi.[/]"))
        return
    if word in ("sekarang", "now", "lanjut", "continue"):
        if waiting:
            task.cancel()  # type: ignore[union-attr]
            ui.limit_task, ui.limit_at, ui.limit_auto = None, 0.0, False
        if ui.busy():
            console.print(T("[dim]Claude is already working; nothing to continue.[/]",
                            "[dim]Claude sedang bekerja; tidak perlu dilanjutkan.[/]"))
            return
        ui.prompt.queue.append(LIMIT_CONTINUE)
        ui.prompt.drain()
        return
    console.print(T("[yellow]/limit options:[/] auto · manual · ask · cancel · now",
                    "[yellow]Pilihan /limit:[/] otomatis · manual · tanya · batal · sekarang"))


def limit_word(mode: str) -> str:
    """Kata /limit untuk mode itu dalam bahasa sekarang (nilai yang disimpan tetap tanya/otomatis/manual)."""
    return T({"tanya": "ask", "otomatis": "auto"}.get(mode, mode), mode)
