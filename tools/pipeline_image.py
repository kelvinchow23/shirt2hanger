"""Make the README's picture: "Take a photo of your shirt" -> "3D print a matching hanger".

Put the pictures in docs/pipeline/ (any of .jpg .jpeg .png .webp), named:
    1_photo     the photo of the shirt
    3_preview   the app's preview picture; its front is used
    4_printed   a photo of the printed hanger
    2_app       a screenshot of the app with that photo           (only for --steps)
then run
    uv run tools/pipeline_image.py            two pictures: the shirt photo, and the preview stacked on the print
    uv run tools/pipeline_image.py --steps    all four steps in a row: photo -> app -> preview -> printed hanger
to write docs/pipeline.png. A missing picture becomes a dashed box that says which file to add. The source pictures stay
on your computer (git ignores docs/pipeline/)."""
import os, sys, glob
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, OUT = os.path.join(ROOT, 'docs', 'pipeline'), os.path.join(ROOT, 'docs', 'pipeline.png')
# each step: the pictures stacked in its panel (file stem, how to fit it), and the caption under it
SIMPLE = [([('1_photo', 'cover')], 'Take a photo of your shirt'),
          ([('3_preview', 'front'), ('4_printed', 'cover')], '3D print a matching hanger')]
STEPS = [([('1_photo', 'cover')], '1. Photo of the shirt'), ([('2_app', 'contain')], '2. Upload it to the app'),
         ([('3_preview', 'front')], '3. Preview and 3MF'), ([('4_printed', 'cover')], '4. Printed hanger')]
P, GAP, M, CAP, SPLIT, R = 560, 96, 40, 76, 14, 22     # panel, arrow gap, margin, caption height, gap in a stack, corners (px)
INK, SOFT, PAPER, EDGE = '#22262b', '#8a9099', '#ffffff', '#d5d8dd'


def _font(size):
    try: return ImageFont.load_default(size=size)
    except TypeError: return ImageFont.load_default()


def _find(stem):
    hits = [f for f in sorted(glob.glob(os.path.join(SRC, stem + '.*'))) if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))]
    return hits[0] if hits else None


def _tile(path, mode, stem, w, h):
    if not path:                                                         # dashed box naming the missing file
        im = Image.new('RGB', (w, h), '#f1f2f4'); d = ImageDraw.Draw(im)
        for a in range(8, max(w, h) - 8, 28):
            if a + 14 < w: d.line((a, 8, a + 14, 8), fill=SOFT, width=3); d.line((a, h - 9, a + 14, h - 9), fill=SOFT, width=3)
            if a + 14 < h: d.line((8, a, 8, a + 14), fill=SOFT, width=3); d.line((w - 9, a, w - 9, a + 14), fill=SOFT, width=3)
        for k, line in enumerate(('add a picture:', 'docs/pipeline/' + stem + '.jpg')):
            d.text((w/2, h/2 - 20 + 40*k), line, fill=SOFT, font=_font(28), anchor='mm')
        return im
    im = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
    if mode == 'front':                                                  # the top half, trimmed to the hanger
        im = im.crop((0, 50, im.width, im.height//2))                    # 50 px: below the "front" label
        box = ImageChops.difference(im, Image.new('RGB', im.size, im.getpixel((2, 2)))).getbbox()
        if box: im = im.crop((max(box[0] - 30, 0), max(box[1] - 30, 0), min(box[2] + 30, im.width), min(box[3] + 30, im.height)))
        mode = 'contain'
    if mode == 'cover': return ImageOps.fit(im, (w, h), Image.LANCZOS)
    back = Image.new('RGB', (w, h), im.getpixel((2, 2)))                 # contain: on the picture's own background
    im.thumbnail((w, h), Image.LANCZOS); back.paste(im, ((w - im.width)//2, (h - im.height)//2))
    return back


def make(steps=SIMPLE):
    n = len(steps); W, H = 2*M + n*P + (n - 1)*GAP, 2*M + P + CAP
    page = Image.new('RGB', (W, H), PAPER); d = ImageDraw.Draw(page)
    missing = []
    for i, (pics, caption) in enumerate(steps):
        x = M + i*(P + GAP); k = len(pics); h = (P - (k - 1)*SPLIT)//k
        for j, (stem, mode) in enumerate(pics):
            y = M + j*(h + SPLIT); path = _find(stem)
            if not path: missing.append(stem)
            t = _tile(path, mode, stem, P, h)
            mask = Image.new('L', t.size, 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, P - 1, h - 1), R, fill=255)
            page.paste(t, (x, y), mask); d.rounded_rectangle((x, y, x + P - 1, y + h - 1), R, outline=EDGE, width=2)
        d.text((x + P/2, M + P + CAP/2 + 6), caption, fill=INK, font=_font(34), anchor='mm')
        if i < n - 1:                                                    # arrow to the next step
            ax, ay = x + P + GAP/2, M + P/2
            d.line((ax - 26, ay, ax + 10, ay), fill=SOFT, width=8)
            d.polygon([(ax + 28, ay), (ax + 4, ay - 18), (ax + 4, ay + 18)], fill=SOFT)
    os.makedirs(os.path.dirname(OUT), exist_ok=True); page.save(OUT, optimize=True)
    return OUT, missing


if __name__ == '__main__':
    out, missing = make(STEPS if '--steps' in sys.argv else SIMPLE)
    print('wrote', out)
    if missing: print('still missing in docs/pipeline/:', ', '.join(missing))
