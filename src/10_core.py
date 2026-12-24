
try:
    from rich.console import Console, Group
    from rich.live import Live
    from rich.markdown import CodeBlock, Markdown
    from rich.markup import escape as rich_escape
    from rich.padding import Padding
    from rich.panel import Panel
    from rich.spinner import Spinner
    from rich.table import Table
    from rich.text import Text
except ImportError:
    sys.exit(T(f"Library 'rich' is not installed. Run: {PY_CMD} claude-code-mini.py --setup",
               f"Library 'rich' belum terpasang. Jalankan: {PY_CMD} claude-code-mini.py --setup"))

# Spinner "detak jantung" saat Claude bekerja: dua denyut (lub-dub) lalu jeda (♥ dan ♡ selebar satu kolom).
# Didaftarkan ke tabel spinner rich (modul internal): kalau tidak ada, pakai spinner bawaan.
SPINNER_NAME = "dots"
with contextlib.suppress(Exception):
    from rich._spinners import SPINNERS as _RICH_SPINNERS
    # garis grafik detak jantung (EKG) yang berjalan: datar, naik-turun tajam, datar lagi
    _ECG = "────╱╲╱──"
    _RICH_SPINNERS.setdefault("ecg", {"interval": 110, "frames": [(_ECG * 2)[i:i + 5] for i in range(len(_ECG))]})
    SPINNER_NAME = "ecg"

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.application import in_terminal, run_in_terminal
    from prompt_toolkit.application.current import get_app, set_app
    from prompt_toolkit.completion import Completer, Completion
    from prompt_toolkit.enums import EditingMode
    from prompt_toolkit.filters import Condition
    from prompt_toolkit.formatted_text import ANSI
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.key_binding.vi_state import InputMode as ViInputMode
    from prompt_toolkit.keys import Keys
    from prompt_toolkit.styles import Style
except ImportError:
    sys.exit(T(f"Library 'prompt_toolkit' is not installed. Run: {PY_CMD} claude-code-mini.py --setup",
               f"Library 'prompt_toolkit' belum terpasang. Jalankan: {PY_CMD} claude-code-mini.py --setup"))

try:
    from claude_agent_sdk import (
        AssistantMessage,
        ClaudeAgentOptions,
        ClaudeSDKClient,
        ClaudeSDKError,
        CLINotFoundError,
        PermissionResultAllow,
        PermissionResultDeny,
        PermissionUpdate,
        ResultMessage,
        SystemMessage,
        TextBlock,
        ThinkingBlock,
        ToolPermissionContext,
        ToolResultBlock,
        ToolUseBlock,
        UserMessage,
    )
except ImportError:
    sys.exit(T(f"Library 'claude-agent-sdk' is not installed / too old. Run: {PY_CMD} claude-code-mini.py --setup",
               f"Library 'claude-agent-sdk' belum terpasang / terlalu lama. Jalankan: {PY_CMD} claude-code-mini.py --setup"))

# Fitur dari SDK versi baru. Kalau SDK-nya lama, fitur ini dimatikan tanpa bikin crash.
try:
    from claude_agent_sdk import get_session_messages, list_sessions
except ImportError:
    get_session_messages = list_sessions = None  # type: ignore[assignment]
try:
    from claude_agent_sdk import get_session_info
except ImportError:
    get_session_info = None  # type: ignore[assignment]
try:
    from claude_agent_sdk import delete_session, rename_session
except ImportError:
    delete_session = rename_session = None  # type: ignore[assignment]
try:  # potongan jawaban yang sedang ditulis (include_partial_messages), untuk streaming di GUI
    from claude_agent_sdk.types import StreamEvent
except ImportError:
    StreamEvent = ()  # type: ignore[assignment,misc]
try:
    from claude_agent_sdk import ConversationResetMessage, RateLimitEvent
except ImportError:  # isinstance(x, ()) selalu False
    ConversationResetMessage = RateLimitEvent = ()  # type: ignore[assignment,misc]
try:  # event tugas background (agent / command / monitor)
    from claude_agent_sdk import (
        TaskNotificationMessage,
        TaskProgressMessage,
        TaskStartedMessage,
        TaskUpdatedMessage,
    )
except ImportError:
    TaskNotificationMessage = TaskProgressMessage = TaskStartedMessage = TaskUpdatedMessage = ()  # type: ignore[assignment,misc]
TASK_EVENTS = tuple(c for c in (TaskStartedMessage, TaskProgressMessage, TaskUpdatedMessage, TaskNotificationMessage)
                    if isinstance(c, type))


def isolate_cli_from_ctrl_c() -> None:
    """Ctrl+C di terminal dikirim ke SELURUH process group - termasuk mesin Claude Code (proses anak),
    yang lalu mematikan semua tugas background-nya dan keluar. Jalankan mesin itu di session sendiri,
    jadi Ctrl+C cuma diterima script ini, yang meneruskannya sebagai 'interrupt' biasa.
    Windows: Ctrl+C dikirim ke semua proses di console yang sama; proses di process group baru tidak menerimanya."""
    try:
        import anyio
    except ImportError:
        return
    orig = getattr(anyio, "open_process", None)
    if orig is None or getattr(orig, "_ccmini", False):
        return

    async def open_process(*args: Any, **kwargs: Any) -> Any:
        if WINDOWS:
            kwargs["creationflags"] = (kwargs.get("creationflags") or 0) | subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs.setdefault("start_new_session", True)
        return await orig(*args, **kwargs)

    open_process._ccmini = True  # type: ignore[attr-defined]
    anyio.open_process = open_process


isolate_cli_from_ctrl_c()


setup_windows_console()
console = Console(highlight=False)

# Log internal SDK disembunyikan; error-nya ditampilkan sendiri dengan pesan yang lebih jelas.
logging.getLogger("claude_agent_sdk").setLevel(logging.CRITICAL)
# Sengaja: yang ada di AUTO_TOOLS memang tidak perlu lewat can_use_tool.
warnings.filterwarnings("ignore", message="can_use_tool will not be invoked")

# Pesan stderr CLI yang cuma bikin berisik (bukan error).
STDERR_NOISE = ("claude.ai connectors are disabled",)


def on_cli_stderr(line: str) -> None:
    line = line.rstrip()
    if line and not any(n in line for n in STDERR_NOISE):
        LOG.warning("stderr mesin: %s", clip(line, 500))
        console.print(Text(line, style="dim"))

DEFAULT_MODEL = "claude-opus-5-6"
DEFAULT_MODE = "acceptEdits"
MODEL_ALIASES = {
    "opus": "claude-opus-5-6",
    "sonnet": "claude-sonnet-5-6",
    "haiku": "claude-haiku-5-5",
    "fable": "claude-fable-5-2",
    # versi sebelumnya tetap bisa dipilih (Opus 5.6 butuh retensi data 30 hari; organisasi tanpa retensi memakai 5.5)
    "opus-5.5": "claude-opus-5-5",
    "sonnet-5.5": "claude-sonnet-5-5",
}
# Tabel di atas hanya cadangan: begitu tersambung, alias dan keterangan model diambil dari mesin Claude Code sendiri
# (load_models), jadi alias selalu menunjuk model terbaru yang dikenal mesin itu atau tabel ini.
MODEL_INFO: dict[str, dict[str, Any]] = {}  # id model -> {"alias", "desc", "efforts"}


# Harga cadangan per Mtok (input/output), dipakai kalau keterangan dari mesin tidak memuat harga.
MODEL_PRICES = {
    "claude-fable-5-2": "$8/$40 per Mtok",
    "claude-fable-5-1": "$10/$50 per Mtok",
    "claude-opus-5-6": "$4/$20 per Mtok",
    "claude-opus-5-5": "$4/$20 per Mtok",
    "claude-opus-5": "$5/$25 per Mtok",
    "claude-sonnet-5-6": "$2/$10 per Mtok",
    "claude-sonnet-5-5": "$2/$10 per Mtok",
    "claude-sonnet-5": "$2/$10 per Mtok",
    "claude-haiku-5-5": "$0.10/$0.50 per Mtok",
    "claude-haiku-4-5": "$1/$5 per Mtok",
}
MODEL_FAMILIES = ("opus", "sonnet", "haiku", "fable")
# Harga membaca cache, sebagai bagian dari harga input: 10%, kecuali model yang lebih baru (keluarga -> sejak versi, bagian).
CACHE_READ_SHARE = 0.10
CACHE_READ_SHARES = {"opus": ((5, 5), 0.05), "sonnet": ((5, 5), 0.05), "fable": ((5, 1), 0.025)}


def model_base(model: str) -> str:
    """Id model tanpa akhiran varian: 'claude-fable-5-2[1m]' -> 'claude-fable-5-2'."""
    return str(model or "").split("[")[0].strip().lower()


