#!/usr/bin/env bash
# Wrap a body fragment in a full HTML document with kit.css and kit.js inlined.
# Usage: bash wrap.sh <body.html> <out.html> [extra-head.html]
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "usage: bash wrap.sh <body.html> <out.html> [extra-head.html]" >&2
  exit 2
fi

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
kit="$root/kit.css"
kitjs="$root/kit.js"
body="$1"
out="$2"
head="${3:-}"

[[ -f "$body" ]] || { echo "wrap.sh: no such body file: $body" >&2; exit 1; }
[[ -z "$head" || -f "$head" ]] || { echo "wrap.sh: no such head file: $head" >&2; exit 1; }

{
  printf '<!DOCTYPE html>\n<html><head><meta charset="utf-8">\n'
  printf '<meta name="viewport" content="width=device-width, initial-scale=1">\n<style>\n'
  cat "$kit"
  printf '</style>\n'
  [[ -n "$head" ]] && cat "$head"
  printf '</head><body>\n<div class="vk">\n'
  cat "$body"
  printf '\n</div>\n<script>\n'
  cat "$kitjs"
  printf '</script>\n</body></html>\n'
} > "$out"

echo "$out"
