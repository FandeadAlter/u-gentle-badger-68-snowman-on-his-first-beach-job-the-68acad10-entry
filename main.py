#!/usr/bin/env python3
"""First Shift, Still Smiling -- a snowman ice-cream seller on the beach.

Procedural picture, Python standard library only. Renders at 3x and
box-downsamples to a deterministic 1024x1024 PNG at /output/entry.png.

Creative method (12 divergent concepts, scored novelty / specificity /
instant legibility / twist / feasibility, each out of 5):
 1 lifeguard chair, whistle, melting wave        3 4 5 3 4 = 19
 2 scoops his own belly at the ice-cream cart    5 5 5 5 4 = 24
 3 crab customer with a coin, drooping carrot    4 5 4 3 5 = 21
 4 beach umbrella tilted the wrong way           3 3 4 3 5 = 18
 5 surf instructor on a melting board            3 3 3 3 3 = 15
 6 proudly rubbing sunscreen into white snow     4 4 4 4 4 = 20
 7 brave grin, bow tie floating in his puddle    4 4 5 4 5 = 22
 8 shaving his own belly for shaved ice          5 4 4 5 3 = 21
 9 every scoop is a tiny snowman head            4 4 4 4 3 = 19
10 oversized first-day cap over one eye, tray    3 5 4 3 5 = 20
11 serving customers from inside a cooler box    5 5 4 5 4 = 23
12 fanning himself with the menu, gull customer  3 4 3 3 4 = 17
Best two developed: #2 (belly scoop) and #11 (cooler box). #2 wins:
the whole snowman, face and pose stay visible, the hollow in his belly
matches the white scoop he offers, and the puddle, drooping carrot and
brave grin layer the "pretending not to melt" joke in one glance.
Supporting details borrowed from #3 (crab with coin) and #10 (first-day
badge). No text, no logos, no known characters.
"""

import math
import os
import random
import struct
import zlib

SS = 3                 # supersampling factor
SIZE = 1024            # output edge, pixels
W = SIZE * SS          # device edge

# ---------------------------------------------------------------- palette
INK    = (35, 64, 77)      # storybook outline, dark teal
SKY_T  = (84, 196, 240)
SKY_B  = (214, 246, 255)
SEA_T  = (24, 164, 196)
SEA_B  = (64, 205, 205)
SAND_T = (252, 226, 158)
SAND_B = (243, 196, 110)
SNOW   = (255, 255, 255)
SNOW_S = (178, 222, 242)   # snow shadow blue
SNOW_D = (132, 192, 226)   # deeper snow shadow / hollow
PUDDLE = (150, 216, 244)
PINK   = (244, 114, 152)
PINK_D = (219, 76, 120)
RED    = (226, 62, 72)
CREAM  = (255, 243, 214)
STRAW  = (247, 205, 105)
STRAW_D= (222, 170, 70)
BROWN  = (122, 82, 52)
BROWN_D= (94, 60, 38)
CARROT = (245, 130, 40)
CARROT_D = (214, 98, 26)
GOLD   = (250, 196, 64)
MINT   = (128, 224, 178)
CHOCO  = (140, 92, 60)
BERRY  = (168, 110, 220)
LEMON  = (255, 224, 92)
SUN    = (255, 205, 64)
SUN_D  = (248, 170, 44)
CHEEK  = (255, 168, 178)
MOUTH  = (140, 44, 54)
TONGUE = (244, 120, 140)
WHITE  = (255, 255, 255)
BLACK  = (30, 34, 40)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t + 0.5) for i in range(3))