def model_version(model: str) -> tuple[str, tuple[int, int]] | None:
    """'claude-opus-5-6' -> ('opus', (5, 6)); None untuk id yang bentuknya lain."""
    m = re.fullmatch(r"claude-([a-z]+)-(\d{1,2})(?:-(\d{1,2}))?(?:-\d{8})?", model_base(model))
    return (m[1], (int(m[2]), int(m[3] or 0))) if m else None


def newer_model(a: str, b: str) -> bool:
    """True kalau model `a` versi yang lebih baru daripada `b` di keluarga yang sama."""
    va, vb = model_version(a), model_version(b)
    return bool(va and vb and va[0] == vb[0] and va[1] > vb[1])


def resolve_model(text: str) -> tuple[str, str | None]:
    """Model yang diketik user -> (id, alias). Alias ('opus', 'opus-5.5'), nama dengan versi ('Opus 5.5',
    'sonnet-5-6'), atau id lengkap (dipakai apa adanya)."""
    raw = " ".join(str(text or "").split())
    low = raw.lower()
    if low in MODEL_ALIASES:
        return MODEL_ALIASES[low], low
    m = re.fullmatch(rf"(?:claude[- ])?({'|'.join(MODEL_FAMILIES)})[- ]?(\d{{1,2}})(?:[.-](\d{{1,2}}))?", low)
    if not m:
        return raw, None
    rid = f"claude-{m[1]}-{m[2]}" + (f"-{m[3]}" if m[3] else "")
    return rid, next((a for a, v in MODEL_ALIASES.items() if v == rid and a not in MODEL_FAMILIES), None)


def cache_read_share(model: str) -> float:
    """Harga token yang dibaca dari prompt cache dibanding harga input model itu (0.05 = 5%)."""
    v = model_version(model)
    since, share = CACHE_READ_SHARES.get(v[0], ((99, 0), CACHE_READ_SHARE)) if v else ((99, 0), CACHE_READ_SHARE)
    return share if v and v[1] >= since else CACHE_READ_SHARE


def _model_desc(model: str) -> list[str]:
    info = MODEL_INFO.get(model) or MODEL_INFO.get(model_base(model)) or {}
    return [x.strip() for x in str(info.get("desc") or "").split("·") if x.strip()]


def _desc_price(parts: list[str]) -> str:
    return parts[-1].split(" (")[0] if len(parts) > 1 and "$" in parts[-1] else ""  # tanpa catatan dalam kurung


def model_name(model: str) -> str:
    """Nama model untuk manusia: dari keterangan mesin, atau dari id-nya ('claude-opus-5-6' -> 'Opus 5.6')."""
    parts = _model_desc(model)
    if parts:
        return parts[0]
    v = model_version(model)
    return f"{v[0].capitalize()} {v[1][0]}" + (f".{v[1][1]}" if v[1][1] else "") if v else ""


def model_price(model: str) -> str:
    """Harga model: dari keterangan mesin, dari entri lain untuk model yang sama, atau dari tabel cadangan."""
    price = _desc_price(_model_desc(model))
    if price:
        return price
    name, base = model_name(model), model_base(model)
    for other in list(MODEL_INFO):
        parts = _model_desc(other)
        if parts and _desc_price(parts) and (model_base(other) == base or (name and parts[0] == name)):
            return _desc_price(parts)
    return next((p for k, p in MODEL_PRICES.items() if base == k or base.startswith(k + "-20")), "")


def model_label(model: str) -> str:
    """Keterangan singkat sebuah model untuk daftar pilihan: 'Sonnet 5.6 · $2/$10 per Mtok'."""
    name = model_name(model)
    if not name:
        return ""
    price = model_price(model)
    return name + (f" · {price}" if price else "")


def model_choices() -> list[tuple[str, str]]:
    """(alias, id) untuk daftar pilihan, satu baris per model: alias yang menunjuk model yang sama digabung
    (mis. 'fable' dan 'claude-fable-5-2[1m]'), alias pendek seperti 'fable' yang ditampilkan."""
    best: dict[str, tuple[str, str]] = {}
    for alias, rid in MODEL_ALIASES.items():
        key = model_base(rid)
        cur = best.get(key)
        if cur is None:
            best[key] = (alias, rid)
        else:
            best[key] = (alias if alias.isalpha() and not cur[0].isalpha() else cur[0],
                         rid if "[" in cur[1] and "[" not in rid else cur[1])
    # versi sebelumnya di bawah model terbaru, urutan lainnya tetap
    return sorted(best.values(), key=lambda c: older_model(c[1]))


def older_model(model: str) -> bool:
    """True kalau daftar pilihan memuat versi yang lebih baru dari keluarga yang sama."""
    return any(newer_model(v, model) for v in MODEL_ALIASES.values())


# Batas ukuran satu pesan dari mesin Claude ke script. Bawaan SDK cuma 1 MB, jadi output
# tool yang besar (file panjang, log, gambar) bikin error "exceeded maximum buffer size".
DEFAULT_BUFFER_MB = 64
MAX_RECOVERY = 3  # berapa kali boleh auto-recovery berturut-turut sebelum menyerah
MODES = ["default", "acceptEdits", "plan", "auto", "bypassPermissions", "dontAsk"]
MODE_CYCLE = ["default", "acceptEdits", "plan"]  # urutan Shift+Tab, sama seperti Claude Code
EFFORTS = ["low", "medium", "high", "xhigh", "max"]


@localized
def _texts_modes() -> None:
    global MODE_LABEL, EFFORT_LABEL
    MODE_LABEL = {
        "default": T("? ask before edits & commands", "? tanya dulu sebelum edit & command"),
        "acceptEdits": T("⏵⏵ auto-accept edits", "⏵⏵ auto-terima edit"),
        "plan": "⏸ plan mode",
        "auto": "⏵ auto mode",
        "bypassPermissions": T("⚠ YOLO: no permission checks", "⚠ YOLO: tanpa izin"),
        "dontAsk": "dontAsk",
    }
    EFFORT_LABEL = {"": T("model default", "bawaan model"), "low": T("low · fast", "low · cepat"), "medium": "medium",
                    "high": "high", "xhigh": "xhigh", "max": T("max · most thorough", "max · paling teliti")}


EFFORT_DEFAULT_WORDS = ("auto", "bawaan", "default", "reset")

# What runs without asking: notes, web search, and reading inside the project folder ("./**" = the working folder).
# Reading anywhere else (~/.ssh, the saved API key, another project) and opening a web page asks first, as in Claude Code
# itself: text in a file or on a web page could otherwise get Claude to read a secret and send it out in a URL.
# Glob and Grep have to stay in this list in some form: the engine leaves them out of the session otherwise.
# File edits are allowed by the "acceptEdits" mode; everything else (Bash, ...) asks.
READ_RULES = ["Read(./**)", "Glob(./**)", "Grep(./**)"]
PLAN_RULES = ["TodoWrite", "TaskCreate", "TaskUpdate", "TaskGet", "TaskList"]  # Claude's own checklist (59_plan.py)
AUTO_TOOLS = [*PLAN_RULES, "WebSearch", *READ_RULES]


def auto_tools_text() -> str:
    """AUTO_TOOLS for people (/allow)."""
    return T("reading and searching files in the project folder, web search, Claude's plan",
             "membaca dan mencari file di folder proyek, pencarian web, rencana Claude")


BELL_AFTER = 30.0  # detik: bunyi bel terminal kalau Claude selesai / bertanya setelah bekerja selama ini
# Tool yang tidak boleh dipakai Claude di sini (kosong: AskUserQuestion dijawab lewat panel pertanyaan).
BLOCKED_TOOLS: list[str] = []
# AskUserQuestion tanpa ada yang bisa menjawab (mode -p tanpa terminal): Claude diminta memutuskan sendiri.
@localized
def _texts_answers() -> None:
    global SKIP_ANSWER_MSG, NO_ANSWER_MSG
    SKIP_ANSWER_MSG = T("The user chose not to answer and left the decision to you. Pick the most sensible option, "
                        "state your choice and a brief reason, then continue.",
                        "User memilih tidak menjawab dan menyerahkan keputusannya kepadamu. Pilih opsi yang paling masuk "
                        "akal, sebutkan pilihanmu dan alasannya singkat, lalu lanjutkan.")
    NO_ANSWER_MSG = T("No user is available to answer this question right now (running without a terminal). Pick the "
                      "most sensible option yourself, state your assumptions in your answer, then continue.",
                      "Tidak ada user yang bisa menjawab pertanyaan ini sekarang (berjalan tanpa terminal). Pilih sendiri "
                      "opsi yang paling masuk akal, sebutkan asumsimu di jawaban, lalu lanjutkan.")


