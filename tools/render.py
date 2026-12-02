import math, sys, subprocess, os
import cairo
import numpy as np
import geopandas as gpd
from pyproj import Transformer
from shapely.geometry import Polygon, MultiPolygon

W, H, FPS = 1080, 1920, 30
DUR = 48.2

# ---------- brand ----------
def hexc(h):
    h = h.lstrip('#'); return tuple(int(h[i:i+2], 16)/255 for i in (0, 2, 4))
DARK = hexc('#132811'); MID = hexc('#2f5d27'); GREEN = hexc('#2d5a25')
SAGE = hexc('#cfdebe'); LIGHT = hexc('#eef5e6'); AMBER = hexc('#f2b544'); RED = hexc('#ef7b5a')
FONT = "Fira Sans"

# ---------- timing ----------
SEGS = [
 (0.00, 2.96, "Your wetland area might be seventy percent wrong…"),
 (3.15, 5.20, "and your GIS never warned you."),
 (5.56, 6.15, "Here's why."),
 (6.62, 8.52, "Most web maps use Web Mercator."),
 (8.95, 13.04, "It keeps shapes right, but it stretches area as you move away from the equator."),
 (13.55, 16.72, "At forty degrees north, think Colorado or Pennsylvania,"),
 (17.06, 20.45, "every polygon looks about seventy percent bigger than it really is."),
 (20.85, 21.51, "In Alaska?"),
 (21.81, 23.60, "More than four times bigger."),
 (24.03, 28.63, "So if you calculate a wetland, or a burn scar, with planar area in Web Mercator,"),
 (28.91, 31.40, "that inflated number goes straight into your report."),
 (31.90, 32.92, "The fix is simple."),
 (33.32, 36.36, "In your GIS software, calculate geodesic area."),
 (36.72, 40.99, "Or project your data to an equal-area system, like USA Contiguous Albers."),
 (41.37, 42.34, "Right shape on the map."),
 (42.60, 43.80, "Right number in the report."),
 (44.23, 48.00, "Follow Eco Labs for GIS tips that actually matter in the field."),
]
# word timings by character share; chunks of <=4 words / ~20 chars
CHUNKS = []  # (start, end, [(word, ws, we)])
for a, b, txt in SEGS:
    words = txt.split()
    tot = sum(len(w) + 1 for w in words)
    t = a; wt = []
    for w in words:
        d = (b - a) * (len(w) + 1) / tot
        wt.append((w, t, t + d)); t += d
    cur = []
    for item in wt:
        if cur and (len(cur) >= 4 or sum(len(x[0]) + 1 for x in cur) + len(item[0]) > 20):
            CHUNKS.append(cur); cur = []
        cur.append(item)
    if cur: CHUNKS.append(cur)

WT = [(w.lower().strip('.,?…'), a) for ch in CHUNKS for (w, a, b) in ch]
def wt(word, after=0.0):
    for w, a in WT:
        if a >= after and w.startswith(word): return a
    raise KeyError(word)
# ---------- helpers ----------
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x):
    x = clamp(x); return 4*x*x*x if x < .5 else 1 - (-2*x + 2)**3 / 2
def eout(x):
    x = clamp(x); return 1 - (1 - x)**3
def back(x):
    x = clamp(x); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3*(x-1)**3 + c1*(x-1)**2
def P(t, a, d=0.45): return clamp((t - a) / d)
def popk(t, *ats, amt=.08):
    return 1 + amt*sum(math.sin(math.pi*clamp((t - a)/.32)) for a in ats)
def scaled(ctx, x, y, k, fn):
    ctx.save(); ctx.translate(x, y); ctx.scale(k, k); ctx.translate(-x, -y); fn(); ctx.restore()

def font(ctx, size, bold=True, black=False):
    fam = FONT + (" Black" if black else (" ExtraBold" if bold else ""))
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if (bold and not black) else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)

def text(ctx, s, x, y, size, col, a=1.0, align='c', bold=True, black=False):
    if a <= 0: return 0
    font(ctx, size, bold, black)
    e = ctx.text_extents(s)
    if align == 'c': xx = x - e.x_advance/2
    elif align == 'r': xx = x - e.x_advance
    else: xx = x
    ctx.set_source_rgba(*col, a); ctx.move_to(xx, y); ctx.show_text(s)
    return e.x_advance

def twidth(ctx, s, size, bold=True, black=False):
    font(ctx, size, bold, black); return ctx.text_extents(s).x_advance

