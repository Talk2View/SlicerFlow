#!/usr/bin/env bash
# Ship a version to users (see "Release" in DEVELOPING.md):
#
#   scripts/release.sh 1.0.1          # from main, or from a hotfix/* branch
#
# 1. Checks, changing nothing: a clean tree equal to its origin branch, a number above the
#    last release, `release` able to fast-forward here, notes under "Unreleased" in
#    CHANGELOG.md, the unit tests (and the in-Slicer suite when SLICER_APP is set). Then it
#    shows what ships and asks.
# 2. Commits "Release X.Y.Z" (VERSION in config.py, the changelog), pushes it, and waits
#    for CI to pass on that very commit.
# 3. Pushes the tag vX.Y.Z and fast-forwards `release` to it in one atomic push, then
#    publishes the GitHub release with the changelog's notes.
#
# Slicer's build servers rebuild the extension from `release` each night, and Slicer offers
# the build as an update the next day. If CI fails, nothing is released: once CI passes on
# the "Release" commit, run the script again with the same number (it picks up from there).
# --yes skips the question (for scripts).
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo"
config="Talk2View/Talk2ViewLib/config.py"
workflow="tests.yml"

die() { echo "release: $*" >&2; exit 1; }
by_version() { sort -t. -k1,1n -k2,2n -k3,3n; }
# Whether version $1 comes after version $2.
after() { [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | by_version | tail -1)" = "$1" ]; }

NEW="" YES=0
for arg in "$@"; do
  case "$arg" in
    --yes) YES=1 ;;
    *) NEW="$arg" ;;
  esac
done
[[ "$NEW" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "usage: scripts/release.sh X.Y.Z [--yes]" >&2; exit 2; }

# 1. Checks. Nothing changes, here or on GitHub, until all of them pass.
command -v gh >/dev/null || die "this needs the GitHub CLI (gh)"
gh auth status >/dev/null 2>&1 || die "sign in to GitHub first: gh auth login"
branch="$(git rev-parse --abbrev-ref HEAD)"
case "$branch" in
  main | hotfix/*) ;;
  *) die "release from main, or from a hotfix/* branch (this is $branch)" ;;
esac
[ -z "$(git status --porcelain)" ] || die "commit or stash your changes first"
git fetch --quiet --tags origin
git rev-parse --quiet --verify "refs/remotes/origin/$branch" >/dev/null || die "push $branch first"
[ "$(git rev-parse HEAD)" = "$(git rev-parse "origin/$branch")" ] \
  || die "$branch is not the same as origin/$branch: pull or push first"
! git rev-parse --quiet --verify "refs/tags/v$NEW" >/dev/null || die "v$NEW is already released"

last="$(git tag --list 'v[0-9]*.[0-9]*.[0-9]*' | sed 's/^v//' | by_version | tail -1)"
[ -z "$last" ] || after "$NEW" "$last" || die "$NEW must come after $last, the last release"
OLD="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$config")"
[ "$NEW" = "$OLD" ] || after "$NEW" "$OLD" || die "$NEW is below VERSION in $config ($OLD)"

base=""
if git rev-parse --quiet --verify refs/remotes/origin/release >/dev/null; then
  base="origin/release"
  git merge-base --is-ancestor origin/release HEAD \
    || die "release has commits that $branch lacks: merge release into $branch first"
fi

if [ "$(git log -1 --format=%s)" = "Release $NEW" ]; then
  resume=1   # committed and pushed by an earlier run whose CI had not passed
  notes="$(python3 scripts/changelog.py notes "$NEW")"
else
  resume=0
  ! python3 scripts/changelog.py notes "$NEW" >/dev/null 2>&1 \
    || die "$NEW was committed earlier but never released: release the next number instead"
  notes="$(python3 scripts/changelog.py unreleased)" \
    || die "CHANGELOG.md has nothing under \"## Unreleased\": say what changed first"
fi

python3 scripts/check_cmake_lists.py >/dev/null || die "the CMake lists do not match the module's files"
scripts/unit-tests.sh -q >/dev/null || die "the unit tests fail (scripts/unit-tests.sh)"
if [ -n "${SLICER_APP:-}" ]; then
  scripts/slicer-tests.sh >/dev/null || die "the in-Slicer tests fail (scripts/slicer-tests.sh)"
else
  echo "Note: CI tests Linux and Windows. Set SLICER_APP to run the in-Slicer suite on this Mac too."
fi

echo
echo "Talk2View $NEW, from $branch at $(git rev-parse --short HEAD) (the last release: ${last:-none})"
if [ -n "$base" ]; then
  echo "Commits users have not had yet:"
  git log --format='  %h %s' "$base..HEAD"
fi
echo "Notes:"
printf '%s\n' "$notes" | sed 's/^/  /'
echo
if [ "$YES" != 1 ]; then
  [ -t 0 ] || die "not at a terminal: pass --yes to release without asking"
  read -r -p "Release $NEW to users? [y/N] " answer
  [[ "$answer" =~ ^[yY] ]] || die "stopped; nothing changed"
fi

# 2. The release commit, which CI tests before anyone gets it.
if [ "$resume" = 0 ]; then
  if [ "$NEW" != "$OLD" ]; then
    sed -i.bak "s/^VERSION = \".*\"$/VERSION = \"$NEW\"/" "$config" && rm -f "$config.bak"
  fi
  python3 scripts/changelog.py release "$NEW" "$(date +%Y-%m-%d)"
  git commit --quiet -m "Release $NEW" -- "$config" CHANGELOG.md
  git push --quiet origin "$branch"
fi
sha="$(git rev-parse HEAD)"
short="$(git rev-parse --short HEAD)"
run=""
for _ in $(seq 60); do
  run="$(gh run list --workflow "$workflow" --commit "$sha" --event push --limit 1 \
    --json databaseId --jq '.[0].databaseId // empty')"
  [ -n "$run" ] && break
  sleep 5
done
[ -n "$run" ] || die "CI never started on $short: check GitHub's Actions tab, then run this again"
echo "Waiting for CI on $short: $(gh run view "$run" --json url --jq .url)"
gh run watch "$run" --exit-status --interval 30 >/dev/null \
  || die "CI failed on $short, so nothing is released. Once it passes (rerun it if it was flaky), run this again; for a real bug, fix it and release the next number."

# 3. Release: the tag and `release` move together or not at all. Never force-push `release`.
git tag -a "v$NEW" -m "Talk2View $NEW"
git push --quiet --atomic origin "refs/tags/v$NEW" "HEAD:refs/heads/release" \
  || { git tag -d "v$NEW" >/dev/null; die "GitHub refused the push, so nothing is released"; }
notes_file="$(mktemp)"
trap 'rm -f "$notes_file"' EXIT
python3 scripts/changelog.py notes "$NEW" >"$notes_file"
gh release create "v$NEW" --verify-tag --title "Talk2View $NEW" --notes-file "$notes_file" >/dev/null \
  || echo "release: the GitHub release page failed; make it with gh release create v$NEW --verify-tag" >&2

echo "Released $NEW ($short). Slicer offers it to users after its next nightly build."
if [ "$branch" != main ]; then
  echo "Now bring the fix to main: git switch main && git pull && git merge --no-ff $branch && git push"
fi
