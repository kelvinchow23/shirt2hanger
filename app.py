"""Shirt -> hanger. Gradio app: runs locally (uv run app.py) and on a host that sets PORT (Render)."""
import os, glob, html, json, threading, datetime, queue, time
from dotenv import load_dotenv
load_dotenv()                                   # GEMINI_API_KEY etc. from a local .env, if there is one
import gradio as gr
import pipeline, vision, coach

PRINTING = ('Import the 3MF into your slicer and load the filament colours listed with your hanger (slot 1 is the base). '
            'It needs a printer that can print several colours. Bambu Studio and OrcaSlicer read which part goes in which '
            'slot; in another slicer, give each part its slot yourself. '
            'Use 0.2 mm layers, elephant foot compensation 0, no supports, and thick bridges off. '
            'It prints folded in one piece: afterwards open the shoulders first, then the wrists.')
REPO = 'https://github.com/kelvinchow23/shirt2hanger'
VIDEO = 'https://youtube.com/shorts/f9XoekcrVmE'
VIDEO_THUMB = 'https://i.ytimg.com/vi/f9XoekcrVmE/hq720.jpg'
# Daily limits, so one visitor cannot use up the owner's free AI quota. They apply when hosted (Render sets RENDER, a
# Hugging Face Space sets SPACE_ID) or when set in the environment; 0 means no limit. Counts reset at midnight UTC and
# when the server restarts.
HOSTED = bool(os.environ.get('RENDER') or os.environ.get('SPACE_ID'))
PER_VISITOR = int(os.environ.get('RUNS_PER_VISITOR_PER_DAY') or (5 if HOSTED else 0))
PER_DAY = int(os.environ.get('RUNS_PER_DAY') or (40 if HOSTED else 0))
_COUNTS, _LOCK = {}, threading.Lock()
VERSION = (os.environ.get('RENDER_GIT_COMMIT') or '')[:7]      # which commit the hosted app is running
INTRO = ('# Shirt to hanger\n'
         '**Take a photo of your shirt. 3D print a matching hanger.**\n\n'
         'This app generates a 3MF file for you to import into your 3D printer\'s slicer software to print.\n\n'
         '[Watch the video](%s) · [How it works, and the code](%s)' % (VIDEO, REPO))
WAIT = 'Stripes and checks take under a minute. Animals and other figures are drawn by an AI and take several minutes: keep the page open.'
OWN_KEY = ('[Use your own AI key and model](%s#use-your-own-ai-key-and-model): run it on your computer, where the key '
           'stays in a file and is never typed into a web page' % REPO)
FOOT = ' · '.join(x for x in ['Free: %d hangers per person per day' % PER_VISITOR if PER_VISITOR else '', OWN_KEY if HOSTED else '',
                              '[The code](%s)' % REPO, 'Version `%s`' % VERSION if VERSION else ''] if x)
# Which AI does the run. Keys are never typed into the page: they come from the environment (.env). On a public
# server the choice is not offered, so visitors can only use the free default.
AI_CHOICES = [('Free Google Gemini (default)', '')] + [(coach.PROVIDERS[k][0], k) for k in coach.available()]


def _model_hint(kind):
    if not kind: return 'the default models'
    default = coach.PROVIDERS[kind][1]
    return ('leave empty for %s' % default) if default else 'required: the model name as OpenRouter lists it'


def _visitor(request):
    """the visitor's address: the first hop of x-forwarded-for behind the Space's proxy, else the direct client"""
    if request is None: return 'local'
    fwd = (request.headers.get('x-forwarded-for') or '').split(',')[0].strip()
    return fwd or (request.client.host if request.client else 'unknown')


