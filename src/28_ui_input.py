class UIInputMixin:
    """Bagian UI: !command, # catatan, lampiran (gambar ditempel, file diseret) dan @mention."""

    # ---------- fitur input ala Claude Code ----------
    def run_shell(self, cmd: str) -> None:
        """'!command': jalankan langsung di folder repo, output-nya dikirim ke Claude di pesan berikutnya."""
        if not cmd:
            return
        console.print(Text.assemble(("! ", "bold magenta"), (cmd, "bold")))
        own_group: dict[str, Any] = {}
        if getattr(self, "gui", False):  # GUI: command jalan di grup proses sendiri supaya tombol Stop bisa mematikannya
            own_group = ({"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)} if WINDOWS
                         else {"start_new_session": True})
        proc = None
        try:
            proc = subprocess.Popen(shell_command(cmd), cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, **own_group)
            self.shell_proc, self.shell_stopped = proc, False
            deadline = time.monotonic() + 600
            while True:
                try:
                    out, err = proc.communicate(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    if self.shell_stopped and proc.poll() is not None:
                        # Stop: shell-nya sudah mati, tapi proses cucu yang lolos dari kill (mis. baru saja dijalankan
                        # shell saat taskkill) masih memegang pipe output -> jangan menunggu sampai ia selesai.
                        out, err = "", ""
                        break
                    if time.monotonic() > deadline:
                        raise
            code = proc.returncode
            if self.shell_stopped:
                err = (err + "\n" if err else "") + T("stopped by user", "dihentikan user")
        except KeyboardInterrupt:
            if proc is not None:
                kill_tree(proc)
            console.print(T("[yellow]  ⎿ cancelled[/]", "[yellow]  ⎿ dibatalkan[/]"))
            return
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            out, err, code = "", T("timed out after 600 seconds", "timeout setelah 600 detik"), -1
        except (OSError, ValueError) as e:
            console.print(T(f"[red]  ⎿ Couldn't run the command: {rich_escape(str(e))}[/]",
                            f"[red]  ⎿ Command tidak bisa dijalankan: {rich_escape(str(e))}[/]"))
            return
        finally:
            self.shell_proc = None
        combined = (out + ("\n" if out and err else "") + err).rstrip("\n")
        lines = combined.splitlines() or [T("(no output)", "(tidak ada output)")]
        shown = "\n    ".join(clip(x, 200) for x in lines[:30])
        if len(lines) > 30:
            shown += T(f"\n    … +{many(len(lines) - 30, 'line')}", f"\n    … +{len(lines) - 30} baris")
        console.print(Text(f"  ⎿ {shown}", style="red" if code else "dim"))
        if code:
            console.print(f"[dim]  exit code {code}[/]")
        if len(combined) > MAX_SHELL_CONTEXT:
            combined = T("…(truncated)…\n", "…(dipotong)…\n") + combined[-MAX_SHELL_CONTEXT:]
        self.pending_context.append(
            f"<bash-input>{cmd}</bash-input>\n<bash-output exit_code=\"{code}\">\n{combined}\n</bash-output>"
        )
        console.print(T("[dim]  (the output will be sent to Claude with your next message)[/]",
                        "[dim]  (output akan ikut dikirim ke Claude bersama pesan berikutnya)[/]"))

    def add_memory(self, note: str) -> None:
        """'# catatan': tambahkan ke CLAUDE.md di repo, seperti shortcut # di Claude Code."""
        path = self.repo / "CLAUDE.md"
        try:
            existing = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
            with path.open("a", encoding="utf-8") as f:
                if not existing:
                    f.write("# CLAUDE.md\n\n")
                elif not existing.endswith("\n"):
                    f.write("\n")
                f.write(f"- {note}\n")
        except (OSError, ValueError) as e:
            console.print(T(f"[red]✗ Couldn't write CLAUDE.md: {rich_escape(str(e))}[/]",
                            f"[red]✗ Gagal menulis CLAUDE.md: {rich_escape(str(e))}[/]"))
            return
        console.print(T("[green]✓ Saved to project memory[/] [dim](CLAUDE.md)[/]",
                        "[green]✓ Disimpan ke memori proyek[/] [dim](CLAUDE.md)[/]"))
        self.pending_context.append(T(f"(The user added a note to CLAUDE.md; follow it from now on: {note})",
                                      f"(User menambahkan catatan ke CLAUDE.md, ikuti mulai sekarang: {note})"))

    # ---------- lampiran: gambar ditempel (Ctrl+V) atau file diseret ke terminal ----------
    ATT_TOKEN_RE = re.compile(r"\[(?:Gambar|Lampiran|Image|File) #(\d+)\]")  # both languages

    def add_attachment(self, path: Path) -> str:
        """Daftarkan file lampiran; mengembalikan token yang ditaruh di ketikan user, mis. "[Gambar #1]"."""
        self.att_seq += 1
        self.attachments[self.att_seq] = path
        img = path.suffix.lower() in IMAGE_TYPES
        return T(f"[{'Image' if img else 'File'} #{self.att_seq}]", f"[{'Gambar' if img else 'Lampiran'} #{self.att_seq}]")

    def paste_image(self) -> str | None:
        """Gambar di clipboard -> token lampiran (None kalau clipboard tidak berisi gambar)."""
        path = clipboard_image()
        if path is None:
            return None
        tok = self.add_attachment(path)
        size = fmt_size(path.stat().st_size)
        self.note(T(f"[dim]📎 {tok} pasted from the clipboard ({size}) · delete it from your message "
                    "to cancel[/]",
                    f"[dim]📎 {tok} ditempel dari clipboard ({size}) · hapus teksnya dari pesan "
                    "untuk membatalkan[/]"))
        return tok

    def paste_big_text(self, data: str) -> str | None:
        """Tempelan teks raksasa (log, dump) -> lampiran .txt, supaya kolom ketik dan riwayat input tetap ringan
        (T3 Code melakukan hal yang sama mulai 32 KB). None kalau tempelannya biasa saja."""
        if len(data.encode("utf-8", "replace")) < BIG_PASTE_BYTES:
            return None
        try:
            path = upload_folder() / T(f"paste-{self.att_seq + 1}.txt", f"tempelan-{self.att_seq + 1}.txt")
            path.write_text(data, encoding="utf-8", errors="replace")
        except OSError:
            return None
        tok = self.add_attachment(path)
        size = fmt_size(len(data.encode('utf-8', 'replace')))
        self.note(T(f"[dim]📎 {tok}: long text ({size}, "
                    f"{data.count(chr(10)) + 1} lines) attached as a file · delete it from your message to cancel[/]",
                    f"[dim]📎 {tok}: teks panjang ({size}, "
                    f"{data.count(chr(10)) + 1} baris) dilampirkan sebagai file · hapus teksnya dari pesan untuk membatalkan[/]"))
        return tok + " "

    def paste_paths(self, data: str) -> str | None:
        """Tempelan yang isinya hanya path file gambar/PDF (file diseret ke terminal, atau path disalin) -> token
        lampiran. None kalau bukan itu: tempelannya diperlakukan sebagai teks biasa."""
        text = data.strip()
        if not text or "\n" in text or len(text) > 4000:
            return None
        try:
            parts = shlex.split(text, posix=not WINDOWS)
        except ValueError:
            return None
        files = []
        for part in parts:
            part = part.strip("\"'")
            if part.startswith("file://"):
                part = urllib.parse.unquote(urllib.parse.urlsplit(part).path)
            f = Path(part).expanduser()
            try:
                if not (f.is_absolute() and f.suffix.lower() in ATTACH_EXTS and f.is_file()):
                    return None
            except OSError:
                return None
            files.append(f)
        toks = []
        for f in files:
            stored = store_attachment(f)
            if stored is None:
                self.note(T(f"[yellow]📎 {rich_escape(f.name)} can't be attached (max "
                            f"{UPLOAD_MAX // 1024 // 1024} MB).[/]",
                            f"[yellow]📎 {rich_escape(f.name)} tidak bisa dilampirkan (maks "
                            f"{UPLOAD_MAX // 1024 // 1024} MB).[/]"))
                return None
            toks.append(self.add_attachment(stored))
        if not toks:
            return None
        names = rich_escape(', '.join(f.name for f in files))
        self.note(T(f"[dim]📎 {' '.join(toks)}: {names} attached · delete them from your message "
                    "to cancel[/]",
                    f"[dim]📎 {' '.join(toks)}: {names} dilampirkan · hapus "
                    "teksnya dari pesan untuk membatalkan[/]"))
        return " ".join(toks) + " "

    def expand_attachments(self, prompt: str, extra: list[Path] | None = None) -> str:
        """Token "[Gambar #N]" yang masih ada di pesan -> daftar lampiran untuk Claude (format yang sama dengan GUI)."""
        used: list[Path] = []
        for m in self.ATT_TOKEN_RE.finditer(prompt):
            f = self.attachments.pop(int(m.group(1)), None)
            if f is not None and f not in used:
                used.append(f)
        used += [f for f in extra or [] if f not in used]
        if not used:
            return prompt
        for f in used:
            console.print(T(f"[dim]  ⎿ Attaching {rich_escape(f.name)}[/]", f"[dim]  ⎿ Melampirkan {rich_escape(f.name)}[/]"))
        return (prompt + "\n\n" + ATT_HEAD + "\n"
                + "\n".join(f"- {f}" + (T(" (image)", " (gambar)") if f.suffix.lower() in IMAGE_TYPES else "") for f in used))

    MENTION_RE = re.compile(r"(?<![\w`])@((?:\\ |[^\s`'\"])+)")  # "\ " (spasi ber-escape) dicoba dulu

    def expand_mentions(self, prompt: str) -> str:
        """'@path' -> isi file (atau daftar isi folder) dilampirkan ke pesan; gambar/PDF jadi lampiran untuk Read."""
        blocks = []
        seen = set()
        self.mention_files: list[Path] = []
        for m in self.MENTION_RE.finditer(prompt):
            raw = m.group(1).rstrip(".,;:!?)").replace("\\ ", " ")
            if raw in seen:
                continue
            seen.add(raw)
            shown = rich_escape(raw)  # app/[id]/page.tsx: [id] is part of the name, not a colour tag
            p = self.abs_path(raw)
            try:
                if p.is_file():
                    if p.suffix.lower() in ATTACH_EXTS:  # gambar / PDF: Claude membacanya sendiri dengan tool Read
                        self.mention_files.append(p)
                        continue
                    with p.open("rb") as fh:  # file berukuran GB tidak dimuat seluruhnya ke memori
                        data = fh.read(MAX_MENTION_BYTES + 1)
                    if b"\0" in data[:8000]:
                        console.print(T(f"[dim]  ⎿ @{shown}: binary file, only its path is mentioned[/]",
                                        f"[dim]  ⎿ @{shown}: file biner, cuma path-nya yang disebut[/]"))
                        continue
                    text = data[:MAX_MENTION_BYTES].decode("utf-8", "replace")
                    cut = T("\n…(truncated)…", "\n…(dipotong)…") if len(data) > MAX_MENTION_BYTES else ""
                    blocks.append(f'<file path="{raw}">\n{text}{cut}\n</file>')
                    console.print(T(f"[dim]  ⎿ Attaching @{shown} ({many(len(text.splitlines()), 'line')})[/]",
                                    f"[dim]  ⎿ Melampirkan @{shown} ({len(text.splitlines())} baris)[/]"))
                elif p.is_dir():
                    names = sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir()
                                   if x.name not in (".git", "node_modules", "__pycache__"))
                    blocks.append(f'<directory path="{raw}">\n' + "\n".join(names[:300]) + "\n</directory>")
                    console.print(T(f"[dim]  ⎿ Attaching the listing of @{shown} ({many(len(names), 'item')})[/]",
                                    f"[dim]  ⎿ Melampirkan isi folder @{shown} ({len(names)} item)[/]"))
            except OSError:
                continue
        if not blocks:
            return prompt
        return (prompt + T("\n\nFiles/folders the user mentioned with @ (already attached, no need to read them again):\n",
                           "\n\nFile/folder yang disebut user dengan @ (sudah dilampirkan, tidak perlu dibaca ulang):\n")
                + "\n".join(blocks))


