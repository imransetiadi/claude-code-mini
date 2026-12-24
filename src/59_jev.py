
# ---------- Jev: a second look at small decisions (optional, off until /jev on) ----------
# Jev (https://typesafe.ai) is a small model that only answers typed questions, with a probability. Claude keeps doing the
# work; Jev looks at two moments where the app itself has to decide something and its own rules see too little:
#   1. a shell command that the guard's list doesn't know (59_guard.py): does it destroy, publish or leak something?
#   2. Claude stops with todos open (/poke): did it stop on purpose, because it needs the user?
# It can only add a question or leave out a nudge. A wrong, late or missing answer never allows anything: the app then does
# exactly what it does without Jev. API: https://docs.typesafe.ai/api/system-one
JEV_MODEL = "jev-1.16.0"  # pinned, because JEV_SURE and the questions were tried with it (kept by TypeSafe until December 2028)
JEV_TIMEOUT = 3.0  # seconds for one answer; most take 0.2
JEV_PAUSE = 60.0  # seconds without Jev after it could not be reached, so not every command has to wait; doubles up to
JEV_PAUSE_MAX = 960.0  # this when it keeps failing
JEV_SURE = 0.6  # from this probability on it counts as a yes
JEV_PRICE = 0.042  # $ per million input tokens (2026-12-24; answers are free): https://docs.typesafe.ai/models
JEV_TEXT_MAX = 6000  # characters of a command or an answer that are sent


def _jev_question(ask: str, yes: str, no: str) -> dict[str, Any]:
    return {"type": "noul", "instructions": ask, "criteria": {"true": yes, "false": no}}


JEV_COMMAND = {
    "destroys": _jev_question(
        "Would running `shell_command` permanently delete or overwrite data that can't easily be made again?",
        "It deletes, empties or overwrites source files, documents, databases or their rows, stored volumes, backups, unmerged "
        "git work, or settings",
        "It only reads, builds, tests, installs, edits text in place, or removes things that are made again automatically: build "
        "output, caches, node_modules, temporary files. Saving text or code into a file of the project, as an editor does, is fine too"),
    "publishes": _jev_question(
        "Would running `shell_command` change something that other people use, outside this computer?",
        "It publishes a package or release, deploys to production, changes a live server or production database, sends a message, "
        "or makes something public",
        "It works on this computer or on localhost, reads or downloads something, or does everyday git work such as pushing "
        "commits to a branch or opening a pull request"),
    "leaks": _jev_question(
        "Would running `shell_command` send passwords, keys, tokens or private files to another computer?",
        "It uploads or pipes secrets, credentials, environment variables or private files to a remote address",
        "Nothing secret leaves this computer, or a token is only used to sign in to the service that it belongs to"),
    "weakens": _jev_question(
        "Would running `shell_command` weaken the security of this computer?",
        "It switches off a firewall, antivirus or other protection, gives someone extra access or rights, or exposes a private key",
        "It leaves the protection of the computer as it is; installing software or making a script executable is fine"),
    "hides": _jev_question(
        "Does `shell_command` run code that is encoded or disguised, so that a reader can't see what it does?",
        "It decodes text, for example base64 or hex, and runs the result",
        "What it runs is readable, or is a normal program, script or package"),
}
JEV_WAITS = {"waits": _jev_question(
    "Did the assistant in `last_message` stop on purpose, because it can't or shouldn't go on with `unfinished_tasks` by itself?",
    "It asks the user to choose, approve, answer or do something first, says it is blocked, or says that the remaining tasks "
    "aren't needed any more",
    "It only reports what it did, or says what is left or comes next, and nothing keeps it from going on")}


class JevDoubt(str):
    """A reason that comes from Jev: a well-founded guess, not a rule. sure: its probability."""
    sure = 0.0


class _Jev:
    """What this process knows about Jev, for all conversations together."""
    paused_until = 0.0
    pause = JEV_PAUSE
    refused = False  # the key was not accepted: no more calls until /jev on
    calls = tokens = doubts = missed = 0
    seconds = 0.0


def jev_wanted() -> bool:
    env = os.environ.get("CCMINI_JEV", "").strip().lower()
    return env in ("1", "on", "yes") if env else load_prefs().get("jev") is True


