"""Scenery props (sky, Paris, tower, office). Ported from the Eiffel example."""
import math, random
import skia
from kit import *

GOLD = '#F2C14E'; RED = '#C8242C'; LIME = '#B8F04A'; CREAM = '#FFF6DC'


def K(t, t0, d):
    return min(max((t - t0) / d, 0.0), 1.0)


rng = random.Random(7)
STARS = [(rng.uniform(-200, W + 200), rng.uniform(-100, 760), rng.choice((1.6, 2.0, 2.6, 3.2)), rng.uniform(0, 6)) for _ in range(120)]
SPECK = [(rng.uniform(0, W), rng.uniform(70, 1010), rng.uniform(1.5, 4.5), rng.uniform(40, 110)) for _ in range(260)]


# ------------------------------------------------------------------ outdoor pieces
def sky(c, top='#0A1136', bot='#24338A', h=860):
    c.drawRect(skia.Rect(-2000, -1500, W + 2000, H + 1500), sp(linear(0, 0, 0, h, [hx(top), hx(bot)])))


def stars(c, t):
    for (sx, sy, r, ph) in STARS:
        c.drawCircle(sx, sy, r, fp('#E8ECFF', 150 + 90 * math.sin(t * 2.4 + ph)))


def moon(c, x, y, r=50):
    for k, a in ((3.0, 16), (2.2, 22), (1.55, 30)): c.drawCircle(x, y, r * k, fp('#C9D4FF', a))
    c.drawCircle(x, y, r, fp('#F3EDD3')); c.drawCircle(x - r * .3, y - r * .25, r * .16, fp('#D9D2B4')); c.drawCircle(x + r * .25, y + r * .3, r * .22, fp('#DDD6B8'))


def cloud(c, x, y, s, v='#2C3B80', a=255):
    p = skia.Path()
    for dx, dy, r in ((-70, 8, 34), (-30, -14, 46), (22, -6, 40), (64, 10, 30)): p.addCircle(x + dx * s, y + dy * s, r * s)
    p.addRect(skia.Rect(x - 100 * s, y + 8 * s, x + 92 * s, y + 40 * s))
    c.drawPath(p, fp(v, a))


def tower(c, cx, base, hgt, lw=LW, t=0.0, sign=0.0, glow=True, light=-1):
    s = hgt / 1000.0
    X = lambda v: cx + v * s
    Y = lambda v: base - v * s
    body = skia.Path()
    body.moveTo(X(-265), Y(0)); body.cubicTo(X(-170), Y(180), X(-98), Y(330), X(-64), Y(420))
    body.lineTo(X(-34), Y(700)); body.lineTo(X(-11), Y(930)); body.lineTo(X(11), Y(930)); body.lineTo(X(34), Y(700))
    body.lineTo(X(64), Y(420)); body.cubicTo(X(98), Y(330), X(170), Y(180), X(265), Y(0))
    body.lineTo(X(160), Y(0)); body.cubicTo(X(118), Y(112), X(62), Y(172), X(0), Y(176))
    body.cubicTo(X(-62), Y(172), X(-118), Y(112), X(-160), Y(0)); body.close()
    if glow:
        for k, a in ((520, 14), (380, 20), (250, 26)): c.drawCircle(X(0), Y(380), k * s, fp('#FFD98A', a))
    c.drawPath(body, fp('#9A7650'))
    c.save(); c.clipPath(body, doAntiAlias=True)
    c.drawRect(skia.Rect(X(0) if light < 0 else X(-300), Y(1000), X(300) if light < 0 else X(0), Y(0)), fp('#6E5238'))
    lp = ink(max(1.6, lw * .34), INK, 190)
    for i in range(0, 50):
        yy = i * 20 - 20
        c.drawLine(X(-300), Y(yy), X(300), Y(yy + 64), lp); c.drawLine(X(300), Y(yy), X(-300), Y(yy + 64), lp)
    c.restore()
    c.drawPath(body, ink(lw))
    for (yy, ww, hh) in ((176, 178, 30), (420, 94, 24), (700, 52, 16)):
        rect(c, X(-ww), Y(yy + hh), X(ww), Y(yy), '#B48C5C', lw * .85)
        n = max(3, int(ww / 16))
        for i in range(n):
            px = X(-ww + (i + .5) * 2 * ww / n)
            c.drawCircle(px, Y(yy + hh / 2), max(2.2, 4.5 * s), fp('#FFE9A0'))
    poly(c, [(X(-9), Y(930)), (X(0), Y(1000)), (X(9), Y(930))], '#6E5238', lw * .7)
    a = 0.75 + 0.25 * math.sin(t * 5)
    for k, al in ((46, 30), (28, 60)): c.drawCircle(X(0), Y(962), max(k * s, k * .35), fp('#FFF1B8', al * a))
    c.drawCircle(X(0), Y(962), max(9 * s, 4), fp('#FFF6D0'))
    if sign > 0:
        sc = pop(sign)
        c.save(); c.translate(X(0), Y(430)); c.rotate(-7 + 5 * math.sin(t * 3.2) * (1 if sign >= 1 else 0)); c.scale(sc * s * 3.4, sc * s * 3.4)
        c.drawLine(-34, -2, 0, -46, ink(2.2, '#E8E0D0')); c.drawLine(34, -2, 0, -46, ink(2.2, '#E8E0D0'))
        rect(c, -66, -2, 66, 44, '#D63A30', 2.6, r=4)
        label(c, "FOR SALE", 0, 33, 31, CREAM, font=KALAM, align='center', skew=-0.1)
        c.restore()
    return X, Y


