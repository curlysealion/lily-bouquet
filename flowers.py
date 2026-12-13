#!/usr/bin/env python3

import math
import os
import shutil
import sys
import time
import argparse
import random

DEFAULT_MESSAGE = ["lwan tl", "for chu ♥"]

RAMP = " .:-=+*#%@"
PITCH = 0.60                        # camera looks down on the bouquet
VIEW_LIGHT = (-0.45, 0.65, 0.62)    # light direction (view space)


# ---------------------------------------------------------------- helpers
def lerp(a, b, t):
    t = max(0.0, min(1.0, t))
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)

def norm(v):
    l = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    return (v[0] / l, v[1] / l, v[2] / l) if l > 1e-9 else (0.0, 1.0, 0.0)

def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])

def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

def rot_x(p, a):
    c, s = math.cos(a), math.sin(a)
    return (p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c)

def rot_y(p, a):
    c, s = math.cos(a), math.sin(a)
    return (p[0] * c + p[2] * s, p[1], -p[0] * s + p[2] * c)


# A Mesh is (verts, tris, colorfn).  vert = (x, y, z, nx, ny, nz, u, v)
# A Splat is (x, y, z, r, g, b, char) -- used for thin things (stems, stamens)

def surface(f, color, nu, nv, closed_v=False):
    verts, e = [], 1e-3
    for i in range(nu + 1):
        u = i / nu
        for j in range(nv + 1):
            v = -1 + 2 * j / nv
            p = f(u, v)
            du = sub(f(min(u + e, 1.0), v), f(max(u - e, 0.0), v))
            dv = sub(f(u, min(v + e, 1.0)), f(u, max(v - e, -1.0)))
            n = norm(cross(du, dv))
            verts.append((p[0], p[1], p[2], n[0], n[1], n[2], u, v))
    tris, w = [], nv + 1
    for i in range(nu):
        for j in range(nv):
            a = i * w + j
            tris.append((a, a + 1, a + w))
            tris.append((a + 1, a + w + 1, a + w))
    return (verts, tris, color)

def place_mesh(mesh, tilt, az, pos, scale=1.0):
    verts, tris, col = mesh
    out = []
    for (x, y, z, nx, ny, nz, u, v) in verts:
        p = rot_y(rot_x((x * scale, y * scale, z * scale), tilt), az)
        n = rot_y(rot_x((nx, ny, nz), tilt), az)
        out.append((p[0] + pos[0], p[1] + pos[1], p[2] + pos[2],
                    n[0], n[1], n[2], u, v))
    return (out, tris, col)

def place_splats(splats, tilt, az, pos, scale=1.0):
    out = []
    for (x, y, z, r, g, b, ch) in splats:
        p = rot_y(rot_x((x * scale, y * scale, z * scale), tilt), az)
        out.append((p[0] + pos[0], p[1] + pos[1], p[2] + pos[2], r, g, b, ch))
    return out

def splats_from(points, rgb, ch):
    return [(p[0], p[1], p[2], rgb[0], rgb[1], rgb[2], ch) for p in points]


# ------------------------------------------------------------------- lily
THROAT = (200, 205, 70)
PINK = (230, 70, 140)
WHITE = (255, 242, 248)
SPOT = (130, 15, 55)

def petal_fn(theta, length, width, lift, curl):
    def f(u, v):
        r = length * (0.12 + 0.88 * u)
        y = lift * u - curl * u ** 2.6                       # rise, then recurve
        w = width * max(0.0, math.sin(math.pi * u ** 0.62)) ** 0.8
        y += 0.30 * v * v * (1 - u) ** 0.5                   # trough down the middle
        y += 0.07 * math.sin(11 * u) * abs(v) * u            # ruffled edge
        lat = v * w
        return (r * math.cos(theta) - lat * math.sin(theta), y,
                r * math.sin(theta) + lat * math.cos(theta))
    return f

