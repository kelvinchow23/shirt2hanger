---
title: Shirt to Hanger
emoji: 👔
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 6.32.0
python_version: "3.12"
app_file: app.py
pinned: false
license: mit
---

# Shirt to hanger

Take a photo of a shirt and get a **print-in-place folding coat hanger** in the shirt's pattern, as a 3MF ready for
Bambu Studio with up to 4 colours.

**Try it:** https://shirt2hanger.onrender.com (free, 5 hangers per person per day; slow: the free server wakes in
about a minute and a motif takes 10-15 minutes).

Google Gemini Flash-Lite reads the photo. Stripes, checks and plaids it redraws itself as one repeating tile. Animals,
flowers and other figures are drawn by an AI as a cute cartoon motif: it draws in SVG at real size, the app shows it a
picture of how the drawing will print (too-thin parts in red, beside the hanger), and it critiques and redraws, 2-3
rounds. You can add a coaching note ("pointier ears") and redraw. The free Gemini Flash model draws by default; paste
your own Anthropic API key to have Claude draw instead (used for that request only, never stored). The app lays the
result over the hanger's faces (the back matches the front, motifs are never cut off) and cuts 0.8 mm inlay pockets.

Likeness is still rough: the free model's animals are recognizable but not always the right animal.

## Run it on your computer
1. Install Python 3.12 from python.org.
2. In this folder:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Get a free Gemini key at https://aistudio.google.com/apikey (personal Google account). Copy `.env.example` to
   `.env` and paste the key after `GEMINI_API_KEY=`. `.env` is ignored by git.
   Optional, for the fallback motif drawings (used when the drawing AI fails): a free Cloudflare Workers AI account
   (`CF_ACCOUNT_ID`, `CF_API_TOKEN`) or a Hugging Face "Read" token (`HF_TOKEN`). `.env.example` says where to get them.
   Optional: `ANTHROPIC_API_KEY` to have Claude draw motifs by default.
4. Check the key: `python tools/check_gemini.py`
5. Start the app: `python app.py`, then open http://localhost:7860

Or run photos without the app: `python tools/run_photo.py shirt1.jpg shirt2.jpg`. Results go to `out/<photo name>/`.

Stripes and checks use 1-2 free Flash-Lite requests. A motif uses about 4 more requests to the free Flash model, whose
free allowance is much smaller (about 20 a day when tested), so a free key covers about 4-5 motif hangers a day. On the free tier, Google may use the photos
to improve its products. Keep billing off on the key's Google project, or every call is charged.

## Photos that work best
Lay the shirt flat, fill the frame with the print, use even light, and avoid folds and shadows.

## Printing
Open the 3MF in Bambu Studio and set the filament colours shown by the app (slot 1 is the base). 0.2 mm layers,
elephant foot compensation 0, no supports, thick bridges off. After printing, open the shoulders first, then the wrists.

## Licence
- Code: MIT.
- Hanger geometry (`bases/`): CC BY 4.0.
