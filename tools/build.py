"""Rakit claude-code-mini.py dari src/.

claude-code-mini.py tetap SATU file (itu yang dipasang installer dan diunduh --update), tapi kodenya dirawat di
src/ supaya mudah dibaca: bagian Python bernomor (dirangkai berurutan) dan tampilan GUI sebagai file HTML, CSS, dan
JavaScript biasa (dengan dukungan editor; script-nya juga bagian bernomor, src/gui/app/), yang disisipkan ke string GUI_HTML.

    python tools/build.py           # tulis ulang claude-code-mini.py dari src/
    python tools/build.py --check   # CI: gagal kalau claude-code-mini.py tidak sama dengan hasil rakitan src/

Edit file di src/, jalankan build, lalu commit keduanya (src/ dan claude-code-mini.py).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
OUT = ROOT / "claude-code-mini.py"

# Urutan bagian. "GUI" = string GUI_HTML dari src/gui/ (page.html dengan {{STYLE}} dan {{SCRIPT}} diganti isi
# style.css dan gabungan app/*.js). "ICONS" = ikon aplikasi dari src/app/icon-*.png sebagai string base64.
PARTS = [
    "00_bootstrap.py",
    "01_venvs.py",  # the libraries: a virtualenv beside the one in use, tried before anything is switched over
    "02_update.py",  # releases with their checksum: --setup, --update, --rollback
    "03_page_libs.py",  # KaTeX and Mermaid, downloaded once by --setup
    "ICONS",  # APP_ICON_256 / APP_ICON_512: PNG dari src/app/ sebagai base64 (dibuat ulang: python tools/app_icon.py)
    "05_desktop_app.py",  # ikon aplikasi (--setup) + --app; di akhirnya bootstrap() dipanggil
    "10_core.py",
    "20_input.py",
    "22_menu.py",  # the "/" menu: order, groups, what stays out of it (terminal, GUI and /help)
    "24_ui_view.py",  # class UI dibagi ke beberapa mixin, digabung di 30_ui.py
    "26_ui_goal.py",
    "27_ui_perms.py",
    "28_ui_input.py",
    "30_ui.py",
    "32_settings.py",  # --user-settings, /memory, /statusline, /vim
    "40_sessions.py",
    "45_turns.py",
    "46_extras.py",  # batas biaya harian/bulanan, notifikasi ponsel, token cache, kode QR
    "50_git.py",
    "55_commands.py",
    "56_commands_more.py",  # /memory, /statusline, /vim
    "57_commands_extra.py",  # /budget, /notify, /search, /prompts, /mcp add, /export .html
    "58_workflows.py",  # GitHub or GitLab, /issue, /pr review, /queue, /compare
    "59_guard.py",  # which shell commands /guard asks about (danger_reason)
    "59_guard_cloud.py",  # the same for cloud, cluster and database tools, and the project's own list
    "59_jcode.py",  # from jcode: cache notice, /guard, /poke, /btw, edit & token stats, /catchup, conflict notices
    "59_plan.py",  # Claude's plan (TaskCreate, TaskUpdate, TodoWrite)
    "59_jcode_more.py",  # from jcode: /fork, /autoreview, /wrapped, /speak, idle hibernation in the GUI
    "59_jev.py",  # Jev, an optional second look: commands the guard doesn't know, nudges that aren't needed
    "60_session.py",
    "70_gui_head.py",
    "71_gui_fonts.py",
    "GUI",
    "80_gui_render.py",  # HTML dari rich/Markdown, lampiran, clipboard, WebConsole
    "80_gui_steps.py",  # GUI: what a step shows (diff rows, short result), and a permission card's contents
    "81_gui_web.py",  # WebHub (SSE), WebPrompt, WebUI
    "82_gui_server.py",  # server HTTP, GuiApp (percakapan paralel), run_gui
    "83_gui_extra.py",  # GUI: file viewer, discard a change, projects, pins, MCP panel, QR
    "84_gui_preview.py",  # GUI: Mermaid diagrams, formulas (KaTeX), HTML previews, Markdown and PDF files
    "85_gui_update.py",  # GUI: update button, restart that brings the conversations back
    "86_backup.py",  # --backup / --restore and the same in the GUI
    "90_main.py",
]
GUI_OPEN, GUI_CLOSE = "GUI_HTML = r'''", "\n'''\n"
# the page's script: the parts in src/gui/app/, in the order of their numbers, inside one function (nothing leaks into window)
SCRIPT_OPEN, SCRIPT_CLOSE = '(() => {\n"use strict";\n', "})();\n"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def script_parts() -> list[Path]:
    return sorted((SRC / "gui" / "app").glob("*.js"))


def gui_script() -> str:
    return SCRIPT_OPEN + "".join(read(p) for p in script_parts()) + SCRIPT_CLOSE


def gui_html() -> str:
    page = read(SRC / "gui" / "page.html")
    for marker, text in (("{{STYLE}}", read(SRC / "gui" / "style.css")), ("{{SCRIPT}}", gui_script())):
        if page.count(marker) != 1:
            sys.exit(f"src/gui/page.html harus berisi {marker} tepat satu kali")
        page = page.replace(marker, text)
    if "'''" in page:
        sys.exit("src/gui/: tiga tanda kutip tunggal berurutan (''') akan memutus string GUI_HTML")
    return GUI_OPEN + page + GUI_CLOSE


def icons() -> str:
    import base64
    import textwrap

    out = ["\n# ---------- ikon aplikasi (src/app/icon-*.png, dirakit tools/build.py; jangan diedit di sini) ----------\n"]
    for size in (256, 512):
        data = base64.b64encode((SRC / "app" / f"icon-{size}.png").read_bytes()).decode()
        out.append(f'APP_ICON_{size} = """\n' + "\n".join(textwrap.wrap(data, 116)) + '\n"""\n')
    return "".join(out) + "\n"


def build() -> str:
    parts = {"GUI": gui_html, "ICONS": icons}
    return "".join(parts[part]() if part in parts else read(SRC / part) for part in PARTS)


def main() -> None:
    text = build()
    if "--check" in sys.argv[1:]:
        if read(OUT) != text:
            sys.exit("claude-code-mini.py tidak sama dengan hasil rakitan src/. Edit src/, lalu jalankan: python tools/build.py")
        print("ok: claude-code-mini.py sama dengan hasil rakitan src/")
        return
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"✓ {OUT.name} dirakit dari {len(PARTS)} bagian ({len(text.splitlines())} baris)")


if __name__ == "__main__":
    main()