def petal_color(u, v):
    av = abs(v)
    if u < 0.14:
        return THROAT, 0.8
    pinkness = 0.9 * (1 - av ** 1.5) * (1 - 0.5 * u)
    rgb = lerp(WHITE, PINK, pinkness)
    mod = 0.95 + 0.2 * u
    if av < 0.08:                                            # midrib
        rgb = lerp(rgb, (150, 190, 80), 0.45 if u < 0.6 else 0.1)
        mod *= 0.7
    elif av > 0.9:                                           # petal outline
        mod *= 0.75
    if 0.2 < u < 0.7 and av < 0.7:                           # freckles
        if math.sin(u * 83 + v * 47) * math.sin(u * 51 - v * 71) > 0.75:
            rgb, mod = SPOT, 0.55
    return rgb, mod

def throat_mesh():
    def f(u, v):
        phi = math.pi * (v + 1)
        rad = 0.16 + 0.34 * u * u
        return (rad * math.cos(phi), 0.55 * u - 0.1, rad * math.sin(phi))
    return surface(f, lambda u, v: (THROAT, 0.75), 6, 14)

def make_lily():
    meshes = []
    for k in range(6):
        theta = k * math.pi / 3
        if k % 2 == 0:       # outer tepals: narrower, pointier
            f = petal_fn(theta, 2.5, 0.50, 1.5, 1.45)
        else:                # inner tepals: broader
            f = petal_fn(theta, 2.4, 0.64, 1.4, 1.40)
        meshes.append(surface(f, petal_color, 16, 9))
    meshes.append(throat_mesh())

    splats = []
    for k in range(6):                                       # arching stamens
        th = k * math.pi / 3 + math.pi / 6
        line = []
        for i in range(14):
            t = i / 13
            r = 0.85 * t ** 1.1
            line.append((r * math.cos(th), 0.2 + 0.8 * t - 0.4 * t * t,
                         r * math.sin(th)))
        splats += splats_from(line, (235, 235, 200), ".")
        tip, prev = line[-1], line[-3]
        d = norm(sub(tip, prev))
        anth = [(tip[0] + d[0] * s * 0.09, tip[1] + d[1] * s * 0.09,
                 tip[2] + d[2] * s * 0.09) for s in (-1, 0, 1)]
        splats += splats_from(anth, (225, 100, 20), "o")
    pist = [(0.18 * (i / 12) ** 2, 0.2 + 0.75 * i / 12, 0.0) for i in range(13)]
    splats += splats_from(pist, (130, 200, 90), "|")
    splats += splats_from([(pist[-1][0], pist[-1][1] + 0.05, 0.0)], (245, 225, 120), "*")
    return meshes, splats

def make_bud(length=2.0):
    def f(u, v):
        phi = math.pi * (v + 1)
        prof = max(0.0, math.sin(math.pi * u ** 0.6)) ** 0.75
        rad = 0.52 * prof * (1 + 0.12 * math.cos(3 * phi))
        return (rad * math.cos(phi), length * u, rad * math.sin(phi))

    def col(u, v):
        rgb = lerp((60, 150, 70), (250, 228, 238), (u - 0.2) / 0.5)
        mod = 0.65 if math.cos(3 * math.pi * (v + 1)) > 0.92 else 1.0
        return rgb, mod
    return [surface(f, col, 18, 24)], []


# -------------------------------------------------------------- bouquet
def bezier(p0, p1, p2, p3, t):
    a = 1 - t
    return tuple(a ** 3 * p0[i] + 3 * a * a * t * p1[i] + 3 * a * t * t * p2[i]
                 + t ** 3 * p3[i] for i in range(3))

def make_stem(base, axis, gather_off):
    gather = (gather_off[0], -2.4, gather_off[1])
    end = (0.0, -5.0, 0.0)
    p1 = (base[0] - axis[0] * 1.8, base[1] - axis[1] * 1.8, base[2] - axis[2] * 1.8)
    pts = []
    for i in range(140):
        p = bezier(base, p1, gather, end, i / 139)
        pts += [p, (p[0] + 0.07, p[1], p[2])]
    return splats_from(pts, (60, 155, 70), "|")