class Canvas:
    """Tiny scanline rasteriser on a bytearray, design coords 0..1024."""

    def __init__(self):
        self.buf = bytearray(W * W * 3)
        self.clip = None          # dict device-row -> (x0, x1) device px

    # -- low level -----------------------------------------------------
    def span(self, y, x0, x1, color, alpha=255):
        """Fill device row y, device x in [x0, x1)."""
        if y < 0 or y >= W:
            return
        if self.clip is not None:
            c = self.clip.get(y)
            if c is None:
                return
            x0 = max(x0, c[0])
            x1 = min(x1, c[1])
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0
        if alpha >= 255:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            r, g, b = color
            buf = self.buf
            for i in range(base, base + n * 3, 3):
                buf[i]     = (r * alpha + buf[i]     * inv) // 255
                buf[i + 1] = (g * alpha + buf[i + 1] * inv) // 255
                buf[i + 2] = (b * alpha + buf[i + 2] * inv) // 255

    def set_clip_ellipse(self, cx, cy, rx, ry):
        clip = {}
        y0 = int((cy - ry) * SS)
        y1 = int((cy + ry) * SS)
        for y in range(max(0, y0), min(W, y1)):
            dy = ((y + 0.5) / SS - cy) / ry
            if -1.0 < dy < 1.0:
                dx = rx * math.sqrt(1.0 - dy * dy)
                clip[y] = (int((cx - dx) * SS), int((cx + dx) * SS))
        self.clip = clip

    def set_clip_polygon(self, pts):
        clip = {}
        dev = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in dev]
        for y in range(max(0, int(min(ys))), min(W, int(max(ys)) + 1)):
            yc = y + 0.5
            xs = []
            for i in range(len(dev)):
                x1, y1 = dev[i]
                x2, y2 = dev[(i + 1) % len(dev)]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            if len(xs) >= 2:
                clip[y] = (int(min(xs)), int(max(xs)))
        self.clip = clip

    def clear_clip(self):
        self.clip = None

    # -- shapes (design coords) ----------------------------------------
    def rect(self, x, y, w, h, color, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, int(x * SS), int((x + w) * SS), color, alpha)

    def vgrad(self, x, y, w, h, top, bottom):
        rows = int(h * SS)
        for i in range(rows):
            self.span(int(y * SS) + i, int(x * SS), int((x + w) * SS),
                      lerp(top, bottom, i / max(1, rows - 1)))

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        y0 = int((cy - ry) * SS)
        y1 = int((cy + ry) * SS)
        for y in range(y0, y1):
            dy = ((y + 0.5) / SS - cy) / ry
            if -1.0 < dy < 1.0:
                dx = rx * math.sqrt(1.0 - dy * dy)
                self.span(y, int((cx - dx) * SS), int((cx + dx) * SS),
                          color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def outlined_ellipse(self, cx, cy, rx, ry, fill, ow=5, ink=INK):
        self.ellipse(cx, cy, rx + ow, ry + ow, ink)
        self.ellipse(cx, cy, rx, ry, fill)

    def polygon(self, pts, color, alpha=255):
        dev = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in dev]
        edges = [(dev[i], dev[(i + 1) % len(dev)]) for i in range(len(dev))]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            yc = y + 0.5
            xs = []
            for (x1, y1), (x2, y2) in edges:
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(xs[i]), int(xs[i + 1]), color, alpha)

    def outlined_polygon(self, pts, fill, ow=5, ink=INK):
        self.polyline(pts + [pts[0]], ow * 2, ink)
        self.polygon(pts, fill)

    def line(self, p1, p2, width, color, alpha=255):
        (x1, y1), (x2, y2) = p1, p2
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
        self.circle(x1, y1, width / 2, color, alpha)
        self.circle(x2, y2, width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=255):
        for i in range(len(pts) - 1):
            self.line(pts[i], pts[i + 1], width, color, alpha)

    def bezier(self, p0, p1, p2, p3, n=40):
        pts = []
        for i in range(n + 1):
            t = i / n
            u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                        3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] +
                        3 * u * t * t * p2[1] + t**3 * p3[1]))
        return pts

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255, n=48):
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
                cy + ry * math.sin(a0 + (a1 - a0) * i / n))
               for i in range(n + 1)]
        self.polyline(pts, width, color, alpha)

    def rot_ellipse_pts(self, cx, cy, rx, ry, deg, n=64):
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(n):
            t = 2 * math.pi * i / n
            x, y = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
        return pts

    def teardrop(self, cx, cy, r, color, alpha=255, tilt=0):
        """Water drop: round bottom, tip up (tilt in degrees)."""
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            x = r * math.sin(t) * (math.sin(t / 2) ** 3) * 1.6
            y = -r * math.cos(t)
            a = math.radians(tilt)
            pts.append((cx + x * math.cos(a) - y * math.sin(a),
                        cy + x * math.sin(a) + y * math.cos(a)))
        self.polygon(pts, color, alpha)
        self.circle(cx - r * 0.28, cy + r * 0.34, r * 0.2, WHITE,
                    min(alpha, 200))

    def star(self, cx, cy, r, color, rot=-90):
        pts = []
        for i in range(10):
            rad = r if i % 2 == 0 else r * 0.45
            a = math.radians(rot + i * 36)
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        self.polygon(pts, color)

    def sparkle(self, cx, cy, r, color=WHITE, alpha=255):
        pts = []
        for i in range(8):
            rad = r if i % 2 == 0 else r * 0.22
            a = math.pi / 4 * i - math.pi / 2
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        self.polygon(pts, color, alpha)


