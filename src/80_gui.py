
GUI_LOCKED_HTML = r'''<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>claude-code-mini</title>
<style>body{font:400 16px/24px system-ui,-apple-system,"Segoe UI",sans-serif;background:#000000;color:#EDEDED;display:flex;
align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px;box-sizing:border-box}
div{max-width:560px;padding:24px;border:1px solid rgba(255,255,255,.14);border-radius:16px;background:#181818}
b{color:#EDEDED;font-weight:600}code{font:400 14px/20px ui-monospace,Menlo,Consolas,monospace;color:#EDEDED}</style></head>
<body><div><p><svg viewBox="0 0 256 256" width="24" height="24" aria-hidden="true" style="vertical-align:-5px;margin-right:8px"><mask id="lka" maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256"><rect width="256" height="256" fill="#fff"/><g fill="#000"><circle cx="190.1" cy="85.7" r="22"/><circle cx="133.6" cy="203" r="22"/><circle cx="60.3" cy="95.4" r="22"/></g><path transform="rotate(-22 128 128)" d="M252 128A124 30 0 0 1 4 128" fill="none" stroke="#000" stroke-width="29"/></mask><mask id="lkb" maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256"><rect width="256" height="256" fill="#fff"/><g transform="rotate(-22 128 128) translate(128 128) scale(0.8) translate(-128 -128)" fill="none" stroke="#000" stroke-width="37.5"><ellipse cx="128" cy="128" rx="106" ry="40"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(60 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(120 128 128)"/></g><g fill="#000"><circle cx="128" cy="128" r="30"/><circle cx="190.1" cy="85.7" r="22"/><circle cx="133.6" cy="203" r="22"/><circle cx="60.3" cy="95.4" r="22"/></g></mask><g mask="url(#lkb)"><path transform="rotate(-22 128 128)" d="M252 128A124 30 0 0 0 4 128" fill="none" stroke="#8AB4FF" stroke-width="15" stroke-linecap="round"/></g><g mask="url(#lka)"><g transform="rotate(-22 128 128) translate(128 128) scale(0.8) translate(-128 -128)" fill="none" stroke="#EDEDED" stroke-width="20"><ellipse cx="128" cy="128" rx="106" ry="40"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(60 128 128)"/><ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(120 128 128)"/></g></g><g fill="#8AB4FF"><circle cx="128" cy="128" r="23"/><circle cx="190.1" cy="85.7" r="15"/><circle cx="133.6" cy="203" r="15"/><circle cx="60.3" cy="95.4" r="15"/></g><path transform="rotate(-22 128 128)" d="M252 128A124 30 0 0 1 4 128" fill="none" stroke="#8AB4FF" stroke-width="15" stroke-linecap="round"/></svg><b>claude-code-mini</b></p>
<p>Halaman ini butuh token. Buka lewat URL lengkap yang dicetak di terminal saat menjalankan
<code>claude-code-mini --gui</code> (alamat yang berakhiran <code>/?t=…</code>).</p></div></body></html>
'''

_HTML_CONSOLE: Any = None
_MD: Any = None


def segments_html(segments: Any) -> str:
    """Segment rich -> HTML. Warna standar jadi kelas c0..c15 (warnanya mengikuti tema terang/gelap halaman)."""
    out = []
    for seg in segments:
        text, style, control = seg.text, seg.style, seg.control
        if control or not text:
            continue
        t = htmllib.escape(text, quote=False)
        if not style:
            out.append(t)
            continue
        cls, css = [], []
        for flag, c in (("bold", "b"), ("dim", "d"), ("italic", "i"), ("underline", "u"), ("strike", "s")):
            if getattr(style, flag):
                cls.append(c)
        for prefix, color in (("c", style.color), ("bg", style.bgcolor)):
            if color is None or color.is_default:
                continue
            if color.number is not None and color.number < 16:
                cls.append(f"{prefix}{color.number}")
            else:
                r, g, b = color.get_truecolor()
                css.append(f"{'color' if prefix == 'c' else 'background'}:#{r:02x}{g:02x}{b:02x}")
        attrs = (f' class="{" ".join(cls)}"' if cls else "") + (f' style="{";".join(css)}"' if css else "")
        out.append(f"<span{attrs}>{t}</span>" if attrs else t)
    return "".join(out)


def rich_html(renderable: Any, width: int = GUI_WIDTH) -> str:
    """Renderable rich (diff, todo, panel) -> HTML untuk browser."""
    global _HTML_CONSOLE
    if _HTML_CONSOLE is None:
        _HTML_CONSOLE = Console(file=io.StringIO(), force_terminal=True, color_system="truecolor", width=width,
                                highlight=False, legacy_windows=False)
    c = _HTML_CONSOLE
    return segments_html(c.render(renderable, c.options.update(width=width)))


UPLOAD_MAX = 25 * 1024 * 1024
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


def save_upload(name: str, data: str) -> dict[str, Any]:
    """Simpan lampiran dari browser (base64) ke UPLOAD_DIR/<waktu-acak>/<nama aman>. Return path-nya untuk pesan."""
    try:
        raw = base64.b64decode(data.split(",", 1)[-1], validate=False)
    except (ValueError, TypeError):
        return {"ok": False, "error": "Isi file rusak."}
    if len(raw) > UPLOAD_MAX:
        return {"ok": False, "error": f"File terlalu besar (maks {UPLOAD_MAX // 1024 // 1024} MB)."}
    base = re.sub(r"[^\w.\- ]", "_", Path(name.replace("\\", "/")).name).strip(" .") or "lampiran"
    stem, ext = os.path.splitext(base)
    safe = stem[:80] + ext[:12]
    try:
        path = upload_folder() / safe
        path.write_bytes(raw)
    except OSError as e:
        return {"ok": False, "error": f"Gagal menyimpan: {e}"}
    return {"ok": True, "path": str(path), "name": safe, "size": len(raw), "image": ext.lower() in IMAGE_EXTS}


IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".bmp": "image/bmp"}


ATT_HEAD = "📎 Lampiran dari user (baca dengan tool Read):"  # sama dengan ATT_HEAD di JavaScript GUI
ATTACH_EXTS = set(IMAGE_TYPES) | {".pdf"}


