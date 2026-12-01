"""Shirt -> hanger. The web app: a small server (FastAPI) and one hand-written page (web/index.html).
Runs locally (uv run app.py, http://localhost:7860) and on a host that sets PORT (Render).

The page shows one thing at a time: what the app does, add a photo, make the hanger, wait, the result.
    GET  /                       the page
    POST /api/make               a photo (+ options) -> {"job": id}; the run happens in the background
    POST /api/redraw             {"job", "note"} -> a new job: the earlier drawing, changed as the note says
    GET  /api/job/<id>           how far the run is, and the result when it is done
    POST /api/job/<id>/recolour  {"colours": [...]} -> the same hanger pictured in other colours
    GET  /files/<id>/<name>      a picture or the 3MF of that run (the slicers download the 3MF from here)"""
import os, glob, json, threading, datetime, queue, time, secrets
from dotenv import load_dotenv
load_dotenv()                                   # GEMINI_API_KEY etc. from a local .env, if there is one
from fastapi import FastAPI, Request, UploadFile, File, Form, Body
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
import pipeline, vision, coach

HERE = os.path.dirname(os.path.abspath(__file__))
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
MAX_PHOTO = 15 * 1024 * 1024                    # bytes; the page shrinks photos before sending them
MAX_WAITING = 12                                # one run at a time (CPU heavy); at most this many waiting
KEEP_JOBS = 60                                  # finished runs remembered (their files stay in out/)
MIMES = {'image/jpeg', 'image/png', 'image/webp'}
SHOWN = ('.png', '.3mf')                        # the only files of a run the server hands out


class Refused(Exception):
    """a request that cannot be done (no photo, daily limit, missing key): the page shows the message"""


def _visitor(request):
    """the visitor's address: the first hop of x-forwarded-for behind the host's proxy, else the direct client"""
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
            raise Refused('This free app has made its %d hangers for today. Try again tomorrow (UTC), or run it on your own '
                          'computer with your own key: %s' % (PER_DAY, REPO))
        if PER_VISITOR and mine >= PER_VISITOR:
            raise Refused('You have made %d hangers today, the free limit per person. Try again tomorrow (UTC), or run it '
                          'on your own computer with your own key: %s' % (PER_VISITOR, REPO))
        _COUNTS[(day, who)], _COUNTS[(day, '*')] = mine + 1, total + 1


def _cfg(provider, model, rounds, note):
    """a chosen provider and model do the whole run (reading the photo and drawing), with the key from .env.
    Keys are never typed into the page. A public server ignores the choice: visitors get the free default."""
    provider = None if HOSTED else ((provider or '').strip().lower() or None)
    return {'provider': provider, 'model': ((model or '').strip() or None) if provider else None,
            'rounds': min(max(int(rounds or 3), 1), 4), 'note': (note or '').strip() or None}


def _admit(cfg, request):
    """refuse a run that cannot work, and count it against the daily limits (public server only)"""
    kind = cfg['provider'] or (os.environ.get('AI_PROVIDER') or '').strip().lower()
    if kind:
        if kind not in coach.PROVIDERS: raise Refused('Unknown AI provider "%s".' % kind)
        label, default, _, env = coach.PROVIDERS[kind]
        if not coach.key_of(kind): raise Refused('%s needs its key: add %s to the .env file and restart.' % (label, env))
        if not (cfg['model'] or os.environ.get('AI_MODEL') or default): raise Refused('Type the name of the model to use on %s.' % label)
    elif not vision.has_key():
        raise Refused('No AI key found. Add GEMINI_API_KEY (free) or another provider\'s key to the .env file and restart.')
    _take_run(request)


