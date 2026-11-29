# Shirt to hanger

<a href="https://youtube.com/shorts/f9XoekcrVmE"><img src="https://i.ytimg.com/vi/f9XoekcrVmE/hq720.jpg" width="640" alt="Watch the video: 3D printing a coat hanger to match my entire closet"></a>

**[Watch the video](https://youtube.com/shorts/f9XoekcrVmE)** · **[Try the app](https://shirt2hanger.onrender.com)**

**Take a photo of your shirt. Print a matching hanger.**

The app turns the photo into a **print-in-place folding coat hanger** in the shirt's pattern, as a 3MF ready for
Bambu Studio with up to 4 colours. It is free to try at https://shirt2hanger.onrender.com: 5 hangers per person per
day, and the free server takes about a minute to wake up.

Google Gemini Flash-Lite reads the photo. Stripes, checks and plaids it redraws itself as one repeating tile. Animals,
flowers and other figures are drawn by an AI as a cute cartoon motif: it draws in SVG at real size, the app shows it a
picture of how the drawing will print (too-thin parts in red, beside the hanger), and it critiques and redraws, 2-3
rounds. You can add a coaching note ("pointier ears") and redraw. The free Gemini Flash model draws by default; paste
your own Anthropic API key to have Claude draw instead (used for that request only, never stored). The app lays the
result over the hanger's faces (the back matches the front, motifs are never cut off) and cuts 0.8 mm inlay pockets.

Likeness is still rough: the free model's animals are recognizable but not always the right animal.

## Run it on your computer
Works on Windows, macOS and Linux. The steps are the same everywhere except the two marked lines. [uv](https://docs.astral.sh/uv/)
installs the right Python (3.12) and the libraries for you, so there is nothing to activate.

1. Install uv ([other ways](https://docs.astral.sh/uv/getting-started/installation/)), then open a new terminal:
   - Windows (PowerShell): `winget install --id=astral-sh.uv -e`
   - macOS and Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. Get the code (or download the ZIP from GitHub and open a terminal in the folder):
   ```
   git clone https://github.com/kelvinchow23/shirt2hanger
   cd shirt2hanger
   ```
3. Make your key file by copying the example:
   - Windows: `copy .env.example .env`
   - macOS and Linux: `cp .env.example .env`
4. Get a free Gemini key at https://aistudio.google.com/apikey (personal Google account). Open `.env` in a text editor
   and paste the key after `GEMINI_API_KEY=`. `.env` is ignored by git.
   Optional, for the fallback motif drawings (used when the drawing AI fails): a free Cloudflare Workers AI account
   (`CF_ACCOUNT_ID`, `CF_API_TOKEN`) or a Hugging Face "Read" token (`HF_TOKEN`). `.env.example` says where to get them.
   Optional: `ANTHROPIC_API_KEY` to have Claude draw motifs by default.
5. Check the key: `uv run tools/check_gemini.py` (the first `uv run` takes a minute: it downloads Python and the libraries).
6. Start the app: `uv run app.py`, then open http://localhost:7860

Or run photos without the app: `uv run tools/run_photo.py shirt1.jpg shirt2.jpg`. Results go to `out/<photo name>/`.
Run the tests with `uv run pytest`. The tests run on Windows, macOS and Linux on every push.

Stripes and checks use 1-2 free Flash-Lite requests. A motif uses about 4 more requests to the free Flash model, whose
free allowance is much smaller (about 20 a day when tested), so a free key covers about 4-5 motif hangers a day. On
the free tier, Google may use the photos to improve its products. Keep billing off on the key's Google project, or
every call is charged.

## Printing
Open the 3MF in Bambu Studio and set the filament colours shown by the app (slot 1 is the base). 0.2 mm layers,
elephant foot compensation 0, no supports, thick bridges off. After printing, open the shoulders first, then the wrists.

## Licence
- Code: MIT.
- Hanger geometry (`bases/`): CC BY 4.0.
