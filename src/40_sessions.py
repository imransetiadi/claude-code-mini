# ---------- daftar & riwayat sesi lama ----------
def session_infos(repo: Path, limit: int | None = 40) -> list[Any]:
    """Percakapan di folder ini (terbaru dulu), tanpa mencetak apa pun: [] kalau SDK terlalu lama atau gagal dibaca."""
    if list_sessions is None:
        return []
    try:
        return list(list_sessions(directory=str(repo), limit=limit))
    except Exception:
        return []


def find_session(repo: Path, sid: str) -> Any:
    """One conversation of this folder by its id, however old it is; None when it isn't in this folder."""
    if get_session_info is None:  # older SDK: only the newest ones can be looked up
        return next((s for s in session_infos(repo, 500) if s.session_id == sid), None)
    try:
        return get_session_info(sid, directory=str(repo))
    except Exception:
        return None


def history_page(repo: Path, limit: int, pins: list[str]) -> tuple[list[Any], bool]:
    """The newest `limit` conversations of this folder (0 = all of them) plus every pinned one, however old it is, and
    whether there are older ones left to load."""
    infos = session_infos(repo, limit + 1 if limit else None)
    more = bool(limit) and len(infos) > limit
    if more:
        infos = infos[:limit]
        seen = {s.session_id for s in infos}
        infos += [s for s in (find_session(repo, sid) for sid in pins if sid not in seen) if s is not None]
    return infos, more


def session_title(s: Any) -> str:
    return oneline(s.custom_title or s.summary or s.first_prompt or T("(untitled)", "(tanpa judul)"))


def session_list(repo: Path, exclude: str | None = None, limit: int = 20) -> list[tuple[str, str]]:
    """Percakapan lama di folder ini: [(session id, keterangan satu baris)], terbaru dulu."""
    if list_sessions is None:
        console.print(T("[red]The SDK is too old for /resume. Run: pip install -U claude-agent-sdk[/]",
                        "[red]SDK terlalu lama untuk /resume. Jalankan: pip install -U claude-agent-sdk[/]"))
        return []
    try:
        sessions = [s for s in list_sessions(directory=str(repo), limit=limit) if s.session_id != exclude]
    except Exception as e:
        console.print(T(f"[red]Couldn't read the session list: {rich_escape(str(e))}[/]",
                        f"[red]Gagal membaca daftar sesi: {rich_escape(str(e))}[/]"))
        return []
    if not sessions:
        console.print(T("[dim]No earlier conversations in this folder yet.[/]",
                        "[dim]Belum ada percakapan lama di folder ini.[/]"))
    out = []
    for s in sessions:
        branch = f"  ⎇ {s.git_branch}" if s.git_branch else ""
        out.append((s.session_id, f"{ago(s.last_modified)} · {clip(session_title(s), 70)}{branch}"))
    return out


def pick_session(repo: Path, exclude: str | None = None) -> str | None:
    sessions = session_list(repo, exclude, 200 if arrow_menu_ok() else 20)  # the arrow menu scrolls, a printed list doesn't
    if not sessions:
        return None
    console.print(T("[bold]Earlier conversations in this folder:[/]", "[bold]Percakapan lama di folder ini:[/]"))
    lines = []
    for i, (_, label) in enumerate(sessions, 1):
        when, _, rest = label.partition(" · ")
        lines.append(f"[bold]{i:>2}[/] [dim]{when:>14}[/]  {rich_escape(rest)}")
    ans = choose_menu(lines, T("Choose [dim](↑↓ then Enter, or a number · Esc to cancel)[/] › ",
                               "Pilih [dim](↑↓ lalu Enter, atau nomor · Esc batal)[/] › ")).strip()
    if ans.isdigit() and 1 <= int(ans) <= len(sessions):
        return sessions[int(ans) - 1][0]
    return None


# Pesan ber-role "user" yang bukan ketikan user: obrolan internal Claude Code (/goal, hook, perintah lokal) dan
# pembungkus seperti <command-name>, <system-reminder>, <local-command-stdout>, <task-notification>, <bash-input>.
# Tag HTML/JSX yang diketik user sendiri (<Button>, <div>) tidak punya tanda hubung di namanya, jadi tetap tampil.
INTERNAL_PREFIXES = ("Stop hook feedback:", "A session-scoped Stop hook is now active", "Goal check-in:", "Caveat:")
INTERNAL_TAG_RE = re.compile(r"<[a-z]+[-_][a-z0-9_-]*[ >]")
COMPACT_PREFIX = "This session is being continued from a previous conversation"
# Teks yang disisipkan app ini sendiri ke pesan user (compose() / mention), ditulis dalam bahasa yang sedang aktif:
# pengenalnya menerima kedua bahasa.
EXTRA_CONTEXT_HEADS = ("\n\nAdditional context from the user:\n", "\n\nKonteks tambahan dari user:\n")
MENTION_HEADS = ("\n\nFiles/folders the user mentioned with @", "\n\nFile/folder yang disebut user dengan @")


