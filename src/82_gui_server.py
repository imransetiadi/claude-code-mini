PING_EVERY = 10  # seconds between signs of life on a quiet event stream. A phone that slept, or changed networks, keeps a
#                 dead connection that never reports an error: the page notices the silence and connects again (gui/app/09_events.js)


def packed(parts: Any) -> Any:
    """An event stream compressed with gzip, every part sent on at once: a long conversation is mostly repetition, and
    over mobile data it arrives several times sooner."""
    import zlib

    async def gen() -> Any:
        z = zlib.compressobj(4, zlib.DEFLATED, 31)
        async with contextlib.aclosing(parts):
            async for part in parts:
                yield z.compress(part.encode()) + z.flush(zlib.Z_SYNC_FLUSH)

    return gen()


def build_web_app(app: "GuiApp", token: str, cookie: str, launch: list[str] | None = None,
                  extra_hosts: set[str] | None = None, any_ip: bool = False) -> Any:
    from starlette.applications import Starlette
    from starlette.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
    from starlette.routing import Route

    loopback = {"127.0.0.1", "localhost", "::1"}
    def page_headers(nonce: str = "") -> dict[str, str]:
        """Security headers of an HTML page. Scripts run only with this response's nonce (the page's own two inline
        scripts carry it): markup that reaches the page some other way, e.g. through a bug in how tool output or
        Markdown is turned into HTML, cannot run a script or an inline event handler. No nonce (the "needs a token"
        page): no script at all."""
        scripts = f"script-src 'nonce-{nonce}'; " if nonce else ""
        return {
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
            "X-Content-Type-Options": "nosniff", "Cross-Origin-Opener-Policy": "same-origin",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Permissions-Policy": "camera=(), microphone=(self), geolocation=(), payment=(), usb=()",
            "Content-Security-Policy": (f"default-src 'none'; {scripts}style-src 'unsafe-inline' 'self'; img-src 'self' data: blob:; "
                                        "font-src 'self'; connect-src 'self'; frame-src 'self'; "
                                        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"),
        }

    allowed = loopback | {h.lower() for h in (extra_hosts or set())}

    def name_ok(name: str) -> bool:
        """Tolak DNS rebinding: nama host harus loopback / host --host / --allow-host. Alamat IP langsung aman
        (rebinding butuh nama domain), jadi dengan --host 0.0.0.0 semua IP diterima."""
        if name in allowed:
            return True
        if any_ip:
            import ipaddress
            with contextlib.suppress(ValueError):
                ipaddress.ip_address(name)
                return True
        return False

    def host_ok(request: Any) -> bool:
        host = (request.headers.get("host") or "").lower()
        name = host[1:host.find("]")] if host.startswith("[") else host.rsplit(":", 1)[0]
        if not name_ok(name):
            return False
        origin = request.headers.get("origin")
        if origin and not name_ok((urllib.parse.urlsplit(origin).hostname or "").lower()):
            return False
        return True

    def token_ok(value: Any) -> bool:
        return bool(value) and secrets.compare_digest(str(value).encode(), token.encode())

    async def page(request: Any) -> Any:
        if not host_ok(request):
            return PlainTextResponse("forbidden", status_code=403)
        via_url = token_ok(request.query_params.get("t"))
        code = str(request.query_params.get("c") or "")
        if launch and code and secrets.compare_digest(code.encode(), launch[0].encode()):
            launch.clear()  # kode peluncuran hanya berlaku untuk satu kali buka
            via_url = True
        if not (via_url or token_ok(request.cookies.get(cookie))):
            return HTMLResponse(GUI_LOCKED_HTML, status_code=403, headers=page_headers())
        nonce = secrets.token_urlsafe(18)
        html = GUI_HTML.replace("__CCM_NONCE__", nonce).replace("__CCM_TOKEN__", json.dumps(token))
        resp = HTMLResponse(html, headers=page_headers(nonce))
        if via_url:  # reload tanpa token di URL tetap bisa (cookie ini tidak dikirim ke situs lain)
            resp.set_cookie(cookie, token, httponly=True, samesite="strict", path="/")
        return resp

    async def events(request: Any) -> Any:
        if not (host_ok(request) and (token_ok(request.query_params.get("t")) or token_ok(request.cookies.get(cookie)))):
            return PlainTextResponse("forbidden", status_code=403)
        slot = app.get(request.query_params.get("s"))  # percakapan yang ditampilkan tab ini
        ui, hub = slot.ui, slot.hub
        q: asyncio.Queue = asyncio.Queue()
        hub.clients.add(q)
        # The name of an event: this run, the conversation, its number. A page that connects again says which one it had last
        # (the browser by itself, or gui/app/09_events.js), and gets only what it missed.
        name = f"{app.update.run}:{slot.id}:"
        last = str(request.headers.get("last-event-id") or request.query_params.get("after") or "")
        after = int(last[len(name):]) if last.startswith(name) and re.fullmatch(r"[0-9]{1,15}", last[len(name):]) else None

        def sse(ev: dict[str, Any]) -> str:  # ASCII saja: surrogate yang terpotong di output tool tidak memutus stream
            return (f"id: {name}{ev['seq']}\n" if ev.get("seq") else "") + "data: " + json.dumps(ev) + "\n\n"

        async def gen() -> Any:
            try:
                missed = hub.missed(after)
                log = list(hub.log) if missed is None else missed
                yield sse({"type": "hello", **ui.hello(), "resume": missed is not None, "replay": len(log)})
                if hub.trimmed and missed is None:  # riwayat putar ulang dipangkas: beri tahu, percakapan lengkap tetap di Riwayat
                    yield sse({"type": "log", "seq": 0, "html": "<span class='d'>" + T(
                        "… the start of this conversation isn't replayed in this tab (to save memory). Reopen it from "
                        "the history to see more of it; /export saves all of it.",
                        "… bagian awal percakapan ini tidak ditampilkan ulang di tab ini (hemat memori). Buka lagi dari "
                        "Riwayat untuk melihat lebih banyak; /export menyimpan semuanya.") + "</span>\n"})
                for i in range(0, len(log), 100):
                    yield "".join(map(sse, log[i:i + 100]))
                if hub.status:  # tanpa seq lama: kalau tidak, browser membuangnya sebagai event basi
                    yield sse({**hub.status, "seq": 0})
                yield sse({"type": "ready"})  # akhir putar ulang: mulai dari sini event adalah kejadian baru
                while True:
                    try:
                        ev = await asyncio.wait_for(q.get(), PING_EVERY)
                    except asyncio.TimeoutError:  # an event, not an SSE comment: the page must see it (PING_EVERY)
                        yield sse({"type": "ping"})
                        continue
                    out = []
                    while ev is not None:  # everything that is there: an older conversation arrives as thousands of events
                        out.append(sse(ev))
                        if q.empty() or len(out) >= 100:
                            break
                        ev = q.get_nowait()
                    if out:
                        yield "".join(out)
                    if ev is None:
                        break
            finally:
                hub.clients.discard(q)

        headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        away = request.client is not None and request.client.host not in loopback  # another device: a phone, for example
        if away and "gzip" in (request.headers.get("accept-encoding") or "").lower():
            return StreamingResponse(packed(gen()), media_type="text/event-stream", headers={**headers, "Content-Encoding": "gzip"})
        return StreamingResponse(gen(), media_type="text/event-stream", headers=headers)

    async def api(request: Any) -> Any:
        if not (host_ok(request) and token_ok(request.headers.get("x-ccmini-token"))):
            return JSONResponse({"ok": False, "error": "forbidden"}, status_code=403)
        try:
            size = int(request.headers.get("content-length") or 0)
        except ValueError:
            size = 0
        if size > UPLOAD_MAX * 3 // 2:  # base64 dari file 25 MB ~ 34 MB; lebih dari itu ditolak sebelum dibaca
            mb = UPLOAD_MAX // 1024 // 1024
            return JSONResponse({"ok": False, "error": T(f"File too large (max {mb} MB).", f"File terlalu besar (maks {mb} MB).")},
                                status_code=413)
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        return JSONResponse(await app.handle_api(request.path_params["action"], body))

    async def upload_file(request: Any) -> Any:
        """Pratinjau gambar lampiran di gelembung pesan. Hanya file gambar di dalam UPLOAD_DIR, dengan Content-Type
        tetap dari ekstensinya (bukan HTML/SVG: tidak ada yang bisa dijalankan browser dari sini)."""
        if not (host_ok(request) and (token_ok(request.cookies.get(cookie)) or token_ok(request.query_params.get("t")))):
            return PlainTextResponse("forbidden", status_code=403)
        data = await asyncio.to_thread(read_upload_image, request.query_params.get("p") or "")
        if data is None:
            return PlainTextResponse("not found", status_code=404)
        return Response(data[0], media_type=data[1], headers={
            "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'", "Content-Disposition": "inline"})

    async def backup_download(request: Any) -> Any:
        """The backup file that the GUI's sheet just made (86_backup): a download, so the cookie is the permission."""
        file = backup_file(request.path_params.get("fid")) if host_ok(request) and token_ok(request.cookies.get(cookie)) else None
        if file is None:
            return PlainTextResponse("not found", status_code=404)
        return FileResponse(file, media_type="application/zip", filename=backup_name(), headers={
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    async def restore_upload(request: Any) -> Any:
        if not (host_ok(request) and token_ok(request.headers.get("x-ccmini-token"))):
            return JSONResponse({"ok": False, "error": "forbidden"}, status_code=403)
        return JSONResponse(await receive_backup(request))

    async def preview(request: Any) -> Any:
        """A diagram, HTML preview or PDF (84_gui_preview). No token: the long random id is the permission, so the
        sandboxed frame never sees the token."""
        if not host_ok(request):
            return PlainTextResponse("forbidden", status_code=403)
        pid, name = str(request.path_params.get("pid") or ""), str(request.path_params.get("name") or "")
        out = await asyncio.to_thread(preview_response, pid, name, re.sub(r"[^\w.:-]", "", request.headers.get("host") or ""))  # may download Mermaid
        if out is None:
            return PlainTextResponse("not found", status_code=404)
        return Response(out[0], media_type=out[1], headers=out[2])

    async def library(request: Any) -> Any:
        """KaTeX for the page (03_page_libs). With the page's cookie: another site can't find out that this app runs here."""
        lib, name = str(request.path_params.get("lib") or ""), str(request.path_params.get("name") or "")
        ok = host_ok(request) and token_ok(request.cookies.get(cookie))
        data = await asyncio.to_thread(page_lib, lib, name) if ok else None
        if data is None:
            return PlainTextResponse("not found", status_code=404)
        kind = {"js": "text/javascript", "css": "text/css"}.get(name.rsplit(".", 1)[-1], "font/woff2")
        return Response(data, media_type=kind, headers={"Cache-Control": "private, max-age=31536000, immutable",
                                                        "X-Content-Type-Options": "nosniff", "Cross-Origin-Resource-Policy": "same-origin"})

    async def font(request: Any) -> Any:
        """Huruf GUI (Geist). Tanpa token: isinya publik dan tidak mengandung data user."""
        if not host_ok(request):
            return PlainTextResponse("forbidden", status_code=403)
        name = str(request.path_params.get("name") or "")
        data = GUI_FONTS.get(name[:-6] if name.endswith(".woff2") else "")
        if data is None:
            return PlainTextResponse("not found", status_code=404)
        return Response(base64.b64decode(data), media_type="font/woff2", headers={
            "Cache-Control": "public, max-age=604800, immutable", "X-Content-Type-Options": "nosniff"})

    return Starlette(routes=[Route("/", page), Route("/events", events), Route("/upload", upload_file), Route("/font/{name}", font), Route("/lib/{lib}/{name:path}", library), Route("/preview/{pid}", preview),
                             Route("/preview/{pid}/{name}", preview), Route("/backup/{fid}", backup_download),
                             Route("/restore", restore_upload, methods=["POST"]),
                             Route("/api/{action}", api, methods=["POST"])])


async def start_web_server(make_app: Any, port: int, host: str = "127.0.0.1", patience: float = 0) -> tuple[Any, asyncio.Task, int]:
    """Jalankan uvicorn di event loop ini, di host (bawaan 127.0.0.1). Kalau port terpakai, coba port berikutnya.
    make_app(port) membuat aplikasinya setelah port-nya pasti. With --host <address> or tailscale the server also listens
    on 127.0.0.1, on the same port: the window on this computer and the first URL in the terminal use that address.
    patience: seconds to wait for `port` itself first (after a restart the old process may still hold it, and the open
    page only knows that address)."""
    import socket

    import uvicorn

    class QuietServer(uvicorn.Server):  # Ctrl+C diurus script ini sendiri, bukan uvicorn
        def install_signal_handlers(self) -> None:
            pass

        @contextlib.contextmanager
        def capture_signals(self) -> Any:
            yield

    hosts = [host] if host in ("127.0.0.1", "0.0.0.0") else [host, "127.0.0.1"]

    def bound(cand: int) -> list[Any]:
        """A socket on every address, all on one port; [] when that port is taken."""
        socks: list[Any] = []
        try:
            for h in hosts:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                socks.append(s)
                if not WINDOWS:  # di Windows SO_REUSEADDR malah membolehkan dua proses memakai port yang sama
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((h, socks[0].getsockname()[1] if len(socks) > 1 else cand))
            return socks
        except OSError as e:
            for s in socks:
                s.close()
            if isinstance(e, socket.gaierror) or e.errno in (errno.EADDRNOTAVAIL, 10049):  # 10049: the same on Windows
                own = ", ".join(local_ips()) or "-"
                raise SystemExit(T(f"--host {host}: this computer doesn't have that address. Its addresses: {own}",
                                   f"--host {host}: komputer ini tidak punya alamat itu. Alamatnya: {own}")) from None
            return []

    until, socks = time.monotonic() + patience, []
    while patience and not (socks := bound(port)) and time.monotonic() < until:
        await asyncio.sleep(0.25)
    for cand in [port, *range(port + 1, min(port + 20, 65536)), 0] if port else [0] * 5:  # ports stop at 65535
        socks = socks or bound(cand)
        if socks:
            break
    if not socks:
        raise OSError(T("no free port for the GUI", "tidak ada port kosong untuk GUI"))
    port = socks[0].getsockname()[1]
    config = uvicorn.Config(make_app(port), log_level="warning", access_log=False, lifespan="off", timeout_graceful_shutdown=1,
                            server_header=False)
    server = QuietServer(config)
    task = asyncio.ensure_future(server.serve(sockets=socks))
    for _ in range(200):
        if server.started or task.done():
            break
        await asyncio.sleep(0.05)
    if task.done():
        task.result()  # lempar error start-nya
    return server, task, port


def open_browser(url: str) -> bool:
    """Buka GUI sebagai jendela aplikasi (Edge/Chrome --app: tanpa address bar & tab); kalau tidak ada, browser bawaan."""
    cands: list[Path] = []
    if WINDOWS:
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if base:
                cands += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                          Path(base) / "Google/Chrome/Application/chrome.exe"]
    elif sys.platform == "darwin":
        cands += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                  Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                  Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    else:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return False  # server tanpa layar: buka lewat SSH tunnel
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
            found = shutil.which(name)
            if found:
                cands.append(Path(found))
    for exe in cands:
        if exe.is_file():
            try:
                subprocess.Popen([str(exe), f"--app={url}"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=not WINDOWS)
                return True
            except OSError:
                continue
    try:
        import webbrowser

        return webbrowser.open(url)
    except Exception:
        return False


async def status_ticker(ui: WebUI, hub: WebHub) -> None:
    """Kirim status (spinner, mode, biaya, antrean, tugas background) ke browser setiap kali berubah."""
    last = None
    while True:
        try:
            snap = ui.status_snapshot()
        except Exception:
            snap = last
        if snap != last:
            hub.emit("status", snap)
            last = snap
        await asyncio.sleep(0.25)


REOPEN = object()  # in a stopped conversation's message box: "Try again" was pressed
MAX_SLOTS = 8  # percakapan paralel di GUI (tiap percakapan = satu proses Claude Code)


class GuiSlot:
    """Satu percakapan di GUI: UI, aliran event ke browser, Console, dan task loop percakapannya sendiri."""

    def __init__(self, app: "GuiApp", num: int, args: argparse.Namespace, repo: Path | None = None):
        self.app, self.id = app, f"s{num}"
        self.hub = WebHub()
        self.hub.loop = app.loop
        self.ui = WebUI(repo or app.repo, args, self.hub)
        self.ui.slot_id = self.id
        self.ui.app = app  # type: ignore[attr-defined]
        self.console = WebConsole(self.hub.emit)
        self.task: asyncio.Task | None = None


class GuiApp:
    """Beberapa percakapan sekaligus di satu server GUI (seperti "threads" di T3 Code): percakapan baru atau
    percakapan lama bisa dibuka selagi percakapan lain masih bekerja, tanpa menghentikannya."""

    def __init__(self, repo: Path, args: argparse.Namespace, loop: asyncio.AbstractEventLoop):
        self.repo, self.args, self.loop = repo, args, loop
        self.slots: dict[str, GuiSlot] = {}
        self.seq = 0
        self.done = asyncio.Event()
        self.error: BaseException | None = None
        self.closed_cost = 0.0  # biaya percakapan yang sudah ditutup (tetap dihitung untuk --budget)
        self.share_urls: list[str] = []  # token URLs for other devices (--host); the GUI shows the first as a QR code
        self.budget_hit = False
        self.update = GuiUpdate(self)
        self.handoff: dict[str, Any] | None = None  # set: the GUI closes to restart with the version just installed (state())

    def state(self) -> dict[str, Any]:
        """The conversations of this run, for the process that takes over after an update (restart_program)."""
        return {"slots": [handoff_row(sl) for sl in self.slots.values()], "seq": self.seq, "closed_cost": self.closed_cost,
                "repo": str(self.repo), "worktree": getattr(self.args, "worktree_info", None), "from": VERSION}

    def total_cost(self) -> float:
        """Biaya semua percakapan GUI di run ini (yang terbuka + yang sudah ditutup)."""
        return self.closed_cost + sum(sl.ui.cost_total + sl.ui.cost_live for sl in self.slots.values())

    def budget_left(self) -> float | None:
        return None if not self.args.budget else self.args.budget - self.total_cost()

    async def budget_guard(self) -> None:
        """--budget berlaku untuk semua percakapan bersama: begitu totalnya habis, giliran yang jalan dihentikan dan
        pesan baru ditolak (batas per proses dari SDK hanya melihat proses itu sendiri)."""
        while True:
            await asyncio.sleep(1)
            left = self.budget_left()
            if left is None or left > 0 or self.budget_hit:
                continue
            self.budget_hit = True
            for sl in list(self.slots.values()):
                ui = sl.ui
                token = _CONSOLE_VAR.set(sl.console)
                try:
                    if ui.busy() or ui.auto_running():
                        ui.interrupt_turn()
                        ui.interrupt_auto()
                    budget, used = self.args.budget, self.total_cost()
                    console.print(T(f"[red]✗ The ${budget} budget for all conversations is used up (spent ${used:.4f}). "
                                    "The turn was stopped; run again with a larger --budget to continue.[/]",
                                    f"[red]✗ Budget ${budget} untuk semua percakapan sudah habis "
                                    f"(terpakai ${used:.4f}). Giliran dihentikan; jalankan ulang dengan --budget "
                                    "yang lebih besar untuk melanjutkan.[/]"))
                finally:
                    _CONSOLE_VAR.reset(token)

    def get(self, slot_id: Any) -> GuiSlot:
        return self.slots.get(str(slot_id or "")) or next(iter(self.slots.values()))

    def spawn(self, resume_id: str | None = None, cont: bool = False, like: GuiSlot | None = None,
              repo: Path | None = None, worktree: dict[str, str] | None = None) -> GuiSlot:
        """Percakapan baru (atau lanjutan resume_id) dengan model/mode/effort yang sama seperti `like`; repo/worktree:
        percakapan itu jalan di worktree terpisah."""
        self.seq += 1
        args = copy.copy(like.ui.args if like else self.args)
        args.resume, args.cont = None, False
        if worktree is not None:
            args.worktree_info = worktree
        elif repo is not None:  # another project folder: not the worktree the copied conversation runs in
            args.worktree_info = None
        left = self.budget_left()
        if left is not None:  # batas per proses = sisa budget bersama
            args.budget = round(max(left, 0.01), 4)
        slot = GuiSlot(self, self.seq, args, repo)
        self.slots[slot.id] = slot
        slot.task = asyncio.ensure_future(self.run_slot(slot, resume_id, cont))
        return slot

    async def run_slot(self, slot: GuiSlot, rid: str | None, cont: bool, again: dict[str, Any] | None = None) -> None:
        _CONSOLE_VAR.set(slot.console)  # semua output percakapan ini (dan task turunannya) ke tab-nya sendiri
        ui, hub = slot.ui, slot.hub
        ticker = asyncio.ensure_future(status_ticker(ui, hub))
        sleeper = asyncio.ensure_future(hibernate_watch(ui))
        try:
            if cont and not rid:  # -c: lembar riwayat percakapan terakhir ikut ditampilkan
                latest = await asyncio.to_thread(session_infos, self.repo, 1)
                if latest:
                    ui.new_view("resume", latest[0].session_id)
            if rid:
                ui.new_view("resume", rid)
            if again:  # this conversation was open before the restart after an update
                after_restart(slot, again)
            while True:
                try:
                    ui.awake_since = time.time()
                    action = await session(ui, rid, cont)
                    done, rid = after_session(ui, action, self.repo)
                    if isinstance(action, tuple) and action[0] == "sleep":
                        done = not await hibernate_wait(ui)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    if self.stops_everything(slot, e):
                        raise
                    done, rid = await self.slot_stuck(slot, e, ui.session_id or rid)
                cont = False
                if done:  # /exit (tombol Keluar) dari percakapan mana pun menutup seluruh GUI
                    self.finish()
                    return
        except asyncio.CancelledError:
            raise
        except BaseException as e:
            if not isinstance(e, KeyboardInterrupt):
                text = explain_error(e, ui.args.buffer_mb) if isinstance(e, Exception) else str(e)
                hub.emit("fatal", {"text": T(f"claude-code-mini stopped because of an error: {text}",
                                            f"claude-code-mini berhenti karena error: {text}")})
            self.finish(e)
        finally:
            ticker.cancel()
            sleeper.cancel()

    def stops_everything(self, slot: GuiSlot, err: BaseException) -> bool:
        """Close the whole GUI for this error? Only when no conversation can run: the wrong account would be billed,
        the engine is missing, or the first conversation never got going (the terminal then shows what to check)."""
        if isinstance(err, (WrongAuthSource, CLINotFoundError)):
            return True
        return len(self.slots) == 1 and not getattr(slot.ui, "was_connected", False)

    async def slot_stuck(self, slot: GuiSlot, err: Exception, rid: str | None) -> tuple[bool, str | None]:
        """One conversation can't go on (its folder is gone, its Claude process keeps stopping): say why in that
        conversation, keep the others running, and wait until the user tries again with the button or a message.
        Returns (close the GUI?, session id to continue with), like after_session."""
        ui, box = slot.ui, slot.ui.prompt._box()
        LOG.error("percakapan %s berhenti: %s: %s", slot.id, type(err).__name__, err)
        why = explain_error(err, ui.args.buffer_mb)
        if not ui.repo.is_dir():
            why = T(f"The folder {ui.repo} no longer exists. Put it back and try again, or continue in another conversation.",
                    f"Folder {ui.repo} sudah tidak ada. Kembalikan foldernya lalu coba lagi, atau lanjut di percakapan lain.")
        unsent = [*ui.prompt.queue]
        ui.prompt.queue.clear()
        while not box.empty():  # a message that was waiting goes back to the message box instead of getting lost
            item = box.get_nowait()
            if isinstance(item, EOFError):
                return True, None
            if isinstance(item, str):
                unsent.append(item)
        ui.on_reconnect()
        ui.failures = 0
        ui.client = None  # model, mode and effort can still be changed: they apply when it is reopened
        text = clip(oneline(T(f"This conversation stopped: {why}", f"Percakapan ini berhenti: {why}")), 500)
        ui.stuck, ui.stuck_n = text, ui.stuck_n + 1  # the page shows it with a "Try again" button (status_snapshot)
        console.print(f"[red]✗ {rich_escape(text)}[/] " + T(
            "[dim]Your other conversations aren't affected. Try again with the button above, or send a message.[/]",
            "[dim]Percakapan lain tidak terpengaruh. Coba lagi dengan tombol di atas, atau kirim pesan.[/]"))
        if unsent:
            slot.hub.emit("prefill", {"text": "\n\n".join(unsent)})
        phone_notify(ui, "event", clip(text, 300))
        try:
            while True:
                item = await box.get()
                if isinstance(item, EOFError):  # Ctrl+C in the terminal closes the GUI
                    return True, None
                if item is REOPEN:
                    break
                if not isinstance(item, str):
                    continue
                word = item.strip().lower()
                if word in ("/exit", "/quit"):
                    return True, None
                if word in ("/clear", "/new"):
                    return after_session(ui, "clear", self.repo)
                box.put_nowait(item)
                break
        finally:
            ui.stuck = ""
        return False, rid

    def finish(self, err: BaseException | None = None) -> None:
        if err is not None and self.error is None:
            self.error = err
        self.done.set()

    def quit(self) -> None:
        """Quit (the page has already asked) or Ctrl+C: the app closes now, whatever its conversations are doing. As a
        message to a conversation it would wait there for the command or the question that is open."""
        for slot in self.slots.values():
            unsent = unsent_messages(slot.ui)
            if unsent:  # back to the message box, where the page keeps them as a draft
                slot.hub.emit("prefill", {"text": "\n\n".join(unsent), "again": True})
        self.finish()

    async def close_slot(self, slot_id: str) -> str:
        """Tutup satu percakapan (prosesnya dihentikan, percakapannya tetap tersimpan). "" kalau berhasil."""
        slot = self.slots.get(slot_id)
        if slot is None:
            return T("That conversation is already closed.", "Percakapan itu sudah ditutup.")
        if len(self.slots) == 1:
            return T("This is the only open conversation.", "Ini satu-satunya percakapan yang terbuka.")
        del self.slots[slot_id]
        self.closed_cost += slot.ui.cost_total
        if slot.task is not None:
            slot.task.cancel()
            with contextlib.suppress(BaseException):
                await slot.task
        slot.hub.emit("bye", {"closed": True})
        await asyncio.sleep(0.1)
        slot.hub.close()
        return ""

    def summary(self) -> list[dict[str, Any]]:
        out = []
        for sl in self.slots.values():
            ui = sl.ui
            out.append({"id": sl.id, "title": ui.slot_title or T("New conversation", "Percakapan baru"), "session": ui.session_id or "",
                        "worktree": (ui.worktree or {}).get("name", ""),
                        "folder": "" if ui.repo == self.repo or ui.worktree else ui.repo.name,  # another project
                        "busy": bool(ui.working()), "asking": bool(ui.waiters),
                        "sleeping": bool(getattr(ui, "sleeping", False)), "stuck": getattr(ui, "stuck", ""),
                        "tasks": len(ui.running_bg()), "cost": f"${ui.cost_total:.4f}"})
        return out

    async def handle_api(self, action: str, body: dict[str, Any]) -> dict[str, Any]:
        """Aksi tingkat aplikasi (daftar/buka/tutup percakapan); selebihnya diteruskan ke percakapan `body.slot`."""
        if action == "slots":
            return {"ok": True, "items": self.summary()}
        if action == "update":  # the bar at the top: look for a new version, install it, restart
            return await self.update.api(str(body.get("op") or ""), body)
        if action == "backup":  # menu "Back up and restore"
            return await gui_backup_api(self, body)
        if action == "alive":  # a phone that woke up asks for a sign of life on its event stream (see PING_EVERY)
            for q in list(self.get(body.get("slot")).hub.clients):
                q.put_nowait({"type": "ping"})
            return {"ok": True}
        if action == "lang":  # one language for the whole app: every conversation tab switches together
            code = lang_code(body.get("lang"))
            if code is None:
                return {"ok": False, "error": T("unknown language", "bahasa tidak dikenal")}
            set_lang(code)
            for sl in list(self.slots.values()):
                sl.ui.language_changed()
            return {"ok": True, "lang": code}
        if action == "share":  # menu "Buka di ponsel": alamat untuk perangkat lain (--host) + kode QR-nya
            return {"ok": True, "urls": self.share_urls, "qr": qr_rows(self.share_urls[0]) if self.share_urls else []}
        if action == "projects":
            slot = self.get(body.get("slot"))
            return {"ok": True, "items": await asyncio.to_thread(recent_projects, slot.ui.repo)}
        if action == "spawn":  # berlaku untuk semua cara membuka percakapan: budget bersama harus masih tersisa
            left = self.budget_left()
            if left is not None and left <= 0:
                return {"ok": False, "error": T(f"The ${self.args.budget} budget for all conversations is used up.",
                                                f"Budget ${self.args.budget} untuk semua percakapan sudah habis.")}
        if action == "spawn" and body.get("project"):  # "Ganti proyek": percakapan baru di folder proyek lain
            try:
                path = Path(str(body.get("project"))).expanduser().resolve()
                found = path.is_dir()
            except (OSError, RuntimeError):
                found = False
            if not found:
                return {"ok": False, "error": T("That folder doesn't exist.", "Folder itu tidak ada.")}
            if len(self.slots) >= MAX_SLOTS:
                return {"ok": False, "error": T(f"At most {MAX_SLOTS} parallel conversations. Close one first.",
                                                f"Maksimal {MAX_SLOTS} percakapan paralel. Tutup salah satu dulu.")}
            await asyncio.to_thread(remember_project, path)
            return {"ok": True, "slot": self.spawn(like=self.get(body.get("slot")), repo=path).id, "project": path.name}
        if action == "spawn":
            from_slot = self.get(body.get("slot"))
            sid = str(body.get("resume") or "")
            # worktree baru dibuat dari proyek percakapan yang sedang dilihat, bukan selalu dari folder awal GUI
            base = Path(from_slot.ui.worktree["top"]) if (from_slot.ui.worktree or {}).get("top") else from_slot.ui.repo
            if body.get("worktree") and not sid:  # percakapan baru di worktree sendiri: tidak bentrok file
                if len(self.slots) >= MAX_SLOTS:
                    return {"ok": False, "error": T(f"At most {MAX_SLOTS} parallel conversations. Close one first.",
                                                f"Maksimal {MAX_SLOTS} percakapan paralel. Tutup salah satu dulu.")}
                name = slugify(str(body.get("name") or "")) if body.get("name") else "paralel-" + time.strftime("%H%M%S")
                setup = str(body.get("setup") or "")
                acts, src = await asyncio.to_thread(worktree_setup_actions, base)
                if acts and not setup and not await asyncio.to_thread(setup_trusted, str(base), acts):
                    # command dari file proyek: browser bertanya dulu, lalu mengirim ulang dengan pilihannya
                    return {"ok": False, "confirm_setup": True, "question": setup_question(acts, src),
                            "commands": [{"name": str(a["name"])[:80], "command": clip(str(a["command"]), 300)} for a in acts],
                            "options": [{"value": v, "label": lab, "note": note} for v, lab, note in setup_options()]}
                try:
                    path, info = await asyncio.to_thread(setup_worktree, base, name)
                except SystemExit as e:  # setup_worktree melapor kesalahan lewat SystemExit (dipakai juga oleh CLI)
                    return {"ok": False, "error": str(e).lstrip("✗ ").strip() or T("Could not create the worktree.", "Worktree gagal dibuat.")}
                if info.get("created"):
                    await asyncio.to_thread(run_worktree_setup, path, "", lambda _acts, _src: setup)
                return {"ok": True, "slot": self.spawn(like=from_slot, repo=path, worktree=info).id,
                        "worktree": info["name"], "branch": info["branch"]}
            if sid:
                open_in = next((sl for sl in self.slots.values() if sl.ui.session_id == sid), None)
                if open_in is not None:  # sudah terbuka di percakapan lain: pindah ke sana saja
                    return {"ok": True, "slot": open_in.id}
                if await asyncio.to_thread(find_session, from_slot.ui.repo, sid) is None:
                    return {"ok": False, "error": T("That conversation isn't in this folder.", "Percakapan itu tidak ada di folder ini.")}
            if len(self.slots) >= MAX_SLOTS:
                return {"ok": False, "error": T(f"At most {MAX_SLOTS} parallel conversations. Close one first.",
                                                f"Maksimal {MAX_SLOTS} percakapan paralel. Tutup salah satu dulu.")}
            # percakapan baru ikut folder percakapan yang sedang dilihat (proyek lain / worktree tetap di tempatnya)
            same = from_slot.ui.repo == self.repo
            return {"ok": True, "slot": self.spawn(sid or None, like=from_slot, repo=None if same else from_slot.ui.repo,
                                                   worktree=None if same else (from_slot.ui.worktree or None)).id}
        if action == "close":
            err = await self.close_slot(str(body.get("id") or ""))
            return {"ok": not err, "error": err, "items": self.summary()}
        if action == "send" and str(body.get("text") or "").strip().lower() in ("/exit", "/quit"):
            self.quit()
            return {"ok": True}
        slot = self.get(body.get("slot"))
        if action == "reopen":  # "Try again" on a conversation that stopped (slot_stuck)
            if getattr(slot.ui, "stuck", ""):
                slot.ui.prompt.submit(REOPEN)
            return {"ok": True}
        if action == "send" and self.budget_hit:
            return {"ok": False, "error": T(f"The ${self.args.budget} budget for all conversations is used up.",
                                                f"Budget ${self.args.budget} untuk semua percakapan sudah habis.")}
        if action == "delete" and any(sl.ui.session_id == str(body.get("id") or "") for sl in self.slots.values()):
            return {"ok": False, "error": T("That conversation is open. Close it from the Running list first.",
                                            "Percakapan itu sedang terbuka. Tutup dulu dari daftar Sedang berjalan.")}
        token = _CONSOLE_VAR.set(slot.console)  # output perintah dari browser ke tab percakapan itu
        try:
            return await slot.ui.handle_api(action, body)
        finally:
            _CONSOLE_VAR.reset(token)


def local_ips() -> list[str]:
    """IPv4 komputer ini yang bisa dihubungi perangkat lain (bukan loopback)."""
    import socket
    ips: list[str] = []
    mac = sys.platform == "darwin"
    with contextlib.suppress(OSError):  # IP keluar utama (tidak ada paket yang benar-benar dikirim)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1" if mac else "10.255.255.255", 1))
            ips.append(s.getsockname()[0])
    if mac:  # looking up the computer's own name makes macOS ask "Allow Python to find devices on local networks?"
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            r = subprocess.run(["/sbin/ifconfig"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
            ips += re.findall(r"^\s+inet (?!169\.254\.)(\d+\.\d+\.\d+\.\d+) ", r.stdout, re.M)
    else:
        with contextlib.suppress(OSError):
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                ips.append(str(info[4][0]))
    ts = tailscale_ip()
    if ts:
        ips.append(ts)
    return [ip for ip in dict.fromkeys(ips) if ip and not ip.startswith("127.")]


def tailscale_ip() -> str:
    exe = shutil.which("tailscale") or ("/Applications/Tailscale.app/Contents/MacOS/Tailscale"
                                        if Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale").exists() else "")
    if not exe:
        return ""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        r = subprocess.run([exe, "ip", "-4"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.split()[0]
    return ""


def gui_bind(args: argparse.Namespace) -> tuple[str, set[str], bool, list[str]]:
    """--host -> (alamat bind, nama host yang diterima, semua IP diterima?, URL IP untuk perangkat lain)."""
    import socket
    host = (getattr(args, "host", None) or "127.0.0.1").strip()
    extra = {h.strip().lower() for h in (getattr(args, "allow_host", None) or []) if h.strip()}
    if host in ("127.0.0.1", "localhost", "::1"):
        return "127.0.0.1", extra, False, []
    if host.lower() == "tailscale":
        host = tailscale_ip()
        if not host:
            raise SystemExit(T("--host tailscale: no Tailscale IP found. Make sure Tailscale is installed and connected "
                               "(tailscale ip -4).",
                               "--host tailscale: IP Tailscale tidak ditemukan. Pastikan Tailscale terpasang dan tersambung "
                               "(tailscale ip -4)."))
    name = socket.gethostname().lower()
    extra |= {host.lower(), name, name.split(".")[0], name.split(".")[0] + ".local"}
    if host == "0.0.0.0":
        return host, extra, True, local_ips()
    return host, extra, False, [host]


def process_runs(pid: int) -> bool:
    if WINDOWS:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype, k32.OpenProcess.argtypes = wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.WaitForSingleObject.argtypes, k32.CloseHandle.argtypes = [wintypes.HANDLE, wintypes.DWORD], [wintypes.HANDLE]
        handle = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() == 5  # access denied: it is there
        try:
            return k32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT: not ended
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


async def quit_with_window(app: GuiApp, pid: int) -> None:
    """The desktop app (desktop/) runs this in the background. When its window is gone without saying so (it crashed, or was ended
    in the task manager), nobody could stop Claude any more: close, as with Quit."""
    while process_runs(pid):
        await asyncio.sleep(2)
    LOG.info("jendela aplikasi (pid %s) sudah tidak ada: GUI ditutup", pid)
    app.quit()


def run_gui(repo: Path, args: argparse.Namespace, resume_id: str | None, continue_last: bool, again: dict[str, Any] | None = None) -> WebUI:
    """Mode --gui: server web lokal + percakapan Claude (bisa beberapa sekaligus) di event loop yang sama, sampai
    /exit atau Ctrl+C di terminal. again: this process takes over from the version before an update (take_handoff)."""
    global console
    term = console
    token = str(again["token"]) if again else secrets.token_urlsafe(24)
    result: list[WebUI] = []
    handoff: list[dict[str, Any]] = []

    async def main_coro() -> None:
        global console
        app = GuiApp(repo, args, asyncio.get_running_loop())
        server = task = None
        try:
            console = _SlotConsole(term)  # tiap percakapan menulis ke tab-nya sendiri (lihat GuiApp.run_slot)
            if getattr(args, "update_note", ""):
                app.update.state, app.update.line = "failed", args.update_note
            back = restore_slots(app, again) if again else []
            first = back[0] if back else app.spawn(resume_id, continue_last)
            result.append(first.ui)
            # cookie per port: dua GUI di port berbeda tidak saling menimpa
            launch = [secrets.token_urlsafe(18)]
            bind, extra, any_ip, lan_ips = gui_bind(args)
            server, task, port = await start_web_server(
                lambda p: build_web_app(app, token, f"ccmini_{p}", launch, extra, any_ip), args.port, bind,
                RESTART_PORT_WAIT if again else 0)
            url = f"http://127.0.0.1:{port}/?t={token}"
            # Browser dibuka dengan kode sekali pakai: baris perintah proses browser bisa dilihat proses lain (ps),
            # token permanennya tidak ikut di sana. URL ber-token hanya dicetak di terminal ini.
            # After a restart the page that is still open finds this process by itself, unless the port had to change.
            wanted = bool(again.get("browser")) and port != args.port if again else not args.no_browser
            opened = wanted and open_browser(f"http://127.0.0.1:{port}/?c={launch[0]}")
            if again:
                term.print(T(f"[green]✓ Restarted with version {VERSION}[/] [dim](was {rich_escape(str(again.get('from')))})[/]",
                             f"[green]✓ Dimulai ulang dengan versi {VERSION}[/] [dim](tadinya {rich_escape(str(again.get('from')))})[/]"))
            term.print(f"[bold cyan]⚛ claude-code-mini GUI[/] · 📂 {rich_escape(str(repo))}")
            term.print(f"  {url}", soft_wrap=True, highlight=False)
            term.print("[dim]  " + (T("The browser is open. ", "Browser sudah dibuka. ") if opened or again
                                    else T("Open the URL above in a browser. ", "Buka URL di atas di browser. "))
                       + T("Keep this terminal open; Ctrl+C (or /exit in the GUI) to stop.[/]",
                           "Biarkan terminal ini terbuka; Ctrl+C (atau /exit di GUI) untuk berhenti.[/]"))
            if not opened and not lan_ips:
                term.print(T(f"[dim]  On a server: run on your computer  ssh -L {port}:127.0.0.1:{port} user@server  "
                             "then open that URL in a browser.[/]",
                             f"[dim]  Di server: jalankan di komputermu  ssh -L {port}:127.0.0.1:{port} user@server  "
                             "lalu buka URL itu di browser.[/]"), soft_wrap=True)
            if lan_ips:
                term.print(T("[bold]  From a phone / another computer:[/]", "[bold]  Dari HP / komputer lain:[/]"))
                for ip in lan_ips:
                    term.print(f"    http://{ip}:{port}/?t={token}", soft_wrap=True, highlight=False)
                app.share_urls = [f"http://{ip}:{port}/?t={token}" for ip in lan_ips]
                qr = "" if os.environ.get("CCMINI_NO_QR") else qr_text(app.share_urls[0])
                if qr:  # scan instead of typing the token URL
                    term.print(T("[dim]  Scan with the phone's camera"
                                 + (f" (the first address, {lan_ips[0]})" if len(lan_ips) > 1 else "") + ":[/]",
                                 "[dim]  Pindai dengan kamera ponsel"
                                 + (f" (alamat pertama, {lan_ips[0]})" if len(lan_ips) > 1 else "") + ":[/]"))
                    for line in qr.splitlines():  # dark on light whatever the terminal's colours: scanners expect that
                        term.print(Text("    ") + Text(line, style="black on white"), highlight=False)
                tailnet = any(ip.startswith("100.") for ip in lan_ips)
                term.print(T("[yellow]  ⚠ Anyone with this token URL can control Claude on this computer "
                             "(including running commands). Don't share it." + ("" if tailnet else
                             " The connection is unencrypted HTTP: use it only on a trusted network, or more safely over "
                             "Tailscale (--host tailscale).") + "[/]",
                             "[yellow]  ⚠ Siapa pun yang memegang URL ber-token ini bisa mengendalikan Claude di komputer ini "
                             "(termasuk menjalankan command). Jangan dibagikan." + ("" if tailnet else
                             " Koneksinya HTTP tanpa enkripsi: pakai hanya di jaringan tepercaya, atau lebih aman lewat "
                             "Tailscale (--host tailscale).") + "[/]"), soft_wrap=True)
                if args.mode == "bypassPermissions":
                    term.print(T("[bold red]  ⚠ YOLO mode + network access: commands run without asking. "
                                 "Strongly discouraged.[/]",
                                 "[bold red]  ⚠ Mode YOLO + akses dari jaringan: command dijalankan tanpa bertanya. "
                                 "Sangat tidak disarankan.[/]"), soft_wrap=True)
            stopping = False

            def request_stop() -> None:  # Ctrl+C pertama: tutup semua percakapan dengan rapi; kedua: paksa
                nonlocal stopping
                if stopping:
                    return
                stopping = True
                term.print(T("\n[dim]Closing the GUI… (Ctrl+C again to force)[/]", "\n[dim]Menutup GUI… (Ctrl+C sekali lagi untuk memaksa)[/]"))
                release()
                with contextlib.suppress(ValueError):
                    signal.signal(signal.SIGINT, signal.default_int_handler)
                app.quit()

            release = on_ctrl_c(asyncio.get_running_loop(), request_stop)
            await asyncio.to_thread(clean_uploads)

            helpers = [asyncio.ensure_future(app.update.watch()), asyncio.ensure_future(app.budget_guard())]
            if os.environ.get("CCMINI_WINDOW_PID", "").isdigit():
                helpers.append(asyncio.ensure_future(quit_with_window(app, int(os.environ["CCMINI_WINDOW_PID"]))))
            await app.done.wait()
            for h in helpers:
                h.cancel()
            if app.handoff is not None and app.error is None:
                handoff.append({**app.handoff, "token": token, "port": port, "browser": bool(again.get("browser") if again else not args.no_browser)})
        finally:
            slots = list(app.slots.values())
            for sl in slots:  # percakapan lain yang masih jalan ikut ditutup (prosesnya dihentikan dengan rapi)
                if sl.task is not None and not sl.task.done():
                    sl.task.cancel()
            await asyncio.gather(*(sl.task for sl in slots if sl.task is not None), return_exceptions=True)
            console = term
            for sl in slots:
                sl.hub.emit("bye", {"restart": True} if handoff else {})
            await asyncio.sleep(0.3)
            for sl in slots:
                sl.hub.close()
            if server is not None:
                server.should_exit = True
                with contextlib.suppress(BaseException):
                    await asyncio.wait_for(task, 5)
            if slots and result and all(sl.ui is not result[0] for sl in slots):
                result[0] = slots[0].ui  # percakapan pertama sudah ditutup: main() melaporkan yang masih terbuka
            for sl in slots if not handoff else []:  # percakapan lain yang masih terbuka: cara melanjutkannya (yang utama dicetak main())
                if result and sl.ui is not result[0] and sl.ui.session_id:
                    other = rich_escape(clip(sl.ui.slot_title or sl.id, 50))
                    term.print(T(f"[dim]Other conversation ({other}):[/]  ", f"[dim]Percakapan lain ({other}):[/]  ")
                               + f"{self_command()} {quote_arg(str(repo))} --gui --resume {sl.ui.session_id}",
                               soft_wrap=True)
        if app.error is not None:
            raise app.error

    try:
        asyncio.run(main_coro())
    except KeyboardInterrupt:
        console = term
        term.print(T("\n[dim]GUI stopped.[/]", "\n[dim]GUI dihentikan.[/]"))
        handoff.clear()
    if handoff:
        restart_program(args, handoff[0])
    return result[0] if result else WebUI(repo, args, WebHub())


def after_session(ui: UI, action: Any, repo: Path) -> tuple[bool, str | None]:
    """Sesudah satu proses Claude selesai: (selesai?, session id untuk proses berikutnya)."""
    if action == "exit":
        return True, None
    if action == "clear":
        had_goal, cost = ui.goal, ui.cost_total
        ui.reset()
        ui.cost_base = cost  # biaya yang sudah keluar di sesi ini tetap terhitung (seperti saat /resume)
        ui.pending_context.clear()  # output !command / catatan milik percakapan lama
        ui.new_view("clear", None)
        if had_goal or not getattr(ui, "gui", False):  # GUI: lembar baru yang kosong sudah cukup jelas
            goal = rich_escape(clip(oneline(had_goal.condition), 60)) if had_goal else ""
            console.print(T("[dim]✻ New conversation started (old context dropped"
                            + (f' · goal "{goal}" cancelled too' if had_goal else "") + ")[/]",
                            "[dim]✻ Percakapan baru dimulai (konteks lama dibuang"
                            + (f' · goal "{goal}" ikut dibatalkan' if had_goal else "") + ")[/]"))
        return False, None
    if isinstance(action, tuple) and action[0] == "branch":  # /fork
        return after_branch(ui, action[1])
    if isinstance(action, tuple) and action[0] == "sleep":  # GUI: idle, Claude process stopped; resumes on the next message
        return False, action[1]
    if isinstance(action, tuple) and action[0] == "fork":  # /edit: cabang baru sampai sebelum pesan yang diedit
        cost = ui.cost_total
        fork = getattr(ui, "fork_at", None)
        ui.reset()
        ui.cost_base = cost
        ui.pending_context.clear()
        ui.view_until = fork[0] if fork else None  # type: ignore[attr-defined]
        ui.new_view("resume", action[1])
        ui.view_until = None  # type: ignore[attr-defined]
        console.print(T("[dim]✎ Conversation rewound to before that message (a new branch; the original stays in the "
                        "history). Edit the message and send it.[/]",
                        "[dim]✎ Percakapan dikembalikan ke sebelum pesan itu (cabang baru; percakapan aslinya tetap ada di "
                        "riwayat). Ubah pesannya lalu kirim.[/]"))
        return False, action[1]
    if isinstance(action, tuple) and action[0] == "resume":
        cost, had_goal = ui.cost_total, ui.goal
        ui.reset()
        ui.cost_base = cost
        ui.pending_context.clear()
        ui.new_view("resume", action[1])
        goal = rich_escape(clip(oneline(had_goal.condition), 60)) if had_goal else ""
        console.print(T("[dim]✻ Earlier conversation resumed"
                        + (f' · goal "{goal}" stays saved in the previous conversation' if had_goal else "") + "[/]",
                        "[dim]✻ Percakapan lama dilanjutkan"
                        + (f' · goal "{goal}" tetap tersimpan di percakapan tadi' if had_goal else "") + "[/]"))
        return False, action[1]
    # action == "recover": sambung ulang otomatis, lanjutkan percakapan yang sama
    ui.failures += 1
    if ui.failures > MAX_RECOVERY and getattr(ui, "gui", False):
        raise GaveUp(T(f"Claude's process stopped {ui.failures} times in a row.",
                       f"Proses Claude berhenti {ui.failures} kali berturut-turut."))
    if ui.failures > MAX_RECOVERY:
        console.print(T(f"[red]✗ Could not recover after {MAX_RECOVERY} attempts. Stopping.[/]",
                        f"[red]✗ Gagal pulih setelah {MAX_RECOVERY}x percobaan. Script dihentikan.[/]"))
        sys.exit(1)
    ui.on_reconnect()
    if ui.session_id:
        console.print(T(
            f"[yellow]🔄 Reconnecting ({ui.failures}/{MAX_RECOVERY})… the conversation continues, "
            "context is kept.[/]\n[dim]The last task was interrupted. Type 'continue' to carry on, "
            "or give other instructions.[/]",
            f"[yellow]🔄 Menyambung ulang ({ui.failures}/{MAX_RECOVERY})… percakapan dilanjutkan, "
            "konteks tetap ada.[/]\n[dim]Tugas terakhir terhenti. Ketik 'lanjutkan' untuk meneruskan, "
            "atau beri instruksi lain.[/]"
        ))
    else:
        console.print(T(f"[yellow]🔄 Reconnecting ({ui.failures}/{MAX_RECOVERY})… "
                        "(a new conversation; the old session wasn't saved yet)[/]",
                        f"[yellow]🔄 Menyambung ulang ({ui.failures}/{MAX_RECOVERY})… "
                        "(percakapan baru, sesi lama belum sempat tersimpan)[/]"))
    return False, ui.session_id


