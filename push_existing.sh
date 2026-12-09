#!/usr/bin/env bash
# Push this project to the already-created repo knowfactlab-cell/Advanced_downloader
set -e
git init -b main
git add .
git commit -m "Initial commit: Telegram video downloader bot"
git remote add origin https://github.com/knowfactlab-cell/Advanced_downloader.git
git push -u origin main
echo "Colab: https://colab.research.google.com/github/knowfactlab-cell/Advanced_downloader/blob/main/colab_deploy.ipynb"
