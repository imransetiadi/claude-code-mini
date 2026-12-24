# ---------- pilihan dengan panah ↑/↓ (izin, rencana, pertanyaan Claude) ----------
class _Keys:
    """Baca satu tombol dari terminal (mode raw/cbreak). Return nama tombol ("up", "down", "enter", "esc", "space",
    "backspace", "cancel", "home", "end") atau karakter yang diketik."""

    def __init__(self) -> None:
        self.fd = sys.stdin.fileno()
        self.old: Any = None
        self.dec: Any = None

    def __enter__(self) -> "_Keys":
        if not WINDOWS:
            import codecs
            import termios
            self.old = termios.tcgetattr(self.fd)
            new = termios.tcgetattr(self.fd)
            new[3] &= ~(termios.ICANON | termios.ECHO)  # ISIG tetap: Ctrl+C = KeyboardInterrupt seperti biasa
            new[6][termios.VMIN], new[6][termios.VTIME] = 1, 0
            termios.tcsetattr(self.fd, termios.TCSANOW, new)
            self.dec = codecs.getincrementaldecoder("utf-8")("replace")
        return self

    def __exit__(self, *exc: Any) -> None:
        if self.old is not None:
            import termios
            termios.tcsetattr(self.fd, termios.TCSANOW, self.old)

    def _ready(self, timeout: float) -> bool:
        return bool(select.select([self.fd], [], [], timeout)[0])

    def read(self) -> str:
        if WINDOWS:
            import msvcrt
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                return {"H": "up", "P": "down", "K": "left", "M": "right", "G": "home", "O": "end"}.get(msvcrt.getwch(), "")
            return self._name(ch)
        while True:
            ch = self.dec.decode(os.read(self.fd, 1))
            if ch:
                break
        if ch == "\x1b":
            if not self._ready(0.05):
                return "esc"
            seq = ""
            while self._ready(0.01) and len(seq) < 8:
                seq += os.read(self.fd, 1).decode("ascii", "replace")
                if seq[-1:].isalpha() or seq[-1:] == "~":
                    break
            return {"[A": "up", "OA": "up", "[B": "down", "OB": "down", "[C": "right", "OC": "right", "[D": "left",
                    "OD": "left", "[H": "home", "OH": "home", "[1~": "home", "[F": "end", "OF": "end",
                    "[4~": "end"}.get(seq, "")
        return self._name(ch)

    @staticmethod
    def _name(ch: str) -> str:
        return {"\r": "enter", "\n": "enter", " ": "space", "\x7f": "backspace", "\x08": "backspace",
                "\x03": "cancel", "\x04": "cancel", "\x1b": "esc"}.get(ch, ch)


def arrow_menu_ok() -> bool:
    if os.environ.get("CCMINI_NO_ARROWS") or not (is_terminal(sys.stdin) and is_terminal(sys.stdout)):
        return False
    try:
        if WINDOWS:
            import msvcrt  # noqa: F401
        else:
            import termios  # noqa: F401
    except ImportError:
        return False
    return True


