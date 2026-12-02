async def show_mcp(client: Any) -> None:
    """/mcp: server MCP yang dimuat mesin Claude Code (dari .mcp.json proyek) dan statusnya."""
    try:
        status = await asyncio.wait_for(client.get_mcp_status(), 10)
    except Exception as e:
        console.print(f"[red]✗ Gagal membaca status MCP: {rich_escape(str(e) or type(e).__name__)}[/]")
        return
    servers = [x for x in (status or {}).get("mcpServers") or [] if isinstance(x, dict)]
    if not servers:
        console.print("Belum ada server MCP di proyek ini.\n[dim]Tambahkan lewat file .mcp.json di folder proyek "
                      "(format Claude Code), lalu mulai ulang claude-code-mini.[/]")
        return
    marks = {"connected": "[green]●[/]", "failed": "[red]✗[/]", "needs-auth": "[yellow]![/]", "pending": "[yellow]…[/]",
             "disabled": "[dim]○[/]"}
    console.print("[bold]Server MCP:[/]")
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
        raise RuntimeError("SDK ini belum mendukung pengaturan di tengah sesi")
    merged = {**ui.flag_settings, **changes}
    await asyncio.wait_for(query._send_control_request({"subtype": "apply_flag_settings", "settings": merged}), 10)
    ui.flag_settings = merged


async def set_effort(client: Any, ui: UI, level: str) -> bool:
    """Ganti effort di tengah sesi (berlaku mulai permintaan berikutnya). level "" = bawaan model."""
    try:
        await apply_flags(client, ui, effortLevel=level or None)
    except Exception as e:
        console.print(f"[red]✗ Gagal mengganti effort: {rich_escape(str(e) or type(e).__name__)}[/]")
        return False
    ui.args.effort = level or None
    console.print(f"[green]✓ Effort diganti ke {level or 'bawaan model'}[/] [dim](mulai permintaan berikutnya)[/]")
    return True


SETTINGS_FILES = ((".claude/settings.local.json", "hanya di komputer ini"),
                  (".claude/settings.json", "ikut di git, dipakai semua orang di proyek ini"))


def permission_rules(repo: Path) -> list[dict[str, str]]:
    """Aturan izin tersimpan di proyek ini, berurutan: [{rule, kind (allow/deny/ask), file, note}]."""
    out = []
    for rel, note in SETTINGS_FILES:
        try:
            perms = json.loads((repo / rel).read_text(encoding="utf-8")).get("permissions") or {}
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
    data = json.loads(path.read_text(encoding="utf-8"))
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
            console.print(f"[yellow]Tulis nomornya, mis. /permissions hapus 1[/] [dim](ada {len(items)} aturan)[/]")
            return
        item = items[int(rest) - 1]
        try:
            remove_permission_rule(ui.repo, item)
        except (OSError, ValueError, KeyError) as e:
            console.print(f"[red]✗ Gagal mengubah {rich_escape(item['file'])}: {rich_escape(str(e))}[/]")
            return
        if ui.client is not None:  # tunggu mesin membaca ulang file, supaya pesan berikutnya sudah memakai aturan baru
            console.print("[dim]  menunggu Claude Code memuat ulang aturan izin…[/]")
            await asyncio.sleep(SETTINGS_RELOAD_WAIT)
        console.print(f"[green]✓ Aturan dicabut:[/] {rich_escape(item['rule'])} [dim]({item['kind']}, dari "
                      f"{rich_escape(item['file'])}; Claude akan ditanya lagi mulai sekarang)[/]")
        return
    labels = {"allow": "boleh tanpa tanya", "ask": "selalu tanya", "deny": "dilarang"}
    if items:
        console.print("[bold]Aturan izin tersimpan di proyek ini:[/]")
        for i, it in enumerate(items, 1):
            console.print(f"  [bold]{i:>2}.[/] {rich_escape(it['rule'])}  [dim]{labels[it['kind']]} · {it['file']} "
                          f"({it['note']})[/]")
        console.print("[dim]Cabut satu aturan: /permissions hapus <nomor>[/]")
    else:
        console.print("Belum ada aturan izin tersimpan di proyek ini.\n[dim]Aturan dibuat saat kamu memilih "
                      "\"Ya, dan jangan tanya lagi\" di pertanyaan izin.[/]")
    if ui.session_allow:
        console.print(f"[bold]Izin sesi ini:[/] {rich_escape(', '.join(sorted(ui.session_allow)))} "
                      "[dim](hilang saat claude-code-mini ditutup · /allow reset untuk mencabutnya sekarang)[/]")


