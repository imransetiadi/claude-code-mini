
# ---------- dangerous shell commands: what /guard asks about ----------
# danger_reason() reads a command the way a shell would, just far enough to tell a command from text that only mentions
# one: `git commit -m "fix rm -rf ~"` is harmless, `bash -c "rm -rf ~"` is not. It is deliberately narrow: things that
# destroy work or a system and can't be undone, so it rarely asks about ordinary commands.
_HEREDOC = re.compile(r"(?<!<)<<-?[ \t]*(['\"]?)([A-Za-z_]\w*)\1([^\n]*)\n(.*?)(?:^[ \t]*\2(?=[\s)`]|$)|\Z)", re.S | re.M)
_HEREDOC_MARK = "<<ccmheredoc"
_SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "ash", "fish", "powershell", "pwsh"}
_EVALS = {"eval", "iex", "invoke-expression", "source", "."}
_FETCHERS = {"curl", "wget", "irm", "iwr", "invoke-webrequest", "invoke-restmethod"}
_SQL_CLIENTS = {"psql", "mysql", "mariadb", "sqlite3", "sqlcmd", "cockroach", "clickhouse-client", "duckdb", "bq", "snowsql"}
# Commands whose arguments are only text or files to read: a dangerous word in them does nothing.
_INERT = {"echo", "printf", "grep", "egrep", "fgrep", "rg", "ag", "ack", "cat", "less", "more", "head", "tail", "sed", "awk",
          "man", "which", "type", "ls", "wc", "sort", "uniq", "diff", "jq", "tee", "touch", "mkdir", "test", "[", "git", "gh",
          "glab", "write-output", "write-host", "select-string"}
_KEYWORDS = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "time", "command", "builtin", "exec", "nohup",
             "setsid"}
# Programs that run another command: their options that take a separate value, and how many arguments of their own follow.
_WRAPPERS: dict[str, tuple[set[str], int]] = {
    "sudo": ({"-u", "-g", "-h", "-p", "-C", "-T", "-U", "-r", "-t", "-D", "-R", "--user", "--group", "--chdir"}, 0),
    "doas": ({"-u", "-C"}, 0), "env": ({"-u", "-C", "--unset", "--chdir"}, 0), "nice": ({"-n"}, 0),
    "ionice": ({"-c", "-n", "-p"}, 0), "stdbuf": ({"-i", "-o", "-e"}, 0), "timeout": ({"-s", "-k", "--signal"}, 1),
    "xargs": ({"-n", "-I", "-P", "-L", "-d", "-a", "-s", "-E"}, 0)}
_ASSIGN = re.compile(r"[A-Za-z_]\w*\+?=")
_SQL_DROP = re.compile(r"\bdrop\s+(?:database|schema|table)\b|\btruncate\s+table\b", re.I)
_DISK_TOOL = re.compile(r"mkfs(?:\.\w+)?|wipefs|[sgc]?fdisk|parted|diskpart|clear-disk|format-volume")
_DISK_DEVICE = re.compile(r"/dev/(?:sd|hd|vd|xvd|nvme|mmcblk|disk|rdisk|mapper/)\w*", re.I)
_SYSTEM_DIR = re.compile(r"/(?:bin|boot|dev|etc|home|lib|lib64|opt|root|sbin|srv|sys|usr|var|Users|System|Applications|"
                         r"Library|Volumes|mnt|media)?|/(?:home|Users)/[^/]+|(?:/[a-z]|[a-z]:)(?:/(?:Windows|Program Files"
                         r"[^/]*|Users(?:/[^/]+)?))?", re.I)


def _take_heredocs(text: str) -> tuple[str, list[str]]:
    """Move heredoc bodies out of the text: they are data, except when a shell or a database client reads them."""
    bodies: list[str] = []

    def repl(m: re.Match) -> str:
        bodies.append(m.group(4))
        return f"{_HEREDOC_MARK}{len(bodies) - 1} {m.group(3)}\n"

    return _HEREDOC.sub(repl, text), bodies