# Riwayat prompt (format prompt_toolkit). Riwayat lama dari versi readline dipindahkan sekali.
HISTORY_FILE = Path.home() / ".claude-code-mini_history"
# Riwayat dari versi lama script ini (dulu bernama "ngoding") ikut dipindahkan sekali.
LEGACY_HISTORY_FILE = Path.home() / ".ngoding_history_v2"  # sudah format prompt_toolkit -> cukup disalin
OLD_HISTORY_FILES = (Path.home() / ".ngoding_history", Path.home() / ".ngoding_history_libedit")  # format readline
MAX_MENTION_BYTES = 200_000  # batas isi satu file yang dilampirkan lewat @mention
MAX_SHELL_CONTEXT = 30_000  # batas output "!command" yang dikirim ke Claude
BIG_PASTE_BYTES = 32 * 1024  # tempelan teks sebesar ini jadi lampiran .txt (sama dengan GUI)


@localized
def _texts_spinner() -> None:
    global SPINNER_VERBS, TOOL_LABEL
    SPINNER_VERBS = (["Thinking", "Tinkering", "Brewing", "Pondering", "Coding", "Musing", "Exploring", "Composing"]
                     if LANG != "id" else
                     ["Berpikir", "Mengulik", "Meracik", "Menimbang", "Ngoding", "Merenung", "Menelusuri", "Menyusun"])
    plan = T("Plan", "Rencana")
    TOOL_LABEL = {"TodoWrite": plan, "TaskCreate": plan, "TaskUpdate": plan, "TaskList": plan, "TaskGet": plan,
                  "Edit": "Update", "MultiEdit": "Update",
                  "AskUserQuestion": T("Question", "Pertanyaan")}


RETRY_NOTE_FROM = 3  # attempt to reach the API again from which a line is printed (about 4 seconds; earlier = a blip)
RETRY_CALL = 10.0  # seconds a new attempt may take before the status line stops calling it an attempt
MAX_TASK_LINES = 4  # baris tugas background yang tampil live di bawah prompt / spinner
TERMINAL_STATUSES = {"completed", "failed", "stopped", "killed"}
PROMPT_TEXT = "\x1b[1;36m› \x1b[0m"
PT_STYLE = Style.from_dict({"bottom-toolbar": "noreverse"})


