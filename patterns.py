"""The AI's repeat tile -> 2D inlay artwork for every part and face, in the print pose.

Layout rules (AGENTS.md, "Design rules"):
- One sheet of 'fabric' per face, laid out level in the hanging (open) pose across all five parts.
  Every printable surface gets pattern: hook, turning rings, pin heads, hinge plates.
- The back looks the same as the front: the bottom face carries the mirror image of the art.
  The hook curls one way, so where only one face exists, that face is filled on its own.
- Continuous patterns run to the edges. Motifs are always whole, never clipped by an edge or seam.
- clean() removes slivers left by clipping.
"""
import itertools, math
import numpy as np
from shapely.geometry import box, Point
from shapely.ops import unary_union
from shapely.affinity import translate, scale
from shapely.prepared import prep
import core

PARTS = core.PARTS
CLEAN_W = 0.5          # after clipping, anything narrower than 2 * CLEAN_W is removed
CLEAN_AMIN = 4.0       # and any piece smaller than this, mm^2 (no lone dots on pin heads)
MOTIF_MAX = 26.0       # largest motif that can fit across an arm (36 mm wide, minus edges), mm
MOTIF_GAP = 1.2        # space kept between motifs, mm


class Faces:
    """The hanger's printable faces, computed once at start-up."""
    def __init__(self, B):
        self.top, self.bot = core.canvases_tight(B)                        # print pose, per part
        self.top_o = {p: core.to_open(p, self.top[p]) for p in PARTS}      # open pose, seen from the front
        self.bot_o = {p: core.to_open(p, self.bot[p]) for p in PARTS}      # open pose, viewed from above
        self.front = unary_union(list(self.top_o.values()))
        self.back = core.mirror(unary_union(list(self.bot_o.values())))    # bottom face as seen from behind
        self.both = self.front.intersection(self.back)                     # where the hanger has both faces
        self.region = self.front.union(self.back)


def layout(tile, w, h, kind, F, single=False):
    """tile: {colour: geometry} at [0, w] x [0, h] mm. kind: 'continuous' or 'motif'.
    single: the whole tile is one motif (a traced drawing), even where its pieces do not touch.
    -> layers[part]['top'|'bot'][colour] in the print pose (what core.build takes), and notes"""
    if kind == 'continuous':
        return clip_continuous(sheet(tile, w, h, F.region.bounds), F), {}
    grp = (lambda t: [(list(t.items()), unary_union(list(t.values())).bounds)]) if single else motif_groups
    groups = grp(tile)
    big = max(max(g[1][2] - g[1][0], g[1][3] - g[1][1]) for g in groups)
    k = min(1.0, MOTIF_MAX/big)                                 # shrink motifs that cannot fit on an arm
    if k < 1.0:
        tile = {c: scale(g, k, k, origin=(0, 0)) for c, g in tile.items()}; w, h = w*k, h*k; groups = grp(tile)
    gap = fabric_gap(groups, w, h)
    cands = itertools.chain(motif_candidates(groups, w, h, F.region.bounds), fill_candidates(groups, w, h, F.region.bounds))
    lay, placed = place_motifs(cands, F, gap)
    return lay, {'motif_scale': round(k, 2), 'motifs_placed': placed, 'motif_gap_mm': round(gap, 1)}


# ---------- continuous prints: one sheet per face, clipped to every part ----------

def sheet(tile, w, h, bounds):
    """repeat the tile over bounds; a tile is centred on the hanger's centre line"""
    x0, y0, x1, y1 = bounds
    cell = box(0, 0, w, h)
    i0, i1 = int(math.floor((x0 + w/2)/w)) - 1, int(math.ceil((x1 + w/2)/w)) + 1
    j0, j1 = int(math.floor((y0 + h/2)/h)) - 1, int(math.ceil((y1 + h/2)/h)) + 1
    out = {}
    for c, g in tile.items():
        g = g.intersection(cell)
        if g.is_empty: continue
        row = unary_union([translate(g, i*w - w/2, 0) for i in range(i0, i1 + 1)])
        u = unary_union([translate(row, 0, j*h - h/2) for j in range(j0, j1 + 1)])
        out[c] = u.buffer(0.005, join_style=2).buffer(-0.005, join_style=2)       # close hairline seams between copies
    return out


def clip_continuous(art, F):
    """art: {colour: geometry}, open pose, as seen from the front"""
    lay = {p: {'top': {}, 'bot': {}} for p in PARTS}
    for c, g in art.items():
        gb = core.mirror(g)                                    # bottom face, so the back reads the same
        for p in PARTS:
            t = core.to_print(p, g.intersection(F.top_o[p].buffer(2))).intersection(F.top[p])
            b = core.to_print(p, gb.intersection(F.bot_o[p].buffer(2))).intersection(F.bot[p])
            for side, geo in (('top', t), ('bot', b)):
                geo = core.clean(geo, CLEAN_W, CLEAN_AMIN)
                if not geo.is_empty: lay[p][side][c] = geo
    return lay


# ---------- motif prints: whole motifs only, the same on front and back ----------

def motif_groups(tile, join=1.5):
    """split the tile into motifs: pieces closer than `join` mm belong to one motif.
    -> [(pieces [(colour, geometry)], bounds)]"""
    allg = unary_union(list(tile.values())).buffer(join/2)
    comps = list(allg.geoms) if hasattr(allg, 'geoms') else [allg]
    out = []
    for comp in comps:
        pieces = [(c, g.intersection(comp)) for c, g in tile.items() if g.intersects(comp)]
        pieces = [(c, g) for c, g in pieces if not g.is_empty and g.area > 0.05]
        if pieces: out.append((pieces, unary_union([g for c, g in pieces]).bounds))
    return out