def rrect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x+w-r, y+r, r, -math.pi/2, 0); ctx.arc(x+w-r, y+h-r, r, 0, math.pi/2)
    ctx.arc(x+r, y+h-r, r, math.pi/2, math.pi); ctx.arc(x+r, y+r, r, math.pi, 3*math.pi/2)
    ctx.close_path()

def check(ctx, cx, cy, s, col, p, a=1):
    if p <= 0: return
    ctx.new_path(); ctx.set_source_rgba(*col, a); ctx.arc(cx, cy, s, 0, 2*math.pi); ctx.fill()
    pts = [(cx - s*.45, cy + s*.02), (cx - s*.12, cy + s*.35), (cx + s*.48, cy - s*.32)]
    ctx.set_source_rgba(*DARK, a); ctx.set_line_width(s*.22); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.move_to(*pts[0])
    L1 = math.dist(pts[0], pts[1]); L2 = math.dist(pts[1], pts[2]); L = (L1 + L2) * p
    if L <= L1:
        f = L / L1; ctx.line_to(pts[0][0] + (pts[1][0]-pts[0][0])*f, pts[0][1] + (pts[1][1]-pts[0][1])*f)
    else:
        ctx.line_to(*pts[1]); f = (L - L1) / L2
        ctx.line_to(pts[1][0] + (pts[2][0]-pts[1][0])*f, pts[1][1] + (pts[2][1]-pts[1][1])*f)
    ctx.stroke()

# ---------- map data ----------
world = gpd.read_file(gpd.datasets.get_path('naturalearth_lowres'))
world = world[world.continent != 'Antarctica']
def rings(geom):
    polys = [geom] if isinstance(geom, Polygon) else list(geom.geoms)
    return [np.array(p.exterior.coords) for p in polys]
def merc(lon, lat):
    lat = np.clip(lat, -80, 80)
    return np.radians(lon), np.log(np.tan(np.pi/4 + np.radians(lat)/2))
WORLD = []
for g in world.geometry:
    for r in rings(g):
        if np.ptp(r[:, 0]) > 180: continue
        WORLD.append(np.c_[merc(r[:, 0], r[:, 1])])
# fit world to box
LAT_MIN, LAT_MAX = -58, 80
wy0, wy1 = merc(0, LAT_MIN)[1], merc(0, LAT_MAX)[1]
WK = 1000 / (2*np.pi); WCX, WCY = 540, 830
def wxy(mx, my): return WCX + mx*WK, WCY - (my - (wy0+wy1)/2)*WK

us = world[world.name == 'United States of America'].geometry.iloc[0]
US48, ALASKA = [], []
for r in rings(us):
    lon, lat = r[:, 0].mean(), r[:, 1].mean()
    if lon > 0 or lon < -172 or lat < 23: continue  # skip wrap pieces / Hawaii
    (ALASKA if lat > 50 else US48).append(r)
# Mercator US frame
def fit(ringlists, box):
    allp = np.vstack([p for rl in ringlists for p in rl])
    x0, y0 = allp.min(0); x1, y1 = allp.max(0)
    bx, by, bw, bh = box; k = min(bw/(x1-x0), bh/(y1-y0))
    ox = bx + (bw - (x1-x0)*k)/2; oy = by + (bh - (y1-y0)*k)/2
    return lambda p: np.c_[ox + (p[:, 0]-x0)*k, oy + (y1 - p[:, 1])*k], k, (x0, y0, x1, y1)
US48_M = [np.c_[merc(r[:, 0], r[:, 1])] for r in US48]
AK_M = [np.c_[merc(r[:, 0], r[:, 1])] for r in ALASKA]
USF, USK, USB = fit([US48_M, AK_M], (110, 400, 860, 560))
US48_S = [USF(r) for r in US48_M]; AK_S = [USF(r) for r in AK_M]
def us_pt(lon, lat):
    mx, my = merc(np.array([lon]), np.array([lat])); return USF(np.c_[mx, my])[0]
# morph lower 48: Mercator -> Albers (EPSG:5070)
tr = Transformer.from_crs(4326, 5070, always_xy=True)
US48_A = [np.c_[tr.transform(r[:, 0], r[:, 1])] for r in US48]
MBOX = (170, 1030, 740, 300)
MF, _, _ = fit([US48_M], MBOX); AF, _, _ = fit([US48_A], MBOX)
US48_MS = [MF(r) for r in US48_M]; US48_AS = [AF(r) for r in US48_A]

def draw_rings(ctx, rl):
    for r in rl:
        ctx.move_to(*r[0])
        for p in r[1:]: ctx.line_to(*p)
        ctx.close_path()

