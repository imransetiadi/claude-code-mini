# ---------- Git: perubahan per giliran, /diff, /commit, /pr, worktree, aksi proyek ----------
# Diadopsi dari alur T3 Code (github.com/pingdotgg/t3code): tiap giliran punya diff sendiri, perubahan bisa
# di-review lalu di-commit / dibuatkan PR dengan pesan yang ditulis Claude, sesi bisa jalan di worktree terpisah,
# dan script proyek (setup/dev/test) bisa dijalankan dari chat.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # hash pohon kosong git (repo tanpa commit)
DIFF_MAX_BYTES = 400_000  # teks diff yang diambil sekali jalan (terminal & GUI)
DIFF_SHOW_LINES = 400  # baris diff yang dicetak di terminal per /diff
SNAPSHOT_SLOW = 3.0  # detik: snapshot sebelum giliran selambat ini -> pelacakan per giliran dimatikan untuk sesi itu
@localized
def _diff_views_texts() -> None:
    global DIFF_VIEWS
    DIFF_VIEWS = {"turn": T("last turn", "giliran terakhir"), "uncommitted": T("uncommitted", "belum masuk commit"),
                  "branch": T("whole branch", "seluruh branch")}



DIFF_VIEW_WORDS = {"turn": "turn", "giliran": "turn", "last": "turn", "terakhir": "turn",
                   "uncommitted": "uncommitted", "kerja": "uncommitted", "wip": "uncommitted",
                   "branch": "branch", "cabang": "branch", "pr": "branch"}
ACTION_FILES = (".codeboy.json", ".claude-code-mini.json", "t3.json")  # t3.json: format "scripts" T3 Code juga dibaca
WORKTREE_DIR = DATA_DIR / "worktrees"
COMMIT_SYSTEM = ("You write git commit messages. Reply with ONLY the commit message, no code fences and no commentary: "
                 "a subject line of at most 72 characters in the imperative mood, then (only if useful) a blank line "
                 "and a short body. Follow the language and conventions of the recent commits you are shown.")
PR_SYSTEM = ("You write GitHub pull request descriptions. Reply with ONLY: the PR title on the first line (at most 70 "
             "characters, no prefix like 'Title:'), a blank line, then a concise Markdown body with a '## Summary' "
             "section of bullet points and, when tests are visible, a '## Testing' section. Follow the language of "
             "the commit messages you are shown.")


def turn_diff_enabled() -> bool:
    return not os.environ.get("CCMINI_NO_TURN_DIFF") and shutil.which("git") is not None


def git_run(repo: Path, *args: str, env: dict[str, str] | None = None, timeout: float = 30,
            stdin: str | None = None) -> subprocess.CompletedProcess:
    full_env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", **(env or {})}
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=full_env, timeout=timeout, input=stdin,
                          stdin=None if stdin is not None else subprocess.DEVNULL)


def git_bytes(repo: Path, *args: str, stdin: bytes | None = None, timeout: float = 60) -> subprocess.CompletedProcess:
    """git dengan stdin/stdout sebagai byte apa adanya, untuk patch: mode teks mengubah akhir baris di Windows
    (\\n -> \\r\\n saat menulis ke stdin), dan patch yang begitu tidak lagi cocok dengan filenya."""
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, env=env, timeout=timeout, input=stdin,
                          stdin=None if stdin is not None else subprocess.DEVNULL)


def git_out(repo: Path, *args: str, **kw: Any) -> str | None:
    """stdout git kalau berhasil, None kalau gagal / git tidak ada / kelamaan."""
    try:
        r = git_run(repo, *args, **kw)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return r.stdout if r.returncode == 0 else None


def git_toplevel(repo: Path) -> Path | None:
    if not shutil.which("git"):
        return None
    out = git_out(repo, "rev-parse", "--show-toplevel", timeout=10)
    return Path(out.strip()) if out and out.strip() else None


def git_head(repo: Path) -> str | None:
    out = git_out(repo, "rev-parse", "--verify", "-q", "HEAD^{commit}", timeout=10)
    return out.strip() if out and out.strip() else None


