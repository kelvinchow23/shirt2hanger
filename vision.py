"""Photo -> what to print.

Gemini (Flash-Lite) reads the photo once and returns the colours and the kind of print:
- continuous prints (plaid, check, windowpane, stripes, herringbone): it draws one SVG repeat tile itself, which is
  checked and sent back once if it has problems;
- motif prints (animals, flowers, objects): it writes a description of one motif, an image model draws it
  (draw.py) and the drawing is traced (tile.from_raster), because Flash-Lite's own drawings of figures are unusable.

The key is read from the environment (or a local .env file, see README) and sent in a header, never in a URL,
so it cannot end up in an error message, a log or spec.json.
"""
import os, io, json, base64
import numpy as np, requests
from PIL import Image, ImageOps
import tile as tilemod

DEFAULT_MODEL = 'gemini-flash-lite-latest'
BACKUPS = ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite']    # tried next when a model is busy (503), out of free quota
                                                                # (429) or does not answer; GEMINI_BACKUPS overrides
API = 'https://generativelanguage.googleapis.com/v1beta'
MOTIF_MM = (14.0, 26.0)       # motif size on the hanger (arms are 36 mm wide)
PROMPT = """This is a photo of shirt fabric. It will be recreated as flat colour inlays on a 3D-printed coat hanger
whose arms are 36 mm wide. At most %(n)d colours in total, including the base (background) colour.

First decide the kind:
- "continuous": stripes, plaid, check, gingham, windowpane, herringbone, all-over geometric textures.
- "motif": separate figures such as animals, flowers, objects, characters, polka dots.

Always give: summary; kind; base_colour (the background, #rrggbb); colours (the other colours, most important first,
#rrggbb, merging near-identical shades); colour_names (a plain name for the base colour and then for each colour, in
the same order, e.g. "pale blue", "cream white", "charcoal black"). Judge the dye colours, not the shadows: a thin
blue line on peach is still blue, even where it looks brownish.

If kind is "continuous", also give tile_mm [W, H] and svg: ONE seamless repeat tile.
- Root: <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 W H">, 1 unit = 1 mm. Leave the background empty.
- Only <rect>, <polygon> and <path>, flat fills in exactly the listed colours, no strokes, gradients, opacity or text.
- Scale for the hanger, not the shirt (these look right on a 36 mm arm): windowpane repeat 15-20 mm with lines
  1.5-2 mm; gingham or check repeat 8-16 mm; plaid sett 30-45 mm with its wide bands 4-8 mm and thin lines 1.2-1.5 mm;
  stripes repeat 8-20 mm.
- Keep the shirt's proportions: the width of every band and line relative to the repeat, the order of the bands,
  and which lines are thin. Thin lines stay thin (1.2-1.5 mm); never fatten a fine line into a band.
- Nothing narrower than 1.2 mm. Shapes that leave one edge come back in at the same place on the opposite edge.

If kind is "motif", do not draw. List in colours every colour the motif needs (a zebra's white body counts, even
though it is not the background). Then give:
- motif_subject: a description of ONE motif for an illustrator, simplified so it still reads when printed about
  25 mm across with nothing thinner than 1.2 mm:
  - a compact pose that fills a square, with the recognisable part large (a raccoon's face, or a sitting raccoon
    facing forward, rather than one lying stretched out);
  - which listed colour (by name) each part uses. No part of the figure may be the base colour: where the shirt
    draws a body as hatching over the background, give the body the darkest or lightest listed colour instead;
  - the few features that make it recognisable, made big (a zebra: 5-6 wide stripes and thick legs; a raccoon: a
    wide dark eye mask and large light eyes). Eyes contrast with what is around them.
- motif_size_mm: its largest dimension on the hanger, %(lo)d-%(hi)d.
- motif_gap_mm: the clear space between neighbouring motifs, keeping the shirt's density relative to motif size.
- motif_clean: true when the motifs are printed as crisp flat-colour shapes that could be cut straight out of the
  photo (simple cartoon zebras, solid flowers, polka dots); false for sketchy line art, hatching, painterly or
  photo-like motifs."""
SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'summary': {'type': 'STRING'},
        'kind': {'type': 'STRING', 'enum': ['continuous', 'motif']},
        'base_colour': {'type': 'STRING'},
        'colours': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'colour_names': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'motif_subject': {'type': 'STRING'},
        'motif_size_mm': {'type': 'NUMBER'},
        'motif_gap_mm': {'type': 'NUMBER'},
        'motif_clean': {'type': 'BOOLEAN'},
        'tile_mm': {'type': 'ARRAY', 'items': {'type': 'NUMBER'}},
        'svg': {'type': 'STRING'},
    },
    'required': ['summary', 'kind', 'base_colour', 'colours', 'colour_names'],
    'propertyOrdering': ['summary', 'kind', 'base_colour', 'colours', 'colour_names', 'motif_subject', 'motif_size_mm',
                         'motif_gap_mm', 'motif_clean', 'tile_mm', 'svg'],
}