def _show(res, job):
    """what the page needs to show a finished run: text, colours and the addresses of its files. Also returns what a
    later change needs (the AI's own drawing and what it said), which stays on the server."""
    s, od = res['spec'], res['outdir']
    url = lambda path: '/files/%s/%s' % (job, os.path.basename(path)) if path else None
    notes = [m for m in [res['message']] + res['warnings'] if m]
    if s.get('coach_error'): notes.append('The drawing coach failed (%s), so a free fallback drew it.' % s['coach_error'][:160])
    rounds = [{'round': r['round'], 'text': (r.get('critique') or r.get('error') or '')[:300], 'thin': round(100*r.get('thin', 0)),
               'placed': r.get('placed', '?')} for r in (s.get('tile_checks') or {}).get('rounds', [])]
    drawn = sorted(glob.glob(os.path.join(od, 'round_*.png'))) or ([res['drawing']] if res['drawing'] else [])
    shown = {'ok': bool(res['ok']), 'notes': notes, 'kind': s.get('kind'), 'summary': s.get('summary'), 'source': s.get('source'),
             'rounds': rounds, 'palette': s.get('palette', []), 'preview': url(res['preview']), 'tile': url(res['tile']),
             'drawings': [url(p) for p in drawn], 'file': url(res['file']) if res['ok'] else None,
             'filename': os.path.basename(res['file']) if res['ok'] else None, 'can_redraw': bool(s.get('svg'))}
    keep = {'spec': {k: v for k, v in s.items() if k in ('summary', 'kind', 'base_colour', 'colours', 'colour_names', 'motif_subject',
                                                         'motif_size_mm', 'motif_gap_mm', 'motif_clean', 'tile_mm')},
            'svg': s.get('svg'), 'outdir': od if res['preview'] else None}
    return shown, keep


# ---------- runs: one at a time on a worker thread; the page asks every second how far its run is ----------
JOBS, _WAITING, _WORKER = {}, queue.Queue(), []


def _work():
    while True:
        job = _WAITING.get()
        j = JOBS.get(job)
        if j is None: continue
        j.update(status='working', stage='Starting', t0=time.time())
        cfg = j.pop('cfg'); cfg['say'] = lambda text, j=j: j.update(stage=text)
        try:
            res = pipeline.make(j.pop('photo'), j['mime'], j['ncol'], name=time.strftime('%Y%m%d-%H%M%S-') + job[:6], coach_cfg=cfg)
            j['photo_path'] = next(iter(glob.glob(os.path.join(res['outdir'], 'photo.*'))), None)
            j['outdir'] = res['outdir']
            if res['preview']:
                j['result'], j['keep'] = _show(res, job); j['status'] = 'done'
            else:
                j.update(status='failed', error=res['message'] or 'It did not work this time.')
        except Exception as e:
            j.update(status='failed', error='Something went wrong: %s' % str(e)[:300])
        j['t1'] = time.time()


def _submit(photo, mime, ncol, cfg):
    """queue a run -> its id (unguessable: it is also the address of the run's files)"""
    if _WAITING.qsize() >= MAX_WAITING: raise Refused('Too many hangers are waiting right now. Try again in a few minutes.')
    with _LOCK:
        if not _WORKER:
            _WORKER.append(threading.Thread(target=_work, daemon=True)); _WORKER[0].start()
        for old in list(JOBS)[:-KEEP_JOBS]: del JOBS[old]
        job = secrets.token_urlsafe(12)
        JOBS[job] = {'status': 'waiting', 'stage': 'Waiting for the server', 'asked': time.time(), 'photo': photo, 'mime': mime,
                     'ncol': min(max(int(ncol or 4), 2), 4), 'cfg': cfg, 'opts': {k: cfg[k] for k in ('provider', 'model', 'rounds')}}
    _WAITING.put(job)
    return job


def _state(job):
    j = JOBS.get(job)
    if j is None: raise Refused('This hanger is no longer on the server. Make it again.')
    out = {'status': j['status'], 'stage': j['stage'], 'secs': int((j.get('t1') or time.time()) - (j.get('t0') or j['asked']))}
    if j['status'] == 'waiting': out['ahead'] = sum(1 for o in JOBS.values() if o['status'] in ('waiting', 'working') and o['asked'] < j['asked'])
    if j['status'] == 'done': out['result'] = j['result']
    if j['status'] == 'failed': out['error'] = j['error']
    return out