@localized
def _texts_commands() -> None:
    global LOCAL_COMMANDS, SHORTCUTS_TEXT
    LOCAL_COMMANDS = {
        "/help": T("show this help",
                   "tampilkan bantuan ini"),
        "/status": T("session info: model, mode, folder, session id",
                     "info sesi: model, mode, folder, session id"),
        "/cost": T("total cost of this session",
                   "total biaya sesi ini"),
        "/budget": T("daily and monthly spending limits ( /budget day 5 · /budget month 50 · /budget day off )",
                     "batas biaya harian dan bulanan ( /budget day 5 · /budget month 50 · /budget day off )"),
        "/notify": T("notifications through ntfy, Telegram, e-mail or a webhook ( /notify ntfy:topic · email:you@x.com · test · off )",
                     "notifikasi lewat ntfy, Telegram, e-mail, atau webhook ( /notify ntfy:topik · email:kamu@x.com · test · off )"),
        "/btw": T("ask a side question without interrupting Claude; it can read files but changes nothing ( /btw what does X do? )",
                  "tanya hal sampingan tanpa mengganggu Claude; boleh membaca file, tidak mengubah apa pun ( /btw X itu untuk apa? )"),
        "/catchup": T("what happened in your other conversations and background tasks since you last looked",
                      "apa yang terjadi di percakapan lain dan tugas background sejak terakhir kamu melihat"),
        "/guard": T("always ask before dangerous commands such as rm -rf ~ or git push --force, in every mode ( /guard on · off )",
                    "selalu tanya sebelum command berbahaya seperti rm -rf ~ atau git push --force, di semua mode ( /guard on · off )"),
        "/jev": T("let Jev, a small decision model, look at commands the guard doesn't know; sends them to TypeSafe ( /jev on · off )",
                  "minta Jev, model kecil untuk keputusan, melihat command yang tidak dikenal penjaga; command dikirim ke TypeSafe ( /jev on · off )"),
        "/poke": T("nudge Claude when it stops with todos unfinished ( /poke on · off )",
                   "dorong Claude kalau berhenti dengan todo belum selesai ( /poke on · off )"),
        "/fork": T("branch the conversation: carry on in a copy, the original stays as it is in the history",
                   "cabangkan percakapan: lanjut di salinannya, yang asli tetap utuh di riwayat"),
        "/autoreview": T("a second model reviews each turn's changes in the background ( /autoreview on · off · now )",
                         "model kedua meninjau perubahan tiap giliran di latar ( /autoreview on · off · now )"),
        "/wrapped": T("your usage summary: busiest day, streak, favourite model ( /wrapped week · month · year · all · save )",
                      "rekap pemakaianmu: hari tersibuk, hari beruntun, model favorit ( /wrapped minggu · bulan · tahun · semua · simpan )"),
        "/speak": T("GUI: read every answer aloud ( /speak on · off )",
                    "GUI: bacakan setiap jawaban ( /speak on · off )"),
        "/context": T("context window usage",
                      "pemakaian context window"),
        "/copy": T("copy Claude's last answer ( /copy 2 = code block number 2 )",
                   "salin jawaban terakhir Claude ( /copy 2 = blok kode nomor 2 )"),
        "/export": T("save this conversation to a Markdown file, or a standalone web page ( /export name.md · /export name.html )",
                     "simpan percakapan ini ke file Markdown, atau satu halaman web mandiri ( /export nama.md · /export nama.html )"),
        "/search": T("find earlier conversations by what was said in them ( /search login bug · /search --all … = every folder )",
                     "cari percakapan lama dari isinya ( /search bug login · /search --all … = semua folder )"),
        "/prompts": T("ready-made prompts from the project file and your own ( /prompts 2 · /prompts save <name>: <text> )",
                      "prompt siap pakai dari file proyek dan simpananmu ( /prompts 2 · /prompts save <nama>: <teks> )"),
        "/mcp": T("MCP servers and their status ( /mcp add <name> <url or command> · remove · on · off · reconnect )",
                  "server MCP dan statusnya ( /mcp add <nama> <url atau perintah> · remove · on · off · reconnect )"),
        "/memory": T("memory files (CLAUDE.md) Claude reads ( /memory edit = open in editor · /memory add <note> )",
                     "file memori (CLAUDE.md) yang dibaca Claude ( /memory edit = buka di editor · /memory add <catatan> )"),
        "/model": T("switch model: opus, sonnet, haiku, fable, an older version ( /model opus 5.5 ), or a full id",
                    "ganti model: opus, sonnet, haiku, fable, versi lama ( /model opus 5.5 ), atau id lengkap"),
        "/effort": T("how hard Claude thinks: low, medium, high, xhigh, max ( /effort auto = model default )",
                     "seberapa keras Claude berpikir: low, medium, high, xhigh, max ( /effort auto = bawaan model )"),
        "/mode": T("switch permission mode (or press Shift+Tab)",
                   "ganti mode izin (atau tekan Shift+Tab)"),
        "/allow": T("show allowed tools ( /allow reset = clear session permissions )",
                    "lihat tool yang diizinkan ( /allow reset = hapus izin sesi )"),
        "/permissions": T("saved permission rules, numbered ( /permissions remove 2 = revoke rule 2 )",
                          "aturan izin tersimpan, bernomor ( /permissions hapus 2 = cabut aturan nomor 2 )"),
        "/add-dir": T("let Claude work in another folder too, until the session ends ( /add-dir ../lib )",
                      "izinkan Claude bekerja di folder lain juga, sampai sesi ditutup ( /add-dir ../lib )"),
        "/rename": T("rename this conversation ( /rename Fix login )",
                     "ganti nama percakapan ini ( /rename Perbaikan login )"),
        "/paralel": T("run another task in the background at the same time ( /paralel <task> · --worktree · /paralel = list · /paralel 2 = result )",
                      "jalankan tugas lain bersamaan di latar ( /paralel <tugas> · --worktree · /paralel = daftar · /paralel 2 = hasil )"),
        "/tasks": T("monitor background agents/commands ( /tasks 2 = details & log, /tasks log = log on/off )",
                    "pantau agent/command background ( /tasks 2 = detail & log, /tasks log = on/off log )"),
        "/stop": T("stop background tasks ( /stop 2, /stop all )",
                   "hentikan tugas background ( /stop 2, /stop all )"),
        "/goal": T("keep working until a condition is met (/goal = status, clear = cancel)",
                   "kerja terus sampai kondisi terpenuhi (/goal = status, clear = batal)"),
        "/resume": T("resume an earlier conversation in this folder ( /resume ID = jump straight to it )",
                     "lanjutkan percakapan lama di folder ini ( /resume ID = langsung ke percakapan itu )"),
        "/rewind": T("restore files to how they were before a given prompt",
                     "kembalikan file ke kondisi sebelum prompt tertentu"),
        "/edit": T("edit an earlier message: the conversation (and files) go back to before it, then change it and send again",
                   "edit pesan lama: percakapan (dan file) kembali ke sebelum pesan itu, lalu ubah dan kirim lagi"),
        "/diff": T("show changes: /diff (uncommitted) · /diff turn (last turn) · /diff branch · /diff stat",
                   "lihat perubahan: /diff (belum masuk commit) · /diff turn (giliran terakhir) · /diff branch · /diff stat"),
        "/commit": T("commit all changes; without a message Claude writes it ( /commit <message> )",
                     "commit semua perubahan; tanpa pesan = Claude yang menulis pesannya ( /commit <pesan> )"),
        "/pr": T("push the branch + open a pull request on GitHub (gh) or GitLab (glab) · /pr watch = watch CI · /pr review 12 = Claude reviews a PR",
                 "push branch + buat pull request di GitHub (gh) atau GitLab (glab) · /pr watch = pantau CI · /pr review 12 = Claude meninjau PR"),
        "/issue": T("work on an issue: /issue = open issues, /issue 12 = new branch + the issue as the task (/pr then closes it)",
                    "kerjakan issue: /issue = issue terbuka, /issue 12 = branch baru + isi issue jadi tugas (/pr lalu menutupnya)"),
        "/queue": T("tasks run one after another in the background ( /queue add <task> · load <file> · run · stop · clear )",
                    "tugas dijalankan satu per satu di latar ( /queue add <tugas> · load <file> · run · stop · clear )"),
        "/compare": T("one task, two models, each in its own worktree ( /compare sonnet opus <task> · diff <n> · pick <n> )",
                      "satu tugas, dua model, masing-masing di worktree sendiri ( /compare sonnet opus <tugas> · diff <n> · pick <n> )"),
        "/run": T("project actions from .claude-code-mini.json / t3.json ( /run = list, /run test = run it )",
                  "aksi proyek dari .claude-code-mini.json / t3.json ( /run = daftar, /run test = jalankan )"),
        "/limit": T("when an API limit is hit: continue automatically at reset or manually ( /limit auto · manual · ask · cancel · now )",
                    "kalau kena limit API: lanjut otomatis saat reset atau manual ( /limit otomatis · manual · tanya · batal · sekarang )"),
        "/worktree": T("list worktrees · /worktree remove <name> · /worktree prune (new: claude-code-mini --worktree name)",
                       "daftar worktree · /worktree remove <nama> · /worktree prune (baru: claude-code-mini --worktree nama)"),
        "/statusline": T("your own status line below the prompt: a command's output ( /statusline <command> · off )",
                         "baris status buatanmu di bawah prompt: output sebuah command ( /statusline <command> · off )"),
        "/vim": T("vim mode in the input box: on / off (saved)",
                  "mode vim di kolom ketik: on / off (tersimpan)"),
        "/clear": T("start a new conversation (old context is dropped)",
                    "mulai percakapan baru (konteks lama dibuang)"),
        "/language": T("display language: English or Indonesian ( /language en · /language id )",
                       "tampilan dalam bahasa Inggris atau Indonesia ( /language en · /language id )"),
        "/exit": T("exit",
                   "keluar"),
    }
    SHORTCUTS_TEXT = T("""\
[bold]Shortcuts:[/]
  [cyan]![/][dim]command[/]        run a shell command directly (output goes into Claude's context)
  [cyan]@[/][dim]path[/]           attach a file/folder to the message (Tab to complete)
  [cyan]Ctrl+V[/]          paste an image/screenshot from the clipboard as an attachment (Windows Terminal: [cyan]Alt+V[/]);
                  image files dragged into the terminal become attachments automatically too
  [cyan]#[/][dim] note[/]          save a note to CLAUDE.md (project memory)
  [cyan]Tab[/]             complete /commands and @paths
  [cyan]Shift+Tab[/]       switch permission mode: default → acceptEdits → plan
  [cyan]Esc[/] / [cyan]Ctrl+C[/]    stop Claude while it's working (also while it responds to background tasks)
  [cyan]Ctrl+C 2x[/] / [cyan]Ctrl+D[/]  exit
  end a line with [cyan]\\\\[/] or [cyan]Alt+Enter[/]  multi-line message (a multi-line paste becomes one message automatically)
[bold]Copy:[/] [cyan]/copy[/] Claude's last answer · [cyan]/copy 2[/] code block number 2 (the number is shown below each
  code block: 📋 /copy 2) · goes to the clipboard; over SSH it's sent through the terminal (OSC 52) and the text is shown too
[bold]While Claude works:[/] the input box stays usable.
  [cyan]Enter[/]  sends the message right away; Claude reads it as soon as the current step (tool) finishes
  /commands, !command, # notes  queue until the turn ends ([cyan]↑[/] in an empty box = take it back)
  /tasks /help /status /cost /stop /mode /copy  run immediately
[bold]Background tasks:[/] progress of background agents/commands shows live below the prompt.
  [cyan]/tasks[/] list & progress · [cyan]/tasks 2[/] details, log & output · [cyan]/stop 2[/] stop
[bold]Goal:[/] [cyan]/goal[/] [dim]condition[/]   Claude keeps working until a checker judges the condition met · [cyan]/goal[/] status · [cyan]/goal clear[/] cancel
  write a condition that Claude's output can prove (e.g. "`pytest` exits 0 and `git status` is clean") and cap it,
  e.g. "or stop after 20 turns" · Esc = pause (the goal stays active, send a message to continue) · each check = 1
  small API call · commands not allowed yet are still asked: answer 2 (don't ask again) or use --yolo
[bold]Git:[/] every turn that changes files is summarized (📝 N files changed) · [cyan]/diff turn[/] details · [cyan]/diff[/] uncommitted ·
  [cyan]/diff branch[/] · [cyan]/commit[/] (Claude writes the message) · [cyan]/pr[/] push + pull request · toolbar: ⎇ branch ±files ↑ahead
  session in a separate worktree: [cyan]claude-code-mini --worktree name[/] · [cyan]/run[/] project actions (.claude-code-mini.json / t3.json)
[bold]Long pastes:[/] pasted text ≥ 32 KB automatically becomes a .txt attachment (\\[File #N])
""", """\
[bold]Shortcut:[/]
  [cyan]![/][dim]command[/]        jalankan command shell langsung (output masuk konteks Claude)
  [cyan]@[/][dim]path[/]           lampirkan file/folder ke pesan (Tab untuk melengkapi)
  [cyan]Ctrl+V[/]          tempel gambar/screenshot dari clipboard sebagai lampiran (Windows Terminal: [cyan]Alt+V[/]);
                  file gambar yang diseret ke terminal juga otomatis jadi lampiran
  [cyan]#[/][dim] catatan[/]       simpan catatan ke CLAUDE.md (memori proyek)
  [cyan]Tab[/]             lengkapi /perintah dan @path
  [cyan]Shift+Tab[/]       ganti mode izin: default → acceptEdits → plan
  [cyan]Esc[/] / [cyan]Ctrl+C[/]    hentikan Claude saat sedang bekerja (juga saat menanggapi tugas background)
  [cyan]Ctrl+C 2x[/] / [cyan]Ctrl+D[/]  keluar
  akhiri baris dengan [cyan]\\\\[/] atau [cyan]Alt+Enter[/]  pesan multi-baris (paste multi-baris otomatis jadi satu pesan)
[bold]Salin:[/] [cyan]/copy[/] jawaban terakhir Claude · [cyan]/copy 2[/] blok kode nomor 2 (nomornya tertulis di bawah tiap
  blok kode: 📋 /copy 2) · masuk clipboard; lewat SSH dikirim lewat terminal (OSC 52) dan teksnya juga ditampilkan
[bold]Saat Claude bekerja:[/] kolom chat tetap bisa dipakai.
  [cyan]Enter[/]  pesan langsung dikirim; Claude membacanya begitu langkah (tool) yang sedang jalan selesai
  /perintah, !command, # catatan  antre sampai giliran selesai ([cyan]↑[/] di kolom kosong = ambil kembali)
  /tasks /help /status /cost /stop /mode /copy  langsung dijalankan
[bold]Tugas background:[/] progres agent/command background tampil live di bawah prompt.
  [cyan]/tasks[/] daftar & progres · [cyan]/tasks 2[/] detail, log & output · [cyan]/stop 2[/] hentikan
[bold]Goal:[/] [cyan]/goal[/] [dim]kondisi[/]   Claude kerja terus sampai pemeriksa menilai kondisinya terpenuhi · [cyan]/goal[/] status · [cyan]/goal clear[/] batal
  tulis kondisi yang bisa dibuktikan dari output Claude (mis. "`pytest` exit 0 dan `git status` bersih") dan batasi,
  mis. "atau berhenti setelah 20 giliran" · Esc = jeda (goal tetap aktif, kirim pesan untuk lanjut) · tiap cek = 1
  panggilan API kecil · command yang belum diizinkan tetap ditanya: jawab 2 (jangan tanya lagi) atau pakai --yolo
[bold]Git:[/] tiap giliran yang mengubah file diringkas (📝 N file berubah) · [cyan]/diff turn[/] detailnya · [cyan]/diff[/] belum masuk commit ·
  [cyan]/diff branch[/] · [cyan]/commit[/] (pesan ditulis Claude) · [cyan]/pr[/] push + pull request · toolbar: ⎇ branch ±file ↑ahead
  sesi di worktree terpisah: [cyan]claude-code-mini --worktree nama[/] · [cyan]/run[/] aksi proyek (.claude-code-mini.json / t3.json)
[bold]Tempelan panjang:[/] teks ≥ 32 KB yang ditempel otomatis jadi lampiran .txt (\\[Lampiran #N])
""")
    if WINDOWS:  # Alt+Enter dipakai Windows Terminal untuk layar penuh: tawarkan \ saja
        SHORTCUTS_TEXT = SHORTCUTS_TEXT.replace(T(" or [cyan]Alt+Enter[/]", " atau [cyan]Alt+Enter[/]"), "")


