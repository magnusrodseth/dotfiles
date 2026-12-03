#!/usr/bin/env bash
# CRUD on Magnus's "Pureservice" list in Google Tasks, through gws.
set -euo pipefail

LIST_TITLE="Pureservice"
BACKUP_DIR="${PSTODO_BACKUP_DIR:-${TMPDIR:-/tmp}/pstodo}"

die() { echo "pstodo: $*" >&2; exit 1; }
command -v gws >/dev/null || die "gws is not installed"
command -v jq >/dev/null || die "jq is not installed"

list_id() {
  gws tasks tasklists list 2>/dev/null \
    | jq -er --arg t "$LIST_TITLE" '[.items[] | select(.title == $t) | .id] | if length == 1 then .[0] else error end' \
    || die "expected exactly one task list titled '$LIST_TITLE'"
}

case "${1:-}" in ""|-h|--help|help) ;; *) L=$(list_id) ;; esac
params() { jq -cn --arg l "$L" "{tasklist: \$l} + $1" "${@:2}"; }

usage() {
  cat <<'EOF'
Usage: pstodo.sh <command> [args]

  list [--all]                    Open tasks as TSV: id, parent, status, due, title (--all adds completed)
  show [--all]                    Open tasks as JSON with notes
  get <id>                        One task as JSON
  add <title> [notes] [parent-id] Create a task, or a subtask under parent-id
  edit <id> <json>                Patch fields, e.g. '{"title":"...","notes":"..."}'
  done <id> | reopen <id>         Set status completed / needsAction
  move <id> [parent-id] [previous-id]  Reparent or reorder ("" for top level / first)
  delete <id>                     Delete a task
  backup                          Save the full list as JSON and print the path
EOF
}

tasks_json() {
  local completed=false
  [[ "${1:-}" == "--all" ]] && completed=true
  gws tasks tasks list --page-all --page-limit 50 \
    --params "$(params '{showCompleted: $c, showHidden: $c, maxResults: 100}' --argjson c "$completed")" 2>/dev/null \
    | jq -s '{items: (map(.items // []) | add)}'
}

cmd="${1:-}"; shift || true
case "$cmd" in
  list) tasks_json "${1:-}" | jq -r '.items // [] | sort_by(.position)[] | [.id, (.parent // "-"), .status, ((.due // "")[0:10]), .title] | @tsv' ;;
  show) tasks_json "${1:-}" | jq '.items // [] | sort_by(.position) | map({id, parent, status, due, title, notes})' ;;
  get) [[ $# -eq 1 ]] || die "get <id>"
    gws tasks tasks get --params "$(params '{task: $t}' --arg t "$1")" 2>/dev/null ;;
  add) [[ $# -ge 1 ]] || die "add <title> [notes] [parent-id]"
    body=$(jq -cn --arg t "$1" --arg n "${2:-}" '{title: $t} + (if $n == "" then {} else {notes: $n} end)')
    p=$(params '(if $p == "" then {} else {parent: $p} end)' --arg p "${3:-}")
    gws tasks tasks insert --params "$p" --json "$body" 2>/dev/null | jq '{id, parent, title}' ;;
  edit) [[ $# -eq 2 ]] || die "edit <id> <json>"
    jq -e 'type == "object"' <<<"$2" >/dev/null || die "edit needs a JSON object"
    gws tasks tasks patch --params "$(params '{task: $t}' --arg t "$1")" --json "$2" 2>/dev/null | jq '{id, title, status}' ;;
  done|reopen) [[ $# -eq 1 ]] || die "$cmd <id>"
    s=completed; [[ "$cmd" == reopen ]] && s=needsAction
    gws tasks tasks patch --params "$(params '{task: $t}' --arg t "$1")" --json "{\"status\":\"$s\"}" 2>/dev/null | jq '{id, title, status}' ;;
  move) [[ $# -ge 1 ]] || die "move <id> [parent-id] [previous-id]"
    p=$(params '{task: $t} + (if $p == "" then {} else {parent: $p} end) + (if $v == "" then {} else {previous: $v} end)' \
      --arg t "$1" --arg p "${2:-}" --arg v "${3:-}")
    gws tasks tasks move --params "$p" 2>/dev/null | jq '{id, parent, position, title}' ;;
  delete) [[ $# -eq 1 ]] || die "delete <id>"
    gws tasks tasks delete --params "$(params '{task: $t}' --arg t "$1")" 2>/dev/null
    echo "deleted $1" ;;
  backup) mkdir -p "$BACKUP_DIR"
    f="$BACKUP_DIR/pureservice-$(date +%Y%m%d-%H%M%S).json"
    tasks_json --all > "$f"
    echo "$f" ;;
  ""|-h|--help|help) usage ;;
  *) usage; die "unknown command: $cmd" ;;
esac