def paris_block(c, x, w, h, base, seed, lit=.4, lw=LW, body='#1C2658', roof='#131A42', dim='#263272'):
    r = random.Random(seed); top = base - h
    rect(c, x, top, x + w, base + 600, body, lw)
    poly(c, [(x - 8, top), (x + 16, top - 44), (x + w - 16, top - 44), (x + w + 8, top)], roof, lw)
    for i in range(r.randint(1, 3)):
        cx_ = x + r.uniform(.15, .8) * w
        rect(c, cx_, top - 78, cx_ + 22, top - 44, roof, lw * .8)
    cols = max(2, int((w - 30) // 46)); rows = int((h - 30) // 62)
    gap = (w - cols * 22) / (cols + 1)
    for j in range(rows):
        for i in range(cols):
            wx, wy = x + gap + i * (22 + gap), top + 26 + j * 62
            on = r.random() < lit
            rect(c, wx, wy, wx + 22, wy + 36, '#F2D88C' if on else dim, lw * .5)
            if on: c.drawRect(skia.Rect(wx - 8, wy - 8, wx + 30, wy + 44), fp('#FFD98A', 34, blur=7))


def far_city(c, base, seed=3, v='#1A2560'):
    r = random.Random(seed); x = -260
    while x < W + 260:
        w = r.uniform(90, 200); h = r.uniform(120, 260)
        c.drawRect(skia.Rect(x, base - h, x + w, base + 300), fp(v))
        c.drawRect(skia.Rect(x + 10, base - h - 26, x + w - 10, base - h), fp(v))
        for j in range(int(h // 50)):
            for i in range(int(w // 40)):
                if r.random() < .3: c.drawRect(skia.Rect(x + 12 + i * 40, base - h + 16 + j * 50, x + 24 + i * 40, base - h + 36 + j * 50), fp('#E9CF86', 200))
        x += w + r.uniform(-6, 10)


def tag(c, s, u, x=70, y=H - 86):
    a = ease_out(u * 3)
    if a <= 0: return
    w = text_w(s, 44)
    c.save(); c.translate(-50 * (1 - a), 0)
    c.drawRRect(skia.RRect.MakeRectXY(skia.Rect(x, y - 52, x + w + 64, y + 18), 10, 10), fp((10, 12, 26), 205 * a))
    c.drawRect(skia.Rect(x, y - 52, x + 10, y + 18), fp(GOLD, 255 * a))
    label(c, s, x + 34, y, 44, CREAM, alpha=a, skew=-0.12)
    c.restore()


def lower_third(c, name, sub, u, x, y):
    a = back(min(u * 2.6, 1), 1.4)
    if u <= 0: return
    w = max(text_w(name, 76), 380)
    c.save(); c.translate(x, y); c.scale(a, a)
    rect(c, 0, -74, w + 84, 74, (12, 14, 28), LW * .8)
    c.drawRect(skia.Rect(3, -71, 19, 71), fp(GOLD))
    label(c, name, 44, 4, 76, CREAM, skew=-0.12)
    label(c, sub, 46, 54, 40, GOLD, skew=-0.12)
    c.restore()


def stamp(c, txt, x, y, u, rot=-10, size=150, v=RED):
    if u <= 0: return
    sc = 2.6 - 1.6 * ease_out(min(u * 5, 1))
    a = min(u * 8, 1)
    w = text_w(txt, size, MARKER)
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(sc, sc)
    for inset, wd in ((0, 13), (18, 5)):
        c.drawRRect(skia.RRect.MakeRectXY(skia.Rect(-w / 2 - 50 + inset, -size * .98 + inset, w / 2 + 50 - inset, size * .36 - inset), 16, 16), ink(wd, v, 255 * a))
    label(c, txt, 0, 0, size, v, font=MARKER, align='center', skew=0, alpha=a)
    c.restore()



def banker_lamp(c, x, y, t):
    oval(c, x - 58, y - 16, x + 58, y + 6, '#D0A548', LW * .8)
    line(c, x, y - 8, x, y - 118, 12, INK); line(c, x, y - 8, x, y - 118, 6, '#E3BC5C')
    sh = skia.Path(); sh.moveTo(x - 116, y - 112); sh.cubicTo(x - 96, y - 196, x + 96, y - 196, x + 116, y - 112); sh.close()
    shape(c, sh, '#2FA25E', LW)
    hl = skia.Path(); hl.moveTo(x - 82, y - 138); hl.quadTo(x - 50, y - 172, x - 4, y - 174); c.drawPath(hl, ink(7, '#8FE0AE'))
    oval(c, x - 104, y - 122, x + 104, y - 100, '#FFF3B8', LW * .7)
    for i in range(6):  # fine drawn light rays under the shade
        a = math.radians(60 + i * 12)
        c.drawLine(x + 70 * math.cos(a), y - 96, x + 150 * math.cos(a), y - 96 + 84 * math.sin(a), ink(2.4, '#FFF6D0', 110))


def candlestick_phone(c, x, y):
    oval(c, x - 44, y - 16, x + 44, y + 6, '#1E1E26', LW * .8)
    line(c, x, y - 8, x, y - 110, 16, INK); line(c, x, y - 8, x, y - 110, 8, '#2C2C38')
    circ(c, x + 4, y - 122, 20, '#2C2C38', LW * .8); circ(c, x + 12, y - 122, 9, '#14141A', LW * .5)
    line(c, x - 6, y - 76, x - 38, y - 86, LW * .8)
    rect(c, x - 62, y - 128, x - 36, y - 50, '#2C2C38', LW * .8, r=10)


def office_bg(c, t, gt, sign_u=0.0, plant=False):
    # wall + wainscot + floor
    c.drawRect(skia.Rect(-900, -600, W + 900, 820), fp('#2F5449'))
    for i in range(-14, 48): c.drawLine(i * 62, -600, i * 62, 650, ink(10, '#2A4C42'))
    c.drawRect(skia.Rect(-900, 650, W + 900, 820), fp('#4E3020'))
    for i in range(-5, 16): rect(c, i * 190 + 24, 676, i * 190 + 170, 796, '#462A1B', LW * .6)
    line(c, -900, 650, W + 900, 650, LW)
    c.drawRect(skia.Rect(-900, 820, W + 900, H + 600), fp('#6A4429'))
    for i in range(1, 9): c.drawLine(-900, 820 + i * i * 6.5, W + 900, 820 + i * i * 6.5, ink(3, '#553520'))
    line(c, -900, 820, W + 900, 820, LW)
    # window view
    x0, y0, x1, y1 = 150, 96, 800, 640
    c.save(); c.clipRect(skia.Rect(x0, y0, x1, y1))
    sky(c, '#0B1238', '#2A3A96', 640); stars(c, t); moon(c, 250, 180, 30)
    cloud(c, 380 + gt * 5, 250, .6)
    blur_begin(c, 1.6)
    c.save(); c.translate(140, 250); c.scale(.5, .5); far_city(c, 800, 5); c.restore()
    for (bx, bw, bh, sd) in ((150, 150, 150, 11), (320, 130, 210, 12)): paris_block(c, bx, bw, bh, 640, sd, lw=LW * .7)
    tower(c, 645, 648, 500, lw=LW * .8, t=t, sign=sign_u)
    c.restore()
    for k in (0, 1):  # glass reflections
        px = 250 + k * 150
        c.drawPath(skia.Path.Polygon([(px, y0), (px + 60 - k * 30, y0), (px - 190 + 60 - k * 30, y1), (px - 190, y1)], True), fp('#FFFFFF', 15))
    c.restore()
    for (a, b, cc, d) in ((x0 - 22, y0 - 22, x1 + 22, y0), (x0 - 22, y1, x1 + 22, y1 + 22), (x0 - 22, y0, x0, y1), (x1, y0, x1 + 22, y1)):
        rect(c, a, b, cc, d, '#3B2416', LW * .8)
    line(c, (x0 + x1) / 2, y0, (x0 + x1) / 2, y1, 14, INK); line(c, (x0 + x1) / 2, y0, (x0 + x1) / 2, y1, 7, '#3B2416')
    line(c, x0, 300, x1, 300, 14, INK); line(c, x0, 300, x1, 300, 7, '#3B2416')
    rect(c, x0 - 44, y1 + 22, x1 + 44, y1 + 48, '#5A3824', LW * .8)
    # curtains + rod
    line(c, 40, 60, 930, 60, 12, INK); line(c, 40, 60, 930, 60, 6, '#C9A04A'); circ(c, 40, 60, 12, '#C9A04A', LW * .7); circ(c, 930, 60, 12, '#C9A04A', LW * .7)
    for (cx0, cx1) in ((54, 136), (822, 912)):
        cu = poly(c, [(cx0, 60), (cx1, 60), (cx1 + 8, 700), (cx0 - 10, 700)], '#93222B', LW)
        for k in (1, 2, 3): c.drawLine(cx0 + k * (cx1 - cx0) / 4, 66, cx0 - 6 + k * (cx1 - cx0 + 14) / 4, 694, ink(4, '#6E151D'))
    # wall things
    rect(c, 990, 190, 1160, 400, '#C39A45', LW); rect(c, 1008, 208, 1142, 382, '#EFE6CE', LW * .6)
    poly(c, [(1016, 372), (1050, 300), (1076, 340), (1104, 280), (1134, 372)], '#9DB7A6', LW * .5)
    c.drawCircle(1112, 244, 13, fp('#E9B44C'))
    circ(c, 1330, 250, 62, '#F4EFE2', LW); line(c, 1330, 250, 1330, 208, LW * .8); line(c, 1330, 250, 1358, 262, LW * .8); c.drawCircle(1330, 250, 5, fp(INK))
    rect(c, 1500, 170, 1640, 340, '#F7F3E8', LW); rect(c, 1500, 170, 1640, 218, '#C8242C', LW)
    label(c, "MAI", 1570, 208, 38, CREAM, align='center', skew=-0.1); label(c, "1925", 1570, 300, 58, INK, align='center', skew=-0.1)
    # chair + desk
    rect(c, 1430, 560, 1610, 800, '#7A2228', LW, r=26)
    for (bx, by) in ((1480, 620), (1560, 620), (1480, 700), (1560, 700)): c.drawCircle(bx, by, 5, fp('#4E1218'))
    c.drawOval(skia.Rect(1160, 1030, 1900, 1090), fp((0, 0, 0), 70, blur=14))
    rect(c, 1230, 800, 1850, 1062, '#6E4426', LW)
    for (dx0, dx1) in ((1262, 1520), (1560, 1818)):
        rect(c, dx0, 836, dx1, 930, '#7C4E2C', LW * .7); circ(c, (dx0 + dx1) / 2, 883, 9, '#D0A548', LW * .6)
        rect(c, dx0, 956, dx1, 1040, '#7C4E2C', LW * .7); circ(c, (dx0 + dx1) / 2, 998, 9, '#D0A548', LW * .6)
    rect(c, 1196, 770, 1884, 802, '#8E5C36', LW)
    c.drawRect(skia.Rect(1250, 773, 1830, 782), fp('#2F6B45'))
    banker_lamp(c, 1690, 770, t)
    candlestick_phone(c, 1320, 770)
    for k in range(3): rect(c, 1420 + k * 5, 752 - k * 6, 1560 + k * 5, 764 - k * 6, '#F7F3E8', LW * .6)
    # souvenir tower + plant
    poly(c, [(1596, 770), (1614, 700), (1620, 664), (1626, 700), (1644, 770), (1630, 770), (1620, 740), (1610, 770)], '#D0A548', LW * .6)
    if plant: poly(c, [(1866, 800), (1960, 800), (1946, 890), (1880, 890)], '#B5653A', LW)
    for a_ in ((-70, -35, 0, 30) if plant else ()):
        fr = skia.Path(); fr.moveTo(1912, 800); fr.quadTo(1912 + a_ * 1.2, 640, 1912 + a_ * 2.6, 610 + abs(a_))
        c.drawPath(fr, ink(24, INK)); c.drawPath(fr, ink(13, '#3E9A56'))
    # rug
    oval(c, 560, 930, 1360, 1070, '#7E2A30', LW * .8); c.drawOval(skia.Rect(600, 944, 1320, 1056), ink(6, '#C39A45'))


OFFICE_LIGHTS = [('pool', 1690, 720, 600, .95), ('pool', 1000, 560, 430, .92), ('oval', 1000, 1000, 380, 110, .7)]


def office_night(c, extra=()):
    win = skia.Path(); win.addRect(skia.Rect(150, 96, 800, 640))
    spill = skia.Path.Polygon([(190, 700), (760, 700), (1040, 1090), (330, 1090)], True)
    night(c, OFFICE_LIGHTS + [('path', win, .82, 10), ('path', spill, .36, 34)] + list(extra), '#4C5CA0')
    add_light(c, 1690, 690, 430, '#FFD98A', 70)
    add_light(c, 1690, 664, 120, '#FFF3C8', 150)
