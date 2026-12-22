#!/usr/bin/env bash
#
# Git clean filter for T3 Code's settings.json and client-settings.json (see
# .gitattributes).
#
# T3 Code writes these files through the stow links. Some of what it writes does
# not belong in a public repo: per-project commands, the names of connected MCP
# servers, microphone names and ids, and title examples taken from real
# conversations. Project keys are also UUIDs from one machine's database, so they mean nothing elsewhere.
#
# The filter removes them from what git stores. The live files keep them.
# Without an argument it filters stdin. `check` exits 1 when the staged version
# still holds something the filter removes, which happens in a clone where
# install.sh has not configured the filter.

set -uo pipefail

FILES=".t3/userdata/settings.json .t3/userdata/client-settings.json"

clean() {
  jq --indent 2 '
    del(.projectScriptOverrides, .projectAutoPullOverrides,
        .projectSettingsOverrides, .disabledAgentMcpServers,
        .voiceMicrophones)
    | if .threadTitleInstructions
      then .threadTitleInstructions |= sub("\n\nExamples:\n.*?(?=\n\n|$)"; ""; "m")
      else . end'
}

case "${1:-}" in
  "") clean ;;
  check)
    rc=0
    for file in $FILES; do
      staged="$(git show ":$file" 2>/dev/null)" || continue
      cleaned="$(printf '%s\n' "$staged" | clean)" || { rc=1; continue; }
      [ "$staged" = "$cleaned" ] && continue
      echo "$file is staged with machine-local or private values." >&2
      rc=1
    done
    [ "$rc" -eq 0 ] || {
      echo "  Configure the filter (t3_settings_filter in install.sh), then run:" >&2
      echo "  git add --renormalize $FILES" >&2
    }
    exit $rc
    ;;
  *) echo "usage: $(basename "$0") [check]" >&2; exit 64 ;;
esac
