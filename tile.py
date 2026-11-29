"""The AI-drawn repeat tile: SVG text -> flat colour regions in millimetres, plus the checks sent back to the AI.

Painter's order: a later shape covers earlier ones. Shapes in the base colour cut holes (eyes, gaps).
Strokes are turned into filled outlines. Coordinates come out y-up, with the tile at [0, w] x [0, h] mm.
"""
import io, re
import numpy as np
import svgelements as se
from shapely.geometry import Polygon, LineString, box
from shapely.ops import unary_union
from shapely.affinity import translate
import core

MIN_W = 1.2                 # narrowest feature the AI is asked for, mm
NEAR_BG = 70.0              # RGB distance under which a colour counts as a shade of the background
TILE_MM = (8.0, 80.0)       # allowed repeat size
EMPTY = Polygon()


def _hex2rgb(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def nearest(hexcol, palette):
    return min(palette, key=lambda p: ((_hex2rgb(p) - _hex2rgb(hexcol))**2).sum())


def _rings(path):
    """sub-paths of an svgelements Path as (points, closed), curves and arcs sampled"""
    rings, cur = [], []
    for seg in path:
        if isinstance(seg, se.Move):
            if len(cur) >= 2: rings.append((cur, False))
            cur = [(seg.end.x, seg.end.y)]
        elif isinstance(seg, se.Close):
            if len(cur) >= 2: rings.append((cur, True))
            cur = []
        elif isinstance(seg, se.Line):
            cur.append((seg.end.x, seg.end.y))
        else:
            for t in np.linspace(0, 1, 17)[1:]:
                p = seg.point(t); cur.append((p.x, p.y))
    if len(cur) >= 2: rings.append((cur, False))
    return rings


def _colour(c):
    if c is None or c.value is None: return None
    if se.Color(c).alpha == 0: return None
    return se.Color(c).hex[:7].lower()


def parse(svg_text, tile_mm, palette):
    """-> {colour: geometry} for the non-base colours, in mm, y up. Raises ValueError if unusable."""
    m = re.search(r'<svg\b[^>]*>', svg_text or '')
    if not m: raise ValueError('no <svg> element')
    root = m.group(0)
    vb = re.search(r'viewBox\s*=\s*["\']([^"\']+)["\']', root)
    if not vb: raise ValueError('the <svg> element has no viewBox')
    vx, vy, vw, vh = [float(v) for v in re.split(r'[\s,]+', vb.group(1).strip())]
    if vw <= 0 or vh <= 0: raise ValueError('viewBox has no size')
    # parse in raw viewBox units: drop the root's own size so the parser does not rescale anything
    bare = re.sub(r'\s(viewBox|width|height|preserveAspectRatio)\s*=\s*["\'][^"\']*["\']', '', root)
    doc = se.SVG.parse(io.StringIO(svg_text.replace(root, bare, 1)), reify=True)
    w, h = tile_mm; sx, sy = w/vw, h/vh
    layers = {c: EMPTY for c in palette}
    for e in doc.elements():
        if not isinstance(e, se.Shape) or isinstance(e, se.SVG): continue
        rings = [([((x - vx)*sx, (vy + vh - y)*sy) for x, y in r], closed) for r, closed in _rings(se.Path(e))]
        paints = []
        fill = _colour(e.fill)
        filled = [r for r, closed in rings if len(r) >= 3]
        if fill and filled:
            g = EMPTY
            for r in filled: g = g.symmetric_difference(Polygon(r).buffer(0))     # even-odd: inner rings are holes
            paints.append((fill, g))
        stroke = _colour(e.stroke)
        sw = float(getattr(e, 'implicit_stroke_width', None) or e.stroke_width or 0)*(sx + sy)/2
        if stroke and sw > 0 and rings:                     # cartoon line art: round ends and corners
            lines = [LineString(r + r[:1] if closed or (fill and len(r) >= 3) else r) for r, closed in rings]
            paints.append((stroke, unary_union([l.buffer(sw/2, cap_style=1, join_style=1) for l in lines])))
        for col, g in paints:
            if g.is_empty: continue
            c = nearest(col, palette)
            for k in layers: layers[k] = layers[k].difference(g)
            layers[c] = layers[c].union(g)
    out = {c: g.buffer(0) for c, g in layers.items() if c != palette[0] and not g.is_empty and g.area > 0.05}
    if not out: raise ValueError('the tile has no shapes in a colour other than the base colour')
    return out


def _snap_labels(a, refs):
    """per pixel: index of the nearest reference colour ('redmean' distance, closer to how eyes judge colour)"""
    lab = np.zeros(a.shape[:2], np.int32)
    if a.dtype == np.float32: refs = [np.asarray(c, np.float32) for c in refs]      # stay in float32 (half the memory)
    for y in range(0, a.shape[0], 256):                  # in strips, so the temporaries stay small on a big photo
        s = a[y:y + 256]; out = lab[y:y + 256]; best = np.full(s.shape[:2], np.inf)
        for i, c in enumerate(refs):
            rm = (s[..., 0] + c[0])/2; d = s - c
            dist = (2 + rm/256)*d[..., 0]**2 + 4*d[..., 1]**2 + (2 + (255 - rm)/256)*d[..., 2]**2
            m = dist < best; best[m] = dist[m]; out[m] = i
    return lab


def _drawing_labels(a, palette, n_slots, match_all=False):
    """Split the drawing into len(palette) flat colours (k-means on its own colours), then give each of the
    drawing's colours a slot: the shirt colour it matches (one-to-one), or its own colour when no shirt colour is
    close, so a white body still prints white even if the shirt reading missed it.
    -> (labels, colours): label 0 is the background (the colour around the border, printed as the base);
    label i >= 1 prints in colours[i - 1]."""
    from scipy.optimize import linear_sum_assignment
    k = max(2, n_slots)
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bg = np.median(border, axis=0)
    s = (a @ bg)/(bg @ bg)                                      # drawn shadows: the background colour, just darker
    shadow = (s > 0.5) & (s < 0.97) & (np.linalg.norm(a - s[..., None]*bg, axis=-1) < 20)
    a = a.copy(); a[shadow] = bg
    small = a[::4, ::4].reshape(-1, 3)
    ctr = [bg] + [_hex2rgb(c) for c in palette[1:k]]
    while len(ctr) < k:                                         # spare slots start at the most different pixel
        d = np.min([((small - c)**2).sum(1) for c in ctr], axis=0); ctr.append(small[d.argmax()])
    ctr = np.array(ctr, float)
    for _ in range(20):
        lab = _snap_labels(small[None], ctr)[0]
        ctr = np.array([bg] + [small[lab == i].mean(0) if (lab == i).any() else ctr[i] for i in range(1, k)])
    lab = _snap_labels(a, ctr)
    fg = max(1, (lab > 0).sum())
    merge = [i for i in range(1, k) if (lab == i).sum() < 0.01*fg          # a colour on under 1% of the figure: noise
             or np.linalg.norm(ctr[i] - bg) < 40]                            # close to the background: shading
    keep = [i for i in range(1, k) if i not in merge]
    if not keep: raise ValueError('the drawing has nothing on it but background')
    figure = np.isin(lab, merge)                                # those pixels join the nearest figure colour,
    lab = _snap_labels(a, np.array([bg] + [ctr[i] for i in keep]))           # not the background
    if figure.any():
        lab[figure] = 1 + _snap_labels(a[figure][None], np.array([ctr[i] for i in keep]))[0]
    cols = ['#%02x%02x%02x' % tuple(int(v) for v in ctr[i]) for i in keep]
    base = _hex2rgb(palette[0])
    shirt = [p for p in palette[1:] if np.linalg.norm(_hex2rgb(p) - base) >= NEAR_BG]   # never print a figure part
                                                                                        # in a near-base colour
    matched = set()
    if shirt:
        cost = np.array([[((ctr[i] - _hex2rgb(p))**2).sum() for p in shirt] for i in keep])
        for r_, c_ in zip(*linear_sum_assignment(cost)):
            if match_all or cost[r_, c_] < 3*70**2: cols[r_] = shirt[c_]; matched.add(r_)   # the shirt's colour
    for j, i in enumerate(keep):                                # an own colour too close to the base would vanish:
        if j not in matched and np.linalg.norm(ctr[i] - base) < NEAR_BG:        # push it lighter or darker
            c = np.clip(ctr[i] + (70 if _lum(base) < 128 else -70), 0, 255)
            cols[j] = '#%02x%02x%02x' % tuple(int(v) for v in c)
    return lab, cols


def _lum(c): return 0.299*c[0] + 0.587*c[1] + 0.114*c[2]


def _majority(lab, n, size):
    """smooth ragged edges: each pixel takes the most common label in a size x size window"""
    from scipy import ndimage
    if size < 2: return lab
    votes = np.stack([ndimage.uniform_filter((lab == i).astype(np.float32), size) for i in range(n)])
    return votes.argmax(0).astype(np.int32)


def _disk(r): return np.hypot(*np.mgrid[-r:r + 1, -r:r + 1]) <= r


def _bold_small(lab, n, r):
    """Small compact features that would vanish (eyes, noses, spots, ear insides) are enlarged to printable size
    instead of being erased. Long thin features (whiskers, outlines, fine stripes) are left for the cleanup."""
    from scipy import ndimage
    out, disk, pad = lab.copy(), _disk(r), r + 1
    for k in range(1, n):
        m = lab == k
        if not m.any(): continue
        opened = ndimage.binary_opening(m, structure=disk)
        comp, nc = ndimage.label(m)
        for i, sl in enumerate(ndimage.find_objects(comp)):
            c = comp[sl] == i + 1
            if (opened[sl] & c).any(): continue                    # part of it survives anyway
            h, w = c.shape
            if max(h, w) > 6*r or c.sum() < (r/2)**2: continue     # not small, or just an edge speck
            if c.sum() < 0.35*h*w:
                c = ndimage.binary_fill_holes(c)                   # a small ring (an eye with a pupil) becomes a dot
                if c.sum() < 0.35*h*w: continue                    # a long thin line: left for the cleanup
            y0, x0 = max(0, sl[0].start - pad), max(0, sl[1].start - pad)
            win = np.zeros((min(lab.shape[0], sl[0].stop + pad) - y0, min(lab.shape[1], sl[1].stop + pad) - x0), bool)
            win[sl[0].start - y0:sl[0].stop - y0, sl[1].start - x0:sl[1].stop - x0] = c
            grown = ndimage.binary_dilation(win, structure=disk)
            out[y0:y0 + win.shape[0], x0:x0 + win.shape[1]][grown] = k
    return out


def _printable(lab, n, ppm):
    """smooth ragged edges, enlarge small features that would vanish, then remove anything still narrower than
    MIN_W (those pixels take the neighbouring colour). -> (labels, fraction of the figure removed)"""
    from scipy import ndimage
    r = max(1, int(round(0.45*MIN_W*ppm)))
    lab = _bold_small(lab, n, r)                                # before smoothing, which would erase thin eye rings
    lab = _majority(lab, n, int(round(0.4*ppm)))
    disk = _disk(r)
    lost = np.zeros(lab.shape, bool); before = (lab > 0).sum()
    for k in range(1, n):
        m = lab == k
        if m.any(): lost |= m & ~ndimage.binary_opening(m, structure=disk)
    if lost.any():
        lab = lab.copy(); lab[lost] = -1
        idx = ndimage.distance_transform_edt(lab == -1, return_distances=False, return_indices=True)
        lab = lab[idx[0], idx[1]]
    return lab, float(lost.sum())/max(before, 1)


def from_raster(img, palette, size_mm, gap_mm, n_slots=None, max_mm=None, thin_ok=0.15, match_all=False):
    """A drawn motif (PIL image on a plain background) -> ({colour: geometry} in mm, tile w, tile h, info, palette).
    Gives the drawing's colours their slots (at most n_slots, base included), drops the background and specks,
    and picks the smallest size from size_mm up to max_mm at which no more than thin_ok of the figure is too thin
    to print. Then smooths, removes the thin parts and traces the outlines. The returned palette is the base
    followed by the colours actually used. match_all: every colour takes a shirt colour (a motif cut from the
    shirt photo is the same dye, just under room light)."""
    import cv2
    from scipy import ndimage
    a = np.asarray(img.convert('RGB'), float)
    lab, cols = _drawing_labels(a, palette, n_slots or len(palette), match_all)
    refs = [palette[0]] + cols
    comp, n = ndimage.label(lab > 0)
    if n == 0: raise ValueError('the drawing has nothing on it but background')
    sizes = ndimage.sum(np.ones_like(comp), comp, index=np.arange(1, n + 1))
    keep = np.isin(comp, 1 + np.where(sizes >= 0.05*sizes.max())[0])            # drop specks and stray blobs
    lab[~keep] = 0
    ys, xs = np.where(lab > 0); x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    span = max(x1 - x0, y1 - y0)
    tried = []
    for s in np.arange(size_mm, max(size_mm, max_mm or size_mm) + 0.01, 2.0):  # grow until the detail survives
        got = _printable(lab, len(refs), span/s)
        tried.append((s, got))
        if got[1] <= thin_ok: break
    s, (lab, lost) = min(tried, key=lambda t: (t[1][1] > thin_ok, t[0] if t[1][1] <= thin_ok else -t[0]))
    ppm = span/s
    info = {'thin_removed': round(lost, 3), 'size_tried_mm': [round(t[0], 1) for t in tried]}
    w, h = (x1 - x0)/ppm + gap_mm, (y1 - y0)/ppm + gap_mm
    ox, oy = gap_mm/2, gap_mm/2
    tf = lambda pts: [((x - x0)/ppm + ox, (y1 - y)/ppm + oy) for x, y in pts]
    out = {}
    for k in range(1, len(refs)):
        m = (lab == k).astype(np.uint8)
        if not m.any(): continue
        cs, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        polys = []
        for i, c in enumerate(cs):
            if hier[0][i][3] != -1 or len(c) < 3: continue
            holes, j = [], hier[0][i][2]
            while j != -1:
                if len(cs[j]) >= 3: holes.append(tf(cs[j][:, 0, :]))
                j = hier[0][j][0]
            polys.append(Polygon(tf(c[:, 0, :]), holes).buffer(0))
        g = unary_union(polys).simplify(0.05).buffer(0.25, join_style=1).buffer(-0.5, join_style=1).buffer(0.25, join_style=1)
        if not g.is_empty and g.area > 0.2: out[refs[k]] = unary_union([out.get(refs[k], Polygon()), g])
    if not out: raise ValueError('nothing printable was left after removing thin features')
    info['motif_mm'] = [round((x1 - x0)/ppm, 1), round((y1 - y0)/ppm, 1)]
    used = [palette[0]] + [c for c in dict.fromkeys(refs[1:]) if c in out]
    return out, w, h, info, used


OUTLINE_W = 1.2             # sticker outline width, mm (the hand-made raccoon's)
ALIKE = 90.0                # neighbouring colours closer than this (RGB distance) get an outline between them


def outline_colour(cols, base):
    """a black sticker edge, as on the hand-made raccoon: the darkest figure colour, unless the shirt itself is
    so dark that it would not show; then the colour that stands out most from the base"""
    b = _hex2rgb(base)
    dark = min(cols, key=lambda c: _lum(_hex2rgb(c)))
    if _lum(_hex2rgb(dark)) < 90 and np.linalg.norm(_hex2rgb(dark) - b) >= 60: return dark
    return max(cols, key=lambda c: np.linalg.norm(_hex2rgb(c) - b))


def sticker(tile, base, w=OUTLINE_W):
    """Cartoon sticker style, as on the hand-made raccoon: an outline of width w around the whole figure (and
    round any holes in it), plus between neighbouring colours too alike to tell apart. Fill left thinner than
    the printable minimum is absorbed by the outline. -> (tile, outline colour)"""
    oc = outline_colour(list(tile), base)
    S = unary_union(list(tile.values()))
    band = [S.boundary.buffer(w/2, cap_style=1, join_style=1)]
    cols = list(tile)
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            if oc in (a, b) or np.linalg.norm(_hex2rgb(a) - _hex2rgb(b)) >= ALIKE: continue
            shared = tile[a].buffer(0.05).intersection(tile[b].buffer(0.05))
            if not shared.is_empty: band.append(shared.buffer(w/2, cap_style=1, join_style=1))
    band = unary_union(band)
    fills = {c: core.clean(g.difference(band), 0.55, 0.5) for c, g in tile.items() if c != oc}
    fills = {c: g for c, g in fills.items() if not g.is_empty}
    out = dict(fills)
    out[oc] = S.union(band).difference(unary_union(list(fills.values())) if fills else Polygon())
    return out, oc


def _cut_ends(only, g, edge, e, w, h):
    """Of the colour that sits at one tile edge but not at the opposite one (`only`, a strip e deep), the area that is
    the END of a shape running into the tile: a stripe cut off at the edge, which shows as a step when tiles join.
    A shape lying ALONG the edge (the side of a band) is seamless as drawn and does not count.
    edge: 'left', 'right', 'bottom' or 'top', the edge `only` lies on."""
    bad = 0.0
    for piece in (only.geoms if hasattr(only, 'geoms') else [only]):
        if piece.is_empty or piece.area < 1e-6: continue
        x0, y0, x1, y1 = piece.bounds
        L = (y1 - y0) if edge in ('left', 'right') else (x1 - x0)          # its length along the edge
        d = e + 2*L                                                        # look this far into the tile
        probe = {'left': box(0, y0, min(d, w), y1), 'right': box(max(w - d, 0), y0, w, y1),
                 'bottom': box(x0, 0, x1, min(d, h)), 'top': box(x0, max(h - d, 0), x1, h)}[edge]
        if g.intersection(probe).area >= 0.75*probe.area: bad += piece.area    # it runs deep: an end, not a side
    return bad


def check(tile, w, h, kind):
    """problems to send back to the AI (empty list = fine), and numbers for spec.json"""
    cell = box(0, 0, w, h); probs = []; info = {}
    allg = unary_union(list(tile.values()))
    inside = allg.intersection(cell).area
    info['coverage'] = round(inside/cell.area, 3)
    thin = sum(g.difference(core.opening(g, MIN_W/2 - 0.1)).area for g in tile.values())
    info['thin_fraction'] = round(thin/max(allg.area, 1e-9), 3)
    if info['thin_fraction'] > 0.10:
        probs.append('%.0f%% of the coloured area is thinner than %.1f mm and cannot be printed: make lines and shapes '
                     'at least %.1f mm wide, and keep gaps between shapes at least %.1f mm.' % (100*info['thin_fraction'], MIN_W, MIN_W, MIN_W))
    if info['coverage'] < 0.02:
        probs.append('the tile is almost empty: draw the print large enough to see.')
    if kind == 'continuous':
        e = 0.6; mis = 0.0; tot = 0.0
        for g in tile.values():
            g = g.intersection(cell)
            for a, b, ea, eb in ((box(0, 0, e, h), box(w - e, 0, w, h), 'left', 'right'), (box(0, 0, w, e), box(0, h - e, w, h), 'bottom', 'top')):
                dx, dy = b.bounds[0] - a.bounds[0], b.bounds[1] - a.bounds[1]
                ga = g.intersection(a); gb = g.intersection(b)
                if max(ga.area, gb.area) > 0.85*a.area: continue      # a line lying along this edge: seamless as drawn
                mis += _cut_ends(ga.difference(translate(gb, -dx, -dy)), g, ea, e, w, h) + \
                       _cut_ends(gb.difference(translate(ga, dx, dy)), g, eb, e, w, h)
                tot += ga.area + gb.area
        info['seam_mismatch'] = round(mis/max(tot, 1e-9), 3) if tot > 0 else 0.0
        if tot > 0 and info['seam_mismatch'] > 0.25:
            probs.append('the tile is not seamless: shapes that leave one edge must come back in at the same place on the '
                         'opposite edge, so copies of the tile join without steps (%.0f%% mismatch).' % (100*info['seam_mismatch']))
    else:
        comps = list(allg.geoms) if hasattr(allg, 'geoms') else [allg]
        big = max(max(c.bounds[2] - c.bounds[0], c.bounds[3] - c.bounds[1]) for c in comps)
        info['motifs'] = len(comps); info['largest_motif_mm'] = round(big, 1)
    return probs, info
