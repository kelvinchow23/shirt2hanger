"""Grey with thin navy herringbone brick lines. One sheet per face (open pose), every visible surface, back = mirror."""
import sys, os, pickle, itertools, numpy as np; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shapely.geometry import box
from shapely.ops import unary_union
from shapely.affinity import rotate
import core
B = core.raw_bases(); TOP, BOT = core.canvases_tight(B)
W = 6.5; LINE = 1.1
a, b = np.array([W, W]), np.array([2*W, -2*W])
def bricks(t, n=3):
    out = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            o = i*a + j*b
            out.append(box(o[0], o[1], o[0] + 2*W, o[1] + W)); out.append(box(o[0] + t[0], o[1] + t[1], o[0] + t[0] + W, o[1] + t[1] + 2*W))
    return out
win = box(-W, -W, W, W)
for t in itertools.product(np.arange(-2*W, 2*W + 0.1, W), repeat=2):
    bs = bricks(t)
    if abs(unary_union(bs).intersection(win).area - win.area) < 1e-6 and abs(sum(x.intersection(win).area for x in bs) - win.area) < 1e-6:
        T = t; break
bs = bricks(T, 40)
lines = rotate(unary_union([x.exterior.buffer(LINE/2, cap_style=2, join_style=2) for x in bs if abs(x.centroid.x) < 400 and abs(x.centroid.y) < 400]), 45, origin=(0, 0))
lines_bot = core.mirror(lines)
lay = {p: {'top': {'navy': core.clean(core.to_print(p, lines).intersection(TOP[p]), 0.4, 1.0)},
           'bot': {'navy': core.clean(core.to_print(p, lines_bot).intersection(BOT[p]), 0.4, 1.0)}} for p in core.PARTS}
if __name__ == '__main__':
    core.build('herringbone', lay, ['base', 'navy'], B, 'out/herringbone')
