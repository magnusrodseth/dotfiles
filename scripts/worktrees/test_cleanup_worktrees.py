"""Tests for cleanup_worktrees.py against real git repos and a real SQLite file.

Only GitHub is replaced: a stub `gh` on PATH prints the PRs a test sets.

Run: python3 scripts/worktrees/test_cleanup_worktrees.py
"""

import contextlib
import datetime as dt
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cleanup_worktrees as cw  # noqa: E402

cw.GITHUB_RETRY_SECONDS = (0, 0, 0)

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=always"]


class Cleanup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(os.path.realpath(tmp.name))
        self.dev = self.base / "dev"
        self.repo = self.dev / "org/app"
        self.repo.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        (self.repo / ".gitignore").write_text(
            "out/\nbin/\nobj/\nnode_modules/\nartifacts/\nresults/\ndist/\n.env\ni18n/*.json\n")
        (self.repo / "src").mkdir()
        for name in ("src/app.csproj", "package.json", "Directory.Build.props"):
            (self.repo / name).write_text("x")
        self.git("add", ".")
        self.git("commit", "-qm", "init")
        self.write(self.repo / "out/build")
        self.db = self.base / "t3.sqlite"
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.execute("create table orchestration_v2_projection_threads"
                       "(thread_id, archived_at, deleted_at, payload_json)")
            db.execute("create table orchestration_v2_projection_turn_items"
                       "(thread_id, updated_at, payload_json)")
            db.commit()
        self.thread("unrelated")
        bin_dir = self.base / "bin"
        bin_dir.mkdir()
        self.pulls = self.base / "pulls.json"
        gh = bin_dir / "gh"
        gh.write_text(f"#!/bin/sh\ncat '{self.pulls}'\n")
        gh.chmod(0o755)
        path = os.environ["PATH"]
        os.environ["PATH"] = f"{bin_dir}:{path}"
        self.addCleanup(os.environ.__setitem__, "PATH", path)
        self.tree = self.worktree("feat")
        self.pull("MERGED")

    def git(self, *args, cwd=None):
        return subprocess.run([*GIT, *args], cwd=cwd or self.repo, check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(self, path, text="x", age=10 * cw.IDLE_SECONDS):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        then = time.time() - age
        os.utime(path, (then, then))
        return path

    def worktree(self, name):
        path = Path(f"{self.repo}.worktrees") / name
        self.git("worktree", "add", "-q", "-b", name, str(path))
        (path / "out").mkdir()
        (path / "out/build").write_text("x")
        self.age(path)
        return path

    def age(self, path, seconds=2 * cw.IDLE_SECONDS):
        git_dir = Path(self.git("rev-parse", "--absolute-git-dir", cwd=path))
        then = time.time() - seconds
        for name in ("logs/HEAD", "index"):
            os.utime(git_dir / name, (then, then))

    def pull(self, *states, head=None):
        head = head or self.git("rev-parse", "HEAD", cwd=self.tree)
        self.pulls.write_text(json.dumps(
            [{"number": 1, "state": state, "headRefOid": head} for state in states]))

    def thread(self, thread_id, worktree=None, settled=None, says=None, age=0):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.execute("insert into orchestration_v2_projection_threads values (?, null, null, ?)",
                       (thread_id, json.dumps({"worktreePath": worktree, "settledAt": settled})))
            if says:
                at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=age)
                db.execute("insert into orchestration_v2_projection_turn_items values (?, ?, ?)",
                           (thread_id, at.strftime("%Y-%m-%dT%H:%M:%S.000Z"), json.dumps({"input": says})))
            db.commit()

    def clean(self, apply=True):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            result = cw.clean(self.dev, self.db, apply)
        self.output = out.getvalue()
        return result

    def assertKept(self, reason):
        self.assertEqual(self.clean(), (0, 0), self.output)
        self.assertIn(reason, self.output)
        self.assertTrue(self.tree.is_dir())

    def push(self):
        remote = self.base / "remote.git"
        self.git("init", "-q", "--bare", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "origin", "main", "feat")

    def build(self):
        for name in ("src/bin/Debug/app.dll", "src/obj/file", "node_modules/a/bin/file"):
            self.write(self.tree / name)
        (self.tree / ".env").write_text("x")

    def test_removes_finished_worktree_and_keeps_branch(self):
        self.assertEqual(self.clean(), (1, 0), self.output)
        self.assertFalse(self.tree.exists())
        self.assertIn("feat", self.git("branch"))

    def test_dry_run_removes_nothing(self):
        self.assertEqual(self.clean(apply=False), (1, 0))
        self.assertTrue(self.tree.is_dir())

    def test_keeps_untracked_and_edited_files(self):
        (self.tree / "new.txt").write_text("x")
        self.assertKept("local changes")
        (self.tree / "new.txt").unlink()
        (self.tree / ".gitignore").write_text("changed\n")
        self.assertKept("local changes")

    def test_keeps_commit_the_pull_request_does_not_have(self):
        self.git("commit", "-qm", "more", "--allow-empty", cwd=self.tree)
        self.age(self.tree)
        self.assertKept("not on a remote")

    def test_keeps_without_a_pull_request_or_with_an_open_one(self):
        self.push()
        self.age(self.tree, 4 * cw.IDLE_SECONDS)
        for states, reason in (((), "without a PR"), (("OPEN",), "open PR"), (("MERGED", "OPEN"), "open PR")):
            self.pull(*states)
            self.assertKept(reason)

    def test_closed_pull_request_goes_after_three_days_when_pushed(self):
        self.pull("CLOSED")
        self.age(self.tree, 4 * cw.IDLE_SECONDS)
        self.assertKept("not on a remote")
        self.push()
        self.age(self.tree, 2 * cw.IDLE_SECONDS)
        self.assertKept("last 3 days")
        self.age(self.tree, 4 * cw.IDLE_SECONDS)
        self.assertEqual(self.clean(), (1, 0), self.output)

    def test_without_a_branch_goes_after_three_days_when_pushed(self):
        self.push()
        self.git("checkout", "-q", "--detach", cwd=self.tree)
        self.age(self.tree, 4 * cw.IDLE_SECONDS)
        self.assertEqual(self.clean(apply=False), (1, 0), self.output)
        self.git("commit", "-qm", "local", "--allow-empty", cwd=self.tree)
        self.age(self.tree, 4 * cw.IDLE_SECONDS)
        self.assertKept("not on a remote")
        self.git("checkout", "-q", "--detach", "feat", cwd=self.tree)
        self.age(self.tree, 4 * cw.IDLE_SECONDS)
        self.assertKept("no branch has")
        self.git("branch", "rescued", "HEAD@{1}", cwd=self.tree)
        self.assertEqual(self.clean(), (1, 0), self.output)

    def test_keeps_a_cherry_picked_commit_no_branch_has(self):
        self.push()
        self.git("checkout", "-q", "-b", "source", cwd=self.tree)
        self.write(self.tree / "new.txt")
        self.git("add", ".", cwd=self.tree)
        self.git("commit", "-qm", "source", cwd=self.tree)
        self.git("checkout", "-q", "--detach", "feat", cwd=self.tree)
        self.git("cherry-pick", "-x", "source", cwd=self.tree)
        self.git("checkout", "-q", "--detach", "feat", cwd=self.tree)
        self.age(self.tree, 4 * cw.IDLE_SECONDS)
        self.assertKept("no branch has")

    def test_amended_commit_without_a_branch_is_not_abandoned(self):
        self.push()
        self.git("checkout", "-q", "--detach", cwd=self.tree)
        self.git("commit", "-qm", "one", "--allow-empty", cwd=self.tree)
        self.git("commit", "-q", "--amend", "-m", "two", "--allow-empty", cwd=self.tree)
        self.git("push", "-q", "origin", "HEAD:refs/heads/other", cwd=self.tree)
        self.age(self.tree, 4 * cw.IDLE_SECONDS)
        self.assertEqual(self.clean(), (1, 0), self.output)

    def test_keeps_ignored_files_that_exist_only_there(self):
        for name in ("results/run1.json", "results/run1/bin/data.csv", "artifacts/measure/a.csv", "out/other",
                     "results/dist/run.csv"):
            path = self.write(self.tree / name)
            self.assertKept("exist only there")
            path.unlink()
        self.write(self.repo / "results/summary.json", "main")
        summary = self.write(self.tree / "results/summary.json", "measured here")
        self.assertKept("exist only there")
        summary.unlink()
        env = self.write(self.tree / ".env", "changed")
        self.assertKept("exist only there")
        self.write(self.repo / ".env", "other")
        self.assertKept("exist only there")
        env.write_text("other")
        (self.tree / "out/build").write_text("another build")
        self.assertEqual(self.clean(), (1, 0), self.output)

    def test_tool_output_does_not_keep_it_but_a_repository_does(self):
        self.build()
        (self.tree / ".env").unlink()
        self.write(self.tree / "dist/app.js")
        self.write(self.tree / "i18n/nb.json")
        self.assertEqual(self.clean(apply=False), (1, 0), self.output)
        for name in ("dist/clone/.git/HEAD", "results/clone/.git/HEAD", "node_modules/a/.git/HEAD"):
            path = self.write(self.tree / name)
            self.assertKept("exist only there")
            path.unlink()
            path.parent.rmdir()

    def test_keeps_the_parent_of_a_locked_worktree(self):
        inner = self.tree / "out/inner"
        self.git("worktree", "add", "-q", "--detach", str(inner))
        self.git("worktree", "lock", str(inner))
        self.assertKept("contains another worktree")

    def test_keeps_edits_hidden_from_git_status(self):
        for on, off in (("--assume-unchanged", "--no-assume-unchanged"), ("--skip-worktree", "--no-skip-worktree")):
            self.git("update-index", on, "package.json", cwd=self.tree)
            (self.tree / "package.json").write_text("local")
            self.age(self.tree)
            self.assertKept("hidden from git status")
            (self.tree / "package.json").write_text("x")
            self.git("update-index", off, "package.json", cwd=self.tree)

    def test_keeps_a_rebase_under_way(self):
        git_dir = Path(self.git("rev-parse", "--absolute-git-dir", cwd=self.tree))
        (git_dir / "rebase-merge").mkdir()
        self.assertKept("under way")

    def test_kept_worktree_loses_only_its_ignored_build_output(self):
        self.pull("OPEN")
        self.build()
        (self.tree / "tracked/bin").mkdir(parents=True)
        (self.tree / "tracked/bin/tool").write_text("x")
        self.git("add", "-f", "tracked/bin/tool", cwd=self.tree)
        (self.tree / "new.txt").write_text("x")
        self.age(self.tree, 3 * cw.IDLE_SECONDS)
        self.clean(apply=False)
        self.assertIn("would clear 3", self.output)
        self.assertTrue((self.tree / "node_modules/a").is_dir())
        self.clean()
        for name in ("src/bin", "src/obj", "node_modules"):
            self.assertFalse((self.tree / name).exists(), name)
        for name in ("tracked/bin/tool", "new.txt", ".env", "out/build"):
            self.assertTrue((self.tree / name).exists(), name)

    def test_build_output_stays_when_recent_used_locked_or_holding_a_repository(self):
        self.pull("OPEN")
        self.build()
        self.age(self.tree, 1.5 * cw.IDLE_SECONDS)
        self.clean()
        self.assertTrue((self.tree / "src/obj").is_dir())
        self.age(self.tree, 3 * cw.IDLE_SECONDS)
        self.git("worktree", "lock", str(self.tree))
        self.clean()
        self.assertTrue((self.tree / "src/obj").is_dir())
        self.git("worktree", "unlock", str(self.tree))
        self.thread("open", worktree=str(self.tree))
        self.clean()
        self.assertTrue((self.tree / "src/obj").is_dir())
        self.thread_done("open")
        (self.tree / "src/obj/.git").mkdir()
        self.clean()
        self.assertTrue((self.tree / "src/obj").is_dir())
        self.assertFalse((self.tree / "src/bin").exists())

    def test_build_output_stays_when_it_is_not_plainly_a_build(self):
        self.pull("OPEN")
        self.build()
        for name in ("results/run1/bin/data.csv", "results/run1/node_modules/data", "tools/bin/run",
                     "artifacts/bin/app/app.dll", "artifacts/obj/app/x", "artifacts/measure/a.csv"):
            self.write(self.tree / name)
        measured = self.write(self.tree / "src/bin/Debug/measured.csv", age=9 * cw.IDLE_SECONDS)
        self.age(self.tree, 3 * cw.IDLE_SECONDS)
        self.clean()
        for name in ("results/run1/bin/data.csv", "results/run1/node_modules/data", "tools/bin/run",
                     "artifacts/measure/a.csv", "src/bin/Debug/measured.csv"):
            self.assertTrue((self.tree / name).exists(), name)
        for name in ("artifacts/bin", "artifacts/obj", "src/obj", "node_modules"):
            self.assertFalse((self.tree / name).exists(), name)
        measured.unlink()
        for name, age in (("Debug/run", 9), ("Release/older.csv", 11)):
            measured = self.write(self.tree / "src/bin" / name, age=age * cw.IDLE_SECONDS)
            self.clean()
            self.assertTrue(measured.exists(), name)
            measured.unlink()
        for name in ("src/bin/Debug/app.log", "src/bin/Debug/TestResults/report.json",
                     "src/bin/Debug/MvcTestingAppManifest.json", "src/bin/Debug/app.staticwebassets.runtime.json"):
            self.write(self.tree / name, age=9 * cw.IDLE_SECONDS)
        self.clean()
        self.assertFalse((self.tree / "src/bin").exists())

    def thread_done(self, thread_id):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.execute("delete from orchestration_v2_projection_threads where thread_id = ?", (thread_id,))
            db.commit()

    def test_github_is_asked_again_after_a_dropped_connection(self):
        gh = self.base / "bin/gh"
        gh.write_text(f"#!/bin/sh\nif [ -e '{self.base}/tried' ]; then cat '{self.pulls}'; "
                      f"else touch '{self.base}/tried'; exit 1; fi\n")
        self.assertEqual(self.clean(), (1, 0), self.output)

    def test_keeps_recently_touched(self):
        self.age(self.tree, 3600)
        self.assertKept("touched")

    def test_keeps_locked(self):
        self.git("worktree", "lock", str(self.tree))
        self.assertEqual(self.clean(), (0, 0))
        self.assertTrue(self.tree.is_dir())

    def test_keeps_directory_of_a_running_process(self):
        process = subprocess.Popen(["/bin/sleep", "60"], cwd=self.tree / "out")
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.assertKept("in use")

    def test_sees_a_process_in_a_path_with_norwegian_letters(self):
        folder = self.base / "blåbær"
        folder.mkdir()
        process = subprocess.Popen(["/bin/sleep", "60"], cwd=folder)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        with unittest.mock.patch.dict(os.environ, {"LC_ALL": "C"}):
            self.assertIn(str(folder), cw.paths_in_use())

    def test_open_thread_keeps_it_and_settled_thread_does_not(self):
        self.thread("settled", worktree=str(self.tree), settled="2026-01-01T00:00:00Z")
        self.assertEqual(self.clean(apply=False), (1, 0))
        self.thread("open", worktree=str(self.tree))
        self.assertKept("in use")

    def test_recent_mention_keeps_it_but_listings_and_old_mentions_do_not(self):
        listing = "\n".join(f"{self.tree.parent}/{name}" for name in ("a", "b", "c", "feat"))
        self.thread("lister", says=listing)
        self.thread("old", says=f"cd {self.tree}", age=2 * cw.IDLE_SECONDS)
        self.assertEqual(self.clean(apply=False), (1, 0), self.output)
        self.thread("worker", says="cd ../app.worktrees/feat/src && ls")
        self.assertKept("in use")

    def test_unreadable_checks_remove_nothing(self):
        self.pulls.unlink()
        self.assertEqual(self.clean(), (0, 1))
        self.pull("MERGED")
        self.db.unlink()
        self.assertEqual(self.clean(), (0, 1))
        self.assertTrue(self.tree.is_dir())

    def test_submodule_is_removed_when_clean_and_kept_with_local_commit(self):
        library = self.base / "library"
        library.mkdir()
        self.git("init", "-q", "-b", "main", cwd=library)
        self.git("commit", "-qm", "init", "--allow-empty", cwd=library)
        self.git("submodule", "--quiet", "add", str(library), "lib", cwd=self.tree)
        self.git("commit", "-qm", "submodule", cwd=self.tree)
        self.pull("MERGED")
        self.age(self.tree)
        self.assertEqual(self.clean(apply=False), (1, 0), self.output)
        self.git("commit", "-qm", "local", "--allow-empty", cwd=self.tree / "lib")
        self.git("update-ref", "refs/keep/local", "HEAD", cwd=self.tree / "lib")
        self.git("checkout", "-q", "HEAD~1", cwd=self.tree / "lib")
        self.age(self.tree)
        self.assertKept("submodule")
        self.git("branch", "-f", "main", "origin/main", cwd=self.tree / "lib")
        self.age(self.tree)
        self.assertEqual(self.clean(), (1, 0), self.output)
        self.assertFalse(self.tree.exists())


if __name__ == "__main__":
    unittest.main()