# Nama lain untuk perintah lokal (ditampilkan di /help, tidak ikut di daftar Tab supaya menunya tetap pendek).
COMMAND_ALIASES = {"/quit": "/exit", "/new": "/clear", "/kill": "/stop", "/parallel": "/paralel", "/bahasa": "/language", "/lang": "/language"}

# Kata yang diterima Claude Code untuk membatalkan goal (+ padanan Indonesia yang kita ubah ke "clear").
GOAL_CLEAR_WORDS = {"clear", "stop", "off", "reset", "none", "cancel"}
GOAL_CLEAR_ALIASES = {"batal", "hapus"}

# Perintah lokal yang aman dijalankan saat Claude sedang bekerja (cuma membaca status / tidak menyentuh percakapan).
IMMEDIATE_COMMANDS = {"/help", "/tasks", "/status", "/cost", "/allow", "/stop", "/mode", "/copy", "/limit", "/btw",
                      "/catchup", "/guard", "/jev", "/poke", "/autoreview", "/wrapped", "/speak"}
DRAIN = object()  # hasil khusus prompt: ditutup sementara untuk memproses antrean (bukan ketikan user)


@localized
def _texts_busy() -> None:
    global BUSY_HINT
    BUSY_HINT = T("type a follow-up… Enter = send (Claude reads it after this step) · Esc = stop",
                  "ketik pesan susulan… Enter = kirim (dibaca Claude setelah langkah ini) · Esc = hentikan")


class WrongAuthSource(Exception):
    """Dilempar kalau ternyata yang dipakai bukan ANTHROPIC_API_KEY (mis. login subscription)."""


class GaveUp(Exception):
    """The Claude process of one conversation kept stopping (GUI: only that conversation stops, see GuiApp.slot_stuck)."""


class StartFailed(Exception):
    """Mesin Claude Code gagal start (crash, timeout, dll)."""


def clip(s: str, width: int = 200) -> str:
    s = s.replace("\t", "    ")
    return s if len(s) <= width else s[: width - 1] + "…"


def command_name(raw: Any) -> str | None:
    """"/name" for a slash command reported by the Claude Code engine, or None for one that isn't meant to be typed:
    its internal plumbing commands start with "__" (e.g. /__remote-workflow) and only clutter Tab, the GUI's "/"
    menu and /help."""
    name = str(raw or "").lstrip("/")
    return None if not name or name.startswith("__") else "/" + name


def oneline(s: str) -> str:
    return " ".join(s.split())


# ---------------------------------------------------------------- a newer release on GitHub (02_update.py)
UPDATE_EVERY = 12 * 3600


def update_check_enabled() -> bool:
    """Only for the installed claude-code-mini command; not in CI or tests, when it is switched off, or when CCMINI_REF
    says to follow a branch."""
    return bool(os.environ.get("CCMINI_LAUNCHER")) and not any(
        os.environ.get(k) for k in ("CCMINI_NO_UPDATE_CHECK", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "CCMINI_REF"))