def _shell_statements(text: str) -> list[list[str]]:
    """The command split like a shell does: statements (; && || & newline), each a list of its pipeline parts (|).
    Quoted text, $(…) and (…) stay in one piece."""
    out: list[list[str]] = []
    parts: list[str] = []
    cur: list[str] = []
    quote, depth, i, n = "", 0, 0, len(text)

    def end(statement: bool) -> None:
        parts.append("".join(cur).strip())
        cur.clear()
        if statement:
            if any(parts):
                out.append([p for p in parts if p])
            parts.clear()

    while i < n:
        c, nxt = text[i], text[i + 1:i + 2]
        if quote:
            cur.append(c)
            if c == "\\" and quote == '"' and nxt:
                cur.append(nxt)
                i += 1
            elif c == quote:
                quote = ""
        elif c == "\\" and nxt:
            cur.append(" " if nxt == "\n" else c + nxt)
            i += 1
        elif c in "'\"`":
            quote = c
            cur.append(c)
        elif c in "()":
            depth = max(depth + (1 if c == "(" else -1), 0)
            cur.append(c)
        elif c == "#" and (not cur or cur[-1].isspace()):  # a comment, up to the end of the line
            while i + 1 < n and text[i + 1] != "\n":
                i += 1
        elif depth:
            cur.append(c)
        elif c in ";\n":
            end(True)
        elif c == "|":
            end(nxt == "|")
            i += 1 if nxt in ("|", "&") and nxt else 0
        elif c == "&" and nxt != ">" and "".join(cur[-1:]) not in ("<", ">"):  # not part of 2>&1 or &>
            end(True)
            i += 1 if nxt == "&" else 0
        else:
            cur.append(c)
        i += 1
    end(True)
    return out


def _shell_substitutions(text: str) -> list[str]:
    """What $(…), `…` and <(…) in the text would run (single-quoted text is left alone)."""
    out: list[str] = []
    i, n, dq = 0, len(text), False
    while i < n:
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == '"':
            dq = not dq
        elif c == "'" and not dq:
            i = text.find("'", i + 1)
            if i < 0:
                break
        elif c == "`":
            j = text.find("`", i + 1)
            if j < 0:
                break
            out.append(text[i + 1:j])
            i = j
        elif c == "(" and i and text[i - 1] in "$<>":
            depth, j = 1, i + 1
            while j < n and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            out.append(text[i + 1:j - 1 if not depth else j])
            i = j - 1
        i += 1
    return out


def _shell_words(raw: str) -> list[str]:
    """The words of one simple command, without what comes before the program itself: variables, sudo, env, time, …"""
    if re.search(r"\b[A-Za-z]:\\|~\\|\$home\\|\$env:\w+", raw, re.I):  # a Windows path: \ is a separator, not an escape
        raw = raw.replace("\\", "/")
    try:
        words = shlex.split(raw)
    except ValueError:
        words = raw.split()
    while words:
        w = words[0].lstrip("({")
        if not w or w in _KEYWORDS or _ASSIGN.match(w):
            words = words[1:]
            continue
        name = os.path.basename(w).lower()
        if name not in _WRAPPERS:
            return [w, *words[1:]]
        takes_value, own = _WRAPPERS[name]
        words = words[1:]
        while words and (words[0].startswith("-") or _ASSIGN.match(words[0])):
            words = words[2 if words[0] in takes_value else 1:]
        words = words[own:]
    return []


def _delete_reason(target: str, repo: Path | None) -> str:
    """Why deleting this path recursively is a disaster, or "": the disk, a system folder, a home folder, the project."""
    import posixpath

    shown = target
    t = re.split(r"[<>]", target.strip())[0].replace("\\", "/")
    t = re.sub(r"^(?:\$\{HOME\}|\$HOME|\$env:(?:USERPROFILE|HOME))(?=/|$)", "~", t, flags=re.I)
    t = re.sub(r"^(?:\$\{PWD\}|\$PWD|\$\(pwd\)|`pwd`)(?=/|$)", ".", t)
    if not t:
        return ""
    everything = T(f"deletes {shown} and everything in it", f"menghapus {shown} beserta seluruh isinya")
    history = T("deletes the project's git history (.git)", "menghapus riwayat git proyek ini (.git)")
    if t in ("*", ".*") or re.fullmatch(r"~[\w.-]*/?", t):
        return everything
    base = re.sub(r"/(?:\*|\.\*|\{\*,\.\*\})$", "", t) or "/"  # "dir/*": everything in dir
    home = ""
    with contextlib.suppress(RuntimeError):
        home = Path.home().as_posix()
    if base == "~" or base.startswith("~/"):
        base = home + base[1:]
    path = re.sub(r"^/+", "/", posixpath.normpath(base))
    if WINDOWS:  # Git Bash writes D:/work as /d/work
        path = re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", path)
    if path == "." or re.fullmatch(r"(?:\.\./)*\.\.", path):
        return everything
    if path == ".git":
        return history
    root = repo.as_posix() if repo is not None else ""
    if not path.startswith("/") and not re.match(r"[A-Za-z]:", path):
        if not root:
            return ""
        path = posixpath.normpath(posixpath.join(root, path))
    elif _SYSTEM_DIR.fullmatch(path):
        return everything
    fold = str.lower if WINDOWS or sys.platform == "darwin" else str
    if home and (fold(home) + "/").startswith(fold(path).rstrip("/") + "/"):
        return everything
    if root and (fold(root) + "/").startswith(fold(path).rstrip("/") + "/"):
        return T(f"deletes the whole project folder ({shown})", f"menghapus seluruh folder proyek ({shown})")
    return history if root and fold(path) == fold(root) + "/.git" else ""