def git_snapshot(repo: Path) -> str | None:
    """Hash pohon (tree) dari isi folder kerja sekarang, termasuk file baru yang belum di-add (mengikuti .gitignore).
    Memakai salinan index sementara: index, staging, dan riwayat commit user tidak disentuh."""
    try:
        gdir = git_out(repo, "rev-parse", "--absolute-git-dir", timeout=10)
        top = git_toplevel(repo)
        if not gdir or top is None:
            return None
        import tempfile
        with tempfile.TemporaryDirectory(prefix="ccmini-idx-") as td:
            tmp = Path(td) / "index"
            real = Path(gdir.strip()) / "index"
            if real.is_file():
                # info stat ikut tersalin -> file yang tidak berubah tidak di-hash ulang. copy2: waktu ubah index ikut
                # disalin, karena dari situ git tahu entri mana yang harus dicek isinya (edit berukuran sama di detik
                # yang sama dengan commit terakhir); dengan waktu baru, edit seperti itu terlewat
                shutil.copy2(real, tmp)
            env = {"GIT_INDEX_FILE": str(tmp)}
            if git_out(top, "add", "-A", "--ignore-errors", env=env, timeout=30) is None:
                return None
            out = git_out(top, "write-tree", env=env, timeout=30)
            return out.strip() if out and out.strip() else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def git_numstat(repo: Path, a: str, b: str, paths: list[str] | tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """File yang berbeda antara dua pohon/commit: [{"path", "status", "add", "del"}] (biner: add/del = 0)."""
    top = git_toplevel(repo) or repo
    spec = ["--", *paths] if paths else []
    num = git_out(top, "diff", "--numstat", "-z", "--no-renames", "--no-ext-diff", a, b, *spec)
    st = git_out(top, "diff", "--name-status", "-z", "--no-renames", "--no-ext-diff", a, b, *spec)
    if num is None or st is None:
        return []
    status: dict[str, str] = {}
    parts = st.split("\0")
    for i in range(0, len(parts) - 1, 2):
        status[parts[i + 1]] = parts[i][:1]
    files = []
    for rec in num.split("\0"):
        bits = rec.split("\t", 2)
        if len(bits) != 3:
            continue
        add, dele, path = bits
        files.append({"path": path, "status": status.get(path, "M"), "add": int(add) if add.isdigit() else 0,
                      "del": int(dele) if dele.isdigit() else 0, "binary": add == "-"})
    return files


def git_diff_text(repo: Path, a: str, b: str, paths: list[str] | tuple[str, ...] = (),
                  max_bytes: int = DIFF_MAX_BYTES) -> tuple[str, bool]:
    """(teks unified diff, dipotong?)"""
    top = git_toplevel(repo) or repo
    out = git_out(top, "diff", "--no-color", "--no-ext-diff", "--no-renames", a, b, *(["--", *paths] if paths else []))
    out = out or ""
    if len(out) > max_bytes:
        return out[:max_bytes].rsplit("\n", 1)[0], True
    return out, False


def git_default_base(repo: Path) -> str | None:
    """Branch dasar untuk perbandingan seluruh branch / PR: origin/HEAD, lalu main/master (remote dulu)."""
    out = git_out(repo, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", timeout=10)
    cands = ([out.strip()] if out and out.strip() else []) + ["origin/main", "origin/master", "main", "master"]
    for ref in cands:
        if git_out(repo, "rev-parse", "--verify", "-q", ref + "^{commit}", timeout=10):
            return ref
    return None


def git_status_info(repo: Path) -> dict[str, Any]:
    out = git_out(repo, "status", "--porcelain=v1", "--branch", "--untracked-files=normal", timeout=15)
    if out is None:
        return {}
    lines = out.splitlines()
    head = lines[0][3:] if lines and lines[0].startswith("## ") else ""
    branch = head.split("...", 1)[0].split(" [", 1)[0]
    if branch.startswith("No commits yet on "):
        branch = branch[len("No commits yet on "):]
    if branch.startswith("HEAD (no branch)"):
        sha = git_out(repo, "rev-parse", "--short", "HEAD", timeout=10)
        branch = "HEAD " + (sha.strip() if sha else "?")
    ahead = re.search(r"ahead (\d+)", head)
    behind = re.search(r"behind (\d+)", head)
    return {"branch": branch, "dirty": sum(1 for x in lines[1:] if x.strip()),
            "ahead": int(ahead.group(1)) if ahead else 0, "behind": int(behind.group(1)) if behind else 0,
            "upstream": "..." in head}


def git_badge_text(info: dict[str, Any]) -> str:
    if not info.get("branch"):
        return ""
    s = f"⎇ {info['branch']}"
    if info.get("dirty"):
        s += f" ±{info['dirty']}"
    if info.get("ahead"):
        s += f" ↑{info['ahead']}"
    if info.get("behind"):
        s += f" ↓{info['behind']}"
    return s


def changes_refs(ui: UI, view: str) -> tuple[str, str, str] | str:
    """(dari, ke, keterangan) untuk satu tampilan perubahan, atau pesan kenapa tidak bisa."""
    repo = ui.repo
    if ui.git_root() is None:
        return T("This folder isn't a git repo (run `git init` first).",
                 "Folder ini bukan repo git (jalankan `git init` dulu).")
    if view == "turn":
        if not ui.last_turn:
            return (T("No turn has changed files in this session yet.", "Belum ada giliran yang mengubah file di sesi ini.")
                    + (T(" (tracking is off: CCMINI_NO_TURN_DIFF)", " (pelacakan dimatikan: CCMINI_NO_TURN_DIFF)")
                       if not turn_diff_enabled() else ""))
        a, b, label = ui.last_turn
        return a, b, T(f'last turn · "{clip(oneline(label), 50)}"', f'giliran terakhir · "{clip(oneline(label), 50)}"')
    now = git_snapshot(repo)
    if not now:
        return T("git can't read the folder contents (check `git status`).",
                 "Isi folder tidak bisa dibaca git (cek `git status`).")
    head = git_head(repo)
    if view == "branch":
        base = git_default_base(repo)
        mb = git_out(repo, "merge-base", "HEAD", base, timeout=10) if base and head else None
        if mb and mb.strip():
            return mb.strip(), now, T(f"whole branch vs {base}", f"seluruh branch vs {base}")
    return head or EMPTY_TREE, now, (T("uncommitted", "belum masuk commit")
                                     + (T(" (no commits yet)", " (belum ada commit)") if not head else ""))


def collect_changes(ui: UI, view: str, paths: list[str] | tuple[str, ...] = (), with_diff: bool = True) -> dict[str, Any]:
    """Data perubahan untuk terminal (/diff) dan panel Perubahan di GUI."""
    view = view if view in DIFF_VIEWS else "uncommitted"
    refs = changes_refs(ui, view)
    info = git_status_info(ui.repo) if ui.git_root() is not None else {}
    if isinstance(refs, str):
        return {"ok": False, "error": refs, "view": view, "branch": info.get("branch", "")}
    a, b, label = refs
    files = git_numstat(ui.repo, a, b, paths)
    data: dict[str, Any] = {"ok": True, "view": view, "label": label, "files": files, "branch": info.get("branch", ""),
                            "add": sum(f["add"] for f in files), "del": sum(f["del"] for f in files)}
    if with_diff and files:
        data["diff"], data["truncated"] = git_diff_text(ui.repo, a, b, paths)
    return data


async def record_turn_changes(ui: UI, before: str, label: str) -> None:
    try:
        after = await asyncio.to_thread(git_snapshot, ui.repo)
        if not after or after == before:
            return
        files = await asyncio.to_thread(git_numstat, ui.repo, before, after)
        if not files:
            return
        ui.last_turn = (before, after, label)
        ui.git_badge(force=True)
        await ui.show_turn_changes(files)
    except Exception:
        pass  # ringkasan perubahan cuma pelengkap: jangan pernah mengganggu giliran


def diff_lines(text: str) -> list[Text]:
    out, in_hunk = [], False  # kepala file hanya ada sebelum @@ pertama: "--- x" di dalam hunk = baris "-- x" yang dihapus
    for line in text.splitlines():
        if line.startswith("diff --git"):
            in_hunk = False
            out.append(Text(line, style="bold"))
        elif line.startswith("@@"):
            in_hunk = True
            out.append(Text(line, style="cyan"))
        elif not in_hunk:
            out.append(Text(line, style="dim"))
        elif line.startswith("+"):
            out.append(Text(line, style="green"))
        elif line.startswith("-"):
            out.append(Text(line, style="red"))
        else:
            out.append(Text(line))
    return out


STATUS_MARK = {"A": ("A", "green"), "D": ("D", "red"), "M": ("M", "yellow"), "T": ("T", "yellow")}


def print_changes(data: dict[str, Any], stat_only: bool = False) -> None:
    if not data.get("ok"):
        console.print(f"[yellow]{rich_escape(data.get('error') or T('Could not read the changes.', 'Tidak bisa membaca perubahan.'))}[/]")
        return
    files = data["files"]
    branch = f" · ⎇ {data['branch']}" if data.get("branch") else ""
    if not files:
        console.print(T(f"[dim]No changes ({rich_escape(data['label'])}){rich_escape(branch)}.[/]",
                        f"[dim]Tidak ada perubahan ({rich_escape(data['label'])}){rich_escape(branch)}.[/]"))
        return
    console.print(T(f"[bold]📝 Changes: {rich_escape(data['label'])}[/][dim]{rich_escape(branch)}[/] · "
                    f"{len(files)} {'file' if len(files) == 1 else 'files'} [green]+{data['add']}[/] [red]−{data['del']}[/]",
                    f"[bold]📝 Perubahan {rich_escape(data['label'])}[/][dim]{rich_escape(branch)}[/] · "
                    f"{len(files)} file [green]+{data['add']}[/] [red]−{data['del']}[/]"))
    for f in files:
        mark, color = STATUS_MARK.get(f["status"], (f["status"], "white"))
        nums = T("binary", "biner") if f.get("binary") else f"[green]+{f['add']}[/] [red]−{f['del']}[/]"
        console.print(f"  [{color}]{mark}[/] {rich_escape(f['path'])}  {nums}")
    if stat_only or not data.get("diff"):
        if not stat_only:
            console.print(T("[dim]  (binary changes only)[/]", "[dim]  (perubahan biner saja)[/]"))
        return
    lines = diff_lines(data["diff"])
    for line in lines[:DIFF_SHOW_LINES]:
        console.print(line, soft_wrap=True, highlight=False)
    if len(lines) > DIFF_SHOW_LINES or data.get("truncated"):
        console.print(T(f"[dim]… diff truncated ({len(lines)}+ lines) · narrow it with /diff <file>, "
                        "or view it in the GUI (Changes panel)[/]",
                        f"[dim]… diff dipotong ({len(lines)} baris+) · persempit dengan /diff <file>, "
                        "atau lihat di GUI (panel Perubahan)[/]"))


def parse_diff_arg(arg: str) -> tuple[str, list[str], bool]:
    """'/diff [turn|branch|uncommitted] [stat] [file…]' -> (view, paths, stat_only)."""
    view, paths, stat_only = "uncommitted", [], False
    for i, w in enumerate(arg.split()):
        lw = w.lower()
        if i == 0 and lw in DIFF_VIEW_WORDS:
            view = DIFF_VIEW_WORDS[lw]
        elif lw in ("stat", "--stat", "ringkas"):
            stat_only = True
        else:
            paths.append(w)
    return view, paths, stat_only


async def diff_command(ui: UI, arg: str) -> None:
    view, paths, stat_only = parse_diff_arg(arg)
    if getattr(ui, "gui", False) and not paths:
        ui.hub.emit("open_changes", {"view": view})  # GUI: diff lengkapnya di panel Perubahan (lebih enak dibaca)
        stat_only = True
    data = await asyncio.to_thread(collect_changes, ui, view, paths, not stat_only)
    print_changes(data, stat_only)


async def quick_text(ui: UI, prompt: str, system: str) -> str | None:
    """Satu jawaban teks singkat dari model kecil (Haiku), tanpa tool, di luar percakapan utama: untuk pesan commit
    dan deskripsi PR. Biayanya dicatat ke /cost dan total sesi."""
    from claude_agent_sdk import query
    model = MODEL_ALIASES["haiku"]
    opts = ClaudeAgentOptions(cwd=str(ui.repo), model=model, system_prompt=system, max_turns=1, tools=[],
                              setting_sources=[], permission_mode="default", stderr=on_cli_stderr)
    text, cost, failed, kind = "", 0.0, "", ""
    try:
        async for msg in query(prompt=prompt, options=opts):
            if isinstance(msg, SystemMessage) and msg.subtype == "init":
                source = (msg.data or {}).get("apiKeySource", "?")
                if source != "ANTHROPIC_API_KEY":
                    raise WrongAuthSource(source)
            elif isinstance(msg, AssistantMessage) and msg.error:
                kind = str(msg.error)  # the text comes again with the result
            elif isinstance(msg, AssistantMessage):
                text += "".join(b.text for b in msg.content if isinstance(b, TextBlock))
            elif isinstance(msg, ResultMessage):
                cost = msg.total_cost_usd or 0.0
                if msg.is_error:
                    failed = api_failure(msg.result or kind or msg.subtype, kind)
    except WrongAuthSource:
        raise
    except Exception as e:
        failed = failed or clip(oneline(str(e)), 200)
    if failed:
        text = ""
        console.print(T(f"[yellow]⚠ Claude couldn't write the text: {rich_escape(failed)}[/]",
                        f"[yellow]⚠ Claude tidak bisa menulis teksnya: {rich_escape(failed)}[/]"))
    if cost:
        ui.cost_base += cost
        log_cost(cost, model, ui.repo)
    text = re.sub(r"^```[a-z]*\n|\n```$", "", text.strip()).strip()
    return text or None


async def confirm_text(ui: UI, title: str, text: str, yes: str, edit_hint: str) -> str | None:
    """Tampilkan teks (pesan commit / PR) dan minta persetujuan. Return teks final, atau None kalau batal."""
    if getattr(ui, "gui", False):
        value, why = await ui.ask_web("choice", title, htmllib.escape(text),
                                      [("yes", yes), ("no", T("Edit the text…", "Ubah teksnya…")),
                                       ("cancel", T("Cancel", "Batal"))], reason=edit_hint)
        if value == "yes":
            return text
        if value == "no" and why.strip():
            return why.strip()
        return None
    console.print(Panel(Text(text), title=title, title_align="left", border_style="cyan"))
    ans = choose_menu([f"[bold]1[/] {yes}", T("[bold]2[/] Edit the text", "[bold]2[/] Ubah teksnya"),
                       T("[bold]3[/] Cancel", "[bold]3[/] Batal")],
                      T(f"[bold]{yes}?[/] [dim]\\[1/2/3, Enter=1 · e = edit · n = cancel][/] › ",
                        f"[bold]{yes}?[/] [dim]\\[1/2/3, Enter=1 · e = ubah · n = batal][/] › ")).strip().lower()
    if ans in ("", "1", "y", "ya", "yes"):
        return text
    if ans in ("2", "e", "edit", "ubah"):
        new = ask(f"{edit_hint} › ", raw=True)
        return new.strip() if new not in (CANCEL, "") and new.strip() else None
    return None


async def commit_command(ui: UI, arg: str) -> bool:
    """/commit [pesan]: commit semua perubahan (git add -A). Tanpa pesan: Claude (Haiku) menuliskannya dari diff."""
    repo = ui.repo
    if ui.git_root() is None:
        console.print(T("[yellow]This folder isn't a git repo.[/]", "[yellow]Folder ini bukan repo git.[/]"))
        return False
    porcelain = await asyncio.to_thread(git_out, repo, "status", "--porcelain")
    if not (porcelain or "").strip():
        console.print(T("[dim]Nothing to commit.[/]", "[dim]Tidak ada perubahan yang bisa masuk commit.[/]"))
        return False
    # panel Perubahan di GUI: hanya file yang dicentang (path relatif ke akar repo), sekali pakai
    only: list[str] = list(getattr(ui, "commit_only", None) or [])
    ui.commit_only = None  # type: ignore[attr-defined]
    data = await asyncio.to_thread(collect_changes, ui, "uncommitted", tuple(only), True)
    if only and not data.get("files"):
        console.print(T("[dim]The ticked files have no changes to commit.[/]", "[dim]File yang dicentang tidak punya perubahan untuk di-commit.[/]"))
        return False
    print_changes(data, stat_only=True)
    msg = arg.strip()
    if not msg:
        await ui.say(T("[dim]✻ Claude (Haiku) is writing the commit message…[/]",
                       "[dim]✻ Claude (Haiku) menulis pesan commit…[/]"))
        log = await asyncio.to_thread(git_out, repo, "log", "-12", "--format=%s") or T("(no commits yet)",
                                                                                         "(belum ada commit)")
        msg = await quick_text(ui, f"Recent commit subjects:\n{log}\n\nChanged files:\n"
                               + "\n".join(f"{f['status']} {f['path']} +{f['add']} -{f['del']}" for f in data.get("files", []))
                               + f"\n\nDiff:\n{clip(data.get('diff') or '', 60_000)}", COMMIT_SYSTEM) or ""
        if not msg:
            console.print(T("[dim]Write the message yourself: /commit <message>[/]",
                            "[dim]Tulis pesannya sendiri: /commit <pesan>[/]"))
            return False
        msg = await confirm_text(ui, T("Commit message", "Pesan commit"), msg, "Commit",
                                 T("New commit message", "Pesan commit baru")) or ""
        if not msg:
            console.print(T("[dim]Commit canceled.[/]", "[dim]Commit dibatalkan.[/]"))
            return False
    top = ui.git_root() or repo
    spec = ["--", *only] if only else []
    add = await asyncio.to_thread(git_run, top, "add", "-A", *spec)
    res = add if add.returncode else await asyncio.to_thread(git_run, top, "commit", "-F", "-", *(["--only", *spec] if only else []),
                                                             stdin=msg + "\n", timeout=120)
    ui.git_badge(force=True)
    if res.returncode:
        console.print(T(f"[red]✗ Commit failed:[/] {rich_escape(clip((res.stderr or res.stdout).strip(), 800))}",
                        f"[red]✗ Commit gagal:[/] {rich_escape(clip((res.stderr or res.stdout).strip(), 800))}"))
        return False
    sha = (await asyncio.to_thread(git_out, repo, "rev-parse", "--short", "HEAD") or "").strip()
    console.print(f"[green]✓ Commit {sha}[/] {rich_escape(clip(msg.splitlines()[0], 90))}")
    what = T(many(len(only), 'selected file'), f"{len(only)} file pilihan") if only else T("all changes", "semua perubahan")
    ui.pending_context.append(T(f"(Note: the user committed {what} as {sha}: {clip(msg.splitlines()[0], 120)})",
                                f"(Catatan: user meng-commit {what} sebagai {sha}: {clip(msg.splitlines()[0], 120)})"))
    return True


def slugify(text: str, limit: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:limit].rstrip("-") or time.strftime("%Y%m%d-%H%M")


def free_branch(repo: Path, name: str) -> str:
    """`name`, or name-2, name-3, … when that branch exists here or on origin: an earlier pull request with the same title
    leaves its branch behind."""
    refs = ((git_out(repo, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes/origin") or "")
            + (git_out(repo, "ls-remote", "--heads", "origin") or ""))
    taken = {b.lower() for b in re.findall(r"refs/(?:heads|remotes/origin)/(\S+)", refs)}
    free, n = name, 2
    while free.lower() in taken:
        free, n = f"{name}-{n}", n + 1
    return free


async def pr_command(ui: UI, arg: str) -> None:
    """/pr: (commit dulu kalau ada perubahan) -> branch baru kalau masih di branch utama -> push -> gh pr create.
    Semua langkah keluar (push, membuat PR) ditanyakan dulu."""
    repo = ui.repo
    if ui.git_root() is None:
        console.print(T("[yellow]This folder isn't a git repo.[/]", "[yellow]Folder ini bukan repo git.[/]"))
        return
    if not forge_ready(repo):
        return
    if not (await asyncio.to_thread(git_out, repo, "remote") or "").strip():
        console.print(T("[yellow]This repo has no remote yet. Create one first, e.g.:[/] gh repo create --source . --private --push",
                        "[yellow]Repo ini belum punya remote. Buat dulu, mis.:[/] gh repo create --source . --private --push"))
        return
    if (await asyncio.to_thread(git_out, repo, "status", "--porcelain") or "").strip():
        console.print(T("[cyan]There are uncommitted changes; committing first.[/]",
                        "[cyan]Ada perubahan yang belum masuk commit; commit dulu.[/]"))
        if not await commit_command(ui, ""):
            return
    base = await asyncio.to_thread(git_default_base, repo)
    if not base:
        console.print(T("[yellow]Base branch (main/master) not found.[/]", "[yellow]Branch dasar (main/master) tidak ditemukan.[/]"))
        return
    base_name = base.split("/", 1)[1] if base.startswith("origin/") else base
    info = await asyncio.to_thread(git_status_info, repo)
    branch = info.get("branch", "")
    if branch and branch != base_name and not branch.startswith("HEAD "):
        open_pr = await asyncio.to_thread(forge_open_pr, repo, branch)
        if open_pr:  # PR untuk branch ini sudah ada: cukup push commit barunya ke sana
            if not await ask_yes_no(ui, T(f"Branch {branch} already has an open pull request ({open_pr}). Push the new commits to it?",
                                          f"Branch {branch} sudah punya pull request terbuka ({open_pr}). Push commit baru ke sana?"),
                                    T("Yes, push", "Ya, push")):
                console.print(T("[dim]Push canceled.[/]", "[dim]Tidak jadi push.[/]"))
                return
            r = await asyncio.to_thread(git_run, repo, "push", "-u", "origin", branch, timeout=300)
            ui.git_badge(force=True)
            if r.returncode:
                console.print(T(f"[red]✗ Push failed:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 800))}",
                                f"[red]✗ Push gagal:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 800))}"))
                return
            console.print(T(f"[green]✓ New commits pushed to the existing pull request:[/] {rich_escape(open_pr)}",
                            f"[green]✓ Commit baru di-push ke pull request yang sudah ada:[/] {rich_escape(open_pr)}"))
            ui.pending_context.append(T(f"(Note: the user pushed new commits to pull request {open_pr}.)",
                                        f"(Catatan: user mem-push commit baru ke pull request {open_pr}.)"))
            return
    log = await asyncio.to_thread(git_out, repo, "log", "--format=%s%n%b", f"{base}..HEAD") or ""
    if not log.strip():
        console.print(T(f"[dim]No new commits compared to {rich_escape(base)}; nothing to open a PR for.[/]",
                        f"[dim]Tidak ada commit baru dibanding {rich_escape(base)}; tidak ada yang bisa dijadikan PR.[/]"))
        return
    stat = await asyncio.to_thread(git_out, repo, "diff", "--stat", f"{base}...HEAD") or ""
    diff = await asyncio.to_thread(git_out, repo, "diff", "--no-color", f"{base}...HEAD") or ""
    await ui.say(T("[dim]✻ Claude (Haiku) is writing the PR title & description…[/]",
                   "[dim]✻ Claude (Haiku) menulis judul & deskripsi PR…[/]"))
    text = (await quick_text(ui, f"{('Extra instructions from the user: ' + arg) if arg else ''}\nCommits:\n{clip(log, 8000)}"
                             f"\n\nDiff stat:\n{clip(stat, 4000)}\n\nDiff:\n{clip(diff, 50_000)}", PR_SYSTEM)) or ""
    if not text:
        text = log.strip().splitlines()[0] + "\n\n" + log.strip()
    ref = getattr(ui, "issue_ref", None)
    if ref and not re.search(rf"#{ref['number']}\b", text):  # started with /issue: merging the PR closes the issue
        text = text.rstrip() + f"\n\nCloses #{ref['number']}"
    text = await confirm_text(ui, T(f"Pull request to {base_name}", f"Pull request ke {base_name}"), text,
                              T("Push & create PR", "Push & buat PR"),
                              T("PR title (first line) and description", "Judul (baris pertama) dan deskripsi PR")) or ""
    if not text:
        console.print(T("[dim]PR canceled.[/]", "[dim]PR dibatalkan.[/]"))
        return
    title, _, body = text.partition("\n")
    title, body = title.strip().lstrip("# ").strip(), body.strip()
    if branch in (base_name, "") or branch.startswith("HEAD "):
        new = await asyncio.to_thread(free_branch, repo, f"ccm/{slugify(title)}")
        r = await asyncio.to_thread(git_run, repo, "switch", "-c", new)
        if r.returncode:
            console.print(T(f"[red]✗ Couldn't create branch {new}:[/] {rich_escape(clip(r.stderr.strip(), 400))}",
                            f"[red]✗ Gagal membuat branch {new}:[/] {rich_escape(clip(r.stderr.strip(), 400))}"))
            return
        console.print(T(f"[green]✓ New branch {new}[/]", f"[green]✓ Branch baru {new}[/]"))
        branch = new
        # Commit-nya sudah pindah ke branch baru: kembalikan main lokal ke origin/main supaya tidak "maju sendiri"
        # (pull berikutnya bersih). Hanya kalau origin/main memang leluhurnya: tidak ada commit yang hilang.
        if base.startswith("origin/") and git_out(repo, "merge-base", "--is-ancestor", base, new, timeout=10) is not None:
            r = await asyncio.to_thread(git_run, repo, "branch", "-f", base_name, base)
            if not r.returncode:
                console.print(T(f"[dim]  Local {rich_escape(base_name)} reset to {rich_escape(base)} "
                                f"(its commits are now on {rich_escape(new)})[/]",
                                f"[dim]  {rich_escape(base_name)} lokal dikembalikan ke {rich_escape(base)} "
                                f"(commit-nya sekarang ada di {rich_escape(new)})[/]"))
    await ui.say(T(f"[dim]⇡ Pushing {rich_escape(branch)} to origin…[/]", f"[dim]⇡ Push {rich_escape(branch)} ke origin…[/]"))
    r = await asyncio.to_thread(git_run, repo, "push", "-u", "origin", branch, timeout=300)
    if r.returncode:
        console.print(T(f"[red]✗ Push failed:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 800))}",
                        f"[red]✗ Push gagal:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 800))}"))
        return
    r = await asyncio.to_thread(forge_create_pr, repo, base_name, branch, title, body or title)
    ui.git_badge(force=True)
    if r.returncode:
        err = (r.stderr or r.stdout).strip()
        console.print(T(f"[red]✗ Couldn't create the PR:[/] {rich_escape(clip(err, 800))}",
                        f"[red]✗ PR gagal dibuat:[/] {rich_escape(clip(err, 800))}"))
        return
    url = next((w for w in reversed(r.stdout.split()) if w.startswith("http")), "")
    ui.issue_ref = None  # type: ignore[attr-defined]
    console.print(T(f"[green]✓ Pull request created:[/] {rich_escape(url)}", f"[green]✓ Pull request dibuat:[/] {rich_escape(url)}"))
    ui.pending_context.append(T(f"(Note: the user created pull request {url} from branch {branch} into {base_name}.)",
                                f"(Catatan: user membuat pull request {url} dari branch {branch} ke {base_name}.)"))


def gh_open_pr(repo: Path, branch: str) -> str:
    """URL pull request terbuka untuk branch ini, atau "" (tidak ada / gh gagal)."""
    try:
        r = subprocess.run(["gh", "pr", "view", branch, "--json", "url,state", "-q", 'select(.state == "OPEN") | .url'],
                           cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


# --- pantau CI pull request: kalau gagal, Claude diminta memperbaiki (seperti "watch / babysit PR" di T3 Code) ---
PR_WATCH_POLL = 30  # detik antar cek status
PR_WATCH_MAX_FIXES = 3  # perbaikan otomatis maksimal per PR
PR_WATCH_MAX_MIN = 120  # berhenti memantau setelah sekian menit tanpa hasil akhir


def gh_json(repo: Path, *args: str, timeout: float = 60) -> Any:
    try:
        r = subprocess.run(["gh", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode not in (0, 8):  # 8 = gh pr checks: ada check yang masih jalan
        return None
    with contextlib.suppress(ValueError):
        return json.loads(r.stdout or "null")
    return None


def failed_logs(repo: Path, checks: list[dict[str, Any]], limit: int = 12_000) -> str:
    """Potongan log dari check yang gagal (gh run view --log-failed), untuk Claude."""
    out, seen = [], set()
    for c in checks:
        m = re.search(r"/actions/runs/(\d+)", str(c.get("link") or ""))
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        try:
            r = subprocess.run(["gh", "run", "view", m.group(1), "--log-failed"], cwd=repo, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=120)
        except (OSError, subprocess.SubprocessError):
            continue
        lines = [ln for ln in (r.stdout or "").splitlines() if ln.strip()]
        out.append(f"### {c.get('name')}\n" + "\n".join(lines[-120:]))
    text = "\n\n".join(out)
    return text[-limit:] if len(text) > limit else text


async def pr_watch_command(ui: UI, arg: str) -> None:
    """/pr watch [nomor|url] · /pr watch stop"""
    task = getattr(ui, "pr_watch_task", None)
    if arg in ("stop", "berhenti", "off"):
        if task is not None and not task.done():
            task.cancel()
            console.print(T("[dim]Stopped watching CI.[/]", "[dim]Pemantauan CI dihentikan.[/]"))
        else:
            console.print(T("[dim]No CI is being watched.[/]", "[dim]Tidak ada CI yang sedang dipantau.[/]"))
        return
    if not forge_ready(ui.repo):
        return
    target = arg
    if not target:
        branch = (await asyncio.to_thread(git_status_info, ui.repo)).get("branch", "")
        target = await asyncio.to_thread(forge_open_pr, ui.repo, branch) if branch else ""
        if not target:
            console.print(T("[yellow]This branch has no open pull request yet.[/] Create one with /pr, or give its number: "
                            "/pr watch 12",
                            "[yellow]Branch ini belum punya pull request terbuka.[/] Buat dulu dengan /pr, atau sebutkan nomornya: "
                            "/pr watch 12"))
            return
    if task is not None and not task.done():
        task.cancel()
    ui.pr_watch_task = asyncio.ensure_future(pr_watch_loop(ui, target))  # type: ignore[attr-defined]
    console.print(T(f"[cyan]👀 Watching CI for {rich_escape(target)}[/] [dim](checks every {PR_WATCH_POLL}s; if it fails, Claude is "
                    f"asked to fix it, up to {PR_WATCH_MAX_FIXES}x · /pr watch stop to stop)[/]",
                    f"[cyan]👀 Memantau CI {rich_escape(target)}[/] [dim](cek tiap {PR_WATCH_POLL} detik; kalau gagal, Claude diminta "
                    f"memperbaikinya, maksimal {PR_WATCH_MAX_FIXES}x · /pr watch stop untuk berhenti)[/]"))


async def pr_watch_loop(ui: UI, target: str) -> None:
    repo, fixes, handled, start = ui.repo, 0, set(), time.monotonic()
    ui.ci_status = T("waiting", "menunggu")  # type: ignore[attr-defined]
    try:
        while time.monotonic() - start < PR_WATCH_MAX_MIN * 60:
            pr = await asyncio.to_thread(forge_pr_state, repo, target)
            if not pr:
                await asyncio.sleep(PR_WATCH_POLL)
                continue
            num, sha = pr.get("number"), str(pr.get("headRefOid") or "")
            if pr.get("state") != "OPEN":
                await ui.say(T(f"[dim]👀 PR #{num} is {str(pr.get('state', '')).lower()}; stopped watching CI.[/]",
                               f"[dim]👀 PR #{num} sudah {str(pr.get('state', '')).lower()}; pemantauan CI selesai.[/]"))
                return
            checks = await asyncio.to_thread(forge_checks, repo, target, pr) or []
            buckets = {c.get("bucket") for c in checks}
            if not checks or "pending" in buckets:
                ui.ci_status = T(f"#{num} running", f"#{num} jalan")  # type: ignore[attr-defined]
                await asyncio.sleep(PR_WATCH_POLL)
                continue
            failed = [c for c in checks if c.get("bucket") in ("fail", "cancel")]
            if not failed:
                ui.ci_status = T(f"#{num} green", f"#{num} hijau")  # type: ignore[attr-defined]
                await ui.say(T(f"[green]✓ CI for PR #{num} is all green[/] [dim]({len(checks)} checks) · {rich_escape(str(pr.get('url', '')))}[/]",
                               f"[green]✓ CI PR #{num} hijau semua[/] [dim]({len(checks)} check) · {rich_escape(str(pr.get('url', '')))}[/]"))
                ui.notify_done(T(f"CI for PR #{num} is green", f"CI PR #{num} hijau"))
                return
            ui.ci_status = T(f"#{num} failed", f"#{num} gagal")  # type: ignore[attr-defined]
            if sha in handled:  # Claude sedang memperbaiki commit ini; tunggu commit baru
                await asyncio.sleep(PR_WATCH_POLL)
                continue
            if fixes >= PR_WATCH_MAX_FIXES:
                await ui.say(T(f"[yellow]⚠ CI for PR #{num} still fails after {fixes} automatic fixes; stopped watching. "
                               "See the details: gh pr checks[/]",
                               f"[yellow]⚠ CI PR #{num} masih gagal setelah {fixes} perbaikan otomatis; pemantauan berhenti. "
                               "Lihat detailnya: gh pr checks[/]"))
                ui.notify_done(T(f"CI for PR #{num} still failing", f"CI PR #{num} masih gagal"))
                return
            handled.add(sha)
            fixes += 1
            names = ", ".join(str(c.get("name")) for c in failed)
            logs = await asyncio.to_thread(forge_failed_logs, repo, failed)
            await ui.say(T(f"[red]✗ CI for PR #{num} failed:[/] {rich_escape(names)} [dim]· asking Claude to fix it "
                           f"({fixes}/{PR_WATCH_MAX_FIXES})[/]",
                           f"[red]✗ CI PR #{num} gagal:[/] {rich_escape(names)} [dim]· Claude diminta memperbaikinya "
                           f"({fixes}/{PR_WATCH_MAX_FIXES})[/]"))
            ui.prompt.queue.append(T(
                f"CI on pull request #{num} ({pr.get('url')}) failed on commit {sha[:8]}: {names}.\n"
                "Find the cause from the log below, fix it, run the relevant tests locally, then commit and push to "
                "the same branch (git push). Don't open a new PR.\n\n" + fenced(logs or "(couldn't fetch the log)"),
                f"CI di pull request #{num} ({pr.get('url')}) gagal di commit {sha[:8]}: {names}.\n"
                "Cari penyebabnya dari log di bawah, perbaiki, jalankan tes yang relevan di lokal, lalu commit dan push ke "
                "branch yang sama (git push). Jangan membuat PR baru.\n\n" + fenced(logs or "(log tidak bisa diambil)")))
            ui.prompt.drain()
            await asyncio.sleep(PR_WATCH_POLL)
        await ui.say(T(f"[yellow]⚠ Stopped watching CI: no final result within {PR_WATCH_MAX_MIN} minutes.[/]",
                       "[yellow]⚠ Pemantauan CI berhenti: tidak ada hasil akhir dalam "
                       f"{PR_WATCH_MAX_MIN} menit.[/]"))
    except asyncio.CancelledError:
        raise
    except Exception as e:
        await ui.say(T(f"[yellow]⚠ Stopped watching CI due to an error: {rich_escape(clip(str(e), 200))}[/]",
                       f"[yellow]⚠ Pemantauan CI berhenti karena error: {rich_escape(clip(str(e), 200))}[/]"))
    finally:
        ui.ci_status = ""  # type: ignore[attr-defined]


# --- /paralel: tugas lain jalan bersamaan sebagai proses codeboy -p di latar (TUI maupun GUI) ---
PARALLEL_DIR = DATA_DIR / "paralel"


@dataclass
class ParallelRun:
    num: int
    task: str
    proc: Any
    log: Path
    sid_file: Path
    repo: Path
    started: float
    worktree: str = ""
    model: str = ""
    ended: float = 0.0  # time.monotonic() when the process was seen finished (0 = still running)

    def session(self) -> str:
        with contextlib.suppress(OSError):
            return self.sid_file.read_text(encoding="utf-8").strip()
        return ""


PARALLEL_RUNS: list[ParallelRun] = []


def stop_parallel_runs() -> None:
    for r in PARALLEL_RUNS:
        if r.proc.poll() is None:
            kill_tree(r.proc)


async def parallel_command(ui: UI, arg: str) -> None:
    """/paralel <tugas> · /paralel --worktree <tugas> · /paralel · /paralel <n> · /paralel stop <n>"""
    words = arg.split()
    if not words:  # daftar
        if not PARALLEL_RUNS:
            console.print(T("[dim]No parallel tasks yet. Start one with:[/] /paralel <task> [dim](or /paralel --worktree <task> "
                            "so the files don't clash)[/]",
                            "[dim]Belum ada tugas paralel. Mulai dengan:[/] /paralel <tugas> [dim](atau /paralel --worktree <tugas> "
                            "supaya file-nya tidak bentrok)[/]"))
            return
        console.print(T("[bold]Parallel tasks:[/]", "[bold]Tugas paralel:[/]"))
        for r in PARALLEL_RUNS:
            code = r.proc.poll()
            state = (T("[cyan]running[/] ", "[cyan]jalan[/] ") + fmt_dur(time.monotonic() - r.started)) if code is None else \
                (T("[green]done[/]", "[green]selesai[/]") if code == 0
                 else T(f"[red]stopped (exit {code})[/]", f"[red]berhenti (exit {code})[/]"))
            wt = f" [dim]· worktree {rich_escape(r.worktree)}[/]" if r.worktree else ""
            console.print(f"  [bold]#{r.num}[/] {state}  {rich_escape(clip(oneline(r.task), 70))}{wt}")
        console.print(T("[dim]Results: /paralel <number> · stop: /paralel stop <number>[/]",
                        "[dim]Hasil: /paralel <nomor> · hentikan: /paralel stop <nomor>[/]"))
        return
    if words[0] in ("stop", "hentikan") and len(words) > 1 and words[1].lstrip("#").isdigit():
        r = next((x for x in PARALLEL_RUNS if x.num == int(words[1].lstrip("#"))), None)
        if r is None or r.proc.poll() is not None:
            console.print(T("[dim]That task isn't running.[/]", "[dim]Tugas itu tidak sedang berjalan.[/]"))
            return
        kill_tree(r.proc)
        console.print(T(f"[yellow]⏹ Parallel task #{r.num} stopped.[/]", f"[yellow]⏹ Tugas paralel #{r.num} dihentikan.[/]"))
        return
    if len(words) == 1 and words[0].lstrip("#").isdigit():  # hasil
        r = next((x for x in PARALLEL_RUNS if x.num == int(words[0].lstrip("#"))), None)
        if r is None:
            console.print(T("[yellow]No parallel task with that number.[/] See the list: /paralel",
                            "[yellow]Tidak ada tugas paralel dengan nomor itu.[/] Lihat daftarnya: /paralel"))
            return
        code = r.proc.poll()
        console.print(T(f"[bold]Parallel task #{r.num}[/] · {rich_escape(clip(oneline(r.task), 80))} · ",
                        f"[bold]Tugas paralel #{r.num}[/] · {rich_escape(clip(oneline(r.task), 80))} · ")
                      + (T("still running", "masih jalan") if code is None else f"exit {code}"))
        lines = r.log.read_text(encoding="utf-8", errors="replace").splitlines() if r.log.exists() else []
        for ln in lines[-40:]:
            console.print(Text.from_ansi(ln), soft_wrap=True)
        sid = r.session()
        if sid:
            console.print(T(f"[dim]Continue that conversation interactively:[/] {self_command()} {quote_arg(str(r.repo))} --resume {sid}",
                            f"[dim]Lanjutkan percakapan itu secara interaktif:[/] {self_command()} {quote_arg(str(r.repo))} --resume {sid}"),
                          soft_wrap=True)
        console.print(T(f"[dim]Full log: {rich_escape(str(r.log))}[/]", f"[dim]Log lengkap: {rich_escape(str(r.log))}[/]"),
                      soft_wrap=True)
        return
    worktree = words[0] in ("--worktree", "-w")
    task = arg.split(None, 1)[1].strip() if worktree and len(words) > 1 else ("" if worktree else arg.strip())
    if not task:
        console.print(T("[yellow]Describe the task, e.g.[/] /paralel write tests for the divide function",
                        "[yellow]Tulis tugasnya, mis.[/] /paralel tulis test untuk fungsi bagi"))
        return
    await start_parallel(ui, task, worktree)


async def start_parallel(ui: UI, task: str, worktree: bool = False, model: str | None = None,
                         wt_name: str | None = None) -> ParallelRun | None:
    """Mulai satu tugas sebagai proses `codeboy -p` di latar (dipakai /paralel, /queue dan /compare).
    model: model lain dari sesi ini; wt_name: nama worktree (bawaan paralel-<jam>). None kalau tidak jadi dimulai."""
    repo, wt_label = ui.repo, ""
    left = ui.args.budget - ui.cost_total if ui.args.budget else None
    if left is not None and left <= 0:  # diperiksa dulu: jangan meninggalkan worktree kosong
        console.print(T("[red]This session's budget is used up.[/]", "[red]Budget sesi ini sudah habis.[/]"))
        return None
    if worktree:
        if ui.git_root() is None:
            console.print(T("[yellow]--worktree requires a git repo.[/]", "[yellow]--worktree butuh repo git.[/]"))
            return None
        try:
            repo, info = await asyncio.to_thread(setup_worktree, ui.repo, wt_name or "paralel-" + time.strftime("%H%M%S"))
        except SystemExit as e:
            console.print(f"[red]✗ {rich_escape(str(e))}[/]")
            return None
        if info.get("created"):
            await confirm_worktree_setup(ui, repo, info.get("top", ""))
        wt_label = info["name"]
    wt_name = wt_label
    num = len(PARALLEL_RUNS) + 1
    PARALLEL_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    log, sid_file = PARALLEL_DIR / f"{stamp}-{num}.log", PARALLEL_DIR / f"{stamp}-{num}.session"
    # Tidak ada yang bisa menjawab izin di latar: mode default -> acceptEdits (edit file boleh, command lain sesuai aturan)
    mode = ui.args.mode if ui.args.mode in ("acceptEdits", "plan", "auto", "bypassPermissions", "dontAsk") else "acceptEdits"
    cmd = [sys.executable, str(Path(__file__).resolve()), str(repo), "-p", task, "--model", model or ui.args.model, "--mode", mode]
    if ui.args.effort:
        cmd += ["--effort", ui.args.effort]
    if getattr(ui.args, "user_settings", False):
        cmd.append("--user-settings")
    if left is not None:
        cmd += ["--budget", f"{left:.4f}"]
    env = {**os.environ, "CCMINI_SESSION_FILE": str(sid_file), "CCMINI_NO_UPDATE_CHECK": "1", "COLUMNS": "120",
           "CCMINI_NO_BELL": "1", "CCMINI_LANG": LANG}  # same language as this session (also after --lang / /language)
    with open(log, "w", encoding="utf-8") as out:
        proc = subprocess.Popen(cmd, cwd=repo, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
                                **({"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)} if WINDOWS
                                   else {"start_new_session": True}))
    run = ParallelRun(num, task, proc, log, sid_file, repo, time.monotonic(), wt_name, model or ui.args.model)
    if not PARALLEL_RUNS:
        atexit.register(stop_parallel_runs)  # keluar dari CodeBoy: tugas paralel ikut dihentikan
    PARALLEL_RUNS.append(run)
    asyncio.ensure_future(watch_parallel(ui, run))
    console.print(T(f"[cyan]⧉ Parallel task #{num} started[/] [dim](mode {mode}"
                    + (f", worktree {rich_escape(wt_name)}" if wt_name else ", same folder")
                    + "; permissions not already set are denied automatically since no one can answer · results: "
                    + f"/paralel {num})[/]",
                    f"[cyan]⧉ Tugas paralel #{num} dimulai[/] [dim](mode {mode}"
                    + (f", worktree {rich_escape(wt_name)}" if wt_name else ", folder yang sama")
                    + "; izin yang belum diatur otomatis ditolak karena tidak ada yang bisa menjawab · hasil: "
                    + f"/paralel {num})[/]"))
    return run


async def watch_parallel(ui: UI, run: ParallelRun) -> None:
    while run.proc.poll() is None:
        await asyncio.sleep(1)
    code = run.proc.returncode
    run.ended = time.monotonic()
    head = T(f"[green]✓ Parallel task #{run.num} done[/]", f"[green]✓ Tugas paralel #{run.num} selesai[/]") if code == 0 else \
        T(f"[yellow]⚠ Parallel task #{run.num} stopped (exit {code})[/]",
          f"[yellow]⚠ Tugas paralel #{run.num} berhenti (exit {code})[/]")
    await ui.say(T(f"{head} [dim]· {rich_escape(clip(oneline(run.task), 60))} · results: /paralel {run.num}[/]",
                   f"{head} [dim]· {rich_escape(clip(oneline(run.task), 60))} · hasilnya: /paralel {run.num}[/]"))
    ui.notify_done(T(f"Parallel task #{run.num} " + ("done" if code == 0 else "stopped"),
                     f"Tugas paralel #{run.num} " + ("selesai" if code == 0 else "berhenti")))


# --- edit dari sini: percakapan (dan file) kembali ke sebelum sebuah pesan, lalu pesan itu bisa diubah ---
async def edit_command(client: Any, ui: UI, arg: str) -> Any:
    sid = ui.session_id
    if not sid or get_session_messages is None:
        console.print(T("[dim]No conversation to edit yet.[/]", "[dim]Belum ada percakapan yang bisa diedit.[/]"))
        return None
    msgs = await asyncio.to_thread(saved_messages, sid, str(ui.repo))
    users = [(m.uuid, visible_user_text(text)) for m in msgs if m.type == "user" and not m.parent_tool_use_id
             for text in [_message_text(m)] if text and not internal_user_text(text) and visible_user_text(text)]
    target = arg.strip()
    target = next((m.uuid for m in msgs if target and getattr(m, "sent_as", "") == target), target)  # as the page knew it before it was saved
    if not target:
        recent = users[-10:]
        if not recent:
            console.print(T("[dim]No messages to edit yet.[/]", "[dim]Belum ada pesan yang bisa diedit.[/]"))
            return None
        labels = [clip(oneline(t), 90) for _, t in reversed(recent)]
        if getattr(ui, "gui", False):
            pick = await ui.choose(T("Edit which message?", "Edit pesan yang mana?"), labels)
        else:
            console.print(T("[bold]Edit which message?[/]", "[bold]Edit pesan yang mana?[/]"))
            ans = choose_menu([f"[bold]{i}[/] {rich_escape(lab)}" for i, lab in enumerate(labels, 1)],
                              T("[yellow]Choose[/] [dim]\\[number, Enter=1 · Esc to cancel][/] › ",
                                "[yellow]Pilih[/] [dim]\\[nomor, Enter=1 · Esc batal][/] › ")).strip()
            pick = int(ans) - 1 if ans.isdigit() and 1 <= int(ans) <= len(labels) else (0 if ans == "" else None)
        if pick is None:
            return None
        target = list(reversed(recent))[pick][0]
    idx = next((i for i, m in enumerate(msgs) if m.uuid == target), None)
    text = next((t for u, t in users if u == target), None)
    if idx is None or text is None:
        console.print(T("[yellow]That message isn't in this conversation.[/]", "[yellow]Pesan itu tidak ada di percakapan ini.[/]"))
        return None
    can_files = any(u == target for u, _ in ui.checkpoints)
    options = ([("files", T("Restore files too", "Kembalikan file juga"),
                 T("files go back to how they were before that message", "file kembali ke kondisi sebelum pesan itu"))]
               if can_files else []) + \
        [("keep", T("Conversation only", "Percakapan saja"), T("files stay as they are now", "file tetap seperti sekarang")),
         ("cancel", T("Cancel", "Batal"))]
    if getattr(ui, "gui", False):
        value, _ = await ui.ask_web("choice", T("Edit from here: the conversation goes back to before this message",
                                                "Edit dari sini: percakapan kembali ke sebelum pesan ini"),
                                    htmllib.escape(clip(text, 400)), options)
    else:
        console.print(Panel(Text(clip(text, 400)), title=T("Edit from here", "Edit dari sini"), title_align="left",
                            border_style="cyan"))
        ans = choose_menu([f"[bold]{i}[/] {o[1]}" + (f" [dim]({o[2]})[/]" if len(o) > 2 else "") for i, o in enumerate(options, 1)],
                          T("[yellow]Choose[/] [dim]\\[Enter=1 · Esc to cancel][/] › ",
                            "[yellow]Pilih[/] [dim]\\[Enter=1 · Esc batal][/] › ")).strip()
        value = options[int(ans) - 1][0] if ans.isdigit() and 1 <= int(ans) <= len(options) else (options[0][0] if ans == "" else None)
    if value not in ("files", "keep"):
        return None
    if value == "files":
        try:
            await client.rewind_files(target)
            console.print(T("[green]✓ Files restored to how they were before that message.[/]",
                            "[green]✓ File dikembalikan ke kondisi sebelum pesan itu.[/]"))
        except Exception as e:
            console.print(T(f"[yellow]⚠ Couldn't restore the files ({rich_escape(clip(str(e), 160))}); only the conversation "
                            "was rewound.[/]",
                            f"[yellow]⚠ File tidak bisa dikembalikan ({rich_escape(clip(str(e), 160))}); percakapannya saja yang "
                            "dikembalikan.[/]"))
    ui.next_prefill = text  # type: ignore[attr-defined]
    if idx == 0:  # pesan pertama: sama dengan percakapan baru
        return "clear"
    # The engine checks that what goes away is the turn of this message, and refuses when a follow-up is in there. That
    # one was on the page when the user chose to go back, so it may go too: no check then.
    drops = None if any(isinstance(m, FollowUp) for m in msgs[idx:]) else target
    ui.fork_at = (msgs[idx - 1].uuid, drops)  # type: ignore[attr-defined]
    return ("fork", sid)


def _message_text(m: Any) -> str:
    content = m.message.get("content") if isinstance(m.message, dict) else None
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


# --- worktree: tiap sesi boleh punya salinan kerja + branch sendiri (T3 Code: "thread in its own worktree") ---
def worktree_path(top: Path, name: str) -> Path:
    tag = hashlib_short(str(top))
    return WORKTREE_DIR / f"{top.name}-{tag}" / name


def hashlib_short(s: str) -> str:
    import hashlib
    return hashlib.sha1(s.encode()).hexdigest()[:6]


def setup_worktree(repo: Path, name: str) -> tuple[Path, dict[str, str]]:
    """Buat (atau pakai lagi) worktree <DATA_DIR>/worktrees/<repo>-<hash>/<nama> di branch ccm/<nama>."""
    top = git_toplevel(repo)
    if top is None:
        raise SystemExit(T(f"--worktree requires a git repo: {repo} isn't a git repo.",
                           f"--worktree butuh repo git: {repo} bukan repo git."))
    name = slugify(name) if name else time.strftime("%Y%m%d-%H%M%S")
    path, branch = worktree_path(top, name), f"ccm/{name}"
    sub = path / repo.resolve().relative_to(top) if repo.resolve() != top else path  # mulai di subfolder yang sama
    base = (git_out(top, "branch", "--show-current") or "").strip() or "HEAD"
    if path.is_dir() and git_toplevel(path):
        cur = (git_out(path, "branch", "--show-current") or "").strip() or branch
        return (sub if sub.is_dir() else path), {"name": name, "branch": cur, "base": base, "created": "", "top": str(top)}
    if not git_head(top):
        raise SystemExit(T("--worktree requires at least one commit in this repo.",
                           "--worktree butuh minimal satu commit di repo ini."))
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = git_out(top, "rev-parse", "--verify", "-q", f"refs/heads/{branch}") is not None
    args = ["worktree", "add", str(path), branch] if exists else ["worktree", "add", "-b", branch, str(path), "HEAD"]
    r = git_run(top, *args, timeout=300)
    if r.returncode:
        raise SystemExit(T(f"✗ Couldn't create the worktree: {(r.stderr or r.stdout).strip()}",
                           f"✗ Worktree gagal dibuat: {(r.stderr or r.stdout).strip()}"))
    return (sub if sub.is_dir() else path), {"name": name, "branch": branch, "base": base, "created": "1", "top": str(top)}


def worktree_list(repo: Path) -> list[dict[str, str]]:
    """Semua worktree repo ini (dari repo utama maupun dari dalam worktree): path, branch, utama?, dibuat CodeBoy?"""
    out = git_out(repo, "worktree", "list", "--porcelain") or ""
    items, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if cur.get("path"):
                items.append(cur)
            cur = {}
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            cur = {"path": val, "branch": "", "main": "" if items else "1"}
        elif key == "branch":
            cur["branch"] = val.replace("refs/heads/", "", 1)
        elif key == "detached":
            cur["branch"] = "(detached)"
    for it in items:
        with contextlib.suppress(OSError, ValueError):
            it["ours"] = "1" if Path(it["path"]).resolve().is_relative_to(WORKTREE_DIR.resolve()) else ""
        it["name"] = Path(it["path"]).name if it.get("ours") else ""
    return items


async def ask_yes_no(ui: UI, question: str, yes: str | None = None, no: str | None = None) -> bool:
    """Pertanyaan ya/tidak di terminal (menu panah) atau di GUI (kartu pilihan)."""
    yes = T("Yes", "Ya") if yes is None else yes
    no = T("Cancel", "Batal") if no is None else no
    if getattr(ui, "gui", False):
        value, _ = await ui.ask_web("choice", question, "", [("yes", yes), ("cancel", no)])
        return value == "yes"
    console.print(f"[yellow]{question}[/]")
    return choose_menu([f"[bold]1[/] {yes}", f"[bold]2[/] {no}"],
                       T("[yellow]Choose[/] [dim]\\[1/2, Enter=1][/] › ",
                         "[yellow]Pilih[/] [dim]\\[1/2, Enter=1][/] › ")).strip() in ("", "1", "y", "ya")


async def worktree_command(ui: UI, arg: str) -> None:
    """/worktree [list] · /worktree remove <nama> [--force] · /worktree prune"""
    top = ui.git_root()
    if top is None:
        console.print(T("[yellow]This folder isn't a git repo.[/]", "[yellow]Folder ini bukan repo git.[/]"))
        return
    sub, _, rest = arg.strip().partition(" ")
    sub = sub.lower()
    if sub in ("remove", "rm", "hapus"):
        words = rest.split()
        force = "--force" in words or "-f" in words
        names = [w for w in words if not w.startswith("-")]
        if not names:
            console.print(T("[yellow]Give its name, e.g.[/] /worktree remove login-feature [dim](see the list: /worktree)[/]",
                            "[yellow]Sebutkan namanya, mis.[/] /worktree remove fitur-login [dim](lihat daftarnya: /worktree)[/]"))
            return
        name = names[0]
        items = await asyncio.to_thread(worktree_list, top)
        wt = next((it for it in items if it.get("ours") and it["name"] == name), None)
        if wt is None:
            console.print(T(f"[yellow]Worktree {rich_escape(name)} doesn't exist (only worktrees created by CodeBoy can be "
                            "removed from here).[/] [dim]See the list: /worktree[/]",
                            f"[yellow]Worktree {rich_escape(name)} tidak ada (hanya worktree buatan CodeBoy yang bisa "
                            "dihapus dari sini).[/] [dim]Lihat daftarnya: /worktree[/]"))
            return
        wpath = Path(wt["path"])
        with contextlib.suppress(OSError, ValueError):
            if ui.repo.resolve().is_relative_to(wpath.resolve()):
                console.print(T("[yellow]This session is running in that worktree. Close the session first, then remove it from "
                                "the main repo.[/]",
                                "[yellow]Sesi ini sedang jalan di worktree itu. Tutup sesinya dulu, lalu hapus dari repo utama.[/]"))
                return
        dirty = [x for x in (await asyncio.to_thread(git_out, wpath, "status", "--porcelain") or "").splitlines() if x.strip()]
        if dirty and not force:
            if not await ask_yes_no(ui, T(f"Worktree {name} has {many(len(dirty), 'uncommitted file')}. Discard those changes too?",
                                          f"Worktree {name} punya {len(dirty)} file yang belum masuk commit. Hapus juga perubahan itu?"),
                                    T("Yes, remove it with its changes", "Ya, hapus beserta perubahannya")):
                console.print(T("[dim]Not removed.[/]", "[dim]Tidak jadi dihapus.[/]"))
                return
            force = True
        r = await asyncio.to_thread(git_run, top, "worktree", "remove", *(["--force"] if force else []), str(wpath))
        if r.returncode:
            console.print(T(f"[red]✗ Couldn't remove the worktree:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 400))}",
                            f"[red]✗ Gagal menghapus worktree:[/] {rich_escape(clip((r.stderr or r.stdout).strip(), 400))}"))
            return
        await asyncio.to_thread(git_run, top, "worktree", "prune")
        br = wt.get("branch", "")
        console.print(T(f"[green]✓ Worktree {rich_escape(name)} removed.[/]", f"[green]✓ Worktree {rich_escape(name)} dihapus.[/]") + (
            T(f" [dim]Branch {rich_escape(br)} is kept (it has the commits); delete it when you no longer need it: "
              f"git branch -D {rich_escape(br)}[/]",
              f" [dim]Branch {rich_escape(br)} tetap ada (berisi commit-nya); hapus kalau sudah tidak perlu: "
              f"git branch -D {rich_escape(br)}[/]") if br and br != "(detached)" else ""))
        return
    if sub == "prune":
        await asyncio.to_thread(git_run, top, "worktree", "prune")
        console.print(T("[green]✓ Cleaned up records of worktrees whose folders are gone.[/]",
                        "[green]✓ Catatan worktree yang foldernya sudah hilang dibersihkan.[/]"))
        return
    wt = ui.worktree
    if wt:
        console.print(T(f"🌿 This session runs in worktree [bold]{rich_escape(wt['name'])}[/] · branch "
                        f"[cyan]{rich_escape(wt['branch'])}[/] (from {rich_escape(wt['base'])})",
                        f"🌿 Sesi ini jalan di worktree [bold]{rich_escape(wt['name'])}[/] · branch "
                        f"[cyan]{rich_escape(wt['branch'])}[/] (dari {rich_escape(wt['base'])})"))
        console.print(T(f"[dim]  Merge: /pr (push + pull request), or from the main repo: git merge {rich_escape(wt['branch'])}[/]",
                        f"[dim]  Gabungkan: /pr (push + pull request), atau dari repo utama: git merge {rich_escape(wt['branch'])}[/]"))
    items = await asyncio.to_thread(worktree_list, top)
    console.print(T("[bold]Worktrees of this repo:[/]", "[bold]Worktree repo ini:[/]"))

    def label_of(it: dict[str, Any]) -> str:
        return T("main", "utama") if it.get("main") else (it["name"] if it.get("ours") else T("other", "lainnya"))

    wide = [max((cell_len(label_of(it)) for it in items), default=0), max((cell_len(it.get("branch", "")) for it in items), default=0)]
    for it in items:
        here = ""
        with contextlib.suppress(OSError, ValueError):
            here = T(" [green](this session)[/]", " [green](sesi ini)[/]") if ui.repo.resolve().is_relative_to(Path(it["path"]).resolve()) else ""
        label = label_of(it)
        dirty = len([x for x in (await asyncio.to_thread(git_out, Path(it["path"]), "status", "--porcelain") or "").splitlines() if x.strip()])
        console.print(f"  [cyan]{rich_escape(label):<{wide[0]}}[/]  {rich_escape(it.get('branch', '')):<{wide[1]}}  "
                      f"{('±' + str(dirty)) if dirty else T('clean', 'bersih'):<8} [dim]{rich_escape(it['path'])}[/]{here}", soft_wrap=True)
    console.print(T("[dim]New: ", "[dim]Baru: ") + f"{self_command()} {quote_arg(str(top))} --worktree " + T("name", "nama")
                  + T(" · in the GUI: + New while Claude is working → Separate worktree · remove: /worktree remove <name> · "
                      "clean up records: /worktree prune[/]",
                      " · di GUI: + Baru saat Claude bekerja → "
                      "Worktree terpisah · hapus: /worktree remove <nama> · bersihkan catatan: /worktree prune[/]"))


# --- aksi proyek: script setup/dev/test dari .codeboy.json (atau t3.json milik T3 Code) ---
def load_actions(repo: Path) -> tuple[list[dict[str, Any]], str]:
    """Daftar aksi proyek dan nama file asalnya. Format sama dengan "scripts" di t3.json:
    [{"name": "Test", "command": "pytest -q", "runOnWorktreeCreate": false}]"""
    roots = [repo]
    top = git_toplevel(repo) if shutil.which("git") else None
    if top is not None and top != repo:
        roots.append(top)
    for root in roots:
        for fname in ACTION_FILES:
            f = root / fname
            if not f.is_file():
                continue
            try:
                data = json.loads(f.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError) as e:
                console.print(T(f"[yellow]⚠ Couldn't read {rich_escape(fname)}: {rich_escape(clip(str(e), 120))}[/]",
                                f"[yellow]⚠ {rich_escape(fname)} tidak bisa dibaca: {rich_escape(clip(str(e), 120))}[/]"))
                continue
            items = data.get("scripts") if isinstance(data, dict) else None
            acts = [s for s in (items or []) if isinstance(s, dict) and str(s.get("name") or "").strip()
                    and str(s.get("command") or "").strip()][:50]
            if acts:
                return acts, fname
    return [], ""


def find_action(acts: list[dict[str, Any]], arg: str) -> dict[str, Any] | None:
    if arg.isdigit() and 1 <= int(arg) <= len(acts):
        return acts[int(arg) - 1]
    low = arg.lower()
    return (next((a for a in acts if str(a["name"]).lower() == low), None)
            or next((a for a in acts if slugify(str(a["name"])) == slugify(arg)), None))


async def run_action_command(ui: UI, arg: str) -> None:
    acts, src = await asyncio.to_thread(load_actions, ui.repo)
    if not acts:
        console.print(T("[dim]No project actions yet. Create a .codeboy.json file in the repo root, e.g.:[/]",
                        "[dim]Belum ada aksi proyek. Buat file .codeboy.json di root repo, mis.:[/]"))
        console.print('[dim]  {"scripts": [{"name": "Test", "command": "pytest -q"},\n'
                      '               {"name": "Setup", "command": "pip install -r requirements.txt", '
                      '"runOnWorktreeCreate": true}]}[/]\n'
                      + T("[dim]  (T3 Code's t3.json is read too)[/]", "[dim]  (t3.json milik T3 Code juga dibaca)[/]"))
        return
    if not arg:
        console.print(T(f"[bold]Project actions[/] [dim]({rich_escape(src)})[/]:", f"[bold]Aksi proyek[/] [dim]({rich_escape(src)})[/]:"))
        for i, a in enumerate(acts, 1):
            console.print(f"  [bold]{i:>2}[/] [cyan]{rich_escape(str(a['name']))}[/]  [dim]{rich_escape(clip(str(a['command']), 90))}[/]")
        console.print(T("[dim]Run one with /run <name or number>; its output is sent to Claude with your next message.[/]",
                        "[dim]Jalankan dengan /run <nama atau nomor>; output-nya ikut dikirim ke Claude di pesan berikutnya.[/]"))
        return
    act = find_action(acts, arg)
    if act is None:
        console.print(T(f"[yellow]Action {rich_escape(arg)} doesn't exist.[/] Type /run for the list.",
                        f"[yellow]Aksi {rich_escape(arg)} tidak ada.[/] Ketik /run untuk daftarnya."))
        return
    console.print(f"[dim]▶ {rich_escape(str(act['name']))}[/]")
    if getattr(ui, "gui", False):
        await asyncio.to_thread(ui.run_shell, str(act["command"]))
    else:
        ui.run_shell(str(act["command"]))
    ui.git_badge(force=True)


def worktree_setup_actions(path: Path) -> tuple[list[dict[str, Any]], str]:
    acts, src = load_actions(path)
    return [a for a in acts if a.get("runOnWorktreeCreate")], src


def setup_hash(command: str) -> str:
    import hashlib
    return hashlib.sha256(command.encode("utf-8")).hexdigest()[:16]


def setup_repo_key(path: Path | str) -> str:
    """Pengenal repo untuk persetujuan setup: folder repo utamanya, sama dari worktree mana pun repo itu dibuka."""
    path = Path(path)
    common = git_out(path, "rev-parse", "--path-format=absolute", "--git-common-dir", timeout=10) if shutil.which("git") else None
    with contextlib.suppress(OSError):
        if common and common.strip():
            return str(Path(common.strip()).resolve().parent)
        return str(path.resolve())
    return str(path)


def setup_trusted(top: str, acts: list[dict[str, Any]]) -> bool:
    """Semua command runOnWorktreeCreate ini sudah pernah disetujui untuk repo ini (atau CCMINI_TRUST_SETUP=1)."""
    if os.environ.get("CCMINI_TRUST_SETUP"):
        return True
    top = setup_repo_key(top) if top else top
    known = load_prefs().get("trusted_setup")
    have = set(known.get(top) or []) if isinstance(known, dict) else set()
    return all(setup_hash(str(a["command"])) in have for a in acts)


def trust_setup(top: str, acts: list[dict[str, Any]]) -> None:
    top = setup_repo_key(top)
    known = load_prefs().get("trusted_setup")
    known = dict(known) if isinstance(known, dict) else {}
    known[top] = sorted(set(known.get(top) or []) | {setup_hash(str(a["command"])) for a in acts})
    save_pref("trusted_setup", known)


def setup_question(acts: list[dict[str, Any]], src: str) -> str:
    return T(f"This repository's {src} wants to run {'this command' if len(acts) == 1 else 'these commands'} in the new "
             "worktree (runOnWorktreeCreate):",
             f"{src} di repo ini ingin menjalankan command berikut di worktree baru (runOnWorktreeCreate):")


def run_worktree_setup(path: Path, top: str = "", decide: Any = None) -> bool:
    """Aksi dengan runOnWorktreeCreate jalan sekali saat worktree baru dibuat (mis. install dependency), tetapi hanya
    setelah disetujui: file itu ikut di repo, jadi di repo yang belum dikenal isinya bisa apa saja. decide(acts, src)
    -> "trust" (jalankan dan ingat untuk repo ini) | "once" | lainnya (lewati); tanpa decide dan belum dipercaya:
    dilewati dengan petunjuk. Return True kalau dijalankan (atau memang tidak ada yang perlu dijalankan)."""
    acts, src = worktree_setup_actions(path)
    if not acts:
        return True
    top = setup_repo_key(path)
    if not setup_trusted(top, acts):
        choice = decide(acts, src) if decide is not None else ""
        if choice == "trust":
            trust_setup(top, acts)
        elif choice != "once":
            console.print(T(f"[yellow]⚠ Setup not run:[/] {rich_escape(src)} has {len(acts)} runOnWorktreeCreate "
                            "command(s) that you haven't approved for this repository. Run them yourself with /run, or "
                            "approve them once in an interactive session.",
                            f"[yellow]⚠ Setup tidak dijalankan:[/] {rich_escape(src)} punya {len(acts)} command "
                            "runOnWorktreeCreate yang belum kamu setujui untuk repo ini. Jalankan sendiri dengan /run, atau "
                            "setujui sekali di sesi interaktif."))
            return False
    for a in acts:
        console.print(f"[cyan]▶ {rich_escape(str(a['name']))}[/] [dim]({rich_escape(src)} · runOnWorktreeCreate)[/]: "
                      f"{rich_escape(str(a['command']))}")
        try:
            r = subprocess.run(shell_command(str(a["command"])), cwd=path, timeout=1800)
            if r.returncode:
                console.print(T(f"[yellow]⚠ {rich_escape(str(a['name']))} exited with code {r.returncode}[/]",
                                f"[yellow]⚠ {rich_escape(str(a['name']))} selesai dengan exit code {r.returncode}[/]"))
        except (OSError, subprocess.SubprocessError) as e:
            console.print(T(f"[yellow]⚠ {rich_escape(str(a['name']))} failed: {rich_escape(str(e))}[/]",
                            f"[yellow]⚠ {rich_escape(str(a['name']))} gagal: {rich_escape(str(e))}[/]"))
    return True


def setup_options() -> list[tuple[str, str, str]]:
    return [("trust", T("Run, and don't ask again for this repository", "Jalankan, dan jangan tanya lagi untuk repo ini"),
             T("asked again when the commands change", "ditanya lagi kalau command-nya berubah")),
            ("once", T("Run this time only", "Jalankan kali ini saja"), ""),
            ("skip", T("Don't run", "Jangan jalankan"), "")]


def ask_setup_terminal(acts: list[dict[str, Any]], src: str) -> str:
    """Pertanyaan di terminal sebelum command runOnWorktreeCreate dijalankan. Tanpa terminal: tidak dijalankan."""
    if not (is_terminal(sys.stdin) and is_terminal(sys.stdout)):
        return ""
    console.print(f"[yellow]{setup_question(acts, src)}[/]")
    for a in acts:
        console.print(f"    [bold]{rich_escape(str(a['name']))}[/]  {rich_escape(str(a['command']))}", soft_wrap=True)
    opts = setup_options()
    ans = choose_menu([f"[bold]{i}[/] {o[1]}" + (f" [dim]({o[2]})[/]" if o[2] else "") for i, o in enumerate(opts, 1)],
                      T("[yellow]Choose[/] [dim]\\[1/2/3, Enter=3][/] › ", "[yellow]Pilih[/] [dim]\\[1/2/3, Enter=3][/] › "),
                      default=2).strip()
    return opts[int(ans) - 1][0] if ans in ("1", "2", "3") else "skip"


async def confirm_worktree_setup(ui: UI, path: Path, top: str = "") -> bool:
    """Di dalam sesi (terminal atau GUI): tanya dulu kalau command setup-nya belum dipercaya, lalu jalankan."""
    acts, src = await asyncio.to_thread(worktree_setup_actions, path)
    if not acts:
        return True
    top = setup_repo_key(path)
    choice = "once"
    if not setup_trusted(top, acts):
        if getattr(ui, "gui", False):
            body = "".join(f"<div><b>{htmllib.escape(str(a['name']))}</b> <code>{htmllib.escape(str(a['command']))}</code></div>" for a in acts)
            choice, _ = await ui.ask_web("choice", setup_question(acts, src), body, setup_options())
            choice = choice or "skip"
        elif getattr(ui.args, "print", None):
            choice = ""
        else:
            choice = ask_setup_terminal(acts, src)
    return await asyncio.to_thread(run_worktree_setup, path, top, lambda a, s: choice)