# wetland blob
def blob(cx, cy, R, t, sx=1.0, sy=1.0):
    pts = []
    for i in range(120):
        a = 2*math.pi*i/120
        rr = R*(1 + .16*math.sin(3*a + .6) + .09*math.sin(5*a + 1.7) + .03*math.sin(7*a + t*1.5))
        pts.append((cx + rr*math.cos(a)*sx, cy + rr*math.sin(a)*sy))
    return pts
def poly(ctx, pts):
    ctx.move_to(*pts[0])
    for p in pts[1:]: ctx.line_to(*p)
    ctx.close_path()

logo = cairo.ImageSurface.create_from_png('logo.png')

# ---------- background ----------
def background(ctx, t):
    g = cairo.RadialGradient(540, 860, 60, 540, 860, 1250)
    g.add_color_stop_rgb(0, *MID); g.add_color_stop_rgb(1, *DARK)
    ctx.set_source(g); ctx.paint()

def grid(ctx, C, cs):
    ctx.set_line_width(1.5)
    for lvl in range(-3, 4):
        g = 120 * 4.0**lvl; sp = g / cs
        a = .06 * clamp((sp - 30)/90) * clamp((1600 - sp)/900)
        if a <= .003: continue
        ctx.set_source_rgba(*SAGE, a)
        x = math.floor(C[0]/g)*g
        while x <= C[0] + W*cs:
            sx = (x - C[0])/cs; ctx.move_to(sx, 0); ctx.line_to(sx, H); x += g
        y = math.floor(C[1]/g)*g
        while y <= C[1] + H*cs:
            sy = (y - C[1])/cs; ctx.move_to(0, sy); ctx.line_to(W, sy); y += g
        ctx.stroke()

def credit(ctx, t):
    a = max(clamp((t - 6.6)/.4) * clamp((23.7 - t)/.3), clamp((t - 37.2)/.4) * clamp((40.95 - t)/.3))
    if a > 0: text(ctx, "Map data: Natural Earth", 540, 250, 22, SAGE, .55*a, bold=False)

def brand(ctx):
    ctx.save(); ctx.translate(540 - 130, 196)
    ctx.new_path(); ctx.arc(0, 0, 22, 0, 2*math.pi); ctx.clip()
    ctx.scale(44/420, 44/420); ctx.set_source_surface(logo, -240, -240); ctx.paint()
    ctx.restore()
    text(ctx, "ECO LABS  ·  GIS", 540 + 20, 207, 30, SAGE, .85)

# ---------- scenes ----------
def sceneA(ctx, t):  # 0 - 6.2 hook
    p = 1.0; grow = 1.0
    sc = 1 + .7*grow
    cx, cy = 540, 860; br = 1 + .025*math.sin(t*2.2)
    ctx.save(); ctx.translate(cx, cy); ctx.scale(math.sqrt(sc)*br, math.sqrt(sc)*br); ctx.translate(-cx, -cy)
    poly(ctx, blob(cx, cy, 150*p, t))
    ctx.set_source_rgba(*AMBER, .22 + .25*grow); ctx.fill_preserve()
    ctx.set_source_rgba(*AMBER, 1); ctx.set_line_width(5); ctx.stroke()
    ctx.restore()
    poly(ctx, blob(cx, cy, 150*p, t)); ctx.set_source_rgba(*SAGE, .9); ctx.set_line_width(4)
    ctx.set_dash([14, 10], -t*28); ctx.stroke(); ctx.set_dash([])
    text(ctx, "TRUE", cx, cy + 12, 40, SAGE, p*(1-grow*.0))
    a1 = 1.0
    text(ctx, "Your wetland area", 540, 470, 66, LIGHT, a1)
    text(ctx, "might be", 540, 545, 66, LIGHT, a1)
    s = 1.0
    if s > 0:
        s *= popk(t, wt('seventy'), wt('wrong'), amt=.07)
        ctx.save(); ctx.translate(540, 1215); ctx.scale(s, s)
        text(ctx, "70% WRONG", 0, 0, 150, AMBER, 1, black=True); ctx.restore()
    a2 = eout(P(t, 3.15, .4)) * (1 - P(t, 5.45, .2))
    text(ctx, "…and your GIS", 540, 1310, 56, SAGE, a2)
    text(ctx, "never warned you.", 540, 1375, 56, SAGE, a2)
    a3 = eout(P(t, 5.55, .3))
    text(ctx, "Here's why ↓", 540, 1345, 62, LIGHT, a3)

def tissot_grid():
    return [(lon, lat) for lat in (-40, -20, 0, 20, 40, 60, 72) for lon in (-150, -90, -30, 30, 90, 150)]
