"""Ikon aplikasi (src/app/icon-256.png dan icon-512.png) dari docs/images/logo.svg.

Ikon ini dipasang --setup sebagai ikon aplikasi: .app di macOS, menu aplikasi di Linux, Start Menu/Desktop di
Windows. tools/build.py menyisipkannya ke claude-code-mini.py sebagai base64 (APP_ICON_256, APP_ICON_512).

    python tools/app_icon.py     # butuh rsvg-convert dan ImageMagick (magick); lalu jalankan python tools/build.py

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


def main() -> None:
    for tool in ("rsvg-convert", "magick"):
        if not shutil.which(tool):
            sys.exit(f"butuh {tool} (macOS: brew install librsvg imagemagick)")
    OUT.mkdir(parents=True, exist_ok=True)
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
