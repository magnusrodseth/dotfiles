#!/usr/bin/env bash
# Named counting semaphore for a swarm of agent threads that share a scarce
# resource on this machine (a dev stack, a database, a browser, a GPU).
# State is plain files, so it survives agent restarts and can be inspected.
#
# A command that needs a slot only while it runs:
#   slots.sh run <resource> <max> <holder> -- <cmd...>   queue, run, release
#   slots.sh wait <job>                                  follow a job again
#   slots.sh cancel <job>                                stop it, free its slot
# The job runs detached. When the caller is killed (a tool timeout), the job
# keeps its place in line and its output; `wait` returns its exit code.
#
# A slot held across several commands:
#   slots.sh acquire <resource> <max> <holder> [note]   exit 0 held, 75 queued
#   slots.sh heartbeat <resource> <holder>               renew the held-since time
#   slots.sh release <resource> <holder>                 prints the next waiter
#   slots.sh status  [resource]
#
# First come, first served. An entry with a pid is dropped when that process
# is gone. An entry from a plain `acquire` has no pid and stays until released,
# unless T3_SLOTS_STALE_MIN gives held entries an age limit.
# State dir: $T3_SLOTS_DIR, default ~/.local/state/t3-orchestrate/slots.
set -euo pipefail

root="${T3_SLOTS_DIR:-$HOME/.local/state/t3-orchestrate/slots}"
jobs_dir="${T3_SLOTS_JOBS_DIR:-$root.jobs}"
self="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"
poll="${T3_SLOTS_POLL:-2}"

die() { echo "slots: $*" >&2; exit 2; }
valid() { [[ "$1" =~ ^[A-Za-z0-9._:-]+$ && "$1" != . && "$1" != .. ]] || die "invalid $2: '$1' (use A-Z a-z 0-9 . _ : -)"; }
valid_max() { [[ "$1" =~ ^[1-9][0-9]*$ ]] || die "max must be a positive integer"; }

# The lock lives on fd 9, so the system frees it however this process ends.
lock() {
  exec 9>>"$dir/.flock"
  perl -e 'use Fcntl ":flock"; open(my $f, ">>&=", 9) or die; until (flock($f, LOCK_EX)) { die $! unless $!{EINTR} }'
}

setup() {
  valid "$1" resource
  dir="$root/$1"
  mkdir -p "$dir"
  touch "$dir/holders" "$dir/queue"
}

started() { LC_ALL=C ps -o lstart= -p "$1" 2>/dev/null | tr -s ' ' | sed 's/^ //; s/ $//' || true; }
# A pid can be reused, so the start time must match too. Unknown counts as alive.
alive() {
  kill -0 "$1" 2>/dev/null || return 1
  local now; now=$(started "$1")
  [ -z "$now" ] || [ -z "$2" ] || [ "$now" = "$2" ]
}

# Rows: holder, since, note, pid, process start. The last two may be missing.
prune() {
  local f line pid start since limit="${T3_SLOTS_STALE_MIN:-0}" now; now=$(date +%s)
  for f in holders queue; do
    : > "$dir/$f.tmp"
    while IFS= read -r line; do
      [ -n "$line" ] || continue
      pid=$(printf '%s' "$line" | cut -f4); start=$(printf '%s' "$line" | cut -f5)
      since=$(printf '%s' "$line" | cut -f2)
      if [ -n "$pid" ]; then
        alive "$pid" "$start" || continue
      elif [ "$f" = holders ] && [ "$limit" -gt 0 ] && [ $((now - since)) -gt $((limit * 60)) ]; then
        echo "slots: dropped $(printf '%s' "$line" | cut -f1), held over $limit min without a heartbeat" >&2
        continue
      fi
      printf '%s\n' "$line" >> "$dir/$f.tmp"
    done < "$dir/$f"
    mv "$dir/$f.tmp" "$dir/$f"
  done
}

has() { awk -F'\t' -v h="$1" '$1 == h { f = 1 } END { exit !f }' "$2"; }
drop() { awk -F'\t' -v h="$1" '$1 != h' "$2" > "$2.tmp" && mv "$2.tmp" "$2"; }
count() { grep -c . "$1" || true; }
row() { # holder note pid
  local start=""; [ -z "$3" ] || start=$(started "$3")
  printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$(date +%s)" "$(printf '%s' "$2" | tr '\t\n' '  ')" "$3" "$start"
}

