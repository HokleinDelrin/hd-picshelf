"""生成应用图标 assets/app.ico（多尺寸）。

    python tools/gen_icon.py
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "app.ico")

BG = (28, 31, 38, 255)
CARD = [(74, 158, 255, 255), (240, 160, 32, 255), (121, 208, 166, 255)]


def draw_icon(size: int) -> Image.Image:
    s = 1024
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(s * 0.045)
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=int(s * 0.20), fill=BG)

    # 三张叠着的「照片」
    w, h = int(s * 0.50), int(s * 0.38)
    xs = [int(s * 0.16), int(s * 0.26), int(s * 0.36)]
    ys = [int(s * 0.44), int(s * 0.36), int(s * 0.28)]
    for i in range(3):
        x, y = xs[i], ys[i]
        d.rounded_rectangle([x, y, x + w, y + h], radius=int(s * 0.05),
                            fill=CARD[i], outline=(12, 14, 18, 255), width=max(2, s // 100))
        # 一张「山 + 太阳」的小画
        cx, cy = x + w // 2, y + h // 2
        d.ellipse([x + w * 0.62, y + h * 0.16, x + w * 0.80, y + h * 0.36],
                  fill=(255, 255, 255, 210))
        d.polygon([(x + int(w * 0.10), y + h - int(h * 0.12)),
                   (x + int(w * 0.42), y + int(h * 0.40)),
                   (x + int(w * 0.70), y + h - int(h * 0.12))],
                  fill=(255, 255, 255, 190))

    if size != s:
        im = im.resize((size, size), Image.LANCZOS)
    return im


def main() -> int:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    base = draw_icon(1024)
    base.save(OUT, format="ICO",
              sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    png = os.path.splitext(OUT)[0] + ".png"
    base.resize((256, 256), Image.LANCZOS).save(png)
    print("ok", OUT, os.path.getsize(OUT), "bytes")
    print("png", png)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
