"""Logo claude-code-mini: atom yang dimiringkan dengan cincin seperti Saturnus.

Satu sumber untuk semua versi logo. Skrip ini menulis docs/images/logo.svg dan mengganti logo yang tertanam di
src/gui/page.html (favicon + tanda di bar atas), src/gui/app.js (layar kosong), dan src/80_gui.py (halaman login).

    python tools/logo.py            # tulis ulang semua logo, lalu jalankan python tools/build.py
    python tools/logo.py --preview  # tulis /tmp/ccm-logo-preview.html (semua ukuran, terang & gelap)

Susunan (viewBox 256): cincin belakang -> atom (3 orbit + inti + elektron) -> cincin depan. Orbit diberi celah di
sekitar elektron dan di bawah cincin depan; cincin belakang diberi celah di bawah orbit, supaya terlihat berlapis
tanpa bergantung pada warna latar (semua celah memakai mask).
"""
import math
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FG, ACCENT, TILE, TILE_EDGE = "#EDEDED", "#8AB4FF", "#181818", "#313131"

C = 128.0
TILT = -22.0  # kemiringan seluruh logo (derajat)
ATOM = 0.80  # skala atom di dalam cincin
ORBIT_RX, ORBIT_RY = 106.0, 40.0
ELECTRONS = ((219.8, 108.0), (99.4, 217.5), (64.8, 58.5))  # posisi elektron di atom tegak (logo lama, sudah dituning)
RING_RX, RING_RY = 124.0, 30.0


def f(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".")


def rot(x: float, y: float, deg: float) -> tuple[float, float]:
    a = math.radians(deg)
    dx, dy = x - C, y - C
    return C + dx * math.cos(a) - dy * math.sin(a), C + dx * math.sin(a) + dy * math.cos(a)


def electrons() -> list[tuple[float, float]]:
    return [rot(C + (x - C) * ATOM, C + (y - C) * ATOM, TILT) for x, y in ELECTRONS]


def orbits(attrs: str) -> str:
    """3 orbit atom (sudah diskala dan dimiringkan)."""
    tr = f"rotate({f(TILT)} 128 128) translate(128 128) scale({ATOM}) translate(-128 -128)"
    return (f'<g transform="{tr}"{attrs}>'
            + "".join(f'<ellipse cx="128" cy="128" rx="{f(ORBIT_RX)}" ry="{f(ORBIT_RY)}"'
                      + (f' transform="rotate({a} 128 128)"' if a else "") + "/>" for a in (0, 60, 120))
            + "</g>")


def ring_half(front: bool, attrs: str) -> str:
    """Setengah cincin: depan = bagian bawah (lebih dekat ke kita), belakang = bagian atas."""
    sweep = 1 if front else 0
    d = f"M{f(C + RING_RX)} 128A{f(RING_RX)} {f(RING_RY)} 0 0 {sweep} {f(C - RING_RX)} 128"
    return f'<path transform="rotate({f(TILT)} 128 128)" d="{d}"{attrs}/>'


