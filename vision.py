"""Photo -> pattern spec. Colours come from the photo itself (k-means); the pattern type and band layout
come from Gemini if GEMINI_API_KEY is set, otherwise from the user's choice in the form."""
import os, io, json, base64, numpy as np, requests
from PIL import Image
MODEL = os.environ.get('GEMINI_MODEL', 'gemini-2.5-flash')
PROMPT = """You are reading a photo of a shirt fabric to recreate its print on a 3D-printed coat hanger
(max 4 filament colours, flat colour inlays, no gradients). Reply with JSON only:
{
 "type": one of "plaid", "check", "windowpane", "stripes", "dots", "other",
 "base_colour": "#rrggbb"  (the background / most common colour),
 "colours": ["#rrggbb", ...]  (up to 3 more, most important first; merge near-identical shades),
 "bands": [{"colour": "#rrggbb", "width": number}, ...]
     for plaid/check/windowpane/stripes: the colour sequence across ONE band, in order, widths relative to each other;
 "band_fraction": number 0-1  (band width divided by the full repeat, e.g. 0.45 for a plaid, 0.1 for a thin windowpane line),
 "dot_fraction": number 0-1  (dots only: dot diameter divided by dot spacing),
 "summary": "one short sentence describing the print"
}"""
def palette(img, k=4):
    """dominant colours of the photo: simple k-means on a downsampled copy (no extra libraries)"""
    a = np.asarray(img.convert('RGB').resize((160, 160))).reshape(-1, 3).astype(float)
    rng = np.random.default_rng(0); c = a[rng.choice(len(a), k, replace=False)]
    for _ in range(25):
        d = ((a[:, None, :] - c[None])**2).sum(-1); lab = d.argmin(1)
        c = np.array([a[lab == i].mean(0) if (lab == i).any() else c[i] for i in range(k)])
    share = np.bincount(lab, minlength=k)/len(lab); order = np.argsort(-share)
    return [('#%02x%02x%02x' % tuple(int(v) for v in c[i]), float(share[i])) for i in order]
def hex2rgb(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)
def snap(hexcol, pal):
    """replace a model-reported colour with the nearest real photo colour"""
    return min(pal, key=lambda p: ((hex2rgb(p[0]) - hex2rgb(hexcol))**2).sum())[0]
def ask_gemini(img_bytes, mime, key):
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={key}'
    body = {'contents': [{'parts': [{'text': PROMPT}, {'inline_data': {'mime_type': mime, 'data': base64.b64encode(img_bytes).decode()}}]}],
            'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0.2}}
    r = requests.post(url, json=body, timeout=60); r.raise_for_status()
    return json.loads(r.json()['candidates'][0]['content']['parts'][0]['text'])
def read_shirt(img_bytes, mime, chosen_type=None, n_colours=4):
    img = Image.open(io.BytesIO(img_bytes))
    img.thumbnail((1024, 1024)); buf = io.BytesIO(); img.convert('RGB').save(buf, 'JPEG', quality=88); small = buf.getvalue()
    pal = palette(img, 8)                           # finer palette to snap to; trimmed to n_colours below
    key = os.environ.get('GEMINI_API_KEY')
    spec = None
    if key and not chosen_type:
        try: spec = ask_gemini(small, 'image/jpeg', key); spec['source'] = 'gemini ' + MODEL
        except Exception as e: spec = {'error': str(e)[:200]}
    if not spec or 'type' not in spec:
        # no key (or the call failed): use the type the user picked and the photo's own colours
        t = chosen_type or 'check'
        pal4 = palette(img, n_colours)
        spec = {'type': t, 'base_colour': pal4[0][0], 'colours': [p[0] for p in pal4[1:]],
                'bands': [{'colour': p[0], 'width': 1} for p in pal4[1:]] if t in ('plaid', 'stripes') else [{'colour': pal4[1][0], 'width': 1}],
                'band_fraction': {'plaid': 0.45, 'check': 0.5, 'windowpane': 0.12, 'stripes': 0.5}.get(t, 0.3),
                'dot_fraction': 0.4, 'summary': 'from photo colours, user-picked type', 'source': 'no AI', **({'error': spec['error']} if spec else {})}
    # colours: always the photo's real colours, max 4 in total
    if spec.get('source', '').startswith('gemini'):
        pass        # the model names the dye colours better than raw pixels under room light; keep them as given
    else:
        spec['base_colour'] = snap(spec['base_colour'], pal)
        for b in spec.get('bands', []): b['colour'] = snap(b['colour'], pal)
    used = [spec['base_colour']] + [c for c in dict.fromkeys(b['colour'] for b in spec.get('bands', [])) if c != spec['base_colour']]
    if spec['type'] == 'dots': used = [spec['base_colour'], (spec.get('colours') or [pal[1][0]])[0]]
    spec['palette'] = used[:max(2, min(4, n_colours))]
    spec['bands'] = [b for b in spec.get('bands', []) if b['colour'] in spec['palette'][1:]]
    return spec
