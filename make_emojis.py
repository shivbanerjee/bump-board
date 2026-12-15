"""
Generates the BumpBoard gold-on-black emoji set into ./emojis (128x128 PNG).

Run only if you want to re-generate or tweak them:
    pip install Pillow
    python make_emojis.py

The bot uploads these automatically as *application emoji* on startup.
"""

import math
import os

from PIL import Image, ImageDraw, ImageFont

S = 128          # final size
K = 4            # supersampling factor
W = S * K

GOLD_LIGHT = (255, 226, 130)
GOLD = (212, 175, 55)
GOLD_DARK = (140, 104, 22)
BLACK = (12, 12, 14)
BLACK_SOFT = (30, 28, 24)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "emojis")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def gold_gradient(size):
    """Diagonal gold gradient image."""
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size)
            if t < 0.5:
                u = t / 0.5
                c = tuple(int(GOLD_LIGHT[i] + (GOLD[i] - GOLD_LIGHT[i]) * u) for i in range(3))
            else:
                u = (t - 0.5) / 0.5
                c = tuple(int(GOLD[i] + (GOLD_DARK[i] - GOLD[i]) * u) for i in range(3))
            px[x, y] = c
    return img


GRAD = gold_gradient(W)


def base():
    """Black disc with a gold ring."""
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = 4 * K
    # soft dark body
    d.ellipse([pad, pad, W - pad, W - pad], fill=BLACK)
    # inner subtle highlight
    d.ellipse([pad + 10 * K, pad + 10 * K, W - pad - 10 * K, W - pad - 10 * K], fill=BLACK_SOFT)
    d.ellipse([pad + 12 * K, pad + 12 * K, W - pad - 12 * K, W - pad - 12 * K], fill=BLACK)
    # gold ring
    ring = Image.new("L", (W, W), 0)
    rd = ImageDraw.Draw(ring)
    rd.ellipse([pad, pad, W - pad, W - pad], fill=255)
    rd.ellipse([pad + 6 * K, pad + 6 * K, W - pad - 6 * K, W - pad - 6 * K], fill=0)
    img.paste(GRAD, (0, 0), ring)
    return img


def glyph_layer(draw_fn):
    """Draw white-on-black mask using draw_fn, return L mask."""
    mask = Image.new("L", (W, W), 0)
    d = ImageDraw.Draw(mask)
    draw_fn(d)
    return mask


def finish(img, mask):
    img.paste(GRAD, (0, 0), mask)
    return img.resize((S, S), Image.LANCZOS)


def p(x, y):
    """Coordinates in 0..128 space -> supersampled."""
    return (x * K, y * K)


def poly(d, pts, fill=255):
    d.polygon([p(x, y) for x, y in pts], fill=fill)


# ---------------------------------------------------------------- glyphs
def g_help(d):
    f = ImageFont.truetype(FONT, 76 * K)
    d.text(p(64, 66), "?", font=f, fill=255, anchor="mm")


def g_bump(d):
    poly(d, [(64, 28), (94, 62), (74, 62), (74, 96), (54, 96), (54, 62), (34, 62)])


def g_setup(d):
    cx, cy = 64, 64
    teeth = 8
    pts = []
    for i in range(teeth * 2):
        ang = math.pi * i / teeth
        r = 36 if i % 2 == 0 else 28
        # square-ish teeth
        for da in (-0.13, 0.13):
            a = ang + da * (1 if i % 2 == 0 else 1)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    poly(d, pts)
    d.ellipse([p(cx - 27, cy - 27), p(cx + 27, cy + 27)], fill=255)
    d.ellipse([p(cx - 12, cy - 12), p(cx + 12, cy + 12)], fill=0)


def g_browse(d):
    d.ellipse([p(30, 30), p(80, 80)], fill=255)
    d.ellipse([p(40, 40), p(70, 70)], fill=0)
    poly(d, [(72, 78), (80, 70), (100, 90), (92, 98)])


def g_stats(d):
    d.rounded_rectangle([p(32, 70), p(50, 98)], radius=3 * K, fill=255)
    d.rounded_rectangle([p(55, 50), p(73, 98)], radius=3 * K, fill=255)
    d.rounded_rectangle([p(78, 30), p(96, 98)], radius=3 * K, fill=255)


def g_reminder(d):
    # bell
    d.pieslice([p(34, 28), p(94, 88)], 180, 360, fill=255)
    poly(d, [(34, 58), (94, 58), (100, 84), (28, 84)])
    d.ellipse([p(55, 84), p(73, 100)], fill=255)
    d.ellipse([p(58, 20), p(70, 32)], fill=255)


def g_report(d):
    d.rectangle([p(36, 28), p(42, 100)], fill=255)
    poly(d, [(42, 30), (96, 30), (84, 48), (96, 66), (42, 66)])


def g_unlist(d):
    w = 12
    poly(d, [(34, 34 + w), (34 + w, 34), (94, 94 - w), (94 - w, 94)])
    poly(d, [(94, 34 + w), (94 - w, 34), (34, 94 - w), (34 + w, 94)])


def g_crown(d):
    poly(d, [(28, 92), (22, 42), (46, 64), (64, 32), (82, 64), (106, 42), (100, 92)])
    d.rectangle([p(28, 96), p(100, 104)], fill=255)


def g_star(d):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = 40 if i % 2 == 0 else 17
        pts.append((64 + r * math.cos(ang), 66 + r * math.sin(ang)))
    poly(d, pts)


def g_shield(d):
    poly(d, [(64, 26), (96, 38), (96, 66), (86, 86), (64, 102), (42, 86), (32, 66), (32, 38)])
    # check cut-out
    poly(d, [(48, 62), (56, 54), (62, 60), (78, 44), (86, 52), (62, 76)], fill=0)


def g_info(d):
    d.ellipse([p(56, 28), p(72, 44)], fill=255)
    d.rounded_rectangle([p(56, 52), p(72, 98)], radius=4 * K, fill=255)


def g_dot(d):
    d.ellipse([p(50, 50), p(78, 78)], fill=255)


GLYPHS = {
    "bb_help": g_help,
    "bb_bump": g_bump,
    "bb_setup": g_setup,
    "bb_browse": g_browse,
    "bb_stats": g_stats,
    "bb_reminder": g_reminder,
    "bb_report": g_report,
    "bb_unlist": g_unlist,
    "bb_crown": g_crown,
    "bb_star": g_star,
    "bb_shield": g_shield,
    "bb_info": g_info,
    "bb_dot": g_dot,
}


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, fn in GLYPHS.items():
        img = base()
        out = finish(img, glyph_layer(fn))
        out.save(os.path.join(OUT, f"{name}.png"), optimize=True)
        print("wrote", name)

    # contact sheet for quick preview
    names = list(GLYPHS)
    cols = 5
    rows = math.ceil(len(names) / cols)
    sheet = Image.new("RGBA", (cols * 140, rows * 140), (47, 49, 54, 255))
    for i, n in enumerate(names):
        im = Image.open(os.path.join(OUT, f"{n}.png"))
        sheet.paste(im, ((i % cols) * 140 + 6, (i // cols) * 140 + 6), im)
    sheet.save(os.path.join(os.path.dirname(OUT), "emoji_preview.png"))


if __name__ == "__main__":
    main()
