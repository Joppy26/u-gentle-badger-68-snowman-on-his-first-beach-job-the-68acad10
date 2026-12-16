#!/usr/bin/env python3
"""A snowman on his first day as a beach ice-cream seller.

Original deterministic picture program, standard library only.
The scene is drawn on a 2x supersampled RGB buffer with hand-written
raster helpers, box-downsampled to 1024x1024, and written as a PNG
with zlib + struct. No randomness except a fixed seed for sand
speckles, so every run produces byte-identical output.

Design notes: the joke has to read at thumbnail size, so the snowman
is huge and central, white against saturated summer colour. The
"bravely not melting" story is told by the grin and thumbs-up arm
fighting against the drooping carrot nose, sweat drops, drips and
the puddle he is standing in. He holds a cone out toward a crab
customer so the job reads instantly.
"""

import math
import os
import random
import struct
import zlib

SIZE = 1024          # final picture is SIZE x SIZE
SS = 2               # supersample factor for smooth edges
W = SIZE * SS
H = SIZE * SS


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """RGB pixel buffer; all drawing coords are in 1024-space."""

    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def _span(self, y, x0, x1, color, alpha):
        """Fill one scaled row segment [x0, x1) at scaled row y."""
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0
        if alpha >= 1.0:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            inv = 1.0 - alpha
            r, g, b = color
            buf = self.buf
            for i in range(base, base + n * 3, 3):
                buf[i] = round(r * alpha + buf[i] * inv)
                buf[i + 1] = round(g * alpha + buf[i + 1] * inv)
                buf[i + 2] = round(b * alpha + buf[i + 2] * inv)

    def rect(self, x, y, w, h, color, alpha=1.0):
        x0, x1 = round(x * SS), round((x + w) * SS)
        for yy in range(round(y * SS), round((y + h) * SS)):
            self._span(yy, x0, x1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        # Row-wise fill: each row's half-width comes from the ellipse eq.
        y0, y1 = round((cy - ry) * SS), round((cy + ry) * SS)
        for yy in range(y0, y1):
            t = ((yy + 0.5) / SS - cy) / ry
            if abs(t) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self._span(yy, round((cx - dx) * SS), round((cx + dx) * SS),
                       color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, points, color, alpha=1.0):
        # Scanline fill with edge intersections per row.
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        for yy in range(max(0, int(min(ys))), min(H, int(max(ys)) + 1)):
            yc = yy + 0.5
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    nodes.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, round(nodes[i]), round(nodes[i + 1]),
                           color, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=1.0):
        # Thick round-capped segment via distance-to-segment test.
        r = width / 2.0
        minx, maxx = min(x1, x2) - r, max(x1, x2) + r
        miny, maxy = min(y1, y2) - r, max(y1, y2) + r
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy or 1.0
        for yy in range(round(miny * SS), round(maxy * SS)):
            py = (yy + 0.5) / SS
            row_lo = None
            for xx in range(round(minx * SS), round(maxx * SS)):
                px = (xx + 0.5) / SS
                t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy)
                                 / length2))
                ddx = px - (x1 + t * dx)
                ddy = py - (y1 + t * dy)
                inside = ddx * ddx + ddy * ddy <= r * r
                if inside and row_lo is None:
                    row_lo = xx
                elif not inside and row_lo is not None:
                    self._span(yy, row_lo, xx, color, alpha)
                    row_lo = None
            if row_lo is not None:
                self._span(yy, row_lo, round(maxx * SS), color, alpha)

    def polyline(self, points, width, color, alpha=1.0):
        for i in range(len(points) - 1):
            self.line(points[i][0], points[i][1],
                      points[i + 1][0], points[i + 1][1],
                      width, color, alpha)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, width, color,
            alpha=1.0):
        steps = max(8, int(abs(end_deg - start_deg) / 4))
        pts = []
        for i in range(steps + 1):
            a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color, alpha)

    def rounded_rect(self, x, y, w, h, rad, color, alpha=1.0):
        for yy in range(round(y * SS), round((y + h) * SS)):
            py = (yy + 0.5) / SS
            if py < y + rad:
                dy = (y + rad) - py
            elif py > y + h - rad:
                dy = py - (y + h - rad)
            else:
                dy = 0.0
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy)) \
                if dy else 0.0
            self._span(yy, round((x + inset) * SS),
                       round((x + w - inset) * SS), color, alpha)

    def gradient_rows(self, y0, y1, top, bottom):
        """Vertical gradient band, full width (sky / sea / sand base)."""
        for y in range(y0, y1):
            t = (y - y0) / max(1, (y1 - y0 - 1))
            color = lerp(top, bottom, t)
            for yy in range(y * SS, (y + 1) * SS):
                self._span(yy, 0, W, color, 1.0)


