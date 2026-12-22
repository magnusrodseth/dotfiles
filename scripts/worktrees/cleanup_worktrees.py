#!/usr/bin/env python3
"""Remove finished git worktrees under ~/dev/*/<repo>.worktrees.

T3 Code cleans up only the worktrees it owns, in ~/.t3/worktrees. Agents also
create worktrees next to the repo, and those pile up. A worktree is removed
only when every check below passes, and any check that cannot run keeps it:

  - its branch has a merged PR whose head is the checked-out commit, and no open PR
  - no uncommitted or untracked files, in the worktree or its submodules
  - no submodule commits or stashes that exist only here
  - HEAD and index untouched for 24 hours
  - no process has a file or working directory in it
  - no open T3 thread is attached to it or named it in the last 24 hours

Ignored files (node_modules, build output, .env) go with the worktree. The
branch stays.

Dry run by default. Usage:
  python3 scripts/worktrees/cleanup_worktrees.py [--apply] [--warn-below-gib 80]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
T3_DB = HOME / ".t3/userdata/statev2.sqlite"
IDLE_SECONDS = 24 * 3600
# `git worktree list` output names every worktree; an item naming a few is about them.
MAX_NAMED = 3
# `<repo>.worktrees/<name>`, so relative and ~ paths count too.
# The lookbehind keeps the scan linear on long tokens such as base64 images.
WORKTREE_NAME = re.compile(r"(?<![A-Za-z0-9_.\-])[A-Za-z0-9_.\-]+\.worktrees/[A-Za-z0-9_.\-]+")
SUBMODULE_CHECK = (
    "git status --porcelain && git log --oneline HEAD --branches --not --remotes && git stash list"
)


class CheckFailed(Exception):
    """A safety check could not run, so nothing may be removed on its word."""


def run(*args: str, cwd: Path | None = None, timeout: int = 120) -> str:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        done = subprocess.run(
            args, cwd=cwd, env=env, capture_output=True, text=True, errors="replace", timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CheckFailed(f"{args[0]}: {error}") from error
    if done.returncode != 0:
        raise CheckFailed(f"{' '.join(args[:3])}: {done.stderr.strip()[:200]}")
    return done.stdout


def inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root + "/")


def paths_in_use() -> set[str]:
    # lsof exits 1 when it cannot inspect some process, so judge it by its output.
    try:
        done = subprocess.run(
            ["/usr/sbin/lsof", "-n", "-P", "-w", "-u", str(os.getuid()), "-Fn"],
            capture_output=True, text=True, errors="replace", timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CheckFailed(f"lsof: {error}") from error
    paths = {line[1:] for line in done.stdout.splitlines() if line.startswith("n/")}
    if not paths:
        raise CheckFailed("lsof listed no open files")
    return paths


def paths_in_threads(db: Path, now: float) -> set[str]:
    """Paths open T3 threads are attached to, and worktree names they used recently."""
    since = dt.datetime.fromtimestamp(now - IDLE_SECONDS, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    used: set[str] = set()
    try:
        connection = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
        try:
            threads = connection.execute(
                "select thread_id, payload_json from orchestration_v2_projection_threads"
                " where archived_at is null and deleted_at is null"
            ).fetchall()
            if not threads:
                raise CheckFailed("T3 database lists no threads")
            open_ids = []
            for thread_id, payload in threads:
                thread = json.loads(payload)
                if thread["settledAt"]:
                    continue
                open_ids.append(thread_id)
                if thread["worktreePath"]:
                    used.add(os.path.realpath(thread["worktreePath"]))
            for thread_id in open_ids:
                items = connection.execute(
                    "select payload_json from orchestration_v2_projection_turn_items"
                    " where thread_id = ? and updated_at >= ?",
                    (thread_id, since),
                )
                for (payload,) in items:
                    named = set(WORKTREE_NAME.findall(payload))
                    if len(named) <= MAX_NAMED:
                        used |= named
        finally:
            connection.close()
    except (sqlite3.Error, KeyError, ValueError) as error:
        raise CheckFailed(f"T3 database: {error}") from error
    return used


def list_worktrees(repo: Path) -> list[Path]:
    root = f"{repo}.worktrees"
    out = run("git", "worktree", "list", "--porcelain", cwd=repo)
    found = []
    for block in out.split("\n\n"):
        lines = block.splitlines()
        if not lines or any(line.split(" ")[0] in ("locked", "prunable") for line in lines):
            continue
        path = lines[0].removeprefix("worktree ")
        if path != root and inside(path, root):
            found.append(Path(path))
    return found


def merged_pull_request(worktree: Path, branch: str, head: str) -> int | None:
    pulls = json.loads(
        run("gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "100",
            "--json", "number,state,headRefOid", cwd=worktree)
    )
    if any(pull["state"] == "OPEN" for pull in pulls):
        return None
    return next(
        (p["number"] for p in pulls if p["state"] == "MERGED" and p["headRefOid"] == head), None
    )


def has_submodules(worktree: Path) -> bool:
    return any(
        line.startswith("160000 ") for line in run("git", "ls-files", "--stage", cwd=worktree).splitlines()
    )


def reason_to_keep(worktree: Path, used: set[str], now: float) -> str | None:
    """Cheap local checks first; GitHub is asked only about otherwise finished work."""
    real = os.path.realpath(worktree)
    if not worktree.is_dir() or real != str(worktree):
        return "missing or a symlink"
    if "/".join(worktree.parts[-2:]) in used or any(inside(path, real) for path in used):
        return "in use by a process or an open thread"
    git_dir = Path(run("git", "rev-parse", "--absolute-git-dir", cwd=worktree).strip())
    for name in ("logs/HEAD", "index"):
        if now - (git_dir / name).stat().st_mtime < IDLE_SECONDS:
            return "touched in the last 24 hours"
    branch = run("git", "branch", "--show-current", cwd=worktree).strip()
    if not branch:
        return "no branch"
    if run("git", "status", "--porcelain", "--untracked-files=normal", cwd=worktree).strip():
        return "local changes"
    if run("git", "submodule", "foreach", "--quiet", "--recursive", SUBMODULE_CHECK, cwd=worktree).strip():
        return "local work in a submodule"
    head = run("git", "rev-parse", "HEAD", cwd=worktree).strip()
    if merged_pull_request(worktree, branch, head) is None:
        return "no merged PR for this commit"
    return None


def remove(repo: Path, worktree: Path) -> None:
    # Git refuses any worktree with a submodule unless forced; reason_to_keep checked both.
    force = ["--force"] if has_submodules(worktree) else []
    run("git", "worktree", "remove", *force, str(worktree), cwd=repo, timeout=1800)


def clean(dev: Path, db: Path, apply: bool) -> tuple[int, int]:
    removed = failed = 0
    kept: dict[str, int] = {}
    used: set[str] | None = None
    for root in sorted(dev.glob("*/*.worktrees")):
        repo = Path(str(root).removesuffix(".worktrees"))
        if not (repo / ".git").exists():
            continue
        try:
            worktrees = list_worktrees(repo)
        except CheckFailed as error:
            print(f"FAILED {repo}: {error}")
            failed += 1
            continue
        nested = [str(path) for path in worktrees]
        for worktree in worktrees:
            try:
                if any(other != str(worktree) and inside(other, str(worktree)) for other in nested):
                    reason = "contains another worktree"
                else:
                    now = time.time()
                    reason = reason_to_keep(worktree, set(), now)
                    # Read usage last, so the answer is fresh when a removal starts.
                    if reason is None:
                        if apply or used is None:
                            used = paths_in_use() | paths_in_threads(db, now)
                        reason = reason_to_keep(worktree, used, now)
                if reason is not None:
                    kept[reason] = kept.get(reason, 0) + 1
                    continue
                if apply:
                    remove(repo, worktree)
                removed += 1
                print(f"{'removed' if apply else 'would remove'} {worktree}")
            except (CheckFailed, OSError, ValueError) as error:
                failed += 1
                print(f"FAILED {worktree}: {error}")
    for reason, count in sorted(kept.items(), key=lambda item: -item[1]):
        print(f"kept {count}: {reason}")
    return removed, failed


def notify(message: str) -> None:
    script = "on run argv\ndisplay notification (item 1 of argv) with title \"Disk\"\nend run"
    try:
        run("/usr/bin/osascript", "-e", script, message, timeout=30)
    except CheckFailed as error:
        print(f"FAILED notification: {error}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="remove instead of listing")
    parser.add_argument("--warn-below-gib", type=int, default=0, help="notify below this much free space")
    options = parser.parse_args()

    print(f"== {dt.datetime.now():%Y-%m-%d %H:%M} {'apply' if options.apply else 'dry run'}")
    removed, failed = clean(HOME / "dev", T3_DB, options.apply)
    free = shutil.disk_usage(HOME).free / 1024**3
    print(f"{removed} {'removed' if options.apply else 'to remove'}, {failed} failed, {free:.0f} GiB free")
    if free < options.warn_below_gib:
        notify(f"Bare {free:.0f} GiB ledig. Arbeidskopier fjernet i dag: {removed if options.apply else 0}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
