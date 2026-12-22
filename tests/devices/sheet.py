"""Prints the screenshots of a folder as small contact sheets, base64 in the log: sheet.py <folder> <prefix> [columns] [width]"""
import base64, io, sys
from pathlib import Path
from PIL import Image, ImageDraw
folder, prefix = Path(sys.argv[1]), sys.argv[2]; cols, width = int((sys.argv[3:] or [7])[0]), int((sys.argv[4:] or [270])[0])
files = sorted(folder.glob(prefix + "*.png"))
for k in range(0, len(files), cols * 2):
    ims = []
    for f in files[k:k + cols * 2]:
        im = Image.open(f).convert("RGB"); im = im.resize((width, round(im.height * width / im.width))); ImageDraw.Draw(im).text((4, 2), f.stem, fill=(255, 60, 60)); ims.append(im)
    rows = [ims[i:i + cols] for i in range(0, len(ims), cols)]; H = [max(i.height for i in r) for r in rows]
    out = Image.new("RGB", (cols * width, sum(H)))
    for r, y in zip(rows, [sum(H[:n]) for n in range(len(H))], strict=True):
        for n, im in enumerate(r): out.paste(im, (n * width, y))
    b = io.BytesIO(); out.save(b, "JPEG", quality=62); d = base64.b64encode(b.getvalue()).decode()
    print(f"SHEET-BEGIN {prefix}{k // (cols * 2)}")
    for i in range(0, len(d), 6000): print("SHEET " + d[i:i + 6000])
    print("SHEET-END", flush=True)
