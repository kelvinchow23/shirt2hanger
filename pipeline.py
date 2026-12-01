"""Photo -> AI tile (an SVG repeat, or a drawn and traced motif) -> layout -> 3MF.
Shared by the app (app.py) and the command line (tools/run_photo.py).
Every run is saved in out/<name>/: the photo, tile.svg or drawing.png (exactly what the AI produced), tile.png (what
the code made of it), spec.json (what the AI said, the checks, timings), preview.png, the per-colour STLs and the 3MF."""
import os, json, time, pickle
from shapely.ops import unary_union
import core, vision, patterns, render

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
_GEO = {}


def geometry():
    """the hanger parts and their printable faces, loaded once"""
    if not _GEO:
        _GEO['B'] = core.raw_bases(); _GEO['F'] = patterns.Faces(_GEO['B'])
    return _GEO['B'], _GEO['F']


def make(img_bytes, mime='image/jpeg', ncol=4, name=None, seed=7, route='auto', coach_cfg=None):
    """returns {'ok', 'spec', 'outdir', 'preview', 'tile', 'drawing', 'file', 'message', 'warnings'}.
    coach_cfg: drawing-coach settings for motif prints (provider, key, model, rounds, note; start_svg + spec to
    coach an earlier drawing). A key in it is used for this request only and never written anywhere."""
    B, F = geometry()
    say = (coach_cfg or {}).get('say') or (lambda text: None)      # tells the page which stage is running
    say('Reading the photo')
    name = name or time.strftime('%Y%m%d-%H%M%S')
    od = os.path.join(OUT, name); os.makedirs(od, exist_ok=True)
    ext = {'image/png': 'png', 'image/webp': 'webp'}.get(mime, 'jpg')
    open(os.path.join(od, 'photo.' + ext), 'wb').write(img_bytes)
    res = {'ok': False, 'spec': {}, 'outdir': od, 'preview': None, 'tile': None, 'drawing': None, 'file': None, 'message': '', 'warnings': []}
    t0 = time.time()
    try:
        spec, got, attempts, drawing = vision.draw_tile(img_bytes, mime, int(ncol), seed=seed, route=route,
                                                       coach_cfg=coach_cfg, outdir=od)
    except Exception as e:
        spec, got, attempts, drawing = {'error': str(e).replace((coach_cfg or {}).get('key') or chr(0), '(key)')[:300]}, None, [], None
    route_used = ((got[5] or {}).get('route') if got else None) or ''
    spec['source'] = (spec.pop('read_by', None) or 'gemini ' + vision.model()) + ((' + ' + route_used) if spec.get('kind') == 'motif' else '')
    spec['attempts'] = attempts
    if drawing is not None:
        drawing.save(os.path.join(od, 'drawing.png')); res['drawing'] = os.path.join(od, 'drawing.png')
    res['spec'] = spec; t1 = time.time()
    if got is None:
        res['message'] = 'The AI could not draw this print: %s' % spec.get('error', 'unknown error')
        json.dump(spec, open(os.path.join(od, 'spec.json'), 'w'), indent=1)
        return res
    palette, tile, w, h, probs, info = got
    spec['palette'], spec['tile_used_mm'], spec['tile_checks'] = palette, [round(w, 1), round(h, 1)], info
    if spec.get('svg'): open(os.path.join(od, 'tile.svg'), 'w', encoding='utf-8').write(spec['svg'])
    motif = spec['kind'] == 'motif'
    res['tile'] = render.tile_png(tile, w, h, palette, os.path.join(od, 'tile.png'), reps=1 if motif else 3)
    res['warnings'] += ['Still has problems after a retry: ' + p for p in probs]
    if drawing is not None:                                   # traced motifs: drop slivers before laying them out
        tile = {c: g for c, g in ((c, core.clean(g, patterns.CLEAN_W, 0.4)) for c, g in tile.items()) if not g.is_empty}
    say('Laying the pattern over the hanger')
    lay, notes = patterns.layout(tile, w, h, spec['kind'], F, single=drawing is not None); t2 = time.time()
    spec['layout'] = notes
    pickle.dump({'lay': lay, 'palette': palette}, open(os.path.join(od, 'layout.pkl'), 'wb'))    # for recolour()
    if notes.get('motifs_placed') == 0:
        res['message'] = 'No motif fits whole on the hanger. Try again, or try a photo closer to the fabric.'
    say('Cutting the inlays and writing the 3MF')
    rep = core.build('shirt', lay, ['base'] + palette[1:], B, od); t3 = time.time()
    res['preview'] = render.preview(lay, palette, B, os.path.join(od, 'preview.png'))
    res['file'] = os.path.join(od, 'hanger-good-v2_shirt.3mf')
    spec['checks'] = rep['checks']
    spec['timing_s'] = {'ai': round(t1 - t0, 1), 'layout': round(t2 - t1, 1), 'build': round(t3 - t2, 1)}
    res['ok'] = rep['checks']['ok'] and not res['message']
    if not rep['checks']['ok']:
        c, words = rep['checks'], {'thin_mm2': 'parts too thin to print (%.1f mm², limit %.1f)', 'outside_mm3': 'colour outside the hanger (%.1f mm³, limit %.1f)',
                                   'overlap_mm3': 'colours overlapping (%.1f mm³, limit %.1f)'}
        why = ', '.join(words[k] % (c[k], lim) for k, lim in core.LIMITS.items() if c[k] > lim)
        res['message'] = 'This hanger failed its print checks: %s. No file is given, because it would not print well.' % why
    json.dump(spec, open(os.path.join(od, 'spec.json'), 'w'), indent=1)
    return res


def hex_colour(c):
    """'#abc', '#aabbcc', 'rgb(1, 2, 3)' or 'rgba(1, 2, 3, 1)' (colour pickers give any of these) -> '#aabbcc'"""
    c = str(c or '').strip().lower()
    if c.startswith('rgb'):
        v = [float(x) for x in c[c.index('(') + 1:c.index(')')].split(',')[:3]]
        return '#%02x%02x%02x' % tuple(int(round(min(max(x, 0), 255))) for x in v)
    return vision._hex(c)


def recolour(outdir, colours):
    """The same hanger shown in other colours, e.g. the filaments you own. Only the picture changes: the 3MF holds
    no colours, the filament loaded in each slot decides. colours: one per slot, base first.
    -> (path of the new preview, the palette shown)"""
    d = pickle.load(open(os.path.join(outdir, 'layout.pkl'), 'rb')); old = d['palette']
    new = [hex_colour(c) for c in list(colours)[:len(old)]] + old[len(colours):]
    swap = dict(zip(old, new))
    lay = {}
    for p, sides in d['lay'].items():
        lay[p] = {}
        for side, cols in sides.items():
            out = {}
            for c, g in cols.items():                               # two slots given one colour: draw them together
                n = swap.get(c, c); out[n] = unary_union([out[n], g]) if n in out else g
            lay[p][side] = out
    B, _ = geometry()
    path = render.preview(lay, new, B, os.path.join(outdir, 'preview_%s.png' % time.strftime('%H%M%S')))
    return path, new
