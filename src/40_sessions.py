# ---------- daftar & riwayat sesi lama ----------
def session_infos(repo: Path, limit: int = 40) -> list[Any]:
    """Percakapan di folder ini (terbaru dulu), tanpa mencetak apa pun: [] kalau SDK terlalu lama atau gagal dibaca."""
    if list_sessions is None:
        return []
    try:
        return list(list_sessions(directory=str(repo), limit=limit))
    except Exception:
        return []


def session_title(s: Any) -> str:
    return oneline(s.custom_title or s.summary or s.first_prompt or "(tanpa judul)")


def session_list(repo: Path, exclude: str | None = None) -> list[tuple[str, str]]:
    """Percakapan lama di folder ini: [(session id, keterangan satu baris)], terbaru dulu."""
    if list_sessions is None:
        console.print("[red]SDK terlalu lama untuk /resume. Jalankan: pip install -U claude-agent-sdk[/]")
        return []
    try:
        sessions = [s for s in list_sessions(directory=str(repo), limit=20) if s.session_id != exclude]
    except Exception as e:
        console.print(f"[red]Gagal membaca daftar sesi: {e}[/]")
        return []
    if not sessions:
        console.print("[dim]Belum ada percakapan lama di folder ini.[/]")
    out = []
    for s in sessions:
        branch = f"  ⎇ {s.git_branch}" if s.git_branch else ""
        out.append((s.session_id, f"{ago(s.last_modified)} · {clip(session_title(s), 70)}{branch}"))
    return out


def pick_session(repo: Path, exclude: str | None = None) -> str | None:
    sessions = session_list(repo, exclude)
    if not sessions:
        return None
    console.print("[bold]Percakapan lama di folder ini:[/]")
    lines = []
    for i, (_, label) in enumerate(sessions, 1):
        when, _, rest = label.partition(" · ")
        lines.append(f"[bold]{i:>2}[/] [dim]{when:>14}[/]  {rich_escape(rest)}")
    ans = choose_menu(lines, "Pilih [dim](↑↓ lalu Enter, atau nomor · Esc batal)[/] › ").strip()
    if ans.isdigit() and 1 <= int(ans) <= len(sessions):
        return sessions[int(ans) - 1][0]
    return None


# Pesan ber-role "user" yang bukan ketikan user: obrolan internal Claude Code (/goal, hook, perintah lokal) dan
# pembungkus seperti <command-name>, <system-reminder>, <local-command-stdout>, <task-notification>, <bash-input>.
# Tag HTML/JSX yang diketik user sendiri (<Button>, <div>) tidak punya tanda hubung di namanya, jadi tetap tampil.
INTERNAL_PREFIXES = ("Stop hook feedback:", "A session-scoped Stop hook is now active", "Goal check-in:", "Caveat:")
INTERNAL_TAG_RE = re.compile(r"<[a-z]+[-_][a-z0-9_-]*[ >]")
COMPACT_PREFIX = "This session is being continued from a previous conversation"


def internal_user_text(text: str) -> bool:
    t = text.lstrip()
    return t.startswith(INTERNAL_PREFIXES) or bool(INTERNAL_TAG_RE.match(t))


def visible_user_text(text: str) -> str:
    """Pesan user seperti yang diketiknya: tanpa isi file @mention dan konteks tambahan yang disisipkan compose()
    (daftar lampiran tetap ada; GUI menampilkannya sebagai gambar/label)."""
    text = text.split("\n\nKonteks tambahan dari user:\n", 1)[0]
    i = text.find("\n\nFile/folder yang disebut user dengan @")
    if i >= 0:
        j = text.find("\n\n" + ATT_HEAD, i)
        text = text[:i] + (text[j:] if j >= 0 else "")
    return text.strip()