def model(): return os.environ.get('GEMINI_MODEL') or DEFAULT_MODEL
def has_key(): return bool(os.environ.get('GEMINI_API_KEY'))


def _post(contents):
    body = {'contents': contents,
            'generationConfig': {'responseMimeType': 'application/json', 'responseSchema': SCHEMA, 'temperature': 0.4}}
    backups = os.environ.get('GEMINI_BACKUPS')
    backups = [m.strip() for m in backups.split(',') if m.strip()] if backups is not None else BACKUPS
    r, silent = None, ''
    for m in [model()] + [b for b in backups if b != model()]:        # Google's free models are often "in high demand"
        try:
            r = requests.post(f'{API}/models/{m}:generateContent', json=body, timeout=90,
                              headers={'x-goog-api-key': os.environ['GEMINI_API_KEY']})
        except requests.exceptions.RequestException as e:
            r, silent = None, type(e).__name__; continue
        if r.status_code not in (503, 429): break
    if r is None: raise RuntimeError('Gemini did not answer (%s). Try again in a few minutes.' % silent)
    if r.status_code != 200:
        try: msg = r.json()['error']['message']
        except Exception: msg = r.text
        raise RuntimeError('Gemini %d: %s' % (r.status_code, msg[:300]))
    j = r.json()
    try: return j['candidates'][0]['content']['parts'][0]['text']
    except Exception: raise RuntimeError('Gemini returned no answer: %s' % json.dumps(j)[:300])


JSON_KEYS = ('Reply with one JSON object only, no other text, with the keys summary, kind, base_colour, colours, '
             'colour_names, and then tile_mm and svg (continuous) or motif_subject, motif_size_mm, motif_gap_mm and '
             'motif_clean (motif).')


def _json(text):
    """the model's JSON answer, tolerant of code fences and chatter around it"""
    import re
    text = re.sub(r'^```(?:json)?|```$', '', (text or '').strip(), flags=re.M).strip()
    try: return json.loads(text)
    except Exception: pass
    m = re.search(r'\{.*\}', text, re.S)
    return json.loads(m.group(0)) if m else json.loads(text)


def _ask(turns, prov=None):
    """turns: [{'role': 'user'|'model', 'parts': [str | PIL image]}] -> the answer text.
    prov: a chosen provider (coach.provider); without one, Gemini Flash-Lite reads the photo with GEMINI_API_KEY."""
    if prov is not None: return prov.chat(turns, schema=SCHEMA)
    contents = []
    for t in turns:
        parts = []
        for p in t['parts']:
            if isinstance(p, str): parts.append({'text': p}); continue
            buf = io.BytesIO(); p.save(buf, 'JPEG', quality=88)
            parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(buf.getvalue()).decode()}})
        contents.append({'role': t['role'], 'parts': parts})
    return _post(contents)


def _hex(c):
    c = str(c or '').strip().lower()
    c = c if c.startswith('#') else '#' + c
    if len(c) == 4: c = '#' + ''.join(ch*2 for ch in c[1:])
    int(c[1:7], 16)
    return c[:7]


def palette_of(spec, n_colours, contrast=False):
    """-> (palette hex list with the base first, matching colour names).
    contrast: leave out colours that are only a shade of the base (a motif drawn in them would vanish)."""
    hexes = [_hex(spec['base_colour'])] + [_hex(c) for c in spec.get('colours') or []]
    names = list(spec.get('colour_names') or [])
    base = tilemod._hex2rgb(hexes[0])
    pal, nm = [], []
    for i, h in enumerate(hexes):
        if h in pal: continue
        if contrast and i > 0 and np.linalg.norm(tilemod._hex2rgb(h) - base) < tilemod.NEAR_BG: continue
        pal.append(h); nm.append(names[i] if i < len(names) and names[i] else h)
    pal, nm = pal[:n_colours], nm[:n_colours]
    if len(pal) < 2: raise ValueError('only one colour was given; list the base colour and at least one other')
    return pal, nm