async def add_dir(client: Any, ui: UI, arg: str) -> None:
    """/add-dir <folder>: Claude boleh membaca dan mengedit di folder itu juga, sampai sesi ditutup."""
    if not arg:
        if ui.extra_dirs:
            console.print("[bold]Folder tambahan sesi ini:[/]\n  " + "\n  ".join(rich_escape(d) for d in ui.extra_dirs))
        else:
            console.print("Belum ada folder tambahan. [dim]Contoh: /add-dir ../lib-bersama[/]")
        return
    path = ui.abs_path(arg.strip().strip('"').strip("'"))
    try:
        path = path.resolve()
    except OSError:
        pass
    if not path.is_dir():
        console.print(f"[yellow]Folder tidak ditemukan: {rich_escape(str(path))}[/]")
        return
    if str(path) in ui.extra_dirs or path == ui.repo.resolve():
        console.print(f"[dim]{rich_escape(str(path))} sudah bisa dipakai Claude.[/]")
        return
    dirs = ui.extra_dirs + [str(path)]
    try:
        await apply_flags(client, ui, permissions={"additionalDirectories": [str(UPLOAD_DIR), *dirs]})
    except Exception as e:
        console.print(f"[red]✗ Folder tidak bisa ditambahkan: {rich_escape(str(e) or type(e).__name__)}[/]")
        return
    ui.extra_dirs = dirs
    console.print(f"[green]✓ Claude sekarang boleh bekerja di {rich_escape(str(path))} juga[/] [dim](sampai "
                  "claude-code-mini ditutup; di mode acceptEdits, edit di sana langsung diterapkan)[/]")


async def rename_current(ui: UI, arg: str) -> None:
    """/rename <judul>: ganti nama percakapan ini (nama yang tampil di /resume dan sidebar GUI)."""
    title = oneline(arg)[:100]
    sid = ui.session_id
    if not sid:
        console.print("[yellow]Belum ada percakapan untuk diberi nama: kirim pesan pertama dulu.[/]")
        return
    if not title:
        now = next((session_title(s) for s in session_infos(ui.repo, 200) if s.session_id == sid), "")
        console.print(f"Nama percakapan ini: [bold]{rich_escape(now or '(belum ada)')}[/]\n[dim]Ganti dengan: "
                      "/rename <judul baru>[/]")
        return
    if rename_session is None:
        console.print("[red]SDK ini belum mendukung ganti nama. Update dengan: claude-code-mini --update[/]")
        return
    try:
        await asyncio.to_thread(rename_session, sid, title, str(ui.repo))
    except Exception as e:
        console.print(f"[red]✗ Gagal mengganti nama: {rich_escape(str(e))}[/]")
        return
    console.print(f"[green]✓ Percakapan ini sekarang bernama:[/] {rich_escape(title)}")


