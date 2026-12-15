#!/usr/bin/env bash
# Ship a new version: raise VERSION, commit, tag vX.Y.Z, and move `release` to it. Slicer's
# build servers rebuild the extension from `release` each night, and Slicer offers that
# build to users as an update the next day (see "Release" in DEVELOPING.md).
#
#   scripts/release.sh 1.0.1
#
# X.Y.Z: raise Z for fixes, Y for new features, X for changes that break what users rely
# on. Run it on an up-to-date, clean `main` whose tests and CI pass.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo"
config="Talk2View/Talk2ViewLib/config.py"

NEW="${1:-}"
if ! [[ "$NEW" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "usage: scripts/release.sh X.Y.Z" >&2
  exit 2
fi
OLD="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$config")"
if [ "$(git rev-parse --abbrev-ref HEAD)" != "main" ]; then
  echo "Release from main (this is $(git rev-parse --abbrev-ref HEAD))." >&2
  exit 1
fi
if [ -n "$(git status --porcelain)" ]; then
  echo "Commit or stash your changes first." >&2
  exit 1
fi
git fetch --quiet origin
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]; then
  echo "main is not the same as origin/main: pull or push first." >&2
  exit 1
fi
if git rev-parse --quiet --verify "refs/tags/v$NEW" >/dev/null; then
  echo "v$NEW is already a tag." >&2
  exit 1
fi

if [ "$NEW" != "$OLD" ]; then
  sed -i.bak "s/^VERSION = \".*\"$/VERSION = \"$NEW\"/" "$config" && rm -f "$config.bak"
  git commit --quiet -m "Release $NEW" -- "$config"
fi
git tag -a "v$NEW" -m "Talk2View $NEW"
git push --quiet origin main "v$NEW"
git push --quiet origin main:release
echo "Shipped $NEW ($(git rev-parse --short HEAD)): users are offered it once Slicer's nightly build has run."
