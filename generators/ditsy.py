"""Ditsy floral on grey: orange and cream five-petal flowers with green leaf sprigs, packed densely.
One random 'fabric' sheet per face (laid out as it hangs), every visible surface used, motifs always whole."""
import sys, pickle, math, numpy as np; import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shapely.geometry import Point, LineString
from shapely.ops import unary_union
from shapely.affinity import rotate, translate, scale
import core
B = core.raw_bases(); TOP, BOT = core.canvases_tight(B)
rng = np.random.default_rng(11)
def flower(R):
    petals = [Point(0.56*R*math.cos(math.radians(90 + 72*k)), 0.56*R*math.sin(math.radians(90 + 72*k))).buffer(0.46*R, 24) for k in range(5)]
    return unary_union(petals + [Point(0, 0).buffer(0.45*R, 24)])
def sprig():
    stem = LineString([(0, -2.6), (0, 2.2)]).buffer(0.55, cap_style=1)
    leaf = scale(Point(0, 0).buffer(1.0, 24), 0.72, 1.45)
    l1 = rotate(translate(leaf, 0, 1.2), 50, origin=(0, 0)); l2 = rotate(translate(leaf, 0, 1.2), -50, origin=(0, 0))
    return unary_union([stem, translate(l1, 0, -0.9), translate(l2, 0, -0.9), translate(leaf, 0, 2.4)])
KINDS = [('orange', lambda: flower(2.5), 0.40), ('cream', lambda: flower(2.1), 0.25), ('green', sprig, 0.35)]
GAP = 1.2
KINDS = [('orange', lambda: flower(2.5), 0.34), ('cream', lambda: flower(2.1), 0.22), ('green', sprig, 0.28),
         ('orange', lambda: flower(1.9), 0.10), ('cream', lambda: flower(1.7), 0.06)]          # small ones fill the gaps
def scatter(area, tries=60000, existing=()):
    """dense random packing of whole motifs inside 'area' (open pose)"""
    minx, miny, maxx, maxy = area.bounds
    pts = [tuple(np.array(g.centroid.coords[0])) for c, g in existing]; shapes = list(existing); n0 = len(shapes)
    for t in range(tries):
        x, y = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
        if not area.contains(Point(x, y)): continue
        late = t > tries*0.6                                  # second half: only the small fillers, to plug holes
        r = rng.random(); acc = 0
        pool = KINDS[3:] if late else KINDS[:3]; tot = sum(k[2] for k in pool)
        for col, fn, pr in pool:
            acc += pr/tot
            if r <= acc: break
        g = translate(rotate(fn(), rng.uniform(0, 360), origin=(0, 0)), x, y)
        if not area.contains(g): continue
        if pts:
            P = np.array(pts); d = np.hypot(P[:, 0] - x, P[:, 1] - y)
            if any(shapes[i][1].distance(g) < GAP for i in np.where(d < 7.6 + GAP)[0]): continue
        pts.append((x, y)); shapes.append((col, g))
    return shapes[n0:]
# one sheet for the whole face (whatever part a surface belongs to); the back is its mirror image
TOPo = {p: core.to_open(p, TOP[p]) for p in core.PARTS}; BOTo = {p: core.to_open(p, BOT[p]) for p in core.PARTS}
area = unary_union(list(TOPo.values())).intersection(core.mirror(unary_union(list(BOTo.values()))))
sh = scatter(area, 160000)
lay = {p: {'top': {}, 'bot': {}} for p in core.PARTS}
lost = 0
for col, g in sh:
    pt = [p for p in core.PARTS if TOPo[p].contains(g)]
    gb = core.mirror(g); pb = [p for p in core.PARTS if BOTo[p].contains(gb)]
    if not pt or not pb: lost += 1; continue                 # straddles a seam on one face -> leave it out on both
    lay[pt[0]]['top'].setdefault(col, []).append(core.to_print(pt[0], g))
    lay[pb[0]]['bot'].setdefault(col, []).append(core.to_print(pb[0], gb))
for p in core.PARTS:
    for side in ('top', 'bot'): lay[p][side] = {c: unary_union(v) for c, v in lay[p][side].items()}
# parts of the hanger that have no mirror twin when flipped (the hook curls one way): fill each face on its own
Utop = unary_union(list(TOPo.values())); Ubot_v = core.mirror(unary_union(list(BOTo.values())))   # bottom as seen from below
extra_t = scatter(Utop.difference(area), 60000, existing=[(c, g) for c, g in sh])
extra_b = scatter(Ubot_v.difference(area), 60000, existing=[(c, g) for c, g in sh])
for col, g in extra_t:
    pt = [p for p in core.PARTS if TOPo[p].contains(g)]
    if pt: lay[pt[0]]['top'][col] = unary_union([lay[pt[0]]['top'].get(col, Point()), core.to_print(pt[0], g)])
for col, g in extra_b:
    gb = core.mirror(g); pb = [p for p in core.PARTS if BOTo[p].contains(gb)]
    if pb: lay[pb[0]]['bot'][col] = unary_union([lay[pb[0]]['bot'].get(col, Point()), core.to_print(pb[0], gb)])
print('motifs', len(sh), '+ hook-only top %d / bottom %d' % (len(extra_t), len(extra_b)), 'dropped', lost)
pickle.dump(lay, open('ditsy_lay.pkl', 'wb'))
