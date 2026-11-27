# Shirt-matched folding coat hanger: project handoff

## What this is
A 3D-printed, **print-in-place folding coat hanger** (Bambu printers, AMS up to 4 colours) whose faces carry **0.8 mm colour inlays that match a shirt's pattern**.
The goal now is an app: **take a photo of a shirt, get a print-ready 3MF.**
Repo scaffold: `shirt2hanger/` (GitHub = source, Hugging Face Space = public app).

## Hanger geometry (hanger-good-v2)
- 5 parts: `yoke` (with hook), `inner_arm_L/R`, `outer_arm_L/R`. Print pose is folded, about 230 x 139 mm. Open span is about 386 mm.
- Shoulder pivots at (±54.7, 0). The arms fold 70° to print. Wrist pivots in print pose are at (±98.54, 43.84). The outer arms fold 90°.
- Open-pose wrist pivot (left): HM_OPEN = (-54.7 + 62·cos205°, 62·sin205°).
- Shoulder slope 25°, forearm 62 mm, hand 91.5 mm, arm width 36 mm, thickness 8 mm.
- Hinge: pin radius 7.3, 1.0 mm locking ridge, disc radius 12.5, 0.25 mm XY clearance, 2.6 mm plate, 0.4 mm z-gap, butt-seam hard stops.
- Edge break 0.6 mm on top and bottom outer edges, none at the bores.
- `bases/*.stl` are the exact plain parts, print pose, mm. They were recovered from saved exports, and the weights match Fusion: yoke 51.4 g, inner 21.4 g, outer 30.6 g.
- The original Fusion docs may be lost (closed unsaved "Untitled"). Need STEP or Fusion source before open-sourcing; ask the user.
- Bat variant (bat-hanger-v2) uses the same joints and hook, with bone/face inlays. Separate files in `Downloads\bat-hanger-v2_print\`.

## Print settings (all variants)
- 0.2 mm layers, 0.2 mm first layer.
- **Elephant foot compensation 0** (critical for the hinges).
- No supports. Thick bridges off. Arachne walls. Flush into infill on.
- Slot 1 = base colour.
- After printing, open the shoulders first, then the wrists.

## Pipeline (`core.py` + pattern scripts)
- `raw_bases()`: loads `bases/`.
- `canvases_tight(B)`: printable 2D faces per part. Takes mesh sections at z = 7.95 (top) and z = 0.05 (bottom), insets 0.8 mm from outer edges and only 0.4 mm from bores and pin gaps. Older `canvases()` used 0.8 everywhere.
- `to_print(part, g)` / `to_open(part, g)`: map 2D art between the hanging pose and the print pose. The right side is handled by mirroring.
- `build(design, layers, colours, B, outdir)`:
  - `layers[part]['top'|'bot'][colour]` is 2D geometry in the print pose.
  - Cuts the pockets (manifold3d), exports `{design}_{part}_{colour}.stl`, and writes one 3MF.
  - Uses `Metadata/model_settings.config` for the filament slots. Mesh orientation is fixed with `orient` / `invert`.
- `clean(g)`: removes slivers under about 0.9 mm and tiny pieces.
- Checks run after every build:
  - colour outside the part should be 0
  - colour/base overlap should be about 0 (boolean volumes)
- Previews: `preview.py` (cairosvg, print pose plus open pose) and `render.py` (Pillow, used by the app).
- Libraries: numpy, shapely, trimesh, manifold3d, scipy, networkx, cairosvg/Pillow, scikit-image (tracing).

## Design rules the user has settled on (follow these)
1. **Front and back must look identical.** The bottom shows the mirror image of the top.
   - *Exception:* the hook curls one way, so fill its front and back independently.
2. **No empty areas without a reason.** Pattern every visible surface on each face, whichever part owns it: hook, turning rings, pin heads, hinge plates underneath.
   - Lay out **one sheet per face across all parts** (in the open pose), then assign each piece to the part that contains it.
   - The old rule of "only area printable on both faces of the same part" caused unwanted blank discs. Don't use it.
3. **Motifs are always whole.** Never clipped by an edge or seam; drop or replace them instead.
   - Continuous patterns (grids, plaid, herringbone, stripes) may run to the edges and stay continuous across seams when hanging.
4. **Minimum feature size:** lines at least 1.0–1.2 mm. Check the stripes inside motifs too (zebra stripes fail below about 23 mm motif size).
5. **Lay out in the hanging (open) pose:** level and plumb like fabric, not tilted to the arms (unless it's a per-arm motif design).
6. **Even spacing:** centre figures go on the yoke under the hook. Keep motifs about 10 mm clear of the rounded tips.
7. **Hinge circles are simple:** fill the pin heads (stripes, dots or flower); no outline rings, no lone black dots.
8. **Max 4 colours.** Merge the shirt's minor colours.
9. **Same-size motifs within a design**, unless asked otherwise.

## Pattern catalog (done; 3MFs in `hanger-good-v2_patterns/`)
- dots, zebra (blue), raccoon (cartoon, original drawing), floral, windowpane (peach/blue, 17.5 mm pitch, 2 mm lines)
- shrug emoji `(ツ)`, shrug cartoon person (hook = hair)
- medallion lace (navy honeycomb with connector lines)
- plaid (plum/orange/gold/pale blue, 30 mm sett)
- zebra_shirt (grey-blue, 1 centre zebra plus evenly spaced 0/77/124/170 mm)
- herringbone (grey/navy, 6.5 x 13 mm bricks at 45°, 1.1 mm lines)
- ditsy_floral (grey-purple, orange/cream flowers plus green sprigs, about 290 motifs)

Herringbone and ditsy_floral use rule 2. **The older continuous patterns (windowpane, plaid, dots) still use the old both-faces rule and should be regenerated with `canvases_tight` and per-face sheets.**

## App status (`shirt2hanger/`)
- **Gradio `app.py`:** photo, then `vision.read_shirt`, then `patterns.layout`, then `core.build`, then preview and 3MF. Runs locally and as an HF Space. A GitHub Action (`sync-to-hf.yml`) deploys to the Space and needs the `HF_TOKEN` secret.
- `vision.py`:
  - **Colours:** k-means of the photo.
  - **With `GEMINI_API_KEY`:** Gemini (`gemini-2.5-flash` default) returns JSON with the type, colours, band sequence, `band_fraction` and `dot_fraction`. When the model's colours are used, they're trusted, because photo pixels are muddy under room light.
  - **Untested:** the live Gemini call (the sandbox couldn't reach Google).
- Supported types: plaid, check, windowpane, stripes, dots. **Not yet:** motif prints, herringbone, ditsy scatter. Port the new generators (herringbone, ditsy, zebra/motif placement) into `patterns.py`.
- Use **personal accounts and a personal key only.** The user's work API key must not be used.

## Motif prints: findings and plan
- Classic CV auto-tracing failed badly on the sketchy raccoon shirt: it found the blob and the colours, but lost the eyes and produced a blocky silhouette.
  - **Motif detection rule that worked:** many compact light blobs and no long thin runs means a motif print. FFT peakiness was unreliable.
  - **Instance picking:** a user tap works better than automatic.
- **Decision: motifs need an AI redraw.** Photo goes to the model as "flat cartoon, ≤3 palette colours, thick filled shapes, eyes as solid dots", producing SVG or flat PNG. Then trace, validate (1 mm rule), retry with feedback, and cache in a **motif library**.
- Seed the library from this project's designs: zebra, raccoon (lying/sitting), bat, flowers, shrug.
- No-key fallback: pick from the library, recoloured to the shirt.
- Candidates:
  - Gemini image model (free tier, PNG): trace it.
  - Recraft (SVG, limited free credits).
  - FLUX.1 schnell (local).
  - Free Gemini Flash writing SVG: likely rough.

## Next steps
1. Regenerate windowpane, plaid and dots with rule 2 (no blank hooks or joints).
2. Port the herringbone, ditsy scatter and motif placement generators into the app.
3. Build the motif path: AI redraw, then validate and retry, then the library cache. Add the "tap the motif" UI.
4. Test the Gemini key with the user's shirts; tune the prompt from `out/*/spec.json`.
5. Get STEP or Fusion source for the hanger. Publish:
   - the repo on GitHub (MIT code, CC BY or CC BY-NC geometry)
   - the HF Space
   - the hanger and patterns on MakerWorld, linking to the app
6. Later: consider pitching to Bambu MakerLab.

## User preferences (working style)
- Straight answers, no ego-pumping, don't ride their enthusiasm. Occasional swearing is fine. Prices in CAD.
- Fusion: fully constrained sketches, joints instead of Move, few user parameters, no transparent appearances, filleted "flowing" geometry.