# ------------------------------------------------------------------- scene
def draw_background(cv, rng):
    cv.vgrad(0, 0, SIZE, 430, SKY_T, SKY_B)
    # sun, top right, cheeky grin aimed at the snowman
    sx, sy = 862, 148
    for i in range(12):
        a = 2 * math.pi * i / 12 + 0.26
        long_ray = 138 if i % 2 == 0 else 116
        cv.line((sx + 92 * math.cos(a), sy + 92 * math.sin(a)),
                (sx + long_ray * math.cos(a), sy + long_ray * math.sin(a)),
                13, SUN_D)
    cv.outlined_ellipse(sx, sy, 84, 84, SUN, ow=5, ink=SUN_D)
    cv.ellipse(sx - 26, sy + 26, 30, 20, SUN_D, alpha=90)
    for ex in (sx - 34, sx + 26):                      # eyes, glancing down-left
        cv.circle(ex, sy - 14, 11, WHITE)
        cv.circle(ex - 4, sy - 9, 6, BLACK)
        cv.circle(ex - 6, sy - 12, 2, WHITE)
    cv.arc(sx - 6, sy + 6, 34, 26, 0.25, 2.5, 6, INK)  # smirk
    cv.ellipse(sx - 52, sy + 22, 15, 10, CHEEK, alpha=170)
    cv.ellipse(sx + 52, sy + 22, 15, 10, CHEEK, alpha=170)
    # clouds
    for cx, cy, s in ((185, 118, 1.0), (455, 78, 0.72)):
        for dx, dy, rx, ry in ((-62, 14, 62, 30), (0, -12, 74, 42),
                               (66, 12, 58, 28), (0, 18, 92, 28)):
            cv.ellipse(cx + dx * s, cy + dy * s + 8, rx * s, ry * s,
                       SNOW_S, alpha=110)
        for dx, dy, rx, ry in ((-62, 14, 62, 30), (0, -12, 74, 42),
                               (66, 12, 58, 28), (0, 18, 92, 28)):
            cv.ellipse(cx + dx * s, cy + dy * s, rx * s, ry * s, WHITE)
    # distant gulls
    for gx, gy, s in ((330, 205, 1.0), (560, 250, 0.7), (120, 275, 0.8)):
        cv.arc(gx - 20 * s, gy, 22 * s, 13 * s, math.pi * 1.08,
               math.pi * 1.92, 5, INK)
        cv.arc(gx + 20 * s, gy, 22 * s, 13 * s, math.pi * 1.08,
               math.pi * 1.92, 5, INK)
    # sea
    cv.vgrad(0, 405, SIZE, 225, SEA_T, SEA_B)
    cv.rect(0, 402, SIZE, 6, WHITE, alpha=160)
    for i in range(46):                                # wave sparkles
        x = rng.uniform(10, 1010)
        y = rng.uniform(425, 600)
        wdt = rng.uniform(14, 42)
        cv.line((x, y), (x + wdt, y), 5, WHITE, alpha=120)
    # little sailboat on the open water, right horizon
    bx, by = 932, 512
    cv.polygon([(bx, by - 88), (bx, by - 8), (bx + 52, by - 8)], WHITE)
    cv.polygon([(bx - 8, by - 70), (bx - 8, by - 8), (bx - 44, by - 8)],
               PINK)
    cv.line((bx, by - 92), (bx, by + 4), 6, BROWN_D)
    cv.polygon([(bx - 58, by), (bx + 62, by), (bx + 40, by + 26),
                (bx - 38, by + 26)], RED)
    cv.ellipse(bx, by + 34, 66, 8, WHITE, alpha=140)
    # sand with a wavy shoreline
    shore = [(x, 618 + 14 * math.sin(x / 130.0)) for x in range(0, 1025, 32)]
    cv.polygon(shore + [(1024, 1024), (0, 1024)], SAND_T)
    cv.set_clip_polygon(shore + [(1024, 1024), (0, 1024)])
    cv.vgrad(0, 600, SIZE, 424, SAND_T, SAND_B)
    cv.clear_clip()
    for x in range(24, 1024, 64):                      # foam scallops
        y = 618 + 14 * math.sin(x / 130.0)
        cv.ellipse(x, y, 40, 13, WHITE, alpha=200)
    for i in range(240):                               # sand speckles
        x = rng.uniform(6, 1018)
        y = rng.uniform(660, 1016)
        cv.circle(x, y, rng.uniform(1.6, 3.4),
                  STRAW_D if i % 2 else CREAM, alpha=150)