def interpret_svg(spec, n_colours):
    """continuous: the AI's SVG -> (palette, tile, w, h, problems, info)"""
    palette, _ = palette_of(spec, n_colours)
    tm = list(spec.get('tile_mm') or [])
    w = float(tm[0]) if tm else 30.0; h = float(tm[1]) if len(tm) > 1 else w
    lo, hi = tilemod.TILE_MM; w, h = min(max(w, lo), hi), min(max(h, lo), hi)
    t = tilemod.parse(spec.get('svg') or '', (w, h), palette)
    probs, info = tilemod.check(t, w, h, 'continuous')
    return palette, t, w, h, probs, info


TRACE_OK = 0.25              # a figure cut from the photo is used when no more than this much of it is too thin
OUTLINE_MAX_EATEN = 0.55     # the sticker outline is skipped when it would cover more of the lighter colours than this
                             # (tested 2026-11-27: 43-88% on both zebras and raccoons, so no clean threshold exists)


def coach_motif(spec, n_colours, photo, cfg, outdir=None):
    """the drawing-coach loop (coach.py): a vision model draws SVG, sees how it prints, and redraws.
    -> ((palette, tile, w, h, problems, info), picture of the final round)"""
    import coach, pipeline
    palette, names = palette_of(spec, n_colours, contrast=True)
    prov = coach.provider(cfg.get('provider'), cfg.get('key'), cfg.get('model'))
    _, F = pipeline.geometry()
    say = cfg.get('say') or (lambda text: None)
    rounds = int(cfg.get('rounds') or coach.ROUNDS)
    say('Drawing the motif: round 1 of %d' % rounds)
    def log(rec):
        if outdir: rec['picture'].save(os.path.join(outdir, 'round_%d.png' % rec['round']))
        if rec['round'] < rounds: say('Looked at how round %d prints. Redrawing: round %d of %d' % (rec['round'], rec['round'] + 1, rounds))
    res = coach.run(photo, palette, names, spec.get('motif_subject') or spec.get('summary') or 'motif', F, prov,
                    rounds=int(cfg.get('rounds') or coach.ROUNDS), note=cfg.get('note') or None,
                    start_svg=cfg.get('start_svg') or None, log=log)
    spec['svg'] = res['svg']
    used = [palette[0]] + [c for c in palette[1:] if c in res['tile']]
    info = {'route': 'drawn by ' + res['provider'] + ', coached %d round(s)' % len(res['history']),
            'thin_removed': res['thin'], 'rounds': res['history'], 'critique': res['critique']}
    probs = ['%.0f%% of the drawing is too thin to print and is removed' % (100*res['thin'])] if res['thin'] > 0.08 else []
    return (used, res['tile'], res['w'], res['h'], probs, info), res['picture']


def coach_available(cfg):
    import coach
    kind = (cfg.get('provider') or '').lower()
    if cfg.get('key'): return True
    if kind: return kind in coach.PROVIDERS and bool(coach.key_of(kind))
    kind = (os.environ.get('COACH_PROVIDER') or 'gemini').lower()
    return kind in coach.PROVIDERS and bool(coach.key_of(kind))


def draw_motif(spec, n_colours, seed, photo=None, route='auto'):
    """motif -> ((palette, tile, w, h, problems, info), image shown to the user).
    The two ways the hand-made motifs were made:
    - 'trace': the shirt's own figure, cut from the photo and thickened (the hand-made zebra). Tried first when the AI
      says the motifs are crisp flat shapes; falls back to drawing if no clean figure survives at hanger size.
    - 'draw': an image model draws one motif from the AI's description, traced, then given a 1.2 mm sticker outline
      (the hand-made raccoon)."""
    import draw, photo_motif
    palette, names = palette_of(spec, n_colours, contrast=True)
    size = min(max(float(spec.get('motif_size_mm') or 24), MOTIF_MM[0]), MOTIF_MM[1])
    gap = min(max(float(spec.get('motif_gap_mm') or size*0.3), 2.0), 20.0)
    note = None
    if photo is not None and (route == 'trace' or (route == 'auto' and spec.get('motif_clean'))):
        try:
            img, cut = photo_motif.extract(photo, palette)
            t, w, h, info, pal = tilemod.from_raster(img, palette, size, gap, n_slots=n_colours, max_mm=MOTIF_MM[1], match_all=True)
            info.update(cut); info['route'] = 'cut from the shirt photo'
            if info['thin_removed'] <= TRACE_OK or route == 'trace':
                probs = [] if info['thin_removed'] <= TRACE_OK else ['%.0f%% of the cut-out figure was too thin to print' % (100*info['thin_removed'])]
                return (pal, t, w, h, probs, info), img
            note = 'cut-out lost %.0f%% to thin features, drew instead' % (100*info['thin_removed'])
        except ValueError as e:
            note = 'no clean figure to cut from the photo (%s), drew instead' % e
    subject = spec.get('motif_subject') or spec.get('summary') or 'motif'
    img, prompt, secs = draw.motif(subject, names[1:], names[0], seed=seed)
    t, w, h, info, palette = tilemod.from_raster(img, palette, size, gap, n_slots=n_colours, max_mm=MOTIF_MM[1])
    st, oc = tilemod.sticker(t, palette[0])
    light = lambda tt: sum(g.area for c, g in tt.items() if c != oc)
    eaten = 1 - light(st)/max(light(t), 1e-9)            # how much of the lighter colours the outline would cover
    keep = eaten <= OUTLINE_MAX_EATEN
    if keep: t = st
    route_note = 'sticker outline' if keep else 'no outline (it would cover %.0f%% of the lighter colours)' % (100*eaten)
    info.update({'route': 'drawn by ' + draw.name() + ', ' + route_note, 'outline': oc if keep else None,
                 'outline_eats': round(eaten, 2), 'draw_seconds': round(secs, 1), 'draw_prompt': prompt, 'seed': seed})
    if note: info['trace_note'] = note
    probs = []
    if info['thin_removed'] > 0.30:
        probs.append('%.0f%% of the drawing was too thin to print and was removed' % (100*info['thin_removed']))
    return (palette, t, w, h, probs, info), img


