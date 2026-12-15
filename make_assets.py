"""
BumpBoard - artwork generator.  By Shivam / Alter Devs.

Paints the gold-on-black banner (1200x400) and logo (512x512) into ./assets.
The bot ships with the finished PNGs; run this only to restyle them:

    pip install Pillow
    python make_assets.py
"""

import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets")

BLACK = (9, 9, 11)
GOLD = (212, 175, 55)
GOLD_SOFT = (176, 142, 48)
GOLD_BRIGHT = (255, 226, 130)
METAL = [(0.0, (255, 238, 170)), (0.42, (226, 186, 72)), (0.55, (168, 124, 28)), (1.0, (238, 198, 86))]

FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation"]


def font(names, size):
    for d in FONT_DIRS:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()


SERIF = ["DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"]
SANS = ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]


# ------------------------------------------------------------------ helpers
def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(w, h, stops=METAL):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                d.line([(0, y), (w, y)], fill=lerp(c0, c1, (t - t0) / (t1 - t0 or 1)))
                break
    return img


def fill_gold(canvas, mask, stops=METAL):
    """Paint a metallic gold gradient through `mask` (fitted to the mask's bounding box)."""
    bbox = mask.getbbox()
    if not bbox:
        return
    g = vgrad(bbox[2] - bbox[0], bbox[3] - bbox[1], stops)
    canvas.paste(g, (bbox[0], bbox[1]), mask.crop(bbox))


def glow(canvas, mask, radius, color=GOLD, strength=0.55):
    blurred = mask.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: int(v * strength))
    layer = Image.new("RGB", canvas.size, color)
    canvas.paste(layer, (0, 0), blurred)


def spaced_mask(size, text, fnt, spacing, center):
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    widths = [fnt.getlength(c) for c in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = center[0] - total / 2
    for c, w in zip(text, widths):
        d.text((x, center[1]), c, font=fnt, fill=255, anchor="lm")
        x += w + spacing
    return mask


def crown_mask(size, cx, cy, w, h):
    """Crown silhouette centred on (cx, cy) fitting a w x h box."""
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    # design space: x 22..106, y 28..104
    def pt(x, y):
        return (cx - w / 2 + (x - 22) / 84 * w, cy - h / 2 + (y - 28) / 76 * h)

    body = [(28, 92), (22, 44), (46, 66), (64, 34), (82, 66), (106, 44), (100, 92)]
    d.polygon([pt(*p) for p in body], fill=255)
    d.rectangle([pt(27, 96), pt(101, 104)], fill=255)
    r = w * 0.045
    for x, y in [(22, 40), (64, 29), (106, 40)]:
        px, py = pt(x, y)
        d.ellipse([px - r, py - r, px + r, py + r], fill=255)
    return mask


def diamond(d, x, y, r, fill):
    d.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], fill=fill)


def backdrop(w, h, seed=7):
    img = Image.new("RGB", (w, h), BLACK)
    # warm radial glow
    glow_mask = Image.new("L", (w, h), 0)
    gd = ImageDraw.Draw(glow_mask)
    gd.ellipse([w * 0.18, h * 0.05, w * 0.82, h * 0.95], fill=255)
    glow_mask = glow_mask.filter(ImageFilter.GaussianBlur(min(w, h) * 0.22)).point(lambda v: int(v * 0.30))
    img.paste(Image.new("RGB", (w, h), (96, 70, 14)), (0, 0), glow_mask)
    # gold dust
    rnd = random.Random(seed)
    dust = Image.new("L", (w, h), 0)
    dd = ImageDraw.Draw(dust)
    for _ in range(int(w * h / 3500)):
        x, y = rnd.randrange(w), rnd.randrange(h)
        r = rnd.choice([1, 1, 1, 2, 2, 3])
        dd.ellipse([x - r, y - r, x + r, y + r], fill=rnd.randrange(60, 190))
    dust = dust.filter(ImageFilter.GaussianBlur(0.8))
    img.paste(Image.new("RGB", (w, h), GOLD), (0, 0), dust.point(lambda v: int(v * 0.55)))
    return img


