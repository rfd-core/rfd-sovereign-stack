#!/usr/bin/env bash
set -euo pipefail

# Run inside your local rfd-core/redfeatherdynasty repository
git fetch origin
git checkout main
git pull origin main

git merge origin/fix/cloudflare-command-hub-access --no-edit
git merge origin/feat/cloudflare-operator-access --no-edit
git merge origin/feat/site-connectors-and-flow-fixes --no-edit

mkdir -p tehuti
git show oracle-golden-v1:index.html > tehuti/index.html
git show oracle-golden-v1:oracle-tehuti.js > tehuti/oracle-tehuti.js
git show oracle-golden-v1:oracle-counterpart.js > tehuti/oracle-counterpart.js
git show oracle-golden-v1:oracle-deck.json > tehuti/oracle-deck.json

git add tehuti/
git commit -m "chore: merge PRs #1-#3 and isolate standalone Oracle of Tehuti build" || true
git push origin main
echo "GitHub PRs merged and /tehuti isolated from oracle-golden-v1."