def revise_tile(spec, note, photo, n_colours, prov=None, retries=1):
    """a continuous tile again, changed as its owner asks ("even stripes", "navy base", "thicker lines"): the AI gets the
    photo, its earlier answer and the note. -> (spec, interpreted or None, attempts)"""
    small = photo.copy(); small.thumbnail((1024, 1024))
    prompt = PROMPT % {'n': n_colours, 'lo': MOTIF_MM[0], 'hi': MOTIF_MM[1]}
    if prov is not None: prompt += chr(10) + chr(10) + JSON_KEYS
    earlier = {k: spec[k] for k in ('summary', 'kind', 'base_colour', 'colours', 'colour_names', 'tile_mm', 'svg') if k in spec}
    turns = [{'role': 'user', 'parts': [prompt, small]}, {'role': 'model', 'parts': [json.dumps(earlier)]},
             {'role': 'user', 'parts': ['The owner of the shirt asks for this change to the tile: %s' % note + chr(10) +
                                        'Their wish comes before matching the photo. Change only that, keep everything else, '
                                        'follow the same SVG rules, and send the complete JSON again.']}]
    attempts, best = [], None
    for k in range(retries + 1):
        text = _ask(turns, prov)
        try: new = _json(text)
        except Exception: new = {'raw': text[:4000]}
        got = None
        try:
            if new.get('kind') != 'continuous': raise ValueError('keep kind "continuous" and send tile_mm and svg')
            got = interpret_svg(new, n_colours); probs = got[4]
        except Exception as e:
            probs = ['your answer could not be used: %s.' % str(e)[:200]]
        attempts.append({'problems': probs, 'info': got[5] if got else None})
        if got and (best is None or len(probs) < len(best[1][4])): best = (new, got)
        if not probs: break
        if k < retries:
            turns += [{'role': 'model', 'parts': [text]},
                      {'role': 'user', 'parts': ['That tile has problems:' + chr(10) + '- ' + (chr(10) + '- ').join(probs) +
                                                 chr(10) + 'Fix them and send the complete JSON again.']}]
    if best is None:
        return {**spec, 'error': 'the change could not be made: ' + '; '.join(attempts[-1]['problems'])}, None, attempts
    if prov is not None: best[0]['read_by'] = prov.name
    best[0]['asked'] = note
    return best[0], best[1], attempts


def load_photo(img_bytes, longest=1800):
    """the photo upright, RGB, at most `longest` px on a side (the size the cut-out route works at). Decoded once and
    shrunk straight away, so a 12 MP phone photo (37 MB as pixels) is not held at full size for the whole run."""
    im = Image.open(io.BytesIO(img_bytes))
    if im.width*im.height > 16e6: im.draft('RGB', (longest, longest))     # huge JPEGs: decode at 1/2, 1/4 or 1/8 scale
    im.load(); ImageOps.exif_transpose(im, in_place=True)                 # in place: no second full-size copy
    if im.mode != 'RGB': im = im.convert('RGB')
    im.thumbnail((longest, longest))
    return im


