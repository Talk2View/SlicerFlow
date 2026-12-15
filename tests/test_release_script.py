"""scripts/release.sh, run for real in a scratch repository with its own "origin", and a
stand-in for the GitHub CLI whose CI passes or fails as a test says."""

import os
import shutil
import stat
import subprocess

import pytest

from conftest import REPO

FAKE_GH = """#!/usr/bin/env bash
echo "$*" >> "$FAKE_GH_LOG"
case "$1 $2" in
  "run list") echo 42 ;;
  "run view") echo https://example.invalid/runs/42 ;;
  "run watch") exit "${FAKE_CI:-0}" ;;
esac
"""

CHANGELOG = "# Changelog\n\n## Unreleased\n\n{}\n"


def _write(path, text, executable=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    if executable:
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


class Repo:
    def __init__(self, root):
        self.origin = os.path.join(root, "origin.git")
        self.work = os.path.join(root, "work")
        self.gh_log = os.path.join(root, "gh.log")
        bin_dir = os.path.join(root, "bin")
        _write(os.path.join(bin_dir, "gh"), FAKE_GH, executable=True)
        gitconfig = os.path.join(root, "gitconfig")
        _write(gitconfig, "[user]\n\tname = Test\n\temail = test@example.invalid\n")
        self.env = {k: v for k, v in os.environ.items() if k != "SLICER_APP"}
        self.env.update(PATH=bin_dir + os.pathsep + os.environ["PATH"], FAKE_GH_LOG=self.gh_log,
                        GIT_CONFIG_GLOBAL=gitconfig, GIT_CONFIG_NOSYSTEM="1")

        subprocess.run(["git", "init", "--quiet", "--bare", "-b", "main", self.origin], check=True)
        subprocess.run(["git", "init", "--quiet", "-b", "main", self.work], check=True)
        self.git("remote", "add", "origin", self.origin)
        for name in ("release.sh", "changelog.py"):
            dest = os.path.join(self.work, "scripts", name)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(os.path.join(REPO, "scripts", name), dest)
        _write(self.path("scripts/unit-tests.sh"), "#!/usr/bin/env bash\nexit 0\n", executable=True)
        _write(self.path("scripts/check_cmake_lists.py"), "")
        _write(self.path("Talk2View/Talk2ViewLib/config.py"), 'VERSION = "1.0.0"\n')
        _write(self.path("CHANGELOG.md"), CHANGELOG.format("- The first release."))
        self.commit("Start")
        self.git("push", "--quiet", "origin", "main", "main:release")

    def path(self, name):
        return os.path.join(self.work, name)

    def git(self, *args):
        return subprocess.run(["git", "-C", self.work, *args], env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def origin_ref(self, ref):
        found = subprocess.run(["git", "--git-dir", self.origin, "rev-parse", "--verify", "--quiet",
                                ref + "^{commit}"], capture_output=True, text=True)
        return found.stdout.strip() or None

    def commit(self, message, note=None):
        if note:
            with open(self.path("CHANGELOG.md"), encoding="utf-8") as fh:
                text = fh.read()
            _write(self.path("CHANGELOG.md"), text.replace("## Unreleased\n", "## Unreleased\n\n" + note, 1))
        else:
            _write(self.path("work.txt"), message)
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", message)

    def release(self, version, *args, ci=0):
        env = dict(self.env, FAKE_CI=str(ci))
        return subprocess.run(["bash", "scripts/release.sh", version, *args], cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True)

    def version(self):
        with open(self.path("Talk2View/Talk2ViewLib/config.py"), encoding="utf-8") as fh:
            return fh.read().strip()

    def gh_calls(self):
        if not os.path.exists(self.gh_log):
            return ""
        with open(self.gh_log, encoding="utf-8") as fh:
            return fh.read()

    def origin_state(self):
        refs = subprocess.run(["git", "--git-dir", self.origin, "show-ref"], capture_output=True, text=True)
        return refs.stdout


@pytest.fixture
def repo(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("needs git")
    return Repo(str(tmp_path))


def _shipped(repo, version):
    assert repo.origin_ref("refs/tags/v" + version), "no tag v" + version
    tagged = repo.origin_ref("refs/tags/v" + version)
    assert repo.origin_ref("refs/heads/release") == tagged
    return tagged


def test_a_release_ships_the_commit_ci_passed_as_the_tag_and_the_release_branch(repo):
    result = repo.release("1.0.0", "--yes")
    assert result.returncode == 0, result.stderr
    tagged = _shipped(repo, "1.0.0")
    assert repo.origin_ref("refs/heads/main") == tagged
    assert repo.git("log", "-1", "--format=%s", tagged) == "Release 1.0.0"
    with open(repo.path("CHANGELOG.md"), encoding="utf-8") as fh:
        text = fh.read()
    assert "## 1.0.0 (" in text and text.index("## Unreleased") < text.index("## 1.0.0")
    calls = repo.gh_calls()
    assert "run list --workflow tests.yml --commit " + tagged in calls
    assert "run watch 42 --exit-status" in calls
    assert "release create v1.0.0 --verify-tag" in calls
    assert calls.index("run watch") < calls.index("release create")


def test_a_new_number_raises_version(repo):
    assert repo.release("1.0.0", "--yes").returncode == 0
    repo.commit("Add a feature", note="- A feature.\n")
    repo.git("push", "--quiet", "origin", "main")
    result = repo.release("1.1.0", "--yes")
    assert result.returncode == 0, result.stderr
    _shipped(repo, "1.1.0")
    assert repo.version() == 'VERSION = "1.1.0"'


def test_ci_failing_releases_nothing_and_the_next_run_picks_up_from_the_release_commit(repo):
    before = repo.origin_ref("refs/heads/release")
    failed = repo.release("1.0.0", "--yes", ci=1)
    assert failed.returncode != 0 and "nothing is released" in failed.stderr
    assert repo.origin_ref("refs/tags/v1.0.0") is None
    assert repo.origin_ref("refs/heads/release") == before
    assert "release create" not in repo.gh_calls()

    passed = repo.release("1.0.0", "--yes")
    assert passed.returncode == 0, passed.stderr
    _shipped(repo, "1.0.0")
    subjects = repo.git("log", "--format=%s").splitlines()
    assert subjects.count("Release 1.0.0") == 1


def test_a_hotfix_branch_ships_without_what_waits_on_main(repo):
    assert repo.release("1.0.0", "--yes").returncode == 0
    repo.commit("Unfinished work on main", note="- Not yet.\n")
    repo.git("push", "--quiet", "origin", "main")
    unfinished = repo.git("rev-parse", "HEAD")

    repo.git("switch", "--quiet", "-c", "hotfix/1.0.1", "v1.0.0")
    repo.commit("Fix the crash", note="- Fixed the crash.\n")
    repo.git("push", "--quiet", "origin", "hotfix/1.0.1")
    result = repo.release("1.0.1", "--yes")
    assert result.returncode == 0, result.stderr
    tagged = _shipped(repo, "1.0.1")
    assert subprocess.run(["git", "-C", repo.work, "merge-base", "--is-ancestor", unfinished, tagged]
                          ).returncode != 0
    assert "bring the fix to main" in result.stdout


@pytest.mark.parametrize("setup, args, message", [
    ("nothing to note", ("1.0.0", "--yes"), "nothing under"),
    ("dirty", ("1.0.0", "--yes"), "commit or stash"),
    ("unpushed", ("1.0.0", "--yes"), "not the same as origin/main"),
    ("other branch", ("1.0.0", "--yes"), "release from main"),
    ("release ahead", ("1.0.0", "--yes"), "release has commits"),
    ("below version", ("0.9.0", "--yes"), "below VERSION"),
    ("no terminal", ("1.0.0",), "pass --yes"),
    ("bad number", ("1.0", "--yes"), "usage"),
])
def test_the_checks_refuse_before_anything_changes(repo, setup, args, message):
    if setup == "nothing to note":
        _write(repo.path("CHANGELOG.md"), CHANGELOG.format(""))
        repo.git("commit", "--quiet", "-am", "Empty the changelog")
        repo.git("push", "--quiet", "origin", "main")
    elif setup == "dirty":
        _write(repo.path("work.txt"), "edited")
    elif setup == "unpushed":
        repo.commit("Local only")
    elif setup == "other branch":
        repo.git("switch", "--quiet", "-c", "feature")
        repo.git("push", "--quiet", "origin", "feature")
    elif setup == "release ahead":
        repo.git("switch", "--quiet", "-c", "side")
        repo.commit("Only on release")
        repo.git("push", "--quiet", "origin", "side:release")
        repo.git("switch", "--quiet", "main")
    state, version = repo.origin_state(), repo.version()

    result = repo.release(*args)
    assert result.returncode != 0
    assert message in result.stderr
    assert repo.origin_state() == state
    assert repo.version() == version
    assert "run watch" not in repo.gh_calls()


def test_a_number_must_come_after_the_last_release(repo):
    assert repo.release("1.0.0", "--yes").returncode == 0
    repo.commit("More", note="- More.\n")
    repo.git("push", "--quiet", "origin", "main")
    for number in ("1.0.0", "0.9.9"):
        result = repo.release(number, "--yes")
        assert result.returncode != 0
        assert "already released" in result.stderr or "must come after 1.0.0" in result.stderr
