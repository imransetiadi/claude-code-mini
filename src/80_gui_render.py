
_GUI_LOCKED_HEAD = r'''<!doctype html>
'''
_GUI_LOCKED_BODY = r'''<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CodeBoy</title>
<style>body{font:400 16px/24px system-ui,-apple-system,"Segoe UI",sans-serif;color:#E8F3FF;display:flex;
background:radial-gradient(900px 520px at 85% -10%,rgba(56,120,255,.22),transparent 62%),radial-gradient(ellipse at 50% 40%,#060D24 0%,#02040C 72%);
align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px;box-sizing:border-box}
div{max-width:560px;padding:24px;border:1px solid rgba(56,189,255,.38);border-radius:16px;background:rgba(9,17,39,.92);
box-shadow:0 0 0 1px rgba(56,189,255,.12),0 0 32px rgba(56,189,255,.18)}
b{color:#E8F3FF;font-weight:600}code{font:400 14px/20px ui-monospace,Menlo,Consolas,monospace;color:#BFE8FF}</style></head>
<body><div><p><svg viewBox="20 6 494 494" width="28" height="28" aria-hidden="true" style="vertical-align:-7px;margin-right:8px"><defs><linearGradient id="llb" gradientUnits="userSpaceOnUse" x1="0" y1="80" x2="0" y2="264"><stop offset="0" stop-color="#3F86EE"/><stop offset="1" stop-color="#1F57C6"/></linearGradient></defs><path fill="#F4F8FF" d="M88 190C72 240 66 300 72 344C85 424 152 492 240 492C328 492 393 424 406 344C411 300 406 240 392 190Z"/><path fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="50" stroke="#0B1F42" d="M136 288L214 344L136 400M258 406H336"/><g transform="translate(-20 -50) scale(1.05)"><path fill="#EE2A3A" d="M218 88C217 64 232 57 248 58C265 59 277 67 275 88Z"/><path fill="url(#llb)" d="M90 228C86 142 150 80 244 80C338 80 396 140 398 222C398 236 396 246 392 256C300 270 190 270 104 260C95 252 91 242 90 228Z"/><path fill="#EE2A3A" stroke="#EE2A3A" stroke-width="18" stroke-linejoin="round" d="M170 250C236 226 350 222 426 236C466 244 490 262 488 275C486 288 462 290 436 285C372 275 304 288 246 283C212 280 188 266 170 250Z"/></g></svg><b>CodeBoy</b></p>
'''


@localized
def _gui_locked_html() -> None:
    """The "needs a token" page (opened without the token URL printed in the terminal)."""
    global GUI_LOCKED_HTML
    GUI_LOCKED_HTML = (_GUI_LOCKED_HEAD + T('<html lang="en">', '<html lang="id">') + _GUI_LOCKED_BODY + T(
        '<p>This page needs a token. Open it with the full URL printed in the terminal when you ran\n'
        '<code>codeboy --gui</code> (the address ending in <code>/?t=…</code>).</p></div></body></html>\n',
        '<p>Halaman ini butuh token. Buka lewat URL lengkap yang dicetak di terminal saat menjalankan\n'
        '<code>codeboy --gui</code> (alamat yang berakhiran <code>/?t=…</code>).</p></div></body></html>\n'))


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
        return {"ok": False, "error": T("The file content is corrupted.", "Isi file rusak.")}
    if len(raw) > UPLOAD_MAX:
        return {"ok": False, "error": T(f"File too large (max {UPLOAD_MAX // 1024 // 1024} MB).",
                                        f"File terlalu besar (maks {UPLOAD_MAX // 1024 // 1024} MB).")}
    base = re.sub(r"[^\w.\- ]", "_", Path(name.replace("\\", "/")).name).strip(" .") or T("attachment", "lampiran")
    stem, ext = os.path.splitext(base)
    safe = stem[:80] + ext[:12]
    try:
        path = upload_folder() / safe
        path.write_bytes(raw)
    except OSError as e:
        return {"ok": False, "error": T(f"Could not save: {e}", f"Gagal menyimpan: {e}")}
    return {"ok": True, "path": str(path), "name": safe, "size": len(raw), "image": ext.lower() in IMAGE_EXTS}


IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".bmp": "image/bmp"}


# Header of the attachment list written into user messages (and parsed back: sidebar, GUI bubbles, /export).
# Written in the current language; parsers accept both (ATT_HEADS). Same texts as ATT_HEADS in the GUI JavaScript.
ATT_HEAD_EN = "📎 Attachments from the user (read them with the Read tool):"
ATT_HEAD_ID = "📎 Lampiran dari user (baca dengan tool Read):"
ATT_HEADS = (ATT_HEAD_EN, ATT_HEAD_ID)


@localized
def _att_head() -> None:
    global ATT_HEAD
    ATT_HEAD = T(ATT_HEAD_EN, ATT_HEAD_ID)


def find_att_head(text: str, start: int = 0) -> int:
    """Index of the blank line before an attachment header (either language) in text from start; -1 if none."""
    found = [i for i in (text.find("\n\n" + h, start) for h in ATT_HEADS) if i >= 0]
    return min(found) if found else -1


ATTACH_EXTS = set(IMAGE_TYPES) | {".pdf"}


def fmt_size(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{max(1, round(n / 1024))} KB"


def upload_folder() -> Path:
    folder = private_dir(UPLOAD_DIR) / f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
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
        name = re.sub(r"[^\w.\- ]", "_", src.name).strip(" .") or T("attachment", "lampiran")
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
        dest = upload_folder() / f"{T('paste', 'tempel')}-{time.strftime('%H%M%S')}.png"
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
    """Hapus folder lampiran lama milik CodeBoy sendiri (UPLOAD_DIR/*), bukan file lain."""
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
    text, formulas, tag = math_protect(text)
    html = _MD.render(text)
    if formulas:
        html = math_restore(html, formulas, tag)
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
        # teks biasa dilipat oleh browser menurut lebar jendelanya; dilipat rich dulu di GUI_WIDTH, lalu sekali lagi oleh
        # jendela yang lebih sempit, membuat baris putus-putus. Tabel, panel, dan Markdown tetap memakai GUI_WIDTH.
        if objects and all(isinstance(o, (str, Text)) for o in objects):
            kwargs.setdefault("soft_wrap", True)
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