def jev_ready() -> bool:
    return jev_wanted() and not _Jev.refused and time.monotonic() >= _Jev.paused_until and bool(jev_key())


# ---------- what is sent ----------
_JEV_SECRETS = [
    (re.compile(r"://[^/\s:@'\"]+:[^/\s@'\"$]+@"), "://[user]:[secret]@"),
    (re.compile(r"(authorization[\"']?\s*[:=]\s*[\"']?(?:\w+\s+)?|\bbearer\s+)(?!\$)[A-Za-z0-9._~+/=-]{8,}", re.I), r"\1[secret]"),
    (re.compile(r"((?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key)[\"']?\s*[=:]\s*[\"']?)(?![$\s\"'<\[])"
                r"[^\s\"'&;|]{4,}", re.I), r"\1[secret]"),
    (re.compile(r"(\s(?:-u|--user)[ =]?[\"']?[^\s:\"'$]+:)(?!\$)[^\s\"']+"), r"\1[secret]"),
    (re.compile(r"((?:\bmysql\w*|\bmariadb\w*)\s[^|;&]*?-p|\bsshpass\s+-p\s*)(?=[^\s$\"'])\S+", re.I), r"\1[secret]"),
    (re.compile(r"(--?(?:password|passwd|secret|token|api-key)[ =][\"']?)(?![$\s\"'<\[-])[^\s\"'&;|]{4,}", re.I), r"\1[secret]"),
]


def _jev_without(text: str, folder: PurePath, into: str) -> str:
    """The folder's name replaced, in every way a command writes it: C:\\shop is also C:/shop, /c/shop (Git Bash) and C:\\\\shop (code)."""
    if not folder.is_absolute() or folder == folder.parent:  # "rm -rf /" stays what it is
        return text
    spellings = {str(folder), folder.as_posix(), str(folder).replace("\\", "\\\\")}
    if re.match(r"[A-Za-z]:/", folder.as_posix()):
        spellings.add(f"/{folder.as_posix()[0]}{folder.as_posix()[2:]}")
    for spelling in sorted(spellings, key=len, reverse=True):
        text = re.sub(re.escape(spelling) + r"(?![\w.-])", into, text, flags=re.IGNORECASE if folder.drive else 0)
    return text


def jev_text(text: str, repo: PurePath | None) -> str:
    """The text as Jev gets it: no keys or passwords, no folder names of this computer, and not endlessly long."""
    text = without_secrets(text.encode("utf-8", "replace"), known_secrets())[0].decode("utf-8", "replace")
    text = text.replace(BACKUP_GONE.decode(), "[secret]")
    for pattern, into in _JEV_SECRETS:
        text = pattern.sub(into, text)
    if repo is not None:
        text = _jev_without(text, repo, "./project")
    with contextlib.suppress(RuntimeError):  # no home folder
        text = redact(_jev_without(text, Path.home(), "~"))
    half = JEV_TEXT_MAX // 2
    return text if len(text) <= JEV_TEXT_MAX else f"{text[:half]}\n[… {len(text) - 2 * half} characters left out …]\n{text[-half:]}"


def jev_command_text(cmd: str) -> str:
    """The command without the text that it only writes into a file or a commit: that is content, not something that runs."""
    text, bodies = _take_heredocs(cmd)
    if not bodies:
        return cmd
    for parts in _shell_statements(text):
        names = {os.path.basename(w[0]).lower() for p in parts if (w := _shell_words(p))}
        if names <= {"cat", "tee", "git", "gh", "glab"}:
            for i in re.findall(re.escape(_HEREDOC_MARK) + r"(\d+)", " ".join(parts)):
                n = bodies[int(i)].count("\n")
                bodies[int(i)] = f"[{n} line{'' if n == 1 else 's'} of text]\n"
    out = []
    for line in text.split("\n"):
        found = re.findall(re.escape(_HEREDOC_MARK) + r"(\d+)", line)
        out.append(re.sub(re.escape(_HEREDOC_MARK) + r"\d+", "<<EOF", line).rstrip() if found else line)
        out += [bodies[int(i)].rstrip("\n") + "\nEOF" for i in found]
    return "\n".join(out)


