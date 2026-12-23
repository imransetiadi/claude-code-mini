# ---------- perintah tambahan: /budget, /notify ----------
@command("/budget")
async def cmd_budget(client: Any, ui: UI, arg: str) -> Any:
    budget_command(ui, arg)


@command("/notify")
async def cmd_notify(client: Any, ui: UI, arg: str) -> Any:
    await asyncio.to_thread(notify_command, ui, arg)


# ---------- /search: cari di isi percakapan (bukan hanya judul) ----------
SEARCH_MAX_SESSIONS = 400  # percakapan terbaru yang diperiksa
SEARCH_MAX_HITS = 30


def session_file(sid: str) -> Path | None:
    """File transkrip sebuah percakapan (~/.claude/projects/<proyek>/<id>.jsonl), untuk saringan cepat."""
    if not re.fullmatch(r"[\w-]{8,80}", sid or ""):
        return None
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    with contextlib.suppress(OSError):
        return next(iter(base.glob(f"*/{sid}.jsonl")), None)
    return None


def session_texts(sid: str, directory: str | None) -> list[tuple[str, str]]:
    """[(peran, teks)] pesan yang terlihat di sebuah percakapan: ketikan user dan jawaban Claude, tanpa obrolan
    internal mesin dan tanpa isi tool."""
    out = []
    for m in saved_messages(sid, directory):
        if m.parent_tool_use_id or m.type not in ("user", "assistant"):
            continue
        text = _message_text(m)
        if not text.strip():
            continue
        if m.type == "user":
            if internal_user_text(text) or text.lstrip().startswith(COMPACT_PREFIX):
                continue
            text = visible_user_text(text)
        if text.strip():
            out.append((m.type, text))
    return out