# Palette: saturated summer colours so the white snowman pops.
SKY_TOP = (38, 165, 245)
SKY_LOW = (178, 235, 252)
SEA_TOP = (0, 172, 193)
SEA_LOW = (0, 131, 143)
SAND_TOP = (255, 224, 150)
SAND_LOW = (244, 190, 96)
SUN = (255, 213, 56)
SUN_EDGE = (255, 167, 38)
SNOW = (255, 255, 255)
SNOW_SHADE = (196, 226, 246)
OUTLINE = (38, 64, 92)
CARROT = (245, 124, 22)
CARROT_DARK = (214, 92, 8)
TWIG = (94, 58, 32)
RED = (239, 71, 71)
TEAL = (0, 166, 166)
PINK = (255, 128, 171)
CHEEK = (255, 160, 170)
CREAM = (255, 248, 225)
CONE = (222, 160, 84)
CONE_DARK = (178, 118, 52)
CRAB = (238, 83, 60)
CRAB_DARK = (196, 52, 36)
WATER_DROP = (79, 195, 247)


def draw_background(c):
    c.gradient_rows(0, 430, SKY_TOP, SKY_LOW)
    # Sun with chunky rays, top right: the villain of the piece.
    sx, sy = 858, 148
    for i in range(12):
        a = math.radians(i * 30 + 8)
        c.line(sx + 96 * math.cos(a), sy + 96 * math.sin(a),
               sx + 140 * math.cos(a), sy + 140 * math.sin(a),
               17, SUN_EDGE)
    c.circle(sx, sy, 92, SUN_EDGE)
    c.circle(sx, sy, 80, SUN)
    c.circle(sx - 28, sy - 22, 11, OUTLINE)   # smug sun face
    c.circle(sx + 30, sy - 22, 11, OUTLINE)
    c.arc(sx, sy + 6, 36, 26, 15, 165, 9, OUTLINE)
    c.ellipse(sx - 48, sy + 14, 15, 9, (255, 170, 60))
    c.ellipse(sx + 50, sy + 14, 15, 9, (255, 170, 60))
    # Two soft clouds.
    for cx, cy, s in ((180, 120, 1.0), (560, 82, 0.7)):
        for dx, dy, r in ((-58, 12, 40), (0, -12, 54), (58, 12, 42),
                          (0, 18, 48)):
            c.circle(cx + dx * s, cy + dy * s, r * s, (255, 255, 255), 0.92)
    # Sea with a wavy top edge, then foam scallops.
    sea_pts = [(x, 418 + 10 * math.sin(x / 90.0)) for x in range(0, 1025, 32)]
    c.polygon(sea_pts + [(1024, 640), (0, 640)], SEA_TOP)
    c.gradient_rows(500, 640, SEA_TOP, SEA_LOW)
    for x in range(30, 1024, 86):            # foam arcs on the water
        c.arc(x, 478 + 14 * math.sin(x / 70.0), 30, 11, 180, 360, 7,
              (224, 250, 252), 0.85)
    for x in range(70, 1024, 120):
        c.arc(x, 548 + 12 * math.cos(x / 80.0), 38, 12, 180, 360, 7,
              (190, 242, 248), 0.7)
    # Sand with a wavy shoreline and a foam lip where sea meets sand.
    sand_pts = [(x, 612 + 16 * math.sin(x / 130.0 + 1.2))
                for x in range(0, 1025, 32)]
    c.polygon(sand_pts + [(1024, 1024), (0, 1024)], SAND_TOP)
    c.gradient_rows(720, 1024, SAND_TOP, SAND_LOW)
    foam_pts = [(x, 606 + 16 * math.sin(x / 130.0 + 1.2))
                for x in range(0, 1025, 32)]
    c.polyline(foam_pts, 13, (255, 255, 255), 0.9)
    # Seeded speckles so the sand is not a flat slab.
    rng = random.Random(68)
    for _ in range(260):
        x = rng.uniform(8, 1016)
        y = rng.uniform(660, 1012)
        c.ellipse(x, y, rng.uniform(2.5, 5.5), rng.uniform(1.5, 3),
                  (222, 168, 92), 0.55)
    # A seagull cruising top-left, unbothered by the heat.
    gx, gy = 692, 262
    c.ellipse(gx, gy, 44, 20, (255, 255, 255))
    c.circle(gx + 40, gy - 12, 17, (255, 255, 255))
    c.polygon([(gx + 54, gy - 16), (gx + 82, gy - 8), (gx + 54, gy - 2)],
              CARROT)
    c.circle(gx + 44, gy - 15, 3.5, OUTLINE)
    c.arc(gx - 6, gy - 8, 52, 34, 195, 330, 13, (214, 232, 244))
    c.line(gx - 40, gy + 2, gx - 70, gy - 8, 10, (214, 232, 244))


