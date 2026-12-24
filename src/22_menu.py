# ---------------------------------------------------------------- menu "/": urutan, kelompok, dan yang disembunyikan
MENU_ORDER: list[tuple[str, tuple[str, ...]]] = [  # every command of LOCAL_COMMANDS is in here once (unit test MN1)
    ("talk", ("/clear", "/resume", "/btw", "/goal", "/edit", "/rewind", "/fork", "/copy", "/export", "/search", "/rename",
              "/prompts", "/catchup", "/context", "/compact", "/recap")),
    ("git", ("/diff", "/commit", "/pr", "/issue", "/autoreview", "/run", "/worktree", "/code-review", "/security-review",
             "/verify", "/simplify")),
    ("side", ("/paralel", "/tasks", "/stop", "/queue", "/compare", "/loop", "/batch", "/deep-research")),
    ("model", ("/model", "/effort", "/mode", "/permissions", "/allow", "/add-dir", "/guard", "/jev", "/fast",
               "/advisor", "/fewer-permission-prompts")),
    ("cost", ("/cost", "/status", "/budget", "/limit", "/wrapped", "/usage", "/insights")),
    ("settings", ("/help", "/language", "/notify", "/poke", "/memory", "/mcp", "/speak", "/statusline", "/vim", "/init",
                  "/exit")),
]
MENU_COMMON = ("/clear", "/model", "/resume", "/diff", "/commit", "/compact", "/goal", "/help")  # until yours are known
MENU_HIDDEN = {"/agents", "/heapdump", "/workflow-launch-exec"}  # removed, for its developers, started by a server only
MENU_HALF_LIFE = 14 * 86400  # what you used two weeks ago counts half
_SESSION_ID = re.compile(r"[0-9a-fA-F-]{32,}")


@localized
def _texts_menu() -> None:
    global MENU_TITLES
    MENU_TITLES = {
        "often": T("Often used", "Sering dipakai"),
        "talk": T("Conversation", "Percakapan"),
        "git": T("Changes and Git", "Perubahan dan Git"),
        "side": T("Side by side", "Kerja bersamaan"),
        "model": T("Model and permissions", "Model dan izin"),
        "cost": T("Cost and status", "Biaya dan status"),
        "settings": T("Settings", "Pengaturan"),
        "project": T("Project commands and skills", "Perintah proyek dan skill"),
        "engine": T("More from Claude Code", "Lainnya dari Claude Code"),
    }


class CommandTable(dict):  # type: ignore[type-arg]
    """{"/name": description}; also knows which commands come with the Claude Code engine and which stay out of menus."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.builtin: set[str] = set()
        self.hidden: set[str] = set()

    def from_engine(self, name: str, info: dict[str, Any]) -> None:
        """One entry of the engine's command list. The short menu text wins: some skills describe themselves to Claude in
        a whole paragraph."""
        desc = oneline(str(info.get("description") or ""))
        if info.get("builtin"):
            self.builtin.add(name)
        if desc.lower().startswith("(removed)"):
            self.hidden.add(name)
        if not self.get(name):
            self[name] = oneline(str(info.get("menuDescription") or "")) or desc


def command_used(name: str, arg: str = "") -> None:
    """Remember that a command was used, for the order of the menu. A click on a conversation in the GUI is a
    "/resume <id>" too, that one doesn't count."""
    if _SESSION_ID.fullmatch(arg.strip()):
        return
    now, used = time.time(), command_scores()
    used[name] = used.get(name, 0.0) + 1.0
    best = sorted(used.items(), key=lambda kv: -kv[1])[:40]
    with contextlib.suppress(OSError):
        save_pref("commands_used", {k: [round(v, 3), int(now)] for k, v in best})


def command_scores() -> dict[str, float]:
    raw, now = load_prefs().get("commands_used"), time.time()
    out: dict[str, float] = {}
    for name, v in (raw.items() if isinstance(raw, dict) else ()):
        with contextlib.suppress(TypeError, ValueError, IndexError, KeyError, OverflowError):
            out[str(name)] = float(v[0]) * 0.5 ** (max(0.0, now - float(v[1])) / MENU_HALF_LIFE)
    return out


def split_usage(desc: str) -> tuple[str, str]:
    """"spending limits ( /budget day 5 )" -> ("spending limits", "/budget day 5")."""
    m = re.search(r"\s*\((?=[ /])\s*([^()]*?)\s*\)$", desc)
    return (desc[:m.start()], m.group(1)) if m else (desc, "")


def clip_words(text: str, width: int) -> str:
    """clip() that ends at a word."""
    if len(text) <= width:
        return text
    cut = text[: width - 1]
    head = cut.rsplit(" ", 1)[0].rstrip(" ,;:.·(-") if " " in cut else cut
    return (head if len(head) > width // 2 else cut) + "…"


def menu_groups(commands: dict[str, str]) -> list[tuple[str, list[str]]]:
    """[(title, [command, ...])]: every command that belongs in a menu, once, in a fixed order."""
    hidden = MENU_HIDDEN | getattr(commands, "hidden", set())
    left = {c for c in commands if c not in hidden}
    out = []
    for key, names in MENU_ORDER:
        here = [c for c in names if c in left]
        left -= set(here)
        out.append((MENU_TITLES[key], here))
    builtin = getattr(commands, "builtin", set())
    out.append((MENU_TITLES["project"], sorted(c for c in left if c not in builtin)))
    out.append((MENU_TITLES["engine"], sorted(c for c in left if c in builtin)))
    return [(title, names) for title, names in out if names]


def menu_items(commands: dict[str, str], word: str) -> list[dict[str, str]]:
    """What the "/" menu shows for the typed word: [{name, meta, group, alias}]. Only "/": what you use often, then
    everything by group. More letters: names that start with them, then names (or other names) that contain them."""
    groups = menu_groups(commands)
    order = [c for _, names in groups for c in names]
    scores = command_scores()

    def item(c: str, group: str = "", alias: str = "", usage: bool = False) -> dict[str, str]:
        text, how = split_usage(commands.get(c) or "")
        return {"name": c, "meta": f"{text} · {how}" if usage and how and not text.endswith(how) else text, "group": group, "alias": alias}

    if word == "/":
        used = sorted((c for c in order if scores.get(c, 0) >= 0.3), key=lambda c: -scores[c])[:8]
        often = used + [c for c in MENU_COMMON if c in order and c not in used][: 8 - len(used)]
        return ([item(c, MENU_TITLES["often"]) for c in often]
                + [item(c, title) for title, names in groups for c in names if c not in often])
    typed = word.lower()
    rank = {c: (c != typed, -scores.get(c, 0), i) for i, c in enumerate(order)}
    starts = sorted((c for c in order if c.lower().startswith(typed)), key=lambda c: rank[c])
    aliases = {target: a for a, target in COMMAND_ALIASES.items() if a.startswith(typed) and target in rank}
    if typed in COMMAND_ALIASES:
        aliases[COMMAND_ALIASES[typed]] = typed
    inside = [c for c in order if len(typed) > 2 and typed[1:] in c.lower()]
    names = list(dict.fromkeys(starts + sorted(aliases, key=lambda c: (aliases[c] != typed, rank[c])) + inside))
    return [item(c, alias=aliases.get(c, ""), usage=len(names) == 1 or c == typed) for c in names]
