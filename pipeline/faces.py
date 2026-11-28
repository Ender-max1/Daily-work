"""Procedural face textures for block avatars (PIL). Each expression is a 256x256 RGBA PNG."""
from PIL import Image, ImageDraw
import os

EXPRS = ["neutral", "smile", "grin", "worried", "scared", "surprised", "angry",
         "sus", "sad", "blink", "talk", "sleepy"]


def _c8(c):
    c = list(c)
    if all(isinstance(v, float) and v <= 1.0 for v in c):
        c = [int(v * 255) for v in c]
    return tuple(int(v) for v in c)


def draw_face(expr, style=None, path=None):
    style = dict(style or {})
    for k in ("ink", "mustache_col"):
        if k in style:
            style[k] = _c8(style[k])
    S = 512
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ink = tuple(style.get("ink", (25, 20, 20))) + (255,)
    glow = style.get("glow")  # glowing eyes (shadow creature)
    eye_col = (255, 255, 240, 255) if glow else ink
    ey = 215
    ex = [175, 337]
    w, h = 44, 64
    if expr in ("surprised", "scared"):
        w, h = 54, 78
    if expr == "sleepy":
        h = 22
    lash = style.get("lashes", False)
    for i, x in enumerate(ex):
        if expr == "blink":
            d.rounded_rectangle([x - w, ey - 6, x + w, ey + 8], 6, fill=eye_col)
            continue
        if expr == "sus":
            d.ellipse([x - w, ey - h // 3, x + w, ey + h // 3], fill=(255, 255, 255, 255))
            d.ellipse([x + 4, ey - h // 3, x + w - 2, ey + h // 3], fill=ink)
            d.line([x - w - 6, ey - h // 3 - 14, x + w + 6, ey - h // 3 - 6], fill=ink, width=12)
            continue
        d.ellipse([x - w // 2 - 6, ey - h // 2, x + w // 2 + 6, ey + h // 2], fill=eye_col)
        if not glow:
            d.ellipse([x - 4, ey - h // 2 + 10, x + 14, ey - h // 2 + 28], fill=(255, 255, 255, 255))
        if lash:
            side = -1 if i == 0 else 1
            d.line([x + side * 30, ey - h // 2 + 6, x + side * 52, ey - h // 2 - 12], fill=ink, width=10)
    # brows
    if expr in ("angry",):
        d.line([ex[0] - 50, ey - 80, ex[0] + 40, ey - 50], fill=ink, width=16)
        d.line([ex[1] + 50, ey - 80, ex[1] - 40, ey - 50], fill=ink, width=16)
    if expr in ("worried", "scared", "sad"):
        d.line([ex[0] - 50, ey - 55, ex[0] + 40, ey - 85], fill=ink, width=14)
        d.line([ex[1] + 50, ey - 55, ex[1] - 40, ey - 85], fill=ink, width=14)
    if expr == "surprised":
        d.arc([ex[0] - 50, ey - 120, ex[0] + 50, ey - 50], 200, 340, fill=ink, width=14)
        d.arc([ex[1] - 50, ey - 120, ex[1] + 50, ey - 50], 200, 340, fill=ink, width=14)
    if style.get("glasses"):
        for x in ex:
            d.rounded_rectangle([x - 62, ey - 52, x + 62, ey + 52], 18, outline=(30, 30, 40, 255), width=12)
        d.line([ex[0] + 62, ey - 10, ex[1] - 62, ey - 10], fill=(30, 30, 40, 255), width=12)
    if style.get("mustache"):
        d.rounded_rectangle([170, 318, 342, 352], 16, fill=tuple(style.get("mustache_col", (90, 60, 40))) + (255,))
    if style.get("freckles") and not glow:
        for fx, fy in ((140, 300), (165, 312), (120, 315), (372, 300), (347, 312), (392, 315)):
            d.ellipse([fx - 6, fy - 6, fx + 6, fy + 6], fill=(170, 90, 60, 255))
    # mouth
    my = 365
    if glow:
        pass
    elif expr in ("smile",):
        d.arc([186, my - 70, 326, my + 20], 20, 160, fill=ink, width=16)
    elif expr == "grin":
        d.chord([176, my - 60, 336, my + 50], 0, 180, fill=ink)
        d.rectangle([196, my - 5, 316, my + 12], fill=(255, 255, 255, 255))
    elif expr in ("worried", "sad"):
        d.arc([196, my - 5, 316, my + 70], 200, 340, fill=ink, width=14)
    elif expr == "scared":
        d.rounded_rectangle([206, my - 30, 306, my + 40], 30, fill=ink)
    elif expr in ("surprised", "talk"):
        r = 34 if expr == "surprised" else 26
        d.ellipse([256 - r, my - r - 6, 256 + r, my + r], fill=ink)
    elif expr == "angry":
        d.line([200, my + 10, 312, my - 4], fill=ink, width=16)
    elif expr == "sus":
        d.line([215, my, 300, my - 8], fill=ink, width=14)
    else:  # neutral, blink, sleepy
        d.line([216, my, 296, my], fill=ink, width=14)
    im = im.resize((256, 256), Image.LANCZOS)
    if path:
        im.save(path)
    return im


def face_set(char_id, style, outdir):
    os.makedirs(outdir, exist_ok=True)
    out = {}
    for e in EXPRS:
        p = os.path.join(outdir, f"{char_id}_{e}.png")
        if not os.path.exists(p):
            draw_face(e, style, p)
        out[e] = p
    return out


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/faces"
    os.makedirs(out, exist_ok=True)
    sheet = Image.new("RGBA", (256 * 6, 512), (230, 190, 150, 255))
    for i, e in enumerate(EXPRS):
        im = draw_face(e, {"freckles": True})
        sheet.alpha_composite(im, ((i % 6) * 256, (i // 6) * 256))
    sheet.convert("RGB").save(os.path.join(out, "faces.jpg"))