def conversation_markdown(ui: UI, session_id: str) -> str:
    """Percakapan (dari file sesi Claude Code) sebagai Markdown: pesan user, jawaban Claude, dan tool yang dipakai."""
    msgs = get_session_messages(session_id, directory=str(ui.repo)) if get_session_messages else []
    title = next((session_title(x) for x in session_infos(ui.repo) if x.session_id == session_id), "") or ui.repo.name
    out = [f"# {title}", "",
           f"*Diekspor dari claude-code-mini · {datetime.now():%Y-%m-%d %H:%M} · folder `{ui.repo}` · "
           f"model {ui.args.model} · session `{session_id}`*", ""]
    names: dict[str, str] = {}
    last = ""
    for m in msgs:
        if m.parent_tool_use_id or m.type not in ("user", "assistant"):
            continue
        content = m.message.get("content") if isinstance(m.message, dict) else None
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else (content or [])
        for b in blocks:
            if not isinstance(b, dict):
                continue
            kind = b.get("type")
            if kind == "text" and (b.get("text") or "").strip():
                text = b["text"].strip()
                if m.type == "user" and internal_user_text(text):
                    continue
                if m.type == "user" and text.startswith(COMPACT_PREFIX):
                    # Percakapan pernah dipadatkan (/compact atau otomatis): file sesi hanya memuat ringkasannya,
                    # pesan-pesan sebelum itu tidak bisa diekspor.
                    out += ["## 🗜 Ringkasan percakapan sebelumnya", "",
                            "*Percakapan ini pernah dipadatkan (compact); pesan-pesan sebelum titik ini tidak tersimpan "
                            "utuh, yang ada hanya ringkasan berikut.*", "", text, ""]
                    last = ""
                    continue
                if m.type == "user":
                    text = visible_user_text(text)
                who = "## 🧑 Kamu" if m.type == "user" else "## ✻ Claude"
                if who != last:
                    out += [who, ""]
                    last = who
                out += [text, ""]
            elif kind == "tool_use" and m.type == "assistant":
                name, inp = b.get("name") or "", b.get("input") or {}
                names[b.get("id", "")] = name
                summary, _ = ui.describe_tool(name, inp)
                label = TOOL_LABEL.get(name, name)
                if last != "## ✻ Claude":
                    out += ["## ✻ Claude", ""]
                    last = "## ✻ Claude"
                out += [f"- 🔧 **{label}**" + (f" `{oneline(summary)}`" if summary else ""), ""]
            elif kind == "tool_result" and m.type == "user":
                tid = b.get("tool_use_id", "")
                name = names.get(tid, "")
                if name == "AskUserQuestion" and not b.get("is_error"):
                    val = b.get("content")
                    val = " ".join(x.get("text", "") for x in val if isinstance(x, dict)) if isinstance(val, list) else str(val or "")
                    pairs = re.findall(r'"([^"]+)"="([^"]*)"', val)  # 'User answered: "Q"="A", …' dari Claude Code
                    out += ([f"  - {q} → **{ans}**" for q, ans in pairs] if pairs else [f"  - Jawaban: {oneline(val)}"])
                    out.append("")
                elif b.get("is_error"):
                    val = b.get("content")
                    val = " ".join(x.get("text", "") for x in val if isinstance(x, dict)) if isinstance(val, list) else str(val or "")
                    out += [f"  - ✗ {clip(oneline(val), 300)}", ""]
    return "\n".join(out).rstrip() + "\n"


def export_conversation(ui: UI, arg: str) -> Path | None:
    """/export [file]: tulis percakapan ini ke file Markdown (bawaan: di folder proyek)."""
    if not ui.session_id:
        console.print("[yellow]Belum ada percakapan untuk diekspor.[/]")
        return None
    default = f"percakapan-{datetime.now():%Y%m%d-%H%M%S}.md"
    name = arg.strip().strip('"').strip("'")
    try:
        text = conversation_markdown(ui, ui.session_id)
        if "\n## " not in text:  # hanya kepala file: belum ada pesan yang bisa diekspor
            console.print("[yellow]Belum ada pesan di percakapan ini untuk diekspor.[/]")
            return None
        path = ui.abs_path(name) if name else ui.repo / default
        if name.endswith(("/", "\\")) or path.is_dir():  # tujuan berupa folder: nama file bawaan di dalamnya
            path = path / default
        elif path.suffix.lower() not in (".md", ".markdown", ".txt"):
            path = path.with_name(path.name + ".md")
        stem, n = path.stem, 1
        while path.exists():  # jangan menimpa file yang sudah ada (mis. /export README.md)
            n += 1
            path = path.with_name(f"{stem}-{n}{path.suffix}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except Exception as e:
        console.print(f"[red]✗ Gagal mengekspor: {rich_escape(str(e) or type(e).__name__)}[/]")
        return None
    shown = os.path.relpath(path, ui.repo) if path.is_relative_to(ui.repo) else str(path)
    console.print(f"[green]✓ Percakapan disimpan ke {rich_escape(shown)}[/] [dim]({len(text.splitlines())} baris)[/]")
    return path


def show_history(session_id: str, repo: Path, n: int = 6) -> None:
    if get_session_messages is None:
        return
    try:
        msgs = get_session_messages(session_id, directory=str(repo))
    except Exception:
        return
    rows = []
    for m in msgs:
        if m.parent_tool_use_id or m.type not in ("user", "assistant"):
            continue
        content = m.message.get("content") if isinstance(m.message, dict) else None
        if isinstance(content, list):
            content = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
        if isinstance(content, str) and content.strip() and not internal_user_text(content):  # obrolan /goal dilewati
            shown = visible_user_text(content) if m.type == "user" else content
            if shown and not shown.startswith(COMPACT_PREFIX):
                rows.append((m.type, oneline(shown)))
    if not rows:
        return
    console.print("[dim]─── percakapan sebelumnya ───[/]")
    for typ, text in rows[-n:]:
        if typ == "user":
            console.print(Text("› " + clip(text, 200), style="bold dim"))
        else:
            console.print(Text("  " + clip(text, 300), style="dim"))
    console.print("[dim]────────────────────────────[/]")