def _rm_reason(words: list[str], repo: Path | None) -> str:
    """rm, and PowerShell's Remove-Item with its short names."""
    name, args = os.path.basename(words[0]).lower(), words[1:]
    flags = [a for a in args if a.startswith("-") or (name != "rm" and re.fullmatch(r"/[a-zA-Z]", a))]  # rmdir /s; "rm -rf /d" is a drive
    if name == "rm" and "--no-preserve-root" in flags:
        return T("deletes everything from the root of the disk", "menghapus semua mulai dari akar disk")
    if name == "rm":
        recursive = any(f == "--recursive" or (not f.startswith("--") and "r" in f.lower()) for f in flags)
    else:
        recursive = any(re.match(r"-r|/s$", f, re.I) for f in flags)
    if not recursive:
        return ""
    return next((why for a in args if a not in flags and (why := _delete_reason(a, repo))), "")


def _git_reason(args: list[str]) -> str:
    while args and args[0].startswith("-"):  # git -C dir, -c name=value, --git-dir dir, …
        args = args[2 if args[0] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1:]
    if not args:
        return ""
    sub, rest = args[0], args[1:]
    short = "".join(a[1:] for a in rest if re.fullmatch(r"-[A-Za-z]+", a))
    if "--dry-run" in rest or (sub in ("push", "clean") and "n" in short):
        return ""
    if sub == "push" and ("--force" in rest or "--mirror" in rest or "f" in short
                          or any(a.startswith("+") and len(a) > 1 for a in rest)):
        return T("force-pushes, which rewrites history on the remote", "force-push, yang menulis ulang riwayat di remote")
    if sub == "reset" and "--hard" in rest:
        return T("throws away uncommitted changes (git reset --hard)", "membuang perubahan yang belum di-commit (git reset --hard)")
    if sub == "clean" and ("--force" in rest or "f" in short):
        return T("deletes untracked files (git clean -f)", "menghapus file yang tidak dilacak git (git clean -f)")
    everything = any(a in (".", "./", ":/", "*") for a in rest)
    if (sub == "checkout" and (everything or "--force" in rest or "f" in short)) \
            or (sub == "switch" and ("--force" in rest or "--discard-changes" in rest or "f" in short)) \
            or (sub == "restore" and everything and ("--staged" not in rest and "S" not in short
                                                     or "--worktree" in rest or "W" in short)):
        return T(f"throws away uncommitted changes (git {sub})", f"membuang perubahan yang belum di-commit (git {sub})")
    if sub == "stash" and rest[:1] == ["clear"]:
        return T("deletes every stashed change (git stash clear)", "menghapus semua perubahan di stash (git stash clear)")
    return ""


def _find_reason(args: list[str], repo: Path | None) -> str:
    """find <dir> -delete (or -exec rm) without any filter: the same as rm -rf <dir>."""
    runs_rm = any(a in ("-exec", "-execdir") and os.path.basename(b) == "rm" for a, b in zip(args, args[1:], strict=False))
    if "-delete" not in args and not runs_rm:
        return ""
    if any(re.match(r"-(?:i?name|i?path|i?regex|i?wholename|newer|[amc]time|[amc]min|size|empty|user|group|perm)", a) for a in args):
        return ""
    starts = []
    for a in args:
        if a.startswith(("-", "(", "!")):
            break
        starts.append(a)
    return next((why for a in starts or ["."] if (why := _delete_reason(a, repo))), "")


