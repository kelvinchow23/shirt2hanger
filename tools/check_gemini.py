"""Check the Gemini key in .env: lists the Flash-Lite models it can call and sends one tiny request.
Never prints the key.    python tools/check_gemini.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
import requests
import vision

if not vision.has_key():
    sys.exit('No GEMINI_API_KEY found. Put it in .env next to app.py (see README).')
models = vision.list_models()
lite = sorted(m['name'].removeprefix('models/') for m in models if 'flash-lite' in m['name'])
print('Flash-Lite models this key can call:', ', '.join(lite) or 'none')
print('Model the app uses:', vision.model())
r = requests.post(f'{vision.API}/models/{vision.model()}:generateContent', timeout=60,
                  headers={'x-goog-api-key': os.environ['GEMINI_API_KEY']},
                  json={'contents': [{'parts': [{'text': 'Reply with the single word OK.'}]}]})
if r.status_code == 200:
    print('Test request: OK, the model answered:', r.json()['candidates'][0]['content']['parts'][0]['text'].strip()[:40])
else:
    try: msg = r.json()['error']['message']
    except Exception: msg = r.text
    print('Test request failed (%d): %s' % (r.status_code, msg[:300]))