async def handle_command(cmd: str, client: ClaudeSDKClient, ui: UI) -> Any:
    """Return None (selesai), "exit", "clear", "forward" (kirim ke Claude), atau ("resume", id)."""
    name, _, arg = cmd.partition(" ")
    arg = arg.strip()
    args = ui.args
    if name in ("/exit", "/quit"):
        return "exit" if confirm_drop_tasks(ui, "keluar") else None
    if name == "/clear":
        return "clear" if confirm_drop_tasks(ui, "/clear") else None
    if name == "/tasks":
        show_tasks(ui, arg)
        return None
    if name in ("/stop", "/kill"):
        await stop_tasks(client, ui, arg)
        return None
    if name == "/help":
        console.print("[bold]Perintah:[/]")
        for c, desc in LOCAL_COMMANDS.items():
            console.print(f"  [cyan]{c:<10}[/] {desc}")
        forwarded = sorted(c for c in ui.prompt.commands if c not in LOCAL_COMMANDS)
        if forwarded:
            console.print("[bold]Perintah Claude Code / proyek[/] [dim](diteruskan ke Claude)[/]:")
            console.print("  " + "  ".join(f"[cyan]{c}[/]" for c in forwarded))
        console.print(GUI_SHORTCUTS_TEXT if getattr(ui, "gui", False) else SHORTCUTS_TEXT)
    elif name == "/status":
        console.print(
            f"  📂 Folder       {ui.repo}\n"
            f"  🤖 Model        {args.model}\n"
            f"  🧠 Effort       {args.effort or 'bawaan model'}\n"
            f"  🔐 Mode         {args.mode}\n"
            f"  🔑 Auth         {ui.auth_source}\n"
            f"  🧾 Session      {ui.session_id or '(belum ada)'}\n"
            f"  ⚙️  Claude Code  {ui.cli_version or '(muncul setelah pesan pertama)'}\n"
            f"  ⧗ Background   {len(ui.running_bg())} berjalan · {len(ui.tasks)} total di sesi ini (/tasks)\n"
            f"  🎯 Goal         {goal_status_row(ui)}\n"
            f"  💰 Biaya        ${ui.cost_total:.4f}" + (f" / budget ${args.budget}" if args.budget else "")
        )
    elif name == "/copy":
        if getattr(ui, "gui", False):  # biasanya sudah ditangani browser; cadangan: browser yang menyalin
            target = copy_target(ui, arg)
            if target is not None:
                ui.hub.emit("copy", {"text": target[0], "what": target[1]})
        else:
            copy_command(ui, arg)
    elif name == "/cost":
        if getattr(ui, "gui", False):
            ui.hub.emit("open_usage", {})  # GUI: dashboard biaya dengan grafik
        console.print(f"Total biaya sesi ini: [bold]${ui.cost_total:.4f}[/]"
                      + (f" [dim](budget ${args.budget})[/]" if args.budget else ""))
        show_cost_history()
    elif name == "/context":
        await show_context(client)
    elif name == "/model":
        if not arg:
            console.print(f"Model sekarang: [bold]{args.model}[/]")
            for k, v in MODEL_ALIASES.items():
                desc = model_label(v)
                console.print(f"  [cyan]{k:<7}[/] {v}" + (f" [dim]· {rich_escape(desc)}[/]" if desc else ""))
            console.print("[dim]Ganti dengan /model <alias atau id lengkap>, mis. /model sonnet[/]")
        else:
            model = MODEL_ALIASES.get(arg.lower(), arg)
            await client.set_model(model)
            args.model = model
            args.model_alias = arg.lower() if arg.lower() in MODEL_ALIASES else None
            console.print(f"[green]✓ Model diganti ke {model}[/]"
                          + (f" [dim]· {rich_escape(model_label(model))}[/]" if model_label(model) else ""))
    elif name == "/export":
        export_conversation(ui, arg)
    elif name == "/mcp":
        await show_mcp(client)
    elif name == "/effort":
        level = arg.lower()
        if not level:
            console.print(f"Effort sekarang: [bold]{args.effort or 'bawaan model'}[/]")
            console.print(f"[dim]Pilihan: {', '.join(EFFORTS)}, atau auto (bawaan model)[/]")
        elif level not in EFFORTS and level not in EFFORT_DEFAULT_WORDS:
            console.print(f"[yellow]Effort tidak dikenal: {rich_escape(arg)}.[/] Pilihan: {', '.join(EFFORTS)}, auto")
        else:
            await set_effort(client, ui, "" if level in EFFORT_DEFAULT_WORDS else level)
    elif name == "/mode":
        if arg not in MODES:
            console.print(f"Mode sekarang: [bold]{args.mode}[/]. Pilihan: {', '.join(MODES)}")
        else:
            await client.set_permission_mode(arg)
            args.mode = arg
            console.print(f"[green]✓ Mode izin diganti ke {arg}[/]")
    elif name == "/permissions":
        await show_permissions(ui, arg)
    elif name == "/add-dir":
        await add_dir(client, ui, arg)
    elif name == "/rename":
        await rename_current(ui, arg)
    elif name == "/allow":
        if arg == "reset":
            ui.session_allow.clear()
            console.print("[green]✓ Izin sesi dihapus[/] [dim](aturan di .claude/settings*.json tidak diubah)[/]")
        else:
            console.print(f"[bold]Otomatis:[/] {', '.join(AUTO_TOOLS)}")
            console.print(f"[bold]Izin sesi:[/] {', '.join(sorted(ui.session_allow)) or '(belum ada)'}")
            rules = settings_rules(ui.repo)
            console.print("[bold]Aturan tersimpan:[/] " + ("\n  " + "\n  ".join(rules) if rules else "(belum ada)"))
            if rules:
                console.print("[dim]Mencabut aturan tersimpan: /permissions[/]")
    elif name == "/resume":
        if arg:  # /resume <session id>: dari sidebar riwayat di GUI, atau diketik langsung
            sid = arg
            if sid == ui.session_id:
                console.print("[dim]Percakapan itu sedang dibuka.[/]")
                sid = None
            elif sid not in {s.session_id for s in session_infos(ui.repo, 500)}:
                console.print(f"[yellow]Percakapan {rich_escape(clip(sid, 60))} tidak ada di folder ini.[/]")
                sid = None
        elif getattr(ui, "gui", False):
            sid = await ui.pick_session(exclude=ui.session_id)
        else:
            sid = pick_session(ui.repo, exclude=ui.session_id)
        if sid and confirm_drop_tasks(ui, "pindah percakapan"):
            return ("resume", sid)
    elif name == "/rewind":
        if not ui.checkpoints:
            console.print("[dim]Belum ada titik rewind di percakapan ini.[/]")
            return None
        recent = ui.checkpoints[-10:]
        if getattr(ui, "gui", False):
            pick = await ui.choose("Kembalikan file ke kondisi sebelum prompt:",
                                   [clip(oneline(label), 90) for _, label in reversed(recent)])
            ans = str(pick + 1) if pick is not None else ""
        else:
            console.print("[bold]Kembalikan file ke kondisi sebelum prompt:[/]")
            ans = choose_menu([f"[bold]{i:>2}[/] {rich_escape(clip(oneline(label), 90))}" for i, (_, label) in enumerate(reversed(recent), 1)],
                              "Pilih [dim](↑↓ lalu Enter, atau nomor · Esc batal)[/] › ").strip()
        if not (ans.isdigit() and 1 <= int(ans) <= len(recent)):
            return None
        idx = len(ui.checkpoints) - int(ans)
        uuid, label = ui.checkpoints[idx]
        try:
            await client.rewind_files(uuid)
        except Exception as e:
            console.print(f"[red]✗ Gagal rewind: {e}[/]")
            return None
        del ui.checkpoints[idx:]
        console.print(f"[green]✓ File dikembalikan ke kondisi sebelum:[/] {clip(oneline(label), 80)}")
        ui.pending_context.append(
            f'(Catatan: user memakai /rewind. Semua perubahan file sejak pesan "{clip(oneline(label), 120)}" '
            "sudah dibatalkan, jadi file kembali ke kondisi sebelum pesan itu.)"
        )
    elif name == "/diff":
        await diff_command(ui, arg)
    elif name == "/commit":
        await commit_command(ui, arg)
    elif name == "/pr":
        if arg.split()[:1] in (["watch"], ["pantau"]):
            await pr_watch_command(ui, arg.partition(" ")[2].strip())
        else:
            await pr_command(ui, arg)
    elif name == "/edit":
        return await edit_command(client, ui, arg)
    elif name == "/run":
        await run_action_command(ui, arg)
    elif name in ("/paralel", "/parallel"):
        await parallel_command(ui, arg)
    elif name == "/worktree":
        await worktree_command(ui, arg)
    elif name == "/limit":
        await limit_command(ui, arg)
    elif name == "/goal":
        # Dikerjakan Claude Code sendiri; kita cuma menandai jawaban apa yang ditunggu lalu meneruskannya
        # lewat run_turn biasa (spinner, Esc, label /rewind ikut jalan). Jawabannya diterjemahkan di on_goal_reply.
        word = arg.lower()
        if not arg:
            ui.goal_cmd, ui.goal_why = "status", None
        elif word in GOAL_CLEAR_WORDS:
            ui.goal_cmd, ui.goal_why = "clear", None
            if ui.auto_running():  # Claude Code mengantre perintah sampai giliran yang sedang jalan selesai
                ui.interrupt_auto()
                console.print("[dim]⏹ Giliran otomatis dihentikan dulu supaya /goal clear tidak mengantre di belakangnya.[/]")
        else:
            if ui.goal:
                console.print(f"[yellow]🎯 Goal sebelumnya akan diganti:[/] {rich_escape(ui.goal_cond(ui.goal.condition))} "
                              f"[dim]({ui.goal.stats(ui.cost_total)})[/]")
            if args.mode == "plan":
                console.print("[yellow]⚠ Mode plan: Claude tidak bisa mengedit file, jadi goal ini mungkin tidak pernah "
                              "terpenuhi (pemeriksa akan menolak terus sampai batasnya).[/]")
            elif args.mode in ("default", "acceptEdits"):
                what = "edit file & command" if args.mode == "default" else "command (Bash dll.)"
                console.print(f"[yellow]⚠ Mode {args.mode}: {what} yang belum diizinkan tetap ditanya dulu, jadi goal bisa "
                              "berhenti menunggu jawabanmu — jawab 2 (jangan tanya lagi) atau pakai --yolo kalau mau "
                              "lepas tangan.[/]")
            ui.goal_cmd, ui.goal_why = "set", None
        return "forward"
    elif name in ui.prompt.commands or (ui.repo / ".claude" / "commands" / f"{name[1:]}.md").exists():
        return "forward"  # /compact, /init, /review, perintah custom dari .claude/commands, skill, dll
    elif "/" in name[1:] or "\\" in name[1:]:
        return "prompt"  # path absolut (mis. file yang diseret ke terminal) di awal pesan: kirim sebagai pesan biasa
    else:
        console.print(f"[red]Perintah tidak dikenal: {rich_escape(name)}[/]. Ketik /help")
    return None


