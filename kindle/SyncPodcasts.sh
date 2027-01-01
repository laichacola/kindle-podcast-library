#!/bin/sh
# Name: 同步 Notion Podcast (Sync Podcasts)
# Author: Kindle Podcast Library
#
# Put this file in /mnt/us/documents/SyncPodcasts.sh on your Kindle.
# Tap it in your Kindle library (with Wi-Fi on) to pull ALL new Huberman Lab &
# All-In Podcast EPUBs straight into /mnt/us/documents/Podcasts/.

BASE_URL="https://laichacola.github.io/kindle-podcast-library"
DEST_ROOT="/mnt/us/documents/Podcasts"
STATE_FILE="$DEST_ROOT/.synced_hashes"

mkdir -p "$DEST_ROOT/Huberman Lab" "$DEST_ROOT/All-In Podcast"
touch "$STATE_FILE"

TMP_MANIFEST="/tmp/podcast_manifest.json"
curl -fsSL "$BASE_URL/manifest.json" -o "$TMP_MANIFEST" || {
  echo "Failed to fetch manifest from $BASE_URL"
  exit 1
}

# Parse simple manifest entries with busybox awk/sed (no jq/python needed on Kindle!)
grep -E '"(folder|slug|epub|sha256)"' "$TMP_MANIFEST" | sed 's/^[[:space:]]*//' | awk -F'"' '
  /"folder"/ { folder=$4 }
  /"slug"/   { slug=$4 }
  /"epub"/   { epub=$4 }
  /"sha256"/ { sha=$4; print folder "|" slug "|" epub "|" sha }
' | while IFS='|' read -r folder slug epub sha; do
  target="$DEST_ROOT/$folder/$slug.epub"
  if [ -f "$target" ] && grep -q "^$slug:$sha$" "$STATE_FILE"; then
    continue
  fi
  echo "Downloading: $folder/$slug.epub"
  if curl -fsSL "$BASE_URL/$epub" -o "$target.tmp"; then
    mv "$target.tmp" "$target"
    grep -v "^$slug:" "$STATE_FILE" > "$STATE_FILE.new" 2>/dev/null || true
    echo "$slug:$sha" >> "$STATE_FILE.new"
    mv "$STATE_FILE.new" "$STATE_FILE"
  else
    rm -f "$target.tmp"
  fi
done

rm -f "$TMP_MANIFEST"
echo "All podcasts synced!"
