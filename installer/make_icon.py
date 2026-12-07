# -*- coding: utf-8 -*-
"""生成应用图标 mambo.ico（蓝底圆角 + 白色「曼」+ 声波）"""
import os
from PIL import Image, ImageDraw, ImageFont

SZ = 512
img = Image.new("RGBA", (SZ, SZ), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角矩形底：竖向渐变
mask = Image.new("L", (SZ, SZ), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, SZ - 1, SZ - 1], radius=112, fill=255)
grad = Image.new("RGBA", (SZ, SZ))
for y in range(SZ):
    t = y / (SZ - 1)
    r = int(79 + (68 - 79) * t)
    g = int(110 + (90 - 110) * t)
    b = int(247 + (225 - 247) * t)
    ImageDraw.Draw(grad).line([(0, y), (SZ, y)], fill=(r, g, b, 255))
img.paste(grad, (0, 0), mask)

font = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 300)
text = "曼"
box = d.textbbox((0, 0), text, font=font)
w, h = box[2] - box[0], box[3] - box[1]
d.text(((SZ - w) / 2 - box[0], (SZ - h) / 2 - box[1] - 34), text, font=font, fill=(255, 255, 255, 255))

# 底部声波
bars = [0.30, 0.52, 0.78, 0.52, 0.34]
bw, gap = 26, 16
total = len(bars) * bw + (len(bars) - 1) * gap
x0 = (SZ - total) / 2
base_y = SZ - 96
for i, hh in enumerate(bars):
    h2 = 74 * hh
    x = x0 + i * (bw + gap)
    d.rounded_rectangle([x, base_y - h2, x + bw, base_y + h2 * 0.2], radius=13,
                        fill=(255, 255, 255, 235))

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mambo.ico")
img.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon ->", out)
