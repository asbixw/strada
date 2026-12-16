"""Procedural Lamborghini Aventador SVJ body shell for Strada.

Run from the project directory:
    python3 art/svj.py
It writes temp/svj_shell.packet; art/compose_cars.py appends the shared
Corsa brake calipers and forged wheel packet and wraps it as 6.car / 6-lite.car.
Axes here are Blender-like: X across, +Y forward, Z up.
"""
import math, struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# STR1 shader slots
PAINT, GLASS, PIANO, DARK, SILVER, CHROME, TIRE, RUBY, STOP, TAIL, LAMP, IVORY, BLUE, AMBER, CARBON, ALLOY, RED, STEEL, ACCENT = range(19)

def clamp(x, a=0.0, b=1.0): return min(b, max(a, x))
def mix(a, b, t): return a + (b - a) * t
def smooth(a, b, x):
    t = clamp((x - a) / (b - a))
    return t * t * (3 - 2 * t)
def curve(x, keys):
    if x <= keys[0][0]: return keys[0][1]
    if x >= keys[-1][0]: return keys[-1][1]
    for i in range(len(keys) - 1):
        x0, y0 = keys[i]; x1, y1 = keys[i + 1]
        if x0 <= x <= x1:
            t = (x - x0) / (x1 - x0)
            t = t * t * (3 - 2 * t)
            return mix(y0, y1, t)
    return keys[-1][1]

TAIL, NOSE = -2.274, 2.24
FRONT_AXLE, REAR_AXLE = 1.202, -1.338
FRONT_R, REAR_R = 0.340, 0.352
OFFSET = 0.842

W_KEYS = [(TAIL, .885), (-2.05, .955), (-1.55, .985), (-1.05, .978), (-.45, .942), (.15, .928),
          (.65, .938), (1.10, .962), (1.48, .958), (1.85, .905), (2.10, .805), (NOSE, .705)]
H_KEYS = [(TAIL, .875), (-2.02, .925), (-1.62, .915), (-1.25, .895), (-.92, .945), (-.55, 1.055),
          (-.22, 1.125), (.12, 1.112), (.50, 1.005), (.88, .825), (1.28, .712), (1.72, .632),
          (2.04, .545), (NOSE, .468)]
B_KEYS = [(TAIL, .845), (-1.65, .862), (-1.05, .826), (-.45, .786), (.15, .744), (.65, .728),
          (1.10, .716), (1.48, .704), (1.85, .652), (2.10, .575), (NOSE, .472)]
SILL_KEYS = [(TAIL, .215), (-2.05, .155), (-1.6, .135), (1.5, .135), (2.02, .165), (NOSE, .22)]

def W(y): return curve(y, W_KEYS)
def H(y): return curve(y, H_KEYS)
def B(y): return curve(y, B_KEYS)
def SILL(y): return curve(y, SILL_KEYS)

def sideX(y, z):
    w = W(y); b = B(y); s = SILL(y)
    t = clamp((z - s) / max(1e-5, b - s))
    return w * (0.952 + 0.048 * t + .022 * math.sin(math.pi * t) * (1.0 - .45 * t))

def topZ(y, u):
    b = B(y); h = H(y)
    p = 2.55 if -1.0 < y < .55 else 3.0
    return b + (h - b) * max(0.0, 1.0 - abs(u) ** p)

def topX(y, u): return W(y) * u

TRI = [[], [], []]  # pos, norm, mat/shade
def add_tri(a, b, c, mat, center=None, shade=None, flip=False):
    ax, ay, az = a; bx, by, bz = b; cx, cy, cz = c
    ux, uy, uz = bx - ax, by - ay, bz - az
    vx, vy, vz = cx - ax, cy - ay, cz - az
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ln = math.sqrt(nx * nx + ny * ny + nz * nz)
    if ln < 1e-9: return
    nx /= ln; ny /= ln; nz /= ln
    mx, my, mz = (ax + bx + cx) / 3, (ay + by + cy) / 3, (az + bz + cz) / 3
    if center is not None:
        dx, dy, dz = mx - center[0], my - center[1], mz - center[2]
        if nx * dx + ny * dy + nz * dz < 0:
            b, c = c, b
            nx, ny, nz = -nx, -ny, -nz
    if flip:
        b, c = c, b
        nx, ny, nz = -nx, -ny, -nz
    if shade is None:
        shade = int(clamp(168 + 92 * nz - 28 * abs(nx), 32, 250))
    for p in (a, b, c):
        TRI[0].append(p); TRI[1].append((nx, ny, nz)); TRI[2].append((mat, shade))