def mark(uid: str, stroke: float, ring: float, e_r: float, nuc: float, gap: float, classes: bool) -> str:
    """Isi <svg viewBox="0 0 256 256"> (tanpa tag svg). classes=True: warna dari CSS (.lo/.la/.lr) untuk GUI."""
    lo = ' class="lo"' if classes else f' fill="none" stroke="{FG}"'
    la = ' class="la"' if classes else f' fill="{ACCENT}"'
    lr = ' class="lr"' if classes else f' fill="none" stroke="{ACCENT}"'
    es = electrons()
    box = 'maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256"'
    white = '<rect width="256" height="256" fill="#fff"/>'
    # mask atom: celah di sekitar elektron + di bawah cincin depan
    m_atom = (f'<mask id="{uid}a" {box}>{white}<g fill="#000">'
              + "".join(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(e_r + gap)}"/>' for x, y in es) + "</g>"
              + ring_half(True, f' fill="none" stroke="#000" stroke-width="{f(ring + 2 * gap)}"') + "</mask>")
    # mask cincin belakang: celah di bawah orbit, inti, dan elektron
    m_back = (f'<mask id="{uid}b" {box}>{white}'
              + orbits(f' fill="none" stroke="#000" stroke-width="{f((stroke + 2 * gap) / ATOM)}"')
              + f'<g fill="#000"><circle cx="128" cy="128" r="{f(nuc + gap)}"/>'
              + "".join(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(e_r + gap)}"/>' for x, y in es) + "</g></mask>")
    return (m_atom + m_back
            + f'<g mask="url(#{uid}b)">' + ring_half(False, f'{lr} stroke-width="{f(ring)}" stroke-linecap="round"') + "</g>"
            + f'<g mask="url(#{uid}a)">' + orbits(f'{lo} stroke-width="{f(stroke / ATOM)}"') + "</g>"
            + f'<g{la}><circle cx="128" cy="128" r="{f(nuc)}"/>'
            + "".join(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(e_r)}"/>' for x, y in es) + "</g>"
            + ring_half(True, f'{lr} stroke-width="{f(ring)}" stroke-linecap="round"'))


# besar: logo.svg / favicon / layar kosong · kecil (ikon 20-24px): garis & titik lebih tebal
BIG = dict(stroke=12, ring=11, e_r=11, nuc=19, gap=6)
SMALL = dict(stroke=16, ring=15, e_r=15, nuc=23, gap=7)


def tile(uid: str = "c") -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="claude-code-mini">'
            f'<rect x="4" y="4" width="504" height="504" rx="112" fill="{TILE}" stroke="{TILE_EDGE}" stroke-width="8"/>'
            '<g transform="translate(51.2 51.2) scale(1.6)">' + mark(uid, classes=False, **BIG) + "</g></svg>")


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
            acc = "#8AB4FF" if cls == "dark" else "#2563EB"
            style = f".{cls} .lo{{fill:none;stroke:{fg}}}.{cls} .la{{fill:{acc}}}.{cls} .lr{{fill:none;stroke:{acc}}}"
            cells = "".join(f'<svg viewBox="0 0 256 256" width="{s}" height="{s}">{mark(f"p{cls}{s}", classes=True, **(SMALL if s < 40 else BIG))}</svg>'
                            for s in (16, 20, 24, 32, 64, 128))
            rows.append(f'<div class="{cls}" style="background:{bg};padding:24px;display:flex;gap:24px;align-items:center"><style>{style}</style>{cells}</div>')
        Path("/tmp/ccm-logo-preview.html").write_text(
            f'<html><body style="margin:0">{"".join(rows)}<div style="padding:24px;background:#333">'
            f'<img src="{favicon()}" width="256"><img src="{favicon()}" width="32"></div></body></html>', encoding="utf-8")
        print("/tmp/ccm-logo-preview.html")
        return
    (ROOT / "docs/images/logo.svg").write_text(tile() + "\n", encoding="utf-8", newline="\n")
    page = ROOT / "src/gui/page.html"
    sub(page, r'<link rel="icon" href="data:image/svg\+xml,[^"]*">', f'<link rel="icon" href="{favicon()}">')
    sub(page, r'(<div class="brand">)<svg class="logo" viewBox="0 0 256 256" aria-hidden="true">.*?</svg>',
        '<div class="brand"><svg class="logo" viewBox="0 0 256 256" aria-hidden="true">' + mark("lgs", classes=True, **SMALL) + "</svg>")
    sub(ROOT / "src/gui/app.js", r"const LOGO = '<svg class=\"logo\" viewBox=\"0 0 256 256\" aria-hidden=\"true\">.*?</svg>';",
        "const LOGO = '<svg class=\"logo\" viewBox=\"0 0 256 256\" aria-hidden=\"true\">" + mark("lgm", classes=True, **BIG) + "</svg>';")
    sub(ROOT / "src/80_gui.py", r'(<svg viewBox="0 0 256 256" width="24" height="24" aria-hidden="true" style="vertical-align:-5px;margin-right:8px">).*?</svg>',
        '<svg viewBox="0 0 256 256" width="24" height="24" aria-hidden="true" style="vertical-align:-5px;margin-right:8px">'
        + mark("lk", classes=False, **SMALL) + "</svg>")
    print("✓ logo diperbarui: docs/images/logo.svg, src/gui/page.html, src/gui/app.js, src/80_gui.py")


if __name__ == "__main__":
    main()
