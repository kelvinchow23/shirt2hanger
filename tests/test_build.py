"""The pattern paths work end to end without the AI: SVG tiles parse and get checked, drawings get traced, both kinds
lay out on the real hanger parts, pass the build checks, and look the same front and back where the hanger has both
faces. The AI and the image model are faked with fixed answers.    uv run pytest"""
import io, os, sys, json, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from PIL import Image, ImageDraw
from shapely.ops import unary_union
import core, patterns, tile as tilemod, vision, draw, pipeline

PLAID = {'kind': 'continuous', 'base_colour': '#5a2a4a', 'colours': ['#e07020', '#d0a020', '#a0c0e0'], 'tile_mm': [30, 30],
         'colour_names': ['plum', 'orange', 'gold', 'pale blue'], 'summary': 'test plaid',
         'svg': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 30">'
                '<rect x="0" y="9" width="30" height="5" fill="#e07020"/><rect x="0" y="15" width="30" height="2" fill="#a0c0e0"/>'
                '<rect x="9" y="0" width="5" height="30" fill="#e07020"/><rect x="15" y="0" width="2" height="30" fill="#a0c0e0"/>'
                '<path d="M0 25 H30 V27 H0 Z" fill="#d0a020"/></svg>'}
CAT_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 20"><g transform="translate(12 10)">'
           '<circle r="6" fill="#f0e0c0"/><polygon points="-6,-2 -5,-9 -1,-5" fill="#f0e0c0"/><polygon points="6,-2 5,-9 1,-5" fill="#f0e0c0"/>'
           '<circle cx="-2.4" cy="-1" r="1.1" fill="#203040"/><circle cx="2.4" cy="-1" r="1.1" fill="#203040"/>'
           '<ellipse cx="0" cy="2.5" rx="1.6" ry="1.2" fill="#e08030"/></g></svg>')
CAT_PAL = ['#203040', '#f0e0c0', '#e08030']
MOTIF = {'kind': 'motif', 'base_colour': '#8fb3c8', 'colours': ['#f4efe6', '#26303a'], 'colour_names': ['pale blue', 'cream', 'charcoal'],
         'summary': 'test motif', 'motif_subject': 'a striped blob', 'motif_size_mm': 24, 'motif_gap_mm': 5}


def fake_drawing():
    """what the image model might return: a cream blob with thick charcoal stripes, a hairline and a speck"""
    im = Image.new('RGB', (600, 600), '#c9e4f0'); d = ImageDraw.Draw(im)
    d.ellipse([100, 150, 500, 450], fill='#fbf6e4')
    for x in (180, 280, 380): d.rectangle([x, 160, x + 40, 440], fill='#1e1e1e')
    d.line([120, 300, 480, 300], fill='#1e1e1e', width=2)                 # too thin to print at 24 mm
    d.rectangle([20, 20, 24, 24], fill='#1e1e1e')                          # a speck
    return im


@pytest.fixture(scope='module')
def geo():
    return pipeline.geometry()


def seen(lay, side):
    """all inlay colour on one face, open pose, as seen by someone looking at that face"""
    gs = [core.to_open(p, g) for p in core.PARTS for g in lay[p][side].values()]
    u = unary_union(gs) if gs else unary_union([])
    return u if side == 'top' else core.mirror(u)


def test_svg_holes_and_painter_order():
    t = tilemod.parse(CAT_SVG, (24, 20), CAT_PAL)
    assert set(t) == {'#f0e0c0', '#e08030'}                                 # base-coloured eyes are not a layer
    assert t['#f0e0c0'].interiors or hasattr(t['#f0e0c0'], 'geoms'), 'base-coloured eyes should cut holes'


