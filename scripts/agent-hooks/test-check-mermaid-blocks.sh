#!/usr/bin/env bash
# Tests .config/agent-hooks/check-mermaid-blocks.sh by feeding it PreToolUse
# payloads. Run with `bash scripts/agent-hooks/test-check-mermaid-blocks.sh`.
# The first run installs the pinned mermaid deps into the cache (needs network).
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
hook="$repo/.config/agent-hooks/check-mermaid-blocks.sh"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
fails=0; passes=0

bad_note='    Note over B: B has it; nothing is recalled'
good_note='    Note over B: B has it, and nothing is recalled'
diagram() { printf '## Flow\n\n```mermaid\nsequenceDiagram\n    participant A\n    participant B\n    A->>B: hand over\n%s\n```\n' "$1"; }

# run <name> <expected exit> <expected stderr text> <command>
run() {
  local name="$1" want="$2" text="$3" cmd="$4" err code
  err="$(jq -n --arg c "$cmd" '{tool_name:"Bash",tool_input:{command:$c}}' | bash "$hook" 2>&1 >/dev/null)"
  code=$?
  if [ "$code" = "$want" ] && { [ -z "$text" ] || grep -qF -- "$text" <<<"$err"; }; then
    passes=$((passes + 1)); echo "  ok   $name"
  else
    fails=$((fails + 1)); echo "  FAIL $name (exit $code, want $want; want text '$text')"; sed 's/^/       /' <<<"$err"
  fi
}

diagram "$bad_note" >"$tmp/bad.md"
diagram "$good_note" >"$tmp/good.md"

echo 'check-mermaid-blocks.sh'
run 'a bad Note in --body is blocked' 2 'Note over B: B has it; nothing is recalled' \
  "gh pr create --title t --body \"\$(cat <<'EOF'
$(cat "$tmp/bad.md")
EOF
)\""
run 'the report names the block and the line' 2 'line 5 of the block' \
  "gh pr edit 12 --body \"\$(cat <<'EOF'
$(cat "$tmp/bad.md")
EOF
)\""
printf -- '```mermaid\n---\ntitle: x\n---\n%%%%{init: {"theme":"dark"}}%%%%\n\nsequenceDiagram\n%s\n```\n' "$bad_note" >"$tmp/frontmatter.md"
run 'the line is found after frontmatter and a directive' 2 'line 7 of the block' "gh pr create --body-file $tmp/frontmatter.md"
run 'the fixed Note in --body passes' 0 '' \
  "gh pr create --title t --body \"\$(cat <<'EOF'
$(cat "$tmp/good.md")
EOF
)\""
run 'a body without mermaid passes' 0 '' 'gh pr create --title t --body "## Summary

Plain text; with a semicolon."'
run 'a bad --body-file is blocked' 2 'Block 1' "gh pr create --title t --body-file $tmp/bad.md"
run 'a bad -F file is blocked' 2 'Block 1' "gh issue comment 5 -F '$tmp/bad.md'"
run 'a good --body-file passes' 0 '' "gh issue create --title t --body-file=$tmp/good.md"
run 'escaped backticks in a double-quoted body are checked' 2 'Block 1' \
  "gh pr comment 7 --body \"\\\`\\\`\\\`mermaid
sequenceDiagram
$bad_note
\\\`\\\`\\\`\""
run 'a fence right after --body " and a quote after the closing fence pass' 0 '' \
  "gh pr comment 7 -b '\`\`\`mermaid
flowchart TD
  A --> B
\`\`\`'"
run 'arguments after the quote that closes the body are not diagram text' 0 '' \
  "gh pr create --body \"## Flow

\\\`\\\`\\\`mermaid
sequenceDiagram
$good_note
\\\`\\\`\\\`\" --title \"x\" --draft"
run 'the second of two blocks is named' 2 'Block 2' "gh pr create --body-file $tmp/good.md -t x && gh pr comment 1 --body-file $tmp/bad.md"
run 'gh pr view is ignored' 0 '' "gh pr view 1 # \`\`\`mermaid"
run 'other commands are ignored' 0 '' "cat $tmp/bad.md"

echo "$passes passed, $fails failed"
[ "$fails" = 0 ]
