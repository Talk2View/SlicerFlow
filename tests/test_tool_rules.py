"""Rules every tool module keeps, checked in the source (no Slicer needed)."""

import ast
import glob
import os

from conftest import LONG_DOWNLOAD_WARNING, REPO, presentation, tool_functions

TOOL_FILES = sorted(glob.glob(os.path.join(REPO, "Talk2View", "Talk2ViewLib", "tools", "*.py")))


def _tree(path):
    with open(path, encoding="utf-8") as fh:
        return ast.parse(fh.read(), path)


def test_there_are_tool_modules():
    assert len(TOOL_FILES) >= 5


#: The one function allowed to pump Qt's event loop, and only without user input.
SAMPLE_DOWNLOAD = ("scene.py", "_download_keeping_slicer_responsive")


def test_no_tool_pumps_the_qt_event_loop_but_the_sample_download_without_user_input():
    """Pumping events in a tool runs the chat's queued main-thread work in the middle of
    it. The sample download is the exception: minutes of a frozen Slicer read as a crash.
    It pumps as Slicer's Sample Data module does, without user input, so no click can
    change the scene or the chat under it, and the SDK's tool worker waits on it, so no
    other tool call can start."""
    allowed = []
    for path in TOOL_FILES:
        tree = _tree(path)
        functions = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Attribute) and node.attr == "processEvents"):
                continue
            owner = [f.name for f in functions if any(child is node for child in ast.walk(f))]
            assert (os.path.basename(path), owner[-1] if owner else None) == SAMPLE_DOWNLOAD, path
            allowed.append(node)
    assert len(allowed) == 1
    source = open(os.path.join(REPO, "Talk2View", "Talk2ViewLib", "tools", "scene.py"),
                  encoding="utf-8").read()
    assert "processEvents(qt.QEventLoop.ExcludeUserInputEvents)" in source


def test_load_sample_data_says_a_large_download_takes_minutes():
    """A 279 MB sample on a slow line took nearly three minutes. Slicer now paints and
    shows the progress meanwhile, but takes no input, so Stop cannot cut it short: both
    the user (the approval card) and the model (the description) are told.
    """
    assert LONG_DOWNLOAD_WARNING in presentation()["load_sample_data"]["warning"]
    assert LONG_DOWNLOAD_WARNING in ast.get_docstring(tool_functions()["load_sample_data"])


def test_no_tool_module_defers_its_annotations():
    # @tool builds the schema from real annotations; postponed ones would be strings.
    for path in TOOL_FILES:
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                assert "annotations" not in [alias.name for alias in node.names], path


def test_no_tool_module_imports_relatively():
    """Talk2View writes its packs into the user's tools folder, and an edited copy there
    is run by path, outside the package, where a relative import fails. The packs import
    Talk2ViewLib.tools instead. (The package's own __init__ is no pack, and stays.)"""
    for path in TOOL_FILES:
        if os.path.basename(path) == "__init__.py":
            continue
        for node in ast.walk(_tree(path)):
            assert not (isinstance(node, ast.ImportFrom) and node.level), path
