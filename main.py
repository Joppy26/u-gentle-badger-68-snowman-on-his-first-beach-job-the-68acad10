#!/usr/bin/env python3
"""Snowman on his first beach job: a melting ice cream seller.

Pure standard library. Draws at 2x and downsamples for smooth edges,
then writes a 1024x1024 PNG with a hand-rolled encoder.
"""
import math
import os
import struct
import zlib

S = 2                 # supersample factor
W = 1024 * S
H = 1024 * S
buf = bytearray(W * H * 3)

# palette
INK = (35, 58, 74)
WHITE = (255, 253, 248)
SNOW_SH = (186, 220, 240)
RED = (232, 69, 69)
RED_D = (190, 45, 55)
TEAL = (24, 158, 168)
TEAL_D = (16, 112, 128)
CREAM = (255, 244, 214)
BROWN = (122, 78, 45)
BROWN_D = (86, 52, 30)
ORANGE = (245, 128, 32)
PINK = (255, 150, 165)
YELLOW = (255, 205, 55)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def span(y, x1, x2, col, alpha=255):
    if y < 0 or y >= H:
        return
    x1 = max(0, int(x1)); x2 = min(W - 1, int(x2))
    if x2 < x1:
        return
    base = (y * W + x1) * 3
    n = x2 - x1 + 1
    if alpha >= 255:
        buf[base:base + n * 3] = bytes(col) * n
    else:
        a = alpha / 255.0
        ia = 1.0 - a
        r, g, b = col
        for i in range(base, base + n * 3, 3):
            buf[i] = int(buf[i] * ia + r * a)
            buf[i + 1] = int(buf[i + 1] * ia + g * a)
            buf[i + 2] = int(buf[i + 2] * ia + b * a)


def rect(x, y, w, h, col, alpha=255):
    x, y, w, h = x * S, y * S, w * S, h * S
    for yy in range(int(y), int(y + h)):
        span(yy, x, x + w - 1, col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=255):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    y0, y1 = int(cy - ry), int(cy + ry)
    for yy in range(y0, y1 + 1):
        t = (yy - cy) / ry if ry else 0
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(max(0.0, 1 - t * t))
        span(yy, cx - dx, cx + dx, col, alpha)


def circle(cx, cy, r, col, alpha=255):
    ellipse(cx, cy, r, r, col, alpha)


def poly(pts, col, alpha=255):
    p = [(x * S, y * S) for x, y in pts]
    ys = [q[1] for q in p]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(p)):
            x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i], xs[i + 1], col, alpha)


