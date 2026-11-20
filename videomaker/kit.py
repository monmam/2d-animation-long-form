"""Drawing kit: original round-head puppet characters, lights, text — skia-python."""
import math, json, random
import numpy as np, skia, soundfile as sf

from config import W, H, FPS, FONT_DIR
import os
FONT_HAND = skia.Typeface.MakeFromFile(os.path.join(FONT_DIR, "CaveatBrush-Regular.ttf"))
FONT_LABEL = skia.Typeface.MakeFromFile(os.path.join(FONT_DIR, "Bangers-Regular.ttf"))
FONT_CAPTION = skia.Typeface.MakeFromName("Arial", skia.FontStyle.Bold())
OL = (20, 16, 26)
GOLD = (255, 196, 61)
RED = (214, 32, 39)


def motion_pose(track, seconds):
    """Interpolate a local transform in pixels, degrees and uniform scale."""
    progress = max(0.0, min(1.0, (seconds - track.get("start", 0)) / track["duration"]))
    eased = progress * progress * (3 - 2 * progress)
    return tuple(a + (b - a) * eased for a, b in zip(track["from"], track["to"]))


def begin_prop(c, spec, name, seconds, pivot_x, pivot_y):
    """Save canvas and animate a named prop around its world-space pivot."""
    c.save()
    track = (spec.get("prop_motion") or {}).get(name)
    if track is None:
        return
    dx, dy, angle, scale = motion_pose(track, seconds)
    c.translate(pivot_x + dx, pivot_y + dy)
    c.rotate(angle)
    c.scale(scale, scale)
    c.translate(-pivot_x, -pivot_y)


def C(rgb, a=255):
    if len(rgb) > 3: a = rgb[3]   # (r, g, b, alpha) tuples keep their own alpha
    return skia.Color(int(rgb[0]), int(rgb[1]), int(rgb[2]), int(a))


def hx(h, a=255):
    h = ''.join(h.split()).lstrip('#'); return C((int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)), a)


def P(color=None, stroke=0, aa=True, blend=None, blur=0, shader=None, alpha=None):
    p = skia.Paint(AntiAlias=aa)
    if color is not None: p.setColor(color)
    if shader is not None: p.setShader(shader)
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style); p.setStrokeWidth(stroke)
        p.setStrokeCap(skia.Paint.kRound_Cap); p.setStrokeJoin(skia.Paint.kRound_Join)
    if blend: p.setBlendMode(blend)
    if blur: p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    if alpha is not None: p.setAlphaf(alpha)
    return p


def fill_outline(c, path, fill, width=6, ol=OL):
    c.drawPath(path, fill if isinstance(fill, skia.Paint) else P(fill))
    c.drawPath(path, P(C(ol), stroke=width))


def radial(cx, cy, r, colors, pos=None):
    return skia.GradientShader.MakeRadial(center=(cx, cy), radius=r, colors=colors, positions=pos)


def linear(x0, y0, x1, y1, colors, pos=None):
    return skia.GradientShader.MakeLinear(points=[(x0, y0), (x1, y1)], colors=colors, positions=pos)


def light_pool(c, x, y, r, rgb, a=120):
    c.drawCircle(x, y, r, P(shader=radial(x, y, r, [C(rgb, a), C(rgb, a * 0.35), C(rgb, 0)], [0, .45, 1]),
                             blend=skia.BlendMode.kPlus))


def glow_circle(c, x, y, r, rgb, a=255, spread=3.0):
    c.drawCircle(x, y, r * spread, P(shader=radial(x, y, r * spread, [C(rgb, a * .55), C(rgb, 0)]), blend=skia.BlendMode.kPlus))
    c.drawCircle(x, y, r, P(C(rgb, a)))


def cone(c, x, y, top_w, bot_w, length, rgb, a=90):
    p = skia.Path(); p.moveTo(x - top_w / 2, y); p.lineTo(x + top_w / 2, y)
    p.lineTo(x + bot_w / 2, y + length); p.lineTo(x - bot_w / 2, y + length); p.close()
    c.drawPath(p, P(shader=linear(x, y, x, y + length, [C(rgb, a), C(rgb, a * .4), C(rgb, 0)], [0, .6, 1]),
                    blend=skia.BlendMode.kPlus, blur=18))


def vignette(c, strength=0.7):
    c.drawRect(skia.Rect(0, 0, W, H), P(shader=radial(W / 2, H / 2, W * 0.72,
               [C((0, 0, 0), 0), C((0, 0, 0), 0), C((0, 0, 0), 255 * strength)], [0, .45, 1])))


def text(c, s, x, y, size, color, font=None, align='left', stroke=0, stroke_color=OL, alpha=1.0, skew=0):
    f = skia.Font(font or FONT_LABEL, size)
    w = f.measureText(s)
    if align == 'center': x -= w / 2
    elif align == 'right': x -= w
    if skew:
        c.save(); c.skew(skew, 0)
    if stroke:
        c.drawString(s, x, y, f, P(C(stroke_color, 255 * alpha), stroke=stroke))
    c.drawString(s, x, y, f, P(C(color, 255 * alpha)))
    if skew: c.restore()
    return w


def ease(u):
    u = min(max(u, 0), 1); return 0.5 - 0.5 * math.cos(math.pi * u)


def ease_out(u):
    u = min(max(u, 0), 1); return 1 - (1 - u) ** 3


def pop(u):
    """scale pop-in with overshoot: 0 -> 1.15 -> 1 over u in [0,1]"""
    if u <= 0: return 0.0
    if u >= 1: return 1.0
    if u < 0.6: return 1.15 * ease_out(u / 0.6)
    return 1.15 - 0.15 * ease((u - 0.6) / 0.4)