def draw_umbrella_and_cart(c):
    # Striped beach umbrella shading the cart (and failing the snowman).
    ux, uy = 268, 318
    c.line(ux + 6, uy, ux + 30, 806, 13, (120, 82, 48))
    # Canopy: alternating wedges fanned from the hub.
    for i in range(8):
        a0 = math.radians(180 + i * 22.5)
        a1 = math.radians(180 + (i + 1) * 22.5)
        pts = [(ux, uy)]
        for k in range(7):
            a = a0 + (a1 - a0) * k / 6
            pts.append((ux + 296 * math.cos(a), uy + 168 * math.sin(a)))
        c.polygon(pts, RED if i % 2 == 0 else CREAM)
    # Scalloped rim + finial.
    for i in range(8):
        a = math.radians(180 + (i + 0.5) * 22.5)
        c.circle(ux + 296 * math.cos(a), uy + 168 * math.sin(a), 17,
                 RED if i % 2 == 0 else CREAM)
    c.line(ux, uy - 4, ux, uy - 44, 10, (120, 82, 48))
    c.circle(ux, uy - 52, 13, RED)
    # Ice-cream cart: cooler box, lid, big wheel, handle.
    c.ellipse(238, 892, 168, 26, (190, 130, 60), 0.45)     # ground shadow
    c.rounded_rect(96, 664, 288, 176, 26, TEAL)
    c.rounded_rect(96, 664, 288, 58, 26, (224, 250, 252))
    c.rect(96, 700, 288, 10, (0, 128, 128))
    c.rounded_rect(126, 744, 228, 66, 16, (0, 140, 140))
    # Three display scoops on the lid, no lettering needed.
    for cx, col in ((162, PINK), (240, (255, 241, 190)),
                    (318, (129, 199, 132))):
        c.polygon([(cx - 26, 668), (cx + 26, 668), (cx, 724)], CONE)
        c.circle(cx, 648, 34, col)
        c.circle(cx - 12, 636, 10, (255, 255, 255), 0.65)
    c.circle(176, 856, 46, OUTLINE)                        # wheel
    c.circle(176, 856, 30, (207, 216, 220))
    c.circle(176, 856, 11, RED)
    c.line(384, 712, 452, 668, 14, (120, 82, 48))          # push handle
    c.line(452, 668, 452, 700, 14, (120, 82, 48))
    c.line(330, 840, 330, 888, 13, OUTLINE)                # support leg



