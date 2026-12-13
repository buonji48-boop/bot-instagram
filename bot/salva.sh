#!/usr/bin/env bash
# Salva nel repository le foto spostate e lo stato del bot.
set -e
git config user.name "bot-instagram"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add -A contenuti stato
if git diff --cached --quiet; then
  echo "Niente da salvare."
  exit 0
fi
git commit -m "$1"
for i in 1 2 3; do
  git pull --rebase && git push && exit 0
  sleep 5
done
exit 1
