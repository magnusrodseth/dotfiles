#!/usr/bin/env python3
"""Ledger of drafts written in Magnus's voice and the text that was actually sent.

The ledger lives outside every repository, because it holds other people's
names, addresses and message context. Only generic rules learned from it may
go into the public skill files.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

LEDGER = Path(
    os.environ.get(
        "VOICE_LEDGER",
        Path.home() / ".local/share/write-in-my-voice/ledger.jsonl",
    )
)
MATCH_THRESHOLD = 0.35
CHANNELS = ("email", "imessage", "linkedin", "other")

QUOTE_START = re.compile(
    r"^\s*(>|-----\s*original|from:\s|fra:\s|"
    r"(on|den|man\.|tir\.|ons\.|tor\.|fre\.|lør\.|søn\.|mon,|tue,|wed,|thu,|fri,|sat,|sun,).{0,200}(wrote|skrev)\b.*:\s*$)",
    re.IGNORECASE,
)


def now() -> datetime:
    return datetime.now(timezone.utc)


def load() -> list[dict]:
    if not LEDGER.exists():
        return []
    with LEDGER.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def save(records: list[dict]) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(LEDGER.parent, 0o700)
    tmp = LEDGER.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    os.chmod(tmp, 0o600)
    tmp.replace(LEDGER)


def read_text(path: str) -> str:
    if path == "-":
        return sys.stdin.read().strip()
    return Path(path).read_text(encoding="utf-8").strip()


def strip_quoted(body: str) -> str:
    kept = []
    for line in body.splitlines():
        if QUOTE_START.match(line) or line.strip() == "--":
            break
        kept.append(line)
    return "\n".join(kept).strip()


def normalise(text: str) -> str:
    return " ".join(text.split()).lower()


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normalise(a), normalise(b)).ratio()


def find(records: list[dict], rec_id: str) -> dict:
    hits = [r for r in records if r["id"].startswith(rec_id)]
    if len(hits) != 1:
        sys.exit(f"voice-ledger: {len(hits)} records match id {rec_id!r}")
    return hits[0]


def run_json(cmd: list[str]) -> list | dict | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=True).stdout
    except (subprocess.SubprocessError, FileNotFoundError) as exc:
        print(f"voice-ledger: {' '.join(cmd[:3])} failed: {exc}", file=sys.stderr)
        return None
    out = out.strip()
    if not out:
        return []
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return [json.loads(line) for line in out.splitlines() if line.strip()]


def gmail_candidates(rec: dict) -> list[str]:
    after = int(datetime.fromisoformat(rec["created"]).timestamp()) - 3600
    query = f"in:sent to:{rec['to']} after:{after}"
    listing = run_json(
        ["gws", "gmail", "users", "messages", "list", "--params",
         json.dumps({"userId": "me", "q": query, "maxResults": 10})]
    )
    if not isinstance(listing, dict):
        return []
    bodies = []
    for msg in listing.get("messages", []):
        full = run_json(["gws", "gmail", "+read", "--id", msg["id"], "--format", "json"])
        if isinstance(full, dict) and full.get("body_text"):
            bodies.append(strip_quoted(full["body_text"]))
    return bodies


def imessage_candidates(rec: dict) -> list[str]:
    chats = run_json(["imsg", "chats", "--limit", "500", "--json"]) or []
    if isinstance(chats, dict):
        chats = [chats]
    ids = [c.get("id") for c in chats if c.get("identifier") == rec["to"]]
    start = (datetime.fromisoformat(rec["created"]) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    bodies = []
    for chat_id in ids:
        msgs = run_json(["imsg", "history", "--chat-id", str(chat_id), "--start", start, "--limit", "200", "--json"]) or []
        if isinstance(msgs, dict):
            msgs = [msgs]
        bodies += [m.get("text", "") for m in msgs if (m.get("is_from_me") or m.get("from_me")) and m.get("text")]
    return bodies


HARVESTERS = {"email": gmail_candidates, "imessage": imessage_candidates}


def cmd_add(args: argparse.Namespace) -> None:
    records = load()
    rec = {
        "id": uuid.uuid4().hex[:8],
        "created": now().isoformat(timespec="seconds"),
        "channel": args.channel,
        "to": args.to,
        "subject": args.subject,
        "lang": args.lang,
        "register": args.register,
        "draft": read_text(args.draft_file),
        "feedback": args.feedback or [],
        "final": None,
        "final_source": None,
        "status": "pending",
    }
    if args.final_file:
        rec.update(final=read_text(args.final_file), final_source="approved", status="done")
    records.append(rec)
    save(records)
    print(f"{rec['id']} {rec['status']}")


def cmd_final(args: argparse.Namespace) -> None:
    records = load()
    rec = find(records, args.id)
    rec.update(final=read_text(args.final_file), final_source=args.source, status="done")
    save(records)
    print(f"{rec['id']} done ({args.source})")


def cmd_harvest(args: argparse.Namespace) -> None:
    records = load()
    cutoff = now() - timedelta(days=args.max_age_days)
    for rec in records:
        if rec["status"] != "pending":
            continue
        harvester = HARVESTERS.get(rec["channel"])
        if harvester and rec.get("to"):
            scored = sorted(((similarity(rec["draft"], b), b) for b in harvester(rec)), reverse=True)
            if scored and scored[0][0] >= MATCH_THRESHOLD:
                rec.update(final=scored[0][1], final_source=rec["channel"], status="done", match=round(scored[0][0], 2))
                print(f"{rec['id']} matched {rec['channel']} ({scored[0][0]:.2f})")
                continue
        if datetime.fromisoformat(rec["created"]) < cutoff:
            rec["status"] = "expired"
            print(f"{rec['id']} expired")
        else:
            print(f"{rec['id']} still pending ({rec['channel']})")
    save(records)


def word_diff(a: str, b: str) -> str:
    aw, bw = a.split(), b.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, aw, bw).get_opcodes():
        if op == "equal":
            out.append(" ".join(aw[i1:i2]))
            continue
        if i2 > i1:
            out.append("[-" + " ".join(aw[i1:i2]) + "-]")
        if j2 > j1:
            out.append("{+" + " ".join(bw[j1:j2]) + "+}")
    return " ".join(out)


def cmd_report(args: argparse.Namespace) -> None:
    records = [r for r in load() if r["status"] == "done" and (not args.since or r["created"][:10] >= args.since)]
    if args.unreviewed:
        records = [r for r in records if not r.get("reviewed")]
    unchanged = [r for r in records if normalise(r["draft"]) == normalise(r["final"])]
    edited = [r for r in records if r not in unchanged]
    print(f"# {len(records)} pairs: {len(unchanged)} sent unchanged, {len(edited)} edited\n")
    for rec in edited:
        print(f"## {rec['id']} {rec['created'][:10]} {rec['channel']} {rec['lang']}/{rec['register']} "
              f"similarity {similarity(rec['draft'], rec['final']):.2f}")
        for fb in rec.get("feedback", []):
            print(f"feedback: {fb}")
        print(f"\n{word_diff(rec['draft'], rec['final'])}\n")


def cmd_mark_reviewed(args: argparse.Namespace) -> None:
    records = load()
    targets = [find(records, i) for i in args.ids] if args.ids else [r for r in records if r["status"] == "done"]
    for rec in targets:
        rec["reviewed"] = now().date().isoformat()
    save(records)
    print(f"marked {len(targets)} reviewed")


def cmd_show(args: argparse.Namespace) -> None:
    print(json.dumps(find(load(), args.id), ensure_ascii=False, indent=2))


def cmd_list(_: argparse.Namespace) -> None:
    for rec in load():
        print(f"{rec['id']} {rec['created'][:10]} {rec['status']:8} {rec['channel']:9} "
              f"{rec['lang']}/{rec['register']} {'reviewed' if rec.get('reviewed') else ''}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="voice-ledger", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    add = sub.add_parser("add", help="log a draft, with the approved text when known")
    add.add_argument("--channel", required=True, choices=CHANNELS)
    add.add_argument("--to", help="email address, iMessage handle, or LinkedIn profile URL")
    add.add_argument("--subject")
    add.add_argument("--lang", required=True, choices=("no", "en"))
    add.add_argument("--register", required=True, choices=("casual", "professional", "blog"))
    add.add_argument("--draft-file", required=True, help="first full draft; - reads stdin")
    add.add_argument("--final-file", help="text Magnus approved; omit when he sends it himself")
    add.add_argument("--feedback", action="append", help="his correction, verbatim; repeatable")
    add.set_defaults(func=cmd_add)

    final = sub.add_parser("final", help="record the sent text for a pending draft")
    final.add_argument("id")
    final.add_argument("--final-file", required=True)
    final.add_argument("--source", default="manual")
    final.set_defaults(func=cmd_final)

    harvest = sub.add_parser("harvest", help="find sent text for pending email and iMessage drafts")
    harvest.add_argument("--max-age-days", type=int, default=14)
    harvest.set_defaults(func=cmd_harvest)

    report = sub.add_parser("report", help="print word diffs between drafts and sent text")
    report.add_argument("--since", help="YYYY-MM-DD")
    report.add_argument("--unreviewed", action="store_true")
    report.set_defaults(func=cmd_report)

    reviewed = sub.add_parser("mark-reviewed", help="mark pairs as learned from")
    reviewed.add_argument("ids", nargs="*")
    reviewed.set_defaults(func=cmd_mark_reviewed)

    show = sub.add_parser("show", help="print one record as JSON")
    show.add_argument("id")
    show.set_defaults(func=cmd_show)

    sub.add_parser("list").set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
