#!/usr/bin/env python3
"""Remove finished git worktrees under ~/dev/*/<repo>.worktrees.

T3 Code cleans up only the worktrees it owns, in ~/.t3/worktrees. Agents also
create worktrees next to the repo, and those pile up. A worktree is removed
only when every check below passes, and any check that cannot run keeps it:

  - its work is finished, which means one of
      - its branch has a merged PR whose head is the checked-out commit
      - its branch has only merged or closed PRs, every commit is on a remote,
        and nothing moved for 3 days
      - it has no branch, every commit is on a remote, and nothing moved for 3 days
  - its branch has no open PR
  - no uncommitted or untracked files, in the worktree or its submodules
  - no tracked file that `git update-index` hides from `git status`
  - no submodule commits or stashes that exist only here
  - no rebase, merge, cherry-pick, revert or bisect under way
  - no commit made without a branch that only this worktree's reflog still knows
  - no other worktree inside it, locked ones included
  - no ignored file that exists only here: every one is known tool output, or the
    main checkout has a file at the same path (with the same content for config, keys,
    json, text and data files), and no ignored folder holds a Git repository
  - HEAD and index untouched for 24 hours
  - no process has a file or working directory in it
  - no open T3 thread is attached to it or named it in the last 24 hours

The branch stays.

A worktree that stays loses its ignored `bin`, `obj` and `node_modules` folders
once nothing moved for 2 days and no process or open thread uses it. They are
most of its size, and the next build makes them again. Only folders next to a
tracked project file count. A `bin` stays when it holds a data file such as csv
that no tracked file explains, or when something other than logs and test results
was written to it after the last compile. Local changes do not matter
here, since only ignored folders go. A locked worktree is never touched.

Dry run by default. Usage:
  python3 scripts/worktrees/cleanup_worktrees.py [--apply] [--warn-below-gib 80]
"""

from __future__ import annotations

import argparse
import datetime as dt
import filecmp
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
UNMERGED_IDLE_SECONDS = 3 * 24 * 3600
BUILD_IDLE_SECONDS = 2 * 24 * 3600
# A bin or obj counts as build output only next to one of these.
PROJECT_SUFFIXES = (".csproj", ".fsproj", ".vbproj")
COMPILED_SUFFIXES = (".dll", ".pdb", ".exe")
COMPILE_SECONDS = 60
# A build that compiles nothing new still rewrites these.
BUILD_METADATA = re.compile(r"^MvcTestingAppManifest\.json$|^\.msCoverageExtension|\.staticwebassets\.|\.log$")
# Folders a tool fills and fills again, in lower case.
TOOL_OUTPUT = {
    "dist", "i18n", "coverage", "testresults", "__pycache__", ".terraform", ".next", ".expo", ".turbo", ".vite",
    ".venv", ".pytest_cache", ".ruff_cache", ".mypy_cache",
}
RESULTS = re.compile(r"\.(csv|tsv|jsonl|ndjson|md|parquet|sqlite3?|db|nettrace|har|xlsx)$", re.IGNORECASE)
# Written by hand or by a run, so it must match the main checkout's copy byte for byte. Any other
# ignored file the main checkout has too, such as css, is taken as generated from the source.
CONFIG_OR_DATA = re.compile(
    r"^\.env|^appsettings|\.(json|txt|log|local\.\w+|tfstate|tfstate\.backup|tfvars|pem|key|pfx)$|" + RESULTS.pattern
)
# A detached HEAD's reflog names what made each commit.
MADE_HERE = ("commit", "cherry-pick", "revert", "am")
UNDER_WAY = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG")
NESTED = "contains another worktree"
NOT_A_FOLDER = "missing or a symlink"
ONLY_HERE = "ignored files that exist only there"
GITHUB_RETRY_SECONDS = (2, 10, 30)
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
            # Under launchd's empty locale lsof escapes letters such as ø, and no path matches.
            env={**os.environ, "LC_ALL": "en_US.UTF-8"},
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


def list_worktrees(repo: Path) -> tuple[list[Path], list[str]]:
    """Worktrees this script may touch, and the paths of all of them."""
    root = f"{repo}.worktrees"
    out = run("git", "worktree", "list", "--porcelain", cwd=repo)
    found, everything = [], []
    for block in out.split("\n\n"):
        lines = block.splitlines()
        if not lines:
            continue
        path = lines[0].removeprefix("worktree ")
        everything.append(path)
        if any(line.split(" ")[0] in ("locked", "prunable") for line in lines):
            continue
        if path != root and inside(path, root):
            found.append(Path(path))
    return found, everything


def pull_requests(worktree: Path, branch: str) -> list[dict]:
    """Connections to GitHub drop now and then, so a failed call is tried again."""
    for wait in (*GITHUB_RETRY_SECONDS, None):
        try:
            return json.loads(
                run("gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "100",
                    "--json", "number,state,headRefOid", cwd=worktree)
            )
        except CheckFailed:
            if wait is None:
                raise
            time.sleep(wait)
    raise AssertionError("unreachable")


def git_dir_of(worktree: Path) -> Path:
    return Path(run("git", "rev-parse", "--absolute-git-dir", cwd=worktree).strip())