def draw_cart(cv):
    # ground shadow
    cv.ellipse(240, 905, 215, 34, BROWN_D, alpha=70)
    # poles
    for px in (98, 388):
        cv.line((px, 430), (px, 800), 13, BROWN)
        cv.line((px - 3, 440), (px - 3, 790), 4, STRAW)
    # body
    cv.outlined_polygon([(88, 578), (398, 578), (382, 812), (104, 812)],
                        CREAM, ow=5)
    cv.set_clip_polygon([(88, 578), (398, 578), (382, 812), (104, 812)])
    for i in range(6):                                 # pink side stripes
        x = 84 + i * 54
        cv.rect(x, 578, 27, 240, PINK, alpha=165)
    cv.rect(80, 578, 330, 26, PINK_D, alpha=120)
    cv.clear_clip()
    cv.polyline([(88, 578), (398, 578), (382, 812), (104, 812), (88, 578)],
                9, INK)
    # big cone picture on the cart front (no words needed)
    cx, cy = 243, 700
    cv.circle(cx, cy - 58, 47, INK)
    cv.circle(cx, cy - 58, 42, PINK)
    cv.circle(cx - 15, cy - 76, 13, WHITE, alpha=150)
    cv.circle(cx + 6, cy - 108, 13, RED)
    cv.line((cx + 6, cy - 118), (cx + 20, cy - 134), 5, BROWN_D)
    cone = [(cx - 40, cy - 34), (cx + 40, cy - 34), (cx, cy + 78)]
    cv.outlined_polygon(cone, STRAW, ow=4)
    cv.set_clip_polygon(cone)
    for i in range(-3, 4):
        cv.line((cx + i * 22 - 26, cy - 40), (cx + i * 22 + 26, cy + 84),
                5, STRAW_D)
        cv.line((cx + i * 22 + 26, cy - 40), (cx + i * 22 - 26, cy + 84),
                5, STRAW_D)
    cv.clear_clip()
    cv.polyline(cone + [cone[0]], 8, INK)
    # counter slab
    cv.outlined_polygon([(66, 548), (420, 548), (420, 582), (66, 582)],
                        BROWN, ow=5)
    cv.rect(72, 552, 342, 9, STRAW, alpha=160)
    # tubs of scoops on the counter
    flavours = [PINK, MINT, LEMON, BERRY, CHOCO]
    for i, col in enumerate(flavours):
        tx = 112 + i * 66
        cv.circle(tx, 512, 31, INK)
        cv.circle(tx, 512, 27, col)
        cv.circle(tx - 10, 500, 9, WHITE, alpha=170)
        for dx in (-18, 0, 18):                        # drippy scoop edge
            cv.ellipse(tx + dx, 538, 10, 13, col)
        cv.outlined_polygon([(tx - 30, 532), (tx + 30, 532),
                             (tx + 24, 552), (tx - 24, 552)], WHITE, ow=3)
    # striped awning with scalloped edge
    awn = [(52, 448), (96, 318), (392, 318), (436, 448)]
    cv.polygon(awn, CREAM)
    cv.set_clip_polygon(awn)
    for i in range(9):
        if i % 2 == 0:
            x = 40 + i * 48
            cv.polygon([(x, 452), (x + 26, 312), (x + 74, 312),
                        (x + 48, 452)], PINK)
    cv.rect(40, 318, 410, 20, WHITE, alpha=110)
    cv.clear_clip()
    for i in range(8):                                 # scallops
        x = 76 + i * 48
        cv.circle(x, 448, 25, INK)
        cv.circle(x, 448, 21, PINK if i % 2 == 0 else CREAM)
    cv.polyline([(52, 448), (96, 318), (392, 318), (436, 448)], 10, INK)
    # wheel + leg
    cv.outlined_ellipse(196, 858, 56, 56, BROWN_D, ow=5)
    cv.circle(196, 858, 38, STRAW)
    for i in range(6):
        a = math.pi / 3 * i
        cv.line((196, 858), (196 + 36 * math.cos(a), 858 + 36 * math.sin(a)),
                8, BROWN)
    cv.circle(196, 858, 13, RED)
    cv.line((352, 806), (368, 902), 15, BROWN_D)
    cv.line((338, 904), (398, 904), 13, BROWN_D)
    # gull perched on the awning, holding a tiny cone
    gx, gy = 150, 282
    cv.ellipse(gx, gy, 46, 30, INK)
    cv.ellipse(gx, gy - 3, 42, 27, WHITE)
    cv.ellipse(gx - 8, gy - 6, 30, 17, SNOW_S)         # wing
    cv.circle(gx + 42, gy - 26, 23, INK)
    cv.circle(gx + 42, gy - 27, 20, WHITE)
    cv.polygon([(gx + 58, gy - 30), (gx + 88, gy - 22), (gx + 57, gy - 16)],
               CARROT)
    cv.circle(gx + 46, gy - 32, 4.5, BLACK)
    cv.circle(gx + 47.5, gy - 33.5, 1.6, WHITE)
    cv.polygon([(gx - 42, gy - 8), (gx - 78, gy - 22), (gx - 70, gy + 6)],
               SNOW_S)
    cv.line((gx - 4, gy + 24), (gx - 4, gy + 40), 5, CARROT)
    cv.line((gx + 14, gy + 24), (gx + 14, gy + 40), 5, CARROT)
    cv.polygon([(gx + 30, gy + 18), (gx + 50, gy + 18), (gx + 40, gy + 48)],
               STRAW)
    cv.circle(gx + 40, gy + 12, 14, MINT)


