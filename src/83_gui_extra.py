# ---------- GUI: palet perintah, penampil file, tolak perubahan, ganti proyek, sematan, MCP, QR ----------
RECENT_MAX = 12
VIEW_MAX_BYTES = 400_000


def remember_project(repo: Path) -> None:
    """Catat folder ini di daftar proyek terakhir (untuk "Ganti proyek" di GUI). Tidak pernah menggagalkan start."""
    with contextlib.suppress(Exception):
        here = str(repo.resolve())
        old = load_prefs().get("recent_projects")
        items = [here] + [str(p) for p in (old if isinstance(old, list) else []) if str(p) != here]
        if items[:RECENT_MAX] != old:
            save_pref("recent_projects", items[:RECENT_MAX])


def recent_projects(current: Path | None = None) -> list[dict[str, Any]]:
    """Proyek yang pernah dibuka dan foldernya masih ada: [{path, name, current}], terbaru dulu."""
    raw = load_prefs().get("recent_projects")
    cur = str(current.resolve()) if current else ""
    out = []
    for p in raw if isinstance(raw, list) else []:
        with contextlib.suppress(OSError):
            if Path(str(p)).is_dir():
                out.append({"path": str(p), "name": Path(str(p)).name or str(p), "current": str(p) == cur})
    return out[:RECENT_MAX]


def pinned_sessions() -> list[str]:
    raw = load_prefs().get("pinned_sessions")
    return [str(x) for x in raw if isinstance(x, str)][:200] if isinstance(raw, list) else []


def pin_session(sid: str, on: bool) -> list[str]:
    pins = [x for x in pinned_sessions() if x != sid]
    if on:
        pins.insert(0, sid)
    save_pref("pinned_sessions", pins[:200])
    return pins


def view_file(repo: Path, raw: str) -> dict[str, Any]:
    """Isi satu file teks di dalam folder proyek, untuk panel penampil file di GUI."""
    raw = raw.strip().strip("`'\"")
    if not raw:
        return {"ok": False, "error": T("no file given", "file belum disebut")}
    try:
        root = repo.resolve()
        path = Path(raw).expanduser()
        path = (path if path.is_absolute() else root / path).resolve()
        rel = path.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return {"ok": False, "error": T("That file is outside the project folder.", "File itu di luar folder proyek.")}
    try:
        if not path.is_file():
            return {"ok": False, "error": T(f"File not found: {raw}", f"File tidak ditemukan: {raw}")}
        size = path.stat().st_size
        with open(path, "rb") as f:
            data = f.read(VIEW_MAX_BYTES + 1)
    except OSError as e:
        return {"ok": False, "error": T(f"Can't read the file: {e}", f"File tidak bisa dibaca: {e}")}
    if path.suffix.lower() == ".pdf" and data.startswith(b"%PDF"):
        return pdf_view(path, rel.as_posix(), size)
    if b"\0" in data[:8000]:
        return {"ok": False, "error": T("This is a binary file; it can't be shown as text.",
                                        "Ini file biner; tidak bisa ditampilkan sebagai teks.")}
    cut = len(data) > VIEW_MAX_BYTES
    text = data[:VIEW_MAX_BYTES].decode("utf-8", errors="replace").replace("\r\n", "\n")
    if cut:
        text = text.rsplit("\n", 1)[0]
    out = {"ok": True, "path": rel.as_posix(), "text": text, "truncated": cut, "size": size}
    if path.suffix.lower() in (".md", ".markdown", ".mdx"):
        out["html"] = md_html(text)  # shown rendered, with a switch to the numbered source
    return out


def patch_for(top: Path, a: str, b: str, path: str, hunk: int | None = None) -> bytes | None:
    """Patch satu file antara dua pohon (byte, persis seperti dari git); hunk=N: hanya potongan ke-N (dari 0).
    None kalau tidak ada / di luar jangkauan."""
    try:
        r = git_bytes(top, "diff", "--no-color", "--no-ext-diff", "--no-renames", "--binary", a, b, "--", path)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if r.returncode or not r.stdout.strip():
        return None
    if hunk is None:
        return r.stdout
    lines = r.stdout.split(b"\n")  # akhir baris \r\n milik isi file tetap utuh
    starts = [i for i, line in enumerate(lines) if line.startswith(b"@@")]
    if not starts or not 0 <= hunk < len(starts):
        return None
    end = starts[hunk + 1] if hunk + 1 < len(starts) else len(lines)
    part = b"\n".join(lines[:starts[0]] + lines[starts[hunk]:end])
    return part if part.endswith(b"\n") else part + b"\n"