def add_quad(a, b, c, d, mat, center=None, shade=None):
    add_tri(a, b, c, mat, center, shade)
    add_tri(a, c, d, mat, center, shade)

def add_poly(points, mat, center=None, shade=None):
    for i in range(1, len(points) - 1):
        add_tri(points[0], points[i], points[i + 1], mat, center, shade)

def add_box(x0, x1, y0, y1, z0, z1, mat, c=None):
    if c is None: c = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    P = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)):
        add_quad(P[f[0]], P[f[1]], P[f[2]], P[f[3]], mat, c)

def add_prism(profile_yz, x0, x1, mat, center=None):
    # Closed prism extruded across X between x0 and x1.
    n = len(profile_yz)
    if center is None:
        cy = sum(p[0] for p in profile_yz) / n; cz = sum(p[1] for p in profile_yz) / n
        center = ((x0 + x1) / 2, cy, cz)
    for i in range(n):
        y0, z0 = profile_yz[i]; y1, z1 = profile_yz[(i + 1) % n]
        add_quad((x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1), mat, center)
    add_poly([(x0, y, z) for y, z in profile_yz], mat, center)
    add_poly([(x1, y, z) for y, z in profile_yz], mat, center)

def stations():
    ys = set()
    y = TAIL
    while y < NOSE - 1e-6:
        ys.add(round(y, 4)); y += .085
    ys.add(NOSE)
    for wy, wr in ((FRONT_AXLE, FRONT_R + .045), (REAR_AXLE, REAR_R + .045)):
        a = wy - wr - .05; b = wy + wr + .05
        j = 0
        while a < b:
            ys.add(round(clamp(a, TAIL, NOSE), 4)); a += .032; j += 1
    ys.add(round(-.22, 4)); ys.add(round(.12, 4)); ys.add(round(.88, 4))
    return sorted(ys)

RING_U = [1.0, .9, .78, .64, .5, .36, .22, .1, 0.0]

def ring(y):
    pts = []
    w = W(y); b = B(y); s = SILL(y)
    pts.append((0.0, y, s))
    pts.append((w * .44, y, s))
    pts.append((w * .82, y, s + .006))
    for t in (0.0, .17, .4, .66, .86):
        z = s + (b - s) * t
        pts.append((sideX(y, z), y, z))
    for u in RING_U:
        z = topZ(y, u)
        pts.append((topX(y, u) * (1.0 if u < 1 else 1.0), y, z))
    # mirror left half, from top back down to bottom, excluding the shared x=0 points
    right = pts[1:-1]
    left = [(-x, yy, zz) for (x, yy, zz) in reversed(right)]
    return pts + left

# indices in ring
N_RIGHT = len(RING_U) + 5 + 2  # center bottom + bottom side 2 + side 5 + top 9 = 17
# Actually pts before mirror has 17 entries (indices 0..16): 0 bottom center,
# 1-2 bottom side, 3-7 side t, 8-16 top including center top at 16.
def top_u(i):
    # top points indices 8..16 -> u RING_U[0..8]
    return RING_U[i - 8]

def seg_material(y, i, ring_len):
    # segment between point i and i+1 around the ring
    if i == ring_len - 1: return DARK
    ua, ub = (i, (i + 1) % ring_len)
    def mirror_idx(k): return k
    # map both sides to right-half canonical indices
    def canon(k):
        if k <= N_RIGHT - 1: return k
        return ring_len - k
    ca, cb = canon(ua), canon(ub)
    i0 = min(ca, cb)
    # bottom (0-1,1-2) or between bottom center left/right segments
    if i0 in (0, 1, ring_len - 2): return DARK
    # side segments: canonical 2-3,3-4,4-5,5-6,6-7 (t lower 0, .17, .4, .66, .86)
    if i0 == 2:
        zmid = SILL(y) + (B(y) - SILL(y)) * .085
        return PIANO if zmid < SILL(y) + .09 else PAINT
    if i0 in (3, 4, 5, 6):
        zmid = SILL(y) + (B(y) - SILL(y)) * {3: .285, 4: .53, 5: .76, 6: .93}[i0]
        # side intake black panel ahead of the rear wheel
        if -1.02 < y < -.46 and .43 < zmid < .735: return PIANO
        if y > .86 and zmid < .31: return CARBON
        return PAINT
    # top segments canonical k -> k+1 where k in 7..15 (top indices 8..16 => i0=7..15)
    um = (top_u(max(8, i0)) + top_u(min(16, i0 + 1))) * .5
    if i0 == 7:
        # shoulder/rail strip just inboard of the edge
        if .12 < y < .92 and um < .95: return PAINT
        return PAINT
    aum = abs(um)
    # glasshouse
    if .14 < y < .93 and aum < .64: return GLASS          # windscreen
    if -.82 < y < .66 and .62 <= aum <= .88: return GLASS  # side glass
    if -1.58 < y < -.58 and aum < .54: return GLASS        # engine cover
    if -.92 < y < -.55 and .62 <= aum <= .88: return PIANO
    return PAINT

