#!/usr/bin/env python3
"""Scan everything a repo would expose if it went public. Prints key names and paths, never values.

Usage: scan-secrets.py [repo-dir] [--op op://vault/item/field ...]

Three checks:
  1. gitleaks over every commit reachable from the remote's branches and tags
     (local branches and tags when there is no remote yet).
  2. Exact values: every KEY=VALUE in git-ignored env files (.env*, *.env), plus
     any 1Password references given with --op, searched for in every blob of that history.
  3. Working tree: gitleaks over the checkout; a hit in a tracked or untracked
     (not ignored) file fails, a hit in an ignored file is reported as fine.

Exit codes: 0 clean, 1 findings, 2 a required tool is missing.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

MIN_LEN = 12
PLAIN_URL = re.compile(r"^https?://[^@\s]*$")


def run(args, cwd, check=True, **kw):
    return subprocess.run(args, cwd=cwd, check=check, capture_output=True, text=True, **kw)


def scope(repo):
    remotes = run(["git", "remote"], repo).stdout.split()
    if "origin" in remotes:
        run(["git", "fetch", "--quiet", "--tags", "origin"], repo, check=False)
        refs = [line.split()[1] for line in run(["git", "ls-remote", "origin"], repo).stdout.splitlines()]
        refs = [r for r in refs if r.startswith(("refs/heads/", "refs/tags/"))]
        return ["--remotes=origin", "--tags"], refs
    return ["--branches", "--tags"], ["(no remote: local branches and tags)"]


def gitleaks_history(repo, rev_args):
    fd, out = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    proc = run(
        ["gitleaks", "git", "--no-banner", "--redact", "--exit-code", "0",
         "--log-opts", " ".join(rev_args), "--report-format", "json", "--report-path", out],
        repo, check=False,
    )
    if proc.returncode != 0:
        sys.exit(f"gitleaks git failed: {proc.stderr.strip()[-400:]}")
    findings = json.load(open(out)) or []
    os.unlink(out)
    return [(f["RuleID"], f["File"], f["Commit"][:8]) for f in findings]


def env_values(repo, op_refs):
    values = {}
    ignored = run(["git", "ls-files", "--others", "--ignored", "--exclude-standard"], repo).stdout.splitlines()
    for path in ignored:
        name = os.path.basename(path)
        if "node_modules/" in path or not (name.startswith(".env") or name.endswith(".env")):
            continue
        for line in open(os.path.join(repo, path), errors="ignore"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.removeprefix("export ").strip()
            value = value.strip().strip("'\"")
            if len(value) >= MIN_LEN and not PLAIN_URL.match(value):
                values[f"{path}:{key}"] = value
    for ref in op_refs:
        proc = run(["op", "read", ref], repo, check=False)
        if proc.returncode != 0:
            sys.exit(f"op read failed for {ref}: {proc.stderr.strip()}")
        values[ref] = proc.stdout.rstrip("\n")
    return values


def blob_hits(repo, rev_args, values):
    objects = run(["git", "rev-list", "--objects", *rev_args], repo).stdout.splitlines()
    paths = {}
    for line in objects:
        sha, _, path = line.partition(" ")
        if path:
            paths.setdefault(sha, path)
    batch = subprocess.run(
        ["git", "cat-file", "--batch"], cwd=repo, input="\n".join(paths).encode(), capture_output=True, check=True
    ).stdout
    hits, pos, encoded = [], 0, {k: v.encode() for k, v in values.items()}
    while pos < len(batch):
        header_end = batch.index(b"\n", pos)
        sha, kind, size = batch[pos:header_end].decode().split()
        body = batch[header_end + 1 : header_end + 1 + int(size)]
        pos = header_end + 1 + int(size) + 1
        if kind != "blob":
            continue
        for key, value in encoded.items():
            if value in body:
                hits.append((key, paths[sha]))
    return hits, len(paths)


def worktree(repo):
    fd, out = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    run(["gitleaks", "dir", ".", "--no-banner", "--redact", "--exit-code", "0",
         "--report-format", "json", "--report-path", out], repo, check=False)
    files = sorted({f["File"] for f in (json.load(open(out)) or [])})
    os.unlink(out)
    result = []
    for path in files:
        rel = os.path.relpath(os.path.join(repo, path), repo)
        if run(["git", "ls-files", "--error-unmatch", rel], repo, check=False).returncode == 0:
            result.append((rel, "TRACKED"))
        elif run(["git", "check-ignore", "-q", rel], repo, check=False).returncode == 0:
            result.append((rel, "ignored"))
        else:
            result.append((rel, "UNTRACKED"))
    return result


def main():
    args = sys.argv[1:]
    op_refs = [args[i + 1] for i, a in enumerate(args) if a == "--op"]
    rest = [a for i, a in enumerate(args) if a != "--op" and (i == 0 or args[i - 1] != "--op")]
    repo = os.path.abspath(rest[0] if rest else ".")
    for tool in ("git", "gitleaks"):
        if not shutil.which(tool):
            print(f"missing tool: {tool} (brew install {tool})")
            sys.exit(2)

    rev_args, refs = scope(repo)
    print("Scope:", ", ".join(refs) or "(empty)")
    failed = False

    leaks = gitleaks_history(repo, rev_args)
    print(f"\n1. gitleaks history: {len(leaks)} finding(s)")
    for rule, path, commit in leaks:
        print(f"   {rule}  {path}  @{commit}")
    failed |= bool(leaks)

    values = env_values(repo, op_refs)
    hits, blobs = blob_hits(repo, rev_args, values) if values else ([], 0)
    print(f"\n2. exact values: {len(values)} value(s) checked in {blobs} blob(s), {len(hits)} hit(s)")
    for key in sorted(values):
        print(f"   checked {key}")
    for key, path in hits:
        print(f"   HIT {key} in {path}")
    failed |= bool(hits)

    tree = worktree(repo)
    print(f"\n3. working tree: {len(tree)} file(s) with gitleaks hits")
    for path, state in tree:
        print(f"   {state:9} {path}")
    failed |= any(state != "ignored" for _, state in tree)

    print("\nRESULT:", "FINDINGS, stop" if failed else "clean")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