def fmt_size(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{max(1, round(n / 1024))} KB"


def upload_folder() -> Path:
    folder = UPLOAD_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def store_attachment(src: Path) -> Path | None:
    """Salin file yang dilampirkan dari terminal ke UPLOAD_DIR (boleh dibaca Claude, dan tetap ada walau aslinya
    dipindah). None kalau terlalu besar atau tidak bisa dibaca."""
    try:
        if src.stat().st_size > UPLOAD_MAX:
            return None
        if src.resolve().is_relative_to(UPLOAD_DIR.resolve()):
            return src
        name = re.sub(r"[^\w.\- ]", "_", src.name).strip(" .") or "lampiran"
        dest = upload_folder() / name
        shutil.copyfile(src, dest)
        return dest
    except (OSError, ValueError):
        return None


def clipboard_blocked() -> bool:
    """Tes (CCMINI_CLIPBOARD=osc52/none) tidak boleh membaca clipboard asli komputer."""
    return os.environ.get("CCMINI_CLIPBOARD", "").lower() in ("osc52", "none")


def clipboard_image() -> Path | None:
    """Gambar di clipboard sistem -> file PNG di UPLOAD_DIR. None kalau clipboard tidak berisi gambar atau tidak
    terjangkau (mis. lewat SSH). CCMINI_CLIPBOARD_IMAGE=<file> (tes): "clipboard" dibaca dari file itu."""
    fake = os.environ.get("CCMINI_CLIPBOARD_IMAGE")
    if fake is None and clipboard_blocked():
        return None
    dest: Path | None = None
    try:
        dest = upload_folder() / f"tempel-{time.strftime('%H%M%S')}.png"
        if fake is not None:
            if fake and Path(fake).is_file():
                shutil.copyfile(fake, dest)
        elif sys.platform == "darwin":
            for cls in ("PNGf", "TIFF"):  # screenshot = PNG; gambar yang disalin dari aplikasi lain kadang hanya TIFF
                out = dest if cls == "PNGf" else dest.with_suffix(".tiff")
                esc = str(out).replace("\\", "\\\\").replace('"', '\\"')
                args = ["osascript"]
                for line in (f"set d to the clipboard as «class {cls}»",
                             f'set f to open for access POSIX file "{esc}" with write permission',
                             "set eof f to 0", "write d to f", "close access f"):
                    args += ["-e", line]
                r = subprocess.run(args, capture_output=True, timeout=15)
                if r.returncode == 0 and out.is_file() and out.stat().st_size > 0:
                    if out != dest:
                        subprocess.run(["sips", "-s", "format", "png", str(out), "--out", str(dest)],
                                       capture_output=True, timeout=30)
                        out.unlink(missing_ok=True)
                    break
        elif WINDOWS:
            ps = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
                  "$i = [Windows.Forms.Clipboard]::GetImage(); "
                  "if ($i) { $i.Save($env:CCMINI_PASTE_OUT, [Drawing.Imaging.ImageFormat]::Png) }")
            subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command", ps],
                           env={**os.environ, "CCMINI_PASTE_OUT": str(dest)}, capture_output=True, timeout=20)
        else:
            for probe, grab in ((["wl-paste", "--list-types"], ["wl-paste", "--type", "image/png"]),
                                (["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"],
                                 ["xclip", "-selection", "clipboard", "-t", "image/png", "-o"])):
                if not shutil.which(probe[0]):
                    continue
                r = subprocess.run(probe, capture_output=True, timeout=5)
                if r.returncode == 0 and b"image/png" in r.stdout:
                    g = subprocess.run(grab, capture_output=True, timeout=15)
                    if g.returncode == 0 and g.stdout.startswith(b"\x89PNG"):
                        dest.write_bytes(g.stdout)
                        break
        if dest.is_file() and 0 < dest.stat().st_size <= UPLOAD_MAX:
            return dest
    except (OSError, subprocess.SubprocessError):
        pass
    if dest is not None:  # tidak ada gambar: jangan tinggalkan folder kosong
        with contextlib.suppress(OSError):
            dest.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            dest.parent.rmdir()
    return None