def build_body():
    ys = stations()
    rings = [ring(y) for y in ys]
    rn = len(rings[0])
    body_c = (0, 0.15, .55)
    for k in range(len(ys) - 1):
        y0, y1 = ys[k], ys[k + 1]; ym = (y0 + y1) / 2
        r0, r1 = rings[k], rings[k + 1]
        for i in range(rn):
            j = (i + 1) % rn
            a, b, c, d = r0[i], r0[j], r1[j], r1[i]
            mat = seg_material(ym, i, rn)
            # wheel arch cut on side skin
            canon_i = i if i <= N_RIGHT - 1 else rn - i
            canon_j = j if j <= N_RIGHT - 1 else rn - j
            side_seg = min(canon_i, canon_j, 7) >= 2 and max(canon_i, canon_j) <= 7 and (
                (2 <= i <= 6) or (rn - 7 <= i <= rn - 3))
            skip = False
            if side_seg:
                pts = [a, b, c, d]
                for wy, zc, rr in ((FRONT_AXLE, FRONT_R, FRONT_R + .045), (REAR_AXLE, REAR_R, REAR_R + .045)):
                    R = rr + .008
                    if all((p[1] - wy) ** 2 + (p[2] - zc) ** 2 < R * R for p in pts):
                        skip = True
            if skip: continue
            add_quad(a, b, c, d, mat, body_c)
    # end caps as triangle fans to a centre point
    for y, sign in ((TAIL, -1), (NOSE, 1)):
        rr = ring(y)
        b = B(y); h = H(y); s = SILL(y)
        cz = (s + h) * .5
        ctr = (0.0, y, cz)
        for i in range(len(rr)):
            j = (i + 1) % len(rr)
            a, b2 = rr[i], rr[j]
            mz = (a[2] + b2[2] + cz) / 3; mx = (a[0] + b2[0]) / 3
            if y == TAIL:
                mat = PAINT if mz > b - .06 else (PIANO if mz > s + .05 else CARBON)
                if mz < s + .17: mat = CARBON
            else:
                mat = PAINT if mz > s + .16 else PIANO
            # orient outward along +/-Y
            add_tri(a, b2, ctr, mat, (0, y - sign * .4, cz))
        # grille / intake inserts
        if y == TAIL:
            add_box(-.52, .52, TAIL - .012, TAIL + .01, s + .07, s + .25, CARBON, (0, TAIL - .5, s + .16))
            for sx in (-1, 1):
                add_box(sx * .58, sx * .84, TAIL - .012, TAIL + .01, s + .07, s + .20, CARBON, (0, TAIL - .5, s + .13))
        else:
            for sx in (-1, 1):
                add_box(sx * .30, sx * .62, NOSE - .012, NOSE + .02, SILL(NOSE) + .02, SILL(NOSE) + .15, PIANO, (0, NOSE + .5, SILL(NOSE) + .08))

def build_arches():
    for wy, zc, rr, r in ((FRONT_AXLE, FRONT_R, FRONT_R + .045, FRONT_R), (REAR_AXLE, REAR_R, REAR_R + .045, REAR_R)):
        R = rr + .008
        for s in (-1, 1):
            # carbon arch lip ribbon
            n = 22
            prev = None
            for i in range(n + 1):
                th = -0.38 + (math.pi + .76) * i / n
                y = wy + R * math.cos(th); z = zc + R * math.sin(th)
                xo = s * (sideX(y, clamp(z, SILL(y), B(y))) + .016)
                xi = s * (sideX(y, clamp(z, SILL(y), B(y))) - .020)
                row = ((xi, y, z), (xo, y, z))
                if prev:
                    add_quad(prev[0], prev[1], row[1], row[0], CARBON, (s * .2, wy, zc))
                prev = row
            # dark inner wheel well wall + curved liner
            xin = s * (OFFSET - .105)
            add_quad((xin, wy - R, .12), (xin, wy + R, .12), (xin, wy + R, zc + R), (xin, wy - R, zc + R), PIANO, (s * .1, wy, zc))
            n2 = 18
            prev = None
            for i in range(n2 + 1):
                th = -0.1 + (math.pi + .2) * i / n2
                y = wy + R * math.cos(th); z = zc + R * math.sin(th)
                xo = s * (sideX(y, clamp(z, SILL(y), B(y))) - .006)
                row = ((xin, y, z), (xo, y, z))
                if prev:
                    add_quad(prev[0], prev[1], row[1], row[0], DARK, (s * .65, wy, zc))
                prev = row