def snowball(c, cx, cy, rx, ry):
    """One snowball: dark outline, white body, blue crescent shading."""
    c.ellipse(cx, cy, rx + 7, ry + 7, OUTLINE)
    c.ellipse(cx, cy, rx, ry, SNOW_SHADE)
    # White shifted up-left leaves shade showing bottom-right.
    c.ellipse(cx - rx * 0.09, cy - ry * 0.10, rx * 0.94, ry * 0.94, SNOW)
    c.ellipse(cx - rx * 0.38, cy - ry * 0.42, rx * 0.30, ry * 0.18,
              (255, 255, 255), 0.9)


def drip(c, x, y, length, w=13):
    """A melting drip: stem plus round blob at the end."""
    c.line(x, y, x, y + length, w, WATER_DROP, 0.9)
    c.circle(x, y + length + w * 0.4, w * 0.72, WATER_DROP, 0.9)
    c.circle(x - w * 0.22, y + length, w * 0.22, (255, 255, 255), 0.9)


def sweat_drop(c, x, y, s=1.0):
    c.polygon([(x, y - 26 * s), (x - 15 * s, y + 8 * s),
               (x + 15 * s, y + 8 * s)], WATER_DROP)
    c.circle(x, y + 8 * s, 15 * s, WATER_DROP)
    c.circle(x - 5 * s, y + 4 * s, 4.5 * s, (255, 255, 255), 0.9)


