"""Whether the module panel says a new version is out: read from Slicer's own extension
update check, never a request of ours."""

from Talk2ViewLib import updates


class FakeModel:
    """The parts of Slicer's qSlicerExtensionsManagerModel the panel reads."""

    def __init__(self, installed=True, available=False, scheduled=False):
        self.installed, self.available, self.scheduled = installed, available, scheduled
        self.asked = []

    def isExtensionInstalled(self, name):
        self.asked.append(name)
        return self.installed

    def isExtensionUpdateAvailable(self, name):
        return self.available

    def isExtensionScheduledForUpdate(self, name):
        return self.scheduled


def test_nothing_to_say_without_slicers_model_or_an_update():
    assert updates.state(None) == updates.NONE
    assert updates.state(FakeModel()) == updates.NONE


def test_an_update_slicer_found_is_offered():
    model = FakeModel(available=True)
    assert updates.state(model) == updates.AVAILABLE
    assert model.asked == ["Talk2View"]  # the name in the Extensions Index


def test_an_update_already_asked_for_waits_for_the_restart():
    assert updates.state(FakeModel(available=True, scheduled=True)) == updates.SCHEDULED


def test_a_copy_loaded_from_source_is_never_offered_an_update():
    assert updates.state(FakeModel(installed=False, available=True)) == updates.NONE


def test_a_model_without_the_calls_says_nothing():
    assert updates.state(object()) == updates.NONE


def test_each_state_has_its_line_and_button():
    assert updates.text(updates.NONE) == ("", None)
    assert updates.text(updates.AVAILABLE) == (
        "A new version of Talk2View is available.", "Update")
    line, button = updates.text(updates.SCHEDULED)
    assert line == "The update installs when you restart Slicer." and button is None
