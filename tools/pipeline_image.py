"""Make the README's picture: photo of a shirt -> matching 3D-printed hanger.

Put the pictures in docs/pipeline/ (any of .jpg .jpeg .png .webp), named:
    1_photo     the photo of the shirt
    4_printed   a photo of the printed hanger
    2_app       a screenshot of the app with that photo           (only for --steps)
    3_preview   the app's preview picture; its front is used      (only for --steps)
then run
    uv run tools/pipeline_image.py            two pictures: shirt photo -> printed hanger
    uv run tools/pipeline_image.py --steps    all four steps: photo -> app -> preview -> printed hanger
to write docs/pipeline.png. A missing picture becomes a dashed box that says which file to add. The source pictures stay
on your computer (git ignores docs/pipeline/)."""
import os, sys, glob
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, OUT = os.path.join(ROOT, 'docs', 'pipeline'), os.path.join(ROOT, 'docs', 'pipeline.png')
STEPS = [('1_photo', 'cover', '1. Photo of the shirt'), ('2_app', 'contain', '2. Upload it to the app'),
         ('3_preview', 'front', '3. Preview and 3MF'), ('4_printed', 'cover', '4. Printed hanger')]
SIMPLE = [('1_photo', 'cover', 'Photo of a shirt'), ('4_printed', 'cover', 'Matching 3D-printed hanger')]
P, GAP, M, CAP = 560, 96, 40, 76                # panel size, gap for the arrow, margin, caption height (px)
INK, SOFT, PAPER = '#22262b', '#8a9099', '#ffffff'


def _font(size):
    try: return ImageFont.load_default(size=size)
    except TypeError: return ImageFont.load_default()


def _find(stem):
    hits = [f for f in sorted(glob.glob(os.path.join(SRC, stem + '.*'))) if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))]
    return hits[0] if hits else None


def _panel(path, mode, stem):
    if not path:                                                         # dashed box naming the missing file
        im = Image.new('RGB', (P, P), '#f1f2f4'); d = ImageDraw.Draw(im)
        for a in range(8, P - 8, 28):
            for xy in ((a, 8, a + 14, 8), (a, P - 9, a + 14, P - 9), (8, a, 8, a + 14), (P - 9, a, P - 9, a + 14)):
                d.line(xy, fill=SOFT, width=3)
        for k, line in enumerate(('add a picture:', 'docs/pipeline/' + stem + '.jpg')):
            d.text((P/2, P/2 - 24 + 44*k), line, fill=SOFT, font=_font(30), anchor='mm')
        return im
    im = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
    if mode == 'front':                                                  # the top half, trimmed to the hanger
        im = im.crop((0, 50, im.width, im.height//2))                    # 50 px: below the "front" label
        box = ImageChops.difference(im, Image.new('RGB', im.size, im.getpixel((2, 2)))).getbbox()
        if box: im = im.crop((max(box[0] - 30, 0), max(box[1] - 30, 0), min(box[2] + 30, im.width), min(box[3] + 30, im.height)))
        mode = 'contain'
    if mode == 'cover': return ImageOps.fit(im, (P, P), Image.LANCZOS)
    back = Image.new('RGB', (P, P), im.getpixel((2, 2)))                 # contain: on the picture's own background
    im.thumbnail((P, P), Image.LANCZOS); back.paste(im, ((P - im.width)//2, (P - im.height)//2))
    return back


def _rounded(im, r=22):
    mask = Image.new('L', im.size, 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), r, fill=255)
    return mask


def make(steps=SIMPLE):
    n = len(steps); W, H = 2*M + n*P + (n - 1)*GAP, 2*M + P + CAP
    page = Image.new('RGB', (W, H), PAPER); d = ImageDraw.Draw(page)
    missing = []
    for i, (stem, mode, caption) in enumerate(steps):
        x = M + i*(P + GAP); path = _find(stem)
        if not path: missing.append(stem)
        pan = _panel(path, mode, stem); page.paste(pan, (x, M), _rounded(pan))
        d.rounded_rectangle((x, M, x + P - 1, M + P - 1), 22, outline='#d5d8dd', width=2)
        d.text((x + P/2, M + P + CAP/2 + 6), caption, fill=INK, font=_font(36), anchor='mm')
        if i < n - 1:                                                     # arrow to the next step
            ax, ay = x + P + GAP/2, M + P/2
            d.line((ax - 26, ay, ax + 10, ay), fill=SOFT, width=8)
            d.polygon([(ax + 28, ay), (ax + 4, ay - 18), (ax + 4, ay + 18)], fill=SOFT)
    os.makedirs(os.path.dirname(OUT), exist_ok=True); page.save(OUT, optimize=True)
    return OUT, missing


if __name__ == '__main__':
    out, missing = make(STEPS if '--steps' in sys.argv else SIMPLE)
    print('wrote', out)
    if missing: print('still missing in docs/pipeline/:', ', '.join(missing))