def build_details():
    # front splitter and side canards
    add_box(-.86, .86, NOSE - .16, NOSE - .005, .135, .175, CARBON, (0, NOSE - .08, .155))
    for sx in (-1, 1):
        add_box(sx * .86, sx * .98, NOSE - .34, NOSE - .14, .17, .195, CARBON, (0, NOSE - .24, .182))
        add_box(sx * .62, sx * .80, NOSE - .34, NOSE - .10, .17, .275, CARBON, (0, NOSE - .2, .22))
    # side skirts
    for sx in (-1, 1):
        add_box(sx * .93, sx * .982, -1.02, .86, .155, .225, CARBON, (0, 0, .19))
        # door intake blade ahead of rear wheel
        add_prism([(-1.0, .50), (-.52, .47), (-.42, .66), (-.90, .72)], sx * .94, sx * 1.004, PIANO, (0, -.7, .6))
    # rear diffuser fins
    for i in range(-3, 4):
        x = i * .17
        add_box(x - .014, x + .014, TAIL + .02, TAIL + .33, .13, .30, CARBON, (x, TAIL + .17, .21))
    add_box(-.62, .62, TAIL - .005, TAIL + .32, .13, .165, CARBON, (0, TAIL + .15, .15))
    # exhaust tips
    for sx in (-1, 1):
        for dx in (-.075, .075):
            x = sx * .22 + dx
            add_box(x - .042, x + .042, TAIL - .035, TAIL + .04, .34, .415, STEEL, (x, TAIL - .5, .377))
            add_box(x - .030, x + .030, TAIL - .040, TAIL - .034, .35, .405, DARK, (x, TAIL - .5, .377))
    # rear wing: blade and twin pylons
    add_prism([(TAIL + .02, 1.095), (TAIL - .19, 1.145), (TAIL - .20, 1.185), (TAIL + .035, 1.16)],
              -.89, .89, CARBON, (0, TAIL - .1, 1.13))
    for sx in (-1, 1):
        add_box(sx * .48 - .022, sx * .48 + .022, TAIL + .03, TAIL + .14, .86, 1.13, PIANO, (sx * .48, TAIL + .08, 1.0))
        add_box(sx * .86, sx * .90, TAIL - .14, TAIL + .04, 1.08, 1.20, CARBON, (0, TAIL - .05, 1.14))
    # hood vents (two pairs) sitting just proud of the front lid
    for sx in (-1, 1):
        for (y0, y1, u0, u1) in ((1.18, 1.50, .18, .48), (1.62, 1.86, .22, .40)):
            pts = []
            for (yy, uu) in ((y0, u0), (y1, u0), (y1, u1), (y0, u1)):
                pts.append((sx * topX(yy, uu), yy, topZ(yy, uu) + .012))
            if sx < 0: pts = pts[::-1]
            add_quad(pts[0], pts[1], pts[2], pts[3], PIANO, (0, (y0 + y1) / 2, -1))
    # headlamp lenses and Y-shaped running lights on the front corners
    for sx in (-1, 1):
        for (y0, y1, u0, u1, mat, lift) in ((1.93, 2.18, .50, .83, GLASS, .014),):
            pts = []
            for (yy, uu) in ((y0, u0), (y1, u0 + .03), (y1, u1 - .03), (y0, u1)):
                pts.append((sx * topX(yy, uu), yy, topZ(yy, uu) + lift))
            if sx < 0: pts = pts[::-1]
            add_quad(pts[0], pts[1], pts[2], pts[3], mat, (0, (y0 + y1) / 2, .2))
        def lamp_strip(a, b, w=.028):
            # a,b are (y,u); lie just above the lid, follow it as a quad
            ay, au = a; by, bu = b
            dy, du = by - ay, bu - au
            ln = math.hypot(dy, du) or 1
            ny, nu = -du / ln * (.03 / W((ay + by) / 2)), dy / ln * .03
            P = []
            for (yy, uu) in ((ay - ny, au - nu), (by - ny, bu - nu), (by + ny, bu + nu), (ay + ny, au + nu)):
                P.append((sx * topX(yy, uu), yy, topZ(yy, uu) + .024))
            if sx < 0: P = P[::-1]
            add_quad(P[0], P[1], P[2], P[3], LAMP, (0, (ay + by) / 2, .1))
        lamp_strip((2.15, .61), (2.04, .765))
        lamp_strip((2.04, .765), (1.93, .70))
        lamp_strip((2.04, .765), (1.98, .84))
        # front corner air blade
        add_box(sx * .68, sx * .82, NOSE - .15, NOSE - .02, .23, .33, CARBON, (0, NOSE - .08, .28))
    # tail lamp Y motifs on rear cap
    for sx in (-1, 1):
        y = TAIL - .018
        def stripe(x0, z0, x1, z1, w=.032, mat=TAIL):
            dx, dz = x1 - x0, z1 - z0
            ln = math.hypot(dx, dz) or 1
            ox, oz = -dz / ln * w, dx / ln * w
            P = [(sx * (x0 + ox), y, z0 + oz), (sx * (x1 + ox), y, z1 + oz),
                 (sx * (x1 - ox), y, z1 - oz), (sx * (x0 - ox), y, z0 - oz)]
            add_quad(P[0], P[1], P[2], P[3], mat, (0, TAIL - .5, (z0 + z1) / 2))
        stripe(.42, .745, .62, .745)
        stripe(.62, .745, .80, .675)
        stripe(.62, .745, .78, .805)
        stripe(.50, .72, .76, .72, .012, STOP)
        # rear side black vent in the bumper
        add_box(sx * .60, sx * .80, TAIL - .012, TAIL + .02, .44, .58, PIANO, (0, TAIL - .5, .51))
    # centre tail light strip
    add_box(-.10, .10, TAIL - .02, TAIL - .008, .80, .825, STOP, (0, TAIL - .5, .812))
    # mirrors
    for sx in (-1, 1):
        add_box(sx * .88, sx * .98, .46, .54, .79, .84, PIANO, (sx * .9, .5, .8))
        add_prism([(.42, .80), (.60, .80), (.61, .90), (.47, .91)], sx * 1.00, sx * 1.11, PAINT, (sx * 1.06, .52, .855))
    # roof scoop
    add_prism([(-.72, 1.02), (-.30, 1.10), (-.28, 1.165), (-.70, 1.095)], -.10, .10, CARBON, (0, -.5, 1.08))
    # beltline/door seam impression
    for sx in (-1, 1):
        pts = []
        for y in (-.42, .56):
            z = B(y) - .015
            pts.append((sx * (sideX(y, B(y)) + .006), y, z))
        add_box(sx * .925, sx * .938, -.42, .56, .70, .713, PIANO, (0, .07, .70))