def make_leaf(base, az, length=3.2, width=0.36):
    d = (math.sin(az), math.cos(az))
    side = (math.cos(az), -math.sin(az))

    def f(u, v):
        h = length * u
        y = 1.3 * u - 2.0 * u * u
        w = width * max(0.0, math.sin(math.pi * u ** 0.8))
        return (base[0] + d[0] * h + side[0] * v * w,
                base[1] + y + 0.1 * v * v,
                base[2] + d[1] * h + side[1] * v * w)

    def col(u, v):
        return lerp((25, 105, 45), (95, 185, 80), u), (0.6 if abs(v) < 0.1 else 1.0)
    return surface(f, col, 14, 6)

def build_scene():
    meshes, splats = [], []
    lily_m, lily_s = make_lily()
    bud_m, bud_s = make_bud()

    # (kind, azimuth, radius from axis, height, tilt, scale)
    plan = []
    for k in range(3):                                       # inner ring: higher, more upright
        plan.append(("lily", k * 2 * math.pi / 3 + 0.35, 1.5, 3.5 + 0.25 * (k % 2), 0.50, 0.95))
    for k in range(3):                                       # outer ring: lower, leaning out
        plan.append(("lily", k * 2 * math.pi / 3 + 0.35 + math.pi / 3, 3.2,
                     2.1 + 0.3 * (k % 2), 0.85, 1.0))
    for kind, az, rad, h, tilt, sc in plan:
        pos = (rad * math.sin(az), h, rad * math.cos(az))
        ms, ss = (lily_m, lily_s) if kind == "lily" else (bud_m, bud_s)
        for m in ms:
            meshes.append(place_mesh(m, tilt, az, pos, sc))
        splats += place_splats(ss, tilt, az, pos, sc)
        axis = rot_y(rot_x((0, 1, 0), tilt), az)
        splats += make_stem(pos, axis, (0.25 * math.sin(az), 0.25 * math.cos(az)))

    for k in range(6):                                       # leaves
        meshes.append(make_leaf((0.0, -2.9, 0.0), k * math.pi / 3 + 0.35,
                                length=3.0 + 0.5 * (k % 2)))

    ribbon = (235, 65, 120)                                  # ribbon + bow
    ring = [(0.5 * math.cos(2 * math.pi * i / 80), y, 0.5 * math.sin(2 * math.pi * i / 80))
            for y in (-2.9, -3.2, -3.5) for i in range(80)]
    bow = []
    for sgn in (-1, 1):
        for i in range(50):
            t = i / 49
            bow.append((sgn * 1.4 * math.sin(math.pi * t),
                        -3.2 + 0.75 * math.sin(2 * math.pi * t), 0.58))
    tails = [(sgn * 0.12 * i, -3.4 - 0.18 * i, 0.6) for sgn in (-1, 1) for i in range(8)]
    splats += splats_from(ring + bow + tails, ribbon, "#")
    return meshes, splats


# -------------------------------------------------------------- renderer
def fit(meshes, splats, W, H):
    cp, sp = math.cos(PITCH), math.sin(PITCH)
    pts = [(v[0], v[1], v[2]) for m in meshes for v in m[0][::5]]
    pts += [(s[0], s[1], s[2]) for s in splats[::5]]
    xmax, ys = 0.0, []
    for a in [i * math.pi / 6 for i in range(12)]:
        c, s = math.cos(a), math.sin(a)
        for (x, y, z) in pts:
            xmax = max(xmax, abs(x * c + z * s))
            ys.append(y * cp - (-x * s + z * c) * sp)
    ymin, ymax = min(ys), max(ys)
    rpu = min((H - 1) / (ymax - ymin), (W - 1) / (4.0 * xmax)) * 0.96
    return rpu, (ymin + ymax) / 2