def clipboard_text() -> str:
    """Teks di clipboard sistem ("" kalau kosong / tidak terjangkau)."""
    if clipboard_blocked():
        return ""
    if sys.platform == "darwin":
        cmds = [["pbpaste"]]
    elif WINDOWS:
        cmds = [["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); Get-Clipboard -Raw"]]
    else:
        cmds = [["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "-b", "-o"]]
    for cmd in cmds:
        if not shutil.which(cmd[0]):
            continue
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            r = subprocess.run(cmd, capture_output=True, timeout=10)
            if r.returncode == 0 and r.stdout:
                return r.stdout.decode("utf-8", "replace")[:200_000].rstrip("\r\n") if WINDOWS else \
                    r.stdout.decode("utf-8", "replace")[:200_000]
    return ""


def read_upload_image(raw: str) -> tuple[bytes, str] | None:
    """Isi + Content-Type sebuah gambar lampiran, hanya kalau file-nya benar-benar di dalam UPLOAD_DIR."""
    try:
        path, root = Path(raw).resolve(), UPLOAD_DIR.resolve()
        ctype = IMAGE_TYPES.get(path.suffix.lower())
        if not raw or ctype is None or not path.is_relative_to(root) or not path.is_file():
            return None
        if path.stat().st_size > UPLOAD_MAX:
            return None
        return path.read_bytes(), ctype
    except (OSError, ValueError):
        return None


def clean_uploads(days: int = 14) -> None:
    """Hapus folder lampiran lama milik claude-code-mini sendiri (UPLOAD_DIR/*), bukan file lain."""
    limit = time.time() - days * 86400
    with contextlib.suppress(OSError):
        for d in UPLOAD_DIR.iterdir():
            with contextlib.suppress(OSError):
                if d.is_dir() and d.stat().st_mtime < limit:
                    shutil.rmtree(d, ignore_errors=True)


def md_html(text: str, copy_nums: list[int] | None = None) -> str:
    """Markdown jawaban Claude -> HTML. HTML mentah di teksnya di-escape (tidak dijalankan browser). copy_nums: nomor
    /copy tiap blok kode sesuai urutannya (0 = tanpa nomor), ditaruh di <pre data-copy="N"> untuk tombol Salin."""
    global _MD
    if _MD is None:
        from markdown_it import MarkdownIt

        _MD = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(["table", "strikethrough"])
    html = _MD.render(text)
    if copy_nums:
        nums = iter(copy_nums)  # isi blok kode di-escape, jadi "<pre><code" hanya muncul sebagai tag blok kode

        def tag(m: re.Match) -> str:
            n = next(nums, 0)
            return f'<pre data-copy="{n}"><code' if n else m.group(0)

        html = re.sub(r"<pre><code", tag, html)
    return html


class _NullFile(io.TextIOBase):
    def write(self, s: str) -> int:
        return len(s)


class WebConsole(Console):
    """`console` di mode GUI: setiap console.print dikirim ke browser sebagai potongan HTML (event "log"),
    tidak ke terminal. Warna, panel, dan diff rich tetap terlihat."""

    def __init__(self, emit: Any):
        super().__init__(file=_NullFile(), record=True, force_terminal=True, color_system="truecolor",
                         width=GUI_WIDTH, highlight=False, legacy_windows=False)
        self._emit = emit

    def print(self, *objects: Any, **kwargs: Any) -> None:
        super().print(*objects, **kwargs)
        with self._record_buffer_lock:
            segments = list(self._record_buffer)
            del self._record_buffer[:]
        html = segments_html(segments)
        if html.strip():
            self._emit("log", {"html": html})


# Beberapa percakapan GUI jalan bersamaan di satu event loop. Tiap percakapan (slot) punya Console-nya sendiri
# (event ke tab percakapan itu); `console` global meneruskan ke Console milik task yang sedang jalan.
_CONSOLE_VAR: contextvars.ContextVar = contextvars.ContextVar("ccmini_console", default=None)


class _SlotConsole:
    """`console` di mode GUI: print dll. diteruskan ke WebConsole percakapan yang sedang dikerjakan task ini
    (contextvar; task & asyncio.to_thread mewarisinya), selain itu ke terminal."""

    def __init__(self, fallback: Any):
        self._fallback = fallback

    def __getattr__(self, name: str) -> Any:
        return getattr(_CONSOLE_VAR.get() or self._fallback, name)


class WebHub:
    """Event dari UI ke semua tab browser (Server-Sent Events). Riwayatnya disimpan, jadi tab yang baru dibuka atau
    di-reload langsung menampilkan percakapan yang sedang berjalan. Aman dipanggil dari thread lain."""

    LOG_MAX_EVENTS = 5000
    LOG_MAX_BYTES = 8 * 1024 * 1024  # per percakapan: banyak percakapan panjang tetap hemat memori

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.log: deque[dict[str, Any]] = deque()
        self.log_bytes = 0
        self.trimmed = 0  # event awal yang dibuang dari riwayat putar ulang
        self.clients: set[asyncio.Queue] = set()
        self.seq = 0
        self.status: dict[str, Any] | None = None

    @staticmethod
    def ev_size(ev: dict[str, Any]) -> int:
        return 64 + sum(len(v) for v in ev.values() if isinstance(v, str))

    def emit(self, kind: str, data: dict[str, Any] | None = None) -> None:
        loop = self.loop
        if loop is None or loop.is_closed():
            return
        ev = {"type": kind, **(data or {})}
        try:
            same = asyncio.get_running_loop() is loop
        except RuntimeError:
            same = False
        if same:
            self._push(ev)
        else:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._push, ev)

    def reset(self) -> None:
        """Percakapan berganti: tab yang dibuka/di-reload sesudah ini hanya memutar ulang percakapan yang baru."""
        self.log.clear()
        self.log_bytes = self.trimmed = 0

    def _push(self, ev: dict[str, Any]) -> None:
        self.seq += 1
        ev["seq"] = self.seq
        if ev["type"] == "status":
            self.status = ev
        elif ev["type"] not in ("draft", "update", "models"):  # sementara: tidak diputar ulang di tab baru
            self.log.append(ev)
            self.log_bytes += self.ev_size(ev)
            while self.log and (len(self.log) > self.LOG_MAX_EVENTS or self.log_bytes > self.LOG_MAX_BYTES):
                self.log_bytes -= self.ev_size(self.log.popleft())  # paling lama dibuang dulu
                self.trimmed += 1
        for q in list(self.clients):
            q.put_nowait(ev)

    def close(self) -> None:
        for q in list(self.clients):
            q.put_nowait(None)


class _NoKeys:
    """Pengganti KeyWatcher di mode GUI (tombol dibaca di browser, bukan di terminal)."""

    def start(self, *args: Any) -> None:
        pass

    pause = resume = stop = start

    def take_typeahead(self) -> str:
        return ""


class WebPrompt:
    """Pengganti PromptInput di mode GUI: pesan datang dari browser (POST /api/send), bukan dari keyboard."""

    def __init__(self, ui: "WebUI"):
        self.ui = ui
        self.repo = ui.repo
        self.commands: dict[str, str] = dict(LOCAL_COMMANDS)
        self.interactive = True  # giliran jalan sebagai task: browser tetap bisa mengirim pesan susulan
        self.queue: deque[str] = deque()  # ketikan saat Claude bekerja yang menunggu giliran selesai
        self.inbox: asyncio.Queue | None = None
        self._paths = PromptInput(ui)  # dipakai untuk melengkapi @path

    def _box(self) -> asyncio.Queue:
        if self.inbox is None:
            self.inbox = asyncio.Queue()
        return self.inbox

    def active(self) -> bool:
        return False

    def submit(self, text: str) -> None:
        self._box().put_nowait(text)

    async def read(self, prefill: str = "") -> str:
        box = self._box()
        while True:
            err, self.ui.turn_error = self.ui.turn_error, None
            if err is not None:
                raise err
            if self.queue and not self.ui.busy():  # antrean dari saat Claude bekerja
                text = self.queue.popleft()
                self.ui.show_user(text)
                return text
            item = await box.get()
            if item is DRAIN:
                continue
            if isinstance(item, BaseException):
                raise item
            if self.ui.busy():  # tiba saat loop utama sibuk (pemilih /resume, sambung ulang) dan giliran sudah jalan
                self.queue.append(item)
                continue
            if not getattr(self.ui, "slot_title", "") and not item.startswith(("/", "!", "#")):
                self.ui.slot_title = clip(oneline(item), 80)  # judul percakapan di daftar "Sedang berjalan"
            self.ui.show_user(item)
            return item

    def drain(self) -> None:
        if self.queue and not self.ui.busy():
            self._box().put_nowait(DRAIN)

    async def run_above(self, func: Any) -> Any:
        return func()

    async def above(self, func: Any) -> Any:
        r = func()
        return await r if inspect.isawaitable(r) else r

    def abort(self, err: BaseException) -> None:
        self._box().put_nowait(err)

    def stop(self) -> None:
        pass

    def path_matches(self, text: str) -> list[str]:
        return self._paths.path_matches(text)


class WebUI(UI):
    """UI untuk mode --gui. Pesan, tool, dan pertanyaan izin dikirim ke browser sebagai event terstruktur;
    output lain (console.print) sebagai potongan HTML lewat WebConsole."""

    gui = True

    def __init__(self, repo: Path, args: argparse.Namespace, hub: WebHub):
        self.hub = hub
        self.waiters: dict[str, asyncio.Future] = {}
        self.ask_seq = 0
        super().__init__(repo, args)
        self.prompt = WebPrompt(self)  # type: ignore[assignment]
        self.keys = _NoKeys()  # type: ignore[assignment]
        self.draft_idx: Any = None  # blok teks yang sedang mengalir (streaming)
        self.draft_text = ""
        self.draft_sent = 0.0
        self.slot_id = ""  # percakapan paralel di GUI: id slot ini (lihat GuiApp)
        self.slot_title = ""

    async def check_session(self, sid: str) -> str:
        """"" kalau sid percakapan di folder ini dan SDK-nya mendukung ganti nama/hapus; kalau tidak, pesan salahnya."""
        if rename_session is None or delete_session is None:
            return "SDK terlalu lama untuk fitur ini. Jalankan: claude-code-mini --update"
        infos = await asyncio.to_thread(session_infos, self.repo, 500)
        return "" if any(s.session_id == sid for s in infos) else "Percakapan itu tidak ada di folder ini."

    def on_stream(self, msg: Any) -> None:
        """Teks jawaban yang sedang ditulis -> event "draft" (paling sering ~12x per detik). Jawaban finalnya tetap
        datang lewat show_text dan menggantikan draf ini di browser."""
        if msg.parent_tool_use_id:  # sub-agent: tidak dialirkan
            return
        ev = msg.event or {}
        kind = ev.get("type")
        if kind == "content_block_start":
            block = ev.get("content_block") or {}
            self.draft_idx = ev.get("index") if block.get("type") == "text" else None
            self.draft_text = ""
        elif kind == "content_block_delta" and ev.get("index") == self.draft_idx:
            delta = ev.get("delta") or {}
            if delta.get("type") == "text_delta":
                self.draft_text += delta.get("text") or ""
                now = time.monotonic()
                if now - self.draft_sent >= 0.08:
                    self.draft_sent = now
                    self.hub.emit("draft", {"html": md_html(self.draft_text)})
        elif kind == "content_block_stop" and ev.get("index") == self.draft_idx:
            if self.draft_text.strip():
                self.hub.emit("draft", {"html": md_html(self.draft_text)})
            self.draft_idx, self.draft_text = None, ""

    # --- tampilan ---
    def spin_start(self, tool: str | None = None) -> None:
        self.current_tool = tool  # spinner digambar browser dari event status

    def spin_stop(self) -> None:
        pass

    def new_view(self, kind: str, session_id: str | None) -> None:
        """Lembar baru di browser: riwayat SSE dikosongkan, layar dibersihkan (event "reset"), lalu isi percakapan yang
        dilanjutkan dikirim ulang dari transkripnya: pesan, jawaban (dengan tombol salin) dan kartu tool."""
        title = ""
        if session_id:
            info = next((s for s in session_infos(self.repo, 500) if s.session_id == session_id), None)
            title = clip(session_title(info), 120) if info else ""
        self.slot_title = title
        self.hub.reset()
        self.hub.emit("reset", {"kind": kind, "session": session_id or "", "title": title})
        if kind == "resume" and session_id:
            with contextlib.suppress(Exception):
                self.replay_history(session_id)

    def replay_history(self, session_id: str, limit: int = 400) -> None:
        if get_session_messages is None:
            return
        msgs = [m for m in get_session_messages(session_id, directory=str(self.repo))
                if not m.parent_tool_use_id and m.type in ("user", "assistant")]
        until = getattr(self, "view_until", None)
        if until:  # cabang /edit: tampilkan hanya sampai titik fork
            cut = next((i for i, m in enumerate(msgs) if m.uuid == until), None)
            if cut is not None:
                msgs = msgs[:cut + 1]
        msgs = msgs[-limit:]
        for m in msgs:
            content = m.message.get("content") if isinstance(m.message, dict) else None
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else (content or [])
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                kind = b.get("type")
                if kind == "text" and (b.get("text") or "").strip():
                    text = b["text"]
                    if m.type == "assistant":
                        self.show_text(text)
                    elif text.lstrip().startswith(COMPACT_PREFIX):
                        console.print("[dim]─── percakapan ini pernah dipadatkan (compact): pesan sebelum titik ini "
                                      "diringkas ───[/]")
                    elif not internal_user_text(text):  # obrolan internal (/goal, hook) tidak ditampilkan
                        shown = visible_user_text(text)  # tanpa isi file @mention / konteks yang disisipkan
                        if shown:
                            self.hub.emit("user", {"text": shown, "uuid": m.uuid or ""})
                elif kind == "tool_use" and m.type == "assistant":
                    name, inp = b.get("name") or "", b.get("input") or {}
                    self.tool_names[b.get("id", "")] = name
                    summary, _ = self.describe_tool(name, inp)
                    cmd = inp.get("command", "") if name in ("Bash", "PowerShell") else ""
                    self.hub.emit("tool", {"id": b.get("id", ""), "name": TOOL_LABEL.get(name, name), "summary": summary,
                                           "detail": "", "nested": False, "copy": cmd if isinstance(cmd, str) else ""})
                elif kind == "tool_result" and m.type == "user":
                    block = ToolResultBlock(tool_use_id=b.get("tool_use_id", ""), content=b.get("content"),
                                            is_error=bool(b.get("is_error")))
                    msg = self.result_summary(block)
                    if msg is not None:
                        self.hub.emit("tool_result", {"id": block.tool_use_id, "summary": msg,
                                                      "error": bool(block.is_error), "full": "", "nested": False})

    def show_text(self, text: str) -> None:
        nums = [n for _, n in self.remember_answer(text)]
        self.hub.emit("assistant", {"html": md_html(text, nums), "text": text.strip("\n")})

    def show_thinking(self, text: str) -> None:
        self.hub.emit("thinking", {"text": clip(text, 20000)})

    def show_user(self, text: str, gap: bool = True) -> None:
        self.hub.emit("user", {"text": text})

    def print_tool_use(self, block: ToolUseBlock, nested: bool) -> None:
        summary, detail = self.describe_tool(block.name, block.input or {})
        cmd = (block.input or {}).get("command", "") if block.name in ("Bash", "PowerShell") else ""
        self.hub.emit("tool", {"id": block.id, "name": TOOL_LABEL.get(block.name, block.name), "summary": summary,
                               "detail": rich_html(detail) if detail is not None else "", "nested": nested,
                               "copy": cmd if isinstance(cmd, str) else ""})

    def print_tool_result(self, block: ToolResultBlock, nested: bool) -> None:
        name = self.tool_names.get(block.tool_use_id, "")
        msg = self.result_summary(block)
        if msg is None:
            return
        full = "" if name in ("Read", "Edit", "MultiEdit", "Write", "NotebookEdit") else self.result_text(block).strip("\n")
        if full.strip() == msg.strip() or (not block.is_error and len(full.splitlines()) <= 4 and len(full) <= 720):
            full = ""  # ringkasannya sudah memuat semuanya
        self.hub.emit("tool_result", {"id": block.tool_use_id, "summary": msg, "error": bool(block.is_error),
                                      "full": clip(full, 30000), "nested": nested})

    # --- pertanyaan (izin, rencana, pilihan) ---
    async def ask_web(self, kind: str, title: str, body: str = "", options: Any = (),
                      reason: str | None = None) -> tuple[str | None, str]:
        """Tampilkan pertanyaan di browser dan tunggu jawabannya: (nilai pilihan atau None kalau dibatalkan, alasan)."""
        self.ask_seq += 1
        qid = f"q{self.ask_seq}"
        fut = asyncio.get_running_loop().create_future()
        self.waiters[qid] = fut
        opts = [{"value": o[0], "label": o[1], "note": o[2] if len(o) > 2 else ""} for o in options]
        self.hub.emit("ask", {"id": qid, "kind": kind, "title": title, "body": body, "options": opts, "reason": reason})
        try:
            value, why = await fut
        except BaseException:  # mesin Claude mati / sesi disambung ulang saat kartu terbuka: tutup kartunya
            self.hub.emit("answered", {"id": qid, "value": None, "label": "Dibatalkan"})
            raise
        finally:
            self.waiters.pop(qid, None)
        label = next((o["label"] for o in opts if o["value"] == value), "Dibatalkan")
        self.hub.emit("answered", {"id": qid, "value": value, "label": label + (f" · {why}" if why else "")})
        return value, why

    def answer(self, qid: str, value: Any, why: str = "") -> bool:
        fut = self.waiters.get(str(qid))
        if fut is None or fut.done():
            return False
        fut.set_result((None if value is None else str(value), str(why or "")))
        return True

    def cancel_questions(self) -> bool:
        pending = [f for f in self.waiters.values() if not f.done()]
        for fut in pending:
            fut.set_result((None, ""))
        return bool(pending)

    def models_payload(self) -> dict[str, Any]:
        return {"models": dict(MODEL_ALIASES),
                "model_info": {v: {"label": model_label(v), "efforts": MODEL_INFO.get(v, {}).get("efforts") or []}
                               for v in MODEL_ALIASES.values()}}

    def models_changed(self) -> None:
        self.hub.emit("models", self.models_payload())

    async def ask_questions_web(self, inp: dict[str, Any]) -> Any:
        """AskUserQuestion di browser: kartu pilihan per pertanyaan; jawabannya JSON {pertanyaan: jawaban}."""
        qs = self.questions_of(inp)
        self.ask_seq += 1
        qid = f"q{self.ask_seq}"
        fut = asyncio.get_running_loop().create_future()
        self.waiters[qid] = fut
        self.hub.emit("ask", {"id": qid, "kind": "questions", "title": "❓ Claude bertanya", "body": "",
                              "options": [], "questions": qs, "reason": None})
        try:
            value, _ = await fut
        except BaseException:
            self.hub.emit("answered", {"id": qid, "value": None, "label": "Dibatalkan"})
            raise
        finally:
            self.waiters.pop(qid, None)
        answers: dict[str, str] = {}
        if value not in (None, "skip"):
            with contextlib.suppress(ValueError, TypeError):
                raw = json.loads(value)
                texts = {q["question"] for q in qs}
                if isinstance(raw, dict):
                    answers = {str(k): oneline(str(v))[:2000] for k, v in raw.items() if k in texts and str(v).strip()}
        if value is None:
            self.hub.emit("answered", {"id": qid, "value": None, "label": "Dibatalkan"})
            return self.cancelled("Pertanyaan Claude")
        if not answers:
            self.hub.emit("answered", {"id": qid, "value": "skip", "label": "Claude memutuskan sendiri"})
            return PermissionResultDeny(message=SKIP_ANSWER_MSG)
        self.hub.emit("answered", {"id": qid, "value": "", "answers": answers, "label": " · ".join(answers.values())})
        return self.questions_result(inp, answers)

    async def can_use_tool(self, tool: str, inp: dict[str, Any], ctx: ToolPermissionContext) -> Any:
        if tool == "AskUserQuestion":
            return await self.ask_questions_web(inp)
        if tool in self.session_allow:
            return PermissionResultAllow()
        if tool == "ExitPlanMode":
            ans, why = await self.ask_web(
                "plan", "📋 Rencana dari Claude", md_html(await self.plan_text(inp) or "(rencana kosong)"),
                [("1", "Ya, mulai dan auto-terima edit"), ("2", "Ya, tapi tanya dulu setiap edit"),
                 ("no", "Tidak, lanjut merencanakan")], reason="Apa yang perlu diubah dari rencananya?")
            return self.cancelled("Persetujuan rencana") if ans is None else self.plan_answer(ans, why)
        title, body, suggestions, rules, where = self.permission_view(tool, inp, ctx)
        note = (f"disimpan di {where}" if where else "") if rules else "sampai claude-code-mini ditutup"
        ans, why = await self.ask_web(
            "permission", f"🔐 {title}", rich_html(body),
            [("yes", "Ya"), ("always", f"Ya, dan jangan tanya lagi untuk {rules or tool}", note),
             ("no", "Tidak, dan beri tahu Claude harus bagaimana")],
            reason="Kasih tahu Claude harus gimana (opsional)")
        return self.cancelled(f"Izin {tool}") if ans is None else self.permission_answer(tool, ans, suggestions, rules, why)

    def cancelled(self, what: str) -> PermissionResultDeny:
        console.print(f"[yellow]✗ {what} dibatalkan[/]")
        if self.fg_active:
            self.interrupted = True
        return PermissionResultDeny(message="User membatalkan permintaan ini.", interrupt=self.fg_active)

    def busy(self) -> bool:
        return super().busy() or self.shell_proc is not None  # !command yang sedang jalan juga "sibuk"

    def interrupt_turn(self) -> bool:
        if self.cancel_questions():  # pertanyaan izin yang menunggu dibatalkan (sekaligus menghentikan giliran)
            return True
        if self.shell_proc is not None:  # !command yang sedang jalan: Stop / Esc mematikannya
            self.shell_stopped = True
            threading.Thread(target=kill_tree, args=(self.shell_proc,), daemon=True).start()
            return True
        return super().interrupt_turn()

    async def choose(self, title: str, labels: list[str]) -> int | None:
        value, _ = await self.ask_web("choice", title, "", [(str(i), lab) for i, lab in enumerate(labels)]
                                      + [("cancel", "Batal")])
        return int(value) if value and value.isdigit() else None

    async def pick_session(self, exclude: str | None = None) -> str | None:
        sessions = session_list(self.repo, exclude)
        if not sessions:
            return None
        i = await self.choose("Lanjutkan percakapan lama di folder ini:", [label for _, label in sessions])
        return sessions[i][0] if i is not None else None

    # --- status untuk browser ---
    def status_snapshot(self) -> dict[str, Any]:
        auto = self.auto_running()
        if self.fg_active:
            working = self.status_text().plain
        elif auto:
            working = f"✻ Claude menanggapi tugas background… ({fmt_dur(time.monotonic() - self.auto_start)} · esc untuk berhenti)"
        elif self.shell_proc is not None:
            working = "! command sedang berjalan… (esc untuk berhenti)"
        else:
            working = ""
        g = self.goal
        return {
            "busy": self.busy() or auto, "working": working, "asking": bool(self.waiters),
            "mode": self.args.mode, "mode_label": MODE_LABEL.get(self.args.mode, self.args.mode), "model": self.args.model, "effort": self.args.effort or "",
            "cost": f"${self.cost_total:.4f}", "ctx": None if self.ctx_pct is None else round(self.ctx_pct),
            "goal": (f"🎯 {clip(oneline(g.condition), 60)} · {g.checks} cek" + (" · ⏸ dijeda" if g.paused else "")) if g else "",
            "pending": [label for _, label in list(self.sent_pending)], "queued": list(self.prompt.queue),
            "tasks": [self.task_line(t, 160).plain.strip() for t in self.running_bg()],
            "session": self.session_id or "",
            "git": self.git_badge(), "is_git": self.git_top not in (None, False),
            "cost_all": (f"${self.app.total_cost():.4f}" if getattr(self, "app", None) is not None and len(self.app.slots) > 1 else ""),
            "worktree": (self.worktree or {}).get("name", ""), "ci": self.ci_status,
            "limit": self.limit_label() if self.limit_at else "",
        }

    async def show_turn_changes(self, files: list[dict[str, Any]]) -> None:
        """GUI: kartu "N file berubah" dengan tombol ke panel Perubahan dan Commit."""
        self.hub.emit("changes", {"files": [{"path": f["path"], "status": f["status"]} for f in files[:200]],
                                  "add": sum(f["add"] for f in files), "del": sum(f["del"] for f in files)})

    def on_checkpoint(self, uuid: str, label: str) -> None:
        self.hub.emit("checkpoint", {"uuid": uuid, "text": label})

    def notify_done(self, text: str) -> None:
        self.hub.emit("notice", {"text": text})

    def hello(self) -> dict[str, Any]:
        return {"slot": getattr(self, "slot_id", ""), "repo": str(self.repo), "name": self.repo.name or str(self.repo), "modes": MODE_LABEL,
                "cycle": MODE_CYCLE, **self.models_payload(), "efforts": EFFORT_LABEL, "windows": WINDOWS,
                "update": update_notice() or ""}

    def completions(self, text: str) -> list[dict[str, str]]:
        """Saran untuk kolom chat: /perintah di awal baris, @path di mana saja."""
        word = re.search(r"(?<!\S)\S*$", text).group(0)  # type: ignore[union-attr]
        if word.startswith("/") and text.lstrip() == word:
            return [{"value": c + " ", "label": c, "meta": clip(self.prompt.commands.get(c) or "", 70)}
                    for c in sorted(self.prompt.commands) if c.startswith(word)][:60]
        if word.startswith("@"):
            with contextlib.suppress(OSError, RuntimeError):
                return [{"value": m, "label": m.strip(), "meta": ""} for m in self.prompt.path_matches(word)][:60]
        return []

    async def handle_api(self, action: str, body: dict[str, Any]) -> dict[str, Any]:
        if action == "send":
            text = str(body.get("text") or "").strip()
            if not text:
                return {"ok": False}
            if self.busy():  # Claude bekerja: pesan susulan / antre / perintah ringan, sama seperti di terminal
                self.submit_while_busy(text)
            else:
                self.prompt.submit(text)  # gemanya dicetak saat pesan diambil loop utama (WebPrompt.read)
        elif action == "stop":
            self.interrupt_turn()
        elif action == "answer":
            return {"ok": self.answer(str(body.get("id")), body.get("value"), str(body.get("reason") or ""))}
        elif action == "mode":
            mode = str(body.get("mode") or "")
            if mode == "cycle":
                self.cycle_mode()
            elif mode in MODES:
                self.args.mode = mode
                if self.client:
                    asyncio.ensure_future(self._call(self.client.set_permission_mode(mode)))
        elif action == "model":
            model = str(body.get("model") or "")
            alias = model.lower() if model.lower() in MODEL_ALIASES else next(
                (k for k, v in MODEL_ALIASES.items() if v == model), None)
            model = MODEL_ALIASES.get(model.lower(), model)
            if model and model != self.args.model:
                try:
                    if self.client:
                        await self.client.set_model(model)
                    self.args.model = model
                    self.args.model_alias = alias
                    console.print(f"[green]✓ Model diganti ke {model}[/]")
                except Exception as e:
                    console.print(f"[red]✗ Gagal mengganti model: {e}[/]")
        elif action == "effort":
            level = str(body.get("effort") or "")
            if level not in EFFORTS and level != "":
                return {"ok": False, "error": "effort tidak dikenal"}
            if level != (self.args.effort or ""):
                if not self.client:
                    return {"ok": False, "error": "Claude belum tersambung"}
                return {"ok": await set_effort(self.client, self, level)}
        elif action == "complete":
            return {"items": self.completions(str(body.get("text") or ""))}
        elif action == "rename":  # sidebar: ganti nama percakapan
            sid, title = str(body.get("id") or ""), oneline(str(body.get("title") or ""))[:100]
            err = await self.check_session(sid)
            if err or not title:
                return {"ok": False, "error": err or "Nama tidak boleh kosong."}
            try:
                await asyncio.to_thread(rename_session, sid, title, str(self.repo))
            except Exception as e:
                return {"ok": False, "error": f"Gagal mengganti nama: {e}"}
        elif action == "delete":  # sidebar: hapus percakapan (browser sudah minta konfirmasi)
            sid = str(body.get("id") or "")
            err = await self.check_session(sid)
            if not err and sid == self.session_id:
                err = "Percakapan yang sedang dibuka tidak bisa dihapus. Pindah atau mulai percakapan baru dulu."
            if err:
                return {"ok": False, "error": err}
            try:
                await asyncio.to_thread(delete_session, sid, str(self.repo))
            except Exception as e:
                return {"ok": False, "error": f"Gagal menghapus: {e}"}
        elif action == "changes":  # panel Perubahan: daftar file + diff (giliran terakhir / belum masuk commit / branch)
            view = str(body.get("view") or "uncommitted")
            data = await asyncio.to_thread(collect_changes, self, view if view in DIFF_VIEWS else "uncommitted")
            data.setdefault("files", [])
            return data
        elif action == "usage":  # dashboard biaya (30 hari, dari catatan lokal)
            return {"ok": True, **(await asyncio.to_thread(usage_stats))}
        elif action == "actions":  # menu Aksi: script proyek dari .claude-code-mini.json / t3.json
            acts, src = await asyncio.to_thread(load_actions, self.repo)
            return {"items": [{"name": str(a["name"])[:80], "command": clip(str(a["command"]), 160), "source": src}
                              for a in acts]}
        elif action == "upload":  # lampiran dari browser -> file di UPLOAD_DIR, dibaca Claude dengan Read
            return await asyncio.to_thread(save_upload, str(body.get("name") or ""), str(body.get("data") or ""))
        elif action == "sessions":  # sidebar riwayat: percakapan di folder ini, terbaru dulu
            infos = await asyncio.to_thread(session_infos, self.repo, 60)
            return {"current": self.session_id or "", "items": [
                {"id": s.session_id, "title": clip(session_title(s), 120), "when": ago(s.last_modified),
                 "ts": epoch_seconds(s.last_modified), "branch": s.git_branch or ""} for s in infos]}
        else:
            return {"ok": False, "error": "unknown action"}
        return {"ok": True}


def build_web_app(app: "GuiApp", token: str, cookie: str, launch: list[str] | None = None,
                  extra_hosts: set[str] | None = None, any_ip: bool = False) -> Any:
    from starlette.applications import Starlette
    from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
    from starlette.routing import Route

    loopback = {"127.0.0.1", "localhost", "::1"}
    secure_headers = {
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                    "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
                                    "form-action 'none'"),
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
            return HTMLResponse(GUI_LOCKED_HTML, status_code=403, headers=secure_headers)
        html = GUI_HTML.replace("__CCM_TOKEN__", json.dumps(token))
        resp = HTMLResponse(html, headers=secure_headers)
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

        def sse(ev: dict[str, Any]) -> str:  # ASCII saja: surrogate yang terpotong di output tool tidak memutus stream
            return "data: " + json.dumps(ev) + "\n\n"

        async def gen() -> Any:
            try:
                yield sse({"type": "hello", **ui.hello()})
                if hub.trimmed:  # riwayat putar ulang dipangkas: beri tahu, percakapan lengkap tetap di Riwayat
                    yield sse({"type": "log", "seq": 0, "html": "<span class='d'>… bagian awal percakapan ini tidak "
                               "ditampilkan ulang di tab ini (hemat memori). Buka lagi dari Riwayat untuk melihat semuanya."
                               "</span>\n"})
                for ev in list(hub.log):
                    yield sse(ev)
                if hub.status:  # tanpa seq lama: kalau tidak, browser membuangnya sebagai event basi
                    yield sse({**hub.status, "seq": 0})
                yield sse({"type": "ready"})  # akhir putar ulang: mulai dari sini event adalah kejadian baru
                while True:
                    try:
                        ev = await asyncio.wait_for(q.get(), 15)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                        continue
                    if ev is None:
                        break
                    yield sse(ev)
            finally:
                hub.clients.discard(q)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    async def api(request: Any) -> Any:
        if not (host_ok(request) and token_ok(request.headers.get("x-ccmini-token"))):
            return JSONResponse({"ok": False, "error": "forbidden"}, status_code=403)
        try:
            size = int(request.headers.get("content-length") or 0)
        except ValueError:
            size = 0
        if size > UPLOAD_MAX * 3 // 2:  # base64 dari file 25 MB ~ 34 MB; lebih dari itu ditolak sebelum dibaca
            return JSONResponse({"ok": False, "error": f"File terlalu besar (maks {UPLOAD_MAX // 1024 // 1024} MB)."},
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

    return Starlette(routes=[Route("/", page), Route("/events", events), Route("/upload", upload_file), Route("/font/{name}", font),
                             Route("/api/{action}", api, methods=["POST"])])


async def start_web_server(make_app: Any, port: int, host: str = "127.0.0.1") -> tuple[Any, asyncio.Task, int]:
    """Jalankan uvicorn di event loop ini, di host (bawaan 127.0.0.1). Kalau port terpakai, coba port berikutnya.
    make_app(port) membuat aplikasinya setelah port-nya pasti."""
    import socket

    import uvicorn

    class QuietServer(uvicorn.Server):  # Ctrl+C diurus script ini sendiri, bukan uvicorn
        def install_signal_handlers(self) -> None:
            pass

        @contextlib.contextmanager
        def capture_signals(self) -> Any:
            yield

    sock = None
    for cand in [port, *range(port + 1, port + 20), 0] if port else [0]:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if not WINDOWS:  # di Windows SO_REUSEADDR malah membolehkan dua proses memakai port yang sama
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, cand))
        except OSError:
            s.close()
            continue
        sock = s
        break
    if sock is None:
        raise OSError("tidak ada port kosong untuk GUI")
    config = uvicorn.Config(make_app(sock.getsockname()[1]), log_level="warning", access_log=False, lifespan="off", timeout_graceful_shutdown=1)
    server = QuietServer(config)
    task = asyncio.ensure_future(server.serve(sockets=[sock]))
    for _ in range(200):
        if server.started or task.done():
            break
        await asyncio.sleep(0.05)
    if task.done():
        task.result()  # lempar error start-nya
    return server, task, sock.getsockname()[1]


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
        self.budget_hit = False

    def total_cost(self) -> float:
        """Biaya semua percakapan GUI di run ini (yang terbuka + yang sudah ditutup)."""
        return self.closed_cost + sum(sl.ui.cost_total for sl in self.slots.values())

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
                    console.print(f"[red]✗ Budget ${self.args.budget} untuk semua percakapan sudah habis "
                                  f"(terpakai ${self.total_cost():.4f}). Giliran dihentikan; jalankan ulang dengan --budget "
                                  "yang lebih besar untuk melanjutkan.[/]")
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
        left = self.budget_left()
        if left is not None:  # batas per proses = sisa budget bersama
            args.budget = round(max(left, 0.01), 4)
        slot = GuiSlot(self, self.seq, args, repo)
        self.slots[slot.id] = slot
        slot.task = asyncio.ensure_future(self.run_slot(slot, resume_id, cont))
        return slot

    async def run_slot(self, slot: GuiSlot, rid: str | None, cont: bool) -> None:
        _CONSOLE_VAR.set(slot.console)  # semua output percakapan ini (dan task turunannya) ke tab-nya sendiri
        ui, hub = slot.ui, slot.hub
        ticker = asyncio.ensure_future(status_ticker(ui, hub))
        try:
            if cont and not rid:  # -c: lembar riwayat percakapan terakhir ikut ditampilkan
                latest = await asyncio.to_thread(session_infos, self.repo, 1)
                if latest:
                    ui.new_view("resume", latest[0].session_id)
            if rid:
                ui.new_view("resume", rid)
            while True:
                action = await session(ui, rid, cont)
                cont = False
                done, rid = after_session(ui, action, self.repo)
                if done:  # /exit (tombol Keluar) dari percakapan mana pun menutup seluruh GUI
                    self.finish()
                    return
        except asyncio.CancelledError:
            raise
        except BaseException as e:
            if not isinstance(e, KeyboardInterrupt):
                text = explain_error(e, ui.args.buffer_mb) if isinstance(e, Exception) else str(e)
                hub.emit("fatal", {"text": f"claude-code-mini berhenti karena error: {text}"})
            self.finish(e)
        finally:
            ticker.cancel()

    def finish(self, err: BaseException | None = None) -> None:
        if err is not None and self.error is None:
            self.error = err
        self.done.set()

    async def close_slot(self, slot_id: str) -> str:
        """Tutup satu percakapan (prosesnya dihentikan, percakapannya tetap tersimpan). "" kalau berhasil."""
        slot = self.slots.get(slot_id)
        if slot is None:
            return "Percakapan itu sudah ditutup."
        if len(self.slots) == 1:
            return "Ini satu-satunya percakapan yang terbuka."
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
            out.append({"id": sl.id, "title": ui.slot_title or "Percakapan baru", "session": ui.session_id or "",
                        "worktree": (ui.worktree or {}).get("name", ""),
                        "busy": bool(ui.busy() or ui.auto_running()), "asking": bool(ui.waiters),
                        "tasks": len(ui.running_bg()), "cost": f"${ui.cost_total:.4f}"})
        return out

    async def handle_api(self, action: str, body: dict[str, Any]) -> dict[str, Any]:
        """Aksi tingkat aplikasi (daftar/buka/tutup percakapan); selebihnya diteruskan ke percakapan `body.slot`."""
        if action == "slots":
            return {"ok": True, "items": self.summary()}
        if action == "spawn":
            from_slot = self.get(body.get("slot"))
            sid = str(body.get("resume") or "")
            left = self.budget_left()
            if left is not None and left <= 0:
                return {"ok": False, "error": f"Budget ${self.args.budget} untuk semua percakapan sudah habis."}
            if body.get("worktree") and not sid:  # percakapan baru di worktree sendiri: tidak bentrok file
                if len(self.slots) >= MAX_SLOTS:
                    return {"ok": False, "error": f"Maksimal {MAX_SLOTS} percakapan paralel. Tutup salah satu dulu."}
                name = slugify(str(body.get("name") or "")) if body.get("name") else "paralel-" + time.strftime("%H%M%S")
                try:
                    path, info = await asyncio.to_thread(setup_worktree, self.repo, name)
                except SystemExit as e:  # setup_worktree melapor kesalahan lewat SystemExit (dipakai juga oleh CLI)
                    return {"ok": False, "error": str(e).lstrip("✗ ").strip() or "Worktree gagal dibuat."}
                if info.get("created"):
                    await asyncio.to_thread(run_worktree_setup, path)
                return {"ok": True, "slot": self.spawn(like=from_slot, repo=path, worktree=info).id,
                        "worktree": info["name"], "branch": info["branch"]}
            if sid:
                open_in = next((sl for sl in self.slots.values() if sl.ui.session_id == sid), None)
                if open_in is not None:  # sudah terbuka di percakapan lain: pindah ke sana saja
                    return {"ok": True, "slot": open_in.id}
                if sid not in {x.session_id for x in await asyncio.to_thread(session_infos, self.repo, 500)}:
                    return {"ok": False, "error": "Percakapan itu tidak ada di folder ini."}
            if len(self.slots) >= MAX_SLOTS:
                return {"ok": False, "error": f"Maksimal {MAX_SLOTS} percakapan paralel. Tutup salah satu dulu."}
            return {"ok": True, "slot": self.spawn(sid or None, like=from_slot).id}
        if action == "close":
            err = await self.close_slot(str(body.get("id") or ""))
            return {"ok": not err, "error": err, "items": self.summary()}
        slot = self.get(body.get("slot"))
        if action == "send" and self.budget_hit:
            return {"ok": False, "error": f"Budget ${self.args.budget} untuk semua percakapan sudah habis."}
        if action == "delete" and any(sl.ui.session_id == str(body.get("id") or "") for sl in self.slots.values()):
            return {"ok": False, "error": "Percakapan itu sedang terbuka. Tutup dulu dari daftar Sedang berjalan."}
        token = _CONSOLE_VAR.set(slot.console)  # output perintah dari browser ke tab percakapan itu
        try:
            return await slot.ui.handle_api(action, body)
        finally:
            _CONSOLE_VAR.reset(token)


