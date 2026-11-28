# Publishing: GitHub (source) + Hugging Face Space (the app people use)

## 1. GitHub
1. On github.com (personal account), click **New repository**, name it `shirt2hanger`, make it Public, and don't add a README.
2. In this folder:
```
git init
git add .
git commit -m "First version"
git branch -M main
git remote add origin https://github.com/YOUR-GITHUB-NAME/shirt2hanger.git
git push -u origin main
```

## 2. Hugging Face Space
1. Make a free account at huggingface.co.
2. Click **New Space**. Name it `shirt-to-hanger`, choose SDK **Gradio** and hardware **CPU basic (free)**, and make it Public.
3. **Settings -> Variables and secrets -> New secret**: add `GEMINI_API_KEY` = your personal Gemini key. This step is optional. Never put the key in the code.
4. **Settings -> Access Tokens** (on your HF profile): create a token with **write** access and copy it.

## 3. Link them (auto-deploy)
1. In the GitHub repo, go to **Settings -> Secrets and variables -> Actions -> New secret**: `HF_TOKEN` = the Hugging Face token.
2. Edit `.github/workflows/sync-to-hf.yml` and set `HF_SPACE: your-hf-username/shirt-to-hanger`, then commit and push.
3. From then on, every push to GitHub updates the Space. The first build takes a few minutes. The app link is
   `https://huggingface.co/spaces/your-hf-username/shirt-to-hanger`, and it works on a phone.

## Before the first push to the Space
- Hugging Face rejects binary files that are not stored with Git LFS. Run `git lfs track "*.stl"` and commit
  `.gitattributes` before the first push. (Not yet tested on a real Space.)
- Add a per-visitor rate limit to the app first, so one visitor cannot use the whole day's free quota.

## Notes
- Free Spaces go to sleep when unused. The first visit after a while takes about 30 s to wake up.
- If you set the Gemini key on a public Space, everyone's scans use your free quota. Watch it, or leave it out and let people pick the pattern type.
- Use personal accounts and a personal key for all of this, kept separate from work.
