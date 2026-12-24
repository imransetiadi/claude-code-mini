"""The CodeBoy logo: a kid with a snapback, whose eyes are a terminal prompt: >_

Bold and flat: a steel-blue cap with a red brim, a face that tapers a little to a wide round chin, no light effects and no thin
lines. The kid looks a little to the right, and no line is mirrored or quite straight, so that the drawing doesn't look stiff.
Two drawings: the small one (up to 32 px) has no seams and a bigger face, so that the prompt can still be read at 16 px.

One source for every copy. This script writes docs/images/logo.svg and logo-small.svg, and replaces the logo inside
src/gui/page.html (favicon and the mark in the top bar), src/gui/app/05_sidebar.js (empty page), src/80_gui_render.py (sign-in
page) and desktop/start/index.html (the first start of the app with its own window).

    python tools/logo.py            # write them all, then python tools/app_icon.py and python tools/build.py
    python tools/logo.py --preview  # write /tmp/codeboy-logo.html (every size, light and dark)
"""
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INK, FACE, SHADE, RED, DARK_RED, SEAM = "#0B1F42", "#F4F8FF", "#0E3A86", "#EE2A3A", "#A50F23", "#17419A"
CROWN = "M90 228C86 142 150 80 244 80C338 80 396 140 398 222C398 236 396 246 392 256C300 270 190 270 104 260C95 252 91 242 90 228Z"
BRIM = "M170 250C236 226 350 222 426 236C466 244 490 262 488 275C486 288 462 290 436 285C372 275 304 288 246 283C212 280 188 266 170 250Z"
HEAD = "M106 228C92 268 90 318 97 352C111 426 174 487 246 487C318 487 377 426 391 352C397 318 396 268 384 228Z"
SMALL_HEAD = "M88 190C72 240 66 300 72 344C85 424 152 492 240 492C328 492 393 424 406 344C411 300 406 240 392 190Z"
PROMPT = "M162 326C194 334 218 348 232 365C217 384 195 398 166 407M280 405C299 408 318 407 334 403"
SMALL_PROMPT = "M136 288L214 344L136 400M258 406H336"


def gradient(name: str, line: tuple, *stops: tuple) -> str:
    """line: x1, y1, x2, y2, or cx, cy, r for a round one. stops: (offset, color) or (offset, color, opacity)."""
    kind, names = ("radial", ("cx", "cy", "r")) if len(line) == 3 else ("linear", ("x1", "y1", "x2", "y2"))
    return (f'<{kind}Gradient id="{name}" gradientUnits="userSpaceOnUse" ' + " ".join(f'{k}="{v}"' for k, v in zip(names, line, strict=True)) + ">"
            + "".join(f'<stop offset="{at}" stop-color="{color}"' + (f' stop-opacity="{see[0]}"' if see else "") + "/>" for at, color, *see in stops)
            + f"</{kind}Gradient>")


def box(small: bool = False) -> str:
    """The viewBox around mark()."""
    return "20 6 494 494" if small else "66 40 456 456"


def mark(ids: str, small: bool = False, themed: bool = False) -> str:
    """What goes into <svg viewBox=box(small)>. ids: a prefix, because the ids of gradients count for the whole page.
    themed: the face has a color that shows on the page's theme (.lf in style.css)."""
    blue = f"{ids}b"
    defs = gradient(blue, (0, 80, 0, 264), ("0", "#3F86EE"), ("1", "#1F57C6"))  # soft and even: volume, not a reflection
    face = 'class="lf"' if themed else f'fill="{FACE}"'
    line = 'fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width'
    visor = 'stroke-width="18" stroke-linejoin="round" d="' + BRIM + '"/>'
    cap = '<path fill="' + RED + '" d="M218 88C217 64 232 57 248 58C265 59 277 67 275 88Z"/>' + f'<path fill="url(#{blue})" d="{CROWN}"/>'
    if small:
        return (f'<defs>{defs}</defs><path {face} d="{SMALL_HEAD}"/><path {line}="50" stroke="{INK}" d="{SMALL_PROMPT}"/>'
                f'<g transform="translate(-20 -50) scale(1.05)">{cap}<path fill="{RED}" stroke="{RED}" {visor}</g>')
    return (f'<defs>{defs}<clipPath id="{ids}h"><path d="{HEAD}"/></clipPath></defs><path {face} d="{HEAD}"/>'
            f'<g clip-path="url(#{ids}h)" fill="{SHADE}" opacity=".18"><path d="M80 220H400V262C300 278 190 278 80 264Z"/><path transform="translate(-6 20)" d="{BRIM}"/></g>'  # shadow
            f'<path {line}="42" stroke="{INK}" d="{PROMPT}"/>'
            f'<g transform="translate(0 -14)">{cap}<path {line}="11" stroke="{SEAM}" d="M184 250C184 170 204 114 247 84C312 114 346 164 350 240"/>'
            f'<path transform="translate(1 15)" fill="{DARK_RED}" stroke="{DARK_RED}" {visor}<path fill="{RED}" stroke="{RED}" {visor}</g>')


