"""Which Talk2View this is, for the module panel: our own number (``config.VERSION``,
raised by ``scripts/release.sh``) and the exact commit.

Slicer itself numbers no extension: it builds whatever commit the Extensions Index entry
names each night and knows each build by that commit (its ``revision``). An installed copy
reports the commit Slicer built; a copy loaded from source (Additional module paths)
reports its checkout's. No ``slicer`` here, so the unit tests import it."""

import subprocess

from .updates import EXTENSION_NAME

SHORT = 7


def revision(model, module_dir):
    """The short commit this copy was built from, or "" when there is none to tell.
    ``model`` is Slicer's extensions manager model (or None); ``module_dir`` the folder
    this module was loaded from."""
    try:
        if model is not None and model.isExtensionInstalled(EXTENSION_NAME):
            value = str(model.extensionMetadata(EXTENSION_NAME).get("revision") or "")
            return value[:SHORT]
    except (AttributeError, TypeError):
        pass
    try:
        result = subprocess.run(
            ["git", "-C", module_dir, "rev-parse", "--short={}".format(SHORT), "HEAD"],
            capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):  # no git, or it hung
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def text(number, commit):
    """The panel's line: "Version 1.2.3 (abc1234)", or without the commit."""
    return "Version {} ({})".format(number, commit) if commit else "Version {}".format(number)