def discard_change(ui: UI, view: str, path: str, hunk: int | None = None) -> str:
    """Buang perubahan satu file (atau satu potongannya) dari folder kerja: patch-nya diterapkan terbalik.
    "" kalau berhasil, kalau tidak pesan kenapa. Hanya untuk tampilan giliran terakhir / belum masuk commit."""
    if view not in ("turn", "uncommitted"):
        return T("Changes can only be discarded from Last turn or Uncommitted.",
                 "Perubahan hanya bisa dibuang dari tab Giliran terakhir atau Belum masuk commit.")
    refs = changes_refs(ui, view)
    if isinstance(refs, str):
        return refs
    a, b, _ = refs
    top = ui.git_root() or ui.repo
    if not path or not git_numstat(ui.repo, a, b, [path]):
        return T("That file has no changes here.", "File itu tidak punya perubahan di sini.")
    patch = patch_for(top, a, b, path, hunk)
    if patch is None:
        return T("Couldn't build the patch for that change.", "Patch untuk perubahan itu tidak bisa dibuat.")
    try:
        r = git_bytes(top, "apply", "-R", "--whitespace=nowarn", "-", stdin=patch, timeout=60)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        return str(e)
    if r.returncode:
        return T("The file has changed since then, so this change can't be discarded cleanly. Reload the panel and try again.",
                 "File-nya sudah berubah lagi sejak itu, jadi perubahan ini tidak bisa dibuang dengan bersih. Muat ulang panel lalu coba lagi.")
    ui.git_badge(force=True)
    return ""


def qr_rows(text: str) -> list[str]:
    """Kode QR sebagai baris "0101…" (1 = gelap) untuk digambar browser; [] kalau teksnya terlalu panjang."""
    m = qr_matrix(text)
    return ["".join("1" if c else "0" for c in row) for row in m] if m else []


async def mcp_panel(ui: Any, body: dict[str, Any]) -> dict[str, Any]:
    """Panel server MCP di GUI: daftar (.mcp.json + status dari mesin), tambah, hapus, nyala/mati."""
    op, name = str(body.get("op") or "list"), str(body.get("name") or "").strip()
    err = ""
    if op == "add":
        err = await asyncio.to_thread(mcp_add, ui.repo, name, str(body.get("spec") or "")) if name else T(
            "give a name", "tulis namanya")
    elif op == "remove":
        err = await asyncio.to_thread(mcp_remove, ui.repo, name)
    elif op == "toggle":
        err = (await mcp_toggle(ui.client, name, bool(body.get("enabled")))) if ui.client else T(
            "Claude isn't connected yet", "Claude belum tersambung")
    elif op == "reconnect":
        fn = getattr(ui.client, "reconnect_mcp_server", None) if ui.client else None
        if fn is None:
            err = T("not available", "belum tersedia")
        else:
            try:
                await asyncio.wait_for(fn(name), 30)
            except Exception as e:
                err = clip(oneline(str(e) or type(e).__name__), 200)
    if err:
        return {"ok": False, "error": err}
    live: dict[str, dict[str, Any]] = {}
    if ui.client:
        with contextlib.suppress(Exception):
            status = await asyncio.wait_for(ui.client.get_mcp_status(), 10)
            for sv in (status or {}).get("mcpServers") or []:
                if isinstance(sv, dict) and sv.get("name"):
                    live[str(sv["name"])] = sv
    try:
        saved = (await asyncio.to_thread(mcp_read, ui.repo))["mcpServers"]
    except (OSError, ValueError) as e:
        return {"ok": False, "error": str(e)}
    items = []
    for nm in list(dict.fromkeys([*saved, *live])):
        cfg, sv = saved.get(nm), live.get(nm) or {}
        what = ""
        if isinstance(cfg, dict):
            what = str(cfg.get("url") or " ".join([str(cfg.get("command") or ""), *map(str, cfg.get("args") or [])])).strip()
        items.append({"name": nm, "what": clip(what, 140), "status": str(sv.get("status") or ("" if nm in live else "new")),
                      "tools": len(sv.get("tools") or []), "saved": nm in saved, "loaded": nm in live})
    return {"ok": True, "items": items, "file": MCP_FILE}


