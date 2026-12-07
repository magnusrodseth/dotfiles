#!/usr/bin/env bash
# PreToolUse hook for Claude Code and Codex. Before an agent runs `git commit`
# or `git push` in a repo that opts in with `git config agent.sensitiveReview
# true`, it denies the call once and tells the agent to review its own diff for
# sensitive content. The agent re-runs the command with the marker comment
# `# sensitive-review: done` once the review is clean.
#
# gitleaks in the repo's pre-commit and pre-push hooks catches credentials.
# Personal data and employer- or customer-internal facts have no pattern, so
# this hook asks for a review instead of trying to detect them. The marker is
# an acknowledgement, not proof: the gate makes skipping the review a
# deliberate act. Added 03.12.2026.
set -uo pipefail

payload="$(cat)"
command="$(jq -r '.tool_input.command // empty' <<<"$payload" 2>/dev/null)"
[ -n "$command" ] || exit 0

grep -qE '(^|[;&|(` ])git([[:space:]]+(-[Cc][[:space:]]+[^[:space:]]+|--[a-z-]+(=[^[:space:]]+)?))*[[:space:]]+(commit|push)([[:space:]]|$)' <<<"$command" || exit 0
grep -q 'sensitive-review: done' <<<"$command" && exit 0

dir="$(jq -r '.cwd // empty' <<<"$payload" 2>/dev/null)"
[ -n "$dir" ] || dir="$PWD"
c_dir="$(grep -oE 'git[[:space:]]+-C[[:space:]]+("[^"]+"|[^[:space:]]+)' <<<"$command" | head -1 | sed -E 's/^git[[:space:]]+-C[[:space:]]+//; s/^"//; s/"$//')"
cd_dir="$(grep -oE '(^|[;&|][[:space:]]*)cd[[:space:]]+("[^"]+"|[^[:space:];&|]+)' <<<"$command" | tail -1 | sed -E 's/^[;&|]?[[:space:]]*cd[[:space:]]+//; s/^"//; s/"$//')"
for d in "$c_dir" "$cd_dir"; do
  [ -n "$d" ] || continue
  d="${d/#\~/$HOME}"; d="${d/#\$HOME/$HOME}"; d="${d/#\$\{HOME\}/$HOME}"
  case "$d" in /*) ;; *) d="$dir/$d" ;; esac
  [ -d "$d" ] && dir="$d" && break
done

[ "$(git -C "$dir" config --get agent.sensitiveReview 2>/dev/null)" = "true" ] || exit 0
repo="$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null)"

cat >&2 <<EOF
Paused: review your diff for sensitive content before it leaves the machine. ${repo:-This repo} sets agent.sensitiveReview, because it is public.

1. Read the exact diff: \`git diff --cached\` before a commit, \`git log -p HEAD --not --remotes\` before a push.
2. Under about 30 changed lines, review it yourself line by line. Otherwise give it to one fresh-context reviewer (Claude Code: Agent with subagent_type general-purpose, never fork; Codex: spawn_agent without fork). Send only the diff and this list, not your explanation of the change.
3. Flag every line that exposes:
   - credentials, tokens, keys, or session or auth files
   - personal data: email addresses, phone numbers, home addresses, health, finances, or private people's names
   - employer- or customer-internal facts: customer names, internal URLs, hostnames, IPs, tenant, subscription or resource IDs, private repo contents, unreleased plans
   - text copied from email, chat, tickets or meetings
4. Fix or remove every finding you agree with. Tell the user about any you leave in, and why.
5. Run the same command again with \` # sensitive-review: done\` appended as a shell comment after the last argument, outside every quote. Never put it inside a commit message, heredoc or -m string: there it becomes part of the message.
EOF
exit 2
