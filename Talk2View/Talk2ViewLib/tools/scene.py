"""Tools that read the scene or add data to it."""

import json
import logging
import os
import threading

import qt
import slicer

from talk2view import tool

from Talk2ViewLib.tools import _nodes
from Talk2ViewLib.tools.view import LAYOUTS

#: Sample categories that are for Slicer's own developers and tests.
HIDDEN_SAMPLE_CATEGORIES = ("Development", "Testing")
#: Files these tools never open: a scene replaces the user's work.
SCENE_SUFFIXES = (".mrb", ".mrml")


@tool(permission=False)
def get_scene_context() -> str:
    """Describe the 3D Slicer scene: the volumes (size, spacing, value range, window/level),
    the segmentations and their segments, the models, the markups, the view layout, and
    where each slice view is. Call this before changing, measuring or segmenting loaded data;
    layout and view changes don't need it."""
    volumes = []
    for node in slicer.util.getNodesByClass("vtkMRMLScalarVolumeNode"):
        image = node.GetImageData()
        display = node.GetDisplayNode()
        entry = {
            "name": node.GetName(),
            "dimensions": list(image.GetDimensions()) if image is not None else None,
            "spacing_mm": [round(s, 3) for s in node.GetSpacing()],
            "value_range": [round(v, 2) for v in image.GetScalarRange()] if image is not None else None,
        }
        if display is not None and display.IsA("vtkMRMLScalarVolumeDisplayNode"):
            entry["window"] = round(display.GetWindow(), 2)
            entry["level"] = round(display.GetLevel(), 2)
        volumes.append(entry)
    segmentations = []
    for node in slicer.util.getNodesByClass("vtkMRMLSegmentationNode"):
        segmentation = node.GetSegmentation()
        names = [segmentation.GetNthSegment(i).GetName() for i in range(segmentation.GetNumberOfSegments())]
        segmentations.append({"name": node.GetName(), "segments": names})
    models = [
        node.GetName()
        for node in slicer.util.getNodesByClass("vtkMRMLModelNode")
        if not node.GetHideFromEditors()
    ]
    markups = [
        {"name": node.GetName(), "points": node.GetNumberOfControlPoints()}
        for node in slicer.util.getNodesByClass("vtkMRMLMarkupsNode")
    ]
    layout_id = slicer.app.layoutManager().layout
    layout = next(
        (name for name, attr in LAYOUTS.items() if getattr(slicer.vtkMRMLLayoutNode, attr) == layout_id),
        "other ({})".format(layout_id),
    )
    views = {}
    for key in _nodes.SLICE_VIEWS:
        widget, _key = _nodes.slice_widget(key)
        views[key] = {
            "offset_mm": round(widget.mrmlSliceNode().GetSliceOffset(), 2),
            "range_mm": _nodes.slice_range(widget),
        }
    return json.dumps({
        "volumes": volumes,
        "segmentations": segmentations,
        "models": models,
        "markups": markups,
        "layout": layout,
        "slice_views": views,
    })


def _sample_sources():
    """``(category, SampleDataSource)`` for every sample a user can load."""
    import SampleData

    SampleData.SampleDataLogic()  # registers Slicer's built-in samples the first time
    for category, sources in slicer.modules.sampleDataSources.items():
        if category in HIDDEN_SAMPLE_CATEGORIES:
            continue
        for source in sources:
            yield category, source


@tool(permission=False)
def list_sample_data() -> str:
    """List the sample data sets 3D Slicer can download, by name (load one with
    load_sample_data)."""
    return json.dumps([
        {
            "name": source.sampleName,
            "description": " ".join((source.sampleDescription or source.sampleName).split()),
            "category": category,
        }
        for category, source in _sample_sources()
    ])


@tool(permission=True)
def load_sample_data(name: str) -> str:
    """Download one of 3D Slicer's sample data sets and load it into the scene. The first
    download of a large sample can take a few minutes (3D Slicer shows its progress in
    the status bar); after that it comes from the cache. Say so before you call it.

    Args:
        name: The sample's name, as list_sample_data gives it, for example MRHead, CTChest or CTACardio.
    """
    wanted = (name or "").strip().lower()
    source = next((s for _c, s in _sample_sources() if s.sampleName.lower() == wanted), None)
    if source is None:
        raise ValueError("Unknown sample {!r}. list_sample_data lists the ones there are.".format(name))
    import SampleData

    _download_keeping_slicer_responsive(source)
    # The files are in the cache now: this checks them and loads them, on the main thread.
    loaded = SampleData.SampleDataLogic().downloadFromSource(source)
    names = [node.GetName() for node in loaded if hasattr(node, "GetName")]
    if not names:
        raise RuntimeError("Loading {} failed.".format(source.sampleName))
    return "Loaded: {}.".format(", ".join(names))


class _Progress:
    """What a download on another thread has to say, for the main thread to show: the
    last progress line and every message, in order."""

    def __init__(self):
        self._lock = threading.Lock()
        self._messages = []
        self.percent = None
        self.total = ""

    def add(self, message):
        with self._lock:
            self._messages.append(message)

    def take(self):
        with self._lock:
            messages, self._messages = self._messages, []
        return messages


