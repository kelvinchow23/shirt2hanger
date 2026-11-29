"""The drawing-coach loop that made the good motifs in the claude.ai chat, automated:
a vision model draws one motif as SVG at real size -> the app renders how it prints (too-thin parts in red, plus the
motif on the hanger) -> the model looks at that picture, critiques and redraws -> 2-3 rounds. A coaching note from the
user ("pointier ears", "cuter") can steer any round.

Providers: Gemini (the free key in .env, a Flash model, not Flash-Lite, which cannot draw figures) or Claude (an
Anthropic key: the user's own, pasted in the app, or ANTHROPIC_API_KEY in .env). Keys are used for the request only,
never stored or logged.
"""
import io, os, re, json, base64, tempfile
import numpy as np
from PIL import Image, ImageDraw
from shapely.affinity import translate
import core, tile as tilemod, render, patterns

ROUNDS = 3
GEMINI_COACH_MODEL = 'gemini-flash-latest'
GEMINI_COACH_BACKUPS = ['gemini-3.5-flash', 'gemini-3-flash-preview']   # tried next when a model is busy (503), out of
                                                                        # free quota (429) or does not answer
CLAUDE_MODEL = 'claude-opus-5-5'
# AI providers for someone running the app with their own key: kind -> (label, default model, base URL of an
# OpenAI-style API or None for the two with their own adapter, name of the .env variable that holds the key).
# The model must accept images. The last five serve open-weight models. OpenRouter passes one key on to hundreds of
# models, so it has no default: give its model name. Ollama runs models on your own computer and needs no key.
# Model names are from each provider's docs on 2026-11-29; only Gemini has been run here.
PROVIDERS = {
    'gemini': ('Google Gemini', GEMINI_COACH_MODEL, None, 'GEMINI_API_KEY'),
    'claude': ('Anthropic Claude', CLAUDE_MODEL, None, 'ANTHROPIC_API_KEY'),
    'openai': ('OpenAI', 'gpt-6.2-sol', 'https://api.openai.com/v1', 'OPENAI_API_KEY'),
    'xai': ('xAI Grok', 'grok-4.7', 'https://api.x.ai/v1', 'XAI_API_KEY'),
    'mistral': ('Mistral', 'mistral-large-4-0', 'https://api.mistral.ai/v1', 'MISTRAL_API_KEY'),
    'groq': ('Groq (open models)', 'qwen/qwen3.8-27b', 'https://api.groq.com/openai/v1', 'GROQ_API_KEY'),
    'together': ('Together AI (open models)', 'Qwen/Qwen3.5-9B', 'https://api.together.ai/v1', 'TOGETHER_API_KEY'),
    'huggingface': ('Hugging Face (open models)', 'Qwen/Qwen3.8-27B', 'https://router.huggingface.co/v1', 'HF_TOKEN'),
    'openrouter': ('OpenRouter (any model)', None, 'https://openrouter.ai/api/v1', 'OPENROUTER_API_KEY'),
    'ollama': ('Ollama (on this computer)', 'qwen3-vl:8b', 'http://localhost:11434/v1', None),
}


def key_of(kind):
    """the key for a provider, from the environment (.env); Ollama needs none"""
    env = PROVIDERS[kind][3]
    return os.environ.get(env) if env else 'ollama'


def available():
    """the providers that can be used right now: those whose key is in the environment, and Ollama"""
    return [k for k in PROVIDERS if key_of(k)]

STYLE = """You are drawing ONE motif from this shirt's print as a cute (kawaii) cartoon. It will be 3D printed as flat
colour inlays on a coat hanger whose arms are 36 mm wide, so the motif is about %(lo)d-%(hi)d mm across and every line,
gap and detail must be at least 1.2 mm wide. Think in millimetres.

The motif: %(subject)s
Colours (use exactly these hex values; the first is the background, leave it empty): %(colours)s

SVG rules:
- <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 W H">, W and H in mm (1 unit = 1 mm), W and H at most %(hi)d.
- Simple shapes only: circle, ellipse, rect (rx allowed), polygon, path (M L H V C Q A Z), optional <g transform>.
  Strokes are fine: stroke-width at least 1.2, stroke-linecap="round", stroke-linejoin="round". No gradients, opacity,
  filters, text, images, masks or clip paths. Later shapes cover earlier ones.
- Kawaii proportions: a big head (about half the height), a small body, a simple pose. Keep the shirt motif's
  character, pose and colours.
- Make the features that say what it is big and clear. For example a raccoon: pointed ears, ONE dark mask band across
  both eyes, light eyebrow marks, a light muzzle with a dark nose, dark paws, a ringed tail. A zebra: a long horse head
  with a dark snout, a mane, 5-6 wide round-ended stripes, banded legs, a tail tuft.
- Outline: figures without stripes get a 1.2 mm dark outline around each main shape (sticker style). Striped figures
  get no outline; the stripes define them.
- Eyes are solid dots of at least 2 mm that contrast with what is around them.
- No slivers: shapes either overlap properly or leave at least 1.2 mm between them.

Reply with JSON only: {"critique": "...", "svg": "<svg ...>...</svg>", "done": false}. In round 1, "critique" says what
you are aiming for."""

