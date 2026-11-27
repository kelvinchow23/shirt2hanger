"""spec -> 2D artwork per part and face (print pose), using the hanger's real printable faces."""
import math, numpy as np
from shapely.geometry import box, Point
from shapely.ops import unary_union
import core
PITCH = {'plaid': 30.0, 'check': 20.0, 'windowpane': 17.5, 'stripes': 14.0}
MIN_W = 1.2
def band_list(spec):
    t = spec['type']; pitch = PITCH.get(t, 20.0)
    bands = spec.get('bands') or []
    if not bands: return pitch, []
    frac = float(spec.get('band_fraction') or 0.4); frac = min(max(frac, 0.06), 0.7)
    total = frac*pitch; rel = np.array([max(float(b.get('width', 1)), 0.01) for b in bands]); w = rel/rel.sum()*total
    w = np.maximum(w, MIN_W)                         # nothing thinner than prints cleanly
    if w.sum() > 0.75*pitch: w = w*(0.75*pitch/w.sum()); w = np.maximum(w, MIN_W)
    return pitch, [(b['colour'], float(x)) for b, x in zip(bands, w)]
def grid_art(spec):
    pitch, bl = band_list(spec)
    BW = sum(w for c, w in bl)
    cols = {c: [] for c, w in bl}; hcols = {c: [] for c, w in bl}
    for k in range(-14, 15):
        x0 = k*pitch - BW/2
        for c, w in bl:
            cols[c].append(box(x0, -400, x0 + w, 400))
            hcols[c].append(box(-400, x0, 400, x0 + w)); x0 += w
    V = {c: unary_union(v) for c, v in cols.items()}
    if spec['type'] == 'stripes': return V
    H = {c: unary_union(v) for c, v in hcols.items()}; Hall = unary_union(list(H.values()))
    return {c: unary_union([H[c], V[c].difference(Hall)]) for c in V}          # horizontals woven on top
def dots_art(spec, d=3.0):
    frac = min(max(float(spec.get('dot_fraction') or 0.4), 0.2), 0.6)
    pitch = max(d/frac, d + 1.6); rh = pitch*math.sqrt(3)/2
    pts = [Point(i*pitch + (pitch/2 if j % 2 else 0), j*rh) for j in range(-30, 31) for i in range(-45, 46)]
    return {spec['palette'][1]: pts, '_r': d/2}
def layout(spec, B, TOP, BOT):
    lay = {p: {'top': {}} for p in core.PARTS}
    for p in core.PARTS:
        can = TOP[p].intersection(core.mirror(BOT[core.OPP[p]]))           # printable on both faces
        if spec['type'] == 'dots':
            art = dots_art(spec); r = art.pop('_r'); c = list(art)[0]
            keep = []
            for q in art[c]:
                g = core.to_print(p, q).buffer(r, 32)
                if can.contains(g): keep.append(g)                          # whole dots only
            lay[p]['top'] = {c: unary_union(keep)}
        else:
            art = grid_art(spec)
            lay[p]['top'] = {c: core.clean(core.to_print(p, g).intersection(can), 0.45, 4.0) for c, g in art.items()}
    for p in core.PARTS: lay[p]['bot'] = {c: core.mirror(g) for c, g in lay[core.OPP[p]]['top'].items()}
    return lay
