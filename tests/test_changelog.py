"""CHANGELOG.md, as scripts/release.sh reads and rewrites it."""

import os

import pytest

import changelog
from conftest import REPO

TEXT = """# Changelog

Intro.

## Unreleased

- Fixed a thing.
- Added another.

## 1.0.0 (2026-12-01)

- The first release.
"""


def test_unreleased_is_what_waits_under_its_heading():
    assert changelog.unreleased(TEXT) == "- Fixed a thing.\n- Added another."


def test_an_empty_unreleased_is_nothing():
    assert changelog.unreleased(TEXT.replace("- Fixed a thing.\n- Added another.\n", "")) == ""


def test_release_moves_the_notes_under_the_version_and_leaves_unreleased_empty():
    text = changelog.release(TEXT, "1.0.1", "2026-12-15")
    assert changelog.unreleased(text) == ""
    assert changelog.notes(text, "1.0.1") == "- Fixed a thing.\n- Added another."
    assert changelog.notes(text, "1.0.0") == "- The first release."
    assert text.index("## Unreleased") < text.index("## 1.0.1 (2026-12-15)") < text.index("## 1.0.0")
    assert "\n\n\n" not in text


def test_release_refuses_nothing_to_release_and_a_version_twice():
    with pytest.raises(ValueError, match="nothing under"):
        changelog.release(changelog.release(TEXT, "1.0.1", "2026-12-15"), "1.0.2", "2026-12-16")
    with pytest.raises(ValueError, match="already"):
        changelog.release(TEXT, "1.0.0", "2026-12-15")


def test_notes_of_an_unknown_version_is_an_error():
    with pytest.raises(ValueError, match="not in the changelog"):
        changelog.notes(TEXT, "9.9.9")


def test_the_repository_changelog_has_an_unreleased_section():
    with open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8") as fh:
        assert "\n## Unreleased\n" in fh.read()