def snow_shading(cv, cx, cy, rx, ry):
    """Cool shadow on the sun-opposite side plus a soft top highlight."""
    cv.set_clip_ellipse(cx, cy, rx, ry)
    cv.ellipse(cx + rx * 0.72, cy + ry * 0.18, rx * 0.62, ry * 0.95,
               SNOW_S, alpha=105)
    cv.ellipse(cx + rx * 0.9, cy + ry * 0.35, rx * 0.45, ry * 0.8,
               SNOW_D, alpha=70)
    cv.ellipse(cx - rx * 0.34, cy - ry * 0.42, rx * 0.5, ry * 0.34,
               WHITE, alpha=190)
    cv.clear_clip()


def draw_snowman(cv):
    cx = 648
    # melt trail from the cart to his post
    for x, y, r in ((452, 918, 17), (498, 934, 22), (548, 922, 15)):
        cv.ellipse(x, y, r, r * 0.36, PUDDLE, alpha=190)
        cv.ellipse(x - r * 0.3, y - 2, r * 0.4, 3, WHITE, alpha=200)
    # the puddle he is pretending is not his
    cv.ellipse(cx + 6, 950, 322, 62, INK, alpha=60)
    cv.ellipse(cx, 942, 316, 60, PUDDLE)
    cv.ellipse(cx - 40, 934, 254, 44, (196, 234, 252))
    for rx in (120, 190, 262):                         # drip ripples
        cv.arc(cx + 150, 944, rx * 0.42, rx * 0.13, 0.15, math.pi - 0.15,
               5, WHITE, alpha=170)
    cv.circle(cx - 238, 950, 11, BLACK)                # a lost coal button
    cv.circle(cx - 242, 946, 3.5, WHITE, alpha=200)
    for x, y, r in ((430, 928, 26), (858, 922, 20), (760, 966, 30)):
        cv.sparkle(x, y, r, WHITE, alpha=210)

    # stick arms first, so the shoulders tuck behind the body
    # left arm offering the cone; right arm waving bravely at the sun
    cv.polyline([(512, 566), (468, 628), (458, 542)], 19, BROWN)
    cv.polyline([(512, 566), (468, 628), (458, 542)], 7, BROWN_D)
    cv.polyline([(788, 556), (866, 502), (898, 412)], 19, BROWN)
    cv.polyline([(788, 556), (866, 502), (898, 412)], 7, BROWN_D)
    for tip in ((898, 412),):                          # waving twig fingers
        for dx, dy in ((-34, -42), (-6, -56), (24, -48), (44, -24)):
            cv.line(tip, (tip[0] + dx, tip[1] + dy), 11, BROWN)
    # one finger has gone droopy and wavy in the heat
    cv.polyline(cv.bezier((898, 412), (946, 396), (940, 448), (958, 478)),
                10, BROWN)

    # body: slumped base, round middle, head
    cv.outlined_ellipse(cx, 806, 214, 160, SNOW, ow=6)
    snow_shading(cv, cx, 806, 214, 160)
    cv.outlined_ellipse(cx, 578, 170, 150, SNOW, ow=6)
    snow_shading(cv, cx, 578, 170, 150)
    cv.outlined_ellipse(cx, 338, 130, 124, SNOW, ow=6)
    snow_shading(cv, cx, 338, 130, 124)
    # melt blobs slumping off the base, drip streaks running down it
    for x, y, rx, ry in ((452, 902, 52, 30), (838, 896, 58, 34)):
        cv.ellipse(x, y, rx + 5, ry + 5, INK)
        cv.ellipse(x, y, rx, ry, SNOW)
        cv.ellipse(x + rx * 0.3, y + ry * 0.2, rx * 0.55, ry * 0.6,
                   SNOW_S, alpha=140)
    for dx, top in ((-150, 800), (168, 780), (96, 860)):
        pts = [(cx + dx + 7 * math.sin(t / 30.0), top + t)
               for t in range(0, 130, 12)]
        cv.polyline(pts, 8, PUDDLE, alpha=125)
        cv.teardrop(cx + dx, top + 142, 11, PUDDLE)

    # the scoop-shaped hollow in his belly -- he is the stock
    hx, hy = 742, 632
    cv.circle(hx, hy, 54, (150, 200, 232))
    cv.set_clip_ellipse(hx, hy, 54, 54)
    cv.ellipse(hx, hy - 34, 56, 34, (104, 168, 214))   # shadowed top wall
    cv.ellipse(hx - 6, hy + 30, 46, 30, (205, 236, 250))  # lit floor
    cv.clear_clip()
    for rr in (20, 33, 45):                            # scoop scrape arcs
        cv.arc(hx, hy - 4, rr, rr * 0.82, 0.5, 2.6, 4.5, WHITE, alpha=150)
    cv.arc(hx, hy, 54, 54, 0.35, 2.4, 8, WHITE, alpha=235)   # rim light
    cv.arc(hx, hy, 54, 54, 3.4, 5.9, 6, INK, alpha=130)
    cv.teardrop(hx + 18, hy + 78, 13, PUDDLE)
    cv.teardrop(hx - 26, hy + 66, 9, PUDDLE)

    # coal buttons, first-day badge with a star, bow tie
    for by in (566, 648):
        cv.circle(cx - 6, by, 14, BLACK)
        cv.circle(cx - 11, by - 5, 4.5, WHITE, alpha=220)
    bx, by = 556, 516
    cv.polygon([(bx - 14, by + 20), (bx + 2, by + 20), (bx - 6, by + 58)],
               RED)
    cv.polygon([(bx + 14, by + 20), (bx - 2, by + 20), (bx + 8, by + 58)],
               PINK_D)
    cv.circle(bx, by, 30, INK)
    cv.circle(bx, by, 26, GOLD)
    cv.star(bx, by, 17, RED)
    cv.polygon([(cx, 470), (cx - 58, 438), (cx - 58, 502)], RED)
    cv.polygon([(cx, 470), (cx + 58, 438), (cx + 58, 502)], RED)
    cv.polyline([(cx, 470), (cx - 58, 438), (cx - 58, 502), (cx, 470)], 7, INK)
    cv.polyline([(cx, 470), (cx + 58, 438), (cx + 58, 502), (cx, 470)], 7, INK)
    cv.circle(cx, 470, 17, PINK_D)
    cv.circle(cx, 470, 17, INK, alpha=0)
    cv.arc(cx, 470, 17, 17, 0, 2 * math.pi, 6, INK)

    # straw boater, tilted, red band -- uniform of the day
    brim = cv.rot_ellipse_pts(cx + 4, 240, 158, 37, -7)
    cv.polygon(cv.rot_ellipse_pts(cx + 4, 246, 163, 41, -7), INK)
    cv.polygon(brim, STRAW)
    cv.set_clip_polygon(brim)
    for r in (52, 92, 128):
        cv.polyline(cv.rot_ellipse_pts(cx + 4, 240, r + 26, r * 0.24, -7)
                    + [cv.rot_ellipse_pts(cx + 4, 240, r + 26, r * 0.24, -7)[0]],
                    4, STRAW_D, alpha=170)
    cv.clear_clip()
    crown = [(cx - 88, 238), (cx - 82, 186), (cx - 62, 162), (cx - 20, 152),
             (cx + 40, 150), (cx + 78, 160), (cx + 92, 188), (cx + 94, 226)]
    cv.outlined_polygon(crown, STRAW, ow=5)
    cv.set_clip_polygon(crown)
    cv.rect(cx - 95, 196, 200, 34, RED)
    cv.rect(cx - 95, 196, 200, 8, PINK, alpha=160)
    cv.ellipse(cx - 30, 168, 52, 16, CREAM, alpha=170)
    cv.clear_clip()
    cv.polyline(crown + [crown[0]], 9, INK)

    # face: brave grin, worried brows, eyes flicking up at the sun
    for ex, ey in ((596, 330), (688, 324)):
        cv.ellipse(ex, ey, 24, 30, WHITE)
        cv.arc(ex, ey, 24, 30, 0, 2 * math.pi, 6, INK)
        cv.circle(ex + 8, ey - 9, 12, BLACK)           # pupils up-right
        cv.circle(ex + 4, ey - 14, 4.5, WHITE)
        cv.circle(ex + 12, ey - 3, 2.4, WHITE)
    cv.polyline(cv.bezier((566, 302), (588, 286), (612, 286), (628, 300)),
                9, INK)
    cv.polyline(cv.bezier((658, 294), (680, 276), (706, 278), (720, 294)),
                9, INK)
    cv.ellipse(556, 392, 30, 19, CHEEK, alpha=185)
    cv.ellipse(728, 384, 28, 18, CHEEK, alpha=185)
    # drooping carrot nose
    nose = [(632, 338), (702, 350), (784, 418), (700, 396), (634, 376)]
    cv.outlined_polygon(nose, CARROT, ow=5)
    cv.set_clip_polygon(nose)
    cv.polygon([(632, 366), (784, 418), (700, 396), (634, 376)], CARROT_D,
               alpha=150)
    for t in (0.25, 0.5, 0.74):
        x = 640 + 136 * t
        y = 348 + 62 * t
        cv.line((x, y - 8), (x + 6, y + 10), 5, CARROT_D)
    cv.clear_clip()
    cv.teardrop(780, 444, 11, PUDDLE)                  # drip off the tip
    # wide brave grin with teeth and tongue
    grin = cv.bezier((562, 410), (594, 478), (662, 480), (692, 416), n=36)
    grin += cv.bezier((692, 416), (648, 438), (604, 436), (562, 410), n=24)
    cv.polygon(grin, MOUTH)
    cv.set_clip_polygon(grin)
    cv.rect(554, 402, 148, 24, WHITE)                  # teeth
    cv.ellipse(627, 470, 38, 18, TONGUE)
    cv.clear_clip()
    cv.polyline(grin + [grin[0]], 8, INK)
    cv.teardrop(566, 486, 12, PUDDLE)                  # chin drip

    # the offered cone: one white scoop, suspiciously snowman-coloured
    kx, ky = 458, 448
    cone = [(kx - 42, ky), (kx + 42, ky), (kx, ky + 118)]
    cv.outlined_polygon(cone, STRAW, ow=5)
    cv.set_clip_polygon(cone)
    for i in range(-3, 4):
        cv.line((kx + i * 24 - 30, ky - 6), (kx + i * 24 + 30, ky + 124),
                6, STRAW_D)
        cv.line((kx + i * 24 + 30, ky - 6), (kx + i * 24 - 30, ky + 124),
                6, STRAW_D)
    cv.clear_clip()
    cv.polyline(cone + [cone[0]], 9, INK)
    cv.circle(kx, ky - 26, 52, INK)
    cv.circle(kx, ky - 26, 47, SNOW)
    cv.set_clip_ellipse(kx, ky - 26, 47, 47)
    cv.ellipse(kx + 26, ky - 8, 34, 40, SNOW_S, alpha=150)
    cv.ellipse(kx - 16, ky - 48, 24, 15, WHITE, alpha=200)
    cv.clear_clip()
    for dx in (-32, -6, 22):                           # scoop dripping
        cv.ellipse(kx + dx, ky + 14, 11, 17, SNOW)
        cv.arc(kx + dx, ky + 14, 11, 17, 0.2, math.pi - 0.2, 5, INK,
               alpha=140)
    cv.circle(kx + 8, ky - 78, 15, RED)                # cherry on top
    cv.circle(kx + 3, ky - 83, 5, WHITE, alpha=210)
    cv.line((kx + 8, ky - 90), (kx + 24, ky - 108), 5, BROWN_D)
    cv.teardrop(kx - 40, ky + 52, 10, PUDDLE)
    # twig fingers wrapped round the cone
    for dx, dy in ((-30, 66), (-34, 88), (30, 74)):
        cv.line((458, 542), (kx + dx, ky + dy), 10, BROWN)

    # flying melt drops + heat wiggles: the pretense is failing
    for x, y, r, tilt in ((512, 300, 15, -28), (486, 392, 12, -38),
                          (788, 262, 14, 30), (826, 356, 11, 40),
                          (540, 196, 11, -18), (880, 540, 12, 24),
                          (912, 470, 10, 18)):
        cv.teardrop(x, y, r, PUDDLE, tilt=tilt)
    for hx in (806,):
        pts = [(hx + 11 * math.sin(t / 26.0), 452 - t) for t in range(0, 150, 10)]
        cv.polyline(pts, 6, CARROT, alpha=95)


