"""Shirt -> hanger. Gradio app: runs locally (python app.py) and as a Hugging Face Space."""
import os, time, json, tempfile
import gradio as gr
import core, vision, patterns, render
B = core.raw_bases(); TOP, BOT = core.canvases(B)            # load the hanger once
TYPES = ['auto (AI, needs GEMINI_API_KEY)', 'plaid', 'check', 'windowpane', 'stripes', 'dots']
def make(photo_path, ptype, ncol):
    if not photo_path: raise gr.Error('Add a photo of the shirt first.')
    data = open(photo_path, 'rb').read()
    chosen = None if ptype.startswith('auto') else ptype
    if chosen is None and not os.environ.get('GEMINI_API_KEY'):
        raise gr.Error('No AI key on this server: pick the pattern type from the list.')
    spec = vision.read_shirt(data, 'image/jpeg', chosen, int(ncol))
    if spec['type'] not in patterns.PITCH and spec['type'] != 'dots':
        raise gr.Error('This looks like a "%s" print. Motif prints (animals, florals) are coming soon - pick a pattern type to try anyway.' % spec['type'])
    lay = patterns.layout(spec, B, TOP, BOT)
    od = tempfile.mkdtemp(prefix='hanger_')
    core.build('shirt', lay, ['base'] + spec['palette'][1:], B, od)
    prev = os.path.join(od, 'preview.png'); render.preview(lay, spec['palette'], B, prev)
    json.dump(spec, open(os.path.join(od, 'spec.json'), 'w'), indent=1)
    slots = '\n'.join('- **Slot %d%s:** `%s` <span style="display:inline-block;width:14px;height:14px;background:%s;border:1px solid #888"></span>'
                      % (i + 1, ' (base)' if i == 0 else '', c, c) for i, c in enumerate(spec['palette']))
    info = '**%s**: %s  \n*(%s)*\n\n%s' % (spec['type'], spec.get('summary', ''), spec.get('source', ''), slots)
    return prev, info, os.path.join(od, 'hanger-good-v2_shirt.3mf')
with gr.Blocks(title='Shirt to hanger') as demo:
    gr.Markdown('# Shirt to 3D-printed hanger\nLay the shirt flat, fill the frame with the print, and use even light. '
                'You get a print-in-place folding hanger for Bambu printers in the shirt\'s pattern (up to 4 colours, AMS).')
    with gr.Row():
        with gr.Column():
            photo = gr.Image(type='filepath', sources=['upload', 'webcam'], label='Shirt photo')
            ptype = gr.Dropdown(TYPES, value=TYPES[0] if os.environ.get('GEMINI_API_KEY') else 'check', label='Pattern type')
            ncol = gr.Radio(['2', '3', '4'], value='4', label='Max colours')
            go = gr.Button('Make my hanger', variant='primary')
        with gr.Column():
            prev = gr.Image(label='Preview (as it hangs, front and back identical)')
            info = gr.Markdown()
            out = gr.File(label='3MF for Bambu Studio')
    gr.Markdown('**Printing:** open the 3MF in Bambu Studio and set the slot colours shown above. Use 0.2 mm layers, '
                'elephant foot compensation 0, no supports, and thick bridges off. Fold it open after printing.')
    go.click(make, [photo, ptype, ncol], [prev, info, out])
if __name__ == '__main__':
    demo.launch()
