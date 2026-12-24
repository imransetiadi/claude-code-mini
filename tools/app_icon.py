"""The app icons in src/app/, from docs/images/logo.svg and logo-small.svg (tools/logo.py).

    python tools/app_icon.py     # needs Chrome or Chromium, and Pillow; then run python tools/build.py

icon-256.png and icon-512.png are drawn at 824/1024 in the middle of a clear canvas (the grid of macOS icons), so that in the Dock
they are as big as other icons. The small ones for Windows (title bar, taskbar, Start menu) fill their square and, up to 32 px,
have the drawing with less detail. tools/build.py puts them all into claude-code-mini.py as base64 (APP_ICONS), and icon.ico
is for the installer of the desktop app.
"""
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGES, OUT = ROOT / "docs" / "images", ROOT / "src" / "app"
SMALL = (16, 20, 24, 32, 48)


def chrome() -> str:
    for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome") or "",
              shutil.which("chromium") or "", shutil.which("chromium-browser") or "", "/opt/pw-browsers/chromium"):
        if c and Path(c).is_file():
            return c
    sys.exit("needs Chrome or Chromium")


def ico(pictures: dict[int, bytes]) -> bytes:
    """An .ico file with these PNGs (Windows Vista and newer)."""
    at, head, body = 6 + 16 * len(pictures), struct.pack("<HHH", 0, 1, len(pictures)), b""
    for size, png in pictures.items():
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), at + len(body))
        body += png
    return head + body


def main() -> None:
    try:
        from PIL import Image
    except ImportError:
        sys.exit("needs Pillow: pip install pillow")

    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        def drawn(name: str, size: int) -> Image.Image:
            page, png = Path(tmp) / "logo.html", Path(tmp) / f"{name}-{size}.png"
            page.write_text('<html><body style="margin:0;background:transparent">'
                            f'<img src="{(IMAGES / name).as_uri()}" width="{size}" height="{size}" style="display:block"></body></html>', encoding="utf-8")
            subprocess.run([chrome(), "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1",
                            "--default-background-color=00000000", f"--window-size={size},{max(size, 600)}", f"--screenshot={png}", page.as_uri()],
                           check=True, capture_output=True, timeout=120)
            return Image.open(png).convert("RGBA").crop((0, 0, size, size))

        full = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        full.alpha_composite(drawn("logo.svg", 824), (100, 100))
        big, small = drawn("logo.svg", 960), drawn("logo-small.svg", 960)
        pictures = {**{s: (small if s <= 32 else big) for s in SMALL}, 256: full, 512: full}
        for size, picture in pictures.items():
            dst = OUT / f"icon-{size}.png"
            picture.resize((size, size), Image.LANCZOS).save(dst, optimize=True)
            print(f"✓ {dst.relative_to(ROOT)} ({dst.stat().st_size} bytes)")
    (OUT / "icon.ico").write_bytes(ico({s: (OUT / f"icon-{s}.png").read_bytes() for s in (*SMALL, 256)}))
    print("✓ src/app/icon.ico")


if __name__ == "__main__":
    main()