def recolour(job, colours):
    """the same hanger in the colours picked, e.g. the filaments you own: a new picture only, no AI and no new file"""
    j = JOBS.get(job)
    if j is None or not (j.get('keep') or {}).get('outdir'): raise Refused('Make a hanger first.')
    path, palette = pipeline.recolour(j['keep']['outdir'], [c for c in colours if c])
    return {'preview': '/files/%s/%s' % (job, os.path.basename(path)), 'palette': palette}


# ---------- the page and the addresses it calls ----------
def _page():
    """the page, with what it needs to know about this server written into it"""
    conf = {'hosted': HOSTED, 'perVisitor': PER_VISITOR, 'version': VERSION, 'repo': REPO, 'video': VIDEO, 'thumb': VIDEO_THUMB,
            'providers': [] if HOSTED else [{'id': k, 'label': coach.PROVIDERS[k][0], 'model': coach.PROVIDERS[k][1] or ''}
                                            for k in coach.available()]}
    text = open(os.path.join(HERE, 'web', 'index.html'), encoding='utf-8').read()
    return text.replace('/*CONFIG*/{}', json.dumps(conf).replace('</', '<\\/'))


app = FastAPI(title='Shirt to hanger', docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(Refused)
def _refused(request, e):
    return JSONResponse({'error': str(e)}, status_code=400)


@app.get('/', response_class=HTMLResponse)
def index():
    return HTMLResponse(_page(), headers={'Cache-Control': 'no-cache'})


@app.post('/api/make')
def api_make(request: Request, photo: UploadFile = File(...), colours: int = Form(4), rounds: int = Form(3),
             provider: str = Form(''), model: str = Form('')):
    mime = (photo.content_type or '').lower()
    if mime not in MIMES: raise Refused('That file is not a photo this app can read. Use a JPEG, PNG or WebP picture.')
    data = photo.file.read(MAX_PHOTO + 1)
    if not data: raise Refused('Add a photo of the shirt first.')
    if len(data) > MAX_PHOTO: raise Refused('That photo is too large (over 15 MB). Use a smaller one.')
    cfg = _cfg(provider, model, rounds, None); _admit(cfg, request)
    return {'job': _submit(data, mime, colours, cfg)}


@app.post('/api/redraw')
def api_redraw(request: Request, body: dict = Body(...)):
    j, note = JOBS.get(str(body.get('job') or '')), str(body.get('note') or '').strip()[:500]
    keep = (j or {}).get('keep') or {}
    if not keep.get('spec') or not j.get('photo_path'): raise Refused('Make a hanger first, then ask for a change.')
    if not keep.get('svg'): raise Refused('This motif was traced, not drawn by the AI, so it cannot be redrawn from a note. Make it again instead.')
    if not note: raise Refused('Write what to change, for example "even stripes", "navy base" or "pointier ears".')
    cfg = _cfg(j['opts']['provider'], j['opts']['model'], j['opts']['rounds'], note); _admit(cfg, request)
    cfg.update(start_svg=keep['svg'], spec=keep['spec'])
    return {'job': _submit(open(j['photo_path'], 'rb').read(), j['mime'], j['ncol'], cfg)}


@app.get('/api/job/{job}')
def api_job(job: str):
    return JSONResponse(_state(job), headers={'Cache-Control': 'no-store'})


@app.post('/api/job/{job}/recolour')
def api_recolour(job: str, body: dict = Body(...)):
    return recolour(job, [str(c) for c in (body.get('colours') or [])][:4])


@app.get('/files/{job}/{name}')
def files(job: str, name: str):
    j = JOBS.get(job)
    path = os.path.join(j['outdir'], name) if j and j.get('outdir') else ''
    if not path or os.path.basename(name) != name or not name.lower().endswith(SHOWN) or not os.path.isfile(path):
        return JSONResponse({'error': 'not found'}, status_code=404)
    if name.lower().endswith('.3mf'):
        return FileResponse(path, media_type='model/3mf', filename=name)
    return FileResponse(path)


if __name__ == '__main__':
    import uvicorn
    port = os.environ.get('PORT')                # set by hosts such as Render; locally the app is on localhost:7860
    uvicorn.run(app, host='0.0.0.0' if port else '127.0.0.1', port=int(port or 7860), access_log=False)
