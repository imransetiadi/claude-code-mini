"""Logo claude-code-mini: satu inti bulat penuh di antara dua kurung sudut kode (< ● >).

Atomnya disederhanakan sampai ke intinya: orbit menjadi dua kurung sudut tebal berujung bulat, inti tetap bulat
penuh berwarna aksen. Hanya dua bentuk, tanpa mask dan tanpa garis tipis, jadi tetap tegas di 16px.

Satu sumber untuk semua versi logo. Skrip ini menulis docs/images/logo.svg dan mengganti logo yang tertanam di
src/gui/page.html (favicon + tanda di bar atas), src/gui/app/05_sidebar.js (layar kosong), dan src/80_gui_render.py (halaman login).

    python tools/logo.py            # tulis ulang semua logo, lalu python tools/app_icon.py dan python tools/build.py
    python tools/logo.py --preview  # tulis /tmp/ccm-logo-preview.html (semua ukuran, terang & gelap)

Ikon aplikasi (ubin): ubin biru penuh dengan tanda putih, supaya tetap terlihat di taskbar gelap maupun terang.
"""
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TILE, TILE_FG = "#2563EB", "#FFFFFF"        # ubin ikon aplikasi + favicon
LOGIN_FG, LOGIN_ACCENT = "#E8F3FF", "#38BDFF"  # halaman login (palet Neon space)

# besar: layar kosong & ubin · kecil (tanda 20-24px di bar atas): garis dan inti sedikit lebih tebal
#   stroke = tebal kurung, nuc = jari-jari inti, tip = x ujung runcing, arm = x ujung lengan, half = setengah tinggi
BIG = dict(stroke=32, nuc=34, tip=30, arm=96, half=76)
SMALL = dict(stroke=36, nuc=32, tip=30, arm=98, half=76)


def mark(stroke: int, nuc: int, tip: int, arm: int, half: int, fg: str = "", accent: str = "") -> str:
    """Isi <svg viewBox="0 0 256 256"> (tanpa tag svg). Tanpa fg/accent: warna dari CSS (.lo/.la) untuk GUI."""
    lo = f' fill="none" stroke="{fg}"' if fg else ' class="lo"'
    la = f' fill="{accent}"' if accent else ' class="la"'
    top, bot = 128 - half, 128 + half
    d = f"M{arm} {top}L{tip} 128L{arm} {bot}M{256 - arm} {top}L{256 - tip} 128L{256 - arm} {bot}"
    return (f'<path{lo} d="{d}" stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<circle{la} cx="128" cy="128" r="{nuc}"/>')


def tile() -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="claude-code-mini">'
            f'<rect width="512" height="512" rx="116" fill="{TILE}"/>'
            '<g transform="translate(64 64) scale(1.5)">' + mark(fg=TILE_FG, accent=TILE_FG, **BIG) + "</g></svg>")


def favicon() -> str:
    return "data:image/svg+xml," + urllib.parse.quote(tile(), safe="/:=',")


def sub(path: Path, pattern: str, new: str) -> None:
    s = path.read_text(encoding="utf-8")
    out, n = re.subn(pattern, lambda _: new, s, count=1, flags=re.S)
    if n != 1:
        sys.exit(f"{path}: logo tidak ditemukan ({pattern[:40]})")
    path.write_text(out, encoding="utf-8", newline="\n")


def main() -> None:
    if "--preview" in sys.argv:
        rows = []
        for bg, cls in (("#0f0f0f", "dark"), ("#ffffff", "light")):
            fg = "#EDEDED" if cls == "dark" else "#171717"
            acc = "#8AB4FF" if cls == "dark" else "#1D4ED8"
            style = f".{cls} .lo{{fill:none;stroke:{fg}}}.{cls} .la{{fill:{acc}}}"
            cells = "".join(f'<svg viewBox="0 0 256 256" width="{s}" height="{s}">{mark(**(SMALL if s < 40 else BIG))}</svg>'
                            for s in (16, 20, 24, 32, 64, 128))
            icons = "".join(f'<img src="{favicon()}" width="{s}" height="{s}">' for s in (16, 24, 32, 48, 128))
            rows.append(f'<div class="{cls}" style="background:{bg};padding:24px;display:flex;gap:24px;align-items:center">'
                        f'<style>{style}</style>{cells}{icons}</div>')
        Path("/tmp/ccm-logo-preview.html").write_text(
            f'<html><body style="margin:0">{"".join(rows)}</body></html>', encoding="utf-8")
        print("/tmp/ccm-logo-preview.html")
        return
    (ROOT / "docs/images/logo.svg").write_text(tile() + "\n", encoding="utf-8", newline="\n")
    page = ROOT / "src/gui/page.html"
    sub(page, r'<link rel="icon" href="data:image/svg\+xml,[^"]*">', f'<link rel="icon" href="{favicon()}">')
    sub(page, r'(<div class="brand">)<svg class="logo" viewBox="0 0 256 256" aria-hidden="true">.*?</svg>',
        '<div class="brand"><svg class="logo" viewBox="0 0 256 256" aria-hidden="true">' + mark(**SMALL) + "</svg>")
    sub(ROOT / "src/gui/app/05_sidebar.js", r"const LOGO = '<svg class=\"logo\" viewBox=\"0 0 256 256\" aria-hidden=\"true\">.*?</svg>';",
        "const LOGO = '<svg class=\"logo\" viewBox=\"0 0 256 256\" aria-hidden=\"true\">" + mark(**BIG) + "</svg>';")
    sub(ROOT / "src/80_gui_render.py", r'(<svg viewBox="0 0 256 256" width="24" height="24" aria-hidden="true" style="vertical-align:-5px;margin-right:8px">).*?</svg>',
        '<svg viewBox="0 0 256 256" width="24" height="24" aria-hidden="true" style="vertical-align:-5px;margin-right:8px">'
        + mark(fg=LOGIN_FG, accent=LOGIN_ACCENT, **SMALL) + "</svg>")
    print("✓ logo diperbarui: docs/images/logo.svg, src/gui/page.html, src/gui/app/05_sidebar.js, src/80_gui_render.py")


if __name__ == "__main__":
    main()
