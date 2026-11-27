import sys, pickle, cairosvg; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
B = core.raw_bases()
def render(lay, base_col, cols, out):
    outl = {p: core.section(B[p], 4.0).union(core.section(B[p], 7.95)) for p in core.PARTS}
    def path(g, ox, oy, k):
        gs = g.geoms if hasattr(g, 'geoms') else [g]; o = []
        for q in gs:
            if q.is_empty or q.geom_type != 'Polygon': continue
            for r in [q.exterior] + list(q.interiors): o.append('M ' + ' L '.join('%.1f %.1f' % (ox + x*k, oy - y*k) for x, y in r.coords) + ' Z')
        return ' '.join(o)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 620" width="1500" height="620"><rect width="1500" height="620" fill="#dcd7cc"/>']
    for i, side in enumerate(('top', 'bot')):
        ox, oy, k = 375 + 750*i, 420, 2.4
        for p in core.PARTS:
            g = outl[p] if side == 'top' else core.mirror(outl[p])
            svg.append('<path d="%s" fill="%s" stroke="#222" stroke-width="0.8" fill-rule="evenodd"/>' % (path(g, ox, oy, k), base_col))
        for p in core.PARTS:
            for c, g in lay[p][side].items():
                svg.append('<path d="%s" fill="%s" fill-rule="evenodd"/>' % (path(g if side == 'top' else core.mirror(g), ox, oy, k), cols[c]))
        svg.append('<text x="%d" y="40" font-family="Arial" font-size="18" font-weight="bold" text-anchor="middle">%s</text>' % (ox, 'top (print pose)' if side == 'top' else 'bottom, seen from below'))
    svg.append('</svg>'); cairosvg.svg2png(bytestring='\n'.join(svg).encode(), write_to=out)
def render_open(lay, base_col, cols, out):
    outl = {p: core.to_open(p, core.section(B[p], 4.0).union(core.section(B[p], 7.95))) for p in core.PARTS}
    def path(g, ox, oy, k):
        gs = g.geoms if hasattr(g, 'geoms') else [g]; o = []
        for q in gs:
            if q.is_empty or q.geom_type != 'Polygon': continue
            for r in [q.exterior] + list(q.interiors): o.append('M ' + ' L '.join('%.1f %.1f' % (ox + x*k, oy - y*k) for x, y in r.coords) + ' Z')
        return ' '.join(o)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 640" width="1500" height="640"><rect width="1500" height="640" fill="#dcd7cc"/>']
    ox, oy, k = 750, 360, 3.3
    for p in core.PARTS: svg.append('<path d="%s" fill="%s" stroke="#222" stroke-width="0.8" fill-rule="evenodd"/>' % (path(outl[p], ox, oy, k), base_col))
    for p in core.PARTS:
        for c, g in lay[p]['top'].items(): svg.append('<path d="%s" fill="%s" fill-rule="evenodd"/>' % (path(core.to_open(p, g), ox, oy, k), cols[c]))
    svg.append('<text x="750" y="40" font-family="Arial" font-size="18" font-weight="bold" text-anchor="middle">open, as it hangs (top face; the back is identical)</text></svg>')
    cairosvg.svg2png(bytestring='\n'.join(svg).encode(), write_to=out)
