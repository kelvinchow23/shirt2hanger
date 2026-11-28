"""Shirt -> hanger. Gradio app: runs locally (python app.py) and as a Hugging Face Space."""
import os, glob, html, json
from dotenv import load_dotenv
load_dotenv()                                   # GEMINI_API_KEY etc. from a local .env, if there is one
import gradio as gr
import pipeline, vision

PRINTING = ('**Printing:** open the 3MF in Bambu Studio and set the filament colours to the slots above (slot 1 is the base). '
            'Use 0.2 mm layers, elephant foot compensation 0, no supports, and thick bridges off. '
            'After printing, open the shoulders first, then the wrists.')
PROVIDERS = [('Free (Google Gemini)', 'gemini'), ('Claude (your own Anthropic key)', 'claude')]


def _cfg(provider, key, rounds, note):
    return {'provider': provider, 'key': (key or '').strip() or None, 'rounds': int(rounds), 'note': (note or '').strip() or None}


def _show(res):
    s = res['spec']
    lines = ['⚠️ ' + html.escape(m) for m in [res['message']] + res['warnings'] if m]
    if s.get('coach_error'): lines.append('⚠️ The drawing coach failed (%s), so a free fallback drew it.' % html.escape(s['coach_error'][:160]))
    if s.get('summary'):
        lines.append('**%s** print: %s  \n*(%s)*' % (s.get('kind', '?'), html.escape(s['summary']), html.escape(s.get('source', ''))))
    for r in (s.get('tile_checks') or {}).get('rounds', []):
        lines.append('- Round %d: %s *(too thin: %.0f%%, %s on the hanger)*' % (r['round'], html.escape((r.get('critique') or r.get('error') or '')[:300]),
                                                                       100*r.get('thin', 0), r.get('placed', '?')))
    for i, c in enumerate(s.get('palette', [])):
        lines.append('- **Slot %d%s:** `%s` <span style="display:inline-block;width:14px;height:14px;background:%s;border:1px solid #888;vertical-align:middle"></span>'
                     % (i + 1, ' (base)' if i == 0 else '', c, c))
    rounds = sorted(glob.glob(os.path.join(res['outdir'], 'round_*.png')))
    state = {'spec': {k: v for k, v in s.items() if k in ('summary', 'kind', 'base_colour', 'colours', 'colour_names', 'motif_subject',
                                                          'motif_size_mm', 'motif_gap_mm', 'motif_clean')},
             'svg': s.get('svg') if s.get('kind') == 'motif' else None}
    return res['preview'], rounds or ([res['drawing']] if res['drawing'] else []), res['tile'], '\n'.join(lines), \
        (res['file'] if res['ok'] else None), state


def make(photo_path, ncol, provider, key, rounds, note):
    if not photo_path: raise gr.Error('Add a photo of the shirt first.')
    if not vision.has_key(): raise gr.Error('This server has no AI key (GEMINI_API_KEY), so it cannot read the photo.')
    if provider == 'claude' and not (key or os.environ.get('ANTHROPIC_API_KEY')):
        raise gr.Error('Paste your Anthropic API key to draw with Claude, or choose the free option.')
    mime = 'image/png' if photo_path.lower().endswith('.png') else 'image/jpeg'
    return _show(pipeline.make(open(photo_path, 'rb').read(), mime, int(ncol), coach_cfg=_cfg(provider, key, rounds, note)))


def redraw(photo_path, ncol, provider, key, rounds, note, state):
    if not photo_path or not state or not state.get('svg'): raise gr.Error('Make a motif hanger first, then coach it.')
    if not (note or '').strip(): raise gr.Error('Write what to change, for example "pointier ears" or "thinner stripes".')
    cfg = _cfg(provider, key, rounds, note); cfg.update(start_svg=state['svg'], spec=state['spec'])
    mime = 'image/png' if photo_path.lower().endswith('.png') else 'image/jpeg'
    return _show(pipeline.make(open(photo_path, 'rb').read(), mime, int(ncol), coach_cfg=cfg))


with gr.Blocks(title='Shirt to hanger') as demo:
    gr.Markdown('# Shirt to 3D-printed hanger\nLay the shirt flat, fill the frame with the print, and use even light. '
                'Stripes and checks are redrawn as a repeating tile. Animals, flowers and other figures are drawn as a cute '
                'cartoon by an AI that looks at how its drawing will print and redraws it, a few rounds. '
                'You get a print-in-place folding hanger for Bambu printers (up to 4 colours, AMS).')
    state = gr.State({})
    with gr.Row():
        with gr.Column():
            photo = gr.Image(type='filepath', sources=['upload', 'webcam'], label='Shirt photo')
            ncol = gr.Radio(['2', '3', '4'], value='4', label='Max colours')
            with gr.Accordion('Motif drawing (animals, flowers, objects)', open=False):
                provider = gr.Radio(PROVIDERS, value='gemini', label='Who draws')
                key = gr.Textbox(type='password', label='Your Anthropic API key (for Claude)',
                                 placeholder='used for this request only, never stored')
                rounds = gr.Slider(1, 4, value=3, step=1, label='Drawing rounds')
                note = gr.Textbox(label='Coaching note (optional)', placeholder='e.g. pointier ears, cuter, thinner stripes')
            go = gr.Button('Make my hanger', variant='primary')
            again = gr.Button('Redraw the motif with my note')
        with gr.Column():
            prev = gr.Image(label='Preview: front, and the back as seen from behind')
            info = gr.Markdown()
            out = gr.File(label='3MF for Bambu Studio')
            gallery = gr.Gallery(label='Drawing rounds: how each attempt prints (red = too thin)', columns=1, height='auto')
            tile = gr.Image(label='What gets printed')
    gr.Markdown(PRINTING)
    outs = [prev, gallery, tile, info, out, state]
    go.click(make, [photo, ncol, provider, key, rounds, note], outs)
    again.click(redraw, [photo, ncol, provider, key, rounds, note, state], outs)

if __name__ == '__main__':
    demo.launch()
