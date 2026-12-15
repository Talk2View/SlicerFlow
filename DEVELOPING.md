# Developing Talk2View

How to run Talk2View from a checkout, test it, move it to a new Talk2View SDK release, and
how its parts fit together. For what Talk2View does, see [README.md](README.md).

## Run it from a checkout

1. Start Slicer with the module folder on its module path (here the checkout is
   `~/SlicerTalk2View`):

   ```bash
   /Applications/Slicer.app/Contents/MacOS/Slicer \
     --additional-module-paths ~/SlicerTalk2View/Talk2View
   ```

   To make this permanent, use **Edit → Application Settings → Modules → Additional
   module paths** and add `~/SlicerTalk2View/Talk2View`.
2. Open the Talk2View module and press **Start chat**, which opens the chat panel on the
   right (the first time; after that the chat starts with Slicer, in the panel as you
   left it). The extension's own partner key
   ships in `Resources/partner.json`, so there is nothing to enter; to use another, see
   "Partner key" in the README. The first start installs the Talk2View SDK and `httpx`
   from PyPI into Slicer's Python.
3. Send a message as a guest, or sign in with your Talk2View account in the chat.

**Reload** (developer mode) stops the chat, takes the chat panel down and reloads
`Talk2ViewLib` too; the reloaded module builds the panel again, with the chat stopped
(press **Start chat** in it).

## Settings and files