# ---------------- lip sync from audio ----------------
def mouth_track(wav, hold=3):
    s, sr = sf.read(wav)
    if s.ndim > 1: s = s.mean(1)
    hop = sr // FPS; n = len(s) // hop + 1
    rms = np.array([np.sqrt(np.mean(s[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(n)])
    m = rms.max(); out = []; cur = 'closed'; held = hold
    for v in rms:
        tgt = 'open' if v > .45 * m else 'mid' if v > .14 * m else 'closed'
        if tgt != cur and held >= hold: cur = tgt; held = 0
        held += 1; out.append(cur)
    out[-1] = 'closed'
    return out


# ---------------- characters ----------------
LUSTIG = dict(skin='#E9B48A', skin_dark='#B9805C', suit='#3B3F52', suit_hi='#555B73', shirt='#F3EEDF',
              tie='#B0182A', hair='lustig', moustache=True, glasses=False, hat=False)
BUYER = dict(skin='#EBB993', skin_dark='#BF8763', suit='#6B4A2E', suit_hi='#86603D', shirt='#F1E9D8',
             tie='#2E5C8A', bowtie=True, hair='bald', moustache=False, glasses=True, hat=False)


def draw_char(c, x, y, s, spec, mouth='closed', eyes='open', brow=0.0, arms=('down', 'down'), tilt=0.0,
              bob=0.0, sweat=0.0, rim=None, smile=True):
    """x,y = feet centre. s = scale (1 => ~460px tall). arms: 'down','gesture','up','present','hip'"""
    c.save(); c.translate(x, y - bob); c.scale(s, s)
    ol = 6.5
    # legs
    for dx in (-30, 30):
        c.drawLine(dx, -70, dx + (4 if dx > 0 else -4), 0, P(C(OL), stroke=9))
        sh = skia.Path(); sh.addOval(skia.Rect(dx - 22 + (6 if dx > 0 else -6), -14, dx + 22 + (6 if dx > 0 else -6), 6))
        fill_outline(c, sh, P(hx('#1A1620')), 4)
    # body (bean)
    body = skia.Path()
    body.moveTo(-70, -60); body.cubicTo(-92, -150, -78, -245, -40, -262)
    body.lineTo(40, -262); body.cubicTo(78, -245, 92, -150, 70, -60)
    body.cubicTo(40, -48, -40, -48, -70, -60); body.close()
    c.drawPath(body, P(shader=linear(-80, -260, 80, -60, [hx(spec['suit_hi']), hx(spec['suit'])])))
    # shirt V + tie
    v = skia.Path(); v.moveTo(-30, -262); v.lineTo(0, -185); v.lineTo(30, -262); v.close()
    c.drawPath(v, P(hx(spec['shirt'])))
    if spec.get('bowtie'):
        bt = skia.Path(); bt.moveTo(0, -245); bt.lineTo(-24, -258); bt.lineTo(-24, -232); bt.close()
        bt.moveTo(0, -245); bt.lineTo(24, -258); bt.lineTo(24, -232); bt.close()
        fill_outline(c, bt, hx(spec['tie']), 4)
    else:
        t = skia.Path(); t.moveTo(-9, -255); t.lineTo(9, -255); t.lineTo(13, -200); t.lineTo(0, -186); t.lineTo(-13, -200); t.close()
        fill_outline(c, t, hx(spec['tie']), 4)
    c.drawLine(-30, -262, 0, -185, P(C(OL), stroke=4)); c.drawLine(30, -262, 0, -185, P(C(OL), stroke=4))
    # body highlight arc
    hl = skia.Path(); hl.addArc(skia.Rect(-62, -250, 40, -80), 190, 70)
    c.drawPath(hl, P(C((255, 255, 255), 40), stroke=10))
    c.drawPath(body, P(C(OL), stroke=ol))
    # arms (rubber hose single line)
    poses = {'down': ((-74, -210), (-96, -150), (-88, -95)),
             'gesture': ((-74, -210), (-140, -200), (-165, -260)),
             'present': ((-74, -210), (-150, -190), (-210, -205)),
             'up': ((-74, -210), (-120, -280), (-110, -340)),
             'hip': ((-74, -210), (-125, -170), (-80, -130)),
             'chin': ((-74, -210), (-40, -170), (-20, -250))}
    for side, pose in ((-1, arms[0]), (1, arms[1])):
        (sx, sy), (cx_, cy_), (hx_, hy_) = poses[pose]
        a = skia.Path(); a.moveTo(sx * -side, sy); a.quadTo(cx_ * -side, cy_, hx_ * -side, hy_)
        # sign: poses defined for left side (negative x) -> mirror for right
        c.drawPath(a, P(C(OL), stroke=9))
        hand = skia.Path(); hand.addCircle(hx_ * -side, hy_, 15)
        fill_outline(c, hand, hx(spec['skin']), 4.5)
    # head
    c.save(); c.translate(0, -262); c.rotate(tilt); c.translate(0, -88)
    R = 96
    head = skia.Path(); head.addCircle(0, 0, R)
    c.drawPath(head, P(shader=radial(-30, -35, R * 1.35, [hx(spec['skin']), hx(spec['skin']), hx(spec['skin_dark'])], [0, .45, 1])))
    if rim:
        rp = skia.Path(); rp.addArc(skia.Rect(-R + 6, -R + 6, R - 6, R - 6), -60 if rim[0] > 0 else 150, 90)
        c.drawPath(rp, P(C(rim[1], 150), stroke=10, blur=4))
    c.drawPath(head, P(C(OL), stroke=ol))
    # hair
    hair = spec['hair']
    if hair == 'lustig':
        hp = skia.Path(); hp.moveTo(-R - 2, -5); hp.cubicTo(-R - 8, -R - 20, R + 8, -R - 25, R + 2, -10)
        hp.cubicTo(R - 20, -48, 30, -62, -10, -58); hp.cubicTo(-50, -55, -80, -40, -R - 2, -5); hp.close()
        fill_outline(c, hp, hx('#17151C'), 5)
        c.drawLine(-12, -86, 10, -60, P(C((255, 255, 255), 0), stroke=1))
        sh = skia.Path(); sh.addArc(skia.Rect(-60, -92, 50, -40), 200, 60); c.drawPath(sh, P(C((150, 160, 200), 160), stroke=6))
        c.drawLine(-15, -92, -5, -60, P(C((60, 60, 80)), stroke=3))  # side part
    elif hair == 'bald':
        for sx in (-1, 1):
            tf = skia.Path(); tf.moveTo(sx * 88, -10); tf.quadTo(sx * 112, 0, sx * 96, 30); tf.quadTo(sx * 106, 5, sx * 88, -10); tf.close()
            fill_outline(c, tf, hx('#6E4A30'), 4)
        c.drawCircle(-30, -55, 22, P(C((255, 255, 255), 60), blur=6))
    if spec.get('hat'):
        brim = skia.Path(); brim.addOval(skia.Rect(-R - 40, -R + 10, R + 40, -R + 45))
        crown = skia.Path(); crown.moveTo(-R + 15, -R + 28); crown.cubicTo(-R + 5, -R - 70, R - 5, -R - 70, R - 15, -R + 28); crown.close()
        fill_outline(c, crown, hx('#3A3A45'), 5)
        c.drawRect(skia.Rect(-R + 12, -R + 2, R - 12, -R + 24), P(hx('#151318')))
        fill_outline(c, brim, hx('#2C2C36'), 5)
        c.drawPath(crown, P(C(OL), stroke=5))
    # eyes
    ey = -8
    for ex in (-34, 34):
        if eyes == 'closed':
            e = skia.Path(); e.addArc(skia.Rect(ex - 14, ey - 8, ex + 14, ey + 12), 200, 140); c.drawPath(e, P(C(OL), stroke=5))
        elif eyes == 'smug':
            c.drawCircle(ex, ey + 3, 9, P(C(OL)))
            c.drawLine(ex - 15, ey - 4, ex + 15, ey - 2, P(C(OL), stroke=5))
        elif eyes == 'wide':
            c.drawCircle(ex, ey, 15, P(C((255, 255, 255)))); c.drawCircle(ex, ey, 15, P(C(OL), stroke=4)); c.drawCircle(ex, ey + 1, 7, P(C(OL)))
        else:
            c.drawCircle(ex, ey, 10, P(C(OL)))
            c.drawCircle(ex + 3, ey - 3, 3, P(C((255, 255, 255))))
    # brows
    for ex, sgn in ((-34, -1), (34, 1)):
        by = ey - 30 - (brow * 12 if sgn > 0 else brow * 4)
        c.drawLine(ex - 16, by + sgn * brow * -4 + 3, ex + 16, by - 3 + sgn * brow * 4, P(C(OL), stroke=6))
    if spec.get('glasses'):
        for ex in (-34, 34):
            c.drawCircle(ex, ey, 25, P(C((200, 230, 255), 50))); c.drawCircle(ex, ey, 25, P(C(OL), stroke=4.5))
        c.drawLine(-9, ey, 9, ey, P(C(OL), stroke=4))
    # mouth
    my = 40
    if mouth == 'closed':
        m = skia.Path()
        if smile: m.addArc(skia.Rect(-26, my - 26, 26, my + 6), 25, 130)
        else: m.moveTo(-18, my); m.lineTo(18, my)
        c.drawPath(m, P(C(OL), stroke=5.5))
    else:
        w, h = (22, 12) if mouth == 'mid' else (30, 24)
        if mouth == 'o': w, h = 14, 16
        mp = skia.Path(); mp.addOval(skia.Rect(-w, my - h * .6, w, my + h))
        c.drawPath(mp, P(hx('#4A1418')))
        if mouth == 'open':
            tg = skia.Path(); tg.addOval(skia.Rect(-14, my + h * .35, 14, my + h + 2)); c.save(); c.clipPath(mp, doAntiAlias=True); c.drawPath(tg, P(hx('#D9545C'))); c.restore()
        c.drawPath(mp, P(C(OL), stroke=4.5))
    if spec.get('moustache'):
        mu = skia.Path(); mu.moveTo(0, my - 14)
        mu.cubicTo(-14, my - 24, -38, my - 18, -48, my - 26); mu.cubicTo(-36, my - 8, -14, my - 8, 0, my - 12)
        mu.cubicTo(14, my - 8, 36, my - 8, 48, my - 26); mu.cubicTo(38, my - 18, 14, my - 24, 0, my - 14); mu.close()
        c.drawPath(mu, P(hx('#17151C')))
    # cheeks
    for ex in (-58, 58): c.drawCircle(ex, 22, 14, P(C((230, 90, 90), 55), blur=5))
    if sweat > 0:
        d = skia.Path(); sx0, sy0 = 78, -40 + 30 * sweat
        d.moveTo(sx0, sy0 - 22); d.cubicTo(sx0 + 12, sy0 - 4, sx0 + 12, sy0 + 10, sx0, sy0 + 10); d.cubicTo(sx0 - 12, sy0 + 10, sx0 - 12, sy0 - 4, sx0, sy0 - 22); d.close()
        fill_outline(c, d, hx('#9FD6FF'), 3.5)
    c.restore()
    c.restore()


def blink(t, period=2.7, phase=0.0):
    return ((t + phase) % period) < 0.1


# ===== v3 kit =====

F = FONT_DIR + os.sep
KALAM = skia.Typeface.MakeFromFile(F + "Kalam-Bold.ttf")
PATRICK = skia.Typeface.MakeFromFile(F + "PatrickHand-Regular.ttf")
MARKER = skia.Typeface.MakeFromFile(F + "PermanentMarker-Regular.ttf")
INK = (24, 22, 27)
LW = 6.0


def col(v, a=255):
    return hx(v, a) if isinstance(v, str) else C(v, a)


def fp(v, a=255, blur=0, blend=None):
    p = skia.Paint(AntiAlias=True, Color=col(v, a))
    if blur: p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    if blend: p.setBlendMode(blend)
    return p


def sp(shader, blend=None, blur=0):
    p = skia.Paint(AntiAlias=True); p.setShader(shader)
    if blend: p.setBlendMode(blend)
    if blur: p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return p


def ink(w=LW, v=INK, a=255):
    p = skia.Paint(AntiAlias=True, Color=col(v, a))
    p.setStyle(skia.Paint.kStroke_Style); p.setStrokeWidth(w)
    p.setStrokeCap(skia.Paint.kRound_Cap); p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


def shape(c, path, fill, w=LW, v=INK):
    if fill is not None:
        c.drawPath(path, fill if isinstance(fill, skia.Paint) else fp(fill))
    if w: c.drawPath(path, ink(w, v))


def rect(c, x0, y0, x1, y1, fill, w=LW, r=0, v=INK):
    p = skia.Path()
    if r: p.addRRect(skia.RRect.MakeRectXY(skia.Rect(x0, y0, x1, y1), r, r))
    else: p.addRect(skia.Rect(x0, y0, x1, y1))
    shape(c, p, fill, w, v); return p


def circ(c, x, y, r, fill, w=LW, v=INK):
    p = skia.Path(); p.addCircle(x, y, r); shape(c, p, fill, w, v); return p


def oval(c, x0, y0, x1, y1, fill, *args, w=LW, r=0, v=INK):
    # Accept both oval's native (w, v) form and rect-style (w, r, v) calls
    # commonly emitted by scene generators. Radius has no effect on an oval.
    if len(args) == 1: w = args[0]
    elif len(args) == 2: w, v = args
    elif len(args) == 3: w, r, v = args
    elif len(args) > 3: raise TypeError("oval accepts fill plus (w, v) or (w, r, v)")
    p = skia.Path(); p.addOval(skia.Rect(x0, y0, x1, y1)); shape(c, p, fill, w, v); return p


def line(c, x0, y0, x1, y1, w=LW, v=INK, a=255):
    c.drawLine(x0, y0, x1, y1, ink(w, v, a))


def poly(c, pts, fill, w=LW, v=INK, close=True):
    p = skia.Path(); p.moveTo(*pts[0])
    for q in pts[1:]: p.lineTo(*q)
    if close: p.close()
    shape(c, p, fill, w, v); return p


def label(c, s, x, y, size, color, font=None, align='left', stroke=0, stroke_col=INK, skew=-0.16, alpha=1.0, rot=0.0):
    if isinstance(font, str):                     # scene code often passes the alignment word positionally
        align, font = font, None
    f = skia.Font(font or KALAM, size); w = f.measureText(s)
    ox = -w / 2 if align == 'center' else -w if align == 'right' else 0
    c.save(); c.translate(x, y); c.rotate(rot); c.skew(skew, 0)
    if stroke:
        c.drawString(s, ox, 0, f, ink(stroke, stroke_col, 255 * alpha))
    c.drawString(s, ox, 0, f, fp(color, 255 * alpha))
    c.restore(); return w


def text_w(s, size, font=None):
    return skia.Font(font or KALAM, size).measureText(s)


def back(u, k=1.9):
    """ease-out with overshoot (snappy pose change)"""
    u = min(max(u, 0.0), 1.0); u -= 1
    return 1 + (k + 1) * u ** 3 + k * u ** 2


def lerp(a, b, k): return a + (b - a) * k


# ---------------------------------------------------------------- lighting
def night(c, lights, ambient='#4A5A9A'):
    """Multiply a navy darkness over everything drawn so far, with soft holes where lights are."""
    p = skia.Paint(); p.setBlendMode(skia.BlendMode.kMultiply)
    c.saveLayer(None, p)
    c.drawPaint(fp(ambient))
    for L in lights:
        if L[0] == 'pool':
            _, x, y, r, a = L
            c.drawCircle(x, y, r, sp(radial(x, y, r, [C((0, 0, 0), 255 * a), C((0, 0, 0), 255 * a * .75), C((0, 0, 0), 0)], [0, .5, 1]),
                                     blend=skia.BlendMode.kDstOut))
        elif L[0] == 'oval':
            _, x, y, rx, ry, a = L
            c.save(); c.translate(x, y); c.scale(1, ry / rx)
            c.drawCircle(0, 0, rx, sp(radial(0, 0, rx, [C((0, 0, 0), 255 * a), C((0, 0, 0), 255 * a * .7), C((0, 0, 0), 0)], [0, .55, 1]),
                                     blend=skia.BlendMode.kDstOut))
            c.restore()
        elif L[0] == 'path':
            _, path, a, blur = L
            c.drawPath(path, fp((0, 0, 0), 255 * a, blur=blur, blend=skia.BlendMode.kDstOut))
    c.restore()


def add_light(c, x, y, r, v, a):
    c.drawCircle(x, y, r, sp(radial(x, y, r, [col(v, a), col(v, a * .4), col(v, 0)], [0, .5, 1]), blend=skia.BlendMode.kPlus))


def cone_path(x, y, top_w, bot_w, length, lean=0):
    p = skia.Path(); p.moveTo(x - top_w / 2, y); p.lineTo(x + top_w / 2, y)
    p.lineTo(x + lean + bot_w / 2, y + length); p.lineTo(x + lean - bot_w / 2, y + length); p.close(); return p


def blur_begin(c, sigma):
    p = skia.Paint(); p.setImageFilter(skia.ImageFilters.Blur(sigma, sigma)); c.saveLayer(None, p)


def vignette(c, strength=0.65, inner=.42):
    c.drawRect(skia.Rect(0, 0, W, H), sp(radial(W / 2, H / 2, W * 0.74,
               [C((0, 0, 0), 0), C((0, 0, 0), 0), C((2, 3, 12), 255 * strength)], [0, inner, 1])))


def _sat(s, contrast, lift):
    lr, lg, lb = 0.2126, 0.7152, 0.0722
    m = [lr * (1 - s) + s, lg * (1 - s), lb * (1 - s), lr * (1 - s), lg * (1 - s) + s, lb * (1 - s), lr * (1 - s), lg * (1 - s), lb * (1 - s) + s]
    out = []
    for r in range(3): out += [m[r * 3 + i] * contrast for i in range(3)] + [0, lift]
    return out + [0, 0, 0, 1, 0]


GRADE_CF = skia.ColorFilters.Matrix(_sat(0.94, 0.97, 0.012))
THRESH_CF = skia.ColorFilters.Matrix([1.7, 0, 0, 0, -0.78, 0, 1.7, 0, 0, -0.78, 0, 0, 1.7, 0, -0.78, 0, 0, 0, 1, 0])


def finish(surf, bloom=0.42, sigma=20):
    c = surf.getCanvas(); img = surf.makeImageSnapshot()
    c.clear(C((0, 0, 0)))
    p = skia.Paint(); p.setColorFilter(GRADE_CF); c.drawImage(img, 0, 0, skia.SamplingOptions(), p)
    if bloom > 0:
        b = skia.Paint(); b.setImageFilter(skia.ImageFilters.Blur(sigma, sigma, skia.TileMode.kClamp, skia.ImageFilters.ColorFilter(THRESH_CF)))
        b.setBlendMode(skia.BlendMode.kScreen); b.setAlphaf(bloom); c.drawImage(img, 0, 0, skia.SamplingOptions(), b)


# ---------------------------------------------------------------- characters
BODY_TOP, BODY_BOT, HEAD_R = -345, -128, 100
HEAD_CY = BODY_TOP - 74
SHOULDER = (-56, BODY_TOP + 54)
ARM = {  # left arm: (elbow, hand, show_hand)
    'down': ((-90, -235), (-96, -168), True),
    'pocket': ((-96, -232), (-70, -176), False),
    'hip': ((-128, -238), (-84, -190), True),
    'present': ((-128, -306), (-208, -338), True),
    'gesture': ((-136, -262), (-152, -352), True),
    'chin': ((-128, -262), (-62, -322), True),
    'hat': ((-140, -400), (-104, -482), True),
    'hold': ((-96, -236), (-44, -214), True),
    'push': ((-120, -270), (-190, -262), True),
}


def _arm(spec):
    if isinstance(spec, str):
        e, h, s = ARM[spec]; return e, h, s
    a, b, k = spec; k = back(k, 1.6)
    ea, ha, sa = ARM[a]; eb, hb, sb = ARM[b]
    return (lerp(ea[0], eb[0], k), lerp(ea[1], eb[1], k)), (lerp(ha[0], hb[0], k), lerp(ha[1], hb[1], k)), (sb if k > .5 else sa)


def draw_char3(c, x, y, s, spec, face=0.0, eyes='dot', mouth='smile', brow=0.0, brow_tilt=0.0, arms=('down', 'down'),
               tilt=0.0, bob=0.0, squash=0.0, sweat=-1.0, light=-1, rim=None, hat=False, legs=None, pupil=0.0, sparkle=0.0):
    """x,y = feet. s=1 -> head radius 100px. light: -1 key from left, +1 from right. face: -1..1 (3/4 turn)."""
    lw = max(5.2, 4.0 / s)
    R = HEAD_R
    c.save(); c.translate(x, y); c.scale(s, s)
    # --- legs (plain ink lines, no feet)
    if legs is None: legs = ((-24, 0, 0), (24, 0, 0))
    for (hx0, fx, lift) in legs:
        c.drawLine(hx0, BODY_BOT - 8, hx0 + fx, -lift, ink(lw))
    c.translate(0, -bob); c.scale(1 + squash * .6, 1 - squash)
    # --- body (pill)
    body = skia.Path(); body.addRRect(skia.RRect.MakeRectXY(skia.Rect(-84, BODY_TOP, 84, BODY_BOT), 66, 72))
    c.drawPath(body, fp(spec['suit']))
    c.save(); c.clipPath(body, doAntiAlias=True)
    sh = skia.Path(body); sh.offset(light * 16, -5)
    c.drawPath(skia.Op(body, sh, skia.PathOp.kDifference_PathOp), fp(spec['suit_d']))
    if spec.get('pants'):
        c.drawRect(skia.Rect(-90, BODY_BOT - 40, 90, BODY_BOT + 4), fp(spec['pants']))
        c.drawLine(-90, BODY_BOT - 40, 90, BODY_BOT - 40, ink(lw * .8))
    # shirt V, collar, tie / bow tie
    v = skia.Path(); v.moveTo(-34, BODY_TOP - 4); v.lineTo(0, BODY_TOP + 96); v.lineTo(34, BODY_TOP - 4); v.close()
    c.drawPath(v, fp(spec['shirt']))
    if spec.get('bowtie'):
        by = BODY_TOP + 40
        bt = skia.Path(); bt.moveTo(0, by); bt.lineTo(-24, by - 14); bt.lineTo(-24, by + 14); bt.close()
        bt.moveTo(0, by); bt.lineTo(24, by - 14); bt.lineTo(24, by + 14); bt.close()
        shape(c, bt, spec['tie'], lw * .75); circ(c, 0, by, 5, spec['tie'], lw * .7)
    else:
        t = skia.Path(); t.moveTo(-9, BODY_TOP + 24); t.lineTo(9, BODY_TOP + 24); t.lineTo(13, BODY_TOP + 82); t.lineTo(0, BODY_TOP + 98); t.lineTo(-13, BODY_TOP + 82); t.close()
        shape(c, t, spec['tie'], lw * .75)
    for sx in (-1, 1):
        lp = skia.Path(); lp.moveTo(sx * 36, BODY_TOP - 2); lp.lineTo(sx * 2, BODY_TOP + 98); lp.lineTo(sx * 2, BODY_BOT)
        c.drawPath(lp, ink(lw * .75))
        c.drawLine(sx * 22, BODY_TOP + 58, sx * 40, BODY_TOP + 44, ink(lw * .6))  # lapel notch
    if spec.get('hanky'):
        poly(c, [(30, BODY_TOP + 96), (52, BODY_TOP + 92), (48, BODY_TOP + 76), (40, BODY_TOP + 86), (33, BODY_TOP + 76)], spec['hanky'], lw * .55)
    c.restore()
    c.drawPath(body, ink(lw))
    if spec.get('scarf'):
        rect(c, -66, BODY_TOP - 6, 66, BODY_TOP + 34, spec['scarf'], lw * .9, r=18)
        rect(c, 18, BODY_TOP + 20, 52, BODY_TOP + 110, spec['scarf'], lw * .9, r=10)
    # --- arms (ink lines drawn over the body) + small hands
    for side, a in ((-1, arms[0]), (1, arms[1])):
        e, h, show = _arm(a); m = 1 if side < 0 else -1
        sx, sy = SHOULDER[0] * m, SHOULDER[1]
        ex, ey, hx_, hy_ = e[0] * m, e[1], h[0] * m, h[1]
        cx_, cy_ = 1.35 * ex - 0.175 * (sx + hx_), 1.35 * ey - 0.175 * (sy + hy_)
        ap = skia.Path(); ap.moveTo(sx, sy); ap.quadTo(cx_, cy_, hx_, hy_)
        c.drawPath(ap, ink(lw))
        if show: circ(c, hx_, hy_, 13, spec['skin'], lw * .8)
    # --- head
    c.save(); c.translate(0, HEAD_CY); c.rotate(tilt)
    head = skia.Path(); head.addCircle(0, 0, R)
    hair = spec.get('hair')
    if hair == 'bald':  # side tufts sit behind the head
        for sx in (-1, 1):
            tf = skia.Path(); tf.moveTo(sx * 84, -44)
            for i, (px, py) in enumerate(((112, -34), (98, -18), (118, -4), (100, 10), (112, 26), (86, 34))): tf.lineTo(sx * px, py)
            tf.close(); shape(c, tf, spec.get('hair_col', '#8A8A92'), lw * .8)
    if hair == 'long':  # hair falling behind the head and shoulders
        lh = skia.Path(); lh.moveTo(-R - 6, -10); lh.cubicTo(-R - 30, 80, -R - 10, 150, -R + 30, 170)
        lh.lineTo(R - 30, 170); lh.cubicTo(R + 10, 150, R + 30, 80, R + 6, -10); lh.close()
        shape(c, lh, spec.get('hair_col', '#3A2A20'), lw)
    hcol = spec.get('hair_col', (40, 30, 30))
    if hair == 'curly':  # round cloud of curls behind the head
        for (px, py, rr) in ((-84, -34, 36), (-52, -88, 40), (0, -104, 42), (52, -88, 40), (84, -34, 36), (-98, 14, 26), (98, 14, 26)):
            circ(c, px, py, rr, hcol, lw * .8)
    if hair == 'bun':
        circ(c, 0, -R - 30, 36, hcol, lw * .9)
    if hair == 'bob':  # chin-length bob behind the face
        bp = skia.Path(); bp.addRRect(skia.RRect.MakeRectXY(skia.Rect(-R - 22, -R + 6, R + 22, 74), 56, 56))
        shape(c, bp, hcol, lw)
    c.drawPath(head, fp(spec['skin']))
    c.save(); c.clipPath(head, doAntiAlias=True)
    lit = skia.Path(head); lit.offset(light * 7, -17)
    c.drawPath(skia.Op(head, lit, skia.PathOp.kDifference_PathOp), fp(spec['skin_d']))
    if rim:
        rm = skia.Path(head); rm.offset(-light * 11, 4)
        c.drawPath(skia.Op(head, rm, skia.PathOp.kDifference_PathOp), fp(rim, 215))
    c.restore()
    if hair in ('short', 'long', 'bun', 'bob', 'curly'):  # hair cap with a side-swept fringe
        o = skia.Rect(-R - 4, -R - 5, R + 4, R + 3)
        hp = skia.Path(); hp.moveTo(-R - 4, 6); hp.arcTo(o, 176, 188, False)
        fs = face * 14
        hp.cubicTo(R - 4, -26, 40 + fs, -36, -10 + fs, -52); hp.cubicTo(-48 + fs, -40, -R + 6, -24, -R - 4, 6); hp.close()
        shape(c, hp, spec.get('hair_col', '#3A2A20'), lw)
        c.drawLine(-30 + fs, -96, -14 + fs, -62, ink(lw * .6, (255, 255, 255, 60)))
    if hair == 'slick':
        o = skia.Rect(-R - 4, -R - 5, R + 4, R + 3)
        hp = skia.Path(); hp.moveTo(-R - 4, -4); hp.arcTo(o, 181, 178, False)
        fs = face * 14
        hp.cubicTo(R - 6, -40, 56 + fs, -70, 4 + fs, -62); hp.cubicTo(-36 + fs, -58, -78, -44, -R - 4, -4); hp.close()
        shape(c, hp, spec.get('hair_col', '#1C1B22'), lw)
        shn = skia.Path(); shn.addArc(skia.Rect(-R + 20, -R + 14, R - 20, R - 14), 208 if light < 0 else 282, 50)
        c.drawPath(shn, ink(lw * 1.3, (92, 96, 122)))
        c.drawLine(-30 + fs, -98, -18 + fs, -62, ink(lw * .6, (70, 72, 92)))
    if hair == 'spiky':
        sp_ = [(-R + 4, -34), (-92, -112), (-54, -84), (-34, -146), (-4, -98), (28, -150), (46, -98), (80, -124), (R - 4, -34)]
        sp_.append((R - 10, -60)); sp_.append((-R + 10, -60))
        poly(c, sp_, hcol, lw)
    c.drawPath(head, ink(lw))
    if hair == 'slick':  # redraw hair outline edge over the head line for a clean silhouette
        pass
    if hat:
        crown = skia.Path(); crown.moveTo(-R + 6, -56); crown.cubicTo(-R - 2, -R - 82, R + 2, -R - 82, R - 6, -56); crown.close()
        shape(c, crown, spec.get('hat_col', '#2E2E38'), lw)
        c.save(); c.clipPath(crown, doAntiAlias=True)
        c.drawRect(skia.Rect(-R, -86, R, -56), fp(spec.get('hat_band', '#7E1C24')))
        c.drawLine(-R, -86, R, -86, ink(lw * .7))
        hs = skia.Path(crown); hs.offset(light * 14, -6); c.drawPath(skia.Op(crown, hs, skia.PathOp.kDifference_PathOp), fp((0, 0, 0), 70))
        c.restore(); c.drawPath(crown, ink(lw))
        oval(c, -R - 40, -70, R + 40, -40, spec.get('hat_col', '#2E2E38'), lw)
    hw = spec.get('headwear')
    if hw in ('beanie', 'cap'):
        wc = spec.get('hat_col', (240, 110, 90))
        dome = skia.Path(); dome.moveTo(-R + 2, -42); dome.cubicTo(-R - 8, -R - 70, R + 8, -R - 70, R - 2, -42); dome.close()
        shape(c, dome, wc, lw)
        if hw == 'beanie':
            rect(c, -R - 2, -66, R + 2, -34, spec.get('hat_band', (255, 236, 200)), lw * .9, r=14); circ(c, 0, -R - 54, 20, spec.get('hat_band', (255, 236, 200)), lw * .8)
        else:
            d_ = 1 if face >= 0 else -1
            oval(c, d_ * 20, -58, d_ * 20 + d_ * 120, -34, wc, lw * .9)
    # --- face
    fx = face * 40
    if spec.get('blush'):
        for sx_ in (-1, 1): c.drawOval(skia.Rect(fx + sx_ * 58 - 20, 20, fx + sx_ * 58 + 20, 44), fp((255, 120, 130), 120))
    if spec.get('freckles'):
        for (qx, qy) in ((-52, 22), (-40, 30), (-30, 20), (30, 20), (40, 30), (52, 22)): c.drawCircle(fx + qx, qy, 3.2, fp((150, 80, 50), 190))
    eyy = -6
    for i, ex0 in enumerate((-30, 30)):
        ex = ex0 + fx
        far = (face > 0 and ex0 > 0) or (face < 0 and ex0 < 0)
        sq = 1 - 0.3 * abs(face) if far else 1.0
        if eyes == 'wide':
            oval(c, ex - 17 * sq, eyy - 17, ex + 17 * sq, eyy + 17, '#FBFBF7', lw * .7)
            c.drawOval(skia.Rect(ex - 5.5 * sq + pupil * 6, eyy - 5.5, ex + 5.5 * sq + pupil * 6, eyy + 5.5), fp(INK))
        elif eyes == 'closed':
            e = skia.Path(); e.moveTo(ex - 11 * sq, eyy); e.quadTo(ex, eyy + 9, ex + 11 * sq, eyy); c.drawPath(e, ink(lw * .8))
        elif eyes == 'half':
            c.save(); c.clipRect(skia.Rect(ex - 20, eyy - 3, ex + 20, eyy + 20))
            c.drawOval(skia.Rect(ex - 6.5 * sq, eyy - 9, ex + 6.5 * sq, eyy + 9), fp(INK)); c.restore()
            c.drawLine(ex - 13 * sq, eyy - 4, ex + 13 * sq, eyy - 4, ink(lw * .8))
        else:
            c.drawOval(skia.Rect(ex - 5.5 * sq, eyy - 8, ex + 5.5 * sq, eyy + 8), fp(INK))
            c.drawCircle(ex + 1.5, eyy - 3, 1.8, fp((255, 255, 255), 220))
        inner = 1 if ex0 < 0 else -1  # direction toward nose
        by = eyy - 29 - brow * 9
        c.drawLine(ex - 13 * sq, by + (brow_tilt * 7 if inner < 0 else -brow_tilt * 7) * 1.0,
                   ex + 13 * sq, by + (brow_tilt * 7 if inner > 0 else -brow_tilt * 7), ink(lw * .78))
    if spec.get('glasses'):
        for ex0 in (-30, 30):
            ex = ex0 + fx; far = (face > 0 and ex0 > 0) or (face < 0 and ex0 < 0); sq = 1 - 0.3 * abs(face) if far else 1.0
            g = skia.Path(); g.addOval(skia.Rect(ex - 24 * sq, eyy - 24, ex + 24 * sq, eyy + 24))
            c.drawPath(g, fp((225, 240, 255), 55)); c.drawPath(g, ink(lw * .7))
        c.drawLine(fx - 7, eyy - 3, fx + 7, eyy - 3, ink(lw * .7))
    mx, my = face * 34, 42
    if spec.get('moustache'):
        mu = skia.Path(); mu.moveTo(mx, my - 20)
        mu.cubicTo(mx - 12, my - 28, mx - 30, my - 22, mx - 40, my - 30); mu.cubicTo(mx - 30, my - 10, mx - 12, my - 12, mx, my - 15)
        mu.cubicTo(mx + 12, my - 12, mx + 30, my - 10, mx + 40, my - 30); mu.cubicTo(mx + 30, my - 22, mx + 12, my - 28, mx, my - 20); mu.close()
        c.drawPath(mu, fp(spec.get('hair_col', '#1C1B22')))
    if mouth == 'smile':
        m = skia.Path(); m.moveTo(mx - 17, my - 2); m.quadTo(mx, my + 13, mx + 17, my - 2); c.drawPath(m, ink(lw * .8))
    elif mouth == 'smirk':
        d = 1 if face >= 0 else -1
        m = skia.Path(); m.moveTo(mx - 15 * d, my + 3); m.quadTo(mx + 4 * d, my + 12, mx + 20 * d, my - 6); c.drawPath(m, ink(lw * .8))
    elif mouth == 'flat':
        c.drawLine(mx - 12, my + 2, mx + 12, my + 2, ink(lw * .8))
    elif mouth == 'o':
        oval(c, mx - 8, my - 9, mx + 8, my + 11, '#5A1A1E', lw * .7)
    elif mouth == 'mid':
        oval(c, mx - 12, my - 4, mx + 12, my + 10, '#5A1A1E', lw * .7)
    elif mouth == 'open':
        mp = skia.Path(); mp.moveTo(mx - 20, my - 5); mp.lineTo(mx + 20, my - 5); mp.cubicTo(mx + 19, my + 24, mx - 19, my + 24, mx - 20, my - 5); mp.close()
        c.drawPath(mp, fp('#5A1A1E'))
        c.save(); c.clipPath(mp, doAntiAlias=True)
        c.drawRect(skia.Rect(mx - 22, my - 6, mx + 22, my + 2), fp('#FAFAF4'))
        c.drawOval(skia.Rect(mx - 11, my + 9, mx + 11, my + 26), fp('#D05860')); c.restore()
        c.drawPath(mp, ink(lw * .7))
    if sparkle > 0:
        k = pop(sparkle) * (1 if sparkle < 1 else max(0, 2 - sparkle))
        sx_, sy_ = mx + 26 * (1 if face >= 0 else -1), my - 8
        st = skia.Path()
        for i in range(8):
            r_ = (20 if i % 2 == 0 else 5) * k; a = i * math.pi / 4
            (st.moveTo if i == 0 else st.lineTo)(sx_ + r_ * math.cos(a), sy_ + r_ * math.sin(a))
        st.close(); c.drawPath(st, fp('#FFFFFF')); c.drawCircle(sx_, sy_, 26 * k, fp((255, 255, 255), 70, blur=8))
    if sweat >= 0:
        sd = -1 if face > 0 else 1
        sx0, sy0 = sd * 62, -66 + 30 * (sweat % 1.0)
        d = skia.Path(); d.moveTo(sx0, sy0 - 19); d.cubicTo(sx0 + 12, sy0 - 3, sx0 + 11, sy0 + 10, sx0, sy0 + 10); d.cubicTo(sx0 - 11, sy0 + 10, sx0 - 12, sy0 - 3, sx0, sy0 - 19); d.close()
        shape(c, d, '#8FC8EE', lw * .7)
    c.restore()
    c.restore()


def walk_legs(phase, stride=46, lift=20):
    a = math.sin(phase); b = -a
    return ((-10, a * stride, max(0, math.cos(phase)) * lift), (10, b * stride, max(0, -math.cos(phase)) * lift))


LUSTIG = dict(skin='#E6BE8E', skin_d='#C99F70', suit='#3B4660', suit_d='#2B3348', shirt='#F4EFE2', tie='#A8232B',
              hair='slick', hair_col='#1C1B22', moustache=True, hanky='#F4EFE2')
BUYER = dict(skin='#EBC79C', skin_d='#CFA677', suit='#7A5A3C', suit_d='#5E432B', shirt='#F4EFE2', tie='#2F6B4E',
             bowtie=True, hair='bald', hair_col='#8E8E96', glasses=True)


# ---- extra original looks (names usable as cast "look"); every field may be overridden
WORKER = dict(skin='#D9A577', skin_d='#B5805A', suit='#5C6B4A', suit_d='#445036', shirt='#E8E0C8', tie='#8A5A2B',
              hair='short', hair_col='#2A1E18', moustache=True, hat_col='#6A5A3A', hat_band='#3A2E1E')
FARMER = dict(skin='#E2B48C', skin_d='#BC8C66', suit='#8A6A3C', suit_d='#6A4E2A', shirt='#EDE3CC', tie='#6A3A2A',
              hair='bald', hair_col='#B8B0A0', moustache=True, hat_col='#8A7448', hat_band='#4A3A22')
LADY = dict(skin='#F0C8A4', skin_d='#CFA27E', suit='#8A3A4A', suit_d='#682A36', shirt='#F4EFE2', tie='#F4EFE2',
            hair='long', hair_col='#4A2A1E')
BANKER = dict(skin='#EDC9A4', skin_d='#CBA37C', suit='#2C2C34', suit_d='#1E1E26', shirt='#F4EFE2', tie='#C8A24A',
              hair='slick', hair_col='#8E8E96', moustache=False, glasses=True, hat_col='#1E1E26', hat_band='#C8A24A')
CLERK = dict(skin='#C98F63', skin_d='#A56E48', suit='#3A5A7A', suit_d='#2A4460', shirt='#F4EFE2', tie='#E0B040',
             hair='short', hair_col='#1A1410', glasses=True)
# ---- brand-new original cast (bright, rounded, no resemblance to the older example looks)
POPPY = dict(skin=(240, 190, 150), skin_d=(210, 150, 116), suit=(232, 96, 84), suit_d=(186, 66, 62), shirt=(255, 244, 214), tie=(255, 206, 70),
             hair='curly', hair_col=(60, 36, 40), blush=True)
SAGE = dict(skin=(214, 160, 118), skin_d=(176, 124, 88), suit=(96, 160, 132), suit_d=(66, 120, 98), shirt=(250, 246, 230), tie=(250, 200, 90),
            hair='bun', hair_col=(36, 26, 36), glasses=True, scarf=(255, 190, 80))
COBALT = dict(skin=(150, 100, 72), skin_d=(116, 74, 52), suit=(64, 110, 214), suit_d=(44, 78, 160), shirt=(255, 255, 255), tie=(255, 120, 90),
              hair='spiky', hair_col=(24, 24, 40))
PLUM = dict(skin=(250, 214, 184), skin_d=(220, 176, 146), suit=(140, 84, 170), suit_d=(104, 58, 134), shirt=(255, 236, 214), tie=(120, 220, 190),
            hair='bob', hair_col=(232, 170, 60), blush=True)
SUNNY = dict(skin=(234, 178, 128), skin_d=(200, 140, 94), suit=(246, 190, 60), suit_d=(200, 146, 36), shirt=(60, 70, 110), tie=(60, 70, 110),
             hair='short', hair_col=(80, 40, 24), headwear='cap', hat_col=(60, 120, 220), freckles=True)
TEAL = dict(skin=(190, 134, 98), skin_d=(154, 102, 72), suit=(40, 150, 160), suit_d=(28, 112, 124), shirt=(255, 244, 220), tie=(255, 244, 220),
            hair='short', hair_col=(30, 22, 20), headwear='beanie', hat_col=(240, 110, 90), hat_band=(255, 236, 200), scarf=(240, 110, 90))
LOOKS = ['POPPY', 'SAGE', 'COBALT', 'PLUM', 'SUNNY', 'TEAL', 'WORKER', 'FARMER', 'CLERK', 'LADY', 'BANKER', 'BUYER', 'LUSTIG']


# ---------------------------------------------------------------- scene-writing helpers (used by Claude-written scenes)
def _mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def sky_grad(c, top, bot, y1=760, x0=-900, x1=2820):
    """Vertical gradient sky from y=-900 to y1."""
    sh = linear(0, -200, 0, y1, [C(top), C(bot)])
    c.drawRect(skia.Rect(x0, -900, x1, y1), sp(sh))


def shadow(c, x0, y0, x1, y1, a=70):
    c.drawOval(skia.Rect(x0, y0, x1, y1), fp((0, 0, 0), a, blur=10))


def shade(c, x0, y0, x1, y1, a=45):
    """Dark overlay for the shaded side of a prop."""
    c.drawRect(skia.Rect(x0, y0, x1, y1), fp((10, 10, 40), a))


def sign(c, s, x, y, size, fill, txt, dark, pad=26, post=0, skew=0.0):
    """Hand-lettered sign: plaque sized to the text, centred on (x, y); text never overflows. post>0 adds a post of that length."""
    w = text_w(s, size) + pad * 2; h = size + pad * 1.1
    if post: rect(c, x - 9, y + h / 2 - 4, x + 9, y + h / 2 + post, _mix(dark, (255, 255, 255), .25), 5, 0, dark)
    rect(c, x - w / 2, y - h / 2, x + w / 2, y + h / 2, fill, 6, 12, dark)
    rect(c, x - w / 2 + 9, y - h / 2 + 9, x + w / 2 - 9, y + h / 2 - 9, fill, 3, 8, _mix(fill, dark, .5))
    label(c, s, x, y + size * .33, size, txt, align='center', skew=skew)
    return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def window_grid(c, x0, y0, x1, y1, cols, rows, glass, dark, lit=(255, 224, 140), seed=1, gap=14):
    """Grid of windows inside a box; about a third are lit."""
    cw = (x1 - x0 - gap * (cols + 1)) / cols; rh = (y1 - y0 - gap * (rows + 1)) / rows
    for r_ in range(rows):
        for q in range(cols):
            wx = x0 + gap + q * (cw + gap); wy = y0 + gap + r_ * (rh + gap)
            on = ((q * 7 + r_ * 13 + seed * 5) % 3 == 0)
            rect(c, wx, wy, wx + cw, wy + rh, lit if on else glass, 4, 4, dark)
            line(c, wx + cw / 2, wy, wx + cw / 2, wy + rh, 3, dark)


def building(c, x0, y0, x1, y1, fill, dark, glass, cols=4, rows=5, roof=None, seed=1, base=None):
    """Building with a shaded right side, roof ledge, window grid and a shadow at its foot."""
    base = y1 if base is None else base
    shadow(c, x0 - 10, base - 14, x1 + 40, base + 20, 60)
    rect(c, x0, y0, x1, y1, fill, 6, 0, dark)
    shade(c, x0 + (x1 - x0) * .72, y0 + 3, x1 - 3, y1 - 3, 40)
    rect(c, x0 - 12, y0 - 22, x1 + 12, y0 + 8, roof or _mix(fill, dark, .45), 6, 4, dark)
    window_grid(c, x0 + 8, y0 + 30, x1 - 8, y1 - 40, cols, rows, glass, dark, seed=seed)
    rect(c, x0 + (x1 - x0) / 2 - 26, y1 - 62, x0 + (x1 - x0) / 2 + 26, y1, _mix(dark, fill, .3), 5, 6, dark)


def crate(c, x, y, s, fill, dark):
    """Wooden crate, bottom-left corner at (x, y) going up; s = side length."""
    shadow(c, x - 6, y - 10, x + s + 20, y + 14, 60)
    rect(c, x, y - s, x + s, y, fill, 6, 4, dark)
    line(c, x + 8, y - s + 8, x + s - 8, y - 8, 5, dark); line(c, x + s - 8, y - s + 8, x + 8, y - 8, 5, dark)


def barrel(c, x, y, w, h, fill, dark):
    shadow(c, x - w / 2 - 6, y - 10, x + w / 2 + 24, y + 14, 60)
    oval(c, x - w / 2, y - h - 14, x + w / 2, y - h + 14, _mix(fill, (255, 255, 255), .2), 5, dark)
    rect(c, x - w / 2, y - h, x + w / 2, y, fill, 6, 10, dark)
    for k in (.25, .75): line(c, x - w / 2, y - h * k, x + w / 2, y - h * k, 6, dark)


def lamp_post(c, x, y, h, dark, glow=(255, 224, 140)):
    shadow(c, x - 30, y - 8, x + 50, y + 12, 55)
    line(c, x, y, x, y - h, 14, dark); line(c, x, y, x, y - h, 6, _mix(dark, (255, 255, 255), .25))
    c.drawCircle(x, y - h - 20, 54, fp(glow, 70, blur=22))
    rect(c, x - 22, y - h - 46, x + 22, y - h + 4, glow, 5, 8, dark)


def tree(c, x, y, h, leaf, dark, trunk=(110, 74, 44)):
    shadow(c, x - h * .35, y - 10, x + h * .5, y + 16, 55)
    rect(c, x - 14, y - h * .5, x + 14, y, trunk, 5, 4, dark)
    for dx, dy, r_ in ((0, -h * .75, h * .3), (-h * .2, -h * .6, h * .22), (h * .2, -h * .62, h * .22)):
        circ(c, x + dx, y + dy, r_, leaf, 5, dark)
    circ(c, x + h * .08, y - h * .8, h * .1, _mix(leaf, (255, 255, 255), .25), 0, dark)


def floor_boards(c, y0, y1, fill, dark, x0=-900, x1=2820, step=170):
    """Ground/floor plate with perspective lines."""
    c.drawRect(skia.Rect(x0, y0, x1, y1), fp(fill))
    for i in range(1, 7): c.drawLine(x0, y0 + i * i * (y1 - y0) / 55, x1, y0 + i * i * (y1 - y0) / 55, ink(3, _mix(fill, dark, .35)))
    line(c, x0, y0, x1, y0, 6, dark)

mix = _mix


def cloud(c, x, y, s=1.0, fill=(255, 255, 255), dark=None):
    """Soft puffy cloud with a faint underside; fill is the cloud colour (default white)."""
    dark = dark or _mix(fill, (60, 70, 110), .55)
    p = skia.Path()
    for dx, dy, r_ in ((-70, 8, 38), (-28, -14, 52), (26, -8, 46), (70, 10, 34)): p.addCircle(x + dx * s, y + dy * s, r_ * s)
    p.addRect(skia.Rect(x - 70 * s, y + 8 * s, x + 70 * s, y + 44 * s))
    c.drawPath(p, ink(max(6, 8 * s), dark)); c.drawPath(p, fp(fill))   # outer outline only
    c.drawRect(skia.Rect(x - 62 * s, y + 30 * s, x + 62 * s, y + 42 * s), fp(dark, 50))