def main():
    build_body()
    build_arches()
    build_details()
    pos, nrm, mats = TRI
    n = len(pos)
    # remap Blender (x,y,z) -> game (x,z,-y)
    verts = []
    for (x, y, z), (nx, ny, nz), (mat, shade) in zip(pos, nrm, mats):
        gx, gy, gz = x, z, -y
        gnx, gny, gnz = nx, nz, -ny
        qx = int(round(gx * 12000)); qy = int(round(gy * 12000)); qz = int(round(gz * 12000))
        qx = max(-32768, min(32767, qx)); qy = max(-32768, min(32767, qy)); qz = max(-32768, min(32767, qz))
        qnx = int(round(gnx * 32000)); qny = int(round(gny * 32000)); qnz = int(round(gnz * 32000))
        qnx = max(-32768, min(32767, qnx)); qny = max(-32768, min(32767, qny)); qnz = max(-32768, min(32767, qnz))
        verts.append(struct.pack('<hhhhhhhh', qx, qy, qz, qnx, qny, qnz, int(mat), int(shade)))
    idx = list(range(n))
    out = struct.pack('<II', n, n) + b''.join(verts) + struct.pack('<%dI' % n, *idx)
    path = ROOT / 'temp' / 'svj_shell.packet'
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(out)
    print('SVJ shell', n // 3, 'triangles', len(out), 'bytes')

if __name__ == '__main__':
    main()