def internal_user_text(text: str) -> bool:
    t = text.lstrip()
    return t.startswith(INTERNAL_PREFIXES) or bool(INTERNAL_TAG_RE.match(t))


def visible_user_text(text: str) -> str:
    """Pesan user seperti yang diketiknya: tanpa isi file @mention dan konteks tambahan yang disisipkan compose()
    (daftar lampiran tetap ada; GUI menampilkannya sebagai gambar/label)."""
    for head in EXTRA_CONTEXT_HEADS:
        text = text.split(head, 1)[0]
    i = min((k for k in (text.find(h) for h in MENTION_HEADS) if k >= 0), default=-1)
    if i >= 0:
        j = min((k for k in (text.find("\n\n" + h, i) for h in ATT_HEADS) if k >= 0), default=-1)
        text = text[:i] + (text[j:] if j >= 0 else "")
    return text.strip()


@dataclass
class FollowUp:
    """A message the user sent while Claude was working. The same fields as SessionMessage of the SDK."""
    uuid: str
    message: dict[str, Any]
    sent_as: str = ""  # the id it had on the page before Claude Code saved it
    type: str = "user"
    parent_tool_use_id: str | None = None


def follow_up(entry: dict[str, Any]) -> FollowUp | None:
    """A line of a conversation file -> the follow-up message in it, or None. Claude Code doesn't save a message that
    Claude read in the middle of its work as a message, but as an attachment "queued_command" (which also carries notices
    from background tasks and hooks)."""
    att = entry.get("attachment")
    if (entry.get("type") != "attachment" or not isinstance(att, dict) or att.get("type") != "queued_command"
            or att.get("commandMode", "prompt") != "prompt" or att.get("isMeta") or not is_ours(att.get("origin"))
            or entry.get("isSidechain") or not att.get("prompt")):
        return None
    return FollowUp(entry["uuid"], {"role": "user", "content": att["prompt"]}, att.get("source_uuid") or "")


def saved_messages(session_id: str, directory: str | None) -> list[Any]:
    """get_session_messages() of the SDK, plus the messages it leaves out: see follow_up()."""
    if get_session_messages is None:
        return []
    msgs = list(get_session_messages(session_id, directory=directory))
    file = session_file(session_id)
    try:
        raw = file.read_text(encoding="utf-8", errors="replace") if file is not None and msgs else ""
    except OSError:
        return msgs
    if '"queued_command"' not in raw:
        return msgs
    entries: dict[str, dict[str, Any]] = {}
    for line in raw.split("\n"):
        with contextlib.suppress(ValueError):
            e = json.loads(line)
            if isinstance(e, dict) and isinstance(e.get("uuid"), str):
                entries[e["uuid"]] = e
    shown = {m.uuid for m in msgs}
    placed: set[str] = set()

    def before(uuid: str | None) -> list[FollowUp]:  # the follow-ups between this entry and the message above it
        out = []
        while uuid and uuid in entries and uuid not in shown and uuid not in placed:
            placed.add(uuid)
            m = follow_up(entries[uuid])
            if m is not None:
                out.append(m)
            uuid = entries[uuid].get("parentUuid")
        return out[::-1]

    full = []
    for m in msgs:
        full += before(entries.get(m.uuid, {}).get("parentUuid"))
        full.append(m)
    # Claude was stopped before it answered: the last ones have no message below them
    after, tail = {msgs[-1].uuid}, []
    for uuid, e in entries.items():
        if e.get("parentUuid") in after and uuid not in shown:
            after.add(uuid)
            m = follow_up(e)
            if m is not None and uuid not in placed:
                tail.append(m)
    return full + tail