def _take_run(request):
    """count one run against today's limits, or refuse with a message"""
    if not (PER_VISITOR or PER_DAY): return
    day, who = datetime.datetime.now(datetime.timezone.utc).date().isoformat(), _visitor(request)
    with _LOCK:
        for k in [k for k in _COUNTS if k[0] != day]: del _COUNTS[k]
        mine, total = _COUNTS.get((day, who), 0), _COUNTS.get((day, '*'), 0)
        if PER_DAY and total >= PER_DAY:
            raise gr.Error('This free app has made its %d hangers for today. Try again tomorrow (UTC), or run it on your own '
                           'computer with your own key: %s' % (PER_DAY, REPO))
        if PER_VISITOR and mine >= PER_VISITOR:
            raise gr.Error('You have made %d hangers today, the free limit per person. Try again tomorrow (UTC), or run it '
                           'on your own computer with your own key: %s' % (PER_VISITOR, REPO))
        _COUNTS[(day, who)], _COUNTS[(day, '*')] = mine + 1, total + 1


def _cfg(provider, model, rounds, note):
    """a chosen provider and model do the whole run (reading the photo and drawing), with the key from .env.
    A public server ignores the choice: visitors get the free default."""
    provider = None if HOSTED else ((provider or '').strip().lower() or None)
    return {'provider': provider, 'model': ((model or '').strip() or None) if provider else None,
            'rounds': int(rounds), 'note': (note or '').strip() or None}


def _admit(cfg, request):
    """refuse a run that cannot work, and count it against the daily limits (public server only)"""
    kind = cfg['provider'] or (os.environ.get('AI_PROVIDER') or '').strip().lower()
    if kind:
        if kind not in coach.PROVIDERS: raise gr.Error('Unknown AI provider "%s".' % kind)
        label, default, _, env = coach.PROVIDERS[kind]
        if not coach.key_of(kind): raise gr.Error('%s needs its key: add %s to the .env file and restart.' % (label, env))
        if not (cfg['model'] or os.environ.get('AI_MODEL') or default): raise gr.Error('Type the name of the model to use on %s.' % label)
    elif not vision.has_key():
        raise gr.Error('No AI key found. Add GEMINI_API_KEY (free) or another provider\'s key to the .env file and restart.')
    _take_run(request)


def _slots(palette):
    return ['- **Slot %d%s:** `%s` <span style="display:inline-block;width:14px;height:14px;background:%s;border:1px solid #888;'
            'vertical-align:middle"></span>' % (i + 1, ' (base)' if i == 0 else '', c, c) for i, c in enumerate(palette)]


def _pickers(palette):
    """one colour picker per filament slot of this hanger, the rest hidden"""
    return [gr.update(value=palette[i], visible=True) if i < len(palette) else gr.update(visible=False) for i in range(4)]


def _show(res):
    s = res['spec']
    lines = ['⚠️ ' + html.escape(m) for m in [res['message']] + res['warnings'] if m]
    if s.get('coach_error'): lines.append('⚠️ The drawing coach failed (%s), so a free fallback drew it.' % html.escape(s['coach_error'][:160]))
    if s.get('summary'):
        lines.append('**%s** print: %s  \n*(%s)*' % (s.get('kind', '?'), html.escape(s['summary']), html.escape(s.get('source', ''))))
    for r in (s.get('tile_checks') or {}).get('rounds', []):
        lines.append('- Round %d: %s *(too thin: %.0f%%, %s on the hanger)*' % (r['round'], html.escape((r.get('critique') or r.get('error') or '')[:300]),
                                                                       100*r.get('thin', 0), r.get('placed', '?')))
    palette = s.get('palette', [])
    rounds = sorted(glob.glob(os.path.join(res['outdir'], 'round_*.png')))
    state = {'spec': {k: v for k, v in s.items() if k in ('summary', 'kind', 'base_colour', 'colours', 'colour_names', 'motif_subject',
                                                          'motif_size_mm', 'motif_gap_mm', 'motif_clean', 'tile_mm')},
             'svg': s.get('svg'), 'outdir': res['outdir'] if res['preview'] else None, 'head': lines}
    return [res['preview'], rounds or ([res['drawing']] if res['drawing'] else []), res['tile'], '\n'.join(lines + _slots(palette)),
            (res['file'] if res['ok'] else None), state, gr.update(open=bool(res['preview']))] + _pickers(palette)