def test_seam_check():
    bad = dict(PLAID, svg='<svg viewBox="0 0 30 30"><rect x="0" y="9" width="20" height="5" fill="#e07020"/></svg>')
    assert any('seamless' in p for p in vision.interpret_svg(bad, 4)[4])
    pane = dict(PLAID, svg='<svg viewBox="0 0 18 18"><rect x="0" y="0" width="2" height="18" fill="#e07020"/>'
                           '<rect x="0" y="0" width="18" height="2" fill="#e07020"/></svg>', tile_mm=[18, 18])
    assert not vision.interpret_svg(pane, 4)[4], 'lines along the tile edge are seamless'
    even = dict(PLAID, tile_mm=[40, 40], svg='<svg viewBox="0 0 40 40">' + ''.join(
        '<rect x="0" y="%d" width="40" height="4" fill="%s"/><rect x="%d" y="0" width="4" height="40" fill="%s"/>' % (k, c, k, c)
        for k, c in ((0, '#e07020'), (10, '#d0a020'), (20, '#a0c0e0'), (30, '#e07020'))) + '</svg>')
    assert not vision.interpret_svg(even, 4)[4], 'a band along the edge, crossed by other stripes, is seamless'
    step = dict(PLAID, svg='<svg viewBox="0 0 30 30"><rect x="9" y="0" width="5" height="30" fill="#e07020"/>'
                           '<rect x="20" y="0" width="5" height="16" fill="#d0a020"/></svg>')
    assert any('seamless' in p for p in vision.interpret_svg(step, 4)[4]), 'a stripe that stops inside the tile is cut off at the edge'


def test_trace_drawing():
    t, w, h, info, pal = tilemod.from_raster(fake_drawing(), ['#8fb3c8', '#f4efe6', '#26303a'], 24, 5)
    assert set(t) == {'#f4efe6', '#26303a'}
    stripes = t['#26303a']; n = len(stripes.geoms) if hasattr(stripes, 'geoms') else 1
    assert n == 3, 'three thick stripes survive, the hairline and the speck do not (got %d pieces)' % n
    assert abs(max(info['motif_mm']) - 24) < 0.5
    assert not tilemod.check(t, w, h, 'motif')[0]


@pytest.mark.parametrize('kind', ['continuous', 'motif'])
def test_tile_builds(kind, geo, tmp_path):
    B, F = geo
    if kind == 'continuous':
        pal, t, w, h, probs, info = vision.interpret_svg(PLAID, 4)
    else:
        pal, t, (w, h) = CAT_PAL, tilemod.parse(CAT_SVG, (24, 20), CAT_PAL), (24, 20)
    lay, notes = patterns.layout(t, w, h, kind, F)
    rep = core.build('shirt', lay, ['base'] + pal[1:], B, str(tmp_path))
    assert rep['checks']['ok'], rep['checks']
    with zipfile.ZipFile(tmp_path / 'hanger-good-v2_shirt.3mf') as z:
        assert {'3D/3dmodel.model', 'Metadata/model_settings.config'} <= set(z.namelist())
    front, back = seen(lay, 'top'), seen(lay, 'bot')
    assert front.area > 0.08*F.front.area, 'pattern covers too little of the front'
    diff = front.symmetric_difference(back).intersection(F.both.buffer(-1.0))
    assert diff.area < 0.02*front.area, 'front and back differ by %.0f mm2' % diff.area
    if kind == 'continuous':                                # no blank hook or joints
        for p in core.PARTS: assert lay[p]['top'] and lay[p]['bot'], '%s has a blank face' % p
    else:
        assert notes['motifs_placed'] >= 10


def _photo():
    buf = io.BytesIO(); Image.new('RGB', (64, 64), '#5a2a4a').save(buf, 'JPEG'); return buf.getvalue()


def test_pipeline_retries_a_bad_tile(monkeypatch, tmp_path):
    answers = iter([json.dumps(dict(PLAID, svg='<svg viewBox="0 0 30 30"><rect x="0" y="9" width="20" height="5" fill="#e07020"/></svg>')),
                    json.dumps(PLAID)])
    monkeypatch.setattr(vision, '_post', lambda contents: next(answers))
    monkeypatch.setattr(pipeline, 'OUT', str(tmp_path))
    res = pipeline.make(_photo(), name='fake')
    assert res['ok'], res['message']
    a = res['spec']['attempts']
    assert len(a) == 2 and a[0]['problems'] and not a[1]['problems']
    assert os.path.exists(res['file']) and os.path.exists(res['preview']) and os.path.exists(res['tile'])


def test_pipeline_motif(monkeypatch, tmp_path):
    monkeypatch.setattr(vision, '_post', lambda contents: json.dumps(MOTIF))
    monkeypatch.setattr(draw, 'motif', lambda subject, names, bg, seed=7, size=768: (fake_drawing(), 'prompt', 0.1))
    monkeypatch.setattr(pipeline, 'OUT', str(tmp_path))
    res = pipeline.make(_photo(), name='fake_motif')
    assert res['ok'], res['message']
    assert os.path.exists(res['drawing']) and res['spec']['layout']['motifs_placed'] >= 4


# ---------- the drawing-coach loop, with a faked model ----------

