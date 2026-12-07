#!/bin/bash

# Fetch D&D 5e API data and cache it locally
# This script fetches all D&D 5e API endpoints and stores them as JSON files
#
# The deploy workflow runs this before publishing, so a partial or empty result
# here would ship broken data to the live site. Every endpoint is fetched to a
# temp folder and validated first; data/ is only written once the whole set
# has arrived, so it is never a mix of fresh and missing files.
#
# Fallback: if any API request fails and DND_FALLBACK_URL is set (the deploy
# workflow sets it to the live site's /data), the whole set and its meta.json
# are taken from there instead, so an API outage doesn't block the deploy and
# the site keeps serving the last good copy, with its real sync date. Exits 1
# only if both sources fail.

set -euo pipefail

# DND_API_URL overrides the source (e.g. to simulate an outage when testing).
# Rules version: the 2024 (SRD 5.2) data. rpg.js reads the same version for
# its live lookups (DND_API_VERSION) — keep the two in step.
API_VERSION="2024"
BASE_URL="${DND_API_URL:-https://www.dnd5eapi.co/api/$API_VERSION}"
DATA_DIR="data"

# Create data directory if it doesn't exist
mkdir -p "$DATA_DIR"

TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT

# Define all endpoints to fetch
declare -a ENDPOINTS=(
  "ability-scores"
  "alignments"
  "backgrounds"
  "classes"
  "conditions"
  "damage-types"
  "equipment-categories"
  "equipment"
  "feats"
  "features"
  "languages"
  "magic-items"
  "magic-schools"
  "monsters"
  "poisons"
  "proficiencies"
  "species"
  "skills"
  "spells"
  "subclasses"
  "subspecies"
  "traits"
  "weapon-mastery-properties"
  "weapon-properties"
)

warn() {
  # Shows as an annotation on the run page when running in GitHub Actions.
  if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
    echo "::warning title=D&D data::$1"
  else
    echo "Warning: $1" >&2
  fi
}

# fetch_all BASE SUFFIX: fetch every endpoint from BASE/<endpoint>SUFFIX into
# $TMP_DIR, validating each as an index document. Returns 1 on the first
# failure.
fetch_all() {
  local base="$1" suffix="$2" endpoint raw
  for endpoint in "${ENDPOINTS[@]}"; do
    echo "Fetching $endpoint..."
    raw="$TMP_DIR/$endpoint.raw"
    # --fail turns a 4xx/5xx into a non-zero exit instead of saving the error body.
    if ! curl --fail --retry 3 --retry-delay 2 --retry-connrefused --max-time 60 -sS \
         "$base/$endpoint$suffix" -o "$raw"; then
      echo "Failed to fetch $base/$endpoint$suffix" >&2
      return 1
    fi
    # An empty or malformed body would otherwise be written out as a zero-byte
    # file that still passes response.ok in the browser.
    if ! jq -e 'has("count") and has("results")' "$raw" >/dev/null 2>&1; then
      echo "Unexpected response for $endpoint (not a JSON index document)" >&2
      return 1
    fi
  done
}

echo "Fetching D&D 5e API data..."
SOURCE="api"
if ! fetch_all "$BASE_URL" ""; then
  if [ -z "${DND_FALLBACK_URL:-}" ]; then
    echo "D&D 5e API fetch failed and no DND_FALLBACK_URL is set." >&2
    exit 1
  fi
  warn "D&D 5e API fetch failed; deploying the copy currently live at $DND_FALLBACK_URL instead."
  rm -f "$TMP_DIR"/*.raw
  # Check the live copy's meta.json first: it must be the same rules version.
  # On the first deploy after a version change the live copy is still the
  # old one, and mixing versions breaks lookups.
  if ! curl --fail --retry 3 --retry-delay 2 --max-time 60 -sS "$DND_FALLBACK_URL/meta.json" -o "$TMP_DIR/meta.json" \
     || ! jq -e --arg v "$API_VERSION" 'has("synced_at") and has("entry_count") and .api_version == $v' "$TMP_DIR/meta.json" >/dev/null 2>&1; then
    warn "Fallback meta.json missing, invalid or not API version $API_VERSION; this deploy has no D&D data (rpg.html lookups will be unavailable)."
    exit 1
  fi
  if ! fetch_all "$DND_FALLBACK_URL" ".json"; then
    warn "Fallback to $DND_FALLBACK_URL also failed; this deploy has no D&D data (rpg.html lookups will be unavailable)."
    exit 1
  fi
  SOURCE="fallback"
fi

# Whole set validated: now write it.
for endpoint in "${ENDPOINTS[@]}"; do
  jq -c '.' "$TMP_DIR/$endpoint.raw" > "$DATA_DIR/$endpoint.json"
  echo "Saved $endpoint.json ($(jq -r '.count' "$TMP_DIR/$endpoint.raw") entries)"
done

if [ "$SOURCE" = "fallback" ]; then
  # Keep the live copy's own sync date, so the site doesn't claim fresh data.
  cp "$TMP_DIR/meta.json" "$DATA_DIR/meta.json"
  echo "Done (fallback): kept live data synced at $(jq -r '.synced_at' "$DATA_DIR/meta.json")."
  exit 0
fi

echo "Writing meta.json..."
# Sum only the endpoint files. Globbing $DATA_DIR would also pick up meta.json
# itself on a re-run.
ENTRY_COUNT=$(for endpoint in "${ENDPOINTS[@]}"; do
  jq '.count' "$DATA_DIR/$endpoint.json"
done | jq -s 'add')

jq -n --arg synced_at "$(date -u +"%Y-%m-%dT%H:%M:%SZ")" --argjson entry_count "$ENTRY_COUNT" \
  --arg api_version "$API_VERSION" \
  '{synced_at: $synced_at, entry_count: $entry_count, api_version: $api_version}' > "$DATA_DIR/meta.json"

echo "Done! $ENTRY_COUNT entries across ${#ENDPOINTS[@]} endpoints."