def idle_seconds(worktree: Path, now: float) -> float:
    git_dir = git_dir_of(worktree)
    return min(now - (git_dir / name).stat().st_mtime for name in ("logs/HEAD", "index"))


def in_use(worktree: Path, used: set[str]) -> bool:
    real = os.path.realpath(worktree)
    return "/".join(worktree.parts[-2:]) in used or any(inside(path, real) for path in used)


def has_submodules(worktree: Path) -> bool:
    return any(
        line.startswith("160000 ") for line in run("git", "ls-files", "--stage", cwd=worktree).splitlines()
    )


def listed(worktree: Path, *args: str) -> list[str]:
    return [entry for entry in run("git", "ls-files", "-z", *args, cwd=worktree).split("\0") if entry]


def holds_repository(folder: Path) -> bool:
    return bool(run("/usr/bin/find", str(folder), "-name", ".git", "-print", "-quit", timeout=600).strip())


def abandoned_commits(worktree: Path) -> bool:
    """Commits made on a detached HEAD that no ref and no branch reflog reaches any more."""
    entries = [
        line.split("\t", 1) for line in (git_dir_of(worktree) / "logs/HEAD").read_text(errors="replace").splitlines()
    ]
    actions = [(parts[0].split(" ")[1], parts[1] if len(parts) > 1 else "") for parts in entries]
    made = {
        commit for index, (commit, action) in enumerate(actions)
        if action.startswith(MADE_HERE)
        and not (index + 1 < len(actions) and actions[index + 1][1].startswith("commit (amend)"))
    }
    if not made:
        return False
    common = Path(run("git", "rev-parse", "--path-format=absolute", "--git-common-dir", cwd=worktree).strip())
    for log in (common / "logs/refs/heads").rglob("*"):
        if log.is_file():
            made -= {line.split(" ")[1] for line in log.read_text(errors="replace").splitlines()}
    # A commit git has already pruned is gone either way, and naming it would be an error.
    return bool(made) and bool(
        run("git", "rev-list", "--ignore-missing", "--no-walk", *sorted(made), "--not", "--all", cwd=worktree).strip()
    )


def fail(error: OSError) -> None:
    """For os.walk, which otherwise skips a folder it cannot read."""
    raise error


def holds_results(folder: Path, tracked: set[str]) -> bool:
    """Whether a bin holds a file that a compile did not put there.

    That is a data file whose name no tracked file has, or anything newer than the last compile.
    """
    compiled, others = 0.0, []
    for parent, names, files in os.walk(folder, onerror=fail):
        names[:] = [name for name in names if name.lower() not in TOOL_OUTPUT]
        for name in files:
            if RESULTS.search(name) and name not in tracked:
                return True
            changed = (Path(parent) / name).lstat().st_mtime
            if name.endswith(COMPILED_SUFFIXES):
                compiled = max(compiled, changed)
            elif not BUILD_METADATA.search(name):
                others.append(changed)
    return any(changed > compiled + COMPILE_SECONDS for changed in others)


def build_folders(worktree: Path) -> list[Path]:
    """Build folders next to a tracked project file, with only ignored build output inside."""
    tracked = listed(worktree)
    tracked_names = {Path(entry).name for entry in tracked}
    candidates = set()
    for entry in tracked:
        parent = Path(entry).parent
        name = Path(entry).name
        if name.endswith(PROJECT_SUFFIXES):
            candidates |= {parent / "bin", parent / "obj"}
        elif name == "Directory.Build.props":
            candidates |= {parent / "artifacts/bin", parent / "artifacts/obj"}
        elif name == "package.json":
            candidates.add(parent / "node_modules")
    not_ignored = tracked + listed(worktree, "--others", "--exclude-standard")
    found = []
    for candidate in sorted(candidates):
        folder = worktree / candidate
        if (
            folder.is_dir()
            and os.path.realpath(folder) == str(folder)
            and not any(inside(entry.rstrip("/"), str(candidate)) for entry in not_ignored)
            and not (folder.name == "bin" and holds_results(folder, tracked_names))
            and not holds_repository(folder)
        ):
            found.append(folder)
    return found


def ignored_only_here(worktree: Path, main: Path) -> str | None:
    """The first ignored file or repository that would be lost with the worktree."""
    built = set(build_folders(worktree))

    def lost(path: Path) -> bool:
        if path.name == ".DS_Store" or path.is_symlink():
            return False
        twin = main / path.relative_to(worktree)
        if not twin.is_file():
            return True
        return bool(CONFIG_OR_DATA.search(path.name)) and not filecmp.cmp(path, twin, shallow=False)

    for entry in listed(worktree, "--others", "--ignored", "--exclude-standard", "--directory"):
        path = worktree / entry
        if path.is_symlink() or not path.is_dir():
            if not any(part.lower() in TOOL_OUTPUT for part in Path(entry).parts[:-1]) and lost(path):
                return entry
            continue
        if any(inside(str(path), str(folder)) for folder in built):
            continue
        # Only where the ignored folder itself is a tool's: results/dist is still a result.
        if any(part.lower() in TOOL_OUTPUT for part in Path(entry).parts):
            # Terraform clones its modules, so a repository there is a download.
            if ".terraform" not in Path(entry).parts and holds_repository(path):
                return entry
            continue
        for parent, names, files in os.walk(path, onerror=fail):
            here = Path(parent)
            if here in built:
                names.clear()
                continue
            for name in files:
                if name == ".git" or lost(here / name):
                    return str((here / name).relative_to(worktree))
            if ".git" in names:
                return str(here.relative_to(worktree))
    return None