TG = tissot_grid()
def sceneB(ctx, t):  # 6.2 - 13.3 world Mercator + tissot
    a = eout(P(t, 6.25, .6))
    text(ctx, "Most web maps use", 540, 380, 58, LIGHT, a)
    scaled(ctx, 540, 440, popk(t, wt("mercator", 7)), lambda: text(ctx, "WEB MERCATOR", 540, 470, 92, SAGE, eout(P(t, 7.4, .4)), black=True))
    # map
    reveal = ease(P(t, 6.4, 1.4))
    ctx.save()
    ctx.rectangle(0, 0, W, 560 + reveal*800); ctx.clip()
    for r in WORLD:
        x, y = wxy(r[:, 0], r[:, 1]); pts = np.c_[x, y]
        ctx.move_to(*pts[0])
        for q in pts[1:]: ctx.line_to(*q)
        ctx.close_path()
    ctx.set_source_rgba(*SAGE, .28); ctx.fill_preserve(); ctx.set_source_rgba(*SAGE, .7); ctx.set_line_width(1.4); ctx.stroke()
    # equator
    ex, ey = wxy(0, 0)
    ctx.set_source_rgba(*LIGHT, .5); ctx.set_dash([10, 8], -t*25); ctx.set_line_width(2)
    ctx.move_to(40, ey); ctx.line_to(1040, ey); ctx.stroke(); ctx.set_dash([])
    ctx.restore()
    text(ctx, "equator", 1030, wxy(0, 0)[1] - 12, 26, LIGHT, .7*reveal, align='r')
    # tissot circles: equal true size -> Mercator size
    g = ease(P(t, 9.3, 3.0)); ca = eout(P(t, 8.95, .5))
    for lon, lat in TG:
        mx, my = merc(np.array([lon]), np.array([lat]))
        x, y = wxy(mx[0], my[0])
        r = 13 * (1 + (1/math.cos(math.radians(lat)) - 1)*g) * (1 + .05*math.sin(t*2.4 + lon*.04 + lat*.06)) * popk(t, wt('stretches', 8), amt=.12)
        ctx.new_path(); ctx.arc(x, y, r, 0, 2*math.pi)
        ctx.set_source_rgba(*AMBER, .32*ca); ctx.fill_preserve(); ctx.set_source_rgba(*AMBER, ca); ctx.set_line_width(2.5); ctx.stroke()
    lab = eout(P(t, 9.4, .5))
    rx, ry = 70, 1250
    text(ctx, "Same real size everywhere.", 540, 1250, 46, LIGHT, lab)
    text(ctx, "Bigger on the map near the poles.", 540, 1310, 46, AMBER, eout(P(t, 10.8, .5)))
    fa = eout(P(t, 11.3, .4))
    if fa > 0:
        fy = 1170 + (1 - fa)*20 + 3*math.sin(t*1.4)
        w_ = twidth(ctx, "Mercator area scale = 1 / cos²φ", 34) + 56
        rrect(ctx, 540 - w_/2, fy - 34, w_, 56, 28); ctx.set_source_rgba(*DARK, .7*fa); ctx.fill()
        rrect(ctx, 540 - w_/2, fy - 34, w_, 56, 28); ctx.set_source_rgba(*AMBER, .8*fa); ctx.set_line_width(2); ctx.stroke()
        text(ctx, "Mercator area scale = 1 / cos²φ", 540, fy + 5, 34, LIGHT, fa)

def square_pair(ctx, t, factor, a, label, pk=1.0):
    base = 118; bx, by = 540, 1285 + 4*math.sin(t*1.3)
    s2 = base*math.sqrt(factor)
    lx = bx - 40 - base; rx = bx + 40
    ctx.set_source_rgba(*SAGE, .35*a); ctx.rectangle(lx, by - base, base, base); ctx.fill()
    ctx.set_source_rgba(*SAGE, a); ctx.set_line_width(3); ctx.rectangle(lx, by - base, base, base); ctx.stroke()
    s2 *= pk
    ctx.set_source_rgba(*AMBER, .35*a); ctx.rectangle(rx, by - s2, s2, s2); ctx.fill()
    ctx.set_source_rgba(*AMBER, a); ctx.rectangle(rx, by - s2, s2, s2); ctx.stroke()
    text(ctx, "REAL", lx + base/2, by + 40, 28, SAGE, a)
    text(ctx, "ON THE MAP", rx + s2/2, by + 40, 28, AMBER, a)
    scaled(ctx, lx - 90, by - base/2, pk, lambda: text(ctx, label, lx - 30, by - base/2 + 22, 64, AMBER, a, align='r', black=True))
    sub = "1/cos²(40°) ≈ 1.7" if label.startswith("+") else "1/cos²(61°) ≈ 4.3"
    text(ctx, sub, lx - 30, by - base/2 + 66, 28, SAGE, .9*a, align='r', bold=False)

