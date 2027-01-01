#!/bin/sh
# Name: Sync Notion Podcasts
# Author: Kindle Podcast Library

BASE_URL="https://laichacola.github.io/kindle-podcast-library"
DEST_ROOT="/mnt/us/documents/Podcasts"
STATE_FILE="$DEST_ROOT/.synced_hashes"
CA_BUNDLE="/mnt/us/koreader/data/ca-bundle.crt"

if [ -f "$CA_BUNDLE" ]; then
  CURL_OPTS="--cacert $CA_BUNDLE -fsSL"
else
  CURL_OPTS="-fsSL"
fi

mkdir -p "$DEST_ROOT/Huberman Lab" "$DEST_ROOT/All-In Podcast"
touch "$STATE_FILE"

echo "Checking for new Notion podcasts..."
TMP_MANIFEST="/tmp/podcast_manifest.json"
curl $CURL_OPTS "$BASE_URL/manifest.json" -o "$TMP_MANIFEST" || {
  echo "Sync failed: check Wi-Fi connection."
  sleep 3
  exit 1
}

COUNT=0
grep -E '"(folder|slug|epub|sha256)"' "$TMP_MANIFEST" | sed 's/^[[:space:]]*//' | awk -F'"' '
  /"folder"/ { folder=$4 }
  /"slug"/   { slug=$4 }
  /"epub"/   { epub=$4 }
  /"sha256"/ { sha=$4; print folder "|" slug "|" epub "|" sha }
' > /tmp/podcast_list.txt

while IFS='|' read -r folder slug epub sha; do
  target="$DEST_ROOT/$folder/$slug.epub"
  if [ -f "$target" ] && grep -q "^$slug:$sha$" "$STATE_FILE"; then
    continue
  fi
  echo "Downloading: $slug"
  if curl $CURL_OPTS "$BASE_URL/$epub" -o "$target.tmp"; then
    mv "$target.tmp" "$target"
    grep -v "^$slug:" "$STATE_FILE" > "$STATE_FILE.new" 2>/dev/null || true
    echo "$slug:$sha" >> "$STATE_FILE.new"
    mv "$STATE_FILE.new" "$STATE_FILE"
    COUNT=$((COUNT + 1))
  else
    rm -f "$target.tmp"
    echo "Failed: $slug"
  fi
done < /tmp/podcast_list.txt

rm -f "$TMP_MANIFEST" /tmp/podcast_list.txt
if [ "$COUNT" -eq 0 ]; then
  echo "Already up to date!"
else
  echo "Done! Downloaded $COUNT new episode(s)."
fi
sleep 2
