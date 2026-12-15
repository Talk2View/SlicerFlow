"""The version the module panel shows: our own number, and the exact commit."""

import os
import re
import subprocess

from Talk2ViewLib import config, version

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeModel:
    def __init__(self, installed=True, metadata=None):
        self.installed, self.metadata = installed, metadata or {}

    def isExtensionInstalled(self, name):
        return self.installed

    def extensionMetadata(self, name):
        return self.metadata


def test_the_version_is_major_minor_patch():
    assert re.fullmatch(r"\d+\.\d+\.\d+", config.VERSION)


def test_an_installed_extension_reports_the_commit_slicer_built():
    sha = "0123456789abcdef0123456789abcdef01234567"
    model = FakeModel(metadata={"revision": sha})
    assert version.revision(model, "/nowhere") == "0123456"


def test_a_copy_loaded_from_source_reports_its_checkout():
    expected = subprocess.run(["git", "-C", REPO, "rev-parse", "--short=7", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    assert version.revision(FakeModel(installed=False), REPO) == expected


def test_no_commit_anywhere_is_left_out():
    assert version.revision(None, "/nowhere") == ""
    assert version.revision(FakeModel(metadata={}), "/nowhere") == ""
    assert version.revision(object(), "/nowhere") == ""


def test_the_panel_line():
    assert version.text("1.2.3", "abc1234") == "Version 1.2.3 (abc1234)"
    assert version.text("1.2.3", "") == "Version 1.2.3"


def test_the_release_script_bumps_tags_and_ships():
    with open(os.path.join(REPO, "scripts", "release.sh"), encoding="utf-8") as fh:
        script = fh.read()
    for words in ("Talk2View/Talk2ViewLib/config.py", 'git tag -a "v$NEW"', "main:release"):
        assert words in script