def choose_menu(lines: list[Any], prompt: str, multi: bool = False, default: int = 0, brief: bool = False) -> str:
    """Daftar pilihan bernomor yang bisa dipilih dengan ↑/↓ lalu Enter (Spasi = centang di pilihan ganda).
    Mengetik tetap bisa seperti dulu: angka ("2", "1,3") atau teks bebas, lalu Enter. Return string yang sama
    dengan yang dulu dikembalikan ask(raw=True): nomor pilihan, "1,3", teks ketikan, atau CANCEL.
    brief: afterwards only the choice stays on the screen.
    Tanpa terminal yang mendukung (atau CCMINI_NO_ARROWS=1): baris pilihan dicetak lalu ask() biasa."""
    if not arrow_menu_ok():
        for line in lines:
            console.print(Text("  ") + (line if isinstance(line, Text) else Text.from_markup(str(line))))
        return ask(prompt, raw=True)
    n = len(lines)
    cur, checked, typed, drawn, top = max(0, min(default, n - 1)), set(), "", 0, 0
    hint = (T("↑↓ move · space toggle · Enter send", "↑↓ pindah · spasi centang · Enter kirim") if multi
            else T("↑↓ select · Enter send", "↑↓ pilih · Enter kirim")) + T(" · or type", " · atau ketik")

    def render() -> None:
        nonlocal drawn, top
        size = shutil.get_terminal_size()
        width = max(size.columns - 1, 20)
        rows: list[Text] = []
        # nomor yang diketik menyorot pilihannya; teks bebas tidak menyorot apa pun
        pick = (int(typed) - 1 if typed.isdecimal() else -1) if typed else cur
        # lebih banyak pilihan daripada baris layar: tampilkan jendela yang bergulir (menggambar ulang lewat "naik N
        # baris" hanya benar selama seluruh menu muat di layar)
        room = max(size.lines - 2, 3)
        texts = [line.copy() if isinstance(line, Text) else Text.from_markup(str(line)) for line in lines]
        gap = 2 + (4 if multi else 0)  # "❯ " and "[x] "
        folded = [list(t.wrap(console, max(width - gap - 3, 20))) or [t] for t in texts]
        whole = sum(len(f) for f in folded) <= room  # everything fits: long choices wrap, nothing is cut off
        show = n if n <= room else max(room - 2, 1)
        if 0 <= pick < n:
            top = min(max(top, pick - show + 1), pick)
        top = max(0, min(top, n - show))
        if show < n:
            rows.append(Text(T(f"  ↑ {top} more", f"  ↑ {top} lagi") if top else "", style="dim"))
        for i, t in list(enumerate(texts))[top:top + show]:
            on = i == pick
            mark = ("[x] " if i in checked else "[ ] ") if multi else ""
            row = Text.assemble(("❯ " if on else "  ", "bold cyan"), (mark, "cyan" if i in checked else "dim"))
            for k, part in enumerate(folded[i] if whole else [t]):
                if k:
                    row = Text(" " * (gap + 2))
                row.append_text(part)
                if on:
                    row.stylize("bold cyan", gap)
                row.truncate(width, overflow="ellipsis")
                rows.append(row)
        if show < n:
            below = n - top - show
            rows.append(Text(T(f"  ↓ {below} more", f"  ↓ {below} lagi") if below else "", style="dim"))
        head = Text.from_markup(prompt)
        left = max(width - head.cell_len - 1, 10)  # a long answer: its end stays in view while you type
        head.append(typed if cell_len(typed) <= left else "…" + typed[-(left - 1):], style="bold")
        if not typed:
            head.append(f"  ({hint})", style="dim")
        head.truncate(width, overflow="ellipsis")
        rows.append(head)
        out = ("\x1b[%dF" % drawn if drawn else "") + "".join(
            "\x1b[2K" + to_ansi(r, width + 1).rstrip("\n") + ("\n" if k < len(rows) - 1 else "")
            for k, r in enumerate(rows))
        drawn = len(rows) - 1
        write_raw(out)

    def finish(shown: str) -> None:
        write_raw("\x1b[%dF" % drawn if drawn else "\r")
        write_raw("\x1b[J")  # hapus menu, cetak ringkasannya saja
        if brief and not shown:
            console.print(T("[dim]  Nothing changed[/]", "[dim]  Tidak ada yang diubah[/]"))
            return
        for i, line in enumerate(lines):
            t = line.copy() if isinstance(line, Text) else Text.from_markup(str(line))
            chosen = (i in checked) if multi else (str(i + 1) == shown)
            if (n > 20 or brief) and not chosen:  # a long list that scrolled: only the choice stays on the screen
                continue
            for k, part in enumerate(t.wrap(console, max(console.width - 5, 20)) or [t]):
                mark = "    " if k else "❯ " if chosen else "  "
                console.print(Text.assemble((mark, "bold cyan")) + part, style="bold cyan" if chosen else "")
        if not brief:
            console.print(Text.from_markup(prompt) + Text(shown, style="bold"))

    try:
        with _Keys() as keys:
            render()
            while True:
                k = keys.read()
                if k == "cancel":
                    finish("")
                    return CANCEL
                if k == "esc":
                    if typed:
                        typed = ""
                    else:
                        finish("")
                        return CANCEL
                elif k in ("up", "left") and not typed:
                    cur = (cur - 1) % n
                elif k in ("down", "right") and not typed:
                    cur = (cur + 1) % n
                elif k == "home" and not typed:
                    cur = 0
                elif k == "end" and not typed:
                    cur = n - 1
                elif k in ("up", "down", "left", "right", "home", "end"):
                    typed = ""  # mulai memilih dengan panah: ketikan dibuang
                elif k == "space" and multi and not typed:
                    checked ^= {cur}
                elif k == "enter":
                    if typed:
                        ans = typed
                    elif multi and checked:
                        ans = ",".join(str(i + 1) for i in sorted(checked))
                    else:
                        ans = str(cur + 1)
                        checked = checked or {cur}
                    finish(ans if typed or not multi else ", ".join(str(i + 1) for i in sorted(checked)))
                    return ans
                elif k == "backspace":
                    typed = typed[:-1]
                elif k == "space":
                    typed += " "
                elif len(k) == 1 and k.isprintable():
                    typed += k
                    if typed.isdigit() and 1 <= int(typed) <= n:  # angka: sorot pilihan itu juga
                        cur = int(typed) - 1
                render()
    except KeyboardInterrupt:
        with contextlib.suppress(Exception):
            finish("")
        return CANCEL
    except (OSError, ValueError, ImportError):  # terminal aneh: kembali ke cara lama
        console.print()
        return ask(prompt, raw=True)