def motif_candidates(groups, w, h, bounds):
    """the tile's motifs repeated on the tile's lattice over bounds, from the centre outwards"""
    x0, y0, x1, y1 = bounds
    cands = []
    for j in range(int(math.floor(y0/h)) - 1, int(math.ceil(y1/h)) + 2):
        for i in range(int(math.floor(x0/w)) - 1, int(math.ceil(x1/w)) + 2):
            dx, dy = i*w - w/2, j*h - h/2
            for pieces, (bx0, by0, bx1, by1) in groups:
                cx, cy = (bx0 + bx1)/2 + dx, (by0 + by1)/2 + dy
                cands.append((math.hypot(cx, cy), dx, dy, pieces))
    cands.sort(key=lambda t: t[0])
    for _, dx, dy, pieces in cands:
        yield [(c, translate(g, dx, dy)) for c, g in pieces]


def fabric_gap(groups, w, h):
    """80% of the clear space between neighbouring motifs on the shirt, so the hanger keeps the shirt's density"""
    shapes = [unary_union([g for c, g in pieces]) for pieces, b in groups]
    d = []
    for i, a in enumerate(shapes):
        for j, b in enumerate(shapes):
            for dx, dy in ((0, 0), (w, 0), (0, h), (w, h), (w, -h)):
                if i == j and dx == dy == 0: continue
                d.append(a.distance(translate(b, dx, dy)))
    return max(MOTIF_GAP, 0.8*min(d)) if d else MOTIF_GAP


def fill_candidates(groups, w, h, bounds):
    """after the shirt's own lattice: the same motifs on a fine grid, to fill the places the lattice could not use
    (most lattice positions straddle the edge of a slanted arm)"""
    s = max(2.0, min(w, h)/6)
    x0, y0, x1, y1 = bounds
    pos = sorted(((x, y) for x in np.arange(x0, x1, s) for y in np.arange(y0, y1, s)), key=lambda q: math.hypot(*q))
    for x, y in pos:
        for pieces, (bx0, by0, bx1, by1) in groups:
            dx, dy = x - (bx0 + bx1)/2, y - (by0 + by1)/2
            yield [(c, translate(g, dx, dy)) for c, g in pieces]


def _part_containing(g, faces, preps, mirror=False):
    if mirror: g = core.mirror(g)
    x0, y0, x1, y1 = g.bounds
    for p in PARTS:
        bx0, by0, bx1, by1 = faces[p].bounds
        if x0 >= bx0 and y0 >= by0 and x1 <= bx1 and y1 <= by1 and preps[p].contains(g): return p
    return None


def place_motifs(cands, F, gap=MOTIF_GAP):
    """cands: iterable of motifs, each [(colour, geometry)], open pose, seen from the front, best first.
    Each motif is tried together with its copy at the mirrored position (x -> -x, same way up), so both arms match.
    Where the hanger has both faces, a motif goes on both or on neither, so the back matches the front.
    Where it has only one (the hook curls one way), the motif goes on that face alone.
    A motif that straddles a seam or an edge is dropped."""
    tp = {p: prep(F.top_o[p]) for p in PARTS}; bp = {p: prep(F.bot_o[p]) for p in PARTS}
    both, region = prep(F.both), prep(F.region)
    acc = {(p, s): {} for p in PARTS for s in ('top', 'bot')}
    pts, rads, geoms = [], [], []

    def fits(g, others):
        cx, cy = g.centroid.x, g.centroid.y
        if not region.contains(Point(cx, cy)): return None
        x0, y0, x1, y1 = g.bounds; r = max(x1 - x0, y1 - y0)/2
        if pts:
            P = np.asarray(pts); d = np.hypot(P[:, 0] - cx, P[:, 1] - cy)
            near = np.where(d < np.asarray(rads) + r + gap)[0]
            if any(geoms[i].distance(g) < gap or geoms[i].intersects(g) for i in near): return None
        if any(o.distance(g) < gap for o in others): return None
        if both.contains(g):
            pt = _part_containing(g, F.top_o, tp); pb = _part_containing(g, F.bot_o, bp, mirror=True)
            if not (pt and pb): return None
        elif not both.intersects(g):
            pt = _part_containing(g, F.top_o, tp); pb = _part_containing(g, F.bot_o, bp, mirror=True)
            if not (pt or pb): return None
        else:
            return None                                         # half on a one-face area: would differ front to back
        return pt, pb, (cx, cy), r

    for pieces in cands:
        g = unary_union([q for c, q in pieces])
        dx = -2*g.centroid.x
        group = [(pieces, g)] if abs(dx) < 1.0 else [(pieces, g), ([(c, translate(q, dx, 0)) for c, q in pieces], translate(g, dx, 0))]
        got = []
        for ps, gg in group:
            f = fits(gg, [x[1] for x in got])
            if f is None: break
            got.append((ps, gg, f))
        if len(got) < len(group): continue
        for ps, gg, (pt, pb, ctr, r) in got:
            for c, q in ps:
                if pt: acc[(pt, 'top')].setdefault(c, []).append(q)
                if pb: acc[(pb, 'bot')].setdefault(c, []).append(core.mirror(q))
            pts.append(ctr); rads.append(r); geoms.append(gg)
    lay = {p: {'top': {}, 'bot': {}} for p in PARTS}
    for (p, s), cols in acc.items():
        for c, gs in cols.items(): lay[p][s][c] = core.to_print(p, unary_union(gs))
    return lay, len(geoms)
