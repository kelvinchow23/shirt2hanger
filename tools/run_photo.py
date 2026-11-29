"""Run the app's pipeline on photos from the command line, for testing and prompt tuning.

    uv run tools/run_photo.py photo1.jpg photo2.jpg [--colours 4] [--runs 1]

Each run gets out/<photo name>[-n]/ with tile.svg (the AI's drawing), tile.png, preview.png,
compare.png (photo | drawing | tile | hanger), spec.json and the 3MF. Needs GEMINI_API_KEY in .env."""
import os, sys, argparse
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
from PIL import Image, ImageOps
import pipeline, vision


def compare(paths, out, h=800):
    ims = []
    for p in paths:
        if not p: continue
        im = ImageOps.exif_transpose(Image.open(p)).convert('RGB')
        ims.append(im.resize((int(im.width*h/im.height), h)))
    W = sum(i.width for i in ims) + 20*(len(ims) - 1)
    canvas = Image.new('RGB', (W, h), 'white'); x = 0
    for i in ims: canvas.paste(i, (x, 0)); x += i.width + 20
    canvas.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('photos', nargs='+')
    ap.add_argument('--colours', type=int, default=4)
    ap.add_argument('--runs', type=int, default=1, help='drawings per photo (each costs 1-2 requests)')
    ap.add_argument('--motif', default='auto', choices=['auto', 'trace', 'draw'], help='motif prints: cut from the photo, draw, or let the AI decide')
    a = ap.parse_args()
    if not vision.has_key(): sys.exit('No GEMINI_API_KEY found. Put it in .env next to app.py (see README).')
    for ph in a.photos:
        for n in range(a.runs):
            name = os.path.splitext(os.path.basename(ph))[0] + ('-' + a.motif if a.motif != 'auto' else '') + ('-%d' % (n + 1) if a.runs > 1 else '')
            mime = 'image/png' if ph.lower().endswith('.png') else 'image/jpeg'
            res = pipeline.make(open(ph, 'rb').read(), mime, a.colours, name=name, seed=7 + n, route=a.motif)
            s = res['spec']
            print('%s: %s, %s, tile %s mm, palette %s' % (name, s.get('kind'), s.get('summary', ''), s.get('tile_used_mm'), ' '.join(s.get('palette', []))))
            for at in s.get('attempts', []):
                inf = {k: v for k, v in (at['info'] or {}).items() if k not in ('draw_prompt', 'size_tried_mm')}
                print('   attempt: %s %s' % (inf, '; '.join(at['problems']) or 'no problems'))
            if s.get('motif_subject'): print('   motif: %s' % s['motif_subject'])
            for m in [res['message']] + res['warnings']:
                if m: print('   ! %s' % m)
            if res['preview']:
                compare([ph, res['drawing'], res['tile'], res['preview']], os.path.join(res['outdir'], 'compare.png'))
                print('   layout %s, checks ok=%s, timing %s' % (s.get('layout'), s['checks']['ok'], s['timing_s']))
            print('   -> %s' % res['outdir'])


if __name__ == '__main__':
    main()