# ---------- tombol Esc saat Claude bekerja ----------
class KeyWatcher:
    """Selama Claude bekerja tanpa prompt aktif (mode -p, cek goal saat start), tombol Esc ditangkap di sini.
    POSIX: terminal dipasang ke mode cbreak. Windows: console dibaca lewat msvcrt tiap 50 ms.

    Ketikan lain selama Claude bekerja ditampung (type-ahead) dan otomatis
    diisikan ke prompt berikutnya, mirip Claude Code.
    """

    def __init__(self) -> None:
        self.fd: int | None = None
        self.saved: list[Any] | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.on_esc: Any = None
        self.active = False
        self.typed = ""
        self.timer: asyncio.TimerHandle | None = None  # Windows: jadwal baca console berikutnya
        atexit.register(self.stop)

    def start(self, loop: asyncio.AbstractEventLoop, on_esc: Any) -> None:
        if not is_terminal(sys.stdin):
            return
        if termios is None:  # Windows
            if msvcrt is not None:
                self.loop, self.on_esc, self.saved = loop, on_esc, []
                self.resume()
            return
        self.loop, self.on_esc = loop, on_esc
        self.fd = sys.stdin.fileno()
        try:
            self.saved = termios.tcgetattr(self.fd)
        except termios.error:
            self.saved = None
            return
        self.resume()

    def _feed(self, ch: str) -> None:
        if ch in ("\x7f", "\b"):
            self.typed = self.typed[:-1]
        elif ch == "\x15":  # Ctrl+U
            self.typed = ""
        elif ch in ("\r", "\n"):
            self.typed += " " if self.typed and not self.typed.endswith(" ") else ""
        elif ch.isprintable():
            self.typed += ch

    def _read(self) -> None:
        try:
            data = os.read(self.fd, 256)  # type: ignore[arg-type]
        except OSError:
            return
        if data == b"\x1b":
            # Lewat SSH, tombol panah (\x1b[A) bisa datang terpecah. Tunggu sebentar:
            # kalau ada lanjutan berarti escape sequence, bukan tombol Esc.
            try:
                more = select.select([self.fd], [], [], 0.06)[0]
            except (ValueError, OSError):
                more = []
            if not more:
                self.on_esc()
                return
            try:
                data += os.read(self.fd, 256)  # type: ignore[arg-type]
            except OSError:
                return
        if data.startswith(b"\x1b"):
            return
        for ch in data.decode("utf-8", "ignore"):
            self._feed(ch)

    def _poll_windows(self) -> None:
        self.timer = None
        try:
            while msvcrt.kbhit():  # type: ignore[union-attr]
                ch = msvcrt.getwch()  # type: ignore[union-attr]
                if ch in ("\x00", "\xe0"):  # tombol khusus (panah, F1, …): kode keduanya dibuang
                    msvcrt.getwch()  # type: ignore[union-attr]
                elif ch == "\x1b":
                    self.on_esc()
                else:
                    self._feed(ch)
        except OSError:
            pass
        if self.active and self.loop is not None:
            self.timer = self.loop.call_later(0.05, self._poll_windows)

    def pause(self) -> None:
        """Kembalikan terminal ke mode normal (mis. untuk menanyakan izin)."""
        if not self.active:
            return
        self.active = False
        if termios is None:  # Windows
            if self.timer is not None:
                self.timer.cancel()
                self.timer = None
            return
        try:
            self.loop.remove_reader(self.fd)  # type: ignore[union-attr,arg-type]
        except (ValueError, RuntimeError):
            pass
        try:
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)  # type: ignore[union-attr,arg-type]
        except termios.error:  # type: ignore[union-attr]
            pass

    def resume(self) -> None:
        if self.active or self.saved is None or self.loop is None:
            return
        if termios is None:  # Windows
            self.active = True
            self.timer = self.loop.call_later(0.05, self._poll_windows)
            return
        try:
            tty.setcbreak(self.fd)  # type: ignore[union-attr]
            self.loop.add_reader(self.fd, self._read)  # type: ignore[arg-type]
            self.active = True
        except (termios.error, ValueError, RuntimeError):  # type: ignore[union-attr]
            pass

    def stop(self) -> None:
        self.pause()
        self.saved = None
        self.loop = None

    def take_typeahead(self) -> str:
        text, self.typed = self.typed.strip(), ""
        return text


