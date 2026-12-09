#!/usr/bin/env bash
# Usage: ./setup_github.sh <github-username> [repo-name]
# Creates a PUBLIC GitHub repo, fixes the Colab links and pushes everything.
set -e
USER_NAME="${1:?Usage: ./setup_github.sh <github-username> [repo-name]}"
REPO="${2:-tgvidbot}"

sed -i.bak "s#YOUR_USERNAME/tgvidbot#${USER_NAME}/${REPO}#g" README.md colab_deploy.ipynb
rm -f README.md.bak colab_deploy.ipynb.bak

git init -b main
git add .
git commit -m "Initial commit: Telegram video downloader bot"

if command -v gh >/dev/null 2>&1; then
  gh repo create "${USER_NAME}/${REPO}" --public --source=. --push
else
  git remote add origin "https://github.com/${USER_NAME}/${REPO}.git"
  echo
  echo "gh CLI nahi mila. GitHub par '${REPO}' naam ka PUBLIC repo banao, phir chalao:"
  echo "  git push -u origin main"
fi
echo
echo "Colab link: https://colab.research.google.com/github/${USER_NAME}/${REPO}/blob/main/colab_deploy.ipynb"
