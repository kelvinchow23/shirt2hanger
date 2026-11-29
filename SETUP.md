# Publishing: GitHub (source) + Hugging Face Space (the app people use)

- Source: https://github.com/kelvinchow23/shirt2hanger
- App: https://huggingface.co/spaces/kthchow/shirt-to-hanger (Gradio, free CPU)

Use personal accounts and personal keys for all of this, kept separate from work.

## Deploying the Space
1. Create a Hugging Face token with **write** access (huggingface.co > Settings > Access Tokens) and paste it after
   `HF_WRITE_TOKEN=` in `.env`.
2. `python tools/deploy_space.py --create` the first time, then `python tools/deploy_space.py` after each change.
   It uploads only files that git tracks, so `.env`, `out/` and `photos/` stay on your computer. The STLs go up
   through the Hub's large-file storage on their own.
3. Optional, auto-deploy: in the GitHub repo, Settings > Secrets and variables > Actions > New secret, `HF_TOKEN` =
   the same write token. Every push to `main` then runs the same script (`.github/workflows/sync-to-hf.yml`).

## Space secrets (Space > Settings > Variables and secrets > New secret)
| Secret | Needed for |
|---|---|
| `GEMINI_API_KEY` | Required: reads the photo, draws tiles and motifs. |
| `CF_ACCOUNT_ID`, `CF_API_TOKEN` | Fallback motif drawings (Cloudflare Workers AI, free). |
| `HF_TOKEN` | Fallback when Cloudflare is not set (a read token is enough). |

Never put a key in the code. Visitors who choose Claude paste their own Anthropic key; it is used for that request only.

## Limits
- On the Space each visitor gets 5 hangers a day and the app 40 in total (`RUNS_PER_VISITOR_PER_DAY`,
  `RUNS_PER_DAY` as Space variables change them; 0 = no limit). Counts reset at midnight UTC and when the Space restarts.
- One run at a time, at most 12 waiting. A motif takes about 5 minutes.
- Everyone's runs use the owner's free Gemini quota. Keep billing off on that key's Google project, so running out
  means errors, not charges.
- Free Spaces sleep when unused. The first visit after a while takes about 30 s to wake up.