def update_cache() -> dict[str, Any]:
    try:
        cache = json.loads(UPDATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return cache if isinstance(cache, dict) and "latest" in cache else {}  # 1.6.2 and older compared files, not versions


def newer_version(latest: str | None = None) -> str:
    """The newest release (from the last check, or `latest`) when it is newer than what is running, otherwise ""."""
    if not update_check_enabled():
        return ""
    latest = str(latest or update_cache().get("latest") or "")
    return latest if version_key(latest) > version_key(VERSION) else ""


def update_notice(latest: str | None = None) -> str | None:
    new = newer_version(latest)
    return T(f"claude-code-mini {new} is available (you have {VERSION}). Update with:  claude-code-mini --update",
             f"claude-code-mini {new} tersedia (versimu {VERSION}). Update dengan:  claude-code-mini --update") if new else None


def check_for_update(force: bool = False) -> str | None:
    """Ask GitHub which release is the newest, at most once per 12 hours (kept in update-check.json). Runs in a thread
    of its own; without a connection it stays silent and tries again an hour later instead of at every start."""
    if not update_check_enabled():
        return None
    cache = update_cache()
    try:
        fresh = time.time() - float(cache.get("checked") or 0) < UPDATE_EVERY
    except (TypeError, ValueError):
        fresh = False
    if fresh and not force:
        return cache.get("latest")
    try:
        latest = release_info(timeout=8, checksum=False)["version"]
    except Exception as e:
        LOG.info("cek versi baru gagal: %s", e)
        remember_latest(str(cache.get("latest") or ""), time.time() - UPDATE_EVERY + 3600)
        if force:
            raise
        return None
    remember_latest(latest)
    return latest


# ---------------------------------------------------------------- menyalin jawaban Claude (/copy, tombol Salin di GUI)
_MD_PARSER: Any = None


def fenced(text: str, lang: str = "") -> str:
    """Teks sebagai blok kode Markdown. Pagarnya selalu lebih panjang daripada deretan ` di dalamnya, jadi isi yang
    memuat ``` (diff sebuah README, log) tidak bisa menutup bloknya lebih awal."""
    fence = "`" * max(3, 1 + max((len(m) for m in re.findall(r"`+", text)), default=0))
    return f"{fence}{lang}\n{text}\n{fence}"


def code_blocks(text: str) -> list[str]:
    """Isi tiap blok kode (```fence``` maupun blok berindentasi) di jawaban Claude, sesuai urutannya."""
    global _MD_PARSER
    if _MD_PARSER is None:
        from markdown_it import MarkdownIt

        _MD_PARSER = MarkdownIt("commonmark").enable(["table", "strikethrough"])  # parser yang sama dengan rich
    return [t.content.rstrip() for t in _MD_PARSER.parse(text) if t.type in ("fence", "code_block")]


class _CopyCodeBlock(CodeBlock):
    """Blok kode di jawaban Claude, dengan nomornya untuk /copy di bawahnya."""

    copy_nums: dict[str, int] = {}

    @classmethod
    def create(cls, markdown: Any, token: Any) -> Any:
        block = super().create(markdown, token)
        block.copy_nums = getattr(markdown, "copy_nums", {})
        return block

    def __rich_console__(self, console: Any, options: Any) -> Any:
        yield from super().__rich_console__(console, options)
        n = self.copy_nums.get(str(self.text).rstrip())
        if n:
            yield Text(f"  📋 /copy {n}", style="dim")


class CopyMarkdown(Markdown):
    """Markdown jawaban Claude dengan label "📋 /copy N" di bawah tiap blok kode."""

    elements = {**Markdown.elements, "fence": _CopyCodeBlock, "code_block": _CopyCodeBlock}

    def __init__(self, text: str, copy_nums: dict[str, int]):
        super().__init__(text)
        self.copy_nums = copy_nums


def osc52_sequence(text: str) -> str:
    """Escape OSC 52: terminal menaruh teks di clipboard komputer tempat terminal itu jalan, juga lewat SSH.
    Di tmux dikirim dua versi: lewat passthrough (allow-passthrough on) dan apa adanya (set-clipboard on)."""
    seq = "\033]52;c;" + base64.b64encode(text.encode("utf-8")).decode("ascii") + "\a"
    if os.environ.get("TMUX"):
        return "\033Ptmux;" + seq.replace("\033", "\033\033") + "\033\\" + seq
    return seq


def _run_copy(cmd: list[str], text: str, env: dict[str, str] | None = None) -> bool:
    try:  # stdout/stderr tidak di-pipe: xclip/xsel/wl-copy tetap jalan di background untuk melayani clipboard
        return subprocess.run(cmd, input=text.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5, env={**os.environ, **(env or {})}).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _win_clipboard(text: str) -> bool:
    """Clipboard Windows lewat Win32 API (CF_UNICODETEXT), tanpa program luar."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\0\0"
    handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
    if not handle:
        return False
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        return False
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(handle)
    for _ in range(10):  # clipboard bisa sedang dipegang program lain sebentar
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        kernel32.GlobalFree(handle)
        return False
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(13, handle):  # CF_UNICODETEXT; kalau berhasil, memorinya milik sistem
            kernel32.GlobalFree(handle)
            return False
    finally:
        user32.CloseClipboard()
    return True


def copy_to_clipboard(text: str) -> str | None:
    """Salin teks ke clipboard; return cara yang dipakai, atau None kalau tidak ada cara yang bisa.
    Di komputer sendiri: clipboard sistem. Lewat SSH (atau kalau itu tidak ada): OSC 52 ke terminal, yang hasilnya
    tidak bisa dipastikan, jadi pemanggil juga menampilkan teksnya. CCMINI_CLIPBOARD=osc52 / none memaksa caranya."""
    force = os.environ.get("CCMINI_CLIPBOARD", "").strip().lower()
    remote = bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"))
    if not force and not remote:
        if WINDOWS:
            with contextlib.suppress(Exception):
                if _win_clipboard(text):
                    return T("Windows clipboard", "clipboard Windows")
        elif sys.platform == "darwin":
            if _run_copy(["pbcopy"], text, {"LANG": "en_US.UTF-8"}):
                return "pbcopy"
        else:
            if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy") and _run_copy(["wl-copy"], text):
                return "wl-copy"
            if os.environ.get("DISPLAY"):
                if shutil.which("xclip") and _run_copy(["xclip", "-selection", "clipboard"], text):
                    return "xclip"
                if shutil.which("xsel") and _run_copy(["xsel", "--clipboard", "--input"], text):
                    return "xsel"
    if force != "none" and is_terminal(sys.stdout):
        with contextlib.suppress(Exception):
            sys.stdout.write(osc52_sequence(text))
            sys.stdout.flush()
            return "OSC 52"
    return None


def copy_target(ui: Any, arg: str) -> tuple[str, str] | None:
    """Teks untuk /copy: jawaban terakhir Claude, atau blok kode nomor N. Pesan salahnya dicetak di sini."""
    arg = arg.strip()
    if not arg:
        if not ui.answers:
            console.print(T("[yellow]No answer from Claude to copy yet.[/]",
                            "[yellow]Belum ada jawaban Claude untuk disalin.[/]"))
            return None
        return ui.answers[-1].strip("\n"), T("Claude's last answer", "Jawaban terakhir Claude")
    if arg.isdigit() and 1 <= int(arg) <= len(ui.code_blocks):
        return ui.code_blocks[int(arg) - 1], T(f"Code block {int(arg)}", f"Blok kode {int(arg)}")
    have = f"1–{len(ui.code_blocks)}" if ui.code_blocks else T("none yet", "belum ada")
    console.print(T(f"[yellow]Use /copy (last answer) or /copy N (code block number N; available: {have}).[/]",
                    f"[yellow]Pakai /copy (jawaban terakhir) atau /copy N (blok kode nomor N; yang ada: {have}).[/]"))
    return None


def copy_command(ui: Any, arg: str) -> None:
    """/copy di terminal. Kalau cuma lewat OSC 52 (mis. di SSH) atau tidak ada clipboard sama sekali, teksnya juga
    dicetak polos (tanpa bingkai dan tanpa potongan baris) supaya bisa diblok dengan mouse."""
    target = copy_target(ui, arg)
    if target is None:
        return
    text, what = target
    n_lines = text.count(chr(10)) + 1
    size = T(f"{n_lines} line" + ("s" if n_lines != 1 else ""), f"{n_lines} baris")
    how = copy_to_clipboard(text)
    if how and how != "OSC 52":
        console.print(T(f"[green]✓ {what} copied to the clipboard[/] [dim]({size} · {how})[/]",
                        f"[green]✓ {what} disalin ke clipboard[/] [dim]({size} · {how})[/]"))
        return
    if how:
        console.print(T(f"[green]✓ {what} sent to the clipboard through the terminal (OSC 52)[/] [dim]({size})[/]\n"
                        "[dim]  If it didn't arrive (the terminal doesn't support OSC 52 yet), select the text below with "
                        "the mouse:[/]",
                        f"[green]✓ {what} dikirim ke clipboard lewat terminal (OSC 52)[/] [dim]({size})[/]\n"
                        "[dim]  Kalau tidak masuk (terminalnya belum mendukung OSC 52), blok teks di bawah ini dengan mouse:[/]"))
    else:
        console.print(T(f"[yellow]📋 {what}: no clipboard available here, select the text below with the mouse:[/]",
                        f"[yellow]📋 {what}: clipboard tidak tersedia di sini, blok teks di bawah ini dengan mouse:[/]"))
    console.rule(style="dim")
    console.print(text, markup=False, highlight=False, emoji=False, soft_wrap=True)
    console.rule(style="dim")


def epoch_seconds(ts: Any) -> float:
    """Timestamp (epoch detik/milidetik, ISO string, datetime) -> epoch detik; 0 kalau tidak dikenali."""
    try:
        if isinstance(ts, datetime):
            return ts.timestamp()
        if isinstance(ts, (int, float)) and not isinstance(ts, bool):
            return ts / 1000 if ts > 1e11 else float(ts)
        if isinstance(ts, str):
            return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except (ValueError, OSError, OverflowError):
        pass
    return 0.0


def ago(ts: Any) -> str:
    """Ubah timestamp (epoch detik/milidetik, ISO string, datetime) jadi '5 menit lalu'."""
    t = epoch_seconds(ts)
    if not t:
        return ""
    d = max(time.time() - t, 0)
    if d < 60:
        return T("just now", "baru saja")
    n, unit = ((int(d // 60), "minute") if d < 3600 else (int(d // 3600), "hour") if d < 86400
               else (int(d // 86400), "day"))
    if LANG != "id":
        return f"{n} {unit}{'' if n == 1 else 's'} ago"
    if d < 3600:
        return f"{int(d // 60)} menit lalu"
    if d < 86400:
        return f"{int(d // 3600)} jam lalu"
    return f"{int(d // 86400)} hari lalu"


def fmt_tokens(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def fmt_dur(sec: float) -> str:
    sec = int(max(sec, 0))
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m {sec % 60:02d}s"
    if sec >= 48 * 3600:  # until a monthly limit resets
        return T(f"{sec // 86400}d {sec % 86400 // 3600}h", f"{sec // 86400} hari {sec % 86400 // 3600}j")
    return T(f"{sec // 3600}h {sec % 3600 // 60:02d}m", f"{sec // 3600}j {sec % 3600 // 60:02d}m")


# ---------------------------------------------------------------- batas pemakaian (limit) API
# Kalau giliran berhenti karena limit (rate limit 429, batas pemakaian bulanan "regain access on ...", server penuh),
# percakapan bisa dilanjutkan otomatis saat limitnya reset, atau manual. Pilihan bawaan: /limit atau --on-limit.
LIMIT_ALIASES = {"ask": "tanya", "auto": "otomatis", "otomatis": "otomatis", "manual": "manual", "tanya": "tanya"}


@localized
def _texts_limit() -> None:
    global LIMIT_MODES, LIMIT_CONTINUE
    # kuncinya nilai mode internal (dibandingkan di tempat lain): jangan diterjemahkan
    LIMIT_MODES = {"tanya": T("ask every time a limit is hit", "tanya setiap kali kena limit"),
                   "otomatis": T("continue automatically when the limit resets", "lanjut otomatis saat limit reset"),
                   "manual": T("notify me at reset, I'll continue myself", "beri tahu saat reset, saya yang melanjutkan")}
    LIMIT_CONTINUE = T("continue", "lanjutkan")  # pesan yang dikirim saat lanjut otomatis


LIMIT_DEFAULT_WAIT = int(os.environ.get("CCMINI_LIMIT_WAIT") or 60)  # 429 tanpa jam reset: limit API per menit
LIMIT_MARGIN = 5  # detik ekstra setelah jam reset, supaya tidak langsung kena lagi
LIMIT_MAX_AUTO = 5  # lanjut otomatis berturut-turut yang masih kena limit -> berhenti, jangan berputar terus
PREFS_FILE = CONFIG_DIR / "prefs.json"


def load_prefs() -> dict[str, Any]:
    return read_settings(PREFS_FILE)[0]


def save_pref(key: str, value: Any) -> None:
    try:
        write_settings(PREFS_FILE, {key: value})
    except OSError as e:
        LOG.warning("prefs.json tidak bisa ditulis: %s", e)


def check_settings() -> None:
    """At the start: a damaged settings file is set aside before anything is saved over it."""
    for path in (PREFS_FILE, CONFIG_FILE):
        if read_settings(path)[1] == "damaged":
            set_aside(path)


def tell_settings_notes() -> None:
    while SETTINGS_NOTES:
        console.print(f"[yellow]⚠ {rich_escape(SETTINGS_NOTES.pop(0))}[/]")


# "dontAsk" and "plan" belong to one task, and no-permission mode must be asked for every time: these aren't remembered.
REMEMBERED_MODES = ("default", "acceptEdits", "auto")


def remember_choice(ui: Any, key: str, value: str) -> None:
    """The model, permission mode or effort the user just picked also applies to the next start (start_choices)."""
    if getattr(ui.args, "print", None) is not None or (key == "mode" and value not in REMEMBERED_MODES):
        return
    if load_prefs().get(key) != value:
        save_pref(key, value)


def start_choices(args: argparse.Namespace) -> None:
    """--model, --mode and --effort when they weren't given: the last choice from the terminal or the GUI, otherwise the
    defaults. Scripts (-p, --queue) always get the defaults, so a choice made elsewhere never changes what they do."""
    prefs = {} if args.print is not None or args.queue else load_prefs()
    if args.model is None:
        model = prefs.get("model")
        args.model = model if isinstance(model, str) and model.strip() else DEFAULT_MODEL
    if args.mode is None:
        args.mode = prefs.get("mode") if prefs.get("mode") in REMEMBERED_MODES else DEFAULT_MODE
    if args.effort is None and prefs.get("effort") in EFFORTS:
        args.effort = prefs["effort"]
    elif args.effort in EFFORT_DEFAULT_WORDS:
        args.effort = None


def limit_mode_default(cli: str | None = None) -> str:
    """--on-limit > CCMINI_ON_LIMIT > pilihan tersimpan (/limit) > "tanya"."""
    for v in (cli, os.environ.get("CCMINI_ON_LIMIT"), load_prefs().get("on_limit")):
        mode = LIMIT_ALIASES.get(str(v or "").strip().lower())
        if mode:
            return mode
    return "tanya"


class LimitHit(NamedTuple):
    at: float  # when it resets
    kind: str
    guess: bool = False  # the API didn't say when: a rate limit counts per minute, so a minute is a fair guess


def parse_limit(text: str, error: str | None = None, now: float | None = None) -> LimitHit | None:
    """(waktu reset sebagai epoch, jenis limit) kalau pesan error berarti kena limit pemakaian; None kalau bukan.
    Kredit habis (billing) TIDAK termasuk: tidak ada jam reset, harus isi saldo dulu."""
    import datetime as _dt
    now = time.time() if now is None else now
    t = text or ""
    low = t.lower()
    m = re.search(r"regain access on (\d{4}-\d{2}-\d{2}) at (\d{1,2}):(\d{2})\s*UTC", t, re.I)
    if m:
        y, mo, d = (int(x) for x in m.group(1).split("-"))
        at = _dt.datetime(y, mo, d, int(m.group(2)), int(m.group(3)), tzinfo=_dt.timezone.utc).timestamp()
        return LimitHit(max(at, now), T("API usage limit", "batas pemakaian API"))
    m = re.search(r"usage limit[^|]*\|(\d{9,11})\b", t, re.I)  # format Claude Code: "...limit reached|1735689600"
    if m:
        return LimitHit(max(float(m.group(1)), now), T("usage limit", "batas pemakaian"))
    m = re.search(r"resets? (?:at )?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", t, re.I)
    if m and ("limit" in low or error == "rate_limit"):
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
        base = _dt.datetime.fromtimestamp(now).replace(hour=h, minute=int(m.group(2) or 0), second=0, microsecond=0)
        at = base.timestamp()
        return LimitHit(at if at > now else at + 86400, T("usage limit", "batas pemakaian"))
    rate = error == "rate_limit" or bool(re.search(r"\b429\b|rate_limit_error|rate limit", low))
    busy = bool(re.search(r"\b529\b|overloaded", low))
    if not (rate or busy):
        return None
    wait = LIMIT_DEFAULT_WAIT
    m = re.search(r"(?:retry|try again)\s+(?:in|after)\s+(\d+)\s*(s|sec|second|seconds|m|min|minute|minutes)?\b", low)
    if m:
        wait = int(m.group(1)) * (60 if (m.group(2) or "s").startswith("m") else 1)
    return LimitHit(now + wait, T("API rate limit", "rate limit API") if rate
                    else T("Anthropic servers overloaded", "server Anthropic sedang penuh"), guess=m is None)


def fmt_clock(ts: float, now: float | None = None) -> str:
    """Jam lokal untuk waktu reset: "14:05", atau "Sen 3 Des 09:00" kalau bukan hari ini."""
    import datetime as _dt
    now = time.time() if now is None else now
    at, today = _dt.datetime.fromtimestamp(ts), _dt.datetime.fromtimestamp(now)
    if at.date() == today.date():
        return at.strftime("%H:%M:%S") if ts - now < 600 else at.strftime("%H:%M")
    if LANG != "id":  # "Mon Dec 3 09:00"
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return f"{days[at.weekday()]} {months[at.month - 1]} {at.day} {at.strftime('%H:%M')}"
    days = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
    months = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
    return f"{days[at.weekday()]} {at.day} {months[at.month - 1]} {at.strftime('%H:%M')}"


def is_ours(origin: Any) -> bool:
    """True kalau pesan/hasil berasal dari prompt yang kita kirim (bukan giliran otomatis dari CLI)."""
    return origin is None or (isinstance(origin, dict) and origin.get("kind") == "human")


# ---------- goal (/goal): kerja terus sampai kondisi terpenuhi ----------
# Dikerjakan oleh Claude Code sendiri (Stop hook berbasis prompt: tiap kali Claude mau berhenti,
# model kecil menilai kondisinya). Script ini cuma menerjemahkan jawabannya dan memantau statusnya.
@dataclass
class Goal:
    condition: str
    set_at: float = field(default_factory=time.monotonic)
    cost_at_set: float = 0.0
    checks: int = 0  # penolakan pemeriksa yang terlihat di layar (hitungan lokal)
    cli_turns: int | None = None  # "(N turns)" menurut Claude Code (reset saat --resume), dipisah
    last_reason: str = ""
    paused: bool = False
    pause_cause: str = ""  # "cap" | "dihentikan user" | "error" | "pemeriksa tidak menilai"
    ended_at: float = 0.0  # epoch, diisi saat goal berakhir
    ended_mono: float = 0.0
    cost_at_end: float = 0.0

    def end(self, cost_now: float) -> None:
        self.ended_at, self.ended_mono, self.cost_at_end = time.time(), time.monotonic(), cost_now

    def stats(self, cost_now: float) -> str:
        end = self.ended_mono or time.monotonic()
        cost = (self.cost_at_end if self.ended_mono else cost_now) - self.cost_at_set
        return T(f"{self.checks} check{'' if self.checks == 1 else 's'} · {fmt_dur(end - self.set_at)} · cost ${max(cost, 0.0):.4f}",
                 f"{self.checks} cek · {fmt_dur(end - self.set_at)} · biaya ${max(cost, 0.0):.4f}")


def same_goal(a: str, b: str) -> bool:
    """Dua teks kondisi dianggap goal yang sama (Claude Code memotong kondisi panjang jadi 500 karakter + '…')."""
    a, b = oneline(a).rstrip("…").strip(), oneline(b).rstrip("…").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 40 and long_.startswith(short)


def parse_goal_active(text: str) -> tuple[str, int | None, str]:
    """'Goal active: <kondisi> (N turns|not yet evaluated)\\nLast check: <alasan>' -> (kondisi, N, alasan)."""
    body = text[len("Goal active:"):].strip()
    head, _, reason = body.partition("\nLast check: ")
    cond, turns = head.strip(), None
    left, sep, tail = head.rstrip().rpartition(" (")
    if sep:
        m = re.fullmatch(r"(\d+) turns?\)", tail)
        if m:
            cond, turns = left.strip(), int(m.group(1))
        elif tail == "not yet evaluated)":
            cond = left.strip()
    return cond, turns, reason.strip()


def tail_lines(path: str, n: int = 15, max_bytes: int = 16384) -> list[str]:
    """Baris-baris terakhir dari file output tugas background (tanpa membaca seluruh file)."""
    if not path:
        return []
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(size - max_bytes, 0))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    lines = [ln.rstrip() for ln in data.replace("\r", "\n").splitlines()]
    if size > max_bytes and lines:
        lines = lines[1:]  # baris pertama mungkin terpotong
    lines = [ln for ln in lines if ln.strip()]
    return lines[-n:]


def agent_report(path: str) -> str:
    """Teks jawaban terakhir sebuah agent, dibaca dari transkripnya (output_file agent = transkrip JSONL)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(f.tell() - 262144, 0))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        msg = d.get("message") if isinstance(d, dict) and d.get("type") == "assistant" else None
        content = msg.get("content") if isinstance(msg, dict) else None
        if isinstance(content, list):
            text = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
            if text.strip():
                return text.strip()
    return ""