ROUGH = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20"><circle cx="10" cy="10" r="8" fill="#f4efe6" '
         'stroke="#223246" stroke-width="0.4"/><path d="M 6 6 L 14 14" stroke="#223246" stroke-width="0.5"/></svg>')
FIXED = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20"><circle cx="10" cy="10" r="8" fill="#f4efe6" '
         'stroke="#223246" stroke-width="1.2"/><path d="M 6 6 L 14 14" stroke="#223246" stroke-width="1.6" stroke-linecap="round"/>'
         '<circle cx="7" cy="12" r="1.2" fill="#223246"/></svg>')


class FakeCoach:
    name = 'fake coach'
    def __init__(self): self.calls = []
    def chat(self, turns, schema=None):
        if schema is vision.SCHEMA: self.read = getattr(self, 'read', 0) + 1; return json.dumps(MOTIF)   # reading the photo
        self.calls.append(turns)
        n = len(self.calls)
        return json.dumps({'critique': 'round %d' % n, 'svg': ROUGH if n == 1 else FIXED, 'done': n >= 2})


def test_coach_loop_redraws_until_printable(geo, tmp_path):
    import coach
    B, F = geo
    fake = FakeCoach()
    res = coach.run(Image.new('RGB', (64, 64), '#9eb4c5'), ['#9eb4c5', '#f4efe6', '#223246'], ['blue', 'cream', 'navy'],
                    'a test badge', F, fake, rounds=3)
    assert len(fake.calls) == 2, 'stops once the model is done and the drawing prints'
    assert res['history'][0]['thin'] > 0.05 and res['thin'] < 0.05, 'round 1 too thin, round 2 fixed'
    second = fake.calls[1]
    assert any(not isinstance(p, str) for t in second[1:] for p in t['parts']), 'round 2 sees a picture of round 1'
    lay, notes = patterns.layout(res['tile'], res['w'], res['h'], 'motif', F, single=True)
    assert notes['motifs_placed'] >= 4 and core.build('t', lay, ['base', '#f4efe6', '#223246'], B, str(tmp_path))['checks']['ok']


def test_pipeline_coach_keeps_keys_out_of_files(monkeypatch, tmp_path):
    import coach
    fake = FakeCoach()
    monkeypatch.setattr(vision, '_post', lambda contents: pytest.fail('a chosen provider must not use the default Gemini reading'))
    monkeypatch.setattr(coach, 'provider', lambda kind=None, key=None, model=None: fake)
    monkeypatch.setattr(draw, 'motif', lambda *a, **k: pytest.fail('the coach failed and the pipeline fell back to the image model'))
    monkeypatch.setattr(pipeline, 'OUT', str(tmp_path))
    res = pipeline.make(_photo(), name='coach', coach_cfg={'provider': 'claude', 'key': 'sk-test-SECRET', 'rounds': 3})
    assert res['ok'], res['message']
    assert 'coached' in res['spec']['tile_checks']['route']
    assert fake.read == 1 and res['spec']['source'].startswith('fake coach'), 'the chosen provider also reads the photo'
    assert os.path.exists(os.path.join(res['outdir'], 'round_1.png')) and os.path.exists(os.path.join(res['outdir'], 'round_2.png'))
    for f in os.listdir(res['outdir']):
        p = os.path.join(res['outdir'], f)
        if f.endswith(('.json', '.svg')): assert 'SECRET' not in open(p, encoding='utf-8').read(), f


def test_daily_limits(monkeypatch):
    """one visitor gets PER_VISITOR runs a day, everyone together PER_DAY, counted by the first forwarded address"""
    import types, app
    monkeypatch.setattr(app, '_COUNTS', {}); monkeypatch.setattr(app, 'PER_VISITOR', 2); monkeypatch.setattr(app, 'PER_DAY', 3)
    req = lambda ip: types.SimpleNamespace(headers={'x-forwarded-for': ip + ', 10.0.0.1'}, client=types.SimpleNamespace(host='10.0.0.1'))
    app._take_run(req('1.1.1.1')); app._take_run(req('1.1.1.1'))
    with pytest.raises(app.Refused): app._take_run(req('1.1.1.1'))
    app._take_run(req('2.2.2.2'))
    with pytest.raises(app.Refused): app._take_run(req('3.3.3.3'))


