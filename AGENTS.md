# AGENTS.md

Instructions for any AI agent working in this repo. `CLAUDE.md` only imports this file.

## What this is
A 3D-printed, **print-in-place folding coat hanger** (any multi-colour printer; made for and printed on Bambu printers with an AMS, up to 4 colours) whose faces carry
**0.8 mm colour inlays that match a shirt's print**. The app: **take a photo of a shirt, get a print-ready 3MF.**
Gemini Flash-Lite (free tier) reads the photo. For continuous prints it draws one SVG repeat tile itself. For motif
prints it describes one motif, FLUX.1-schnell (a Hugging Face Space, free GPU quota) draws it, and the code traces it.
The code lays the result over the hanger.
GitHub (kelvinchow23/shirt2hanger) is the source; the public app is a free Render web service that redeploys on every
push to `main` (`render.yaml`, SETUP.md). Hugging Face Gradio Spaces need a PRO subscription since 2026.

## Rules for this repo
- Use **personal accounts and a personal API key only.** Never a work key.
- Keys live in `.env` (git-ignored) locally, or as secrets on the host. Never in code, a URL, a log or `out/`.
- **The app never asks for a key on a web page.** The public app uses only its own free Gemini key. Someone who wants
  their own key or model runs the app on their own computer and puts the key in `.env` (owner's decision, 2026-11-29:
  a hosted page that takes visitors' keys cannot prove it does not keep them). A public server ignores the provider
  choice (`app._cfg`).
  `vision.py` sends it in the `x-goog-api-key` header for that reason.
- Dependencies live in `pyproject.toml` and `uv.lock` (uv; no `requirements.txt`). Run things with `uv run`.
- Run `uv run pytest` before finishing a change. Report failures honestly. GitHub runs the tests on Windows,
  macOS and Linux on every push (`.github/workflows/tests.yml`).
- Line endings are LF (`.gitattributes`).

## Pipeline
| File | Job |
|---|---|
| `vision.py` | Photo -> Gemini -> JSON: `kind`, `base_colour`, `colours`, `colour_names`, `summary`; continuous adds `tile_mm` + `svg` (checked, sent back once with the problems); motif adds `motif_subject`, `motif_size_mm`, `motif_gap_mm`, then draws (redraws once with a new seed if too much was too thin). Model: `GEMINI_MODEL`, default `gemini-flash-lite-latest`. |
| `draw.py` | Motif description -> FLUX.1-schnell drawing. Cloudflare Workers AI when `CF_ACCOUNT_ID` + `CF_API_TOKEN` are set (free, about 50-170 a day), otherwise a Hugging Face Space via `gradio_client` (`FLUX_SPACE`, optional `HF_TOKEN`; a free account gets only about 5-8 a day). Only text leaves the machine, not the photo. Gemini's own image models have 0 free-tier quota (paid: about US$0.034 per image for 3.1 Flash-Lite Image). |
| `coach.py` | The drawing-coach loop, the default for motif prints: a vision model writes the motif as kawaii SVG at real size, the app renders how it prints (too-thin parts in red, beside the hanger) and sends that picture back, the model critiques and redraws, 2-3 rounds; an optional coaching note from the user steers it ("Redraw with my note" continues from the last drawing). Providers (`coach.PROVIDERS`): Gemini (free default: `COACH_GEMINI_MODEL`, default `gemini-flash-latest`; on 503 or 429 it moves on to `COACH_GEMINI_BACKUPS`, default `gemini-3.5-flash`), Claude, and one OpenAI-style adapter for OpenAI, xAI, Mistral, Groq, Together, Hugging Face, OpenRouter and Ollama. A chosen provider (Options in the local app, or `AI_PROVIDER` / `AI_MODEL` in `.env`) does the whole run, reading included; its key comes from `.env`. Only Gemini has been run live. If the coach fails, the free FLUX/cut-out routes take over. |
| `photo_motif.py` | The "trace" motif route (how the hand-made zebra was made): evens out the photo's lighting, splits it into the print's colours, finds whole repeated figures, and keeps the one that survives printing best at hanger size. Used when the AI says `motif_clean`; falls back to drawing. |
| `tile.py` | `parse()`: SVG -> flat colour regions in mm (painter's order; base-coloured shapes cut holes; strokes become outlines). `from_raster()`: drawing -> its colours matched one-to-one to the palette, background and specks dropped, edges smoothed, features under 1.2 mm removed, traced. `check()`: thin features, seams that do not line up (only a shape cut off at an edge counts; a band lying along an edge is seamless), motif sizes. |
| `patterns.py` | Tile -> inlay artwork per part and face. Continuous: one sheet per face, clipped to every part. Motif: whole motifs only (a traced drawing is one motif), the shirt's lattice first, then a fill pass at the shirt's spacing, placed in mirrored pairs so both arms match. |
| `core.py` | Hanger geometry, open <-> print pose maps, pocket cutting (manifold3d), STLs, 3MF with filament slots (`Metadata/model_settings.config`), build checks. |
| `render.py` | Preview PNG (front, and the back as seen from behind) and the tile PNG. |
| `pipeline.py` | Photo -> 3MF, shared by `app.py` (the web app) and `tools/run_photo.py`. Saves every run in `out/<name>/`. |
| change box | After a result, a short instruction redraws it: motifs through the coach, continuous tiles through `vision.revise_tile` (the AI gets the photo, its earlier tile and the instruction; the owner's wish comes before matching the photo). Nothing is hard-wired: by default the tile follows the photo. `pipeline.recolour` shows the same hanger in picked colours from the saved layout (`layout.pkl`), with no AI call and no new file, because the 3MF holds slots, not colours. |
| `app.py` + `web/index.html` | The web app, without Gradio (owner's decision, 2026-12-01: the page must flow, one thing at a time). `app.py` is a small FastAPI server: `POST /api/make` queues a run (one at a time on a worker thread), the page asks `GET /api/job/<id>` every second, `/files/<id>/<name>` hands out that run's PNGs and 3MF only. `web/index.html` is one hand-written page (no build step, no libraries) with five screens: what it does, add a photo, make it (options collapsed), wait, the hanger. The job id is in the page address, so a reload comes back to the hanger. |
| `tools/check_gemini.py` | Confirms the key works and lists the Flash-Lite models it can call. |
| `tools/pipeline_image.py` | Builds `docs/pipeline.png` for the README (shirt photo -> the preview stacked on the printed hanger; `--steps` gives all four steps in a row) from pictures in `docs/pipeline/` (git-ignored). |
| `tools/deploy_space.py` | Uploads the git-tracked files to a Hugging Face Space (`HF_WRITE_TOKEN` in `.env`). Unused while the app is on Render. |

Build checks (`core.build`, every run): colour outside the part ~0 mm³, colour/base overlap ~0 mm³, features thinner
than 0.9 mm ~0 mm². A run that fails them gives no download.

## Hanger geometry (hanger-good-v2)
- 5 parts: `yoke` (with hook), `inner_arm_L/R`, `outer_arm_L/R`. Print pose is folded, about 230 x 139 mm. Open span is about 386 mm.
- Shoulder pivots at (±54.7, 0). The arms fold 70° to print. Wrist pivots in print pose are at (±98.54, 43.84). The outer arms fold 90°.
- Open-pose wrist pivot (left): HM_OPEN = (-54.7 + 62·cos205°, 62·sin205°).
- Shoulder slope 25°, forearm 62 mm, hand 91.5 mm, arm width 36 mm, thickness 8 mm.
- Hinge: pin radius 7.3, 1.0 mm locking ridge, disc radius 12.5, 0.25 mm XY clearance, 2.6 mm plate, 0.4 mm z-gap, butt-seam hard stops.
- Edge break 0.6 mm on top and bottom outer edges, none at the bores.
- `bases/*.stl` are the exact plain parts, print pose, mm, recovered from saved exports. Weights match Fusion: yoke 51.4 g, inner 21.4 g, outer 30.6 g.
- The original Fusion design may be lost (closed unsaved "Untitled"). Only needed when the hanger itself changes.
- Printable faces: `core.canvases_tight()`, 0.8 mm in from outer edges, 0.4 mm from bores and pin gaps.

## Print settings (all variants)
- 0.2 mm layers, 0.2 mm first layer. **Elephant foot compensation 0** (critical for the hinges).
- No supports. Thick bridges off. Arachne walls. Flush into infill on. Slot 1 = base colour.
- After printing, open the shoulders first, then the wrists.

## Design rules (settled by the owner; follow these)
1. **Front and back look identical.** The bottom carries the mirror image of the top. Exception: the hook curls one
   way, so where only one face exists, fill it on its own.
2. **No empty areas without a reason.** Pattern every visible surface on each face, whichever part owns it: hook,
   turning rings, pin heads, hinge plates. Lay out one sheet per face across all parts (open pose), then assign each
   piece to the part that contains it. Never the old "printable on both faces of the same part" rule (blank discs).
3. **Motifs are always whole,** never clipped by an edge or seam; drop or replace them. Continuous patterns run to
   the edges and stay continuous across seams when hanging.
4. **Minimum feature 1.0-1.2 mm,** including stripes inside motifs.
5. **Lay out in the hanging (open) pose,** level and plumb like fabric, not tilted to the arms.
6. **Even spacing:** centre figures go on the yoke under the hook. Keep motifs about 10 mm clear of the rounded tips.
7. **Hinge circles are simple:** fill the pin heads; no outline rings, no lone dots.
8. **Max 4 colours.** Merge the shirt's minor colours.
9. **Same-size motifs within a design**, unless asked otherwise.

## Hand-made designs (before the app; 3MFs in the owner's Downloads)
dots, zebra, raccoon (original cartoon), floral, windowpane, shrug emoji and cartoon, medallion lace, plaid,
zebra_shirt, herringbone, ditsy_floral. Possible seeds for a motif library later.

## Status and next steps
- Done: SVG tiles for continuous prints, drawn-and-traced motifs, tile checks, per-face layout, motif placement,
  build checks, web app (FastAPI + one hand-written page), command-line runner, tests with faked AI and drawing answers.
- Tested 2026-11-27 on 4 shirts (zebra, raccoon, windowpane, plaid): Flash-Lite's own SVG drawings of animals are
  unusable, so motifs go through FLUX. Windowpane is close to the hand-made design after prompt fixes (scale for the
  hanger, judge dye colours not shadows); plaid has the right colours but is blockier than the real sett.
- FLUX on the 2 raw test drawings: clearly recognisable, but at 24-26 mm a zebra needs 5-6 wide stripes or the
  thin-feature cleanup erases them; the description now asks for that.
- Known gaps: motifs do not use the hook and leave gaps on the arms; daily limits per visitor and in total are in
  `app.py` (in memory, reset on restart); no fallback when a daily quota runs out; depends on a third-party FLUX Space being up (a ZeroGPU
  Space of our own would remove that and give each visitor their own quota).
- Option if FLUX is not faithful enough to the shirt's own drawing style: a paid Gemini image model, which sees the photo.
- How the earlier good motifs were made (claude.ai chat, Oct-Nov 2026): nothing was hand-drawn. Claude (Opus) drew
  them in code from an instruction like "cute cartoon raccoon like the shirt", rendered, looked and adjusted, with the
  owner coaching. Zebra: geometric, no outline, round-ended stripe strokes, 23 mm so most stripes print. Raccoon:
  kawaii, 1.2 mm black outline on every shape.
- Recreated 2026-11-27 with the same draw -> render (too-thin parts in red, hanger preview) -> critique -> redraw
  loop, by Claude in Claude Code: raccoon good after 3 rounds (2.6% too thin), zebra after 2 (2.5%). Files in
  `out/coach/`. Lessons: outline suits figures without stripes, not zebras; pointed ears + one mask band + light
  eyebrows + muzzle make it a raccoon not a panda; black paws/feet avoid thin grey rings.
- The owner does not want a motif library. The other routes (FLUX + trace + sticker outline, photo cut-out) stay as
  free fallbacks but do not reach this quality.
- The loop is in the app (`coach.py`). Live test 2026-11-28 with free Gemini 3.5 Flash: raccoon 12% -> 3% -> 3% too
  thin over 3 rounds (reads more lemur than raccoon: round ears, no outline), zebra 15% -> 4% in 2 rounds (clearly a
  zebra, head weakest). About 4-5 minutes and 4 requests per motif, so the free Flash allowance (~20 a day) covers
  about 4-5 motif hangers. The Claude provider is wired and tested with a faked model only; it needs a personal key.
- Published 2026-11-28: GitHub (MIT code, CC BY 4.0 geometry); app on Render's free plan (512 MB, 0.1 CPU: a motif
  hanger is about 40-50 s of CPU locally, so 7-8 min there plus the AI time). Later: MakerWorld.