def draw_snowman(c):
    cx = 548
    # The puddle he insists is not his: drawn first, he stands in it.
    c.ellipse(cx, 934, 272, 54, (120, 200, 240), 0.85)
    c.ellipse(cx - 40, 926, 196, 38, (165, 222, 250), 0.9)
    c.arc(cx - 120, 930, 62, 14, 160, 340, 7, (255, 255, 255), 0.85)
    c.arc(cx + 130, 942, 48, 11, 160, 340, 6, (255, 255, 255), 0.8)
    # Stick arms behind the body. Left arm waves bravely overhead.
    # Revision: hand moved right of the umbrella pole so the wave
    # reads as an arm, not as part of the pole.
    c.line(cx - 118, 586, cx - 208, 478, 17, TWIG)
    c.line(cx - 208, 478, cx - 234, 382, 15, TWIG)
    for dx, dy in ((-34, -52), (-4, -64), (28, -50)):      # twig fingers
        c.line(cx - 234, 382, cx - 234 + dx, 382 + dy, 11, TWIG)
    drip(c, cx - 208, 486, 34, 11)                          # arm is melting
    # Right arm reaches out, offering a cone to the crab customer.
    c.line(cx + 118, 600, cx + 252, 548, 17, TWIG)
    for dx, dy in ((30, -26), (40, 2), (28, 28)):
        c.line(cx + 252, 548, cx + 252 + dx, 548 + dy, 11, TWIG)
    # Body: base, torso, head.
    snowball(c, cx, 792, 196, 152)
    snowball(c, cx, 592, 152, 142)
    snowball(c, cx, 392, 128, 120)
    # Vendor apron on the torso with a pocket: he dressed for the job.
    c.polygon([(cx - 88, 512), (cx + 88, 512), (cx + 112, 706),
               (cx - 112, 706)], (178, 235, 242))
    c.polygon([(cx - 88, 512), (cx + 88, 512), (cx + 96, 566),
               (cx - 96, 566)], TEAL)
    c.rounded_rect(cx - 44, 616, 88, 62, 12, (140, 214, 230))
    c.circle(cx - 52, 540, 10, RED)                         # apron buttons
    c.circle(cx + 52, 540, 10, RED)
    # (No coal button here: in the first render it sat under the grin
    # like a goatee blob and muddied the face.)
    # Straw boater, tilting as the head softens underneath it.
    c.ellipse(cx - 6, 292, 138, 30, (240, 198, 110))
    c.ellipse(cx - 6, 292, 138, 30, (240, 198, 110))
    c.polygon([(cx - 82, 292), (cx - 70, 226), (cx + 58, 218),
               (cx + 70, 292)], (247, 214, 132))
    c.polygon([(cx - 78, 292), (cx - 74, 262), (cx + 64, 256),
               (cx + 68, 292)], RED)
    c.ellipse(cx - 6, 224, 64, 14, (247, 214, 132))
    # Face: raised brave brows, wide eyes, huge grin, rosy cheeks.
    c.arc(cx - 52, 352, 34, 20, 200, 330, 10, OUTLINE)
    c.arc(cx + 54, 352, 34, 20, 210, 340, 10, OUTLINE)
    c.circle(cx - 50, 378, 15, OUTLINE)
    c.circle(cx + 52, 378, 15, OUTLINE)
    c.circle(cx - 55, 372, 5, (255, 255, 255))
    c.circle(cx + 47, 372, 5, (255, 255, 255))
    c.ellipse(cx - 88, 436, 26, 16, CHEEK, 0.85)
    c.ellipse(cx + 92, 436, 26, 16, CHEEK, 0.85)
    # Drooping carrot nose: heat is winning this one part.
    # Revision: much chunkier than the first render's thin dart, with
    # a sagging tip, so the droop reads even at thumbnail size.
    # A triangle, not a quad: with this much droop a quad's edges
    # cross and pinch the middle of the carrot to a thread.
    c.polygon([(cx - 2, 388), (cx + 140, 454), (cx + 12, 440)], CARROT)
    c.line(cx + 8, 400, cx + 96, 438, 7, (255, 170, 80))   # highlight
    c.line(cx + 42, 408, cx + 54, 438, 6, CARROT_DARK)
    c.line(cx + 80, 426, cx + 88, 446, 6, CARROT_DARK)
    drip(c, cx + 136, 456, 26, 10)                          # nose drip
    # Grin under the nose, teeth gritted with optimism.
    c.arc(cx + 6, 428, 62, 48, 18, 150, 11, OUTLINE)
    c.line(cx - 34, 466, cx + 48, 466, 7, OUTLINE, 0.55)
    # Sweat flying off, heat squiggles, chin and belly drips.
    sweat_drop(c, cx - 158, 330, 1.05)
    sweat_drop(c, cx + 164, 306, 0.85)
    sweat_drop(c, cx - 140, 428, 0.75)
    # Revision: heat squiggles beside the hat read as antennae in the
    # first render, so they are gone; sweat drops carry the heat joke.
    drip(c, cx - 30, 500, 40, 13)
    drip(c, cx + 148, 700, 52, 14)
    drip(c, cx - 176, 800, 44, 13)
    # The cone he is serving: two scoops, already dripping pink.
    hx, hy = cx + 262, 540
    c.polygon([(hx - 34, hy), (hx + 34, hy), (hx, hy + 104)], CONE)
    for i in range(-2, 3):                                  # waffle lines
        c.line(hx + i * 13 - 8, hy + 8, hx + i * 5, hy + 74, 4, CONE_DARK)
        c.line(hx + i * 13 + 8, hy + 8, hx + i * 5, hy + 74, 4, CONE_DARK)
    c.circle(hx, hy - 34, 42, (255, 241, 190))
    c.circle(hx, hy - 88, 38, PINK)
    c.circle(hx - 14, hy - 100, 11, (255, 255, 255), 0.7)
    c.circle(hx + 30, hy - 52, 13, PINK)                    # scoop drips
    c.line(hx + 34, hy - 46, hx + 34, hy - 6, 13, PINK)
    c.circle(hx - 32, hy - 44, 11, PINK)