def tile(small: bool = False, ids: str = "i") -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="CodeBoy"><defs>'
            + gradient(ids + "t", (0, 0, 282, 512), ("0", "#1E4585"), (".55", "#0F2856"), ("1", "#081631")) + "</defs>"
            f'<rect width="512" height="512" rx="116" fill="url(#{ids}t)"/>'
            f'<g transform="{"translate(-6 -2)" if small else "translate(-39 -14) scale(1.01)"}">{mark(ids, small)}</g></svg>')


def favicon() -> str:
    return "data:image/svg+xml," + urllib.parse.quote(tile(small=True), safe="/:=',")


def sub(path: Path, pattern: str, new: str) -> None:
    s = path.read_text(encoding="utf-8")
    out, n = re.subn(pattern, lambda _: new, s, count=1, flags=re.S)
    if n != 1:
        sys.exit(f"{path}: there is no logo ({pattern[:40]})")
    path.write_text(out, encoding="utf-8", newline="\n")


def preview() -> None:
    rows, n = [], 0
    for bg, face in (("#02040C", "#F1F7FF"), ("#FFFFFF", "#C6DBF4")):
        cells = ""
        for size in (16, 20, 24, 32, 48, 64, 128):
            n += 1
            cells += f'<svg viewBox="{box(size <= 32)}" width="{size}" height="{size}">{mark(f"p{n}", size <= 32, themed=True)}</svg>'
        for size in (16, 24, 32, 48, 128):
            n += 1
            cells += tile(size <= 32, f"p{n}").replace("<svg ", f'<svg width="{size}" height="{size}" ', 1)
        rows.append(f'<div style="background:{bg};--f:{face}">{cells}</div>')
    Path("/tmp/codeboy-logo.html").write_text(
        '<!doctype html><meta charset="utf-8"><style>body{margin:0}div{padding:24px;display:flex;gap:24px;align-items:center}'
        f'.lf{{fill:var(--f)}}</style>{"".join(rows)}', encoding="utf-8")
    print("/tmp/codeboy-logo.html")


def main() -> None:
    if "--preview" in sys.argv:
        return preview()
    for name, small in (("logo.svg", False), ("logo-small.svg", True)):
        (ROOT / "docs/images" / name).write_text(tile(small) + "\n", encoding="utf-8", newline="\n")
    page = ROOT / "src/gui/page.html"
    sub(page, r'<link rel="icon" href="data:image/svg\+xml,[^"]*">', f'<link rel="icon" href="{favicon()}">')
    sub(page, r'(<div class="brand">)<svg class="logo" viewBox="[^"]*" aria-hidden="true">.*?</svg>',
        f'<div class="brand"><svg class="logo" viewBox="{box(small=True)}" aria-hidden="true">' + mark("ls", small=True, themed=True) + "</svg>")
    sub(ROOT / "src/gui/app/05_sidebar.js", r"const LOGO = '<svg class=\"logo\" viewBox=\"[^\"]*\" aria-hidden=\"true\">.*?</svg>';",
        f"const LOGO = '<svg class=\"logo\" viewBox=\"{box()}\" aria-hidden=\"true\">" + mark("lb", themed=True) + "</svg>';")
    login = f'<svg viewBox="{box(small=True)}" width="28" height="28" aria-hidden="true" style="vertical-align:-7px;margin-right:8px">'
    sub(ROOT / "src/80_gui_render.py", r'<svg viewBox="[^"]*" width="\d+" height="\d+" aria-hidden="true" style="[^"]*">.*?</svg>',
        login + mark("ll", small=True) + "</svg>")
    sub(ROOT / "desktop/start/index.html", r'<svg class="logo" viewBox="[^"]*" aria-hidden="true">.*?</svg>',
        f'<svg class="logo" viewBox="{box()}" aria-hidden="true">' + mark("ls", themed=True) + "</svg>")
    print("✓ docs/images/logo.svg, docs/images/logo-small.svg, src/gui/page.html, src/gui/app/05_sidebar.js, src/80_gui_render.py, desktop/start/index.html")


if __name__ == "__main__":
    main()