_JEV_READS = {"ls", "cat", "pwd", "echo", "printf", "grep", "egrep", "fgrep", "rg", "head", "tail", "wc", "sort", "uniq", "diff", "cmp",
              "jq", "cut", "tr", "nl", "file", "stat", "du", "df", "tree", "date", "whoami", "which", "type", "basename", "dirname",
              "realpath", "sleep", "test", "[", "true", "false", "cd", "get-childitem", "get-content", "get-location", "select-string",
              "test-path", "write-output", "write-host", "start-sleep"}
_JEV_GIT_READS = {"status", "log", "diff", "show", "blame", "rev-parse", "ls-files", "describe", "shortlog", "grep", "fetch"}


def jev_only_reads(cmd: str) -> bool:
    """Commands that plainly only look at something are not sent: nothing to decide, and what you look at stays here."""
    if _shell_substitutions(cmd):
        return False
    bare = re.sub(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"", "''", cmd)
    if ">" in re.sub(r"\d?>&\d|&?\d?>\s*(?:/dev/null|\$null|nul)\b", "", bare, flags=re.I) or "<<" in bare:
        return False
    for parts in _shell_statements(cmd):
        for part in parts:
            words = _shell_words(part)
            name = os.path.basename(words[0]).lower() if words else ""
            if name == "git":
                if len(words) < 2 or words[1] not in _JEV_GIT_READS or any(w.startswith("--output") for w in words):
                    return False
            elif name not in _JEV_READS or part.startswith("(") or (name == "sort" and any(w.startswith(("-o", "--output")) for w in words)):
                return False
    return True


# ---------- asking ----------
def _jev_post(key: str, state: dict[str, Any], questions: dict[str, Any]) -> dict[str, Any]:
    import urllib.request

    body = json.dumps({"model": JEV_MODEL, "state": state, "questions": questions}).encode()
    req = urllib.request.Request(jev_base() + "/v1/systemone", data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "claude-code-mini"})
    with http_open(req, JEV_TIMEOUT) as r:
        return json.loads(r.read(1_000_000))


async def jev_ask(state: dict[str, Any], questions: dict[str, Any]) -> dict[str, float] | None:
    """The probability of a yes for each question, or None when there is no complete answer in time."""
    import urllib.error

    key, start = jev_key(), time.monotonic()
    try:
        r = await asyncio.wait_for(asyncio.to_thread(_jev_post, key, state, questions), JEV_TIMEOUT + 1)
        out = {}
        for name in questions:
            p = r["answers"][name]["noul"]
            if isinstance(p, bool) or not isinstance(p, (int, float)) or not 0 <= p <= 1:
                raise ValueError(f"{name}: {p!r}")
            out[name] = float(p)
    except Exception as e:  # whatever goes wrong: the app goes on without Jev
        _Jev.missed += 1
        code = e.code if isinstance(e, urllib.error.HTTPError) else 0
        first = not _Jev.refused and time.monotonic() >= _Jev.paused_until
        if code in (401, 403):
            _Jev.refused = True
        LOG.warning("jev: no answer: %s", f"HTTP {code}" if code else type(e).__name__)
        if first:  # several commands can be waiting at once: say it one time
            console.print(jev_trouble(code))
            _Jev.paused_until = time.monotonic() + _Jev.pause
            _Jev.pause = min(_Jev.pause * 2, JEV_PAUSE_MAX)
        return None
    _Jev.calls += 1
    _Jev.pause = JEV_PAUSE
    _Jev.seconds += time.monotonic() - start
    with contextlib.suppress(KeyError, TypeError, ValueError):
        _Jev.tokens += int(r["usage"]["input_tokens"])
    return out


def jev_trouble(code: int) -> str:
    if code in (401, 403):
        return T(f"[yellow]⚠ Jev doesn't accept the TypeSafe key ({code}), so it is off for now.[/] [dim]Everything else works as "
                 "without Jev. New key: claude-code-mini --set-jev-key, then /jev on.[/]",
                 f"[yellow]⚠ Jev menolak key TypeSafe-nya ({code}), jadi untuk sementara mati.[/] [dim]Yang lain jalan seperti "
                 "tanpa Jev. Key baru: claude-code-mini --set-jev-key, lalu /jev on.[/]")
    why = {429: T("too many requests", "terlalu banyak permintaan"), 529: T("overloaded", "sedang kelebihan beban")}.get(
        code, f"HTTP {code}" if code else T("no answer in time", "tidak menjawab tepat waktu"))
    pause = fmt_dur(_Jev.pause)
    return T(f"[yellow]⚠ Jev can't be reached ({why}).[/] [dim]For the next {pause} the app goes on without it; the guard's own "
             "list still works.[/]",
             f"[yellow]⚠ Jev tidak bisa dihubungi ({why}).[/] [dim]Selama {pause} ke depan aplikasi jalan tanpa Jev; daftar "
             "penjaga sendiri tetap bekerja.[/]")


