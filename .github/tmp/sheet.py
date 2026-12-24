"""Temporary: the pictures of a test run as one small sheet, in the log."""
import base64, io, sys
from pathlib import Path
from PIL import Image, ImageDraw
for folder in sorted({p.parent for p in Path(sys.argv[1]).rglob("pictures-*/*.png")}):
    files = sorted(folder.glob("*.png"))
    files = [f for i, f in enumerate(files) if "newer" not in f.name or i < 2]
    w, h, n = 520, 372, 3
    sheet = Image.new("RGB", (w * n, h * -(-len(files) // n)), "#888")
    for i, f in enumerate(files):
        im = Image.open(f).convert("RGB"); im.thumbnail((w - 8, h - 22))
        sheet.paste(im, (i % n * w + 4, i // n * h + 18)); ImageDraw.Draw(sheet).text((i % n * w + 4, i // n * h + 3), f.name, fill="white")
    b = io.BytesIO(); sheet.save(b, "JPEG", quality=62)
    data = base64.b64encode(b.getvalue()).decode()
    print(f"SHEET-BEGIN {folder.parent.name}-{folder.name}")
    for i in range(0, len(data), 4000): print("SHEET " + data[i:i + 4000])
    print("SHEET-END", flush=True)