def goal_status_row(ui: UI) -> str:
    g = ui.goal
    if not g:
        return "(tidak ada)"
    row = f"{rich_escape(clip(oneline(g.condition), 80))} · {g.checks} cek"
    if g.paused:
        row += f" · ⏸ dijeda ({g.pause_cause})"
    return row + " · detail: /goal"


async def load_commands(client: ClaudeSDKClient, ui: UI) -> None:
    """Ambil daftar slash command dari Claude Code (bawaan + .claude/commands + skill) untuk Tab & /help."""
    try:
        info = await asyncio.wait_for(client.get_server_info(), 5) or {}
    except Exception:
        return
    for c in info.get("commands", []) or []:
        name = c.get("name") if isinstance(c, dict) else c
        if name:
            desc = c.get("description", "") if isinstance(c, dict) else ""
            ui.prompt.commands.setdefault("/" + str(name).lstrip("/"), desc)
    await load_models(client, ui, info.get("models"))


async def load_models(client: Any, ui: UI, models: Any) -> None:
    """Daftar model dari mesin Claude Code: alias -> id terbaru, keterangan + harga, level effort yang didukung.
    Kalau user memilih model lewat alias dan mesin memetakannya ke id yang lebih baru, model sesi ikut diganti."""
    changed = False
    for m in models or []:
        if not isinstance(m, dict):
            continue
        alias, rid = str(m.get("value") or "").lower(), str(m.get("resolvedModel") or "")
        if not alias or alias == "default" or not rid.startswith("claude-"):
            continue
        info = {"alias": alias, "desc": str(m.get("description") or ""),
                "efforts": [e for e in m.get("supportedEffortLevels") or [] if e in EFFORTS]}
        if MODEL_ALIASES.get(alias) != rid or MODEL_INFO.get(rid) != info:
            changed = True
        MODEL_ALIASES[alias] = rid
        MODEL_INFO[rid] = info
    alias = getattr(ui.args, "model_alias", None)
    want = MODEL_ALIASES.get(alias or "")
    if want and want != ui.args.model:  # alias (mis. "fable") sekarang menunjuk model yang lebih baru
        with contextlib.suppress(Exception):
            await client.set_model(want)
            console.print(f"[dim]✻ Model {alias} sekarang {want} (sebelumnya {ui.args.model}).[/]")
            ui.args.model = want
    if changed:
        ui.models_changed()


