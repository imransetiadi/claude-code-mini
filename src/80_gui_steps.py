# ---------- GUI: what a step of Claude shows ----------
# A step is one line in the browser ("Editing src/app.py  +6 −2"); its details open under it. The page gets the facts
# (path, diff rows, lines added and removed, a short result) and draws them itself, so diffs look the same everywhere.
STEP_DIFF_ROWS = 400  # rows of one edit sent to the page; the rest is counted ("… 120 more lines")
SHELL_TOOLS = ("Bash", "PowerShell")
QUIET_TOOLS = ("ToolSearch",)  # the engine loading a tool's definition: says nothing about the work
FILE_TOOLS = ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit")


def step_diff(ui: Any, name: str, inp: dict[str, Any]) -> dict[str, Any]:
    """Edit / MultiEdit / Write as rows for the page: {rows: [[number, sign, text]], add, del, more}. sign: "+", "-",
    " ", or "@" for a gap."""
    path = str(inp.get("file_path") or "")
    rows: list[tuple[int | None, str, str]] = []
    adds = dels = 0
    if name == "Write":
        lines = str(inp.get("content") or "").splitlines()
        rows, adds = [(i, "+", line) for i, line in enumerate(lines[:STEP_DIFF_ROWS + 1], 1)], len(lines)
        more = max(0, len(lines) - STEP_DIFF_ROWS)
    else:
        edits = [e for e in inp.get("edits") or [] if isinstance(e, dict)] if name == "MultiEdit" else [inp]
        for e in edits:
            part, a, d = ui.edit_rows(path, str(e.get("old_string") or ""), str(e.get("new_string") or ""))
            if rows and part:
                rows.append((None, "@", ""))
            rows += part
            adds, dels = adds + a, dels + d
        more = max(0, len(rows) - STEP_DIFF_ROWS)
    return {"rows": [[n, "@" if sign == "⋮" else sign, clip(text, 2000)] for n, sign, text in rows[:STEP_DIFF_ROWS]],
            "add": adds, "del": dels, "more": more}


def step_facts(ui: Any, name: str, inp: dict[str, Any], history: bool = False) -> dict[str, Any]:
    """What the page needs to draw a step. history = a conversation opened again: no diff rows, because the line numbers
    can't be told from a file that has changed since."""
    out: dict[str, Any] = {"tool": name}
    path = inp.get("file_path") or inp.get("notebook_path")
    if name in FILE_TOOLS and path:
        out["path"] = ui.rel(str(path))
    if name in SHELL_TOOLS:
        out["desc"] = clip(oneline(str(inp.get("description") or "")), 200)
    if name in ("Edit", "MultiEdit", "Write"):
        d = step_diff(ui, name, inp)
        out["add"], out["del"] = d["add"], d["del"]
        if not history:
            out["diff"] = {"rows": d["rows"], "more": d["more"]}
    return out


def step_note(name: str, text: str, error: bool) -> str:
    """The result of a step in a few words, shown at the end of its line."""
    text = text.strip()
    lines = text.splitlines()
    if name in SHELL_TOOLS:
        m = re.match(r"Exit code (\d+)", text)
        if error:
            return T(f"exit code {m.group(1)}", f"kode keluar {m.group(1)}") if m else T("failed", "gagal")
        last = next((ln.strip() for ln in reversed(lines) if re.search(r"\w", ln)), "")
        return clip(last, 80)
    if error:
        return T("failed", "gagal")
    if name == "Read":
        n = len(lines)
        return T(f"{n} line{'' if n == 1 else 's'}", f"{n} baris")
    if name in ("Grep", "Glob"):
        m = re.match(r"Found (\d+) (?:file|total)", text)
        n = int(m.group(1)) if m else 0 if not text or text.startswith("No ") else len(lines)
        return T("nothing found", "tidak ada") if not n else T(f"{n} result{'' if n == 1 else 's'}", f"{n} hasil")
    return ""


def permission_facts(ui: Any, tool: str, inp: dict[str, Any], ctx: Any) -> dict[str, Any]:
    """The contents of a permission card as facts (the page draws the command or the diff), plus the reasons."""
    out = {**step_facts(ui, tool, inp), "call": getattr(ctx, "tool_use_id", None) or ""}  # call: the step it is about
    if tool in SHELL_TOOLS:
        out["command"] = str(inp.get("command") or "")
    reason = perm_reason(getattr(ctx, "decision_reason", None))
    blocked = getattr(ctx, "blocked_path", None)
    out["why"] = [x for x in (T(f"Reason: {reason}", f"Alasan: {reason}") if reason else "",
                              T(f"Outside the allowed directories: {blocked}", f"Di luar folder yang diizinkan: {blocked}") if blocked else "") if x]
    return out
