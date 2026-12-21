#!/bin/zsh
# Publish the Cinderfell wiki: copy player-safe notes from the vault, then push.
# GitHub rebuilds the site automatically (takes ~1-2 minutes).
set -e
cd "$(dirname "$0")"
python3 -I sync.py
git add -A
if git diff --cached --quiet; then
  echo "Nothing changed since the last publish."
  exit 0
fi
git commit -q -m "Update wiki $(date '+%Y-%m-%d %H:%M')"
git push -q
echo "Published. Live in a minute or two at https://gtt1994.github.io/cinderfell-wiki/"