def render(meshes, splats, angle, W, H, rpu, ymid, color):
    c, s = math.cos(angle), math.sin(angle)
    cp, sp = math.cos(PITCH), math.sin(PITCH)
    Lx, Ly, Lz = norm(VIEW_LIGHT)
    lm = (c * Lx + sp * s * Ly - cp * s * Lz,                # light in model space
          cp * Ly + sp * Lz,
          s * Lx - sp * c * Ly + cp * c * Lz)
    cam, hx, hy = 30.0, W / 2.0, H / 2.0
    zbuf = [[-1e9] * W for _ in range(H)]
    cells = [[None] * W for _ in range(H)]
    eps = -0.12

    for verts, tris, colfn in meshes:
        pv = []
        for (x, y, z, nx, ny, nz, u, v) in verts:
            x1 = x * c + z * s
            z1 = -x * s + z * c
            y2 = y * cp - z1 * sp
            z2 = y * sp + z1 * cp
            f = cam / (cam - z2)
            br = abs(nx * lm[0] + ny * lm[1] + nz * lm[2])
            pv.append((hx + x1 * rpu * 2.0 * f, hy - (y2 - ymid) * rpu * f, z2, br, u, v))
        for (ia, ib, ic) in tris:
            ax, ay, az_, abr, au, av = pv[ia]
            bx, by, bz, bbr, bu, bv = pv[ib]
            cx, cy, cz, cbr, cu, cv = pv[ic]
            den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if -1e-9 < den < 1e-9:
                continue
            x0 = max(0, int(min(ax, bx, cx) - 0.5))
            x1_ = min(W - 1, int(max(ax, bx, cx) + 0.5))
            y0 = max(0, int(min(ay, by, cy) - 0.5))
            y1_ = min(H - 1, int(max(ay, by, cy) + 0.5))
            inv = 1.0 / den
            for py in range(y0, y1_ + 1):
                fy = py + 0.5
                zrow, crow = zbuf[py], cells[py]
                for px in range(x0, x1_ + 1):
                    fx = px + 0.5
                    w0 = ((by - cy) * (fx - cx) + (cx - bx) * (fy - cy)) * inv
                    w1 = ((cy - ay) * (fx - cx) + (ax - cx) * (fy - cy)) * inv
                    w2 = 1.0 - w0 - w1
                    if w0 < eps or w1 < eps or w2 < eps:
                        continue
                    z = w0 * az_ + w1 * bz + w2 * cz
                    if z > zrow[px]:
                        zrow[px] = z
                        crow[px] = (colfn, w0 * au + w1 * bu + w2 * cu,
                                    w0 * av + w1 * bv + w2 * cv,
                                    w0 * abr + w1 * bbr + w2 * cbr)

    for (x, y, z, r, g, b, ch) in splats:
        x1 = x * c + z * s
        z1 = -x * s + z * c
        y2 = y * cp - z1 * sp
        z2 = y * sp + z1 * cp
        f = cam / (cam - z2)
        px = int(hx + x1 * rpu * 2.0 * f)
        py = int(hy - (y2 - ymid) * rpu * f)
        if 0 <= px < W and 0 <= py < H and z2 + 0.05 > zbuf[py][px]:
            zbuf[py][px] = z2 + 0.05
            cells[py][px] = (None, ch, (r, g, b), 0.85)

    last = len(RAMP) - 1
    lines = []
    for row in cells:
        out, prev = [], None
        for cell in row:
            if cell is None:
                out.append(" ")
                continue
            colfn, a, b_, br = cell
            if colfn is None:
                ch, rgb = a, b_
            else:
                rgb, mod = colfn(a, b_)
                level = (0.30 + 0.70 * br) * mod
                ch = RAMP[max(2, min(last, int(level * last + 0.5)))]
                br = level
            out_ch = ch
            if color:
                k = 0.4 + 0.6 * min(1.0, br)
                code = (int(rgb[0] * k) // 8 * 8, int(rgb[1] * k) // 8 * 8,
                        int(rgb[2] * k) // 8 * 8)
                if code != prev:
                    out.append("\x1b[38;2;%d;%d;%dm" % code)
                    prev = code
            out.append(out_ch)
        if color:
            out.append("\x1b[0m")
        lines.append("".join(out))
    return lines


# --------------------------------------------------------------- message
PINK_BASE = (255, 170, 210)       # pastel pink
PINK_DEEP = (240, 130, 185)
PINK_GLINT = (255, 248, 252)      # near-white highlight

def message_block(lines, W, phase, color):
    """Centered, shimmering pastel-pink text (a highlight sweeps across it)."""
    out = [""]                                               # blank spacer row
    for li, text in enumerate(lines):
        text = text[:W - 2]
        pad = " " * ((W - len(text)) // 2)
        if not color:
            out.append(pad + text)
            continue
        span = len(text) + 24
        glint = ((phase * 14 + li * 9) % span) - 12          # sweep position
        parts = ["\x1b[1m", pad]
        for i, ch in enumerate(text):
            if ch == " ":
                parts.append(" ")
                continue
            base = lerp(PINK_BASE, PINK_DEEP, 0.5 + 0.5 * math.sin(i * 0.45 + phase * 2.0))
            h = math.exp(-((i - glint) / 3.2) ** 2)          # shine
            r, g, b = lerp(base, PINK_GLINT, h)
            parts.append("\x1b[38;2;%d;%d;%dm%s" % (r, g, b, ch))
        parts.append("\x1b[0m")
        out.append("".join(parts))
    return out


# ------------------------------------------------------------------ main
def supports_ansi():
    if not sys.stdout.isatty():
        return False
    if os.name == "nt":
        os.system("")                    # enables VT escape codes on Win10+
        return bool(os.environ.get("WT_SESSION") or os.environ.get("TERM")
                    or os.environ.get("ANSICON")
                    or sys.getwindowsversion().build >= 14393)
    return os.environ.get("TERM", "") != "dumb"

def parse_message(raw):
    lines = []
    for part in raw:
        lines += part.split("|")
    return [l.strip() for l in lines if l.strip()][:2]

def main():
    ap = argparse.ArgumentParser(description="3D ASCII lily bouquet")
    ap.add_argument("-m", "--message", nargs="+", metavar="LINE",
                    help='up to two lines of text, e.g. -m "Happy Birthday" "Love, Sam"')
    ap.add_argument("--static", action="store_true", help="print a single frame")
    ap.add_argument("--no-color", action="store_true", help="plain shading characters")
    args = ap.parse_args()

    lines = parse_message(args.message) if args.message else parse_message(DEFAULT_MESSAGE)
    ansi = supports_ansi()
    color = ansi and not args.no_color
    size = shutil.get_terminal_size((110, 44))
    W = max(60, min(size.columns - 1, 130))
    H = max(24, min(size.lines - 2, 52))
    HB = H - (len(lines) + 1 if lines else 0)               # rows left for the flowers
    meshes, splats = build_scene()
    rpu, ymid = fit(meshes, splats, W, HB)

    def frame_for(angle, phase):
        rows = render(meshes, splats, angle, W, HB, rpu, ymid, color)
        if lines:
            rows += message_block(lines, W, phase, color)
        return rows

    if args.static or not ansi:
        print("\n".join(frame_for(0.6, 1.2)))
        if not ansi and not args.static:
            print("\n(Animation needs a real terminal - showing a single frame.)")
        return

    sys.stdout.write("\x1b[2J\x1b[?25l")
    try:
        a = 0.0
        while True:
            t0 = time.time()
            sys.stdout.write("\x1b[H" + "\n".join(frame_for(a, a)))
            sys.stdout.flush()
            a += 0.06
            time.sleep(max(0.0, 0.04 - (time.time() - t0)))
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[0m\x1b[?25h\n")

def update_hearts(hearts, dt):
    while len(hearts) < NUM_HEARTS:
        hearts.append([random.random(), 1.0 + random.random(), random.uniform(0.03, 0.08),
                       random.uniform(0, 6.28), random.choice(HEART_COLORS)])
    for h in hearts:
        h[1] -= h[2] * dt
        if h[1] < 0:
            h[0], h[1], h[4] = random.random(), 1.0, random.choice(HEART_COLORS)
NUM_HEARTS = 18
HEART_COLORS = [161, 197, 204, 205, 211, 218]

if __name__ == "__main__":
    main()