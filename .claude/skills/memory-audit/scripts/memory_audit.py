#!/usr/bin/env python3
"""List, mark and remove Claude Code auto-memory notes.

  list [--limit N] [--idle]   unreviewed notes, newest first (read-only)
  mark PATH...                record notes as reviewed at their current content
  remove PATH...              move notes to the state dir and drop index lines

CLAUDE_PROJECTS_DIR and MEMORY_AUDIT_STATE override the two directories.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

HOME = Path.home()
PROJECTS = Path(os.environ.get("CLAUDE_PROJECTS_DIR", HOME / ".claude/projects"))
STATE = Path(os.environ.get("MEMORY_AUDIT_STATE", HOME / ".local/state/memory-audit"))
REVIEWED = STATE / "reviewed.json"
LINK = re.compile(r"\]\(([^)#]+\.md)\)")
# Claude Code loads only this much of MEMORY.md.
MAX_LINES, MAX_BYTES = 200, 25 * 1024


def key_of(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(path)).lower()


def known_projects() -> dict[str, Path]:
    dirs = [HOME]
    for pattern in ("*", "dev/*", "dev/*/*", "dev/*/*/*"):
        dirs += [p for p in HOME.glob(pattern) if p.is_dir()]
    return {key_of(p): p for p in dirs}


def memory_off(project: Path) -> bool:
    for base in (HOME, project):
        for name in ("settings.json", "settings.local.json"):
            try:
                data = json.loads((base / ".claude" / name).read_text())
            except (OSError, ValueError):
                continue
            if data.get("autoMemoryEnabled") is False:
                return True
    return False


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_reviewed() -> dict[str, str]:
    return json.loads(REVIEWED.read_text()) if REVIEWED.exists() else {}


def save_reviewed(data: dict[str, str]) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = REVIEWED.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
    tmp.replace(REVIEWED)


def checked_note(raw: str) -> Path:
    """Accept only an existing note directly inside a project's memory dir."""
    path = Path(raw).expanduser().resolve()
    root = PROJECTS.resolve()
    if (path.parent.name != "memory" or path.parent.parent.parent != root
            or path.suffix != ".md" or path.name == "MEMORY.md"):
        sys.exit(f"not a memory note: {raw}")
    if not path.is_file():
        sys.exit(f"no such note: {raw}")
    return path


def cmd_list(args) -> None:
    known, reviewed = known_projects(), load_reviewed()
    rows, problems, idle = [], [], 0
    for mem in sorted(PROJECTS.resolve().glob("*/memory")):
        project = known.get(mem.parent.name.lower())
        status = "not found" if project is None else "off" if memory_off(project) else "active"
        notes = {p.name: p for p in mem.glob("*.md") if p.name != "MEMORY.md"}
        pending = [p for p in notes.values() if reviewed.get(str(p)) != digest(p)]
        if (status != "active") != args.idle:
            if status != "active":
                idle += len(pending)
            continue
        label = str(project).replace(str(HOME), "~") if project else mem.parent.name
        rows += [(p.stat().st_mtime, label, status, p) for p in pending]
        index = mem / "MEMORY.md"
        text = index.read_text(errors="replace") if index.exists() else ""
        linked = set(LINK.findall(text))
        problems += [f"{label}: {n} is not in MEMORY.md" for n in sorted(set(notes) - linked)]
        problems += [f"{label}: MEMORY.md links to missing {n}"
                     for n in sorted(linked - set(notes)) if "/" not in n]
        lines, size = len(text.splitlines()), len(text.encode())
        if lines > MAX_LINES or size > MAX_BYTES:
            problems.append(f"{label}: MEMORY.md is cut off at load ({lines} lines, {size} bytes)")
    rows.sort(key=lambda r: r[0], reverse=True)
    shown = rows[: args.limit] if args.limit else rows
    for mtime, label, status, path in shown:
        print(f"{datetime.fromtimestamp(mtime):%Y-%m-%d}  {label}  [{status}]  {path}")
    print(f"\n{len(shown)} shown, {len(rows) - len(shown)} more unreviewed")
    if not args.idle:
        print(f"{idle} unreviewed in idle projects (--idle)")
    print(f"{len(problems)} index problems")
    for p in problems:
        print(f"  {p}")


def cmd_mark(args) -> None:
    paths = [checked_note(p) for p in args.paths]
    data = load_reviewed()
    data.update({str(p): digest(p) for p in paths})
    save_reviewed(data)
    print(f"marked {len(paths)}")


def cmd_remove(args) -> None:
    paths = [checked_note(p) for p in args.paths]
    data = load_reviewed()
    for path in paths:
        dest = STATE / "removed" / f"{datetime.now():%Y-%m-%dT%H%M%S%f}" / path.parent.parent.name
        dest.mkdir(parents=True)
        index = path.parent / "MEMORY.md"
        if index.exists():
            old = index.read_text()
            (dest / "MEMORY.md.before").write_text(old)
            # A line that also links to other notes stays, for a manual edit.
            keep = [l for l in old.splitlines(keepends=True) if set(LINK.findall(l)) != {path.name}]
            if any(path.name in LINK.findall(l) for l in keep):
                print(f"edit by hand, line links to several notes: {index}")
            index.write_text("".join(keep))
        path.rename(dest / path.name)
        data.pop(str(path), None)
        print(f"removed {path} -> {dest / path.name}")
    save_reviewed(data)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("list")
    p.add_argument("--limit", type=int, default=30, help="0 shows all")
    p.add_argument("--idle", action="store_true")
    p.set_defaults(run=cmd_list)
    for name, run in (("mark", cmd_mark), ("remove", cmd_remove)):
        p = sub.add_parser(name)
        p.add_argument("paths", nargs="+")
        p.set_defaults(run=run)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