# ---------- input prompt (prompt_toolkit: riwayat, completion, Shift+Tab, paste, status live) ----------
# Kata terakhir sebelum kursor; "\ " = spasi di dalam nama file. Lookbehind: tetap cepat untuk tempelan panjang.
LAST_WORD = re.compile(r"(?<!\S)(?:\\ |\S)*$")


class Completions(Completer):
    """/perintah di awal baris dan @path di mana saja (muncul saat mengetik, Tab untuk memilih)."""

    def __init__(self, prompt: "PromptInput"):
        self.prompt = prompt

    def get_completions(self, document: Any, complete_event: Any) -> Any:
        before = document.text_before_cursor
        word = LAST_WORD.search(before).group(0)  # type: ignore[union-attr]
        if word.startswith("/") and before.lstrip() == word:
            for it in menu_items(self.prompt.commands, word):
                yield Completion(it["name"] + " ", start_position=-len(word), display=it["name"], display_meta=clip_words(it["meta"], 90))
        elif word.startswith("@"):
            try:
                matches = self.prompt.path_matches(word)
            except (OSError, RuntimeError):  # RuntimeError: "@~namauser" yang tidak ada
                return
            for m in matches:
                yield Completion(m, start_position=-len(word), display=m.rstrip())


class PromptInput:
    """Prompt utama. Prompt ini tetap aktif saat Claude bekerja (seperti Claude Code): pesan dari mesin
    Claude (output tool, progres agent background, dll) dicetak DI ATAS prompt tanpa merusak ketikan,
    status kerja + tugas background tampil live di toolbar bawah, dan Enter saat Claude bekerja langsung
    mengirim pesan susulan / mengantrekan perintah (lihat UI.submit_while_busy)."""

    def __init__(self, ui: "UI"):
        self.ui = ui
        self.repo = ui.repo
        self.commands = CommandTable(LOCAL_COMMANDS)
        self.session: PromptSession | None = None
        self.interactive = is_terminal(sys.stdin) and is_terminal(sys.stdout)
        self.queue: deque[str] = deque()  # ketikan saat Claude bekerja yang menunggu giliran selesai (/perintah, !command, …)
        self.draft = ""  # ketikan yang belum dikirim saat prompt ditutup sementara (drain), dikembalikan ke prompt berikutnya
        self.ticker: asyncio.Task | None = None  # gambar ulang toolbar (spinner) saat Claude bekerja
        self.gap = False  # cetak baris kosong sebelum prompt (tidak untuk prompt pertama, header sudah berjarak)

    def path_matches(self, text: str) -> list[str]:
        frag = text[1:].replace("\\ ", " ")  # "@laporan\ akhir" -> "laporan akhir"
        base = Path(frag).expanduser() if frag.startswith(("/", "~")) else self.repo / frag
        ends_sep = frag.endswith(("/", "\\") if WINDOWS else "/")  # Windows: @src\ juga berarti "isi folder src"
        folder, prefix = (base, "") if ends_sep or not frag else (base.parent, base.name)
        out = []
        for p in sorted(folder.iterdir()):
            if not p.name.startswith(prefix) or p.name in (".git", "node_modules", "__pycache__"):
                continue
            if p.name.startswith(".") and not prefix.startswith("."):
                continue
            shown = (frag[: len(frag) - len(prefix)] + p.name).replace(" ", "\\ ")  # spasi di nama: ditulis "\ "
            out.append("@" + shown + ("/" if p.is_dir() else " "))
            if len(out) >= 200:
                break
        return out

    def active(self) -> bool:
        return self.session is not None and self.session.app.is_running

    def _build(self) -> PromptSession:
        migrate_history()
        ui = self.ui
        kb = KeyBindings()

        def buffer_empty() -> bool:
            return not get_app().current_buffer.text

        @kb.add("s-tab")
        def _cycle(event: Any) -> None:  # ganti mode izin di tempat, ketikan tidak hilang
            ui.cycle_mode()
            event.app.invalidate()

        @kb.add("enter")
        def _enter(event: Any) -> None:
            buf = event.current_buffer
            state = buf.complete_state
            is_cmd = buf.text.lstrip().startswith("/") and " " not in buf.text.strip()
            if state and state.current_completion is not None and not is_cmd:
                buf.complete_state = None  # pilih @path dari menu, pesan belum dikirim
                return
            if buf.text.endswith("\\"):  # lanjut baris
                buf.delete_before_cursor(1)
                buf.insert_text("\n")
                return
            if state and is_cmd and state.current_completion is None and state.completions:
                typed = buf.text.strip()
                starts = [c for c in state.completions if c.text.startswith(typed)]  # the rest only contains what was typed
                if typed in COMMAND_ALIASES:
                    pass  # another name of a command: runs as it is
                elif len(starts) == 1:
                    buf.apply_completion(starts[0])  # "/cont" + Enter -> /context
                elif starts and typed not in self.commands:
                    buf.go_to_completion(state.completions.index(starts[0]))  # "/c" is /clear, /compact, …: choose first
                    return
            if ui.busy():  # Claude sedang bekerja: prompt tetap aktif, pesan dikirim / diantrekan dari sini
                text = buf.text.strip()
                if text:
                    buf.reset(append_to_history=True)
                    ui.submit_while_busy(text)
                event.app.invalidate()
                return
            buf.validate_and_handle()

        @kb.add("escape", "enter")
        def _newline(event: Any) -> None:  # Alt/Option+Enter = baris baru
            event.current_buffer.insert_text("\n")

        def esc_is_ours() -> bool:  # mode vim: Esc di INSERT = ke NORMAL (milik vim); di NORMAL = hentikan Claude
            buf = get_app().current_buffer
            return not vim_enabled_now() or bool(buf.complete_state) or vim_insert_mode() is False

        def vim_enabled_now() -> bool:
            return get_app().editing_mode == EditingMode.VI

        @kb.add("escape", filter=Condition(esc_is_ours))
        def _esc(event: Any) -> None:
            buf = event.current_buffer
            if buf.complete_state:
                buf.cancel_completion()
            else:
                ui.interrupt_turn()  # Claude sedang bekerja (giliran kita / otomatis) -> hentikan

        @kb.add("c-c")
        def _ctrl_c(event: Any) -> None:
            if ui.interrupt_turn():  # Claude sedang bekerja -> hentikan dulu; Ctrl+C berikutnya baru ke "keluar"
                return
            event.app.exit(exception=KeyboardInterrupt(), style="class:aborting")

        @kb.add("c-d", filter=Condition(buffer_empty))
        def _ctrl_d(event: Any) -> None:
            if ui.busy() or ui.auto_running():  # tanya dulu di atas prompt, giliran yang jalan ikut mati
                asyncio.ensure_future(ui.confirm_exit_above())
            else:
                event.app.exit(exception=EOFError(), style="class:exiting")

        @kb.add("c-v")
        @kb.add("escape", "v")
        def _paste(event: Any) -> None:  # gambar di clipboard -> lampiran; tanpa gambar: tempel teksnya
            tok = ui.paste_image()
            if tok:
                event.current_buffer.insert_text(tok + " ")
                return
            text = clipboard_text().replace("\r\n", "\n").replace("\r", "\n")
            if text:
                event.current_buffer.insert_text(ui.paste_paths(text) or text)
            else:
                ui.note(T("[dim]The clipboard has no image or text that can be pasted here "
                          "(over SSH your computer's clipboard is out of reach: use @path or --gui).[/]",
                          "[dim]Clipboard tidak berisi gambar atau teks yang bisa ditempel di sini "
                          "(lewat SSH clipboard komputermu tidak terjangkau: pakai @path atau --gui).[/]"))

        @kb.add(Keys.BracketedPaste)
        def _bracketed(event: Any) -> None:  # file gambar yang diseret ke terminal (path-nya ditempel) -> lampiran
            data = event.data.replace("\r\n", "\n").replace("\r", "\n")
            event.current_buffer.insert_text(ui.paste_paths(data) or ui.paste_big_text(data) or data)

        @kb.add("up", filter=Condition(lambda: bool(self.queue) and buffer_empty()))
        def _unqueue(event: Any) -> None:  # ↑ di kolom kosong: ambil kembali ketikan terakhir yang masih antre
            event.current_buffer.insert_text(self.queue.pop())

        private_file(HISTORY_FILE)  # like a shell history: only this user can read what was typed
        session = PromptSession(
            history=FileHistory(str(HISTORY_FILE)),
            completer=Completions(self),
            complete_while_typing=True,
            reserve_space_for_menu=4,
            key_bindings=kb,
            bottom_toolbar=ui.toolbar,
            placeholder=self.placeholder,
            refresh_interval=1.0,  # toolbar diperbarui tiap detik saat idle (saat Claude bekerja: lihat _tick)
            prompt_continuation=ANSI("\x1b[1;36m… \x1b[0m"),
            style=PT_STYLE,
            editing_mode=EditingMode.VI if vim_enabled() else EditingMode.EMACS,
        )
        session.app.ttimeoutlen = 0.2  # Esc dikenali lebih cepat (bawaan 0.5 detik)
        session.app.timeoutlen = 0.4  # Esc tidak menunggu 1 detik penuh untuk kemungkinan Alt+Enter (Esc, Enter)
        return session

    def set_vim(self, on: bool) -> None:
        """/vim: ganti mode ketik di prompt yang sudah ada (prompt baru membaca pilihan tersimpan)."""
        if self.session is not None:
            self.session.editing_mode = EditingMode.VI if on else EditingMode.EMACS

    def placeholder(self) -> Any:
        """Petunjuk di kolom kosong saat Claude bekerja."""
        return ANSI(f"\x1b[2m{BUSY_HINT}\x1b[0m") if self.ui.busy() else ""

    async def _tick(self) -> None:
        """Gambar ulang toolbar lebih sering saat Claude bekerja (spinner), tiap detik saat idle."""
        while True:
            await asyncio.sleep(0.12 if self.ui.busy() or self.ui.auto_running() else 1.0)
            app = self.session.app if self.session else None
            if app is not None and app.is_running:
                app.invalidate()

    async def read(self, prefill: str = "") -> str:
        if not self.interactive:  # stdin/stdout bukan terminal (pipe): input() biasa
            console.print()
            line = await asyncio.get_running_loop().run_in_executor(None, input, "› ")
            return line.strip()
        if self.session is None:
            self.session = self._build()
        if self.ticker is None:
            self.ticker = asyncio.ensure_future(self._tick())
        while True:
            err, self.ui.turn_error = self.ui.turn_error, None
            if err is not None:  # giliran (task) gagal saat prompt sedang tidak aktif
                raise err
            if self.queue and not self.ui.busy():  # antrean dari saat Claude bekerja: diproses seperti diketik sekarang
                text = self.queue.popleft()
                console.print()
                console.print(Text.assemble(("› ", "bold cyan"), (text, "")))
                self.gap = True
                return text
            default, self.draft = prefill or self.draft, ""  # ketikan yang disimpan drain() kembali ke prompt
            self.session.app.erase_when_done = False
            if self.gap:  # jarak antara ketikan sebelumnya dan output Claude yang akan dicetak di atas prompt ini
                console.print()
            self.gap = True
            # Baris kosong ikut jadi bagian prompt: tetap ada di atas "› …" walau output Claude dicetak di atas prompt.
            result = await self.session.prompt_async(ANSI("\n" + PROMPT_TEXT), default=default, handle_sigint=False)
            if result is DRAIN:  # prompt ditutup sementara oleh drain(): proses antrean dulu
                continue
            return result.strip()

    def drain(self) -> None:
        """Giliran selesai dan ada antrean: tutup prompt sementara (ketikan disimpan) supaya loop utama
        memproses antrean seperti ketikan biasa; read() membuka prompt lagi dengan ketikan tadi."""
        app = self.session.app if self.session else None
        if app is None or not app.is_running:
            return
        if not self.queue or self.ui.busy():
            app.invalidate()
            return
        self.draft = app.current_buffer.text
        app.erase_when_done = True  # baris prompt dihapus supaya tidak terlihat seperti pesan yang terkirim
        with contextlib.suppress(Exception):
            app.exit(result=DRAIN)

    async def run_above(self, func: Any) -> Any:
        """Jalankan func (cetak output / tanya izin) di atas prompt yang sedang aktif, lalu gambar ulang prompt."""
        app = self.session.app if self.session else None
        if app is None or not app.is_running:
            return func()
        with set_app(app):
            return await run_in_terminal(func)

    async def above(self, func: Any) -> Any:
        """Seperti run_above, tapi func boleh async. Selama func jalan, prompt disembunyikan dan terminal
        dalam mode normal (input() bisa dipakai); setelah itu prompt digambar ulang."""

        async def call() -> Any:
            r = func()
            return await r if inspect.isawaitable(r) else r

        app = self.session.app if self.session else None
        if app is None or not app.is_running:
            return await call()
        with set_app(app):
            async with in_terminal():
                return await call()

    def abort(self, err: BaseException) -> None:
        """Hentikan prompt yang sedang aktif dengan error (mis. mesin Claude mati). Kalau prompt sedang
        tidak aktif, error disimpan dan dilempar oleh read() berikutnya."""
        app = self.session.app if self.session else None
        if app is not None and app.is_running and app.future is not None and not app.future.done():
            with contextlib.suppress(Exception):
                app.exit(exception=err)
                return
        self.ui.turn_error = err

    def stop(self) -> None:
        if self.ticker is not None:
            self.ticker.cancel()
            self.ticker = None