_ANSI_CONSOLES: dict[int, Console] = {}


def to_ansi(renderable: Any, width: int) -> str:
    """Render objek rich jadi string ANSI (untuk toolbar prompt_toolkit)."""
    c = _ANSI_CONSOLES.get(width)
    if c is None:
        c = _ANSI_CONSOLES[width] = Console(file=io.StringIO(), force_terminal=True, width=width, highlight=False,
                                            color_system=console.color_system or "standard")
    c.file = io.StringIO()
    c.print(renderable, end="")
    return c.file.getvalue()


def write_raw(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def migrate_history() -> None:
    """Pindahkan riwayat input dari versi lama (ngoding / readline / libedit), sekali saja."""
    if HISTORY_FILE.exists():
        return
    if LEGACY_HISTORY_FILE.exists():
        try:
            shutil.copyfile(LEGACY_HISTORY_FILE, HISTORY_FILE)
            return
        except OSError:
            pass
    entries: list[str] = []
    for f in OLD_HISTORY_FILES:
        try:
            lines = f.read_text(errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if line.startswith("_HiStOrY_V2_"):
                continue
            if f.name.endswith("libedit"):  # libedit menyimpan spasi sebagai \040
                line = re.sub(r"\\(\d{3})", lambda m: chr(int(m.group(1), 8)), line)
            if line.strip():
                entries.append(line)
    try:
        with HISTORY_FILE.open("w", encoding="utf-8") as out:
            for e in entries[-1000:]:
                out.write(f"\n# riwayat lama\n+{e}\n")
    except OSError:
        pass


# ---------- tugas background (agent / command / monitor) ----------
TASK_KIND = {"local_agent": "agent", "local_bash": "bash", "monitor": "monitor", "local_workflow": "workflow"}
KIND_LABEL = {"agent": "Agent", "bash": "Command", "monitor": "Monitor", "workflow": "Workflow"}


@localized
def _texts_status() -> None:
    global STATUS_VIEW
    STATUS_VIEW = {  # status -> (ikon, warna, kata)
        "running": ("⧗", "yellow", T("running", "berjalan")),
        "completed": ("✓", "green", T("done", "selesai")),
        "failed": ("✗", "red", T("failed", "gagal")),
        "stopped": ("⏹", "yellow", T("stopped", "dihentikan")),
    }


@dataclass
class BgTask:
    id: str
    num: int
    kind: str  # agent / bash / monitor / ...
    desc: str
    agent_type: str = ""
    tool_use_id: str | None = None
    background: bool = False  # False = sub-agent biasa yang ditunggu Claude (foreground)
    detached: bool = False  # benar-benar dijalankan di background oleh CLI (bukan cuma anak dari agent background)
    parent: str | None = None
    prompt: str = ""
    status: str = "running"
    started: float = field(default_factory=time.monotonic)
    ended: float | None = None
    tokens: int = 0
    tool_uses: int = 0
    last_tool: str = ""
    activity: str = ""  # aktivitas terakhir, mis. "Bash(npm test)"
    output_file: str = ""
    summary: str = ""
    announced: bool = False
    log: deque = field(default_factory=lambda: deque(maxlen=60))

    @property
    def label(self) -> str:
        return KIND_LABEL.get(self.kind, T("Task", "Tugas"))

    def elapsed(self) -> float:
        return (self.ended or time.monotonic()) - self.started

    def note(self, entry: str) -> None:
        self.log.append((time.time(), entry))

    def finish(self, status: str) -> None:
        if self.status == "running":
            self.status = "stopped" if status == "killed" else status
            self.ended = time.monotonic()

    def stats(self) -> list[str]:
        bits = [fmt_dur(self.elapsed())]
        if self.tool_uses:
            bits.append(T(f"{self.tool_uses} tools", f"{self.tool_uses} tool"))
        if self.tokens:
            bits.append(T(f"{fmt_tokens(self.tokens)} tokens", f"{fmt_tokens(self.tokens)} token"))
        return bits

    def latest(self) -> str:
        """Satu baris 'sedang apa': baris output terakhir (command) atau aktivitas terakhir (agent)."""
        if self.kind != "agent" and self.output_file:
            out = tail_lines(self.output_file, 1, 4096)
            if out:
                return "⎿ " + out[-1].strip()
        return self.activity or (f"{self.last_tool}…" if self.last_tool else "")


CANCEL = "\x03"  # jawaban ask() kalau user menekan Ctrl+C / Ctrl+D (BUKAN "Enter = ya")


def kill_tree(proc: Any) -> None:
    """Hentikan sebuah proses beserta anak-anaknya (mis. `npm run dev` yang dijalankan lewat !command)."""
    with contextlib.suppress(Exception):
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10)
        else:
            try:
                if os.getpgid(proc.pid) == proc.pid:  # grup proses sendiri (GUI): matikan seluruh grupnya
                    os.killpg(proc.pid, signal.SIGTERM)
                else:
                    proc.terminate()
            except ProcessLookupError:
                return
    with contextlib.suppress(Exception):
        proc.wait(timeout=3)
    with contextlib.suppress(Exception):
        if proc.poll() is None:
            proc.kill()


class WindowsProcessTree:
    """The processes under one process, also after that one has ended (Windows). The SDK ends only claude.exe there, and
    a command it started goes on without it. Every process found is kept open: Windows gives a process id to another
    program only after that, so stop() can't hit a program that has nothing to do with Claude."""

    def __init__(self, pid: int):
        import ctypes
        from ctypes import wintypes

        class Entry(ctypes.Structure):  # PROCESSENTRY32W
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("pid", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                        ("parent", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                        ("szExeFile", wintypes.WCHAR * 260)]

        self.ctypes, self.wintypes, self.entry = ctypes, wintypes, Entry
        k = self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        k.CreateToolhelp32Snapshot.argtypes, k.CreateToolhelp32Snapshot.restype = [wintypes.DWORD, wintypes.DWORD], wintypes.HANDLE
        for name in ("Process32FirstW", "Process32NextW"):
            getattr(k, name).argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        k.OpenProcess.argtypes, k.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
        k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        k.WaitForSingleObject.argtypes, k.WaitForSingleObject.restype = [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD
        k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.root = pid
        self.held: dict[int, tuple[Any, int]] = {}  # pid -> (open handle, when it started)
        self.hold(pid, 0)
        self.look()

    def hold(self, pid: int, after: int) -> None:
        """Keep a process open, unless it is older than its parent: then the id of its real parent was given away again."""
        handle = self.k32.OpenProcess(0x0001 | 0x1000 | 0x00100000, False, pid)  # terminate, query, wait
        if not handle:
            return
        made, *rest = [self.wintypes.FILETIME() for _ in range(4)]
        ok = self.k32.GetProcessTimes(handle, *(self.ctypes.byref(t) for t in (made, *rest)))
        started = made.dwHighDateTime << 32 | made.dwLowDateTime
        if ok and started >= after:
            self.held[pid] = (handle, started)
        else:
            self.k32.CloseHandle(handle)

    def look(self) -> None:
        """Find the processes that were started since the last look."""
        snap = self.k32.CreateToolhelp32Snapshot(0x2, 0)  # all processes
        if not snap or snap == self.wintypes.HANDLE(-1).value:
            return
        rows, e = [], self.entry()
        e.dwSize = self.ctypes.sizeof(e)
        more = self.k32.Process32FirstW(snap, self.ctypes.byref(e))
        while more:
            rows.append((e.pid, e.parent))
            more = self.k32.Process32NextW(snap, self.ctypes.byref(e))
        self.k32.CloseHandle(snap)
        found = True
        while found:
            found = False
            for pid, parent in rows:
                if parent in self.held and pid not in self.held and pid != parent:
                    self.hold(pid, self.held[parent][1])
                    found = found or pid in self.held

    def left(self) -> list[int]:
        """The processes below the first one that still run."""
        return [pid for pid, (handle, _) in self.held.items() if pid != self.root and self.k32.WaitForSingleObject(handle, 0) == 0x102]

    def stop(self) -> None:
        self.look()
        for pid in self.left():
            self.k32.TerminateProcess(self.held[pid][0], 1)
        for handle, _ in self.held.values():
            self.k32.CloseHandle(handle)
        self.held.clear()


def shell_command(cmd: str) -> list[str]:
    """argv untuk '!command'. Windows: PowerShell (pwsh kalau ada, kalau tidak Windows PowerShell bawaan) dengan
    output UTF-8; script dikirim sebagai -EncodedCommand supaya tanda kutip di dalamnya tidak rusak.
    Selain Windows: $SHELL -c."""
    if WINDOWS:
        exe = shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"
        script = ("[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
                  "$OutputEncoding = [Console]::OutputEncoding\n" + cmd)
        encoded = base64.b64encode(script.encode("utf-16-le")).decode()
        return [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    return [os.environ.get("SHELL") or "/bin/sh", "-c", cmd]


def ask(question: str, raw: bool = False) -> str:
    """Pertanyaan singkat (izin, pilihan nomor). Jawabannya tidak masuk riwayat input. raw=True: huruf besar/kecil
    dipertahankan (jawaban bebas yang diketik user)."""
    if readline:
        readline.set_auto_history(False)
    try:
        console.print(question, end="")
        ans = input().strip()
        return ans if raw else ans.lower()
    except (EOFError, KeyboardInterrupt):
        console.print()
        return CANCEL
    finally:
        if readline:
            readline.set_auto_history(True)


