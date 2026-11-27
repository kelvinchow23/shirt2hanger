import sys, pickle; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shapely.geometry import box
from shapely.ops import unary_union
import core
B = core.raw_bases()
TOP, BOT = core.canvases(B)
PITCH = 30.0
BAND = [('blue', 1.6), ('gold', 1.8), ('orange', 2.8), ('blue', 1.2), ('orange', 2.8), ('gold', 1.8), ('blue', 1.6)]
BW = sum(w for c, w in BAND)
def stripes(axis):
    out = {c: [] for c in ('orange', 'gold', 'blue')}
    for k in range(-12, 13):
        x0 = k*PITCH - BW/2
        for c, w in BAND:
            out[c].append(box(x0, -400, x0 + w, 400) if axis == 'v' else box(-400, x0, 400, x0 + w)); x0 += w
    return {c: unary_union(v) for c, v in out.items()}
V, H = stripes('v'), stripes('h')
Hall = unary_union(list(H.values()))
COL = {c: unary_union([H[c], V[c].difference(Hall)]) for c in H}      # open pose, horizontals woven on top
lay = {}
for p in core.PARTS:
    can = TOP[p].intersection(core.mirror(BOT[core.OPP[p]]))           # printable on this top AND on the twin's bottom
    lay[p] = {'top': {c: core.clean(core.to_print(p, g).intersection(can), 0.45, 4.0) for c, g in COL.items()}}
for p in core.PARTS: lay[p]['bot'] = {c: core.mirror(g) for c, g in lay[core.OPP[p]]['top'].items()}
pickle.dump(lay, open('layout.pkl', 'wb'))
print('band %.1f mm, plum %.1f mm' % (BW, PITCH - BW))