- **Partner key.** The extension ships its Talk2View partner key in
  `Talk2View/Resources/partner.json`. A partner key names the app to Talk2View; it is not
  a password (every request also needs the user's own sign-in), so it ships with the
  extension and nobody has to type one. It is the extension's own partner, "3D Slicer",
  in the Talk2View dashboard, whose guest limits cover only this extension's users. Treat the file
  as public: never put anything secret in it.
- **Another partner key or engine:** set `T2V_PARTNER_KEY` / `T2V_BASE_URL` before starting
  Slicer; the environment wins over `partner.json`. The engine URL must be `https://`
  (plain `http://` only for `127.0.0.1` or `localhost`).
- **Files** are in `<Slicer settings folder>/Talk2View/` (`T2V_SLICER_HOME` replaces it):
  the sign-in (`auth.json`), the chat list (`conversations.json`), `chat.lock`, the user's
  `skills/` and `tools/` (with `tools.json`), and `metrics.jsonl`, one line of timings per
  message (no message text, tool arguments or results; it rotates at 1 MB and never
  leaves the computer).
- **The chat lock.** Starting a chat takes `chat.lock`: the Talk2View server rotates the
  refresh token on every renewal, so two Slicer processes sharing one sign-in would sign
  each other out. A lock held by a running chat on this computer is never removed. A lock
  that names another computer sharing this home directory (a roaming or network profile)
  gets a **Remove the lock and start** button, which is refused if that chat is still
  live.
- **Starting by itself.** The chat never starts by itself before the user's first
  **Start chat** (`Talk2View/ChatConsented` in Slicer's settings), in Slicer's `--testing`
  mode, in a scripted or windowless run (`--python-script`, `--python-code`,
  `--exit-after-startup`, `--no-main-window`), or when `T2V_SLICER_NO_AUTOSTART` is set to
  anything but `0`. Starting by itself never runs pip: a missing SDK or `sounddevice` waits
  for the user's **Start chat**.
- **Microphone.** Dictation records in Slicer's Python with `sounddevice`, installed on
  **Start chat** where the mic can work. On macOS the official Slicer.app has no
  `NSMicrophoneUsageDescription` in its `Info.plist`, so macOS cannot ask for permission
  for it; Talk2View never touches the microphone there until a Slicer build declares the
  key. `Testing/Python/test_audio_probe.py` opens it in a child process of Slicer's Python
  and records what happened.

## Tests

```bash
scripts/unit-tests.sh           # no Slicer: tests/, with the pinned SDK from PyPI (needs uv)
scripts/slicer-tests.sh         # inside 3D Slicer: Talk2View/Testing/Python
scripts/slicer-tests.sh 'test_tools_*.py'
python3 scripts/check_cmake_lists.py   # the CMake lists match the module's files
```

`scripts/slicer-tests.sh` starts a new Slicer (on macOS with `open -n`, so a Slicer you
have open is left alone), runs the suite with a main window, and writes
`build/slicer-tests/result.json` and `tests.log`. The tests use a temporary Talk2View
folder and Slicer's temporary settings, never your sign-in, and the chat never starts by
itself there (`--testing`, and `T2V_SLICER_NO_AUTOSTART=1`): the tests start it. The end-to-end test runs the
whole chat against a scripted engine (`Testing/Python/fake_engine.py`).

GitHub Actions (`.github/workflows/tests.yml`) runs the unit tests, then the Slicer suite
inside official 3D Slicer 5.12.4 builds on Linux and Windows, pinned by revision and
SHA-512.

## Update the SDK

The module installs one exact release of the Talk2View Python SDK from PyPI:
`talk2view==0.5.1`, set by `SDK_VERSION` in `Talk2View/Talk2ViewLib/sdk.py`. The SDK
and its chat page live in
[github.com/Talk2View/talk2view-python](https://github.com/Talk2View/talk2view-python).

Starting the chat installs that release when the SDK is missing or another version is
installed; there is no button for it. To
move to a new release, change `SDK_VERSION` and the version in this section, then run both
test suites.

To run the module on unreleased SDK changes, build the checkout's chat page
(`cd embed && npm ci && npm run build`), then install the checkout in Slicer's Python as an
editable install, from Slicer's Python console:
`slicer.util.pip_install(["-e", "<talk2view-python checkout>"])`. The module leaves an
editable SDK alone, whatever its version. For the unit tests,
`SF_SDK=<talk2view-python checkout> scripts/unit-tests.sh` uses it in place of the release.

## Release

### How users get a version

Users get the `release` branch, never `main`: the Extensions Index entry
(`Talk2View.json` in [Slicer/ExtensionsIndex](https://github.com/Slicer/ExtensionsIndex))
names it as `scm_revision`. Slicer's build servers rebuild extensions from it every night,
and Slicer offers the new build as an update the next day (the module panel says "A new
version of Talk2View is available." when Slicer's update check finds one). The entry, in
`main` and in the stable branch alike, never changes again: a release only moves `release`.

Slicer itself numbers no extension: the Extensions Manager knows each build by its commit
and date. Our own number is `VERSION` in `Talk2View/Talk2ViewLib/config.py`, and the module
panel shows both, "Version 1.0.1 (abc1234)", so a bug report says exactly what someone
runs.

### The rules

- `main` is always releasable: every change reaches it through CI, and work that is not
  ready waits on a branch.
- Only `scripts/release.sh` moves `release`, and only forward (a fast-forward, never a
  force push). Users' Slicer must never be offered a build older than the one it has.
  GitHub enforces it: repository rulesets refuse a force push to `release`, deleting it,
  and moving or deleting a `v*` tag, for everyone, admins included.
- A version is the exact commit CI passed, tagged `vX.Y.Z` (annotated), with its notes
  from `CHANGELOG.md` on the GitHub release page. A tag is never moved or reused.
- [Semantic Versioning](https://semver.org): raise the last number for fixes, the middle
  one for new features, the first for changes that break what users rely on (a setting,
  a tool name, a minimum Slicer version).
- Each change users would notice adds a line under **Unreleased** in `CHANGELOG.md`, in
  the same commit.

### Releasing

On an up-to-date `main`, with the GitHub CLI signed in (`gh auth login`):

```
SLICER_APP=/Applications/Slicer5.12.4.app scripts/release.sh 1.0.1
```

1. It checks first and changes nothing if any check fails: a clean tree equal to
   `origin/main`, a number above the last release, `release` able to fast-forward, notes
   under Unreleased, the CMake lists, the unit tests and, with `SLICER_APP` set, the
   in-Slicer suite on this Mac (CI runs it on Linux and Windows only). It then shows the
   commits and notes that ship and asks before going on.
2. It commits "Release 1.0.1" (the new `VERSION`, Unreleased moved under "1.0.1 (date)"),
   pushes it and waits for CI to pass on that commit.
3. It pushes the tag `v1.0.1` and moves `release` to it in one atomic push (both or
   neither), then publishes the GitHub release.

If CI fails in step 2, nothing reached users. Was it flaky? Rerun the CI job, then run the
script again with the same number: it picks up from the "Release" commit. A real bug: fix
it on `main` and release the next number (1.0.2); 1.0.1 is skipped.

Users have the new version the day after. The next morning, check that Talk2View built
on [Slicer's CDash](https://slicer.cdash.org) (the SlicerPreview and SlicerStable
projects), then update it from the Extensions Manager and try it.

### An urgent fix while `main` holds unreleased work

Branch from the last release, fix, and release from the branch; CI runs on `hotfix/*`
branches too:

```
git switch -c hotfix/1.0.2 v1.0.1
# fix, test, add the line under Unreleased in CHANGELOG.md, commit
git push -u origin hotfix/1.0.2
scripts/release.sh 1.0.2
git switch main && git pull && git merge --no-ff hotfix/1.0.2 && git push
```

The last step brings the fix (and the "Release 1.0.2" commit) to `main`, so the next
release from `main` can fast-forward `release` again; the script refuses until it can.
`CHANGELOG.md` may need its Unreleased lines put back above "1.0.2" by hand in that merge.

### Taking a bad release back

Never move `release` backwards. Revert the change on `main` (`git revert`), add a line
under Unreleased, and release the next number; users get the fix as an ordinary update.

## How it fits together

```
Slicer main thread                      background threads
──────────────────                      ──────────────────
ChatDock (the Talk2View panel)
  └─ qSlicerWebWidget ──HTTP+SSE──▶ talk2view.ui.UIServer (127.0.0.1, per-launch token)
Talk2ViewWidget (module panel: settings, Start/Stop)
Talk2ViewLib.host.SlicerHost             ├─ CommandRouter ─▶ FollowUpController ─▶ engine
  (qt.QTimer drains the queue)  ◀─post──  ├─ skillsList ─▶ t2v.skills.rescan() (the SDK's own)
Talk2ViewLib.tools (Slicer API)          ├─ skillImport ─▶ Talk2ViewLib.skills.pick_import()
                                           └─ sf-follow-up: screenshots ─▶ upload + send
```

- `Talk2ViewLib/chat_dock.py`: the Talk2View panel on the right: its web
  view, status line, starting by itself, and starting and stopping the chat.
- `Talk2ViewLib/lifecycle.py`: the one chat per Slicer process (it survives Reload), the
  quit hook, and the lock that keeps a second process off the same sign-in.
- `Talk2ViewLib/runtime.py`: builds the SDK client, the controller, the follow-ups and
  the UI server (wired to the bundled and the user's skills), and stops them in order.
- `Talk2ViewLib/host.py`: the `HostAdapter`: the main-thread queue, the web view URL,
  links, clipboard, theme and token storage.
- `Talk2ViewLib/tools/`: the Slicer tools, and how the chat labels them.
- `Talk2ViewLib/followup.py`: `capture_view`'s screenshots, sent in a follow-up message.
- `Talk2ViewLib/skills.py`: the bundled skills (read-only), and the file/folder picker
  for the Skills view's Import; the SDK keeps the user's own folder (`skills_dir`).
- `Talk2ViewLib/user_tools.py`: the tool packs in the user's folder: Talk2View's own
  (written there and kept current unless edited), the user's, their on/off state
  (`tools.json`), `REQUIRES`, reading a pack's tools from its source, and loading the ones
  that are on, each on its own.
- `Talk2ViewLib/tools_panel.py`: the module panel's **Tools** section: every pack, the
  selected one's tools and file, Open in editor, Restore original.
- `Talk2ViewLib/panel_style.py`: the module panel's Talk2View look: the brand colours,
  the bundled Space Grotesk (`Resources/Fonts/`, SIL OFL 1.1) and the Teal main button.
- `scripts/generate_brand_icons.py`: draws the module's icons from the Talk2View
  logomark's path (the app icon tile and the panel's Teal mark); a unit test fails when
  the icons in the repo differ from what it draws.
- `Talk2ViewLib/config.py`: the partner key, the engine and the minimum Slicer version.
- `Talk2ViewLib/sdk.py`: installs the pinned SDK release from PyPI into Slicer's Python.
- `Talk2ViewLib/paths.py`: where the sign-in, the lock, and the user's skills and tools
  live.

## Verifying the microphone on a real macOS launch

`test_audio_probe.py`'s child is a poor stand-in for how an end-user actually launches
Slicer: it runs `Contents/bin/PythonSlicer`, not `Contents/MacOS/Slicer`, and TCC can
attribute its microphone request to whatever launched the test run rather than to Slicer's
own bundle. To see what a real double-click gets, on a Mac of your own (never a
Slicer instance already running):

1. Start from a clean TCC state for Slicer only -- this resets that one client alone,
   nothing else on the machine:
   ```bash
   tccutil reset Microphone $(/usr/libexec/PlistBuddy -c "Print :CFBundleIdentifier" \
     /Applications/Slicer5.12.4.app/Contents/Info.plist)
   ```
2. Launch a fresh instance through LaunchServices, so Slicer is its own responsible
   process (a Finder double-click is equivalent; `open` is just scriptable):
   ```bash
   open -n /Applications/Slicer5.12.4.app --args --python-script <probe.py>
   ```
   where `<probe.py>` opens the microphone **in-process** (`sounddevice`, the way the module's
   dictation does it -- not a child process), reads about a second of audio, and writes
   `{"plistKey": ..., "exception": ..., "peak": ...}` to a file before quitting.
3. Read three things afterwards:
   - the probe's file -- a peak of 0 with no exception is silent denial; a peak above 0 is
     a real grant from somewhere (repeat from a fresh login session to rule out one
     inherited rather than Slicer's own);
   - `~/Library/Logs/DiagnosticReports/Slicer*` for a crash whose reason mentions
     "privacy-sensitive data without a usage description" (the documented worst case, if
     it ever happens);
   - `sudo log show --last 5m --predicate 'subsystem == "com.apple.TCC"'` for the
     `kTCCServiceMicrophone` decision and which client it named.

Until this has actually been run, treat "macOS terminates the app" as the documented,
unconfirmed worst case, not an observed fact.
