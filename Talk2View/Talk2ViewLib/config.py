"""Which Talk2View partner key and engine the chat uses, and which 3D Slicer it needs.

The extension ships its partner key in ``Resources/partner.json``. A partner key is a
client-side identifier, not a secret: the TypeScript SDK puts one in every web page that
uses it, and every chat request also needs the end-user's own sign-in. So the key ships
with the extension, and nobody has to type one.

A developer or a partner who builds on Talk2View can replace either value, in this
order of precedence:

    1. the environment: T2V_PARTNER_KEY, T2V_BASE_URL
    2. Resources/partner.json (the extension's own)
    3. for the engine only: https://engine.talk2view.com

Pure Python: it runs without Slicer.
"""

import json
import logging
from collections import namedtuple
from urllib.parse import urlsplit

#: This extension's version, shown in the module panel. Slicer numbers no extension (it
#: knows each build by its commit); scripts/release.sh raises this, tags it and ships it.
VERSION = "1.0.0"

DEFAULT_ENGINE_URL = "https://engine.talk2view.com"
ENV_KEY = "T2V_PARTNER_KEY"
ENV_URL = "T2V_BASE_URL"
#: Whether the chat panel (the dock on the right of the main window) was last shown; closed
#: when never saved (``chat_panel_shown_at_start``).
SETTINGS_PANEL_SHOWN = "Talk2View/ChatPanelShown"
#: Whether the user has started the chat once, after the panel said what it sends: until
#: then nothing starts by itself and nothing goes over the network (``CONSENT_NOTICE``).
SETTINGS_CONSENTED = "Talk2View/ChatConsented"
#: Set (to anything but "" or "0") to keep the chat from starting by itself.
ENV_NO_AUTOSTART = "T2V_SLICER_NO_AUTOSTART"
#: Replaces the folder Talk2View keeps its files in (``paths.home``).
ENV_HOME = "T2V_SLICER_HOME"

NO_PARTNER_KEY = (
    "This copy of Talk2View has no partner key. Set T2V_PARTNER_KEY, or add it to "
    "Resources/partner.json."
)

#: What leaves this computer once the chat is started, shown under Start chat until the
#: user has started it once (and in the chat panel, if it is opened before then). Nothing
#: is sent, and nothing installed, until the user presses Start chat.
CONSENT_NOTICE = (
    "Starting the chat sends Talk2View's AI:\n"
    "\u2022 what you type or dictate\n"
    "\u2022 names in your scene\n"
    "\u2022 screenshots, only the ones you approve\n"
    "The first start installs the Talk2View SDK from PyPI (and sounddevice on Windows and "
    "Linux, for dictation).\n"
    "For research and education, not clinical use."
)
#: The status line before the chat has ever been started: the notice says the rest.
NOT_STARTED = "Chat not started"
PRIVACY_URL = "https://talk2view.com/legal/privacy-policy"
TERMS_URL = "https://talk2view.com/legal/terms-of-use"
#: Under the notice, with links: what pressing Start chat agrees to.
AGREEMENT = (
    'By starting the chat, you agree to the <a href="{terms}">Terms of Use</a> and '
    '<a href="{privacy}">Privacy Policy</a>.'
).format(terms=TERMS_URL, privacy=PRIVACY_URL)

MIN_SLICER = (5, 12)
UNSUPPORTED_MESSAGE = (
    "Talk2View needs 3D Slicer {min} or newer, and this is {have}. Install the current "
    "release from https://download.slicer.org."
)

#: ``key_source`` is where the key came from: "environment", "extension", or "" when there
#: is none. (Callers may still label a ``Connection`` they build themselves "settings" for
#: their own purposes; ``resolve()`` itself never returns it any more.)
Connection = namedtuple("Connection", "partner_key engine_url key_source")

logger = logging.getLogger("Talk2View")