def draw_crab(c, cx, cy, s, flip=1):
    """A small crab customer, claw up, ready to order."""
    c.ellipse(cx, cy + 44 * s, 74 * s, 14 * s, (190, 130, 60), 0.45)
    for side in (-1, 1):                                    # legs
        for i in range(3):
            c.line(cx + side * 52 * s, cy + (6 + i * 12) * s,
                   cx + side * (92 + i * 8) * s, cy + (30 + i * 10) * s,
                   9 * s, CRAB_DARK)
    c.ellipse(cx, cy, 66 * s, 44 * s, CRAB_DARK)
    c.ellipse(cx, cy - 5 * s, 60 * s, 40 * s, CRAB)
    c.ellipse(cx - 18 * s, cy - 20 * s, 26 * s, 13 * s,
              (255, 150, 120), 0.8)
    # Raised claw on the side facing the snowman, other claw down.
    up_x = cx - flip * 78 * s
    c.line(cx - flip * 48 * s, cy - 8 * s, up_x, cy - 58 * s, 15 * s, CRAB)
    c.circle(up_x, cy - 74 * s, 27 * s, CRAB)
    c.polygon([(up_x - 4 * s, cy - 92 * s), (up_x - flip * 34 * s,
               cy - 116 * s), (up_x + flip * 16 * s, cy - 96 * s)], CRAB)
    dn_x = cx + flip * 80 * s
    c.line(cx + flip * 48 * s, cy, dn_x, cy + 26 * s, 15 * s, CRAB)
    c.circle(dn_x, cy + 34 * s, 24 * s, CRAB)
    c.polygon([(dn_x, cy + 16 * s), (dn_x + flip * 34 * s, cy + 2 * s),
               (dn_x + flip * 18 * s, cy + 30 * s)], CRAB)
    for side in (-1, 1):                                    # eye stalks
        c.line(cx + side * 20 * s, cy - 36 * s, cx + side * 24 * s,
               cy - 66 * s, 8 * s, CRAB_DARK)
        c.circle(cx + side * 24 * s, cy - 72 * s, 13 * s, (255, 255, 255))
        c.circle(cx + side * 24 * s - flip * 4 * s, cy - 74 * s, 6 * s,
                 OUTLINE)
    c.arc(cx, cy + 2 * s, 24 * s, 16 * s, 20, 160, 6 * s, CRAB_DARK)


def draw_props(c):
    # Main crab customer reaching for the cone; a smaller one queues.
    draw_crab(c, 862, 872, 1.0, flip=1)
    draw_crab(c, 150, 948, 0.62, flip=-1)
    # Beach ball and bucket in the foreground corners.
    bx, by = 936, 712
    c.ellipse(bx, by + 52, 58, 13, (190, 130, 60), 0.45)
    c.circle(bx, by, 54, (255, 255, 255))
    c.polygon([(bx, by - 54), (bx + 50, by + 22), (bx + 6, by + 54)], RED)
    c.polygon([(bx, by - 54), (bx - 50, by + 22), (bx - 6, by + 54)], TEAL)
    c.circle(bx, by - 50, 12, SUN)
    c.polygon([(330, 928), (398, 928), (386, 996), (342, 996)], PINK)
    c.rect(324, 916, 80, 16, RED)
    c.line(398, 940, 448, 906, 11, TEAL)                     # spade
    c.ellipse(458, 900, 20, 14, TEAL)



def downsample(buf):
    """Box-average the 2x buffer down to SIZE x SIZE RGB rows."""
    rows = []
    stride = W * 3
    for y in range(SIZE):
        row = bytearray(SIZE * 3)
        top = (2 * y) * stride
        bot = top + stride
        for x in range(SIZE):
            i = top + x * 6
            j = bot + x * 6
            o = x * 3
            row[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) >> 2
            row[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1]
                          + buf[j + 4]) >> 2
            row[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2]
                          + buf[j + 5]) >> 2
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + row for row in rows)   # filter 0 per row
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def main():
    c = Canvas()
    draw_background(c)
    draw_umbrella_and_cart(c)
    draw_snowman(c)
    draw_props(c)
    data = png_bytes(downsample(c.buf))
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "entry.png"), "wb") as f:
        f.write(data)
    if os.path.isdir("/output") and os.access("/output", os.W_OK):
        with open("/output/entry.png", "wb") as f:
            f.write(data)
    print("wrote entry.png", SIZE, "x", SIZE, len(data), "bytes")


if __name__ == "__main__":
    main()
