#!/usr/bin/env bash
# PreToolUse hook for Claude Code (~/.claude/settings.json) and Codex
# (~/.codex/hooks.json). Blocks a `gh pr|issue create|edit|comment` call whose
# body holds a ```mermaid block that mermaid.parse rejects, so a diagram that
# GitHub would show as "Parse error on line N" never gets posted. Exit 2 plus a
# stderr report (block index, parse error, offending line) is "deny".
#
# The body is read from the command text itself, which covers --body, -b and
# heredocs, and from files named by --body-file or -F. `gh api` calls are out of
# scope: their body sits in -f/-F fields or a JSON --input file.
#
# Without a mermaid fence the hook exits before node starts. Otherwise it runs
# mermaid/check-mermaid.mjs with the deps pinned in mermaid/package-lock.json,
# installed once by `npm ci` into ${XDG_CACHE_HOME:-~/.cache}/agent-hooks/
# mermaid-<hash>, where the hash covers the lockfile and the checker. A setup
# failure (no node, no network on the first run) allows the call with a
# warning: this is a backstop, not the only check. Added 09.12.2026.
set -uo pipefail

payload="$(cat)"
command="$(jq -r '.tool_input.command // empty' <<<"$payload" 2>/dev/null)"
[ -n "$command" ] || exit 0

grep -qE '(^|[;&|(` ])gh[[:space:]]+(pr|issue)[[:space:]]+(create|edit|comment)([[:space:]]|$)' <<<"$command" || exit 0

text="$command"
while IFS= read -r f; do
  f="${f%\"}"; f="${f#\"}"; f="${f%\'}"; f="${f#\'}"
  f="${f/#\~/$HOME}"
  [ -n "$f" ] && [ "$f" != "-" ] && [ -f "$f" ] && text+=$'\n'"$(cat "$f")"
done < <(grep -oE -- '(--body-file|-F)[= ]+("[^"]+"|'"'"'[^'"'"']+'"'"'|[^ ;&|]+)' <<<"$command" | sed -E 's/^(--body-file|-F)[= ]+//')

# \` is a backtick escaped inside a double-quoted --body
grep -qiE '((\\?`){3,}|~{3,})[[:space:]]*mermaid' <<<"$text" || exit 0

hook_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
src="$hook_dir/mermaid"
warn() { echo "check-mermaid-blocks: $1; the mermaid blocks were not checked." >&2; exit 0; }
command -v node >/dev/null && command -v npm >/dev/null || warn "node or npm is missing"

hash="$(cat "$src/package-lock.json" "$src/check-mermaid.mjs" | shasum -a 256 | cut -c1-16)"
cache="${XDG_CACHE_HOME:-$HOME/.cache}/agent-hooks/mermaid-$hash"
if [ ! -f "$cache/.installed" ]; then
  mkdir -p "$(dirname "$cache")"
  tmp="$(mktemp -d "$cache.XXXXXX")" || warn "cannot create $cache"
  cp "$src/package.json" "$src/package-lock.json" "$src/check-mermaid.mjs" "$tmp/"
  if ! (cd "$tmp" && npm ci --ignore-scripts --no-fund --no-audit --loglevel=error >/dev/null 2>&1); then
    rm -rf "$tmp"; warn "npm ci of the pinned mermaid deps failed"
  fi
  touch "$tmp/.installed"
  # another hook run may have finished first; either copy is the same lockfile
  mv "$tmp" "$cache" 2>/dev/null || rm -rf "$tmp"
fi

# Turn the shell text back into the Markdown gh would post: undo \` and \" from
# double-quoted bodies, start a fence that follows --body " on its own line, and
# drop the closing quote or parenthesis glued to a closing fence.
md="$(mktemp)"; trap 'rm -f "$md"' EXIT
printf '%s\n' "$text" | perl -pe '
  s/\\([`"\$\\])/$1/g;
  s/(--body|-b)[= ]+["\x27]?(?=(`{3,}|~{3,}))/$1\n/g;
  s/^(\s*(?:`{3,}|~{3,}))["\x27)]+.*$/$1/;
' >"$md"

report="$(node "$cache/check-mermaid.mjs" "$md" 2>&1)"
case $? in
  0) exit 0 ;;
  1) printf 'Blocked: a mermaid diagram in this body does not parse, so GitHub would show a parse error instead of the diagram. Fix the block and run the command again.\n\n%s\n' "$report" >&2; exit 2 ;;
  *) warn "the checker failed: $report" ;;
esac