def test_coach_switches_model_when_gemini_is_busy(monkeypatch):
    """a 503 "high demand" on the first model moves on to the backup, and later rounds stay on the one that answered"""
    import types, coach, requests
    asked = []
    def post(url, **kw):
        model = url.split('/models/')[1].split(':')[0]; asked.append(model)
        busy = model == 'gemini-flash-latest'
        return types.SimpleNamespace(status_code=503 if busy else 200, text='busy',
                                     json=lambda: {'error': {'message': 'high demand'}} if busy else
                                     {'candidates': [{'content': {'parts': [{'text': '{"critique": "", "svg": "<svg/>", "done": true}'}]}}]})
    monkeypatch.setattr(requests, 'post', post); monkeypatch.setattr('time.sleep', lambda s: None)
    monkeypatch.delenv('COACH_GEMINI_MODEL', raising=False); monkeypatch.delenv('COACH_GEMINI_BACKUPS', raising=False)
    g = coach.Gemini(key='test')
    assert json.loads(g.chat([{'role': 'user', 'parts': ['draw']}]))['done']
    assert asked == ['gemini-flash-latest', 'gemini-flash-latest', 'gemini-3.5-flash'] and g.name == 'Gemini gemini-3.5-flash'
    g.chat([{'role': 'user', 'parts': ['again']}])
    assert asked[3:] == ['gemini-3.5-flash']


def test_openai_style_provider(monkeypatch):
    """the adapter shared by OpenAI, xAI, Mistral, Groq, Together, Hugging Face, OpenRouter and Ollama: pictures go as
    data URLs, a model without JSON mode gets a second try without it, and an error never carries the key"""
    import types, coach, requests
    sent = []
    def post(url, **kw):
        sent.append((url, kw))
        if 'response_format' in kw['json']:
            return types.SimpleNamespace(status_code=400, text='', json=lambda: {'error': {'message': 'response_format is not supported'}})
        return types.SimpleNamespace(status_code=200, text='', json=lambda: {'choices': [{'message': {'content': '{"ok": true}'}}]})
    monkeypatch.setattr(requests, 'post', post); monkeypatch.setenv('GROQ_API_KEY', 'gsk-SECRET')
    g = coach.provider('groq')
    assert g.name == 'Groq (open models) qwen/qwen3.8-27b'
    turns = [{'role': 'user', 'parts': ['draw', Image.new('RGB', (8, 8), '#ff0000')]}, {'role': 'model', 'parts': ['{"svg": ""}']},
             {'role': 'user', 'parts': ['again']}]
    assert json.loads(g.chat(turns)) == {'ok': True}
    assert [u for u, _ in sent] == ['https://api.groq.com/openai/v1/chat/completions']*2 and 'response_format' not in sent[1][1]['json']
    msgs = sent[1][1]['json']['messages']
    assert msgs[0]['content'][1]['image_url']['url'].startswith('data:image/png;base64,') and msgs[1] == {'role': 'assistant', 'content': '{"svg": ""}'}
    assert sent[0][1]['headers'] == {'Authorization': 'Bearer gsk-SECRET'}
    monkeypatch.setattr(requests, 'post', lambda url, **kw: types.SimpleNamespace(
        status_code=401, text='', json=lambda: {'error': {'message': 'bad key gsk-SECRET'}}))
    with pytest.raises(RuntimeError) as e: g.chat(turns)
    assert 'SECRET' not in str(e.value) and '401' in str(e.value)


def test_provider_keys_come_from_the_environment(monkeypatch):
    """keys are read from .env variables, never from the page; a public server ignores a provider choice"""
    import app, coach
    for kind, (label, default, base, env) in coach.PROVIDERS.items():
        if env: monkeypatch.delenv(env, raising=False)
    assert coach.available() == ['ollama']
    with pytest.raises(RuntimeError, match='OPENAI_API_KEY'): coach.provider('openai')
    with pytest.raises(RuntimeError, match='unknown'): coach.provider('nonsense')
    monkeypatch.setenv('OPENROUTER_API_KEY', 'k')
    with pytest.raises(RuntimeError, match='model name'): coach.provider('openrouter')
    assert coach.provider('openrouter', model='meta/some-model').name == 'OpenRouter (any model) meta/some-model'
    monkeypatch.setattr(app, 'HOSTED', False)
    assert app._cfg('openrouter', ' meta/some-model ', 3, '') == {'provider': 'openrouter', 'model': 'meta/some-model', 'rounds': 3, 'note': None}
    with pytest.raises(app.Refused, match='OPENAI_API_KEY'): app._admit(app._cfg('openai', '', 3, ''), None)
    monkeypatch.setattr(app, 'HOSTED', True)
    assert app._cfg('openrouter', 'meta/some-model', 3, '')['provider'] is None