def line(x1, y1, x2, y2, w, col, alpha=255):
    d = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(d * S / max(1.0, w * S * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col, alpha)


def curve(pts, w, col, alpha=255):
    if len(pts) == 3:
        p0, p1, p2 = pts
        f = lambda t: ((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                       (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])
    else:
        p0, p1, p2, p3 = pts
        f = lambda t: ((1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0],
                       (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1])
    prev = f(0)
    for i in range(1, 61):
        cur = f(i / 60)
        line(prev[0], prev[1], cur[0], cur[1], w, col, alpha)
        prev = cur


def rrect(x, y, w, h, r, col, alpha=255):
    rect(x + r, y, w - 2 * r, h, col, alpha)
    rect(x, y + r, w, h - 2 * r, col, alpha)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, col, alpha)


def outlined_ellipse(cx, cy, rx, ry, col, ow=5):
    ellipse(cx, cy, rx + ow, ry + ow, INK)
    ellipse(cx, cy, rx, ry, col)


def drop(x, y, s, col=(90, 190, 245)):
    poly([(x, y - s * 1.7), (x - s * 0.72, y + s * 0.25), (x + s * 0.72, y + s * 0.25)], col)
    circle(x, y + s * 0.25, s * 0.78, col)
    circle(x - s * 0.28, y + s * 0.1, s * 0.22, WHITE, 220)


def cone(x, y, s, scoop, scoop2=None, tilt=0):
    """Ice cream cone, scoop centre at (x,y), s = scoop radius."""
    dx = tilt
    poly([(x - s * 0.78 + dx * 0.2, y + s * 0.45), (x + s * 0.78 + dx * 0.2, y + s * 0.45),
          (x + dx, y + s * 2.9)], INK)
    poly([(x - s * 0.68 + dx * 0.2, y + s * 0.52), (x + s * 0.68 + dx * 0.2, y + s * 0.52),
          (x + dx, y + s * 2.72)], (222, 158, 82))
    for t in (0.25, 0.5, 0.75):
        yy = y + s * (0.45 + 2.45 * t)
        hw = s * 0.66 * (1 - t)
        line(x - hw + dx * (0.2 + 0.8 * t), yy, x + hw + dx * (0.2 + 0.8 * t), yy, 3, (178, 112, 52), 160)
    line(x - s * 0.42, y + s * 0.62, x + dx * 0.9, y + s * 2.45, 3, (178, 112, 52), 130)
    line(x + s * 0.42, y + s * 0.62, x + dx * 1.1, y + s * 2.45, 3, (178, 112, 52), 130)
    ellipse(x + dx * 0.2, y + s * 0.48, s * 0.82, s * 0.2, (240, 180, 100))
    if scoop2:
        circle(x, y - s * 0.85, s * 0.72, INK)
        circle(x, y - s * 0.85, s * 0.72 - 4, scoop2)
        circle(x - s * 0.25, y - s * 1.1, s * 0.2, WHITE, 140)
    circle(x, y, s + 4, INK)
    circle(x, y, s, scoop)
    for a in range(0, 360, 45):
        circle(x + s * 0.82 * math.cos(math.radians(a + 20)),
               y + s * 0.82 * math.sin(math.radians(a + 20)), s * 0.3, scoop)
    circle(x - s * 0.35, y - s * 0.4, s * 0.24, WHITE, 150)
    ellipse(x + s * 0.55, y + s * 0.95, s * 0.16, s * 0.5, scoop)
    circle(x + s * 0.55, y + s * 1.45, s * 0.17, scoop)


def cloud(x, y, s, alpha=255):
    for dx, dy, r in ((0, 0, 42), (-45, 8, 32), (45, 8, 34), (-18, -16, 30), (22, -14, 28)):
        circle(x + dx * s, y + dy * s, r * s, WHITE, alpha)
    ellipse(x, y + 16 * s, 78 * s, 20 * s, WHITE, alpha)


def draw():
    # ---- sky ----
    for yy in range(0, 470):
        t = yy / 470
        rect(0, yy, 1024, 1, lerp((38, 150, 225), (178, 231, 250), t ** 1.15))
    # sun glow + rays (top right, the villain)
    sx, sy = 862, 138
    for r, a in ((215, 36), (175, 52), (140, 70)):
        circle(sx, sy, r, (255, 224, 110), a)
    for i in range(12):
        a = math.radians(i * 30 + 8)
        line(sx + 108 * math.cos(a), sy + 108 * math.sin(a),
             sx + 152 * math.cos(a), sy + 152 * math.sin(a), 17, (255, 190, 45), 235)
    circle(sx, sy, 96, INK)
    circle(sx, sy, 90, (255, 205, 55))
    circle(sx - 26, sy - 30, 34, (255, 228, 130))
    # smug sun face behind shades
    rrect(sx - 66, sy - 34, 56, 40, 16, INK)
    rrect(sx + 12, sy - 34, 56, 40, 16, INK)
    line(sx - 12, sy - 22, sx + 14, sy - 22, 9, INK)
    line(sx - 58, sy - 26, sx - 34, sy - 8, 7, WHITE, 200)
    line(sx + 20, sy - 26, sx + 44, sy - 8, 7, WHITE, 200)
    curve([(sx - 30, sy + 34), (sx + 6, sy + 58), (sx + 44, sy + 26)], 8, (176, 105, 20))
    circle(sx - 58, sy + 26, 13, (255, 160, 90), 190)
    circle(sx + 62, sy + 26, 13, (255, 160, 90), 190)

    cloud(150, 105, 1.0)
    cloud(455, 72, 0.72, 235)
    cloud(660, 205, 0.55, 200)
    for bx, by, bs in ((250, 205, 15), (310, 235, 11), (585, 150, 12)):
        curve([(bx - bs, by), (bx - bs * 0.3, by - bs * 0.7), (bx, by)], 4, INK, 180)
        curve([(bx, by), (bx + bs * 0.3, by - bs * 0.7), (bx + bs, by)], 4, INK, 180)

    # ---- sea ----
    for yy in range(400, 585):
        t = (yy - 400) / 185
        rect(0, yy, 1024, 1, lerp((22, 165, 190), (64, 205, 205), t))
    for i in range(46):
        gx = 790 + ((i * 67) % 190) - 60
        gy = 420 + (i * 37) % 145
        line(gx, gy, gx + 16 + (i * 13) % 34, gy, 5, (255, 240, 170), 170)
    for i in range(30):
        gx = (i * 173) % 980 + 15
        gy = 425 + (i * 53) % 140
        line(gx, gy, gx + 24 + (i % 4) * 8, gy, 4, WHITE, 130)
    # little sailboat, far left
    poly([(92, 470), (92, 408), (140, 470)], WHITE)
    poly([(84, 470), (84, 424), (50, 470)], (255, 225, 225))
    poly([(42, 476), (150, 476), (128, 500), (62, 500)], RED)
    line(88, 402, 88, 478, 5, BROWN_D)

    # ---- sand ----
    for yy in range(560, 1024):
        t = (yy - 560) / 464
        rect(0, yy, 1024, 1, lerp((253, 228, 168), (246, 196, 118), t))
    for x in range(0, 1024, 4):
        yy = 566 + 13 * math.sin(x / 95.0) + 6 * math.sin(x / 37.0)
        circle(x, yy, 15, WHITE, 235)
        circle(x, yy + 17, 11, WHITE, 150)
    for i in range(240):
        circle((i * 389 + 71) % 1010 + 6, 610 + (i * 211) % 400, 2.4, (222, 170, 100), 150)
    for fx, fy in ((150, 900), (196, 936), (140, 968), (880, 930), (925, 966)):
        ellipse(fx, fy, 11, 17, (226, 176, 105), 170)

    # background beach umbrella, far left
    line(118, 700, 96, 548, 8, BROWN_D)
    for i in range(6):
        a1 = math.radians(180 + i * 30); a2 = math.radians(180 + (i + 1) * 30)
        poly([(96, 544),
              (96 + 118 * math.cos(a1), 552 + 62 * math.sin(a1)),
              (96 + 118 * math.cos(a2), 552 + 62 * math.sin(a2))],
             RED if i % 2 == 0 else WHITE)
    circle(96, 500, 9, RED_D)
    poly([(28, 742), (168, 722), (196, 782), (48, 806)], TEAL)
    poly([(48, 756), (182, 736), (192, 756), (58, 778)], WHITE)
    circle(210, 760, 34, INK)
    circle(210, 760, 30, WHITE)
    poly([(210, 730), (238, 748), (226, 786), (210, 760)], RED)
    poly([(210, 730), (184, 750), (194, 788), (210, 760)], YELLOW)
    circle(210, 760, 9, TEAL)

    ellipse(430, 918, 270, 42, (196, 140, 78), 120)
    ellipse(812, 918, 185, 34, (196, 140, 78), 120)

    # ================= ICE CREAM CART (right) =================
    line(688, 640, 688, 430, 10, TEAL_D)
    line(940, 640, 940, 430, 10, TEAL_D)
    rrect(664, 622, 300, 238, 26, INK)
    rrect(670, 628, 288, 226, 22, CREAM)
    for i in range(6):
        if i % 2 == 0:
            rect(692 + i * 44, 700, 24, 140, (255, 205, 205))
    rrect(664, 622, 300, 34, 16, TEAL)
    rrect(670, 626, 288, 24, 12, (46, 196, 200))
    # glass case with tubs
    rrect(690, 520, 248, 112, 18, INK)
    rrect(696, 526, 236, 100, 14, (205, 242, 250))
    for i, c in enumerate([(255, 130, 160), (150, 225, 170), (255, 205, 90), (170, 160, 245)]):
        tx = 726 + i * 58
        ellipse(tx, 578, 27, 20, INK)
        ellipse(tx, 576, 24, 17, c)
        circle(tx - 8, 568, 7, WHITE, 170)
        poly([(tx - 25, 582), (tx + 25, 582), (tx + 19, 620), (tx - 19, 620)], (240, 248, 252))
    line(712, 540, 770, 612, 10, WHITE, 120)
    line(800, 540, 842, 600, 8, WHITE, 100)
    # striped scalloped awning
    for i in range(7):
        x0 = 648 + i * 47
        col = RED if i % 2 == 0 else WHITE
        poly([(x0, 468), (x0 + 47, 468), (x0 + 38, 402), (x0 + 9, 402)], col)
        circle(x0 + 23, 470, 23, col)
    ellipse(812, 402, 168, 16, RED_D)
    ellipse(812, 398, 168, 14, RED)
    circle(812, 378, 13, INK)
    circle(812, 378, 10, YELLOW)
    # cone sign on cart front (no text, just a proud cone)
    circle(814, 756, 62, INK)
    circle(814, 756, 56, WHITE)
    cone(814, 730, 30, PINK, (150, 225, 170))
    for i, c in enumerate(((255, 205, 90), (170, 160, 245))):
        cone(700 + i * 6, 492 - i * 4, 17, c)
    # wheel + leg + handle
    circle(742, 884, 44, INK)
    circle(742, 884, 34, (90, 100, 112))
    circle(742, 884, 13, (210, 220, 228))
    for a in range(0, 360, 60):
        line(742, 884, 742 + 30 * math.cos(math.radians(a)),
             884 + 30 * math.sin(math.radians(a)), 6, (210, 220, 228))
    line(912, 856, 928, 916, 12, TEAL_D)
    line(664, 700, 612, 736, 11, TEAL_D)
    circle(610, 738, 11, BROWN)

    # ================= SNOWMAN =================
    ellipse(428, 912, 252, 52, INK)
    ellipse(428, 908, 246, 48, (150, 216, 248))
    ellipse(400, 900, 180, 34, (196, 238, 255))
    ellipse(330, 892, 66, 13, WHITE, 200)
    ellipse(545, 922, 52, 10, WHITE, 170)
    for px, py, pr in ((238, 896, 17), (622, 884, 14), (578, 936, 11), (272, 934, 10)):
        circle(px, py, pr + 4, INK)
        circle(px, py, pr, WHITE)
        circle(px - pr * 0.3, py - pr * 0.3, pr * 0.3, SNOW_SH)

    # stick arm behind body, waving bravely (left)
    line(318, 640, 196, 520, 17, BROWN_D)
    line(196, 520, 158, 462, 12, BROWN_D)
    line(196, 520, 238, 452, 12, BROWN_D)
    line(196, 520, 196, 448, 11, BROWN_D)
    circle(196, 520, 10, BROWN_D)

    # body: sagging, melting blob (outline pass, then fill pass)
    body = [(428, 700, 196, 205), (428, 812, 222, 118), (330, 760, 105, 130), (528, 760, 105, 130)]
    for cx, cy, rx, ry in body:
        ellipse(cx, cy, rx + 6, ry + 6, INK)
    for cx, cy, rx, ry in body:
        ellipse(cx, cy, rx, ry, WHITE)
    ellipse(486, 786, 168, 150, SNOW_SH, 200)
    ellipse(452, 762, 172, 156, WHITE)
    # melt drips down the body sides
    for dx, dy, ln in ((252, 700, 120), (606, 690, 96), (300, 800, 70)):
        ellipse(dx, dy + ln / 2, 17, ln / 2 + 8, INK)
        ellipse(dx, dy + ln / 2, 12, ln / 2 + 3, (225, 245, 255))
        circle(dx, dy + ln + 8, 13, (225, 245, 255))
    # apron: he is on the job
    poly([(352, 612), (508, 612), (548, 846), (312, 846)], INK)
    poly([(360, 618), (500, 618), (538, 838), (322, 838)], (255, 248, 232))
    for i in range(5):
        x0 = 348 + i * 38
        poly([(x0, 618), (x0 + 19, 618), (x0 + 8, 838), (x0 - 12, 838)], (255, 214, 214), 200)
    line(360, 618, 500, 618, 7, RED)
    rrect(452, 748, 74, 62, 10, INK)
    rrect(457, 753, 64, 52, 8, TEAL)
    cone(489, 738, 17, (150, 225, 170))
    # bow tie at the neck
    poly([(428, 578), (378, 552), (378, 606)], RED)
    poly([(428, 578), (478, 552), (478, 606)], RED)
    poly([(428, 578), (386, 560), (386, 598)], RED_D)
    poly([(428, 578), (470, 560), (470, 598)], RED_D)
    circle(428, 578, 17, INK)
    circle(428, 578, 13, RED_D)
    for by in (668, 724):
        circle(326, by, 13, INK)
        circle(322, by - 4, 4, WHITE, 200)

    # right stick arm offering a cone to the customer, fingers gripping it
    line(560, 650, 664, 592, 17, BROWN_D)
    cone(682, 492, 40, PINK, (255, 205, 90), tilt=6)
    line(664, 592, 694, 556, 11, BROWN_D)
    line(664, 592, 706, 596, 11, BROWN_D)
    line(664, 592, 688, 620, 11, BROWN_D)

    # ---- head ----
    for hx in (300, 352, 508, 556):
        curve([(hx, 300), (hx - 16, 252), (hx + 14, 210), (hx, 164)], 7, (255, 150, 60), 170)
    outlined_ellipse(428, 428, 138, 130, WHITE, 6)
    ellipse(478, 478, 96, 82, SNOW_SH, 190)
    ellipse(446, 452, 104, 94, WHITE)
    ellipse(300, 500, 16, 52, INK)
    ellipse(300, 500, 11, 47, (225, 245, 255))
    circle(300, 556, 14, (225, 245, 255))
    ellipse(470, 556, 12, 34, (225, 245, 255))
    circle(470, 594, 11, (225, 245, 255))
    # vendor paper cap, tilted and already soggy
    poly([(330, 348), (522, 322), (498, 262), (362, 282)], INK)
    poly([(338, 342), (514, 317), (492, 270), (368, 288)], WHITE)
    for i in range(4):
        x0 = 372 + i * 36
        poly([(x0, 284 - i * 4), (x0 + 18, 282 - i * 4),
              (x0 + 26, 332 - i * 5), (x0 + 8, 334 - i * 5)], RED, 230)
    line(330, 348, 522, 322, 10, RED_D)
    ellipse(524, 330, 20, 30, (225, 245, 255))
    circle(524, 366, 12, (225, 245, 255))

    # face: brave grin, eyes glancing up at the sun
    curve([(348, 402), (378, 382), (408, 398)], 9, INK)
    curve([(452, 394), (482, 374), (512, 390)], 9, INK)
    for ex, ey in ((380, 432), (482, 424)):
        ellipse(ex, ey, 21, 26, INK)
        ellipse(ex, ey, 16, 21, WHITE)
        circle(ex + 6, ey - 7, 10, INK)
        circle(ex + 9, ey - 11, 3.6, WHITE)
    ellipse(338, 492, 30, 19, (255, 130, 130), 205)
    ellipse(528, 480, 30, 19, (255, 130, 130), 205)
    # drooping carrot nose, wilting in the heat: fat base, sagging tip
    poly([(416, 444), (452, 496), (584, 552)], INK)
    poly([(424, 452), (448, 490), (570, 544)], ORANGE)
    ellipse(432, 470, 13, 24, (255, 158, 64))
    line(472, 484, 480, 506, 6, (196, 92, 22))
    line(512, 504, 518, 522, 6, (196, 92, 22))
    drop(578, 572, 11, (255, 170, 80))
    # big brave open grin, pretending all is fine
    curve([(348, 500), (392, 548), (438, 552)], 10, INK)
    ellipse(442, 536, 46, 34, INK)
    ellipse(442, 534, 40, 28, (140, 52, 58))
    ellipse(442, 552, 26, 13, (255, 130, 150))
    rrect(410, 510, 64, 20, 8, WHITE)
    for tx in (426, 442, 458):
        line(tx, 512, tx, 528, 3.5, (190, 205, 215))
    # sweat drops flying off
    drop(272, 392, 15)
    drop(238, 452, 12)
    drop(592, 392, 14)
    drop(618, 462, 11)
    drop(330, 300, 11)

    # ================= CUSTOMERS =================
    # crab, front left, holding a coin up hopefully
    ellipse(150, 902, 92, 24, (196, 140, 78), 120)
    for lx, ly, a in ((84, 884, -1), (76, 910, -1), (216, 884, 1), (224, 910, 1)):
        curve([(150 + a * 52, ly - 12), (lx + a * 6, ly - 26), (lx, ly + 8)], 11, RED_D)
    outlined_ellipse(150, 876, 64, 44, (244, 96, 72), 5)
    ellipse(150, 892, 44, 26, (255, 150, 110))
    curve([(202, 852), (248, 812), (262, 772)], 15, RED_D)
    circle(268, 752, 30, INK); circle(268, 752, 25, (244, 96, 72))
    poly([(268, 752), (300, 716), (306, 758)], (244, 96, 72))
    circle(292, 716, 21, INK); circle(292, 716, 17, YELLOW)
    circle(292, 716, 10, (255, 228, 130))
    curve([(98, 852), (58, 824), (48, 792)], 15, RED_D)
    circle(46, 774, 25, INK); circle(46, 774, 20, (244, 96, 72))
    poly([(46, 774), (22, 744), (16, 782)], (244, 96, 72))
    line(128, 840, 118, 800, 8, RED_D)
    line(172, 840, 182, 800, 8, RED_D)
    for ex, ey in ((118, 792), (184, 792)):
        circle(ex, ey, 17, INK); circle(ex, ey, 13, WHITE)
        circle(ex + 5, ey - 5, 6.5, INK); circle(ex + 7, ey - 8, 2.4, WHITE)
    curve([(132, 884), (150, 896), (170, 884)], 6, INK)
    ellipse(112, 876, 13, 8, (255, 130, 130), 200)
    ellipse(190, 876, 13, 8, (255, 130, 130), 200)

    # seagull, front right, already enjoying a cone
    ellipse(884, 946, 86, 20, (196, 140, 78), 120)
    line(866, 918, 862, 950, 7, ORANGE)
    line(900, 918, 904, 950, 7, ORANGE)
    line(848, 952, 876, 952, 7, ORANGE)
    line(890, 952, 918, 952, 7, ORANGE)
    outlined_ellipse(884, 866, 66, 56, WHITE, 5)
    ellipse(902, 880, 44, 36, (205, 222, 235))
    ellipse(884, 872, 50, 42, WHITE)
    curve([(902, 838), (952, 868), (916, 912)], 26, (170, 195, 215))
    circle(838, 798, 40, INK)
    circle(838, 798, 35, WHITE)
    poly([(806, 800), (748, 818), (806, 828)], INK)
    poly([(806, 804), (760, 818), (806, 824)], ORANGE)
    circle(828, 790, 8, INK)
    circle(831, 787, 2.8, WHITE)
    ellipse(856, 816, 14, 9, (255, 150, 150), 190)
    cone(806, 884, 20, (170, 160, 245))

    # starfish + shells in the foreground sand
    cx, cy = 392, 972
    pts = []
    for i in range(10):
        a = math.radians(-90 + i * 36)
        r = 34 if i % 2 == 0 else 15
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a) * 0.82))
    poly(pts, INK)
    poly([(cx + (x - cx) * 0.86, cy + (y - cy) * 0.86) for x, y in pts], (255, 150, 80))
    for dx, dy in ((0, 0), (-14, 6), (14, 6), (0, -16)):
        circle(cx + dx, cy + dy, 3.4, (255, 220, 180))
    for shx, shy, c in ((648, 966, (255, 200, 215)), (96, 640, (255, 230, 200)), (700, 646, (255, 200, 215))):
        ellipse(shx, shy, 20, 14, INK)
        ellipse(shx, shy - 2, 16, 11, c)
        line(shx - 10, shy + 6, shx, shy - 10, 3, (210, 150, 160))
        line(shx + 10, shy + 6, shx, shy - 10, 3, (210, 150, 160))


def downsample():
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4] + 2) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5] + 2) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), downsample())


if __name__ == "__main__":
    main()