def draw_foreground(cv, rng):
    # crab customer, coin held high, next please
    cx, cy = 868, 946
    cv.ellipse(cx, cy + 34, 86, 16, BROWN_D, alpha=70)
    for i, dx in enumerate((-58, -34, 34, 58)):        # legs
        cv.polyline([(cx + dx, cy + 16), (cx + dx * 1.5, cy + 34),
                     (cx + dx * 1.7, cy + 52)], 10, RED)
    cv.outlined_ellipse(cx, cy, 62, 44, RED, ow=5)
    cv.ellipse(cx - 18, cy - 16, 34, 20, PINK, alpha=170)
    cv.arc(cx, cy + 2, 30, 20, 0.3, math.pi - 0.3, 6, INK)   # smile
    for dx in (-22, 22):                               # eye stalks, looking up
        cv.line((cx + dx, cy - 36), (cx + dx, cy - 72), 9, RED)
        cv.circle(cx + dx, cy - 80, 15, WHITE)
        cv.arc(cx + dx, cy - 80, 15, 15, 0, 2 * math.pi, 5, INK)
        cv.circle(cx + dx - 4, cy - 86, 7, BLACK)
        cv.circle(cx + dx - 6, cy - 89, 2.4, WHITE)
    cv.ellipse(cx - 40, cy + 12, 15, 10, CHEEK, alpha=190)
    cv.ellipse(cx + 40, cy + 12, 15, 10, CHEEK, alpha=190)
    # raised claw holding a gold coin
    cv.polyline([(cx + 52, cy - 8), (cx + 92, cy - 52)], 15, RED)
    cv.circle(cx + 98, cy - 66, 27, INK)
    cv.circle(cx + 98, cy - 66, 23, RED)
    cv.polygon([(cx + 98, cy - 66), (cx + 128, cy - 92), (cx + 122, cy - 52)],
               SAND_T)
    cv.circle(cx + 104, cy - 104, 21, INK)
    cv.circle(cx + 104, cy - 104, 17, GOLD)
    cv.star(cx + 104, cy - 104, 10, STRAW_D)
    cv.sparkle(cx + 132, cy - 128, 17, GOLD)
    # other claw waving for attention
    cv.polyline([(cx - 52, cy - 6), (cx - 88, cy - 40)], 15, RED)
    cv.circle(cx - 94, cy - 54, 24, INK)
    cv.circle(cx - 94, cy - 54, 20, RED)
    cv.polygon([(cx - 94, cy - 54), (cx - 120, cy - 78), (cx - 114, cy - 40)],
               SAND_T)
    # starfish, shells, bucket and spade
    cv.star(118, 952, 42, CARROT, rot=-78)
    cv.star(118, 952, 42, CARROT, rot=-78)
    for dx, dy in ((0, 0), (-16, 12), (16, 12), (0, -20), (-24, -6), (24, -6)):
        cv.circle(118 + dx, 952 + dy, 4.5, CREAM)
    for x, y, col in ((238, 972, PINK), (330, 946, CREAM), (700, 990, PINK),
                      (962, 872, CREAM), (64, 872, BERRY)):
        cv.ellipse(x, y, 20, 14, col)
        for i in range(-2, 3):
            cv.line((x, y + 12), (x + i * 8, y - 12), 3.5, INK, alpha=90)
    bx, by = 438, 872
    cv.outlined_polygon([(bx - 40, by), (bx + 40, by), (bx + 30, by + 66),
                          (bx - 30, by + 66)], SEA_T, ow=5)
    cv.ellipse(bx, by, 42, 12, INK)
    cv.ellipse(bx, by, 38, 9, SAND_T)
    cv.arc(bx, by - 4, 40, 34, math.pi, 2 * math.pi, 7, RED)
    cv.line((bx + 40, by + 56), (bx + 64, by + 14), 10, GOLD)
    cv.ellipse(bx + 69, by + 2, 13, 19, RED)
    # a few bright sparkles over sea and sand
    for x, y, r in ((520, 470, 18), (952, 560, 20), (300, 660, 15),
                    (150, 760, 14)):
        cv.sparkle(x, y, r, WHITE, alpha=190)


