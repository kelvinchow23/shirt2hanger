"""Draw one motif as a flat cartoon with an open image model (FLUX.1-schnell). Only the text description is sent,
never the photo. Gemini's own image models would see the photo, but their free tier allows 0 requests.

Two free ways to run FLUX, picked by what is in .env:
- Cloudflare Workers AI (CF_ACCOUNT_ID + CF_API_TOKEN): a free account gets 10,000 'neurons' a day, enough for
  roughly 50-170 drawings depending on size and steps. Requests fail at the limit; nothing is billed.
- A Hugging Face Space (default, optional HF_TOKEN): a free account gets only about 5-8 drawings a day.
"""
import os, io, time, base64
import requests
from PIL import Image

SPACE = os.environ.get('FLUX_SPACE') or 'black-forest-labs/FLUX.1-schnell'
CF_MODEL = '@cf/black-forest-labs/flux-1-schnell'
STYLE = ('Cute flat emoji-style icon of a single {subject}. Oversized head, big simple eyes, chunky body and thick '
         'legs, very few features, like a thick felt cut-out: big simple forms, only a few wide stripes, no thin lines '
         'and no small details anywhere. Only these flat colours for the figure: {colours}. Plain solid {background} '
         'background filling the whole image. No outlines, no white border, no sticker edge, no ground shadow, no '
         'shading, no gradients, no texture, no text. The whole figure is visible, centred, and fills about 80% of the image.')
_CLIENT = {}


def backend():
    return 'cloudflare' if os.environ.get('CF_ACCOUNT_ID') and os.environ.get('CF_API_TOKEN') else 'huggingface'


def name():
    return 'FLUX.1-schnell on ' + ('Cloudflare Workers AI' if backend() == 'cloudflare' else SPACE)


def _cloudflare(prompt, seed):
    url = 'https://api.cloudflare.com/client/v4/accounts/%s/ai/run/%s' % (os.environ['CF_ACCOUNT_ID'], CF_MODEL)
    r = requests.post(url, json={'prompt': prompt, 'steps': 4}, timeout=120,           # takes no seed: every call differs
                      headers={'Authorization': 'Bearer ' + os.environ['CF_API_TOKEN']})
    if r.status_code != 200:
        try: msg = '; '.join(e.get('message', '') for e in r.json().get('errors', []))
        except Exception: msg = r.text[:200]
        if r.status_code == 429 or 'allocation' in msg.lower() or 'limit' in msg.lower():
            raise RuntimeError('Cloudflare drawing quota used up for today: ' + msg)
        raise RuntimeError('Cloudflare %d: %s' % (r.status_code, msg[:200]))
    return Image.open(io.BytesIO(base64.b64decode(r.json()['result']['image']))).convert('RGB')


def _huggingface(prompt, seed, size):
    if 'c' not in _CLIENT:
        from gradio_client import Client
        _CLIENT['c'] = Client(SPACE, token=os.environ.get('HF_TOKEN') or None, verbose=False)
    res, _ = _CLIENT['c'].predict(prompt=prompt, seed=seed, randomize_seed=False, width=size, height=size,
                                  num_inference_steps=4, api_name='/infer')
    return Image.open(res['path'] if isinstance(res, dict) else res).convert('RGB')


def motif(subject, colour_names, background_name, seed=7, size=768):
    """-> (PIL image, prompt used, seconds)"""
    prompt = STYLE.format(subject=subject.strip().rstrip('.'), colours=', '.join(colour_names), background=background_name)
    t = time.time()
    img = _cloudflare(prompt, seed) if backend() == 'cloudflare' else _huggingface(prompt, seed, size)
    return img, prompt, time.time() - t
