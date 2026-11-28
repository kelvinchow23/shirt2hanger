"""PNG preview of the hanger as it hangs: the front, and the back as seen from behind. Drawn with Pillow."""
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import box
from shapely.ops import unary_union
import core

BG = '#e4e0d8'


def _polys(g):
    return [q for q in (g.geoms if hasattr(g, 'geoms') else [g]) if q.geom_type == 'Polygon' and not q.is_empty]


def _font(size):
    try: return ImageFont.load_default(size=size)
    except TypeError: return ImageFont.load_default()


def _fill(im, g, colour, tf):
    """paint geometry g (holes left open) in one colour, through a mask so other colours are untouched"""
    mask = Image.new('L', im.size, 0); d = ImageDraw.Draw(mask)
    for q in _polys(g):
        d.polygon(tf(q.exterior.coords), fill=255)
        for h in q.interiors: d.polygon(tf(h.coords), fill=0)
    im.paste(colour, (0, 0), mask)


def tile_png(tile, w, h, palette, path, reps=3, px=600):
    """the AI's tile repeated reps x reps, with the single tile outlined, so its drawing can be judged on its own"""
    k = px/(reps*max(w, h)); W, H = int(reps*w*k), int(reps*h*k)
    im = Image.new('RGB', (W, H), palette[0])
    for i in range(reps):
        for j in range(reps):
            tf = lambda pts, i=i, j=j: [((x + i*w)*k, H - (y + j*h)*k) for x, y in pts]
            for c, g in tile.items(): _fill(im, g.intersection(box(0, 0, w, h)), c, tf)
    ImageDraw.Draw(im).rectangle([w*k, H - 2*h*k, 2*w*k, H - h*k], outline='#ff00ff', width=2)
    im.save(path)
    return path


def preview(lay, palette, B, path, W=1400):
    base = palette[0]
    outl = {p: core.to_open(p, core.section(B[p], 4.0).union(core.section(B[p], 7.95))) for p in core.PARTS}
    views = [('front', outl, {p: {c: core.to_open(p, g) for c, g in lay[p]['top'].items()} for p in core.PARTS}),
             ('back, seen from behind', {p: core.mirror(o) for p, o in outl.items()},
              {p: {c: core.mirror(core.to_open(p, g)) for c, g in lay[p]['bot'].items()} for p in core.PARTS})]
    x0, y0, x1, y1 = unary_union(list(outl.values())).bounds
    m = 40; k = (W - 2*m)/(x1 - x0); ph = int((y1 - y0)*k) + 2*m + 30
    im = Image.new('RGB', (W, 2*ph), BG); d = ImageDraw.Draw(im); f = _font(26)
    for i, (title, out, art) in enumerate(views):
        oy, cx = i*ph + 30 + m, (x0 + x1)/2
        tf = lambda pts, oy=oy, cx=cx: [(W/2 + (x - cx)*k, oy + (y1 - y)*k) for x, y in pts]
        d.text((m, i*ph + 12), title, fill='#333', font=f)
        _fill(im, unary_union(list(out.values())), base, tf)
        cols = {}
        for p in core.PARTS:
            for c, g in art[p].items(): cols.setdefault(c, []).append(g)
        for c, gs in cols.items(): _fill(im, unary_union(gs), c, tf)
        for p in core.PARTS:                                    # part outlines on top, so seams show
            for q in _polys(out[p]):
                d.line(tf(q.exterior.coords), fill='#222', width=1)
                for h in q.interiors: d.line(tf(h.coords), fill='#222', width=1)
    im.save(path)
    return path