def test_reading_switches_model_when_gemini_is_busy(monkeypatch):
    """the photo reading also moves on to a backup model on 503, 429 or no answer"""
    import types, requests
    asked = []
    def post(url, **kw):
        m = url.split('/models/')[1].split(':')[0]; asked.append(m)
        if m == 'gemini-flash-lite-latest': raise requests.exceptions.ReadTimeout('silent')
        if m == 'gemini-3.5-flash-lite': return types.SimpleNamespace(status_code=503, text='busy', json=lambda: {'error': {'message': 'high demand'}})
        return types.SimpleNamespace(status_code=200, text='', json=lambda: {'candidates': [{'content': {'parts': [{'text': '{"kind": "motif"}'}]}}]})
    monkeypatch.setattr(vision.requests, 'post', post); monkeypatch.setenv('GEMINI_API_KEY', 'k')
    monkeypatch.delenv('GEMINI_MODEL', raising=False); monkeypatch.delenv('GEMINI_BACKUPS', raising=False)
    assert json.loads(vision._post([])) == {'kind': 'motif'}
    assert asked == ['gemini-flash-lite-latest', 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite']


def test_change_a_tile_from_a_note_and_show_it_in_my_colours(monkeypatch, tmp_path):
    """ "even stripes": the AI gets the photo, its earlier tile and the note, and the new tile is built; then the same
    hanger is shown in other colours without another AI call or a new file"""
    import app
    even = dict(PLAID, tile_mm=[40, 40], svg='<svg viewBox="0 0 40 40">' + ''.join(
        '<rect x="0" y="%d" width="40" height="4" fill="%s"/><rect x="%d" y="0" width="4" height="40" fill="%s"/>' % (k, c, k, c)
        for k, c in ((0, '#e07020'), (10, '#d0a020'), (20, '#a0c0e0'), (30, '#e07020'))) + '</svg>')
    asked = []
    def post(contents): asked.append(contents); return json.dumps(even)
    monkeypatch.setattr(vision, '_post', post); monkeypatch.setattr(pipeline, 'OUT', str(tmp_path))
    keep = {k: PLAID[k] for k in ('summary', 'kind', 'base_colour', 'colours', 'colour_names', 'tile_mm')}
    res = pipeline.make(_photo(), name='changed', coach_cfg={'start_svg': PLAID['svg'], 'spec': keep, 'note': 'even stripes'})
    assert res['ok'], res['message']
    assert len(asked) == 1 and len(asked[0]) == 3, 'one request: the photo, the earlier answer, the change'
    assert json.loads(asked[0][1]['parts'][0]['text'])['svg'] == PLAID['svg'] and 'even stripes' in asked[0][2]['parts'][0]['text']
    assert res['spec']['tile_used_mm'] == [40.0, 40.0] and res['spec']['svg'] == even['svg']
    shown, keep = app._show(res, 'job1')
    assert keep['svg'] == even['svg'] and keep['spec']['tile_mm'] == [40, 40], 'kept on the server for the next change'
    assert shown['can_redraw'] and shown['file'] == '/files/job1/' + os.path.basename(res['file']) and shown['file'].endswith('.3mf')
    assert 'svg' not in json.dumps(shown) and str(tmp_path) not in json.dumps(shown), 'the page gets addresses, not server paths'
    before = open(res['file'], 'rb').read()
    path, pal = pipeline.recolour(res['outdir'], ['#000000', 'rgb(255, 255, 255)'])
    assert os.path.exists(path) and path != res['preview'] and pal == ['#000000', '#ffffff'] + res['spec']['palette'][2:]
    assert open(res['file'], 'rb').read() == before, 'the 3MF is untouched: it holds no colours'
    monkeypatch.setitem(app.JOBS, 'job1', {'keep': keep, 'outdir': res['outdir']})
    again = app.recolour('job1', ['#000000', '#ffffff'])
    assert again['palette'][:2] == ['#000000', '#ffffff'] and again['preview'].startswith('/files/job1/preview_')
    with pytest.raises(app.Refused): app.recolour('nobody', ['#000000'])


def test_the_page_makes_a_hanger_through_the_server(monkeypatch, tmp_path):
    """what the page does: send a photo, ask how far the run is until it is done, fetch the picture and the 3MF
    (and nothing else of the run), ask for a change"""
    import time, app
    from fastapi.testclient import TestClient
    monkeypatch.setattr(vision, '_post', lambda contents: json.dumps(PLAID)); monkeypatch.setattr(vision, 'has_key', lambda: True)
    monkeypatch.setattr(pipeline, 'OUT', str(tmp_path)); monkeypatch.setattr(app, 'HOSTED', True)
    monkeypatch.setattr(app, '_COUNTS', {}); monkeypatch.setattr(app, 'PER_VISITOR', 2); monkeypatch.setattr(app, 'PER_DAY', 0)
    web = TestClient(app.app)
    page = web.get('/').text
    assert 'Take a photo of your shirt' in page and '"hosted": true' in page and '"providers": []' in page and 'gradio' not in page.lower()
    assert web.post('/api/make', files={'photo': ('notes.txt', b'hello', 'text/plain')}).status_code == 400
    sent = web.post('/api/make', files={'photo': ('shirt.jpg', _photo(), 'image/jpeg')}, data={'colours': '4', 'provider': 'openai'})
    assert sent.status_code == 200, sent.text
    job = sent.json()['job']
    for _ in range(600):
        state = web.get('/api/job/' + job).json()
        if state['status'] in ('done', 'failed'): break
        time.sleep(0.2)
    assert state['status'] == 'done', state
    r = state['result']
    assert r['ok'] and r['file'].endswith('.3mf') and len(r['palette']) == 4 and r['can_redraw']
    got = web.get(r['file'])
    assert got.status_code == 200 and got.content[:2] == b'PK' and 'attachment' in got.headers['content-disposition']
    assert web.get(r['preview']).headers['content-type'] == 'image/png'
    for name in ('photo.jpg', 'spec.json', 'layout.pkl', '..%2Fapp.py'):
        assert web.get('/files/%s/%s' % (job, name)).status_code == 404, name
    assert web.get('/files/nobody/preview.png').status_code == 404 and web.get('/api/job/nobody').status_code == 400
    assert web.post('/api/job/%s/recolour' % job, json={'colours': ['#000000']}).json()['palette'][0] == '#000000'
    assert 'what to change' in web.post('/api/redraw', json={'job': job, 'note': ' '}).json()['error']
    changed = web.post('/api/redraw', json={'job': job, 'note': 'even stripes'})
    assert changed.status_code == 200 and changed.json()['job'] != job
    assert 'limit per person' in web.post('/api/redraw', json={'job': job, 'note': 'navy base'}).json()['error'], 'a change counts as a run'
    for _ in range(600):                                         # let the change finish before the folder is removed
        if web.get('/api/job/' + changed.json()['job']).json()['status'] in ('done', 'failed'): break
        time.sleep(0.2)


def test_thin_slivers_are_removed_not_refused(tmp_path):
    """a curvy motif with hairlines and needle tips (an AI-drawn dragon): the build removes what is too thin to print
    and passes its checks, instead of refusing the hanger for a few mm2 of slivers"""
    import math, random
    from shapely.geometry import LineString, Point
    random.seed(3)
    shapes = []
    for _ in range(9):
        x, y, a = random.uniform(3, 21), random.uniform(3, 21), random.uniform(0, 6.28)
        pts = []
        for i in range(14):
            a += random.uniform(-0.7, 0.7); x += 1.3*math.cos(a); y += 1.3*math.sin(a); pts.append((x, y))
        shapes.append(LineString(pts).buffer(random.uniform(0.3, 0.8)))            # strokes 0.6-1.6 mm wide
    shapes += [Point(random.uniform(4, 20), random.uniform(4, 20)).buffer(random.uniform(0.5, 2.5)) for _ in range(4)]
    art = unary_union(shapes)                                                      # deliberately not cleaned first
    B, F = pipeline.geometry()
    lay, notes = patterns.layout({'#000000': art}, 26, 26, 'motif', F, single=True)
    assert notes['motifs_placed'] >= 4
    before = sum(g.difference(core.opening(g, core.THIN_R)).area for sides in lay.values() for cols in sides.values() for g in cols.values())
    assert before > core.LIMITS['thin_mm2'], 'the art going in has more thin area than the check allows'
    rep = core.build('t', lay, ['base', '#000000'], B, str(tmp_path))
    assert rep['checks']['ok'] and rep['checks']['thin_mm2'] < 0.5, rep['checks']
