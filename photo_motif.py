"""Cut a motif straight out of the shirt photo, as the hand-made zebra was made: find the repeated figures,
pick the cleanest one, and hand it on as a flat-colour image for tile.from_raster to thicken and trace.
No AI drawing is involved, so the motif is the shirt's own. Works for crisp flat prints; sketchy line art,
hatching or photo-like prints need the drawing route instead."""
import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage
import tile as tilemod


def _kmeans(px, k, iters=25, seed=0):
    rng = np.random.default_rng(seed); c = px[rng.choice(len(px), k, replace=False)].astype(float)
    for _ in range(iters):
        lab = tilemod._snap_labels(px[None].astype(float), c)[0]
        c = np.array([px[lab == i].mean(0) if (lab == i).any() else c[i] for i in range(k)])
    return c


def _even_light(a, sigma=40):
    """divide out the slow light falloff and fold shadows, so one dye reads as one colour across the photo"""
    lum = ndimage.gaussian_filter(a.mean(-1, dtype=np.float32), sigma)[..., None]     # blur of the mean = mean of the blurs
    out = a*(lum.mean()/np.maximum(lum, 1))
    return np.clip(out, 0, 255, out=out)


def extract(img, palette, min_share=0.002):
    """img: PIL photo. palette: the print's colours, ground first (the AI's reading of the dyes).
    -> (PIL image of the chosen motif in the palette's colours on the ground colour, info).
    Raises ValueError if no clean repeated figure is found."""
    import cv2
    from scipy.optimize import linear_sum_assignment
    k = len(palette)
    img = ImageOps.exif_transpose(img).convert('RGB'); img.thumbnail((1800, 1800))
    a = _even_light(np.asarray(img, np.float32))                          # float32: a 2.4 MP photo is 29 MB, not 58
    ctr = _kmeans(a[::3, ::3].reshape(-1, 3), k)
    lab = tilemod._snap_labels(a, ctr); del a
    lab = tilemod._majority(lab, k, 3)
    bg = np.bincount(lab.ravel(), minlength=k).argmax()                    # the ground is the commonest colour
    fg = ndimage.binary_opening(lab != bg, iterations=2)                   # also parts figures that just touch
    comp, n = ndimage.label(fg, structure=np.ones((3, 3)))
    if n == 0: raise ValueError('no figures found on the shirt')
    H, W = lab.shape
    objs = ndimage.find_objects(comp)
    areas = ndimage.sum(np.ones_like(comp), comp, index=np.arange(1, n + 1))
    motif_cols = [c for c in range(k) if c != bg]
    cands = []
    for i, sl in enumerate(objs):
        if not (min_share*H*W <= areas[i] <= 0.06*H*W): continue          # specks, folds and big merged clumps
        if sl[0].start == 0 or sl[1].start == 0 or sl[0].stop >= H or sl[1].stop >= W: continue   # cut off by the frame
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if not 0.33 <= h/w <= 3: continue
        m = comp[sl] == i + 1
        share = [((lab[sl] == c) & m).sum()/m.sum() for c in motif_cols]
        if len(motif_cols) > 1 and sum(s >= 0.08 for s in share) < 2: continue   # a figure carries the print's colours,
        cands.append(i)                                                    # a fold highlight only one
    if len(cands) < 2: raise ValueError('found no repeated figures to trace (%d whole ones)' % len(cands))
    big = sorted(cands, key=lambda i: -areas[i])[:15]
    med = np.median([areas[i] for i in big])
    typical = [i for i in cands if 0.6*med <= areas[i] <= 1.6*med]         # singles, not two figures touching
    if len(typical) < 2: typical = big
    masks = {i: (comp[objs[i]] == i + 1).astype(np.uint8) for i in typical}
    def dissimilarity(i):                                                  # the most typical figures first
        return np.median([cv2.matchShapes(masks[i], masks[j], cv2.CONTOURS_MATCH_I2, 0) for j in typical if j != i])
    shortlist = sorted(typical, key=lambda i: (dissimilarity(i), -areas[i]))[:6]
    # photo colours are washed out by room light: give each one the palette colour it stands for, ground to ground,
    # the figure's colours to the others by lightness order (dark dye to dark colour)
    pal = np.array([tilemod._hex2rgb(c) for c in palette])
    rest = [c for c in range(k) if c != bg]
    cost = np.array([[abs(tilemod._lum(ctr[c]) - tilemod._lum(p)) for p in pal[1:]] for c in rest])
    colour = {bg: pal[0]}
    for r_, c_ in zip(*linear_sum_assignment(cost)): colour[rest[r_]] = pal[1 + c_]
    flat = np.array([colour.get(c, pal[0]) for c in range(k)])

    def cutout(i):
        sl = objs[i]; m = masks[i].astype(bool)
        crop = np.where(m[..., None], flat[lab[sl]], pal[0])              # flat palette colours, ground around it
        pad = max(4, int(0.15*max(m.shape)))
        crop = np.concatenate([np.pad(crop[..., j], pad, constant_values=pal[0][j])[..., None] for j in range(3)], -1)
        return Image.fromarray(crop.astype(np.uint8)).resize((crop.shape[1]*2, crop.shape[0]*2), Image.NEAREST)

    # the cleanest figure is the one that survives printing best at hanger size
    scored = []
    for i in shortlist:
        try:
            got = tilemod.from_raster(cutout(i), palette, 24, 5, n_slots=k, max_mm=26, match_all=True)
            scored.append((got[3]['thin_removed'], -areas[i], i))
        except ValueError:
            pass
    if not scored: raise ValueError('no figure survived tracing')
    lost, _, best = min(scored)
    info = {'figures_found': len(cands), 'typical': len(typical), 'tried': len(scored),
            'chosen_px': [int(objs[best][1].stop - objs[best][1].start), int(objs[best][0].stop - objs[best][0].start)],
            'thin_removed_at_best': round(float(lost), 3)}
    return cutout(best), info