def local_ips() -> list[str]:
    """IPv4 komputer ini yang bisa dihubungi perangkat lain (bukan loopback)."""
    import socket
    ips: list[str] = []
    with contextlib.suppress(OSError):  # IP keluar utama (tidak ada paket yang benar-benar dikirim)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ips.append(s.getsockname()[0])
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
            raise SystemExit("--host tailscale: IP Tailscale tidak ditemukan. Pastikan Tailscale terpasang dan tersambung "
                             "(tailscale ip -4).")
    name = socket.gethostname().lower()
    extra |= {host.lower(), name, name.split(".")[0], name.split(".")[0] + ".local"}
    if host == "0.0.0.0":
        return host, extra, True, local_ips()
    return host, extra, False, [host]


def run_gui(repo: Path, args: argparse.Namespace, resume_id: str | None, continue_last: bool) -> WebUI:
    """Mode --gui: server web lokal + percakapan Claude (bisa beberapa sekaligus) di event loop yang sama, sampai
    /exit atau Ctrl+C di terminal."""
    global console
    term = console
    token = secrets.token_urlsafe(24)
    result: list[WebUI] = []

    async def main_coro() -> None:
        global console
        app = GuiApp(repo, args, asyncio.get_running_loop())
        server = task = None
        try:
            console = _SlotConsole(term)  # tiap percakapan menulis ke tab-nya sendiri (lihat GuiApp.run_slot)
            first = app.spawn(resume_id, continue_last)
            result.append(first.ui)
            # cookie per port: dua GUI di port berbeda tidak saling menimpa
            launch = [secrets.token_urlsafe(18)]
            bind, extra, any_ip, lan_ips = gui_bind(args)
            server, task, port = await start_web_server(
                lambda p: build_web_app(app, token, f"ccmini_{p}", launch, extra, any_ip), args.port, bind)
            url = f"http://127.0.0.1:{port}/?t={token}"
            # Browser dibuka dengan kode sekali pakai: baris perintah proses browser bisa dilihat proses lain (ps),
            # token permanennya tidak ikut di sana. URL ber-token hanya dicetak di terminal ini.
            opened = not args.no_browser and open_browser(f"http://127.0.0.1:{port}/?c={launch[0]}")
            term.print(f"[bold cyan]⚛ claude-code-mini GUI[/] · 📂 {rich_escape(str(repo))}")
            term.print(f"  {url}", soft_wrap=True, highlight=False)
            term.print("[dim]  " + ("Browser sudah dibuka. " if opened else "Buka URL di atas di browser. ")
                       + "Biarkan terminal ini terbuka; Ctrl+C (atau /exit di GUI) untuk berhenti.[/]")
            if not opened and not lan_ips:
                term.print(f"[dim]  Di server: jalankan di komputermu  ssh -L {port}:127.0.0.1:{port} user@server  "
                           "lalu buka URL itu di browser.[/]", soft_wrap=True)
            if lan_ips:
                term.print("[bold]  Dari HP / komputer lain:[/]")
                for ip in lan_ips:
                    term.print(f"    http://{ip}:{port}/?t={token}", soft_wrap=True, highlight=False)
                tailnet = any(ip.startswith("100.") for ip in lan_ips)
                term.print("[yellow]  ⚠ Siapa pun yang memegang URL ber-token ini bisa mengendalikan Claude di komputer ini "
                           "(termasuk menjalankan command). Jangan dibagikan." + ("" if tailnet else
                           " Koneksinya HTTP tanpa enkripsi: pakai hanya di jaringan tepercaya, atau lebih aman lewat "
                           "Tailscale (--host tailscale).") + "[/]", soft_wrap=True)
                if args.mode == "bypassPermissions":
                    term.print("[bold red]  ⚠ Mode YOLO + akses dari jaringan: command dijalankan tanpa bertanya. "
                               "Sangat tidak disarankan.[/]", soft_wrap=True)
            stopping = False

            def request_stop() -> None:  # Ctrl+C pertama: tutup semua percakapan dengan rapi; kedua: paksa
                nonlocal stopping
                if stopping:
                    return
                stopping = True
                term.print("\n[dim]Menutup GUI… (Ctrl+C sekali lagi untuk memaksa)[/]")
                release()
                with contextlib.suppress(ValueError):
                    signal.signal(signal.SIGINT, signal.default_int_handler)
                for sl in list(app.slots.values()):
                    sl.ui.prompt.abort(EOFError())

            release = on_ctrl_c(asyncio.get_running_loop(), request_stop)
            await asyncio.to_thread(clean_uploads)

            async def update_watch() -> None:  # versi baru terdeteksi saat GUI jalan -> beri tahu browser
                note = update_notice(await asyncio.to_thread(check_for_update))
                if note:
                    for sl in list(app.slots.values()):
                        sl.hub.emit("update", {"text": note})

            asyncio.ensure_future(update_watch())
            guard = asyncio.ensure_future(app.budget_guard())
            await app.done.wait()
            guard.cancel()
        finally:
            slots = list(app.slots.values())
            for sl in slots:  # percakapan lain yang masih jalan ikut ditutup (prosesnya dihentikan dengan rapi)
                if sl.task is not None and not sl.task.done():
                    sl.task.cancel()
            await asyncio.gather(*(sl.task for sl in slots if sl.task is not None), return_exceptions=True)
            console = term
            for sl in slots:
                sl.hub.emit("bye", {})
            await asyncio.sleep(0.3)
            for sl in slots:
                sl.hub.close()
            if server is not None:
                server.should_exit = True
                with contextlib.suppress(BaseException):
                    await asyncio.wait_for(task, 5)
            if slots and result and all(sl.ui is not result[0] for sl in slots):
                result[0] = slots[0].ui  # percakapan pertama sudah ditutup: main() melaporkan yang masih terbuka
            for sl in slots:  # percakapan lain yang masih terbuka: cara melanjutkannya (yang utama dicetak main())
                if result and sl.ui is not result[0] and sl.ui.session_id:
                    term.print(f"[dim]Percakapan lain ({rich_escape(clip(sl.ui.slot_title or sl.id, 50))}):[/]  "
                               f"{self_command()} {quote_arg(str(repo))} --gui --resume {sl.ui.session_id}",
                               soft_wrap=True)
        if app.error is not None:
            raise app.error

    try:
        asyncio.run(main_coro())
    except KeyboardInterrupt:
        console = term
        term.print("\n[dim]GUI dihentikan.[/]")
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
            console.print("[dim]✻ Percakapan baru dimulai (konteks lama dibuang"
                          + (f' · goal "{rich_escape(clip(oneline(had_goal.condition), 60))}" ikut dibatalkan'
                             if had_goal else "") + ")[/]")
        return False, None
    if isinstance(action, tuple) and action[0] == "fork":  # /edit: cabang baru sampai sebelum pesan yang diedit
        cost = ui.cost_total
        fork = getattr(ui, "fork_at", None)
        ui.reset()
        ui.cost_base = cost
        ui.pending_context.clear()
        ui.view_until = fork[0] if fork else None  # type: ignore[attr-defined]
        ui.new_view("resume", action[1])
        ui.view_until = None  # type: ignore[attr-defined]
        console.print("[dim]✎ Percakapan dikembalikan ke sebelum pesan itu (cabang baru; percakapan aslinya tetap ada di "
                      "riwayat). Ubah pesannya lalu kirim.[/]")
        return False, action[1]
    if isinstance(action, tuple) and action[0] == "resume":
        cost, had_goal = ui.cost_total, ui.goal
        ui.reset()
        ui.cost_base = cost
        ui.pending_context.clear()
        ui.new_view("resume", action[1])
        console.print("[dim]✻ Percakapan lama dilanjutkan"
                      + (f' · goal "{rich_escape(clip(oneline(had_goal.condition), 60))}" tetap tersimpan di percakapan tadi'
                         if had_goal else "") + "[/]")
        return False, action[1]
    # action == "recover": sambung ulang otomatis, lanjutkan percakapan yang sama
    ui.failures += 1
    if ui.failures > MAX_RECOVERY:
        console.print(f"[red]✗ Gagal pulih setelah {MAX_RECOVERY}x percobaan. Script dihentikan.[/]")
        sys.exit(1)
    ui.on_reconnect()
    if ui.session_id:
        console.print(
            f"[yellow]🔄 Menyambung ulang ({ui.failures}/{MAX_RECOVERY})… percakapan dilanjutkan, "
            "konteks tetap ada.[/]\n[dim]Tugas terakhir terhenti. Ketik 'lanjutkan' untuk meneruskan, "
            "atau beri instruksi lain.[/]"
        )
    else:
        console.print(f"[yellow]🔄 Menyambung ulang ({ui.failures}/{MAX_RECOVERY})… "
                      "(percakapan baru, sesi lama belum sempat tersimpan)[/]")
    return False, ui.session_id