# ---------- the status box under the button: what is happening right now ----------
STYLE = ('<style>.s2h-box{display:flex;gap:14px;align-items:center;padding:14px 16px;border-radius:10px;'
         'border:2px solid var(--color-accent,#f97316);font-size:1.05em;line-height:1.45}'
         '.s2h-spin{flex:none;width:34px;height:34px;border-radius:50%;border:5px solid rgba(128,128,128,.3);'
         'border-top-color:var(--color-accent,#f97316);animation:s2h-turn .9s linear infinite}'
         '@keyframes s2h-turn{to{transform:rotate(360deg)}}.s2h-dim{opacity:.7}'
         '.s2h-ok{border-color:#22a35a}.s2h-bad{border-color:#d9822b}</style>')
N_OUT = 11          # prev, gallery, tile, info, out, state, change + 4 colour pickers


def _busy(stage, secs=None):
    t = '' if secs is None else ' · %s' % ('%d s' % secs if secs < 60 else '%d min %02d s' % (secs//60, secs % 60))
    return (STYLE + '<div class="s2h-box s2h-busy"><div class="s2h-spin"></div><div><b>Making your hanger…</b><br>%s%s<br>'
            '<span class="s2h-dim">Keep this page open.</span></div></div>' % (html.escape(stage), t))


def _note(text, ok):
    return STYLE + '<div class="s2h-box %s"><div>%s</div></div>' % ('s2h-ok' if ok else 's2h-bad', text)


DONE = '✅ <b>Done.</b> Your hanger is in step 3. Download the 3MF in step 4, or change it in step 5.'


def _run(photo_path, ncol, cfg):
    """run the pipeline in the background; yield the status box every second while it works, then the result"""
    mime = 'image/png' if photo_path.lower().endswith('.png') else 'image/jpeg'
    data = open(photo_path, 'rb').read()
    stages, box = queue.Queue(), {}
    cfg['say'] = stages.put
    def work():
        try: box['res'] = pipeline.make(data, mime, int(ncol), coach_cfg=cfg)
        except Exception as e: box['err'] = e
        finally: stages.put(None)
    threading.Thread(target=work, daemon=True).start()
    t0, stage = time.time(), 'Starting'
    while True:
        try: item = stages.get(timeout=1.0)
        except queue.Empty: item = ''
        if item is None: break
        stage = item or stage
        yield [gr.skip()]*N_OUT + [_busy(stage, int(time.time() - t0))]
    if 'err' in box:
        yield [gr.skip()]*N_OUT + [_note('⚠️ Something went wrong: %s' % html.escape(str(box['err'])[:300]), False)]; return
    res = box['res']
    yield _show(res) + [_note(DONE, True) if res['ok'] else _note('⚠️ ' + html.escape(res['message'] or 'It did not work this time.'), False)]


def _refused(e):
    """a run that cannot start (no photo, daily limit, missing key): say why in the status box"""
    return [gr.skip()]*N_OUT + [_note('⚠️ ' + html.escape(str(getattr(e, 'message', e))), False)]


def make(photo_path, ncol, provider, model, rounds, note, request: gr.Request = None):
    try:
        if not photo_path: raise gr.Error('Add a photo of the shirt first (step 1).')
        cfg = _cfg(provider, model, rounds, None); _admit(cfg, request)
    except gr.Error as e:
        yield _refused(e); return
    yield from _run(photo_path, ncol, cfg)


def redraw(photo_path, ncol, provider, model, rounds, note, state, request: gr.Request = None):
    try:
        if not photo_path or not state or not state.get('spec'): raise gr.Error('Make a hanger first, then ask for a change.')
        if not state.get('svg'): raise gr.Error('This motif was traced, not drawn by the AI, so it cannot be redrawn from a note. Make it again instead.')
        if not (note or '').strip(): raise gr.Error('Write what to change, for example "even stripes", "navy base" or "pointier ears".')
        cfg = _cfg(provider, model, rounds, note); _admit(cfg, request)
    except gr.Error as e:
        yield _refused(e); return
    cfg.update(start_svg=state['svg'], spec=state['spec'])
    yield from _run(photo_path, ncol, cfg)


def _lock():
    """the moment a button is clicked: both buttons off, and the status box says so"""
    return gr.update(interactive=False), gr.update(interactive=False), _busy('Waiting for the server')


def _unlock(status):
    """when a run ends, however it ends: buttons back on, and no spinner left behind"""
    return gr.update(interactive=True), gr.update(interactive=True), ('' if 's2h-busy' in (status or '') else status)


def recolour(c1, c2, c3, c4, state):
    """the same hanger in the colours picked, e.g. the filaments you own: a new picture only, no AI and no new file"""
    if not state or not state.get('outdir'): raise gr.Error('Make a hanger first.')
    path, palette = pipeline.recolour(state['outdir'], [c for c in (c1, c2, c3, c4) if c])
    return path, '\n'.join(state.get('head', []) + _slots(palette))


with gr.Blocks(title='Shirt to hanger') as demo:
    with gr.Row():
        with gr.Column(scale=3):
            gr.Markdown(INTRO)
        with gr.Column(scale=1, min_width=200):
            gr.HTML('<a href="%s" target="_blank" rel="noopener"><img src="%s" alt="Watch the video: 3D printing a coat hanger to '
                    'match my entire closet" style="width:100%%;max-width:320px;border-radius:8px"></a>' % (VIDEO, VIDEO_THUMB))
    state = gr.State({})
    with gr.Row():
        with gr.Column():
            photo = gr.Image(type='filepath', sources=['upload', 'webcam'], label='1. Photo of the shirt', height=340)
            with gr.Accordion('Options (not needed)', open=False):
                ncol = gr.Radio(['2', '3', '4'], value='4', label='Filament colours (at most)')
                provider = gr.Dropdown(AI_CHOICES, value='', visible=not HOSTED, label='AI that reads the photo and draws '
                                       '(the ones with a key in your .env file)')
                model = gr.Textbox(label='Model (optional)', placeholder=_model_hint(''), visible=not HOSTED)
                rounds = gr.Slider(1, 4, value=3, step=1, label='Drawing rounds (the AI looks at its drawing and redraws)')
            gr.Markdown(WAIT)
            go = gr.Button('2. Make my hanger', variant='primary', size='lg')
            status = gr.HTML()
        with gr.Column():
            prev = gr.Image(label='3. Your hanger (front, and the back seen from behind)', height=340)
            out = gr.File(label='4. Download the 3MF and print it')
            info = gr.Markdown()
            with gr.Accordion('5. Change it', open=False) as change:
                note = gr.Textbox(label='Tell the AI what to change', placeholder='e.g. even stripes, thicker lines, navy base, pointier ears')
                again = gr.Button('Redraw with this change')
                gr.Markdown('The 3MF holds no colours: the filament you load in each slot decides. Pick your filament colours '
                            'to see how it will look.')
                with gr.Row():
                    picks = [gr.ColorPicker(label='Slot %d%s' % (i + 1, ' (base)' if i == 0 else ''), visible=False) for i in range(4)]
                recol = gr.Button('Show it in these colours')
            with gr.Accordion('How it was drawn', open=False):
                gallery = gr.Gallery(label='Each drawing round as it would print (red = too thin, removed)', columns=1, height='auto')
                tile = gr.Image(label='What gets printed')
    with gr.Accordion('How to print it', open=False):
        gr.Markdown(PRINTING)
    gr.Markdown(FOOT)
    outs = [prev, gallery, tile, info, out, state, change] + picks
    ins = [photo, ncol, provider, model, rounds, note]
    busy = [go, again, status]
    go.click(_lock, None, busy, queue=False, api_name=False).then(make, ins, outs + [status], api_name='make') \
      .then(_unlock, status, busy, queue=False, api_name=False)
    again.click(_lock, None, busy, queue=False, api_name=False).then(redraw, ins + [state], outs + [status], api_name='redraw') \
         .then(_unlock, status, busy, queue=False, api_name=False)
    recol.click(recolour, picks + [state], [prev, info])
    provider.change(lambda p: gr.update(placeholder=_model_hint(p)), provider, model, api_name=False)

demo.queue(max_size=12)                         # one run at a time (CPU heavy); at most 12 waiting

if __name__ == '__main__':
    port = os.environ.get('PORT')                # set by hosts such as Render; locally the app is on localhost:7860
    demo.launch(server_name='0.0.0.0', server_port=int(port)) if port else demo.launch()