def _download_keeping_slicer_responsive(source):
    """Download ``source``'s files into Slicer's cache on another thread, as Slicer's own
    ``SampleDataLogic.downloadFile`` does (its URL rules, its checksums), while the main
    thread keeps painting: the chat, the views, and the status bar's progress line.

    Slicer's download runs on the main thread, and the SDK runs every tool there: a large
    sample on a slow line froze all of Slicer for minutes with no sign of progress. User
    input waits until the download ends, as in the Sample Data module, so nothing can
    change the scene under it. A file without a name of its own (one named from its URL)
    is left for ``downloadFromSource`` to fetch the old way."""
    import SampleData

    files = [(uri, file_name, checksum) for uri, file_name, checksum in zip(
        source.uris, source.fileNames, source.checksums) if file_name]
    if not files:
        return
    folder = slicer.mrmlScene.GetCacheManager().GetRemoteCacheDirectory()
    os.makedirs(folder, exist_ok=True)
    progress = _Progress()
    logic = SampleData.SampleDataLogic()
    # Never Slicer's logging from the other thread: the main thread logs what it said.
    logic.logMessage = lambda message, logLevel=logging.DEBUG: progress.add((logLevel, message))

    def report(blocks, block_size, total_size):
        if total_size > 0:
            progress.percent = min(int(100.0 * blocks * block_size / total_size), 100)
            progress.total = logic.humanFormatSize(total_size)

    logic.reportHook = report
    failure = []

    def download():
        try:
            for uri, file_name, checksum in files:
                logic.downloadFile(uri, folder, file_name, checksum)
        except BaseException as exc:  # re-raised on the main thread
            failure.append(exc)

    worker = threading.Thread(target=download, name="Talk2View sample download", daemon=True)
    worker.start()
    status = slicer.util.mainWindow().statusBar() if slicer.util.mainWindow() else None
    try:
        while worker.is_alive():
            slicer.app.processEvents(qt.QEventLoop.ExcludeUserInputEvents)
            worker.join(0.05)
            for level, message in progress.take():
                logging.log(level, "SampleData: %s", message)
            if status is not None and progress.percent is not None:
                status.showMessage("Downloading {}: {}% of {}".format(
                    source.sampleName, progress.percent, progress.total))
    finally:
        for level, message in progress.take():
            logging.log(level, "SampleData: %s", message)
        if status is not None:
            status.clearMessage()
    if failure:
        raise failure[0]


@tool(permission=True)
def load_file(path: str) -> str:
    """Load a file from this computer into the scene: an image volume (.nrrd, .nii,
    .nii.gz, .mha, .mhd), a segmentation (.seg.nrrd), a model (.stl, .obj, .vtk, .vtp, .ply)
    or markups (.mrk.json). Not scene files (.mrb, .mrml) and not DICOM folders: the user
    opens those with File > Add Data or the DICOM module.

    Args:
        path: The file's full path. A leading ~ is the user's home folder.
    """
    wanted = (path or "").strip()
    if not wanted:
        # abspath("") is the working directory, which under Slicer is "/", so an empty path
        # used to be answered with "/ is a folder."
        raise ValueError("Name a file to load, with its full path.")
    full = os.path.abspath(os.path.expanduser(wanted))
    if os.path.isdir(full):
        raise ValueError("{} is a folder. Name a file; DICOM folders load through the DICOM module.".format(full))
    if not os.path.isfile(full):
        raise ValueError("There is no file at {}.".format(full))
    if full.lower().endswith(SCENE_SUFFIXES):
        raise ValueError("{} is a scene file, which would replace the user's work. The user can open it with File > Load Scene.".format(full))
    try:
        loaded = slicer.util.loadNodeFromFile(full)
    except RuntimeError as exc:
        raise ValueError("3D Slicer could not load {}: {}".format(full, str(exc).splitlines()[0]))
    nodes = loaded if isinstance(loaded, (list, tuple)) else [loaded]
    return "Loaded {}: {}.".format(
        os.path.basename(full), ", ".join(node.GetName() for node in nodes if node is not None)
    )


TITLE = "Scene & data"
TOOLS = [get_scene_context, list_sample_data, load_sample_data, load_file]
#: ``talk2view.ui.ToolPresentation`` arguments per tool: the running label the chat shows,
#: and for the tools whose calls change the user's work, the warning on the approval card.
PRESENTATION = {
    "get_scene_context": {"activity": "Reading the scene"},
    "list_sample_data": {"activity": "Listing sample data"},
    "load_sample_data": {
        "activity": "Downloading sample data",
        # Not destructive in the usual sense, but the card is the only place the user is
        # warned before a long download, and a warning needs the flag.
        "destructive": True,
        "warning": "A large sample can take a few minutes to download the first time; the "
                   "progress shows in 3D Slicer's status bar. You cannot stop it.",
    },
    "load_file": {
        "activity": "Loading a file",
        # The path is the model's choice, and a file on this computer can be another
        # patient's, so the card names it and says to check it.
        "destructive": True,
        "warning": "The file is read from your computer into the scene. Check the path is "
                   "the one you mean.",
    },
}