ROUND = """Round %(k)d. This picture shows how your SVG prints: left, the motif enlarged, with anything too thin to print
in RED (it gets removed); right, the motifs on the hanger at real size. %(thin).0f%% is too thin; %(placed)d fit on the
hanger.%(note)s
Be critical, like an illustrator coaching a junior: at a glance, does it clearly read as the shirt's motif, in a cute
cartoon style? Name the biggest problems in "critique", then send the complete corrected SVG. Fix the red areas. Set
"done" to true only if you would not change anything."""

SCHEMA = {'type': 'OBJECT', 'properties': {'critique': {'type': 'STRING'}, 'svg': {'type': 'STRING'}, 'done': {'type': 'BOOLEAN'}},
          'required': ['critique', 'svg', 'done'], 'propertyOrdering': ['critique', 'svg', 'done']}


# ---------- providers: turns are [{'role': 'user'|'model', 'parts': [str | PIL.Image]}] -> reply text ----------

def _png(img):
    b = io.BytesIO(); img.convert('RGB').save(b, 'PNG'); return b.getvalue()


def _jpeg(img):
    b = io.BytesIO(); img.convert('RGB').save(b, 'JPEG', quality=88); return b.getvalue()


def _scrub(msg, key):
    """an error message that can be shown or saved: never with the key in it"""
    msg = str(msg)
    return msg.replace(key, '(key)') if key else msg


class Gemini:
    def __init__(self, key=None, model=None):
        self.key = key or os.environ.get('GEMINI_API_KEY'); self.model = model or os.environ.get('COACH_GEMINI_MODEL') or GEMINI_COACH_MODEL
        backups = os.environ.get('COACH_GEMINI_BACKUPS')
        self.backups = [m.strip() for m in backups.split(',') if m.strip()] if backups is not None else GEMINI_COACH_BACKUPS
        self.name = 'Gemini ' + self.model

    def chat(self, turns, schema=None):
        import requests
        contents = []
        for t in turns:
            parts = []
            for p in t['parts']:
                if isinstance(p, str): parts.append({'text': p})
                else: parts.append({'inline_data': {'mime_type': 'image/png', 'data': base64.b64encode(_png(p)).decode()}})
            contents.append({'role': 'user' if t['role'] == 'user' else 'model', 'parts': parts})
        body = {'contents': contents, 'generationConfig': {'responseMimeType': 'application/json', 'responseSchema': schema or SCHEMA,
                                                           'temperature': 0.5}}
        import time
        r, silent = None, ''
        for model in [self.model] + [m for m in self.backups if m != self.model]:
            for wait in (0, 4):                                  # 503 "high demand" is sometimes brief
                time.sleep(wait)
                try:
                    r = requests.post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent', json=body,
                                      timeout=150, headers={'x-goog-api-key': self.key})
                except requests.exceptions.RequestException as e:
                    r, silent = None, type(e).__name__; break    # no answer at all: do not wait for this model again
                if r.status_code != 503: break
            if r is not None and r.status_code not in (503, 429): break      # busy, out of quota or silent: the next model
        if r is None: raise RuntimeError('Gemini did not answer (%s)' % silent)
        if r.status_code != 200:
            try: msg = r.json()['error']['message']
            except Exception: msg = r.text
            raise RuntimeError('Gemini %d: %s' % (r.status_code, _scrub(msg, self.key)[:300]))
        self.model = model; self.name = 'Gemini ' + model        # later rounds start with the model that answered
        return r.json()['candidates'][0]['content']['parts'][0]['text']