def conversation_markdown(ui: UI, session_id: str) -> str:
    """Percakapan (dari file sesi Claude Code) sebagai Markdown: pesan user, jawaban Claude, dan tool yang dipakai."""
    msgs = saved_messages(session_id, str(ui.repo))
    info = find_session(ui.repo, session_id)
    title = (session_title(info) if info else "") or ui.repo.name
    out = [f"# {title}", "",
           T(f"*Exported from claude-code-mini · {datetime.now():%Y-%m-%d %H:%M} · folder `{ui.repo}` · "
             f"model {ui.args.model} · session `{session_id}`*",
             f"*Diekspor dari claude-code-mini · {datetime.now():%Y-%m-%d %H:%M} · folder `{ui.repo}` · "
             f"model {ui.args.model} · session `{session_id}`*"), ""]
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
                    out += [T("## 🗜 Summary of the earlier conversation", "## 🗜 Ringkasan percakapan sebelumnya"), "",
                            T("*This conversation was compacted; messages before this point weren't kept in full, "
                              "only the summary below.*",
                              "*Percakapan ini pernah dipadatkan (compact); pesan-pesan sebelum titik ini tidak tersimpan "
                              "utuh, yang ada hanya ringkasan berikut.*"), "", text, ""]
                    last = ""
                    continue
                if m.type == "user":
                    text = visible_user_text(text)
                who = T("## 🧑 You", "## 🧑 Kamu") if m.type == "user" else "## ✻ Claude"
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
                    out += ([f"  - {q} → **{ans}**" for q, ans in pairs] if pairs
                            else [T(f"  - Answer: {oneline(val)}", f"  - Jawaban: {oneline(val)}")])
                    out.append("")
                elif b.get("is_error"):
                    val = b.get("content")
                    val = " ".join(x.get("text", "") for x in val if isinstance(x, dict)) if isinstance(val, list) else str(val or "")
                    out += [f"  - ✗ {clip(oneline(val), 300)}", ""]
    return "\n".join(out).rstrip() + "\n"


def export_conversation(ui: UI, arg: str) -> Path | None:
    """/export [file]: tulis percakapan ini ke file Markdown (bawaan: di folder proyek); nama berakhiran .html ->
    satu halaman HTML mandiri."""
    if not ui.session_id:
        console.print(T("[yellow]No conversation to export yet.[/]", "[yellow]Belum ada percakapan untuk diekspor.[/]"))
        return None
    default = T(f"conversation-{datetime.now():%Y%m%d-%H%M%S}.md", f"percakapan-{datetime.now():%Y%m%d-%H%M%S}.md")
    name = arg.strip().strip('"').strip("'")
    try:
        as_html = name.lower().endswith((".html", ".htm"))
        text = conversation_markdown(ui, ui.session_id)
        if "\n## " not in text:  # hanya kepala file: belum ada pesan yang bisa diekspor
            console.print(T("[yellow]No messages in this conversation to export yet.[/]",
                            "[yellow]Belum ada pesan di percakapan ini untuk diekspor.[/]"))
            return None
        path = ui.abs_path(name) if name else ui.repo / default
        if name.endswith(("/", "\\")) or path.is_dir():  # tujuan berupa folder: nama file bawaan di dalamnya
            path = path / default
        elif path.suffix.lower() not in (".md", ".markdown", ".txt", ".html", ".htm"):
            path = path.with_name(path.name + ".md")
        if as_html and path.suffix.lower() in (".html", ".htm"):  # one self-contained page: opens anywhere, prints well
            text = conversation_html(ui, ui.session_id)
        stem, n = path.stem, 1
        while path.exists():  # jangan menimpa file yang sudah ada (mis. /export README.md)
            n += 1
            path = path.with_name(f"{stem}-{n}{path.suffix}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except Exception as e:
        console.print(T(f"[red]✗ Export failed: {rich_escape(str(e) or type(e).__name__)}[/]",
                        f"[red]✗ Gagal mengekspor: {rich_escape(str(e) or type(e).__name__)}[/]"))
        return None
    shown = os.path.relpath(path, ui.repo) if path.is_relative_to(ui.repo) else str(path)
    console.print(T(f"[green]✓ Conversation saved to {rich_escape(shown)}[/] [dim]({len(text.splitlines())} lines)[/]",
                    f"[green]✓ Percakapan disimpan ke {rich_escape(shown)}[/] [dim]({len(text.splitlines())} baris)[/]"))
    return path


def show_history(session_id: str, repo: Path, n: int = 6) -> None:
    try:
        msgs = saved_messages(session_id, str(repo))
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
    console.print(T("[dim]─── earlier conversation ───[/]", "[dim]─── percakapan sebelumnya ───[/]"))
    for typ, text in rows[-n:]:
        if typ == "user":
            console.print(Text("› " + clip(text, 200), style="bold dim"))
        else:
            console.print(Text("  " + clip(text, 300), style="dim"))
    console.print("[dim]────────────────────────────[/]")