def draw_tile(img_bytes, mime='image/jpeg', n_colours=4, retries=1, seed=7, route='auto', coach_cfg=None, outdir=None):
    """-> (spec, interpreted or None, attempts, motif image or None).
    spec holds what the AI said, plus 'error' if nothing usable came out.
    route for motif prints: 'coach' (draw-render-critique loop, the default when a capable model is available),
    'trace' or 'draw' (the free fallbacks, see draw_motif), or 'auto'."""
    coach_cfg = dict(coach_cfg or {})
    if not coach_cfg.get('provider') and os.environ.get('AI_PROVIDER'):  # .env: one provider and model for every run
        coach_cfg.update(provider=os.environ['AI_PROVIDER'].strip().lower(), model=coach_cfg.get('model') or os.environ.get('AI_MODEL') or None)
    if coach_cfg.get('start_svg') and coach_cfg.get('spec'):          # changing an earlier result: no new reading
        spec = dict(coach_cfg['spec'])
        if spec.get('kind') == 'motif':
            got, pic = coach_motif(spec, n_colours, load_photo(img_bytes), coach_cfg, outdir)
            return spec, got, [{'problems': got[4], 'info': got[5]}], pic
        prov = None
        if coach_cfg.get('provider'):
            import coach
            prov = coach.provider(coach_cfg['provider'], coach_cfg.get('key'), coach_cfg.get('model'))
        spec['svg'] = coach_cfg['start_svg']
        (coach_cfg.get('say') or (lambda text: None))('Redrawing the pattern with your change')
        spec, got, attempts = revise_tile(spec, coach_cfg.get('note') or '', load_photo(img_bytes), n_colours, prov)
        return spec, got, attempts, None
    photo = load_photo(img_bytes)                                          # upright: phone photos carry a rotation tag
    small = photo.copy(); small.thumbnail((1024, 1024))
    prompt = PROMPT % {'n': n_colours, 'lo': MOTIF_MM[0], 'hi': MOTIF_MM[1]}
    prov = None
    if coach_cfg.get('provider'):                            # a chosen provider and model do the whole run
        import coach
        prov = coach.provider(coach_cfg['provider'], coach_cfg.get('key'), coach_cfg.get('model'))
        prompt += chr(10) + chr(10) + JSON_KEYS
    turns = [{'role': 'user', 'parts': [prompt, small]}]
    attempts, best, drawing = [], None, None
    spec = {}
    for k in range(retries + 1):
        if k == 0 or spec.get('kind') != 'motif':
            text = _ask(turns, prov)
            try: spec = _json(text)
            except Exception as e: spec = {'raw': text[:4000]}
            if prov is not None: spec['read_by'] = prov.name
        got, img_k = None, None
        try:
            if spec.get('kind') == 'motif' and route in ('auto', 'coach') and coach_available(coach_cfg) and k == 0:
                try:
                    got, img_k = coach_motif(spec, n_colours, photo, coach_cfg, outdir)
                except Exception as e:                                # the coach failed: free fallback below
                    (coach_cfg.get('say') or (lambda text: None))('The drawing AI is busy. Drawing it another way')
                    spec['coach_error'] = str(e).replace(coach_cfg.get('key') or chr(0), '(key)')[:300]
                    got, img_k = draw_motif(spec, n_colours, seed, photo, 'auto')
            elif spec.get('kind') == 'motif': got, img_k = draw_motif(spec, n_colours, seed + k, photo, route if k == 0 else 'draw')
            else: got = interpret_svg(spec, n_colours)
            probs = got[4]
        except Exception as e:
            probs = ['your answer could not be used: %s.' % str(e)[:200]]
            if 'ZeroGPU' in str(e) or 'quota' in str(e).lower():
                if best is not None: break                          # keep the drawing we already have
                return {**spec, 'error': 'the free drawing quota is used up: ' + str(e)[:200]}, None, attempts, None
        attempts.append({'problems': probs, 'info': got[5] if got else None})
        if got and (best is None or len(probs) < len(best[1][4])): best, drawing = (spec, got), img_k
        if not probs: break
        if k < retries and spec.get('kind') != 'motif':                        # motifs: just draw again
            turns += [{'role': 'model', 'parts': [text]},
                      {'role': 'user', 'parts': ['That tile has problems:\n- ' + '\n- '.join(probs) +
                                                 '\nFix them and send the complete JSON again.']}]
    if best is None:
        return {**spec, 'error': 'no usable pattern: ' + '; '.join(attempts[-1]['problems'])}, None, attempts, None
    return best[0], best[1], attempts, drawing


def list_models():
    """models this key can call, for tools/check_gemini.py"""
    r = requests.get(f'{API}/models', params={'pageSize': 200}, timeout=30, headers={'x-goog-api-key': os.environ['GEMINI_API_KEY']})
    r.raise_for_status()
    return [m for m in r.json().get('models', []) if 'generateContent' in m.get('supportedGenerationMethods', [])]