def build_options(ui: UI, resume_id: str | None = None, continue_last: bool = False) -> ClaudeAgentOptions:
    a = ui.args
    kwargs: dict[str, Any] = dict(
        cwd=str(ui.repo),
        max_buffer_size=a.buffer_mb * 1024 * 1024,
        model=a.model,
        system_prompt={"type": "preset", "preset": "claude_code"},
        setting_sources=["project", "local"],  # baca CLAUDE.md & .claude/settings*.json milik repo
        allowed_tools=AUTO_TOOLS,
        disallowed_tools=BLOCKED_TOOLS,
        permission_mode=a.mode,
        can_use_tool=ui.can_use_tool,
        thinking={"type": "adaptive", "display": "summarized"},
        # /rewind: simpan snapshot file + kirim balik uuid tiap prompt user
        enable_file_checkpointing=True,
        extra_args={"replay-user-messages": None},
        stderr=on_cli_stderr,
    )
    with contextlib.suppress(OSError):
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        kwargs["add_dirs"] = [str(UPLOAD_DIR)]  # lampiran (GUI, atau gambar yang ditempel di terminal) boleh dibaca Claude
    kwargs["add_dirs"] = [*kwargs.get("add_dirs", []), *ui.extra_dirs]  # /add-dir tetap berlaku saat menyambung ulang
    if getattr(ui, "gui", False):
        kwargs["include_partial_messages"] = True  # jawaban mengalir di browser saat ditulis
    if a.effort:
        kwargs["effort"] = a.effort
    if a.budget:
        kwargs["max_budget_usd"] = a.budget
    fork = getattr(ui, "fork_at", None)
    if resume_id and fork:  # /edit: cabang baru dari titik sebelum pesan yang diedit (percakapan aslinya utuh)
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
        return (
            f"Output tool terlalu besar untuk buffer ({buffer_mb} MB), mis. file/log yang sangat panjang.\n"
            "  Tips: jalankan ulang dengan --buffer-mb lebih besar, atau minta Claude membaca "
            "file per bagian / memotong output (mis. `| tail -200`)."
        )
    return text