job_path() { valid "$1" job; job="$jobs_dir/$1"; [ -d "$job" ] || die "no such job: $1"; }
runner_alive() {
  [ -s "$job/runner" ] || return 0   # not started yet
  alive "$(cut -f1 "$job/runner")" "$(cut -f2 "$job/runner")"
}

follow() { # start offset in the log
  local offset="$1" size state="" new
  while :; do
    # Read the end marker before the log, so the last output is never missed.
    local ended=""
    if [ -s "$job/exit" ]; then ended=$(cat "$job/exit")
    elif ! runner_alive; then sleep 0.2; if [ -s "$job/exit" ]; then ended=$(cat "$job/exit"); else ended=137; fi
    fi
    new=$(cat "$job/state" 2>/dev/null || true)
    if [ "$new" != "$state" ]; then state="$new"; [ -z "$state" ] || echo "slots: $state" >&2; fi
    size=$(wc -c < "$job/log" | tr -d ' ')
    if [ "$size" -gt "$offset" ]; then
      tail -c "+$((offset + 1))" "$job/log" | head -c "$((size - offset))" || true
      offset="$size"
    fi
    if [ -n "$ended" ]; then return "$ended"; fi
    sleep 0.5
  done
}

cmd="${1:-}"; shift || true
case "$cmd" in
  acquire)
    # Internal: --pid ties the entry to a process, --queue-pid only the wait.
    pid="" queue_pid=""
    case "${1:-}" in
      --pid) pid="$2" queue_pid="$2"; shift 2 ;;
      --queue-pid) queue_pid="$2"; shift 2 ;;
    esac
    [ $# -ge 3 ] || die "usage: acquire <resource> <max> <holder> [note]"
    res="$1" max="$2" holder="$3" note="${4:-}"
    valid_max "$max"
    valid "$holder" holder
    setup "$res"; lock; prune
    if has "$holder" "$dir/holders"; then echo "held $res by $holder"; exit 0; fi
    held=$(count "$dir/holders")
    if has "$holder" "$dir/queue"; then
      ahead=$(awk -F'\t' -v h="$holder" '$1 == h { print NR - 1; exit }' "$dir/queue")
    else
      ahead=$(count "$dir/queue")
    fi
    if [ $((max - held)) -gt "$ahead" ]; then
      drop "$holder" "$dir/queue"
      row "$holder" "$note" "$pid" >> "$dir/holders"
      echo "acquired $res ($((held + 1))/$max) by $holder"
      exit 0
    fi
    has "$holder" "$dir/queue" || row "$holder" "$note" "$queue_pid" >> "$dir/queue"
    pos=$(awk -F'\t' -v h="$holder" '$1 == h { print NR; exit }' "$dir/queue")
    echo "queued $res position $pos ($held/$max held)"
    exit 75
    ;;
  heartbeat)
    [ $# -eq 2 ] || die "usage: heartbeat <resource> <holder>"
    valid "$2" holder
    setup "$1"; lock
    has "$2" "$dir/holders" || { echo "not holding $1: $2" >&2; exit 1; }
    awk -F'\t' -v OFS='\t' -v h="$2" -v now="$(date +%s)" '$1 == h { $2 = now } { print }' \
      "$dir/holders" > "$dir/holders.tmp" && mv "$dir/holders.tmp" "$dir/holders"
    echo "renewed $1 for $2"
    ;;
  release)
    [ $# -eq 2 ] || die "usage: release <resource> <holder>"
    res="$1" holder="$2"
    valid "$holder" holder
    setup "$res"; lock; prune
    if has "$holder" "$dir/holders"; then
      drop "$holder" "$dir/holders"; echo "released $res by $holder"
    elif has "$holder" "$dir/queue"; then
      drop "$holder" "$dir/queue"; echo "left queue $res: $holder"
    else
      echo "not holding $res: $holder"
    fi
    next=$(head -n1 "$dir/queue" | cut -f1)
    [ -n "$next" ] && echo "next: $next"
    exit 0
    ;;
  status)
    [ -d "$root" ] || { echo "no slots"; exit 0; }
    if [ $# -ge 1 ]; then valid "$1" resource; set -- "$root/$1"; else set -- "$root"/*; fi
    now=$(date +%s)
    for d in "$@"; do
      [ -d "$d" ] || continue
      ( setup "$(basename "$d")"; lock; prune )
      echo "$(basename "$d"):"
      for f in holders queue; do
        [ -f "$d/$f" ] || continue
        awk -F'\t' -v now="$now" -v kind="$f" \
          '{ printf "  %-7s %s  %dm  %s\n", kind, $1, (now - $2) / 60, $3 }' "$d/$f"
      done
    done
    ;;
  run)
    [ $# -ge 5 ] && [ "$4" = -- ] || die "usage: run <resource> <max> <holder> -- <cmd...>"
    res="$1" max="$2" holder="$3"; shift 4
    valid "$res" resource; valid_max "$max"; valid "$holder" holder
    # Already inside a slot for this resource: a second one could deadlock.
    case ":${T3_SLOTS_HELD:-}:" in *":$res:"*) exec "$@" ;; esac
    mkdir -p "$jobs_dir"
    for old in "$jobs_dir"/*/exit; do
      [ -f "$old" ] && [ -n "$(find "$old" -mtime +7)" ] && rm -rf "$(dirname "${old:?}")"
    done
    id="$res-$(date +%s)-$$"
    job="$jobs_dir/$id"; mkdir "$job"; : > "$job/log"
    echo "slots: job $id, log $job/log" >&2
    # A new session, so nothing that stops the caller's process group stops the job.
    perl -MPOSIX=setsid -e 'exit 0 if fork() // die $!; setsid(); exec { $ARGV[0] } @ARGV or die $!' \
      bash "$self" _runner "$id" "$res" "$max" "$holder" "$@" < /dev/null >> "$job/log" 2>&1
    trap 'echo "slots: job $id goes on. Follow: slots.sh wait $id. Stop: slots.sh cancel $id" >&2; exit 143' INT TERM HUP
    code=0; follow 0 || code=$?
    exit "$code"
    ;;
  _runner)
    id="$1" res="$2" max="$3" holder="$4"; shift 4
    job="$jobs_dir/$id" child=""
    finish() {
      local code=$?
      trap - EXIT; trap '' INT TERM HUP
      bash "$self" release "$res" "$id" > /dev/null || true
      echo "$code" > "$job/exit.tmp"; mv "$job/exit.tmp" "$job/exit"
      exit "$code"
    }
    trap finish EXIT
    trap '[ -z "$child" ] || kill -TERM "$child" 2>/dev/null || true; exit 143' INT TERM HUP
    printf '%s\t%s\n' "$$" "$(started $$)" > "$job/runner.tmp"; mv "$job/runner.tmp" "$job/runner"
    until line=$(bash "$self" acquire --pid $$ "$res" "$max" "$id" "$holder: $*"); do
      [ -n "$line" ] || exit 2
      echo "$line" > "$job/state"
      sleep "$poll" & wait $! || true
    done
    echo "$line" > "$job/state"
    export T3_SLOTS_HELD="${T3_SLOTS_HELD:-}:$res"
    "$@" & child=$!
    code=0; wait "$child" || code=$?
    exit "$code"
    ;;
  wait)
    [ $# -eq 1 ] || die "usage: wait <job>"
    job_path "$1"
    size=$(wc -c < "$job/log" | tr -d ' ')
    code=0; follow "$((size > 4000 ? size - 4000 : 0))" || code=$?
    exit "$code"
    ;;
  cancel)
    [ $# -eq 1 ] || die "usage: cancel <job>"
    job_path "$1"
    [ ! -s "$job/exit" ] || { echo "already ended: $1"; exit 0; }
    [ -s "$job/runner" ] || die "job $1 has not started yet, try again"
    if runner_alive; then
      group=$(cut -f1 "$job/runner")
      kill -TERM -- "-$group" 2>/dev/null || true
      for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 -- "-$group" 2>/dev/null || break; sleep 0.5; done
      kill -KILL -- "-$group" 2>/dev/null || true
    fi
    echo "cancelled $1"
    ;;
  *) die "usage: slots.sh run|wait|cancel|acquire|heartbeat|release|status (see header)" ;;
esac