def load_bundled(path):
    """``Resources/partner.json`` as a dict; ``{}`` when it is missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        logger.warning("Talk2View: ignoring %s (%s)", path, exc)
        return {}
    return data if isinstance(data, dict) else {}


def _first(*candidates):
    for value, source in candidates:
        if isinstance(value, str) and value.strip():
            return value.strip(), source
    return "", ""


def resolve(environ, bundled):
    """The ``Connection`` to use: the environment (``ENV_KEY`` / ``ENV_URL``), else
    ``bundled`` (``Resources/partner.json``, as ``load_bundled`` reads it)."""
    key, source = _first(
        (environ.get(ENV_KEY), "environment"),
        (bundled.get("partnerKey"), "extension"),
    )
    url, _source = _first(
        (environ.get(ENV_URL), "environment"),
        (bundled.get("engineUrl"), "extension"),
        (DEFAULT_ENGINE_URL, "default"),
    )
    return Connection(key, url.rstrip("/"), source)


def engine_url_problem(url):
    """Why ``url`` cannot be the engine, or None. The partner key and the user's tokens go
    there, so it must be https; plain http is allowed only on this computer, for
    development."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return "The engine URL is not a valid URL."
    if not host:
        return "The engine URL needs a host name, for example {}.".format(DEFAULT_ENGINE_URL)
    if parts.scheme == "https":
        return None
    # Exactly the two the message below and the README name; ``::1`` is loopback too, but
    # an allowance nobody documents is one nobody checked.
    if parts.scheme == "http" and host in ("127.0.0.1", "localhost"):
        return None
    return "The engine URL must start with https:// (plain http only for 127.0.0.1 or localhost)."


def connection_problem(connection):
    """Why the chat cannot start with ``connection``, or None."""
    if not connection.partner_key:
        return NO_PARTNER_KEY
    return engine_url_problem(connection.engine_url)


#: ``qSlicerCommandOptions`` properties (Slicer 5.12) that mark a Slicer run by a script or
#: without a window: ``--python-script``, ``--python-code``, ``--exit-after-startup``,
#: ``--no-main-window``, and ``runPythonAndExit`` (set with the first two). Any of them
#: set means the chat must not start by itself there: it would take the chat lock (and so
#: turn away the user's own Slicer) and could open the SDK install dialog in a batch run.
SCRIPTED_RUN_OPTIONS = (
    "pythonScript", "pythonCode", "exitAfterStartup", "noMainWindow", "runPythonAndExit",
)


def command_options(options):
    """``{name: value}`` for ``SCRIPTED_RUN_OPTIONS``, read from Slicer's command options
    object; a property this Slicer does not have reads as None."""
    return {name: getattr(options, name, None) for name in SCRIPTED_RUN_OPTIONS}


def autostart_allowed(testing, environ, options):
    """Whether the chat may start by itself when Slicer starts (or when its panel is first
    shown). ``options`` is ``command_options(...)``. Never in Slicer's ``--testing`` mode,
    so tests start it themselves; never in a scripted or windowless run
    (``SCRIPTED_RUN_OPTIONS``); never with ``T2V_SLICER_NO_AUTOSTART`` set."""
    if testing or any(options.get(name) for name in SCRIPTED_RUN_OPTIONS):
        return False
    return (environ.get(ENV_NO_AUTOSTART) or "").strip() in ("", "0")


def setting_is_true(value, default):
    """A boolean read back from ``QSettings``: a bool, or the string an INI file stores
    ("true"/"false"); ``default`` when it was never saved (None)."""
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return bool(value)


def chat_panel_shown_at_start(value):
    """Whether the chat panel opens with Slicer, from ``SETTINGS_PANEL_SHOWN``: as the
    user left it, and closed before they have ever opened it. Installing the extension
    opens nothing by itself; Start chat in the module panel is what first opens it."""
    return setting_is_true(value, False)


def slicer_supported(major, minor):
    return (int(major), int(minor)) >= MIN_SLICER


def unsupported_message(version):
    return UNSUPPORTED_MESSAGE.format(min="{}.{}".format(*MIN_SLICER), have=version)
