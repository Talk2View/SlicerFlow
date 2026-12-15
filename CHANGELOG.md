# Changelog

What changed in each version of Talk2View, newest first. Add a line under **Unreleased**
with every change users would notice; `scripts/release.sh` moves those lines under the
version it ships, and they become that version's GitHub release notes. Versions follow
[Semantic Versioning](https://semver.org): fixes raise the last number, new features the
middle one, and changes that break what users rely on the first.

## Unreleased

## 1.0.0 (2026-12-15)

- The first release in 3D Slicer's Extensions Manager: an AI assistant that chats in a
  panel beside your views and loads data, sets layouts and views, thresholds and measures
  segments, places markups and, when you allow it, looks at a screenshot of a view.
- The chat opens only when you press **Start chat** in the Talk2View module, under a short
  list of what it sends and links to the Terms of Use and Privacy Policy.
- The module panel says when a new version is out, with an **Update** button, and shows
  the version and commit you run.
- Large sample data downloads no longer freeze Slicer: the progress shows in the status
  bar.

