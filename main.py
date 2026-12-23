#!/usr/bin/env python3
"""The cat clearly did not knock over that mug.

A deterministic, stdlib-only drawing program. It renders a wide-eyed,
halo-wearing house cat sitting in total innocence beside a toppled
coffee mug and a fresh spill, then writes entry.png (1024x1024).
The scene is drawn at 2x and box-downsampled for smooth edges, and
the PNG is encoded by hand with zlib/struct.
"""

import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
SIZE = 1024            # final image is SIZE x SIZE
W = SIZE * SS
H = SIZE * SS

# Palette
INK = (74, 44, 28)          # warm dark brown outlines
WALL_TOP = (250, 231, 199)
WALL_BOT = (244, 205, 155)
FLOOR_TOP = (183, 124, 79)
FLOOR_BOT = (138, 88, 52)
GLOW = (255, 238, 190)
RUG = (196, 105, 70)
RUG_IN = (214, 130, 90)
CAT = (240, 156, 74)        # orange tabby
CAT_DARK = (214, 118, 48)
CAT_LIGHT = (252, 196, 128)
CREAM = (255, 243, 222)
PINK = (244, 143, 152)
PINK_SOFT = (250, 178, 168)
EYE_GREEN = (84, 150, 92)
BLACK = (38, 28, 24)
WHITE = (255, 255, 252)
GOLD = (250, 196, 64)
TEAL = (31, 122, 125)
TEAL_DARK = (22, 92, 96)
COFFEE = (74, 42, 24)
COFFEE_LIGHT = (122, 76, 44)
SHADOW = (90, 52, 30)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, color, alpha=255):
        """Fill a horizontal run on row y (supersampled coords)."""
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            r, g, b = color
            for i in range(base, base + n * 3, 3):
                self.px[i] = (r * alpha + self.px[i] * inv) // 255
                self.px[i + 1] = (g * alpha + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (b * alpha + self.px[i + 2] * inv) // 255

    def rect(self, x0, y0, x1, y1, color, alpha=255):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self.span(y, x0 * SS, x1 * SS, color, alpha)

    def rrect(self, x0, y0, x1, y1, rad, color, alpha=255):
        for yy in range(int(y0 * SS), int(y1 * SS) + 1):
            y = yy / SS
            dy = max(y0 + rad - y, y - (y1 - rad), 0.0)
            inset = rad - math.sqrt(max(rad * rad - dy * dy, 0.0)) if dy else 0.0
            self.span(yy, (x0 + inset) * SS, (x1 - inset) * SS, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            t = (yy / SS - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(yy, (cx - dx) * SS, (cx + dx) * SS, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, color, alpha=255):
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        ext = math.sqrt(rx * rx + ry * ry)
        for yy in range(int((cy - ext) * SS), int((cy + ext) * SS) + 1):
            y = yy / SS - cy
            run_start = None
            for xx in range(int((cx - ext) * SS), int((cx + ext) * SS) + 1):
                x = xx / SS - cx
                u = (x * ca + y * sa) / rx
                v = (-x * sa + y * ca) / ry
                inside = u * u + v * v <= 1.0
                if inside and run_start is None:
                    run_start = xx
                elif not inside and run_start is not None:
                    self.span(yy, run_start, xx - 1, color, alpha)
                    run_start = None
            if run_start is not None:
                self.span(yy, run_start, int((cx + ext) * SS), color, alpha)

    def polygon(self, pts, color, alpha=255):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(yy, nodes[i] * SS, nodes[i + 1] * SS, color, alpha)

    def line(self, p1, p2, width, color, alpha=255):
        """Thick round-capped segment."""
        r = width / 2.0
        x0 = int((min(p1[0], p2[0]) - r) * SS)
        x1 = int((max(p1[0], p2[0]) + r) * SS)
        y0 = int((min(p1[1], p2[1]) - r) * SS)
        y1 = int((max(p1[1], p2[1]) + r) * SS)
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        length2 = dx * dx + dy * dy or 1.0
        for yy in range(max(0, y0), min(H - 1, y1) + 1):
            y = yy / SS
            run_start = None
            for xx in range(max(0, x0), min(W - 1, x1) + 1):
                x = xx / SS
                t = max(0.0, min(1.0, ((x - p1[0]) * dx + (y - p1[1]) * dy) / length2))
                ddx = x - (p1[0] + t * dx)
                ddy = y - (p1[1] + t * dy)
                inside = ddx * ddx + ddy * ddy <= r * r
                if inside and run_start is None:
                    run_start = xx
                elif not inside and run_start is not None:
                    self.span(yy, run_start, xx - 1, color, alpha)
                    run_start = None
            if run_start is not None:
                self.span(yy, run_start, min(W - 1, x1), color, alpha)

    def polyline(self, pts, width, color, alpha=255):
        for i in range(len(pts) - 1):
            self.line(pts[i], pts[i + 1], width, color, alpha)

    def bezier(self, p0, p1, p2, width, color, alpha=255, steps=28):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            mt = 1 - t
            pts.append((mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
                        mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]))
        self.polyline(pts, width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255, steps=40):
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color, alpha)

    def gradient(self, y0, y1, top, bot):
        for yy in range(int(y0 * SS), int(y1 * SS) + 1):
            t = (yy / SS - y0) / max(y1 - y0, 1)
            color = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self.span(yy, 0, W - 1, color)


def outlined_ellipse(c, cx, cy, rx, ry, fill, grow=6):
    c.ellipse(cx, cy, rx + grow, ry + grow, INK)
    c.ellipse(cx, cy, rx, ry, fill)


def sparkle(c, cx, cy, r, color=GOLD, alpha=235):
    c.polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
               (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
               (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
               (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)], color, alpha)


def draw():
    c = Canvas()

    # --- room -------------------------------------------------------------
    c.gradient(0, 700, WALL_TOP, WALL_BOT)
    c.gradient(700, SIZE, FLOOR_TOP, FLOOR_BOT)
    # floor plank seams
    for x in range(-200, 1200, 190):
        c.line((x, 1024), (x + 120, 712), 4, (120, 74, 42), 110)
    c.line((0, 712), (1024, 712), 5, (120, 74, 42), 130)
    # baseboard
    c.rect(0, 678, 1024, 706, (252, 240, 216))
    c.rect(0, 678, 1024, 686, (214, 182, 140))

    # warm glow behind the (entirely innocent) cat
    c.circle(425, 430, 360, GLOW, 120)
    c.circle(425, 430, 290, GLOW, 110)

    # framed fish picture, top right: motive, allegedly
    c.rrect(726, 78, 956, 292, 14, (122, 78, 46))
    c.rrect(742, 94, 940, 276, 8, (255, 246, 226))
    c.ellipse(832, 188, 62, 36, (94, 168, 196))
    c.polygon([(888, 188), (928, 156), (928, 220)], (94, 168, 196))
    c.circle(806, 178, 7, BLACK)
    c.arc(788, 196, 16, 12, 20, 140, 5, (52, 116, 140))
    for bx, by, br in ((770, 128, 9), (792, 112, 6), (884, 124, 7)):
        c.circle(bx, by, br, (170, 216, 232), 200)
    # small wall dots / bunting feel on the left
    for bx, by in ((92, 130), (150, 104), (208, 130)):
        c.circle(bx, by, 10, (226, 160, 110), 160)

    # rug
    c.ellipse(512, 872, 452, 138, INK)
    c.ellipse(512, 868, 446, 132, RUG)
    c.ellipse(512, 868, 392, 104, RUG_IN)
    c.ellipse(512, 868, 330, 78, RUG)
    for i in range(18):
        a = math.radians(i * 20)
        c.circle(512 + 418 * math.cos(a), 868 + 117 * math.sin(a), 7,
                 (255, 226, 188), 190)

    # soft shadows
    c.ellipse(425, 932, 285, 46, SHADOW, 90)
    c.ellipse(800, 888, 185, 40, SHADOW, 90)

    # --- coffee spill (under the mug, over the rug) -----------------------
    c.ellipse(806, 902, 178, 54, COFFEE)
    c.ellipse(692, 922, 104, 38, COFFEE)
    c.ellipse(918, 876, 80, 34, COFFEE)
    c.ellipse(772, 864, 80, 28, COFFEE)
    c.ellipse(852, 930, 112, 30, COFFEE)
    # glossy streaks
    c.arc(792, 896, 122, 34, 150, 235, 11, COFFEE_LIGHT, 230)
    c.arc(868, 918, 74, 20, 160, 250, 9, COFFEE_LIGHT, 210)
    c.ellipse(736, 884, 36, 10, COFFEE_LIGHT, 200)
    c.ellipse(896, 884, 26, 8, COFFEE_LIGHT, 180)
    # splash droplets
    for dx, dy, dr in ((612, 884, 11), (648, 938, 8), (986, 824, 10),
                       (1002, 902, 7), (664, 846, 7), (958, 952, 9),
                       (586, 930, 6), (906, 818, 6)):
        c.circle(dx, dy, dr, COFFEE)
        c.circle(dx - dr * 0.3, dy - dr * 0.3, dr * 0.32, COFFEE_LIGHT, 200)

    # --- body -------------------------------------------------------------
    outlined_ellipse(c, 425, 716, 232, 238, CAT, 7)
    # haunches
    outlined_ellipse(c, 252, 838, 104, 112, CAT, 6)
    outlined_ellipse(c, 598, 838, 104, 112, CAT, 6)
    # side stripes
    for sx, sy, flip in ((232, 680, 1), (244, 748, 1), (618, 680, -1), (606, 748, -1)):
        c.bezier((sx, sy), (sx + 52 * flip, sy + 16), (sx + 66 * flip, sy + 52),
                 17, CAT_DARK)
    # cream belly
    c.ellipse(425, 764, 132, 168, CREAM)
    c.ellipse(425, 742, 104, 138, (255, 250, 238))

    # tail wrapped neatly around the front, as if it had been there all day
    tail = [(206, 828), (176, 904), (262, 950), (404, 958), (492, 946)]
    c.polyline(tail, 62, INK)
    c.polyline(tail, 50, CAT)
    for tx, ty in ((196, 892), (258, 934), (348, 950), (438, 952)):
        c.line((tx - 4, ty - 22), (tx + 8, ty + 22), 14, CAT_DARK)
    c.circle(496, 945, 25, CREAM)  # pale tail tip

    # left front leg, planted primly
    c.rrect(312, 742, 398, 928, 40, INK)
    c.rrect(319, 742, 391, 922, 34, CAT)
    c.line((330, 806), (380, 796), 13, CAT_DARK)
    c.line((330, 856), (380, 846), 13, CAT_DARK)
    outlined_ellipse(c, 355, 930, 58, 30, CREAM, 5)
    for tx in (332, 355, 378):
        c.line((tx, 912), (tx, 934), 5, INK)

    # right front leg, raised in a shrug of pure innocence
    c.line((566, 676), (676, 540), 86, INK)
    c.line((566, 676), (676, 540), 72, CAT)
    c.bezier((592, 632), (622, 606), (648, 574), 14, CAT_DARK)
    outlined_ellipse(c, 692, 512, 56, 62, CREAM, 6)
    # toe beans facing the viewer
    c.ellipse(692, 532, 24, 19, PINK)
    for bx, by in ((656, 492), (680, 478), (706, 478), (728, 494)):
        c.ellipse(bx, by, 11, 14, PINK)

    # --- ears -------------------------------------------------------------
    for pts, inner in (
            ([(272, 300), (292, 104), (424, 200)],
             [(306, 262), (318, 152), (392, 206)]),
            ([(578, 300), (558, 104), (426, 200)],
             [(544, 262), (532, 152), (458, 206)])):
        cx = sum(p[0] for p in pts) / 3
        cy = sum(p[1] for p in pts) / 3
        big = [(cx + (x - cx) * 1.07, cy + (y - cy) * 1.07) for x, y in pts]
        c.polygon(big, INK)
        c.polygon(pts, CAT)
        c.polygon(inner, PINK_SOFT)

    # --- head -------------------------------------------------------------
    outlined_ellipse(c, 425, 408, 214, 196, CAT, 7)
    # cheek fluff
    c.polygon([(224, 470), (176, 520), (238, 536)], CAT)
    c.polygon([(626, 470), (674, 520), (612, 536)], CAT)
    # forehead tabby stripes
    for sx in (368, 425, 482):
        c.bezier((sx, 232), (sx - 4, 272), (sx, 306), 17, CAT_DARK)
    c.bezier((292, 292), (316, 316), (330, 344), 14, CAT_DARK)
    c.bezier((558, 292), (534, 316), (520, 344), 14, CAT_DARK)
    # muzzle + chin
    c.ellipse(386, 512, 62, 44, CREAM)
    c.ellipse(464, 512, 62, 44, CREAM)
    c.ellipse(425, 548, 44, 30, CREAM)
    # blush
    c.ellipse(272, 492, 40, 24, PINK_SOFT, 150)
    c.ellipse(578, 492, 40, 24, PINK_SOFT, 150)

    # wide, unbothered eyes, glancing sideways at the evidence
    for ex in (342, 508):
        outlined_ellipse(c, ex, 404, 50, 60, WHITE, 6)
        c.circle(ex + 13, 398, 31, EYE_GREEN)
        c.circle(ex + 13, 398, 31, EYE_GREEN)
        c.ellipse(ex + 16, 398, 15, 24, BLACK)
        c.circle(ex + 6, 384, 10, WHITE)
        c.circle(ex + 24, 416, 5, WHITE)

    # nose and tiny "who, me?" mouth
    c.polygon([(402, 478), (448, 478), (425, 504)], PINK)
    c.line((425, 504), (425, 518), 6, INK)
    c.arc(404, 514, 22, 16, 15, 165, 6, INK)
    c.arc(446, 514, 22, 16, 15, 165, 6, INK)

    # whiskers
    for wy, tilt in ((486, -16), (512, 0), (538, 16)):
        c.bezier((330, wy), (252, wy + tilt), (182, wy + tilt * 2), 6, INK, 190)
        c.bezier((520, wy), (598, wy + tilt), (668, wy + tilt * 2), 6, INK, 190)

    # halo: the finishing touch of a blameless creature
    c.arc(425, 84, 112, 30, 0, 360, 30, GOLD, 70)
    c.arc(425, 84, 112, 30, 0, 360, 15, GOLD)
    c.arc(425, 84, 112, 30, 180, 330, 6, (255, 232, 160))
    sparkle(c, 272, 96, 22)
    sparkle(c, 590, 70, 17)
    sparkle(c, 640, 168, 13)
    sparkle(c, 196, 210, 14)

    # --- toppled mug ------------------------------------------------------
    # handle sticking up
    c.arc(788, 730, 50, 44, 180, 360, 32, INK)
    c.arc(788, 730, 50, 44, 180, 360, 20, TEAL)
    # body, lying on its side, mouth toward the spill
    body = [(700, 716), (884, 744), (884, 862), (700, 834)]
    cx = sum(p[0] for p in body) / 4
    cy = sum(p[1] for p in body) / 4
    big = [(cx + (x - cx) * 1.035, cy + (y - cy) * 1.06) for x, y in body]
    c.polygon(big, INK)
    c.polygon(body, TEAL)
    # cream band + paw-print motif on the mug
    c.polygon([(742, 722), (786, 728), (786, 848), (742, 842)], CREAM)
    c.ellipse(764, 796, 15, 12, TEAL_DARK)
    for bx, by in ((744, 772), (760, 762), (778, 764), (788, 778)):
        c.ellipse(bx, by, 7, 9, TEAL_DARK)
    c.polygon([(830, 736), (884, 744), (884, 862), (830, 854)], TEAL_DARK)
    # base (left end) and open mouth (right end)
    c.rot_ellipse(702, 775, 26, 62, 8, TEAL_DARK)
    c.rot_ellipse(884, 803, 40, 66, 8, INK)
    c.rot_ellipse(884, 803, 34, 60, 8, CREAM)
    c.rot_ellipse(888, 803, 25, 50, 8, COFFEE)
    c.rot_ellipse(880, 778, 10, 20, 8, COFFEE_LIGHT, 190)
    # last drip escaping the mouth
    c.bezier((902, 848), (918, 872), (916, 892), 11, COFFEE)
    c.circle(916, 900, 9, COFFEE)

    # steam curls off the fresh spill
    for sx, phase in ((742, 0), (822, 26), (902, -14)):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((sx + 18 * math.sin(t * 5.2 + phase), 848 - 138 * t))
        c.polyline(pts, 10, WHITE, 62)
        c.polyline(pts, 5, WHITE, 88)

    # scattered coffee beans
    for bx, by, ang in ((640, 968, 24), (742, 986, -18), (902, 972, 40),
                        (976, 928, -30)):
        c.rot_ellipse(bx, by, 17, 12, ang, COFFEE)
        a = math.radians(ang)
        c.line((bx - 12 * math.cos(a), by - 12 * math.sin(a)),
               (bx + 12 * math.cos(a), by + 12 * math.sin(a)), 4, COFFEE_LIGHT)

    return c


def downsample(canvas):
    """Box-downsample the supersampled canvas to SIZE x SIZE RGB rows."""
    rows = []
    src = canvas.px
    for y in range(SIZE):
        row = bytearray(SIZE * 3)
        top = (2 * y) * W * 3
        bot = (2 * y + 1) * W * 3
        for x in range(SIZE):
            i = (2 * x) * 3
            o = x * 3
            for ch in range(3):
                row[o + ch] = (src[top + i + ch] + src[top + i + 3 + ch] +
                               src[bot + i + ch] + src[bot + i + 3 + ch] + 2) // 4
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + row for row in rows)
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    data = png_bytes(downsample(draw()))
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(data)
    print(f"wrote {path} ({len(data)} bytes, {SIZE}x{SIZE})")


if __name__ == "__main__":
    main()