class Claude:
    def __init__(self, key=None, model=None):
        self.key = key or os.environ.get('ANTHROPIC_API_KEY'); self.model = model or os.environ.get('COACH_CLAUDE_MODEL') or CLAUDE_MODEL
        self.name = 'Claude ' + self.model

    def chat(self, turns, schema=None):
        import anthropic
        client = anthropic.Anthropic(api_key=self.key)
        msgs = []
        for t in turns:
            blocks = []
            for p in t['parts']:
                if isinstance(p, str): blocks.append({'type': 'text', 'text': p})
                else: blocks.append({'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': base64.b64encode(_png(p)).decode()}})
            msgs.append({'role': 'user' if t['role'] == 'user' else 'assistant', 'content': blocks})
        # server-side fallback: if a request is declined, the API reruns it on another model inside the same call
        resp = client.beta.messages.create(model=self.model, max_tokens=16000, messages=msgs, thinking={'type': 'adaptive'},
                                           output_config={'effort': 'medium'}, betas=['server-side-fallback-2026-07-01'],
                                           fallbacks='default')
        if resp.stop_reason == 'refusal': raise RuntimeError('Claude declined this request')
        return ''.join(b.text for b in resp.content if b.type == 'text')


class OpenAIStyle:
    """the chat-completions API that OpenAI, xAI (Grok) and OpenRouter all speak"""
    def __init__(self, label, base, key, model):
        if not key: raise RuntimeError('%s needs an API key' % label)
        if not model: raise RuntimeError('%s needs a model name' % label)
        self.base, self.key, self.model, self.name = base.rstrip('/'), key, model, '%s %s' % (label, model)

    def chat(self, turns, schema=None):
        import requests
        msgs = []
        for t in turns:
            if t['role'] != 'user':                              # the model's own earlier answer: plain text
                msgs.append({'role': 'assistant', 'content': ''.join(p for p in t['parts'] if isinstance(p, str))}); continue
            content = []
            for p in t['parts']:
                if isinstance(p, str): content.append({'type': 'text', 'text': p})
                else: content.append({'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + base64.b64encode(_png(p)).decode()}})
            msgs.append({'role': 'user', 'content': content})
        body = {'model': self.model, 'messages': msgs, 'response_format': {'type': 'json_object'}}
        for attempt in (1, 2):
            r = requests.post(self.base + '/chat/completions', timeout=300, headers={'Authorization': 'Bearer ' + self.key}, json=body)
            if r.status_code != 400 or 'response_format' not in body: break
            del body['response_format']                          # this model has no JSON mode: the prompt asks for JSON anyway
        if r.status_code != 200:
            try: msg = r.json()['error']['message']
            except Exception: msg = r.text
            raise RuntimeError('%s %d: %s' % (self.name, r.status_code, _scrub(msg, self.key)[:300]))
        try: return r.json()['choices'][0]['message']['content']
        except Exception: raise RuntimeError('%s returned no answer' % self.name)


def provider(kind=None, key=None, model=None):
    kind = (kind or os.environ.get('COACH_PROVIDER') or 'gemini').lower()      # the default is the free one, never a paid key
    if kind not in PROVIDERS: raise RuntimeError('unknown AI provider: %s' % kind)
    label, default, base, env = PROVIDERS[kind]
    key = key or key_of(kind)
    if not key: raise RuntimeError('%s needs its key: add %s to the .env file' % (label, env))
    if kind == 'ollama': base = os.environ.get('OLLAMA_BASE_URL') or base
    if base: return OpenAIStyle(label, base, key, model or default)
    return Claude(key, model) if kind == 'claude' else Gemini(key, model)


# ---------- the loop ----------

def _reply(text):
    """the model's JSON, tolerant of code fences and chatter around it"""
    text = re.sub(r'^```(?:json)?|```$', '', text.strip(), flags=re.M).strip()
    try: return json.loads(text)
    except Exception: pass
    m = re.search(r'\{.*\}', text, re.S)
    if m:
        try: return json.loads(m.group(0))
        except Exception: pass
    m = re.search(r'<svg\b.*?</svg>', text, re.S)
    if m: return {'svg': m.group(0), 'critique': '', 'done': False}
    raise ValueError('the reply had no SVG')


def _size(svg):
    vb = re.search(r'viewBox\s*=\s*["\']([^"\']+)["\']', svg)
    if not vb: raise ValueError('the SVG has no viewBox')
    vals = [float(v) for v in re.split(r'[\s,]+', vb.group(1).strip())]
    return vals[2], vals[3]


def assess(svg, palette, F, gap=5.0, hi=26.0):
    """-> (tile at [gap/2 ...], w, h, thin fraction, placed, picture for the model)"""
    w, h = _size(svg)
    k = min(1.0, hi/max(w, h))                                  # too big for an arm: draw it smaller
    t = tilemod.parse(svg, (w*k, h*k), palette)
    w, h = w*k, h*k
    thin = {c: g.difference(core.opening(g, tilemod.MIN_W/2 - 0.05)) for c, g in t.items()}
    frac = sum(g.area for g in thin.values())/max(sum(g.area for g in t.values()), 1e-9)
    clean = {c: translate(core.clean(g, patterns.CLEAN_W, 0.4), gap/2, gap/2) for c, g in t.items()}
    clean = {c: g for c, g in clean.items() if not g.is_empty}
    lay, notes = patterns.layout(clean, w + gap, h + gap, 'motif', F, single=True)
    # picture: the motif at 24 px/mm with red where too thin, beside a hanger preview
    s = 24; W, H = int(w*s) + 2*s, int(h*s) + 2*s
    big = Image.new('RGB', (W, H), palette[0])
    tf = lambda pts: [((x + 1)*s, H - (y + 1)*s) for x, y in pts]
    for c, g in t.items(): render._fill(big, g, c, tf)
    for c, g in thin.items(): render._fill(big, g, '#ff2020', tf)
    import pipeline
    B, _ = pipeline.geometry()
    with tempfile.TemporaryDirectory() as td:        # a scratch file of its own: no fixed folder needed, no clash between runs
        with Image.open(render.preview(lay, palette, B, os.path.join(td, 'hanger.png'))) as im: hanger = im.convert('RGB')
    hanger = hanger.crop((0, 0, hanger.width, hanger.height//2))   # front only
    hanger = hanger.resize((int(hanger.width*H/hanger.height), H))
    pic = Image.new('RGB', (big.width + hanger.width + 20, H), 'white'); pic.paste(big, (0, 0)); pic.paste(hanger, (big.width + 20, 0))
    return clean, w + gap, h + gap, frac, notes['motifs_placed'], pic


def run(photo, palette, names, subject, F, prov, rounds=ROUNDS, note=None, start_svg=None, lo=18, hi=26, log=None):
    """photo: PIL. palette/names: base first. start_svg: continue from an earlier drawing (with a coaching note).
    -> dict(svg, tile, w, h, thin, placed, critique, history, provider, picture)"""
    small = photo.copy(); small.thumbnail((1024, 1024))
    colours = ', '.join('%s (%s)' % (c, n) for c, n in zip(palette, names))
    first = STYLE % {'lo': lo, 'hi': hi, 'subject': subject, 'colours': colours}
    if note and not start_svg: first += chr(10) + 'The user asks: ' + note
    turns = [{'role': 'user', 'parts': [first, small]}]
    if start_svg:
        turns.append({'role': 'model', 'parts': [json.dumps({'critique': 'my earlier drawing', 'svg': start_svg, 'done': False})]})
    history, best = [], None
    for k in range(1, rounds + 1):
        if k == 1 and start_svg:
            svg, critique, done = start_svg, 'the earlier drawing', False
        else:
            text = prov.chat(turns)
            try:
                rep = _reply(text)
            except ValueError as e:
                turns += [{'role': 'model', 'parts': [text]}, {'role': 'user', 'parts': ['%s. Reply with the JSON, including the full SVG.' % e]}]
                history.append({'round': k, 'error': str(e)}); continue
            svg, critique, done = rep.get('svg') or '', rep.get('critique', ''), bool(rep.get('done'))
            turns.append({'role': 'model', 'parts': [json.dumps({'critique': critique, 'svg': svg, 'done': done})]})
        try:
            t, w, h, thin, placed, pic = assess(svg, palette, F, hi=hi)
        except Exception as e:
            turns.append({'role': 'user', 'parts': ['That SVG could not be used: %s. Send the complete corrected JSON.' % str(e)[:200]]})
            history.append({'round': k, 'critique': critique, 'error': str(e)[:200]}); continue
        rec = {'round': k, 'critique': critique, 'thin': round(thin, 3), 'placed': placed, 'svg': svg, 'picture': pic}
        history.append(rec)
        if log: log(rec)
        # keep the latest drawing unless it got clearly less printable than the best so far
        if best is None or thin <= max(0.08, best['thin'] + 0.02):
            best = dict(rec, tile=t, w=w, h=h)
        if done and thin <= 0.08: break
        if k < rounds:
            ask = (chr(10) + 'The user asks: ' + note) if note and start_svg and k == 1 else ''
            turns.append({'role': 'user', 'parts': [ROUND % {'k': k + 1, 'thin': 100*thin, 'placed': placed, 'note': ask}, pic]})
    if best is None:
        raise RuntimeError('the drawing coach produced no usable motif: %s' % (history[-1].get('error') if history else 'no reply'))
    best['history'] = [{x: r[x] for x in r if x not in ('picture', 'svg')} for r in history]
    best['provider'] = prov.name
    return best