def sceneC(ctx, t):  # 13.3 - 24.0 US
    a = eout(P(t, 13.35, .5))
    hi = ease(P(t, 20.85, .5))
    ctx.save(); draw_rings(ctx, US48_S); ctx.set_source_rgba(*SAGE, .3*a); ctx.fill_preserve()
    ctx.set_source_rgba(*SAGE, .8*a); ctx.set_line_width(1.6); ctx.stroke()
    draw_rings(ctx, AK_S); ctx.set_source_rgba(*(np.array(SAGE)*(1-hi) + np.array(AMBER)*hi), (.3 + .35*hi)*a); ctx.fill_preserve()
    ctx.set_source_rgba(*(np.array(SAGE)*(1-hi) + np.array(AMBER)*hi), .85*a); ctx.stroke(); ctx.restore()
    # 40N line
    ld = ease(P(t, 13.6, .8)); la = (1 - .6*hi) * (1 if ld > 0 else 0)
    x0, y40 = us_pt(-126, 40); x1, _ = us_pt(-68, 40)
    if ld > 0:
        ctx.set_source_rgba(*AMBER, la); ctx.set_line_width(3); ctx.set_dash([12, 8], -t*30)
        ctx.move_to(x0, y40); ctx.line_to(x0 + (x1-x0)*ld, y40); ctx.stroke(); ctx.set_dash([])
    la = la * ld
    text(ctx, "40°N", x0 - 8, y40 + 10, 32, AMBER, la, align='r')
    for name, lon, lat, tt in (("Colorado", -105.5, 39.0, 14.7), ("Pennsylvania", -77.6, 40.9, 15.5)):
        pa = back(P(t, tt, .4)) * (1 - .8*hi)
        if pa <= 0: continue
        x, y = us_pt(lon, lat)
        ctx.new_path(); ctx.set_source_rgba(*LIGHT, min(1, pa)); ctx.arc(x, y, 9*pa, 0, 2*math.pi); ctx.fill()
        for ph in (0, .5):
            q = ((t - tt)/1.4 + ph) % 1.0
            if t > tt:
                ctx.new_path(); ctx.arc(x, y, 9 + 34*q, 0, 2*math.pi); ctx.set_line_width(2.5)
                ctx.set_source_rgba(*LIGHT, .6*(1 - q)*min(1, pa)); ctx.stroke()
        text(ctx, name, x, y - 22, 30, LIGHT, min(1, pa))
    # Alaska label
    if hi > 0:
        ax, ay = us_pt(-152, 68)
        scaled(ctx, ax, ay - 45, popk(t, wt("alaska", 20), wt("four", 21)), lambda: text(ctx, "ALASKA", ax, ay - 30, 40, AMBER, hi, black=True))
    # header
    hA = eout(P(t, 13.4, .4)) * (1 - P(t, 20.7, .2))
    text(ctx, "At 40° north…", 540, 360, 64, LIGHT, hA)
    hB = eout(P(t, 20.85, .3))
    text(ctx, "In Alaska?", 540, 360, 64, LIGHT, hB)
    # squares
    f1 = 1 + .7*ease(P(t, 17.1, 1.4))
    f2 = f1 + (4.25 - 1.7)*ease(P(t, 21.85, 1.3))
    lab = "+70%" if t < 21.9 else "4×+"
    square_pair(ctx, t, f2, eout(P(t, 16.9, .4)), lab, popk(t, wt('seventy', 17), wt('four', 21)))

