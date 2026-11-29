# Publishing: GitHub (source) + Render (the app people use)

- Source: https://github.com/kelvinchow23/shirt2hanger
- App: a free Render web service, set up by `render.yaml` (https://shirt2hanger.onrender.com)

Use personal accounts and personal keys for all of this, kept separate from work.

## Setting up the app on Render (once)
1. Sign in at https://render.com with the GitHub account that owns the repo.
2. **New > Blueprint**, pick `kelvinchow23/shirt2hanger`. Render reads `render.yaml`.
3. It asks for the keys marked `sync: false`. Paste them there, never in a file:
   - `GEMINI_API_KEY`: required (reads the photo, draws tiles and motifs).
   - `CF_ACCOUNT_ID`, `CF_API_TOKEN`: fallback motif drawings (Cloudflare Workers AI, free).
4. **Apply**. The first build takes a few minutes. After that, every push to `main` redeploys the app.

Visitors who choose Claude paste their own Anthropic key; it is used for that request only.

## The free plan
- 512 MB of memory and 0.1 CPU. A motif hanger takes 10-15 minutes there (stripes and checks 2-3), and one run
  goes at a time, with at most 12 waiting.
- The service sleeps after 15 minutes without visitors; the next visit takes about a minute to wake it.
- Each visitor gets 5 hangers a day and the app 40 in total (`RUNS_PER_VISITOR_PER_DAY`, `RUNS_PER_DAY` as
  environment variables change them; 0 = no limit). Counts reset at midnight UTC and when the service restarts.
- Everyone's runs use the owner's free Gemini quota. Keep billing off on that key's Google project, so running out
  means errors, not charges.
- If it runs out of memory or is too slow: Render's paid Starter plan, or a Hugging Face Space (Gradio Spaces need a
  PRO subscription since 2026; `uv run tools/deploy_space.py --create` with `HF_WRITE_TOKEN` in `.env`; a Space also needs its front matter back at the top of the README and a `requirements.txt`,
  made with `uv export --no-dev --no-hashes -o requirements.txt`).
