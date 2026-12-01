# Shirt to hanger

<a href="https://youtube.com/shorts/f9XoekcrVmE"><img src="https://i.ytimg.com/vi/f9XoekcrVmE/hq720.jpg" width="640" alt="Watch the video: 3D printing a coat hanger to match my entire closet"></a>

**[Watch the video](https://youtube.com/shorts/f9XoekcrVmE)** · **[Try the app](https://shirt2hanger.onrender.com)**

**Take a photo of your shirt. 3D print a matching hanger.**

The app generates a 3MF file for you to import into your 3D printer's slicer software to print: a **print-in-place
folding coat hanger** in the shirt's pattern, in up to 4 colours. It is free to try at https://shirt2hanger.onrender.com: 5 hangers per person per
day, and the free server takes about a minute to wake up.

Google Gemini Flash-Lite reads the photo. Stripes, checks and plaids it redraws itself as one repeating tile. Animals,
flowers and other figures are drawn by an AI as a cute cartoon motif: it draws in SVG at real size, the app shows it a
picture of how the drawing will print (too-thin parts in red, beside the hanger), and it critiques and redraws, 2-3
rounds. Once a hanger is made, type a short instruction to change it ("even stripes", "thicker lines", "navy base",
"pointier ears") and it is redrawn, or pick your filament colours to see how it will look (the 3MF holds no colours:
the filament in each slot decides). The free Gemini models do this by default; on your
own computer you can [use another AI with your own key](#use-your-own-ai-key-and-model). The app lays the result over
the hanger's faces (the back matches the front, motifs are never cut off) and cuts 0.8 mm inlay pockets.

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
5. Check the key: `uv run tools/check_gemini.py` (the first `uv run` takes a minute: it downloads Python and the libraries).
6. Start the app: `uv run app.py`, then open http://localhost:7860. The page takes you through it one step at a time:
   add a photo, make the hanger, wait, get the 3MF.

Or run photos without the app: `uv run tools/run_photo.py shirt1.jpg shirt2.jpg`. Results go to `out/<photo name>/`.
Run the tests with `uv run pytest`. The tests run on Windows, macOS and Linux on every push.

Stripes and checks use 1-2 free Flash-Lite requests. A motif uses about 4 more requests to the free Flash model, whose
free allowance is much smaller (about 20 a day when tested), so a free key covers about 4-5 motif hangers a day. On
the free tier, Google may use the photos to improve its products. Keep billing off on the key's Google project, or
every call is charged.

## Use your own AI key and model
The public app only uses its own free Gemini key and never asks for yours: a key typed into someone else's website
has to be trusted to that site. To use your own key or another model, run the app on your computer. The key goes in
your `.env` file, stays on your machine, and is sent only to the provider it belongs to.

| Provider | `.env` variable | Default model |
|---|---|---|
| Google Gemini | `GEMINI_API_KEY` | `gemini-flash-latest` |
| Anthropic Claude | `ANTHROPIC_API_KEY` | `claude-opus-5-5` |
| OpenAI | `OPENAI_API_KEY` | `gpt-6.2-sol` |
| xAI Grok | `XAI_API_KEY` | `grok-4.7` |
| Mistral | `MISTRAL_API_KEY` | `mistral-large-4-0` (open weights) |
| Groq | `GROQ_API_KEY` | `qwen/qwen3.8-27b` (open weights) |
| Together AI | `TOGETHER_API_KEY` | `Qwen/Qwen3.5-9B` (open weights) |
| Hugging Face | `HF_TOKEN` | `Qwen/Qwen3.8-27B` (open weights) |
| OpenRouter | `OPENROUTER_API_KEY` | none: type the model name, any of the hundreds it lists |
| Ollama (on your computer) | no key | `qwen3-vl:8b` (open weights, free, nothing leaves your machine) |

Add the key to `.env`, restart the app, and pick the provider under **Options** (shown once you have added a photo); type a model name there to use a
different one. Or set `AI_PROVIDER=openai` (and optionally `AI_MODEL=...`) in `.env` to use it for every run, including
`tools/run_photo.py`. The chosen model reads the photo and draws the pattern, so it must accept images.

Only Gemini has been run so far. The others are wired through the same code and tested with faked replies, and their
default model names come from the providers' docs on 2026-11-29: if one has been retired, type a current one.

## Printing
On a computer, the app's **Open in Bambu Studio** and **Open in OrcaSlicer** buttons send the 3MF straight to that
slicer (Bambu Studio first asks whether to open a file from this site). Phone apps such as Bambu Handy cannot slice a
3MF file: download it there, send it to your computer and open it in your slicer.

Or import the 3MF into your slicer and load the filament colours shown by the app (slot 1 is the base). It needs a
printer that can print several colours. The file was made for and printed from Bambu Studio, which reads which part
goes in which slot (OrcaSlicer uses the same format); in another slicer, give each part its slot yourself. 0.2 mm layers,
elephant foot compensation 0, no supports, thick bridges off. After printing, open the shoulders first, then the wrists.

## Licence
- Code: MIT.
- Hanger geometry (`bases/`): CC BY 4.0.