def reason_to_keep(worktree: Path, repo: Path, used: set[str], now: float) -> str | None:
    """Cheap local checks first; GitHub is asked only about otherwise finished work."""
    real = os.path.realpath(worktree)
    if not worktree.is_dir() or real != str(worktree):
        return NOT_A_FOLDER
    if in_use(worktree, used):
        return "in use by a process or an open thread"
    idle = idle_seconds(worktree, now)
    if idle < IDLE_SECONDS:
        return "touched in the last 24 hours"
    branch = run("git", "branch", "--show-current", cwd=worktree).strip()
    if run("git", "status", "--porcelain", "--untracked-files=normal", cwd=worktree).strip():
        return "local changes"
    # `S` is also how a sparse checkout marks files it left out, which are not on disk.
    hidden = [entry for entry in listed(worktree, "-v") if entry[0] == "S" or entry[0].islower()]
    if any(os.path.lexists(worktree / entry[2:]) for entry in hidden):
        return "tracked files hidden from git status"
    if any((git_dir_of(worktree) / name).exists() for name in UNDER_WAY):
        return "a rebase, merge or bisect under way"
    if abandoned_commits(worktree):
        return "commits that no branch has"
    if run("git", "submodule", "foreach", "--quiet", "--recursive", SUBMODULE_CHECK, cwd=worktree).strip():
        return "local work in a submodule"
    head = run("git", "rev-parse", "HEAD", cwd=worktree).strip()
    pulls = pull_requests(worktree, branch) if branch else []
    if any(pull["state"] == "OPEN" for pull in pulls):
        return "open PR"
    if not any(pull["state"] == "MERGED" and pull["headRefOid"] == head for pull in pulls):
        if branch and not pulls:
            return "a branch without a PR"
        if run("git", "log", "-1", "--format=%H", "HEAD", "--not", "--remotes", cwd=worktree).strip():
            return "commits that are not on a remote"
        if idle < UNMERGED_IDLE_SECONDS:
            return "touched in the last 3 days"
    submodules = run("git", "submodule", "foreach", "--quiet", "--recursive", 'echo "$displaypath"', cwd=worktree)
    for name in (".", *submodules.splitlines()):
        if ignored_only_here(worktree / name, repo / name):
            return ONLY_HERE
    return None


def idle_build_folders(worktree: Path, now: float) -> list[Path]:
    return build_folders(worktree) if idle_seconds(worktree, now) >= BUILD_IDLE_SECONDS else []


def remove(repo: Path, worktree: Path) -> None:
    # Git refuses any worktree with a submodule unless forced; reason_to_keep checked both.
    force = ["--force"] if has_submodules(worktree) else []
    run("git", "worktree", "remove", *force, str(worktree), cwd=repo, timeout=1800)


def clean(dev: Path, db: Path, apply: bool) -> tuple[int, int]:
    removed = failed = cleared = 0
    kept: dict[str, int] = {}
    used: set[str] | None = None
    for root in sorted(dev.glob("*/*.worktrees")):
        repo = Path(str(root).removesuffix(".worktrees"))
        if not (repo / ".git").exists():
            continue
        try:
            worktrees, nested = list_worktrees(repo)
        except CheckFailed as error:
            print(f"FAILED {repo}: {error}")
            failed += 1
            continue
        for worktree in worktrees:
            now = time.time()
            try:
                if any(other != str(worktree) and inside(other, str(worktree)) for other in nested):
                    reason = NESTED
                else:
                    reason = reason_to_keep(worktree, repo, set(), now)
                    # Read usage last, so the answer is fresh when a removal starts.
                    if reason is None:
                        if apply or used is None:
                            used = paths_in_use() | paths_in_threads(db, now)
                        reason = reason_to_keep(worktree, repo, used, now)
                if reason is not None:
                    kept[reason] = kept.get(reason, 0) + 1
                    if reason == ONLY_HERE:
                        print(f"finished, but has {reason}: {worktree}")
                    if reason not in (NESTED, NOT_A_FOLDER):
                        folders = idle_build_folders(worktree, now)
                        if folders and (apply or used is None):
                            used = paths_in_use() | paths_in_threads(db, now)
                        if folders and not in_use(worktree, used):
                            if apply:
                                for folder in folders:
                                    shutil.rmtree(folder)
                            cleared += 1
                            verb = "cleared" if apply else "would clear"
                            print(f"{verb} {len(folders)} build folders in {worktree} ({reason})")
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
    if cleared:
        print(f"{cleared} kept worktrees {'lost' if apply else 'would lose'} their build output")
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