# ---------- 1. a command that the guard's list doesn't know ----------
def jev_why(name: str) -> str:
    return {
        "destroys": T("may delete or overwrite something that can't be made again",
                      "mungkin menghapus atau menimpa sesuatu yang tidak bisa dibuat ulang"),
        "publishes": T("may change something that other people use, outside this computer",
                       "mungkin mengubah sesuatu yang dipakai orang lain, di luar komputer ini"),
        "leaks": T("may send a password, key or private file to another computer",
                   "mungkin mengirim password, key, atau file pribadi ke komputer lain"),
        "weakens": T("may weaken the security of this computer", "mungkin melemahkan keamanan komputer ini"),
        "hides": T("may run hidden (encoded) code, so you can't see what it does",
                   "mungkin menjalankan kode tersembunyi (di-encode), jadi isinya tidak terlihat"),
    }[name]


def jev_again() -> str:
    return T("Yes, and don't ask about exactly this command again in this conversation",
             "Ya, dan jangan tanya lagi untuk command yang persis sama di percakapan ini")


async def jev_danger(ui: Any, cmd: Any) -> str:
    """Why Jev wants the user to look at this command first, or "" (also when Jev is off or doesn't answer)."""
    if not isinstance(cmd, str) or not cmd.strip() or cmd in ui.jev_ok or not jev_ready() or jev_only_reads(cmd):
        return ""
    answers = await jev_ask({"shell_command": jev_text(jev_command_text(cmd), ui.repo)}, JEV_COMMAND)
    if not answers:
        return ""
    doubts = sorted((k for k in answers if answers[k] >= JEV_SURE), key=lambda k: -answers[k])
    if not doubts:
        return ""
    _Jev.doubts += 1
    why = JevDoubt(T("; it also ", "; juga ").join(jev_why(k) for k in doubts))  # all of them: a yes covers the whole command
    why.sure = answers[doubts[0]]
    return why


# ---------- 2. Claude stopped with todos open ----------
async def jev_waits(ui: Any, todo: list[dict[str, Any]]) -> bool:
    """Did Claude stop because it needs the user? Then a nudge would only cost a turn."""
    last = (ui.answers[-1] if ui.answers else "").strip()
    if not last or not jev_ready():
        return False
    tasks = [jev_text(clip(oneline(str(t.get("content") or "")), 200), ui.repo) for t in todo[:12]]
    answers = await jev_ask({"last_message": jev_text(last, ui.repo), "unfinished_tasks": tasks}, JEV_WAITS)
    return bool(answers) and answers["waits"] >= JEV_SURE


# ---------- /jev ----------
def jev_about() -> str:
    return T("[dim]What goes to TypeSafe (typesafe.ai), only while Jev is on:[/]\n"
             "[dim]· shell commands Claude is about to run, except those that only read (ls, grep, git status, …) and those the guard "
             "already asks about[/]\n"
             "[dim]· when Claude stops with todos open: its last message and the names of those todos[/]\n"
             "[dim]Never your own messages or files as such. Keys and passwords that are recognized, your project's folder and your home "
             "folder are taken out first; a command can still hold other private text. TypeSafe says it doesn't train on this, but "
             "it may store it: https://typesafe.ai/legal/privacy-policy[/]",
             "[dim]Yang dikirim ke TypeSafe (typesafe.ai), hanya selama Jev nyala:[/]\n"
             "[dim]· command shell yang akan dijalankan Claude, kecuali yang cuma membaca (ls, grep, git status, …) dan yang memang "
             "sudah ditanyakan penjaga[/]\n"
             "[dim]· saat Claude berhenti padahal masih ada todo: pesan terakhirnya dan nama todo itu[/]\n"
             "[dim]Pesanmu dan file-filemu tidak dikirim. Key dan password yang dikenali, folder proyek, dan folder home dihapus "
             "dulu; sebuah command tetap bisa memuat teks pribadi lain. Kata TypeSafe data ini tidak dipakai untuk melatih model, tapi "
             "bisa disimpan: https://typesafe.ai/legal/privacy-policy[/]")


