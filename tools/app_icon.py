"""Ikon aplikasi (src/app/icon-256.png dan icon-512.png) dari docs/images/logo.svg.

Ikon ini dipasang --setup sebagai ikon aplikasi: .app di macOS, menu aplikasi di Linux, Start Menu/Desktop di
Windows. tools/build.py menyisipkannya ke claude-code-mini.py sebagai base64 (APP_ICON_256, APP_ICON_512).

    python tools/app_icon.py     # butuh rsvg-convert dan ImageMagick (magick); lalu jalankan python tools/build.py

Tanpa kedua alat itu, skrip memakai Chrome/Chromium headless + Pillow (hasilnya setara untuk logo sesederhana ini).

Logo digambar 824/1024 di tengah kanvas transparan (grid ikon macOS), jadi di Dock ukurannya sejajar dengan ikon
aplikasi lain.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "docs" / "images" / "logo.svg"
OUT = ROOT / "src" / "app"


def chrome() -> str:
    for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome") or "",
              shutil.which("chromium") or "", shutil.which("chromium-browser") or "", "/opt/pw-browsers/chromium"):
        if c and Path(c).is_file():
            return c
    return ""


def with_chrome() -> None:
    """Cadangan: Chrome headless menggambar SVG di latar transparan, Pillow menyusun kanvas dan mengecilkannya."""
    try:
        from PIL import Image
    except ImportError:
        sys.exit("butuh rsvg-convert + magick (macOS: brew install librsvg imagemagick), atau Chrome + Pillow")
    exe = chrome()
    if not exe:
        sys.exit("butuh rsvg-convert + magick (macOS: brew install librsvg imagemagick), atau Chrome + Pillow")
    with tempfile.TemporaryDirectory() as tmp:
        page, logo = Path(tmp) / "logo.html", Path(tmp) / "logo.png"
        page.write_text('<html><body style="margin:0;background:transparent">'
                        f'<img src="{SVG.as_uri()}" width="824" height="824" style="display:block"></body></html>', encoding="utf-8")
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--default-background-color=00000000", "--window-size=824,824", f"--screenshot={logo}", page.as_uri()],
                       check=True, capture_output=True, timeout=120)
        full = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        full.alpha_composite(Image.open(logo).convert("RGBA").crop((0, 0, 824, 824)), (100, 100))
        for size in (256, 512):
            dst = OUT / f"icon-{size}.png"
            full.resize((size, size), Image.LANCZOS).save(dst, optimize=True)
            print(f"✓ {dst.relative_to(ROOT)} ({dst.stat().st_size} byte)")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if not all(shutil.which(tool) for tool in ("rsvg-convert", "magick")):
        return with_chrome()
    with tempfile.TemporaryDirectory() as tmp:
        logo, full = Path(tmp) / "logo.png", Path(tmp) / "full.png"
        subprocess.run(["rsvg-convert", "-w", "824", "-h", "824", str(SVG), "-o", str(logo)], check=True)
        subprocess.run(["magick", "-size", "1024x1024", "xc:none", str(logo), "-geometry", "+100+100", "-composite",
                        str(full)], check=True)
        for size in (256, 512):
            dst = OUT / f"icon-{size}.png"
            subprocess.run(["magick", str(full), "-resize", f"{size}x{size}", "-strip", str(dst)], check=True)
            print(f"✓ {dst.relative_to(ROOT)} ({dst.stat().st_size} byte)")


if __name__ == "__main__":
    main()
