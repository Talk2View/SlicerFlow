#!/usr/bin/env python3
"""CHANGELOG.md for scripts/release.sh: what is waiting under "## Unreleased", moving it
under a version's heading, and the notes of a version (for its GitHub release).

    scripts/changelog.py unreleased                 # prints it; exits 1 when there is none
    scripts/changelog.py release 1.0.1 2026-12-15   # rewrites CHANGELOG.md
    scripts/changelog.py notes 1.0.1                # prints that version's notes
"""

import os
import re
import sys

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CHANGELOG.md")
UNRELEASED = "## Unreleased"
HEADING = re.compile(r"^## .*$", re.MULTILINE)


def _section(text, heading):
    """(start of the body, end of the body) of the section under `heading`, or None."""
    match = re.search(r"^" + re.escape(heading) + r"[ \t]*$", text, re.MULTILINE)
    if not match:
        return None
    following = HEADING.search(text, match.end())
    return match.end(), following.start() if following else len(text)


def _version_heading(text, version):
    match = re.search(r"^## " + re.escape(version) + r" \(\d{4}-\d{2}-\d{2}\)[ \t]*$", text,
                      re.MULTILINE)
    return match.group(0) if match else None


def unreleased(text):
    """What waits to be released: the body of "## Unreleased", stripped ("" for none)."""
    span = _section(text, UNRELEASED)
    return text[span[0]:span[1]].strip() if span else ""


def has_version(text, version):
    return _version_heading(text, version) is not None


def release(text, version, date):
    """The changelog with Unreleased's entries under "## <version> (<date>)", and an empty
    Unreleased above it for what comes next."""
    if has_version(text, version):
        raise ValueError("{} is already in the changelog".format(version))
    notes = unreleased(text)
    if not notes:
        raise ValueError("nothing under {}: say what changed first".format(UNRELEASED))
    start, end = _section(text, UNRELEASED)
    body = "\n\n## {} ({})\n\n{}\n\n".format(version, date, notes)
    return text[:start] + body + text[end:].lstrip("\n")


def notes(text, version):
    heading = _version_heading(text, version)
    if heading is None:
        raise ValueError("{} is not in the changelog".format(version))
    start, end = _section(text, heading)
    return text[start:end].strip()


def main(argv):
    with open(PATH, encoding="utf-8") as fh:
        text = fh.read()
    try:
        if argv[:1] == ["unreleased"] and len(argv) == 1:
            found = unreleased(text)
            if found:
                print(found)
            return 0 if found else 1
        if argv[:1] == ["release"] and len(argv) == 3:
            with open(PATH, "w", encoding="utf-8") as fh:
                fh.write(release(text, argv[1], argv[2]))
            return 0
        if argv[:1] == ["notes"] and len(argv) == 2:
            print(notes(text, argv[1]))
            return 0
    except ValueError as error:
        print("CHANGELOG.md: {}".format(error), file=sys.stderr)
        return 1
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
