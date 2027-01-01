#!/bin/zsh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
BASE_URL="${1:-https://laichacola.github.io/kindle-podcast-library}"

python3 "$ROOT/rebuild_catalog.py" --docs "$ROOT/docs" --base-url "$BASE_URL"

cd "$ROOT"
git add docs
if git diff --cached --quiet; then
  echo "No new changes to publish."
  exit 0
fi

git commit -m "Update podcast EPUB library ($(date +%Y-%m-%d))"
git push origin main
echo "Published! Live in ~15s at: $BASE_URL/opds.xml"
