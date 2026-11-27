"""PNG preview of the hanger as it hangs, drawn with Pillow (no system libraries needed)."""
from PIL import Image, ImageDraw
import core
def _polys(g):
    return [q for q in (g.geoms if hasattr(g, 'geoms') else [g]) if q.geom_type == 'Polygon' and not q.is_empty]
def preview(lay, palette, B, path, W=1500, H=700):
    im = Image.new('RGB', (W, H), '#e4e0d8'); d = ImageDraw.Draw(im)
    k, ox, oy = 3.2, W/2, 330
    tf = lambda pts: [(ox + x*k, oy - y*k) for x, y in pts]
    base = palette[0]
    outl = {p: core.to_open(p, core.section(B[p], 4.0).union(core.section(B[p], 7.95))) for p in core.PARTS}
    for p in core.PARTS:
        for q in _polys(outl[p]):
            d.polygon(tf(q.exterior.coords), fill=base, outline='#222')
            for h in q.interiors: d.polygon(tf(h.coords), fill='#e4e0d8', outline='#222')
    for p in core.PARTS:
        for c, g in lay[p]['top'].items():
            for q in _polys(core.to_open(p, g)):
                d.polygon(tf(q.exterior.coords), fill=c)
                for h in q.interiors: d.polygon(tf(h.coords), fill=base)
    im.save(path)
