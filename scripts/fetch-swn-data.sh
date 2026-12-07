#!/bin/bash

# Fetch the octopusnz/swn Obsidian vault (Stars Without Number campaign notes)
# and build the local content bundle served by swn/index.html.
#
# This is a MANUAL sync, run locally whenever the campaign vault changes —
# it is not wired into the automated deploy workflow. Re-run and commit the
# result to publish updates.

set -euo pipefail

SOURCE_REPO="https://github.com/octopusnz/swn.git"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUTPUT_DIR="$REPO_ROOT/swn/content"
CLONE_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "$CLONE_DIR"
}
trap cleanup EXIT

# Prefer the project venv (see requirements.txt); $PYTHON overrides. A
# venv whose interpreter has been removed (e.g. Homebrew upgraded Python)
# isn't executable, so this falls back to python3 and the check below then
# says exactly what's missing instead of failing mid-build.
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$REPO_ROOT/.venv/bin/python3" ]; then
    PYTHON="$REPO_ROOT/.venv/bin/python3"
  else
    PYTHON="python3"
  fi
fi
if ! "$PYTHON" -c 'import yaml, PIL, markdown' 2>/dev/null; then
  echo "Error: $PYTHON can't import the SWN build dependencies (PyYAML, Pillow, Markdown)." >&2
  echo "Set up the project venv, then re-run:" >&2
  echo "  python3 -m venv --clear .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

echo "Cloning $SOURCE_REPO..."
git clone --depth 1 --quiet "$SOURCE_REPO" "$CLONE_DIR"

echo "Building swn content manifest..."
"$PYTHON" "$SCRIPT_DIR/build_swn_manifest.py" "$CLONE_DIR" "$OUTPUT_DIR"

echo "Building static campaign pages and sitemap..."
"$PYTHON" "$SCRIPT_DIR/build_swn_static_pages.py" "$REPO_ROOT"

echo "Done! Review changes under swn/content/ and sitemap.xml, and commit them to publish."
echo "(The generated swn/<Folder>/<Name>/ pages themselves are gitignored — .github/workflows/static.yml rebuilds them fresh on every deploy.)"