def compose(ui: UI, prompt: str) -> str:
    """Gabungkan output '!command' / catatan yang tertunda + lampiran @file ke pesan user."""
    prompt = ui.expand_mentions(prompt)
    prompt = ui.expand_attachments(prompt, getattr(ui, "mention_files", None))
    if ui.pending_context:
        # Teks user tetap di depan supaya judul sesi (/resume) = apa yang user ketik.
        prompt += "\n\nKonteks tambahan dari user:\n" + "\n\n".join(ui.pending_context)
        ui.pending_context.clear()
    return prompt




async def limit_command(ui: UI, arg: str) -> None:
    """/limit · /limit otomatis|manual|tanya · /limit batal · /limit sekarang"""
    word = arg.strip().lower()
    task = ui.limit_task
    waiting = bool(ui.limit_at) and task is not None and not task.done()
    if not word:
        console.print(f"[bold]Kalau kena limit API:[/] {ui.limit_mode} [dim]({LIMIT_MODES[ui.limit_mode]})[/]")
        if waiting:
            console.print(f"[yellow]⏸ Menunggu {rich_escape(ui.limit_kind)} reset {fmt_clock(ui.limit_at)}[/] "
                          f"[dim]({fmt_dur(ui.limit_at - time.time())} lagi) · "
                          + ("lanjut otomatis saat reset" if ui.limit_auto else "dilanjutkan manual") + "[/]")
        for mode, desc in LIMIT_MODES.items():
            console.print(f"  [cyan]/limit {mode}[/] [dim]— {desc}[/]")
        console.print("  [cyan]/limit batal[/] [dim]— berhenti menunggu[/]   [cyan]/limit sekarang[/] [dim]— coba lanjutkan "
                      "sekarang juga[/]")
        return
    if word in LIMIT_ALIASES:
        mode = LIMIT_ALIASES[word]
        ui.limit_mode = mode
        save_pref("on_limit", mode)
        note = ""
        if waiting and mode != "tanya":
            ui.limit_auto = mode == "otomatis"
            note = (f" · Claude lanjut otomatis saat reset ({fmt_clock(ui.limit_at)})" if ui.limit_auto
                    else " · kamu diberi tahu saat reset")
        console.print(f"[green]✓ Kalau kena limit: {LIMIT_MODES[mode]}[/][dim]{note} · tersimpan untuk sesi berikutnya[/]")
        return
    if word in ("batal", "stop", "off", "cancel"):
        if not waiting:
            console.print("[dim]Tidak sedang menunggu limit reset.[/]")
            return
        task.cancel()  # type: ignore[union-attr]
        ui.limit_task, ui.limit_at, ui.limit_auto = None, 0.0, False
        console.print("[dim]Berhenti menunggu limit reset. Ketik 'lanjutkan' kapan saja untuk mencoba lagi.[/]")
        return
    if word in ("sekarang", "now", "lanjut"):
        if waiting:
            task.cancel()  # type: ignore[union-attr]
            ui.limit_task, ui.limit_at, ui.limit_auto = None, 0.0, False
        if ui.busy():
            console.print("[dim]Claude sedang bekerja; tidak perlu dilanjutkan.[/]")
            return
        ui.prompt.queue.append(LIMIT_CONTINUE)
        ui.prompt.drain()
        return
    console.print("[yellow]Pilihan /limit:[/] otomatis · manual · tanya · batal · sekarang")
