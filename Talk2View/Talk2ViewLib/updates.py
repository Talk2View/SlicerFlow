"""Whether a new version of the extension is out, for the module panel to say so.

Read from Slicer's own extension update check (``slicer.app.extensionsManagerModel()``,
whose "Automatically check for updates" setting is on by default): this asks no server
anything itself, so nothing leaves the computer before Start chat. A copy loaded from
source (Additional module paths) is not an installed extension and is never offered one.
No ``slicer`` here, so the unit tests import it."""

#: The extension's name in the Extensions Index (``project()`` in the top CMakeLists.txt).
EXTENSION_NAME = "Talk2View"

NONE = "none"
AVAILABLE = "available"
SCHEDULED = "scheduled"


def state(model):
    """``AVAILABLE`` when Slicer found a newer Talk2View, ``SCHEDULED`` once the user has
    asked for it (it installs when Slicer restarts), else ``NONE``. ``model`` is Slicer's
    extensions manager model, or None in a Slicer without one."""
    try:
        if model is None or not model.isExtensionInstalled(EXTENSION_NAME):
            return NONE
        if model.isExtensionScheduledForUpdate(EXTENSION_NAME):
            return SCHEDULED
        if model.isExtensionUpdateAvailable(EXTENSION_NAME):
            return AVAILABLE
    except (AttributeError, TypeError):  # an older or a stripped-down Slicer
        pass
    return NONE


def text(current):
    """``(line, button label or None)`` for the module panel; ``("", None)`` hides it."""
    if current == AVAILABLE:
        return "A new version of Talk2View is available.", "Update"
    if current == SCHEDULED:
        return "The update installs when you restart Slicer.", None
    return "", None