def snippet(text: str, terms: list[str], width: int = 110) -> str:
    """Potongan satu baris di sekitar kata pertama yang cocok."""
    flat = oneline(text)
    low = flat.lower()
    at = min((i for i in (low.find(t) for t in terms) if i >= 0), default=0)
    start = max(at - width // 3, 0)
    cut = flat[start:start + width]
    return ("…" if start else "") + cut + ("…" if start + width < len(flat) else "")


def search_sessions(repo: Path, query: str, everywhere: bool = False, limit: int = SEARCH_MAX_HITS) -> list[dict[str, Any]]:
    """Percakapan yang isinya memuat semua kata di query (huruf besar/kecil diabaikan), terbaru dulu:
    [{id, title, when, ts, cwd, here, role, snippet, count}]. everywhere: semua folder proyek, bukan hanya folder ini."""
    terms = [t for t in query.lower().split() if t]
    if not terms or list_sessions is None:
        return []
    try:
        infos = list(list_sessions(directory=None if everywhere else str(repo), limit=SEARCH_MAX_SESSIONS))
    except Exception:
        return []
    ascii_terms = [t for t in terms if t.isascii() and '"' not in t and "\\" not in t]
    hits: list[dict[str, Any]] = []
    here = str(repo)
    for s in infos:
        f = session_file(s.session_id)
        title = session_title(s)
        if f is not None and ascii_terms:  # saringan cepat pada file mentah sebelum transkripnya diurai
            try:
                raw = f.read_text(encoding="utf-8", errors="replace").lower()
            except OSError:
                raw = ""
            if raw and not all(t in raw or t in title.lower() for t in ascii_terms):
                continue
        cwd = str(getattr(s, "cwd", "") or "") or here
        try:
            texts = session_texts(s.session_id, cwd if everywhere else here)
        except Exception:
            continue
        whole = (title + "\n" + "\n".join(t for _, t in texts)).lower()
        if not all(t in whole for t in terms):
            continue
        matching = [(role, t) for role, t in texts if any(x in t.lower() for x in terms)]
        role, text = max(matching, key=lambda m: sum(x in m[1].lower() for x in terms), default=("title", title))  # most of the words, then the first
        hits.append({"id": s.session_id, "title": clip(title, 120), "when": ago(s.last_modified),
                     "ts": epoch_seconds(s.last_modified), "cwd": cwd, "here": Path(cwd) == repo or not everywhere,
                     "role": role, "snippet": snippet(text, terms), "count": len(matching)})
        if len(hits) >= limit:
            break
    return hits


SEARCH_ALL_WORDS = {"--all", "-a", "--semua"}


async def search_command(ui: UI, arg: str) -> None:
    """/search <kata> · /search --all <kata> (semua folder proyek)"""
    words = arg.split()
    everywhere = bool(words) and words[0].lower() in SEARCH_ALL_WORDS
    query = " ".join(words[1:] if everywhere else words)
    if not query:
        console.print(T("[yellow]What should I look for?[/] e.g. /search login timeout · /search --all login (every project folder)",
                        "[yellow]Cari apa?[/] mis. /search login timeout · /search --all login (semua folder proyek)"))
        return
    hits = await asyncio.to_thread(search_sessions, ui.repo, query, everywhere)
    scope = T("every project folder", "semua folder proyek") if everywhere else T("this folder", "folder ini")
    if not hits:
        console.print(T(f"[dim]No conversation in {scope} mentions[/] {rich_escape(query)}[dim].[/]"
                        + ("" if everywhere else " [dim]Try /search --all …[/]"),
                        f"[dim]Tidak ada percakapan di {scope} yang memuat[/] {rich_escape(query)}[dim].[/]"
                        + ("" if everywhere else " [dim]Coba /search --all …[/]")))
        return
    console.print(T(f"[bold]Conversations that mention[/] {rich_escape(query)} [dim]({scope}, newest first)[/]",
                    f"[bold]Percakapan yang memuat[/] {rich_escape(query)} [dim]({scope}, terbaru dulu)[/]"))
    for i, h in enumerate(hits, 1):
        who = {"user": T("you", "kamu"), "assistant": "Claude"}.get(h["role"], T("title", "judul"))
        more = T(f" · {h['count']} messages", f" · {h['count']} pesan") if h["count"] > 1 else ""
        where = "" if h["here"] else f" · 📂 {rich_escape(h['cwd'])}"
        console.print(f"  [bold]{i:>2}[/] {rich_escape(h['title'])} [dim]· {h['when']}{more}{where}[/]")
        console.print(f"     [dim]{who}:[/] {rich_escape(h['snippet'])}", soft_wrap=True)
        if h["here"]:
            console.print(f"     [dim]/resume {h['id']}[/]")
        else:
            console.print(f"     [dim]{self_command()} {quote_arg(h['cwd'])} --resume {h['id']}[/]", soft_wrap=True)
    if len(hits) >= SEARCH_MAX_HITS:
        console.print(T(f"[dim]Showing the first {SEARCH_MAX_HITS}; add a word to narrow it.[/]",
                        f"[dim]Menampilkan {SEARCH_MAX_HITS} pertama; tambah kata untuk mempersempit.[/]"))


@command("/search")
async def cmd_search(client: Any, ui: UI, arg: str) -> Any:
    await search_command(ui, arg)


# ---------- /prompts: prompt awal proyek (.claude-code-mini.json) dan prompt simpanan sendiri ----------
def project_config(repo: Path) -> tuple[dict[str, Any], str]:
    """Isi .claude-code-mini.json (atau t3.json) di folder ini / root repo-nya, dan nama filenya; ({}, "") kalau tidak ada."""
    roots = [repo]
    top = git_toplevel(repo) if shutil.which("git") else None
    if top is not None and top != repo:
        roots.append(top)
    for root in roots:
        for fname in ACTION_FILES:
            f = root / fname
            if f.is_file():
                with contextlib.suppress(OSError, ValueError):
                    data = json.loads(f.read_text(encoding="utf-8-sig"))
                    if isinstance(data, dict):
                        return data, fname
    return {}, ""


def load_prompts(repo: Path) -> list[dict[str, str]]:
    """Prompt siap pakai: dari proyek ("prompts" di .claude-code-mini.json: [{"name", "prompt", "description"}] atau
    {"nama": "prompt"}), lalu simpanan sendiri (/prompts save). [{name, prompt, description, source}]"""
    out: list[dict[str, str]] = []
    data, fname = project_config(repo)
    raw = data.get("prompts")
    if isinstance(raw, dict):
        raw = [{"name": k, "prompt": v} for k, v in raw.items()]
    for p in raw if isinstance(raw, list) else []:
        if isinstance(p, dict) and str(p.get("name") or "").strip() and str(p.get("prompt") or "").strip():
            out.append({"name": oneline(str(p["name"]))[:60], "prompt": str(p["prompt"])[:8000],
                        "description": oneline(str(p.get("description") or ""))[:120], "source": fname})
    saved = load_prefs().get("prompts")
    for name, text in (saved.items() if isinstance(saved, dict) else []):
        if str(name).strip() and str(text).strip():
            out.append({"name": oneline(str(name))[:60], "prompt": str(text)[:8000], "description": "", "source": "saved"})
    return out[:40]


def find_prompt(items: list[dict[str, str]], arg: str) -> dict[str, str] | None:
    if arg.isdigit() and 1 <= int(arg) <= len(items):
        return items[int(arg) - 1]
    low = arg.lower()
    return (next((p for p in items if p["name"].lower() == low), None)
            or next((p for p in items if slugify(p["name"]) == slugify(arg)), None))


def prompts_command(ui: UI, arg: str) -> Any:
    """/prompts · /prompts <nama|nomor> (kirim) · /prompts save <nama>: <teks> · /prompts remove <nama>"""
    word, _, rest = arg.strip().partition(" ")
    low = word.lower()
    saved = load_prefs().get("prompts")
    saved = dict(saved) if isinstance(saved, dict) else {}
    if low in ("save", "simpan", "add"):
        name, sep, text = rest.partition(":")
        name, text = oneline(name)[:60], text.strip()
        if not sep or not name or not text:
            console.print(T("[yellow]Usage: /prompts save <name>: <the prompt text>[/]",
                            "[yellow]Cara pakai: /prompts save <nama>: <teks prompt>[/]"))
            return None
        saved[name] = text[:8000]
        save_pref("prompts", saved)
        console.print(T(f"[green]✓ Prompt saved:[/] {rich_escape(name)} [dim](send it with /prompts {rich_escape(name)})[/]",
                        f"[green]✓ Prompt disimpan:[/] {rich_escape(name)} [dim](kirim dengan /prompts {rich_escape(name)})[/]"))
        return None
    if low in ("remove", "rm", "hapus", "delete"):
        key = next((k for k in saved if k.lower() == rest.strip().lower()), None)
        if key is None:
            console.print(T(f"[yellow]No saved prompt named {rich_escape(rest.strip() or '?')}.[/] [dim](prompts from the "
                            "project file are edited in that file)[/]",
                            f"[yellow]Tidak ada prompt simpanan bernama {rich_escape(rest.strip() or '?')}.[/] [dim](prompt dari "
                            "file proyek diubah di file itu)[/]"))
            return None
        del saved[key]
        save_pref("prompts", saved)
        console.print(T(f"[green]✓ Prompt removed:[/] {rich_escape(key)}", f"[green]✓ Prompt dihapus:[/] {rich_escape(key)}"))
        return None
    items = load_prompts(ui.repo)
    if not arg.strip():
        if not items:
            console.print(T("No ready-made prompts yet.", "Belum ada prompt siap pakai."))
        else:
            console.print(T("[bold]Ready-made prompts:[/]", "[bold]Prompt siap pakai:[/]"))
            for i, p in enumerate(items, 1):
                src = T("saved", "simpanan") if p["source"] == "saved" else p["source"]
                console.print(f"  [bold]{i:>2}[/] [cyan]{rich_escape(p['name'])}[/]  [dim]{rich_escape(clip(oneline(p['description'] or p['prompt']), 80))} · {rich_escape(src)}[/]")
        console.print(T('[dim]Send one: /prompts <name or number> · save your own: /prompts save <name>: <text> · for the whole '
                        'team: "prompts": [{"name": "Release checklist", "prompt": "…"}] in .claude-code-mini.json (they also '
                        "appear on the GUI's start page)[/]",
                        '[dim]Kirim: /prompts <nama atau nomor> · simpan punyamu: /prompts save <nama>: <teks> · untuk satu tim: '
                        '"prompts": [{"name": "Checklist rilis", "prompt": "…"}] di .claude-code-mini.json (ikut tampil di '
                        "halaman awal GUI)[/]"))
        return None
    p = find_prompt(items, arg.strip())
    if p is None:
        console.print(T(f"[yellow]No prompt named {rich_escape(arg.strip())}.[/] Type /prompts for the list.",
                        f"[yellow]Tidak ada prompt bernama {rich_escape(arg.strip())}.[/] Ketik /prompts untuk daftarnya."))
        return None
    console.print(f"[dim]▶ {rich_escape(p['name'])}[/]")
    return ("send", p["prompt"])


@command("/prompts")
async def cmd_prompts(client: Any, ui: UI, arg: str) -> Any:
    return prompts_command(ui, arg)


# ---------- /mcp add · remove · on · off · reconnect ----------
MCP_FILE = ".mcp.json"


def mcp_read(repo: Path) -> dict[str, Any]:
    try:
        data = json.loads((repo / MCP_FILE).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {"mcpServers": {}}
    if not isinstance(data, dict):
        raise ValueError(T(f"{MCP_FILE} isn't a JSON object", f"{MCP_FILE} bukan objek JSON"))
    if not isinstance(data.get("mcpServers"), dict):
        data["mcpServers"] = {}
    return data


def mcp_write(repo: Path, data: dict[str, Any]) -> None:
    path = repo / MCP_FILE
    tmp = path.with_name(f".{path.name}.claude-code-mini.new")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def mcp_entry(spec: str) -> dict[str, Any] | None:
    """"https://…" -> server HTTP (…/sse -> SSE); selain itu baris perintah untuk server stdio. None kalau kosong."""
    spec = spec.strip()
    if not spec:
        return None
    if re.match(r"https?://", spec, re.I):
        if " " in spec:
            return None
        return {"type": "sse" if urllib.parse.urlsplit(spec).path.rstrip("/").endswith("/sse") else "http", "url": spec}
    try:
        parts = shlex.split(spec, posix=not WINDOWS)
    except ValueError:
        return None
    env = {}
    while parts and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", parts[0]):  # KEY=nilai di depan perintah -> env server
        k, _, v = parts.pop(0).partition("=")
        env[k] = v
    if not parts:
        return None
    return {"command": parts[0], "args": parts[1:], **({"env": env} if env else {})}


def mcp_add(repo: Path, name: str, spec: str) -> str:
    """Tambah / ganti satu server di .mcp.json. "" kalau berhasil, kalau tidak pesan salahnya."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        return T("the name may only have letters, digits, - and _", "nama hanya boleh huruf, angka, - dan _")
    entry = mcp_entry(spec)
    if entry is None:
        return T("give a URL (https://…) or the command that starts the server", "tulis URL (https://…) atau perintah yang menjalankan servernya")
    try:
        data = mcp_read(repo)
        data["mcpServers"][name] = entry
        mcp_write(repo, data)
    except (OSError, ValueError) as e:
        return str(e)
    return ""


def mcp_remove(repo: Path, name: str) -> str:
    try:
        data = mcp_read(repo)
        if name not in data["mcpServers"]:
            return T(f"{name} isn't in {MCP_FILE}", f"{name} tidak ada di {MCP_FILE}")
        del data["mcpServers"][name]
        mcp_write(repo, data)
    except (OSError, ValueError) as e:
        return str(e)
    return ""


async def mcp_toggle(client: Any, name: str, enabled: bool) -> str:
    fn = getattr(client, "toggle_mcp_server", None)
    if fn is None:
        return T("this SDK can't switch servers mid-session (update: claude-code-mini --update)",
                 "SDK ini belum bisa menyalakan/mematikan server di tengah sesi (update: claude-code-mini --update)")
    try:
        await asyncio.wait_for(fn(name, enabled), 20)
    except Exception as e:
        return clip(oneline(str(e) or type(e).__name__), 200)
    return ""


async def mcp_command(client: Any, ui: UI, arg: str) -> None:
    """/mcp · /mcp add <nama> <url | perintah…> · /mcp remove <nama> · /mcp off|on <nama> · /mcp reconnect <nama>"""
    word, _, rest = arg.strip().partition(" ")
    low, rest = word.lower(), rest.strip()
    reload_hint = T("[dim]It is loaded from the next conversation on: /clear, or restart claude-code-mini. Claude Code may ask "
                    "you once to trust the server.[/]",
                    "[dim]Server ini dimuat mulai percakapan berikutnya: /clear, atau mulai ulang claude-code-mini. Claude Code "
                    "bisa bertanya sekali apakah servernya dipercaya.[/]")
    if not low:
        await show_mcp(client)
        console.print(T("[dim]Manage: /mcp add <name> <url or command> · /mcp remove <name> · /mcp off <name> · /mcp on <name> "
                        "· /mcp reconnect <name>[/]",
                        "[dim]Kelola: /mcp add <nama> <url atau perintah> · /mcp remove <nama> · /mcp off <nama> · /mcp on <nama> "
                        "· /mcp reconnect <nama>[/]"))
        return
    if low in ("add", "tambah"):
        name, _, spec = rest.partition(" ")
        err = mcp_add(ui.repo, name, spec) if name else T("give a name and a URL or command", "tulis nama dan URL atau perintahnya")
        if err:
            console.print(T(f"[yellow]Not added: {rich_escape(err)}.[/] e.g. /mcp add docs https://example.com/mcp · "
                            "/mcp add files npx -y @modelcontextprotocol/server-filesystem .",
                            f"[yellow]Tidak ditambahkan: {rich_escape(err)}.[/] mis. /mcp add docs https://example.com/mcp · "
                            "/mcp add files npx -y @modelcontextprotocol/server-filesystem ."))
            return
        console.print(T(f"[green]✓ MCP server {rich_escape(name)} written to {MCP_FILE}.[/]",
                        f"[green]✓ Server MCP {rich_escape(name)} ditulis ke {MCP_FILE}.[/]"))
        console.print(reload_hint)
        return
    if low in ("remove", "rm", "hapus", "delete"):
        err = mcp_remove(ui.repo, rest) if rest else T("give its name", "sebutkan namanya")
        if err:
            console.print(T(f"[yellow]Not removed: {rich_escape(err)}.[/]", f"[yellow]Tidak dihapus: {rich_escape(err)}.[/]"))
            return
        await mcp_toggle(client, rest, False)  # stop it in this session too, where the engine allows
        console.print(T(f"[green]✓ MCP server {rich_escape(rest)} removed from {MCP_FILE}.[/]",
                        f"[green]✓ Server MCP {rich_escape(rest)} dihapus dari {MCP_FILE}.[/]"))
        return
    if low in ("on", "off", "enable", "disable", "nyala", "mati"):
        enabled = low in ("on", "enable", "nyala")
        err = await mcp_toggle(client, rest, enabled) if rest else T("give its name", "sebutkan namanya")
        if err:
            console.print(T(f"[red]✗ Couldn't switch it: {rich_escape(err)}[/]", f"[red]✗ Gagal mengubahnya: {rich_escape(err)}[/]"))
            return
        console.print(T(f"[green]✓ MCP server {rich_escape(rest)} is {'on' if enabled else 'off'}[/] [dim](this session)[/]",
                        f"[green]✓ Server MCP {rich_escape(rest)} {'dinyalakan' if enabled else 'dimatikan'}[/] [dim](sesi ini)[/]"))
        return
    if low in ("reconnect", "sambung"):
        fn = getattr(client, "reconnect_mcp_server", None)
        try:
            if fn is None or not rest:
                raise RuntimeError(T("give its name", "sebutkan namanya") if fn else T("not supported by this SDK", "belum didukung SDK ini"))
            await asyncio.wait_for(fn(rest), 30)
        except Exception as e:
            console.print(T(f"[red]✗ Couldn't reconnect: {rich_escape(clip(oneline(str(e) or type(e).__name__), 200))}[/]",
                            f"[red]✗ Gagal menyambung ulang: {rich_escape(clip(oneline(str(e) or type(e).__name__), 200))}[/]"))
            return
        console.print(T(f"[green]✓ Reconnected {rich_escape(rest)}.[/]", f"[green]✓ {rich_escape(rest)} disambung ulang.[/]"))
        return
    console.print(T("[yellow]Usage: /mcp · /mcp add <name> <url or command> · /mcp remove <name> · /mcp off|on <name> · "
                    "/mcp reconnect <name>[/]",
                    "[yellow]Cara pakai: /mcp · /mcp add <nama> <url atau perintah> · /mcp remove <nama> · /mcp off|on <nama> · "
                    "/mcp reconnect <nama>[/]"))


# ---------- /export nama.html: percakapan sebagai satu file HTML yang bisa dibuka di mana saja ----------
EXPORT_CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#1b1f24;--dim:#5b6470;--line:#e3e6ea;--card:#f6f7f9;--accent:#0b63ce;--you:#eaf2ff}
@media (prefers-color-scheme:dark){:root{--bg:#0d1017;--fg:#e6e9ee;--dim:#9aa3af;--line:#252b36;--card:#151a23;--accent:#7ab8ff;--you:#16233a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:820px;margin:0 auto;padding:32px 20px 64px}h1{font-size:1.5rem;line-height:1.3;margin:0 0 4px}
h1+p{color:var(--dim);font-size:.85rem;margin:0 0 28px}h2{font-size:.8rem;letter-spacing:.04em;text-transform:uppercase;color:var(--dim);
margin:28px 0 8px;padding-top:16px;border-top:1px solid var(--line)}h2.you{color:var(--accent)}
section.you{background:var(--you);border-radius:12px;padding:2px 16px;margin:0 0 4px}
pre{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 14px;overflow:auto;font-size:.85rem;line-height:1.5}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.88em}:not(pre)>code{background:var(--card);padding:1px 5px;border-radius:4px}
a{color:var(--accent)}table{border-collapse:collapse;display:block;overflow:auto}td,th{border:1px solid var(--line);padding:4px 10px}
blockquote{margin:0;padding-left:14px;border-left:3px solid var(--line);color:var(--dim)}ul{padding-left:22px}img{max-width:100%}
@media print{body{font-size:12pt}section.you{border:1px solid var(--line)}}
"""


def conversation_html(ui: UI, session_id: str) -> str:
    """Percakapan sebagai satu halaman HTML mandiri (tanpa script, tanpa file luar; terang/gelap mengikuti sistem)."""
    md = conversation_markdown(ui, session_id)
    title = md.splitlines()[0].lstrip("# ").strip() if md.strip() else ui.repo.name
    body = md_html(md)
    you = (T("🧑 You", "🧑 Kamu"), "🧑 You", "🧑 Kamu")
    parts = re.split(r"(?=<h2>)", body)
    out = []
    for part in parts:
        if any(part.startswith(f"<h2>{y}</h2>") for y in you):
            head, _, rest = part.partition("</h2>")
            part = head.replace("<h2>", '<h2 class="you">', 1) + "</h2>\n" + f'<section class="you">{rest}</section>\n'
        out.append(part)
    return ("<!doctype html>\n<html lang=\"" + LANG + "\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<meta name=\"generator\" content=\"claude-code-mini\">"
            f"<title>{htmllib.escape(title)}</title><style>{EXPORT_CSS}</style></head>\n<body><main>\n"
            + "".join(out) + "</main></body></html>\n")
