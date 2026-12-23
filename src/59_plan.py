# ---------- Claude's plan: the checklist it keeps for work with several steps ----------
# Claude Code keeps it with TaskCreate / TaskUpdate (TodoWrite in older versions). On current models it only offers those
# tools when asked to (CLAUDE_CODE_ENABLE_TODO_TOOLS, see PLAN_ENV); without that there is no plan to show and /poke never
# has anything to do. The definitions are loaded when Claude wants them, so a turn without a plan costs nothing extra.
PLAN_ENV = {"CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"}
PLAN_TOOLS = {"TodoWrite", "TaskCreate", "TaskUpdate", "TaskGet", "TaskList"}
PLAN_STATUS = {"pending", "in_progress", "completed"}
PLAN_LINE = re.compile(r"^#(\S+) \[(\w+)\] (.+?)(?: \[blocked by .*\])?$", re.M)
# Having the tools isn't enough: current models hardly ever make a plan unless the user asks for one. This is added to
# the engine's own system prompt.
PLAN_PROMPT = """# Task list
This app shows your task list (TaskCreate, TaskUpdate) to the user while you work, so they can see what is done and what is \
still to come. Keep one without being asked when a request has three or more separate pieces of work, numbered or not: for \
example several features, or a fix plus tests plus documentation. Create all items, one per piece, before you change the \
first file. Then work through them one by one, not several in one command: set an item to in_progress when you start it and \
to completed as soon as it is done. Send these updates along with the tool calls of the work itself, so the list takes no \
extra time. Write the items in the user's language, a few words each.
Don't make a list for anything smaller: a question, an explanation, running something, or one fix or change, also when it \
touches several files or you test it afterwards.
The list doesn't replace your answer: after the last update, end with the complete summary you would give without a list, \
and don't mention the list in it."""


def plan_env() -> dict[str, str]:
    """Environment for the engine: the plan tools on, unless the user's own environment says otherwise."""
    return {k: os.environ.get(k) or v for k, v in PLAN_ENV.items()}


def plan_system_prompt(a: Any) -> dict[str, str]:
    """The engine's own system prompt, plus when to make a plan. Not for -p, where nobody watches the plan and it would
    only cost extra, and not when the plan tools are switched off."""
    prompt = {"type": "preset", "preset": "claude_code"}
    off = plan_env()["CLAUDE_CODE_ENABLE_TODO_TOOLS"].strip().lower() in ("0", "false", "no", "off")
    return prompt if off or getattr(a, "print", None) else {**prompt, "append": PLAN_PROMPT}


def plan_find(ui: Any, task_id: Any) -> dict[str, Any] | None:
    return next((t for t in ui.todos if t.get("id") == str(task_id)), None)


def plan_done(ui: Any) -> int:
    return sum(t.get("status") == "completed" for t in ui.todos)


def plan_use(ui: Any, name: str, tool_id: str, inp: dict[str, Any]) -> None:
    """A call of one of the plan tools, as Claude makes it. The number of a new task is only known from the result."""
    if name == "TodoWrite":
        ui.todos = [t for t in inp.get("todos") or [] if isinstance(t, dict)]
    elif name == "TaskCreate":
        if ui.todos and all(t.get("status") == "completed" for t in ui.todos):
            ui.todos = []  # the previous plan is finished: this is a new one
        ui.todos.append({"content": oneline(str(inp.get("subject") or "")), "activeForm": oneline(str(inp.get("activeForm") or "")),
                         "status": "pending", "id": "", "call": tool_id})
    elif name == "TaskUpdate":
        t = plan_find(ui, inp.get("taskId"))
        if t is None:
            return
        if inp.get("status") == "deleted":
            ui.todos.remove(t)
            return
        if inp.get("status") in PLAN_STATUS:
            t["status"] = inp["status"]
        if inp.get("subject"):
            t["content"] = oneline(str(inp["subject"]))
        if inp.get("activeForm"):
            t["activeForm"] = oneline(str(inp["activeForm"]))


def plan_result(ui: Any, name: str, tool_id: str, text: str, error: bool) -> None:
    if name == "TaskCreate":
        t = next((t for t in ui.todos if t.get("call") == tool_id), None)
        if t is None:
            return
        m = re.search(r"#(\w+)", text)
        if error or not m:
            ui.todos.remove(t)
        else:
            t["id"] = m.group(1)
    elif name == "TaskList" and not error:  # the engine's own list: fills in what we did not see (a resumed conversation)
        rows = [{"id": i, "status": s, "content": c} for i, s, c in PLAN_LINE.findall(text) if s in PLAN_STATUS]
        if rows and any(r["status"] != "completed" for r in rows):
            old = {t.get("id"): t for t in ui.todos}
            ui.todos = [{**old.get(r["id"], {}), **r} for r in rows if r["status"] != "completed" or r["id"] in old]


def plan_items(ui: Any) -> list[dict[str, str]]:
    """The plan for the GUI: [{text, active, status}]."""
    return [{"text": str(t.get("content") or ""), "active": str(t.get("activeForm") or ""),
             "status": t["status"] if t.get("status") in PLAN_STATUS else "pending"} for t in ui.todos if isinstance(t, dict)]


def plan_note(ui: Any, name: str, inp: dict[str, Any]) -> tuple[str, Any]:
    """One line about a plan tool for the terminal, e.g. "2/5 · ◐ Running the tests"."""
    if name == "TaskCreate":
        return "☐ " + clip(oneline(str(inp.get("subject") or "")), 120), None
    if name == "TaskUpdate":
        t, status = plan_find(ui, inp.get("taskId")), str(inp.get("status") or "")
        what = clip(str((t or {}).get("content") or inp.get("subject") or f"#{inp.get('taskId', '?')}"), 120)
        mark = {"completed": "☒ ", "in_progress": "◐ ", "deleted": "✗ "}.get(status, "")
        return (f"{plan_done(ui)}/{len(ui.todos)} · " if ui.todos else "") + mark + what, None
    return "", None