def _simple_reason(raw: str, words: list[str], repo: Path | None, own: list[tuple[str, str]]) -> str:
    """Why this one simple command is dangerous, or ""."""
    name, args = os.path.basename(words[0]).lower(), words[1:]
    name = name[:-4] if name.endswith(".exe") else name
    if name in ("rm", "remove-item", "ri", "rd", "rmdir", "del", "erase"):
        return _rm_reason([name, *args], repo)
    if name == "git":
        return _git_reason(args)
    if name == "find":
        return _find_reason(args, repo)
    if (_DISK_TOOL.fullmatch(name) and not any(a in ("-l", "--list", "-h", "--help", "-V", "--version", "print") for a in args)) \
            or (name == "format" and any(re.fullmatch(r"[a-z]:/?", a, re.I) for a in args)) \
            or (name == "diskutil" and any(a.lower().startswith(("erase", "partition", "zero")) for a in args)):
        return T("formats or repartitions a disk", "memformat atau mempartisi ulang disk")
    if name == "dd" and any(a.startswith("of=") and _DISK_DEVICE.match(a[3:]) for a in args):
        return T("writes straight onto a disk device", "menulis langsung ke perangkat disk")
    if name in ("shutdown", "reboot", "halt", "poweroff", "stop-computer", "restart-computer") \
            or (name == "systemctl" and any(a in ("reboot", "poweroff", "halt") for a in args)):
        return T("shuts down or restarts the computer", "mematikan atau me-restart komputer")
    if name in ("chmod", "chown", "chgrp"):
        recursive = any(a == "--recursive" or re.fullmatch(r"-[A-Za-z]*R[A-Za-z]*", a) for a in args)
        if recursive and any(_SYSTEM_DIR.fullmatch(a.rstrip("*").rstrip("/") or "/") for a in args if a.startswith("/")):
            return T("changes permissions of the whole system", "mengubah izin seluruh sistem")
    if name not in _INERT and _SQL_DROP.search(raw):
        return T("deletes a database or table", "menghapus database atau tabel")
    return _cloud_reason(name, args) or _own_reason(raw, words, own)


def danger_reason(cmd: Any, repo: Path | None = None, own: list[tuple[str, str]] | None = None, _depth: int = 0) -> str:
    """Why a shell command is dangerous enough to always ask first, or "" when it isn't. repo: the project folder, own:
    the project's own list (guard_rules)."""
    if not isinstance(cmd, str) or not cmd.strip() or _depth > 5:
        return ""
    if re.search(r":\s*\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", cmd):
        return T("is a fork bomb", "adalah fork bomb")
    text, bodies = _take_heredocs(cmd)
    remote = T("runs a script straight from the internet", "menjalankan script langsung dari internet")
    for parts in _shell_statements(text):
        commands = [_shell_words(p) for p in parts]
        names = [os.path.basename(w[0]).lower() if w else "" for w in commands]
        fetched = False
        for raw, words, name in zip(parts, commands, names, strict=True):
            inner = _shell_substitutions(raw)
            if raw.startswith("("):
                inner.append(raw[1:].rsplit(")", 1)[0])
            elif words:
                why = _simple_reason(raw, words, repo, own or [])
                if why:
                    return why
            if name in _SHELLS and any(re.fullmatch(r"-\w*c|-command", w, re.I) for w in words):  # bash -c "…"
                k = next(i for i, w in enumerate(words) if re.fullmatch(r"-\w*c|-command", w, re.I))
                inner.append(" ".join(words[k + 1:] if name in ("powershell", "pwsh") else words[k + 1:k + 2]))
            elif name == "eval":
                inner.append(" ".join(words[1:]))
            for sub in inner:
                why = danger_reason(sub, repo, own, _depth + 1)
                if why:
                    return why
            runs_text = name in _SHELLS or name in _EVALS
            if runs_text and any(os.path.basename((_shell_words(s) or [""])[0]).lower() in _FETCHERS for s in inner):
                return remote  # sh -c "$(curl …)", bash <(curl …), iex (irm …)
            if name in ("iex", "invoke-expression") and re.search(r"\b(?:irm|iwr|invoke-webrequest|invoke-restmethod|"
                                                                  r"downloadstring)\b", raw, re.I):
                return remote
            reads_stdin = runs_text or (re.fullmatch(r"python[\d.]*|perl|ruby|node", name)
                                        and all(w == "-" for w in words[1:]))
            if fetched and reads_stdin:  # curl … | bash
                return remote
            fetched = fetched or name in _FETCHERS
            if re.search(r">\s*" + _DISK_DEVICE.pattern, re.sub(r"'[^']*'|\"[^\"]*\"", "", raw), re.I):
                return T("writes straight onto a disk device", "menulis langsung ke perangkat disk")
        if any(n in _SQL_CLIENTS for n in names) and _SQL_DROP.search(" ".join(parts)):  # echo "DROP TABLE x" | psql
            return T("deletes a database or table", "menghapus database atau tabel")
        for num in re.findall(re.escape(_HEREDOC_MARK) + r"(\d+)", " ".join(parts)):
            body = bodies[int(num)] if int(num) < len(bodies) else ""
            if any(n in _SHELLS for n in names):
                why = danger_reason(body, repo, own, _depth + 1)
                if why:
                    return why
            elif not all(n in _INERT for n in names) and _SQL_DROP.search(body):
                return T("deletes a database or table", "menghapus database atau tabel")
    return ""