def start_facts(ui: Any) -> dict[str, Any]:
    """The start page: the newest conversations of this project and what is not committed yet."""
    out: dict[str, Any] = {"ok": True, "recent": [], "changes": None}
    try:
        infos = [s for s in session_infos(ui.repo, 4) if s.session_id != ui.session_id]
        out["recent"] = [{"id": s.session_id, "title": clip(session_title(s), 120), "ts": epoch_seconds(s.last_modified),
                          "when": ago(s.last_modified)} for s in infos[:3]]
    except Exception as e:
        LOG.warning("start page: conversations: %s", e)
    try:
        if ui.git_root() is not None:
            d = collect_changes(ui, "uncommitted", with_diff=False)
            if d.get("ok") and d["files"]:
                out["changes"] = {"files": [f["path"] for f in d["files"][:6]], "count": len(d["files"]), "add": d["add"], "del": d["del"],
                                  "branch": d["branch"]}
    except Exception as e:
        LOG.warning("start page: changes: %s", e)
    return out


async def gui_extra_api(ui: Any, action: str, body: dict[str, Any]) -> dict[str, Any] | None:
    """Aksi GUI tambahan untuk satu percakapan. None = aksi tidak dikenal."""
    if action == "start":
        return await asyncio.to_thread(start_facts, ui)
    if action == "help":
        return help_data(ui)
    if action == "file":
        return await asyncio.to_thread(view_file, ui.repo, str(body.get("path") or ""))
    if action == "discard":
        hunk = body.get("hunk")
        err = await asyncio.to_thread(discard_change, ui, str(body.get("view") or ""), str(body.get("path") or ""),
                                      hunk if isinstance(hunk, int) and not isinstance(hunk, bool) else None)
        return {"ok": not err, "error": err}
    if action == "commit":  # commit hanya file yang dicentang di panel Perubahan
        paths = [str(p) for p in body.get("paths") or [] if isinstance(p, str) and p][:500]
        if not paths:
            return {"ok": False, "error": T("Tick at least one file.", "Centang minimal satu file.")}
        ui.commit_only = paths
        cmd = ("/commit " + oneline(str(body.get("message") or ""))).strip()  # tanpa pesan: Claude yang menulisnya
        if ui.busy():
            ui.submit_while_busy(cmd)
        else:
            ui.prompt.submit(cmd)
        return {"ok": True}
    if action == "pin":
        sid = str(body.get("id") or "")
        if not re.fullmatch(r"[0-9a-fA-F-]{8,64}", sid):
            return {"ok": False, "error": T("unknown conversation", "percakapan tidak dikenal")}
        return {"ok": True, "pinned": await asyncio.to_thread(pin_session, sid, bool(body.get("on")))}
    if action == "search":
        q = str(body.get("q") or "").strip()
        if len(q) < 2:
            return {"ok": True, "items": []}
        hits = await asyncio.to_thread(search_sessions, ui.repo, q, False, 20)
        return {"ok": True, "items": [{"id": h["id"], "title": clip(h["title"], 120), "when": h["when"],
                                       "snippet": h["snippet"], "count": h["count"], "role": h["role"]} for h in hits]}
    if action == "prompts":
        items = await asyncio.to_thread(load_prompts, ui.repo)
        return {"ok": True, "items": [{"name": p["name"], "prompt": p["prompt"], "description": p["description"],
                                       "source": p["source"]} for p in items]}
    if action == "issues":
        if ui.git_root() is None or not shutil.which(FORGE_CLI[forge_kind(ui.repo)]):
            return {"ok": True, "items": [], "ready": False}
        items = await asyncio.to_thread(issue_list, ui.repo)
        return {"ok": True, "ready": items is not None,
                "items": [{"number": i["number"], "title": clip(i["title"], 120)} for i in items or []]}
    if action == "mcp":
        return await mcp_panel(ui, body)
    if action == "preview":  # a Mermaid diagram or an HTML code block, shown in a sandboxed frame
        return preview_api(body)
    return None