def sceneD(ctx, t):  # 24.0 - 31.85 report
    a = eout(P(t, 24.05, .45))
    text(ctx, "Planar area in Web Mercator", 540, 360, 52, LIGHT, a)
    cx, cy = 300, 600
    poly(ctx, blob(cx, cy, 120*a*(1 + .03*math.sin(t*2.1)), t, 1.1, .85)); ctx.set_source_rgba(*SAGE, .3); ctx.fill_preserve()
    ctx.set_source_rgba(*SAGE, 1); ctx.set_line_width(4); ctx.stroke()
    text(ctx, "wetland", cx, cy + 12, 34, LIGHT, a)
    # numbers
    na = eout(P(t, 25.0, .4))
    text(ctx, "TRUE AREA", 760, 520, 30, SAGE, na)
    text(ctx, "1,000 ha", 760, 580, 60, SAGE, na, black=True)
    ca = eout(P(t, 26.4, .4)); n = 1000 + 700*ease(P(t, 26.6, 1.6))
    text(ctx, "CALCULATED (40°N)", 760, 680, 30, AMBER, ca)
    scaled(ctx, 760, 722, popk(t, wt("planar", 24), wt("inflated", 28)), lambda: text(ctx, f"{int(round(n/10)*10):,} ha", 760, 742, 60, AMBER, ca, black=True))
    # report card
    ra = eout(P(t, 28.9, .45)); yoff = (1 - ra)*80 + 5*math.sin(t*1.1)
    if ra > 0:
        x, y, w, h = 190, 850 + yoff, 700, 450
        rrect(ctx, x, y, w, h, 26); ctx.set_source_rgba(*LIGHT, .96*ra); ctx.fill()
        text(ctx, "ENVIRONMENTAL REPORT", x + 50, y + 75, 34, GREEN, ra, align='l', black=True)
        ctx.set_source_rgba(*GREEN, .25*ra)
        for i, ww in enumerate((560, 480, 520)):
            rrect(ctx, x + 50, y + 115 + i*36, ww, 14, 7); ctx.fill()
        text(ctx, "Wetland area:", x + 50, y + 300, 40, GREEN, ra, align='l')
        fl = ease(P(t, 29.5, .8))
        if fl > 0:
            sx, sy = 760 + (x + 470 - 760)*fl, 742 + (y + 300 - 742)*fl
            text(ctx, "1,700 ha", sx, sy, 60 - 10*fl, (0.82, 0.45, 0.05), 1, black=True)
        st = eout(P(t, 30.4, .35))
        if st > 0:
            ctx.save(); ctx.translate(x + 520, y + 395); ctx.rotate(-.12); s = 1.6 - .6*st; ctx.scale(s, s)
            rrect(ctx, -130, -38, 260, 66, 10); ctx.set_source_rgba(*RED, st); ctx.set_line_width(5); ctx.stroke()
            text(ctx, "+70% ERROR", 0, 12, 34, RED, st, black=True); ctx.restore()

def card(ctx, y, h, a, num, title, sub, sub2=None, t=0.0, pk=1.0):
    if a <= 0: return
    yo = (1 - a)*60 + 4*math.sin(t*1.2 + y*.01)
    ctx.save(); ctx.translate(540, y + h/2); ctx.scale(pk, pk); ctx.translate(-540, -(y + h/2))
    rrect(ctx, 90, y + yo, 900, h, 28); ctx.set_source_rgba(*LIGHT, .95*a); ctx.fill()
    ctx.new_path(); ctx.set_source_rgba(*GREEN, a); ctx.arc(170, y + yo + h/2, 44, 0, 2*math.pi); ctx.fill()
    text(ctx, num, 170, y + yo + h/2 + 17, 48, LIGHT, a, black=True)
    text(ctx, title, 245, y + yo + h/2 - (18 if sub2 else 8), 46, GREEN, a, align='l', black=True)
    text(ctx, sub, 245, y + yo + h/2 + (30 if sub2 else 40), 32, GREEN, .8*a, align='l', bold=False)
    if sub2: text(ctx, sub2, 245, y + yo + h/2 + 72, 32, GREEN, .8*a, align='l', bold=False)
    ctx.restore()

def sceneE(ctx, t):  # 31.85 - 41.2 fix
    s = back(P(t, 31.9, .45))
    if s > 0:
        ctx.save(); ctx.translate(540, 400); ctx.scale(s, s)
        text(ctx, "THE FIX", 0, 0, 110, SAGE, 1, black=True); ctx.restore()
    card(ctx, 480, 190, eout(P(t, 33.35, .45)), "1", "Calculate GEODESIC area", "not planar area", t=t, pk=popk(t, wt("geodesic", 33), amt=.05))
    check(ctx, 930, 575 + (1 - eout(P(t, 33.35, .45)))*60 + 4*math.sin(t*1.2 + 4.8), 30, (0.36, 0.62, 0.3), ease(P(t, 35.0, .5)), eout(P(t, 35.0, .2)))
    card(ctx, 700, 230, eout(P(t, 36.75, .45)), "2", "Project to EQUAL-AREA", "e.g. USA Contiguous Albers", "EPSG:5070", t=t, pk=popk(t, wt("equal", 36), wt("albers", 36), amt=.05))
    m = ease(P(t, 37.6, 2.6)); ma = eout(P(t, 37.0, .5))
    if ma > 0:
        rl = [ms*(1-m) + as_*m for ms, as_ in zip(US48_MS, US48_AS)]
        bk = 1 + .02*math.sin(t*1.8); mcx, mcy = 540, 1180
        rl = [np.c_[mcx + (r[:, 0]-mcx)*bk, mcy + (r[:, 1]-mcy)*bk] for r in rl]
        draw_rings(ctx, rl)
        col = np.array(AMBER)*(1-m) + np.array(SAGE)*m
        ctx.set_source_rgba(*col, .35*ma); ctx.fill_preserve(); ctx.set_source_rgba(*col, ma); ctx.set_line_width(2); ctx.stroke()