# ------------------------------------------------------------------- banner
def make_banner():
    S = 2
    W, H = 1200 * S, 400 * S
    img = backdrop(W, H)
    d = ImageDraw.Draw(img)

    # frame: double line + corner diamonds
    for inset, width, col in [(22 * S, 2 * S, GOLD), (34 * S, 1 * S, GOLD_SOFT)]:
        d.rectangle([inset, inset, W - inset, H - inset], outline=col, width=width)
    for x, y in [(22, 22), (1178, 22), (22, 378), (1178, 378)]:
        diamond(d, x * S, y * S, 9 * S, GOLD)
        diamond(d, x * S, y * S, 4 * S, BLACK)

    # crown
    crown = crown_mask((W, H), W / 2, 104 * S, 92 * S, 76 * S)
    glow(img, crown, 14 * S, strength=0.7)
    fill_gold(img, crown)

    # title
    title = spaced_mask((W, H), "BUMPBOARD", font(SERIF, 112 * S), 16 * S, (W / 2, 212 * S))
    glow(img, title, 18 * S, strength=0.6)
    fill_gold(img, title)

    # divider with centre diamond
    y = 282 * S
    d.line([(250 * S, y), (570 * S, y)], fill=GOLD_SOFT, width=2 * S)
    d.line([(630 * S, y), (950 * S, y)], fill=GOLD_SOFT, width=2 * S)
    diamond(d, W // 2, y, 9 * S, GOLD)
    diamond(d, W // 2, y, 4 * S, BLACK)
    for dx in (-24, 24):
        diamond(d, W // 2 + dx * S, y, 4 * S, GOLD_SOFT)

    # subtitle + byline
    sub = spaced_mask((W, H), "SERVER LISTING  &  BUMP NETWORK", font(SANS, 24 * S), 9 * S, (W / 2, 316 * S))
    fill_gold(img, sub, [(0, GOLD_BRIGHT), (1, GOLD)])
    by = spaced_mask((W, H), "BY  SHIVAM  /  ALTER DEVS", font(SANS, 19 * S), 12 * S, (W / 2, 350 * S))
    fill_gold(img, by, [(0, GOLD_BRIGHT), (1, GOLD)])

    img = img.resize((1200, 400), Image.LANCZOS)
    img.save(os.path.join(OUT, "banner.png"), optimize=True)


# --------------------------------------------------------------------- logo
def make_logo():
    S = 2
    N = 512 * S
    img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    base = backdrop(N, N, seed=11).convert("RGBA")

    disc = Image.new("L", (N, N), 0)
    dd = ImageDraw.Draw(disc)
    pad = 8 * S
    dd.ellipse([pad, pad, N - pad, N - pad], fill=255)
    img.paste(base, (0, 0), disc)

    # rings
    d = ImageDraw.Draw(img)
    ring = Image.new("L", (N, N), 0)
    rd = ImageDraw.Draw(ring)
    rd.ellipse([pad, pad, N - pad, N - pad], fill=255)
    rd.ellipse([pad + 14 * S, pad + 14 * S, N - pad - 14 * S, N - pad - 14 * S], fill=0)
    rgb = img.convert("RGB")
    fill_gold(rgb, ring)
    thin = Image.new("L", (N, N), 0)
    td = ImageDraw.Draw(thin)
    td.ellipse([pad + 28 * S, pad + 28 * S, N - pad - 28 * S, N - pad - 28 * S], outline=255, width=2 * S)
    fill_gold(rgb, thin, [(0, GOLD_SOFT), (1, GOLD_SOFT)])

    # crown + monogram
    crown = crown_mask((N, N), N / 2, 138 * S, 112 * S, 92 * S)
    glow(rgb, crown, 10 * S, strength=0.7)
    fill_gold(rgb, crown)

    b = Image.new("L", (N, N), 0)
    ImageDraw.Draw(b).text((N / 2, 292 * S), "B", font=font(SERIF, 250 * S), fill=255, anchor="mm")
    glow(rgb, b, 14 * S, strength=0.5)
    fill_gold(rgb, b)

    tag = spaced_mask((N, N), "ALTER DEVS", font(SANS, 24 * S), 9 * S, (N / 2, 424 * S))
    fill_gold(rgb, tag, [(0, GOLD_BRIGHT), (1, GOLD)])

    out = rgb.convert("RGBA")
    out.putalpha(disc)
    out = out.resize((512, 512), Image.LANCZOS)
    out.save(os.path.join(OUT, "logo.png"), optimize=True)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    make_banner()
    make_logo()
    print("wrote assets/banner.png and assets/logo.png")
