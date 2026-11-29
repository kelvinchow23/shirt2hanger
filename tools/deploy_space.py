"""Upload the app to its Hugging Face Space (the public app people use).

Uploads only files that git tracks, so .env, out/ and photos/ never leave this computer. Binary files (the STLs) go up
through the Hub's large-file storage automatically. Needs a Hugging Face token with write access in HF_WRITE_TOKEN:
in .env locally, or a repository secret in GitHub Actions. Never put the token on the command line.
    uv run tools/deploy_space.py            # update the Space
    uv run tools/deploy_space.py --create   # create it first (public, Gradio, free CPU)"""
import os, sys, subprocess
from dotenv import load_dotenv
from huggingface_hub import HfApi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPACE = os.environ.get('HF_SPACE') or 'kthchow/shirt-to-hanger'
KEEP = {'.gitattributes'}                       # the Space's own file (large-file rules); never overwritten or deleted
SKIP = ('.github/',)                            # not needed on the Space


def tracked():
    out = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split('\n')
    files = [f for f in out if f and f not in KEEP and not f.startswith(SKIP)]
    assert not any(os.path.basename(f) == '.env' for f in files), '.env must never be uploaded'
    return files


def main():
    load_dotenv(os.path.join(ROOT, '.env'))
    token = os.environ.get('HF_WRITE_TOKEN')
    if not token: sys.exit('Set HF_WRITE_TOKEN (a Hugging Face token with write access) in .env first.')
    api = HfApi(token=token)
    if '--create' in sys.argv:
        api.create_repo(SPACE, repo_type='space', space_sdk='gradio', private=False, exist_ok=True)
    files = tracked()
    stale = [f for f in api.list_repo_files(SPACE, repo_type='space') if f not in files and f not in KEEP]
    sha = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    info = api.upload_folder(repo_id=SPACE, repo_type='space', folder_path=ROOT, allow_patterns=files,
                             delete_patterns=stale or None, commit_message='Deploy %s' % sha)
    print('Uploaded %d files, removed %d. Space: https://huggingface.co/spaces/%s' % (len(files), len(stale), SPACE))
    print('Commit:', info.commit_url if hasattr(info, 'commit_url') else info)


if __name__ == '__main__':
    main()