def sceneF(ctx, t):  # 41.2 - 48.2 outro
    out = 1 - eout(P(t, 43.95, .35))
    for i, (txt, tt) in enumerate((("Right shape on the map", 41.37), ("Right number in the report", 42.6))):
        a = eout(P(t, tt, .4)) * out; y = 700 + i*190
        scaled(ctx, 160, y, popk(t, tt + .05, amt=.05), lambda: text(ctx, txt, 160, y + 20, 54, LIGHT, a, align='l', black=True))
        check(ctx, 110, y, 30, SAGE, ease(P(t, tt + .2, .4)), a)
    e = eout(P(t, 44.2, .6))
    if e > 0:
        s = (.85 + .15*back(P(t, 44.2, .6))) * (1 + .02*math.sin(t*2)) * popk(t, wt('eco', 44), amt=.05)
        ctx.save(); ctx.translate(540, 720); ctx.scale(s, s)
        ctx.new_path(); ctx.arc(0, 0, 210, 0, 2*math.pi); ctx.clip()
        ctx.set_source_surface(logo, -240, -240); ctx.paint_with_alpha(e)
        ctx.restore()
        text(ctx, "Follow Eco Labs", 540, 1050, 78, LIGHT, e, black=True)
        text(ctx, "GIS tips that actually matter", 540, 1125, 44, SAGE, eout(P(t, 44.6, .5)))
        text(ctx, "in the field", 540, 1180, 44, SAGE, eout(P(t, 44.6, .5)))

SCENES = [(0.0, 6.2, sceneA), (6.2, 13.3, sceneB), (13.3, 24.0, sceneC), (24.0, 31.85, sceneD), (31.85, 41.2, sceneE), (41.2, DUR, sceneF)]

def captions(ctx, t):
    if t >= 44.1: return
    for ch in CHUNKS:
        if ch[0][1] - .05 <= t < ch[-1][2] + .12:
            size = 50; sp = twidth(ctx, " ", size)
            ws = [twidth(ctx, w, size) for w, _, _ in ch]
            tot = sum(ws) + sp*(len(ws)-1)
            x = 540 - tot/2; y = 1475
            rrect(ctx, x - 26, y - 52, tot + 52, 72, 18); ctx.set_source_rgba(0.04, 0.09, 0.04, .72); ctx.fill()
            for (w, a, b), wd in zip(ch, ws):
                on = a <= t
                text(ctx, w, x, y, size, AMBER if (a <= t < b + .05) else LIGHT, 1 if on else .55, align='l')
                x += wd + sp
            return

# ---------- particles ----------
_pr = np.random.default_rng(3)
PART = [(_pr.uniform(0, W), _pr.uniform(0, H), _pr.uniform(.3, 1.0), _pr.uniform(0, 6.28)) for _ in range(46)]
def particles(ctx, t, off):
    for x0, y0, d, ph in PART:
        x = (x0 + off[0]*d*.6 + 14*math.sin(t*.4*d + ph)) % (W + 40) - 20
        y = (y0 - t*14*d + off[1]*d*.6) % (H + 40) - 20
        ctx.new_path(); ctx.arc(x, y, 1.2 + 3*d, 0, 2*math.pi)
        ctx.set_source_rgba(*SAGE, .06 + .16*d); ctx.fill()

# ---------- camera ----------
sC = WK / USK
_m = np.array([[USB[0], USB[1]]])
_b = np.array(wxy(_m[0, 0], _m[0, 1])); _c = USF(_m)[0]
TC = _b - sC*_c
PL = [None]*6
PL[1] = (np.array([0.0, 0.0]), 1.0)
PL[0] = (np.array([-300.0, -2050.0]), 1.0)
PL[2] = (TC, sC)
PL[3] = (TC + sC*np.array([1250.0, 0]), sC)
PL[4] = (PL[3][0] + sC*np.array([0, 2050.0]), sC)
PL[5] = (PL[4][0] + sC*np.array([-1250.0, 0]), sC)
TR = [(6.05, .6, 0, 1), (12.95, .8, 1, 2), (23.65, .7, 2, 3), (31.45, .7, 3, 4), (40.95, .6, 4, 5)]
FNS = [sceneA, sceneB, sceneC, sceneD, sceneE, sceneF]

