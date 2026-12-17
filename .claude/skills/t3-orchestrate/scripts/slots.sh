#!/usr/bin/env bash
# Named counting semaphore for a swarm of agent threads that share a scarce
# resource on this machine (a dev stack, a database, a browser, a GPU).
# State is plain files, so it survives agent restarts and can be inspected.
#
#   slots.sh acquire <resource> <max> <holder> [note]   exit 0 held, 75 queued
#   slots.sh release <resource> <holder>                 prints the next waiter
#   slots.sh status  [resource]
#
# A queued holder keeps its place; acquire again to take a free slot.
# State dir: $T3_SLOTS_DIR, default ~/.local/state/t3-orchestrate/slots.
set -euo pipefail

root="${T3_SLOTS_DIR:-$HOME/.local/state/t3-orchestrate/slots}"

die() { echo "slots: $*" >&2; exit 2; }
valid() { [[ "$1" =~ ^[A-Za-z0-9._:-]+$ ]] || die "invalid $2: '$1' (use A-Z a-z 0-9 . _ : -)"; }

lock() {
  local tries=0
  until mkdir "$dir/.lock" 2>/dev/null; do
    tries=$((tries + 1))
    [ "$tries" -lt 100 ] || die "lock busy for $dir (remove $dir/.lock if no slots.sh is running)"
    sleep 0.1
  done
  trap 'rmdir "$dir/.lock" 2>/dev/null || true' EXIT
}

setup() {
  valid "$1" resource
  dir="$root/$1"
  mkdir -p "$dir"
  touch "$dir/holders" "$dir/queue"
}

has() { awk -F'\t' -v h="$1" '$1 == h { f = 1 } END { exit !f }' "$2"; }
drop() { awk -F'\t' -v h="$1" '$1 != h' "$2" > "$2.tmp" && mv "$2.tmp" "$2"; }
count() { grep -c . "$1" || true; }

cmd="${1:-}"; shift || true
case "$cmd" in
  acquire)
    [ $# -ge 3 ] || die "usage: acquire <resource> <max> <holder> [note]"
    res="$1" max="$2" holder="$3" note="${4:-}"
    [[ "$max" =~ ^[1-9][0-9]*$ ]] || die "max must be a positive integer"
    valid "$holder" holder
    setup "$res"; lock
    if has "$holder" "$dir/holders"; then echo "held $res by $holder"; exit 0; fi
    held=$(count "$dir/holders")
    ahead=0
    if has "$holder" "$dir/queue"; then
      ahead=$(awk -F'\t' -v h="$holder" '$1 == h { print NR - 1; exit }' "$dir/queue")
    else
      ahead=$(count "$dir/queue")
    fi
    if [ $((max - held)) -gt "$ahead" ]; then
      drop "$holder" "$dir/queue"
      printf '%s\t%s\t%s\n' "$holder" "$(date +%s)" "$note" >> "$dir/holders"
      echo "acquired $res ($((held + 1))/$max) by $holder"
      exit 0
    fi
    has "$holder" "$dir/queue" || printf '%s\t%s\t%s\n' "$holder" "$(date +%s)" "$note" >> "$dir/queue"
    pos=$(awk -F'\t' -v h="$holder" '$1 == h { print NR; exit }' "$dir/queue")
    echo "queued $res position $pos ($held/$max held)"
    exit 75
    ;;
  release)
    [ $# -eq 2 ] || die "usage: release <resource> <holder>"
    res="$1" holder="$2"
    valid "$holder" holder
    setup "$res"; lock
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
      echo "$(basename "$d"):"
      for f in holders queue; do
        [ -f "$d/$f" ] || continue
        awk -F'\t' -v now="$now" -v kind="$f" \
          '{ printf "  %-7s %s  %dm  %s\n", kind, $1, (now - $2) / 60, $3 }' "$d/$f"
      done
    done
    ;;
  *) die "usage: slots.sh acquire|release|status (see header)" ;;
esac