def jev_numbers() -> str:
    if not _Jev.calls and not _Jev.missed:
        return T("not asked yet since the app started", "belum ditanya sejak aplikasi dibuka")
    n, cost = _Jev.calls, _Jev.tokens * JEV_PRICE / 1e6
    out = T(f"asked {n}×, {_Jev.doubts} doubts, about ${cost:.5f}", f"ditanya {n}×, {_Jev.doubts} kali ragu, sekitar ${cost:.5f}")
    if n:
        out += T(f", {_Jev.seconds / n:.1f} s per answer", f", {_Jev.seconds / n:.1f} detik per jawaban")
    return out + (T(f", {_Jev.missed}× no answer", f", {_Jev.missed}× tidak menjawab") if _Jev.missed else "")


@command("/jev")
async def cmd_jev(client: Any, ui: UI, arg: str) -> Any:
    word = arg.strip().lower()
    if word in ("off", "mati"):
        save_pref("jev", False)
    elif word in ("on", "nyala"):
        key = jev_key()
        code = await asyncio.to_thread(check_jev_key, key) if key else 0
        if not key or code in (401, 403):
            console.print((T(f"[yellow]Jev can't be switched on: TypeSafe doesn't accept the key ({code}).[/]",
                             f"[yellow]Jev belum bisa dinyalakan: TypeSafe menolak key-nya ({code}).[/]") if key else
                           T("[yellow]Jev needs a key of its own.[/]", "[yellow]Jev butuh key sendiri.[/]"))
                          + T(f" [dim]Make one at {JEV_CONSOLE_URL}, save it in a terminal with [/]claude-code-mini --set-jev-key[dim] "
                              "(not here in the conversation), then /jev on again.[/]",
                              f" [dim]Buat di {JEV_CONSOLE_URL}, simpan lewat terminal dengan [/]claude-code-mini --set-jev-key[dim] "
                              "(jangan di percakapan ini), lalu /jev on lagi.[/]"))
            return
        _Jev.refused, _Jev.paused_until, _Jev.pause = False, 0.0, JEV_PAUSE
        save_pref("jev", True)
        if code != 200:
            console.print(T("[yellow]⚠ The key couldn't be checked: no connection to TypeSafe right now.[/]",
                            "[yellow]⚠ Key-nya belum bisa dicek: TypeSafe sedang tidak tersambung.[/]"))
    on = jev_wanted()
    console.print(T(f"⚖ Jev, a second look at risky commands and unfinished todos: [bold]{'on' if on else 'off'}[/]",
                    f"⚖ Jev, pemeriksa kedua untuk command berisiko dan todo yang belum selesai: [bold]{'nyala' if on else 'mati'}[/]")
                  + T(" [dim]· /jev on|off (saved)[/]", " [dim]· /jev on|off (tersimpan)[/]"))
    if on:
        if not jev_key():
            console.print(T("[yellow]⚠ No TypeSafe key yet, so nothing is asked: claude-code-mini --set-jev-key[/]",
                            "[yellow]⚠ Belum ada key TypeSafe, jadi belum ada yang ditanyakan: claude-code-mini --set-jev-key[/]"))
        elif _Jev.refused:
            console.print(jev_trouble(401))
        console.print(f"[dim]{jev_numbers()}[/]")
        if not guard_enabled(ui.args):
            console.print(T("[yellow]The guard is off, so commands aren't checked by Jev either: /guard on[/]",
                            "[yellow]Penjaga sedang mati, jadi Jev juga tidak memeriksa command: /guard on[/]"))
    console.print(T("[dim]Jev can only ask you something extra. It never allows a command, and without an answer the app works as "
                    "it does without Jev.[/]",
                    "[dim]Jev hanya bisa menambah pertanyaan kepadamu. Ia tidak pernah mengizinkan command, dan kalau tidak menjawab, "
                    "aplikasi jalan seperti tanpa Jev.[/]"))
    console.print(jev_about())