# ------------------------------------------------------------------ output
def downsample(buf):
    """Box-downsample the SS x SS device buffer to SIZE x SIZE RGB rows."""
    out = bytearray(SIZE * SIZE * 3)
    n = SS * SS
    half = n // 2
    stride = W * 3
    for y in range(SIZE):
        rows = [buf[(y * SS + k) * stride:(y * SS + k + 1) * stride]
                for k in range(SS)]
        base = y * SIZE * 3
        for x in range(SIZE):
            i = x * SS * 3
            o = base + x * 3
            for ch in range(3):
                total = 0
                for row in rows:
                    for k in range(SS):
                        total += row[i + k * 3 + ch]
                out[o + ch] = (total + half) // n
    return out


def write_png(path, rgb):
    raw = bytearray()
    row_len = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * row_len:(y + 1) * row_len]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    rng = random.Random(68)
    cv = Canvas()
    draw_background(cv, rng)
    draw_cart(cv)
    draw_snowman(cv)
    draw_foreground(cv, rng)
    rgb = downsample(cv.buf)
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
    except OSError:
        out = os.path.join("output", "entry.png")
        os.makedirs("output", exist_ok=True)
    size = write_png(out, rgb)
    print("wrote %s (%d bytes, %dx%d)" % (out, size, SIZE, SIZE))


if __name__ == "__main__":
    main()
