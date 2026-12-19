#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Brewed to Perfection: a sleepy owl barista's first latte art.

Stdlib-only deterministic renderer: draws one 1024x1024 storybook picture
to /output/entry.png (falls back to ./entry.png when /output is absent).
"""
import math
import os
import random
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024 * S
buf = bytearray(W * H * 3)


def C(hexs):
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


def blend_row(y, x0, x1, col, a):
    if y < 0 or y >= H:
        return
    x0 = max(0, x0); x1 = min(W - 1, x1)
    if x1 < x0:
        return
    base = (y * W + x0) * 3
    if a >= 0.999:
        buf[base:base + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
    else:
        ia = 1.0 - a
        for i in range(base, base + (x1 - x0 + 1) * 3, 3):
            buf[i] = int(buf[i] * ia + col[0] * a)
            buf[i + 1] = int(buf[i + 1] * ia + col[1] * a)
            buf[i + 2] = int(buf[i + 2] * ia + col[2] * a)


def rect(x, y, w, h, col, a=1.0):
    for yy in range(int(y * S), int((y + h) * S)):
        blend_row(yy, int(x * S), int((x + w) * S) - 1, col, a)


def ellipse(cx, cy, rx, ry, col, a=1.0, rot=0.0):
    if rot == 0.0:
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            t = (yy / S - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            blend_row(yy, int((cx - dx) * S), int((cx + dx) * S), col, a)
    else:
        poly([(cx + rx * math.cos(t) * math.cos(rot) - ry * math.sin(t) * math.sin(rot),
               cy + rx * math.cos(t) * math.sin(rot) + ry * math.sin(t) * math.cos(rot))
              for t in [i * math.tau / 72 for i in range(72)]], col, a)


def poly(pts, col, a=1.0):
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
        y = yy / S
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            blend_row(yy, int(xs[i] * S), int(xs[i + 1] * S), col, a)


def circle(cx, cy, r, col, a=1.0):
    ellipse(cx, cy, r, r, col, a)


def line(x1, y1, x2, y2, w, col, a=1.0):
    d = max(1, int(math.hypot(x2 - x1, y2 - y1) * 2))
    for i in range(d + 1):
        t = i / d
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col, a)


def path(pts, w, col, a=1.0):
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, col, a)


def bez(p0, p1, p2, p3, n=40):
    out = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def rrect(x, y, w, h, r, col, a=1.0):
    rect(x + r, y, w - 2 * r, h, col, a)
    rect(x, y + r, w, h - 2 * r, col, a)
    for cx, cy in [(x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)]:
        circle(cx, cy, r, col, a)


def arc(cx, cy, rx, ry, a0, a1, w, col, alpha=1.0):
    n = max(8, int(abs(a1 - a0) * 40))
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
            cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
    path(pts, w, col, alpha)


def gradient(top, bottom):
    for yy in range(H):
        t = yy / H
        col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        blend_row(yy, 0, W - 1, col, 1.0)


def heart(cx, cy, size, col, a=1.0, squash=1.0, bend=0.0, rot=0.0):
    """Heart from two beziers; bend shifts the tip sideways (crooked!)."""
    pts = []
    # right lobe -> tip
    pts += bez((cx, cy - size * 0.30), (cx + size * 0.12, cy - size * 1.08),
               (cx + size * 1.05, cy - size * 0.95), (cx + size * 0.92, cy - size * 0.25))
    pts += bez((cx + size * 0.92, cy - size * 0.25), (cx + size * 0.82, cy + size * 0.35),
               (cx + size * 0.35 + bend, cy + size * 0.62), (cx + bend, cy + size * 0.95))
    # tip -> left lobe
    pts += bez((cx + bend, cy + size * 0.95), (cx - size * 0.42, cy + size * 0.55),
               (cx - size * 0.95, cy + size * 0.30), (cx - size * 0.95, cy - size * 0.28))
    pts += bez((cx - size * 0.95, cy - size * 0.28), (cx - size * 0.95, cy - size * 0.95),
               (cx - size * 0.15, cy - size * 1.05), (cx, cy - size * 0.30))
    pts = [(cx + (x - cx), cy + (y - cy) * squash) for x, y in pts]
    if rot:
        cs, sn = math.cos(rot), math.sin(rot)
        pts = [(cx + (x - cx) * cs - (y - cy) * sn, cy + (x - cx) * sn + (y - cy) * cs)
               for x, y in pts]
    poly(pts, col, a)
    return pts


# ---------------------------------------------------------------- palette
CREAM, PEACH, WALL = C("f7e3c3"), C("f3c99b"), C("f6dcae")
WOOD, WOOD_D, WOOD_L = C("9a5b33"), C("6f3f20"), C("c07f47")
BROWN, BROWN_D, TAN = C("8a5a36"), C("5d3a20"), C("d9a066")
FACE, BELLY = C("fbeed3"), C("fdf3dc")
SAGE, SAGE_D = C("7fa383"), C("55755c")
TEAL, TEAL_D, TEAL_L = C("2e7d7b"), C("1f5c5e"), C("4aa39c")
COFFEE, COFFEE_D, FOAM = C("7a4322"), C("5a2d14"), C("fff6e3")
INK, PINK, GOLD = C("33241a"), C("f2a18e"), C("e8a83e")
STEEL, STEEL_D = C("c9d4d6"), C("8fa3a8")
WHITE = C("ffffff")


def background():
    gradient(C("f9e7c8"), C("eebd8d"))
    # sun glow, top-left
    for r, a in [(430, 0.10), (320, 0.12), (220, 0.14)]:
        circle(150, 130, r, C("fff3c4"), a)
    # arched morning window, left
    rrect(52, 92, 300, 470, 140, C("8a5a36"))
    rrect(70, 110, 264, 434, 124, C("bfe3e8"))
    # sunrise hills inside window
    circle(150, 300, 62, C("ffd66e"))
    circle(150, 300, 80, C("ffe9a3"), 0.45)
    poly([(98, 452), (180, 372), (262, 452), (306, 412), (306, 512), (98, 512)], C("9cc48a"))
    poly([(98, 492), (200, 428), (306, 478), (306, 512), (98, 512)], C("7cab6b"))
    rect(194, 110, 14, 434, C("8a5a36"))
    rect(70, 318, 264, 14, C("8a5a36"))
    # tiny birds
    for bx, by in [(120, 190), (250, 160), (285, 225)]:
        arc(bx - 13, by, 13, 9, math.pi * 1.05, math.pi * 1.95, 4, INK, 0.65)
        arc(bx + 13, by, 13, 9, math.pi * 1.05, math.pi * 1.95, 4, INK, 0.65)
    # shelf with cups & jars, right
    rect(700, 238, 280, 16, WOOD)
    rect(724, 254, 14, 34, WOOD_D); rect(940, 254, 14, 34, WOOD_D)
    for i, col in enumerate([C("e2725b"), TEAL, GOLD, C("b565a7")]):
        x = 722 + i * 64
        rrect(x, 196, 44, 42, 8, col)
        arc(x + 48, 217, 13, 15, -1.2, 1.2, 7, col)
    rect(700, 392, 280, 16, WOOD)
    rect(724, 408, 14, 34, WOOD_D); rect(940, 408, 14, 34, WOOD_D)
    for i, col in enumerate([C("c98a4b"), C("a9713f"), C("e0aa6e")]):
        x = 726 + i * 82
        rrect(x, 322, 58, 70, 10, C("f3e2c2"))
        ellipse(x + 29, 362, 22, 24, col)          # beans inside
        rrect(x - 3, 310, 64, 16, 7, WOOD_D)       # lid
    # bunting across the top
    pts = bez((330, 60), (520, 130), (760, 130), (1000, 48), 60)
    path(pts, 4, WOOD_D, 0.8)
    cols = [C("e2725b"), GOLD, SAGE, TEAL_L, PINK]
    for i in range(9):
        x, y = pts[4 + i * 6]
        poly([(x - 24, y), (x + 24, y), (x, y + 52)], cols[i % len(cols)])
    # pendant lamps
    for lx in (470, 640):
        line(lx, 0, lx, 96, 5, INK, 0.7)
        poly([(lx - 46, 140), (lx + 46, 140), (lx + 20, 92), (lx - 20, 92)], TEAL_D)
        circle(lx, 146, 15, C("ffe9a3"))
        circle(lx, 150, 58, C("fff3c4"), 0.16)
    # chalk menu board, centre-top (scribbles, no words)
    rrect(806, 66, 168, 128, 12, WOOD_D)
    rrect(818, 78, 144, 104, 8, C("3c4a44"))
    heart(890, 112, 17, C("f7e3c3"), 0.9, squash=0.9)
    for i, wlen in enumerate([96, 118, 78]):
        line(838, 146 + i * 17, 838 + wlen, 146 + i * 17, 5, C("e8e0cc"), 0.75)


def counter():
    rect(0, 742, 1024, 282, WOOD)
    rect(0, 742, 1024, 26, WOOD_L)
    rect(0, 768, 1024, 8, WOOD_D)
    for i in range(6):                              # plank seams
        rect(0, 812 + i * 38, 1024, 4, WOOD_D, 0.35)
    rng = random.Random(7)
    for _ in range(90):                             # wood grain flecks
        x, y = rng.uniform(0, 1024), rng.uniform(756, 1010)
        line(x, y, x + rng.uniform(18, 60), y, 3, WOOD_D, 0.18)
    ellipse(512, 776, 520, 26, C("000000"), 0.10)   # soft top shading


def owl():
    cx = 348
    ellipse(cx + 6, 752, 168, 24, C("000000"), 0.18)          # shadow
    # tail feathers peeking left
    for i, dy in enumerate([-26, 0, 26]):
        ellipse(cx - 150, 688 + dy, 62, 20, BROWN_D, rot=0.5 + i * 0.22)
    # feet on the counter
    for fx in (cx - 62, cx + 58):
        for toe in (-20, 0, 20):
            ellipse(fx + toe, 748, 17, 11, GOLD)
    # body
    ellipse(cx, 612, 152, 148, BROWN)
    ellipse(cx, 640, 112, 112, BELLY)
    # belly feather scallops
    for row in range(3):
        for i in range(4):
            arc(cx - 66 + i * 44 + (row % 2) * 20, 596 + row * 40, 21, 15,
                0.15 * math.pi, 0.85 * math.pi, 4, TAN, 0.55)
    # apron: bib + skirt + straps + pocket
    poly([(cx - 78, 516), (cx + 78, 516), (cx + 104, 726), (cx - 104, 726)], SAGE)
    rect(cx - 104, 714, 208, 12, SAGE_D)
    line(cx - 78, 516, cx - 118, 452, 17, SAGE_D)
    line(cx + 78, 516, cx + 118, 452, 17, SAGE_D)
    rect(cx - 104, 600, 208, 15, SAGE_D)                        # waist tie band
    poly([(cx + 104, 607), (cx + 148, 584), (cx + 150, 626)], SAGE_D)   # bow loops
    poly([(cx + 104, 607), (cx + 142, 640), (cx + 118, 652)], SAGE_D)
    rrect(cx - 46, 646, 92, 66, 12, SAGE_D)
    rrect(cx - 46, 646, 92, 20, 10, C("47634e"))
    heart(cx, 688, 15, PINK, squash=0.95)                       # pocket heart pin
    # stitching dashes on apron edge
    for i in range(9):
        line(cx - 92 + i * 4, 540 + i * 21, cx - 92 + i * 4, 552 + i * 21, 4, FACE, 0.8)
        line(cx + 92 - i * 4, 540 + i * 21, cx + 92 - i * 4, 552 + i * 21, 4, FACE, 0.8)
    # drooping left wing (sleepy!)
    ellipse(cx - 148, 618, 44, 108, BROWN_D, rot=0.28)
    for i in range(3):
        arc(cx - 158 + i * 6, 640 + i * 30, 30, 20, 0.2 * math.pi, 0.9 * math.pi, 5, BROWN, 0.8)
    # head
    # ruffled ear tufts
    for sx in (-1, 1):
        poly([(cx + sx * 96, 286), (cx + sx * 178, 196), (cx + sx * 168, 300),
              (cx + sx * 196, 252), (cx + sx * 150, 330)], BROWN_D)
    ellipse(cx, 392, 178, 158, BROWN)
    # messy top feathers sticking up
    for dx, lean, ln in [(-58, -34, 74), (-14, -8, 92), (34, 30, 78), (76, 52, 58)]:
        path(bez((cx + dx, 258), (cx + dx + lean * 0.4, 258 - ln * 0.6),
                 (cx + dx + lean, 258 - ln * 0.85), (cx + dx + lean * 1.25, 258 - ln)), 13, BROWN_D)
    # facial discs (two cream lobes)
    ellipse(cx - 74, 402, 88, 102, FACE)
    ellipse(cx + 74, 402, 88, 102, FACE)
    ellipse(cx, 468, 74, 62, FACE)
    # forehead scallops
    for i in range(5):
        arc(cx - 96 + i * 48, 316, 25, 17, 0.1 * math.pi, 0.9 * math.pi, 5, TAN, 0.7)
    # LEFT eye: half-shut, heavy lid, long lashes
    lid = [(cx - 74 + 42 * math.cos(math.pi + i * math.pi / 20),
            408 + 46 * math.sin(math.pi + i * math.pi / 20)) for i in range(21)]
    lid += bez((cx - 32, 408), (cx - 54, 428), (cx - 94, 428), (cx - 116, 408))
    poly(lid, TAN)                                              # droopy lid
    arc(cx - 74, 402, 44, 40, 0.08 * math.pi, 0.92 * math.pi, 7, BROWN_D)
    for lx, ly, ex, ey in [(-106, 420, -118, 432), (-78, 428, -84, 442), (-52, 424, -48, 438)]:
        line(cx + lx, ly, cx + ex, ey, 6, INK)
    # RIGHT eye: wide open, staring down-right at the latte
    ellipse(cx + 74, 404, 42, 48, WHITE)
    circle(cx + 90, 420, 23, INK)
    circle(cx + 98, 411, 8, WHITE)
    circle(cx + 82, 430, 4, WHITE)
    arc(cx + 74, 396, 46, 46, 1.05 * math.pi, 1.95 * math.pi, 7, BROWN_D)
    # raised worried brows
    path(bez((cx - 122, 344), (cx - 92, 326), (cx - 58, 326), (cx - 34, 340)), 9, BROWN_D)
    path(bez((cx + 30, 332), (cx + 62, 308), (cx + 104, 308), (cx + 128, 330)), 9, BROWN_D)
    # tiny open beak: little "o" of concentration
    poly([(cx - 17, 452), (cx + 17, 452), (cx, 478)], GOLD)
    ellipse(cx, 470, 11, 13, C("7a3b1e"))
    ellipse(cx, 477, 7, 6, PINK)
    # blush
    ellipse(cx - 128, 472, 30, 17, PINK, 0.75)
    ellipse(cx + 128, 472, 30, 17, PINK, 0.75)
    # sleepy Zzz drifting up-left
    for zx, zy, s, a in [(184, 320, 14, 0.95), (150, 268, 20, 0.8), (112, 204, 26, 0.62)]:
        path([(zx - s, zy - s), (zx + s, zy - s), (zx - s, zy + s), (zx + s, zy + s)],
             9, TEAL_D, a)
    # reaching right wing toward the pitcher (tapered)
    for i in range(15):
        t = i / 14
        x = cx + 128 + t * 118
        y = 566 - math.sin(t * math.pi * 0.62) * 52 + t * 6
        circle(x, y, 40 - t * 17, BROWN_D)
    for i in range(3):                                          # wing feather lines
        arc(cx + 168 + i * 34, 540 - i * 8, 26, 17, 0.15 * math.pi, 0.85 * math.pi, 5, BROWN, 0.85)


def pitcher_and_stream():
    # steel milk pitcher, tilted, spout low-right at ~(668, 606)
    ellipse(618, 560, 30, 44, STEEL_D, rot=0.5)                 # handle side shade
    arc(566, 548, 34, 46, 0.55 * math.pi, 1.55 * math.pi, 13, STEEL_D)
    poly([(566, 492), (648, 516), (676, 600), (664, 622), (586, 624), (556, 556)], STEEL)
    poly([(566, 492), (648, 516), (656, 548), (574, 528)], STEEL_D)     # rim shade
    ellipse(607, 506, 44, 15, FOAM, rot=0.28)                    # milk surface
    poly([(648, 516), (692, 578), (676, 600)], STEEL)           # spout
    path(bez((584, 540), (596, 580), (604, 606), (612, 620)), 10, WHITE, 0.55)  # shine
    circle(560, 540, 17, BROWN_D)                               # wingtip gripping handle
    circle(552, 562, 14, BROWN_D)
    # wobbly milk stream down into the mug
    pts = bez((682, 594), (698, 620), (710, 638), (726, 656), 30)
    for i, (x, y) in enumerate(pts):
        circle(x, y, 6.5 - i * 0.11, FOAM)
    for dx, dy, r in [(668, 626, 6), (692, 646, 5), (742, 640, 5), (706, 618, 4)]:
        circle(dx, dy, r, FOAM)                                 # stray droplets


def mug():
    cx, top = 762, 668
    ellipse(cx + 8, 922, 205, 26, C("000000"), 0.20)            # shadow
    ellipse(cx, 916, 196, 30, C("e8d9b8"))                      # saucer
    ellipse(cx, 910, 168, 24, C("f7ecd2"))
    # handle (behind body edge, right side)
    arc(cx + 172, 786, 58, 84, -1.25, 1.25, 34, TEAL_D)
    arc(cx + 172, 786, 58, 84, -1.25, 1.25, 20, TEAL)
    # body: tapered, rounded bottom
    poly([(cx - 188, top), (cx + 188, top), (cx + 168, 862),
          (cx + 120, 904), (cx - 120, 904), (cx - 168, 862)], TEAL)
    poly([(cx - 188, top), (cx - 96, top), (cx - 108, 884), (cx - 150, 884),
          (cx - 168, 862)], TEAL_L)                             # left highlight band
    poly([(cx + 128, top), (cx + 188, top), (cx + 168, 862), (cx + 138, 890)], TEAL_D)
    # little cream stars / dots pattern on the mug
    for sx, sy in [(cx - 118, 782), (cx + 96, 756), (cx + 128, 838), (cx - 60, 856)]:
        for ang in (0, math.pi / 2):
            line(sx - 13 * math.cos(ang), sy - 13 * math.sin(ang),
                 sx + 13 * math.cos(ang), sy + 13 * math.sin(ang), 7, FACE, 0.9)
        circle(sx, sy, 5, GOLD)
    heart(cx + 6, 800, 30, FACE, 0.92, squash=0.95)             # tidy heart logo on mug
    # coffee surface
    ellipse(cx, top, 188, 66, C("f3e2c2"))                      # rim
    ellipse(cx, top, 172, 57, COFFEE)
    ellipse(cx - 40, top - 10, 110, 36, C("8a5527"), 0.8)        # crema swirl
    ellipse(cx + 70, top + 16, 84, 26, COFFEE_D, 0.55)
    # THE crooked heart: huge, lopsided, tip bent hard right, one lobe drooping
    heart(cx - 14, top + 4, 92, FOAM, squash=0.54, bend=52, rot=-0.20)
    poly([(cx - 58, top + 26), (cx + 62, top + 30), (cx + 88, top + 54),
          (cx + 30, top + 42), (cx - 30, top + 40)], FOAM)      # bent pointed tip
    poly([(cx - 20, top - 40), (cx + 12, top - 36), (cx - 4, top - 8)], COFFEE)  # deep notch
    path(bez((cx + 96, top + 24), (cx + 140, top + 34), (cx + 158, top + 30),
             (cx + 166, top + 20)), 11, FOAM)                   # foam escaping to the rim
    circle(cx + 168, top + 18, 9, FOAM)
    # splash crown where the stream lands
    for dx, dy in [(-22, -16), (-6, -24), (12, -20), (26, -10)]:
        circle(cx - 38 + dx, top - 6 + dy, 6, FOAM)
    ellipse(cx - 38, top - 4, 30, 9, FOAM)
    # foam drip running down the mug front
    path(bez((cx + 150, top + 40), (cx + 158, top + 92), (cx + 150, top + 128),
             (cx + 154, top + 158)), 15, FOAM, 0.95)
    circle(cx + 154, top + 166, 11, FOAM, 0.95)
    # steam curls
    for sx, ph in [(cx - 96, 0), (cx + 6, 2.1), (cx + 104, 4.0)]:
        pts = [(sx + 20 * math.sin(ph + t * 2.6), top - 60 - t * 104)
               for t in [i / 26 for i in range(27)]]
        path(pts, 8, WHITE, 0.45)


def foreground():
    # scattered coffee beans + a spoon on the counter
    rng = random.Random(11)
    for _ in range(9):
        x, y = rng.uniform(70, 470), rng.uniform(896, 978)
        ellipse(x, y, 17, 12, COFFEE_D, rot=rng.uniform(0, 3))
        line(x - 10, y, x + 10, y, 3, C("3d1e0c"), 0.8)
    ellipse(560, 948, 34, 15, STEEL, rot=-0.25)
    line(590, 940, 688, 916, 11, STEEL_D)
    # small croissant on a plate, far left
    ellipse(150, 872, 104, 22, C("f7ecd2"))
    ellipse(150, 866, 86, 17, C("e8d9b8"))
    for dx, r in [(-56, 30), (-20, 40), (20, 40), (56, 30)]:
        ellipse(150 + dx, 838 - (r - 30) // 2, r, r - 6, C("d99a4e"))
    for dx in (-38, 0, 38):
        arc(150 + dx, 836, 16, 26, -1.1, 1.1, 5, C("b5762f"), 0.8)
    # sparkles of pride around the mug
    for sx, sy, s in [(548, 640, 17), (952, 612, 20), (918, 512, 14), (560, 452, 13)]:
        poly([(sx, sy - s), (sx + s * 0.28, sy - s * 0.28), (sx + s, sy),
              (sx + s * 0.28, sy + s * 0.28), (sx, sy + s), (sx - s * 0.28, sy + s * 0.28),
              (sx - s, sy), (sx - s * 0.28, sy - s * 0.28)], GOLD)
    # gentle vignette
    for i in range(26):
        rect(0, 0, 1024, 3 + i * 2, C("7a4a22"), 0.012)
        rect(0, 1021 - i * 2, 1024, 3 + i * 2, C("7a4a22"), 0.012)


def write_png(path):
    # downsample 2x (box filter) to 1024x1024
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x; i1 = r1 + 6 * x; j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
    raw = b"".join(b"\x00" + bytes(out[y * 3072:(y + 1) * 3072]) for y in range(1024))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    counter()
    owl()
    mug()
    pitcher_and_stream()
    foreground()
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    if out.startswith("/output"):
        os.makedirs("/output", exist_ok=True)
    n = write_png(out)
    print(f"wrote {out} {n} bytes")


if __name__ == "__main__":
    main()
