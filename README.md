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

Google Gemini Flash-Lite reads the photo. Stripes, checks and plaids it redraws itself as one repeating tile. For
animals, flowers and other figures it describes one motif, and an open image model (FLUX.1-schnell, on Hugging Face)
draws it. The app cleans the drawing up for printing, lays it over the hanger's faces (the back matches the front,
motifs are never cut off) and cuts 0.8 mm inlay pockets.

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
   For motif prints, also make a free Hugging Face account and paste a "Read" token from
   https://huggingface.co/settings/tokens after `HF_TOKEN=`. Without it, the drawing quota runs out after a couple of tries.
4. Check the key: `python tools/check_gemini.py`
5. Start the app: `python app.py`, then open http://localhost:7860

Or run photos without the app: `python tools/run_photo.py shirt1.jpg shirt2.jpg`. Results go to `out/<photo name>/`.

The free tier allows a few hundred requests a day (each hanger uses 1-2). On the free tier, Google may use the photos
to improve its products. Keep billing off on the key's Google project, or every call is charged.

## Photos that work best
Lay the shirt flat, fill the frame with the print, use even light, and avoid folds and shadows.

## Printing
Open the 3MF in Bambu Studio and set the filament colours shown by the app (slot 1 is the base). 0.2 mm layers,
elephant foot compensation 0, no supports, thick bridges off. After printing, open the shoulders first, then the wrists.

## Licence
- Code: MIT.
- Hanger geometry (`bases/`): CC BY 4.0.
