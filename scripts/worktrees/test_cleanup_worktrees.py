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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cleanup_worktrees as cw  # noqa: E402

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
        (self.repo / ".gitignore").write_text("out/\n")
        self.git("add", ".")
        self.git("commit", "-qm", "init")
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
        self.assertKept("no merged PR")

    def test_keeps_without_merged_pull_request_or_with_an_open_one(self):
        for states in ((), ("CLOSED",), ("OPEN",), ("MERGED", "OPEN")):
            self.pull(*states)
            self.assertKept("no merged PR")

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