def camera(t):
    cur = sum(1 for t0, d, a, b in TR if t >= t0 + d)
    for t0, d, a, b in TR:
        if t0 <= t < t0 + d:
            u = ease((t - t0)/d)
            (Ta, sa), (Tb, sb) = PL[a], PL[b]
            ca = Ta + sa*np.array([540, 960]); cb = Tb + sb*np.array([540, 960])
            if a == 1:  # zoom: keep focal point steady -> interpolate in log scale and solve centre
                ls = math.log(sa)*(1-u) + math.log(sb)*u; s_ = math.exp(ls)
                w = (sa - s_)/(sa - sb) if sa != sb else u
                c = ca*(1-w) + cb*w
            else:
                s_ = sa*(1-u) + sb*u; c = ca*(1-u) + cb*u
            return c - s_*np.array([540, 960]), s_, (a, b, t0, u)
    T, s_ = PL[cur]
    return T.copy(), s_, None

def _ctr(t):
    C, cs, _ = camera(t); return (C + cs*np.array([540, 960])), cs
_TS = np.arange(0, DUR + .2, 1/240)
_OFF = np.zeros((len(_TS), 2))
_prev = _ctr(0)[0]
for _i, _t in enumerate(_TS[1:], 1):
    _c, _s = _ctr(_t); _OFF[_i] = _OFF[_i-1] - (_c - _prev)/_s; _prev = _c
def poff(t): return np.array([np.interp(t, _TS, _OFF[:, 0]), np.interp(t, _TS, _OFF[:, 1])])

def breath(t):
    """ 0 right after a camera move, ramps to 1 before the next; eased back during moves """
    ends = [0.0] + [t0 + d for t0, d, a, b in TR]; starts = [t0 for t0, d, a, b in TR] + [DUR]
    for (t0, d, a, b) in TR:
        if t0 <= t < t0 + d: return 1 - ease((t - t0)/d)
    for e, s_ in zip(ends, starts):
        if e <= t < s_ + 1e-9: return ease((t - e)/(s_ - e))
    return 1.0

def frame(t):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    background(ctx, t)
    C, cs, tr = camera(t)
    particles(ctx, t, poff(t))
    bz = 1 + .03*breath(t)
    ctx.save(); ctx.translate(540 + 5*math.sin(t*.5), 900 + 4*math.sin(t*.37 + 1)); ctx.scale(bz, bz); ctx.translate(-540, -900)
    grid(ctx, C, cs)
    if tr:
        a, b, t0, u = tr
        draw = [(a, min(t, t0), 1 - ease(P(t, t0 + .25, .45)) if a == 1 else 1.0), (b, t, 1.0)]
    else:
        cur = sum(1 for t0, d, a, b in TR if t >= t0 + d); draw = [(cur, t, 1.0)]
    for i, te, al in draw:
        if al <= 0: continue
        T, s_ = PL[i]; k = s_/cs
        ox, oy = (T - C)/cs
        if ox > W or oy > H or ox + W*k < 0 or oy + H*k < 0: continue
        ctx.save(); ctx.translate(ox, oy); ctx.scale(k, k)
        ctx.push_group(); FNS[i](ctx, te); ctx.pop_group_to_source(); ctx.paint_with_alpha(al)
        ctx.restore()
    ctx.restore()
    brand(ctx)
    credit(ctx, t)
    captions(ctx, t)
    return surf

def frame_arr(t):
    def one(tt):
        s = frame(tt); s.flush(); return np.frombuffer(bytes(s.get_data()), np.uint8).astype(np.float32)
    if camera(t)[2] is None and camera(t + .5/FPS)[2] is None:
        return one(t).astype(np.uint8)
    acc = sum(one(t + (k/10 - .5)*.5/FPS) for k in range(10)) / 10
    return np.clip(acc + .5, 0, 255).astype(np.uint8)

if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'stills':
        for tt in map(float, sys.argv[2:]):
            arr = frame_arr(tt).reshape(H, W, 4)
            s = cairo.ImageSurface.create_for_data(bytearray(arr.tobytes()), cairo.FORMAT_ARGB32, W, H)
            s.write_to_png(f'still_{tt:05.2f}.png')
    else:
        i, n = int(sys.argv[2]), int(sys.argv[3])
        tot = round(DUR*FPS); n0, n1 = tot*i//n, tot*(i+1)//n
        tmp = f'chunk{i}.tmp.mp4'
        p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                              '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', tmp], stdin=subprocess.PIPE)
        for f in range(n0, n1):
            p.stdin.write(frame_arr(f/FPS).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, f'chunk{i}.mp4')
