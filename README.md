---
title: Shirt to Hanger
emoji: 👔
colorFrom: blue
colorTo: indigo
sdk: gradio
app_file: app.py
pinned: false
license: mit
---

# Shirt to hanger

Take a photo of a shirt and get a **print-in-place folding coat hanger** in the shirt's pattern, as a 3MF ready for Bambu Studio with up to 4 colours.

Supported now: **plaid, check, windowpane, stripes, dots**. Next: motif prints (animals, florals) through an AI redraw step and a motif library.

## Run locally
```
pip install -r requirements.txt
python app.py
```
Optional: set `GEMINI_API_KEY` (free from https://aistudio.google.com) for automatic pattern detection. Without it, pick the pattern type yourself.

## How it works
| File | Job |
|---|---|
| `vision.py` | Photo colours (k-means). With a key, Gemini returns the pattern type and band structure as JSON (`GEMINI_MODEL`, default `gemini-2.5-flash`). |
| `patterns.py` | Lays the pattern over the hanger as it hangs. Uses only area printable on both faces, keeps lines at least 1.2 mm, and puts identical art front and back. |
| `core.py` | Cuts 0.8 mm inlay pockets into the 5 parts in `bases/` and writes per-colour meshes plus a 3MF with filament slots. |
| `render.py` | Preview image. |

## Design rules
- Inlays are 0.8 mm deep on both faces.
- The bottom face mirrors the top of its twin part, so the hanger looks identical from both sides.
- Motifs are always whole. Continuous patterns may run to the edges.
- Nothing is thinner than 1.0-1.2 mm.
- Hinge rings stay plain; the hinge pin heads may carry art.

## Licence
- Code: MIT.
- Hanger geometry (`bases/`): CC BY 4.0 (change if you prefer CC BY-NC).
