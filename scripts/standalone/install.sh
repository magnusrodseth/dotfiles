#!/usr/bin/env bash
#
# install.sh - CLIs that no package list in this repo declares.
#
# Each one ships its own installer, or comes from `uv tool`. A tool that is
# already on PATH is left alone, so the script is idempotent; pass --force to
# reinstall all of them. The curl installers write to ~/.local/bin, which
# .zshenv and install.sh's bootstrap_env() put first on PATH.
#
# --update moves the .NET SDK to the newest patch of its channel and deletes
# the older patches. A plain run never updates it: any SDK of the channel
# counts as ok.
#
#   claude        Claude Code CLI, native installer. The Brewfile's
#                 `cask "claude"` is the desktop app, not this CLI.
#   ntn           Notion CLI (ntn.dev).
#   basedpyright  Python LSP, as a uv tool.
#   .NET SDK      Channel 10.0 into ~/.dotnet via dotnet-install.sh. Not from
#                 Homebrew: the `dotnet` formula (pulled in by powershell) is a
#                 newer major, and the `dotnet-sdk` cask needs sudo and conflicts
#                 with `cask "dotnet-runtime"`.
#   credprovider  Azure Artifacts credential provider (~/.nuget/plugins), for
#                 private NuGet feeds on Azure DevOps.
#
# beautify-screenshot is not here: scripts/npm/npm_packages.txt installs it.
#
# Usage: install.sh [--force | --update]

set -uo pipefail

force=0
update=0
case "${1-}" in
  "") ;;
  --force) force=1 ;;
  --update) update=1 ;;
  *) sed -n 's/^# Usage: //p' "$0"; exit 2 ;;
esac

export PATH="$HOME/.local/bin:$PATH"
mkdir -p "$HOME/.local/bin"
failed=()

have() { [ "$force" -eq 0 ] && command -v "$1" >/dev/null 2>&1; }

# curl_install <command> <url> [env assignment...]
curl_install() {
  local cmd="$1" url="$2"; shift 2
  if have "$cmd"; then
    echo "ok      $cmd"
    return 0
  fi
  if curl -fsSL "$url" | env "$@" bash; then
    echo "added   $cmd"
  else
    echo "FAILED  $cmd" >&2
    failed+=("$cmd")
  fi
}

curl_install claude https://claude.ai/install.sh
curl_install ntn https://ntn.dev NTN_INSTALL_DIR="$HOME/.local/bin"

UV_TOOLS=(basedpyright)
uv_flags=()
[ "$force" -eq 1 ] && uv_flags=(--force)
if ! command -v uv >/dev/null 2>&1; then
  echo "FAILED  uv tools: uv is not installed (it comes from the Brewfile)" >&2
  failed+=("uv tools")
else
  installed="$(uv tool list 2>/dev/null | awk '/^[^ -]/ {print $1}')"
  for t in "${UV_TOOLS[@]}"; do
    if [ "$force" -eq 0 ] && printf '%s\n' "$installed" | grep -qx "$t"; then
      echo "ok      $t (uv tool)"
    elif uv tool install ${uv_flags[@]+"${uv_flags[@]}"} "$t" >/dev/null; then
      echo "added   $t (uv tool)"
    else
      echo "FAILED  $t (uv tool)" >&2
      failed+=("$t")
    fi
  done
fi

DOTNET_CHANNEL=10.0
DOTNET_MAJOR="${DOTNET_CHANNEL%%.*}"
DOTNET_DIR="$HOME/.dotnet"

dotnet_sdks() { "$DOTNET_DIR/dotnet" --list-sdks 2>/dev/null | awk '{print $1}'; }
dotnet_has_major() { grep -q "^${DOTNET_MAJOR}\." <<<"$(dotnet_sdks)"; }
# Previews (10.0.100-rc.2...) are skipped: sort -V ranks them above their release.
dotnet_newest_sdk() { dotnet_sdks | grep -v -- - | sort -V | tail -1; }

# Copying the host to a new inode revived it after an in-place update was
# SIGKILLed (exit 137) on 11.12.2026. A clean test did not reproduce that, so
# the --list-sdks check after it is what decides success.
dotnet_install() {
  curl -fsSL https://dot.net/v1/dotnet-install.sh |
    bash -s -- --channel "$DOTNET_CHANNEL" --install-dir "$DOTNET_DIR" >/dev/null || return 1
  rm -f "$DOTNET_DIR/dotnet.new" &&
    cp -p "$DOTNET_DIR/dotnet" "$DOTNET_DIR/dotnet.new" &&
    mv -f "$DOTNET_DIR/dotnet.new" "$DOTNET_DIR/dotnet" || return 1
  dotnet_has_major
}

# Only the folders the SDK and runtime installers write. Workload packs are
# left alone, because their versions do not follow the runtime's. Previews are
# never chosen as newest and never deleted. A folder that resolves outside
# ~/.dotnet through a symlink is skipped.
dotnet_prune() {
  local root dir path name newest
  root="$(cd "$DOTNET_DIR" && pwd -P)" || return 1
  for dir in "$DOTNET_DIR/sdk" "$DOTNET_DIR/host/fxr" "$DOTNET_DIR/templates" \
    "$DOTNET_DIR"/shared/Microsoft.NETCore.App "$DOTNET_DIR"/shared/Microsoft.AspNetCore.App \
    "$DOTNET_DIR"/packs/Microsoft.NETCore.App.Ref "$DOTNET_DIR"/packs/Microsoft.AspNetCore.App.Ref \
    "$DOTNET_DIR"/packs/Microsoft.NETCore.App.Host.*; do
    [ -d "$dir" ] || continue
    case "$(cd "$dir" && pwd -P)" in "$root"/*) ;; *) continue ;; esac
    newest="$(find "$dir" -mindepth 1 -maxdepth 1 -type d -name "${DOTNET_MAJOR}.*" ! -name '*-*' -exec basename {} \; | sort -V | tail -1)"
    [ -n "$newest" ] || continue
    for path in "$dir/$DOTNET_MAJOR".*; do
      name="$(basename "$path")"
      case "$name" in "$newest" | *-*) continue ;; esac
      [ -d "$path" ] || continue
      if rm -rf "$path"; then
        [ "$dir" = "$DOTNET_DIR/sdk" ] && rm -f "$DOTNET_DIR/$name".* "$DOTNET_DIR/${name}_"*
        echo "removed .NET ${dir#"$DOTNET_DIR"/}/$name"
      else
        echo "FAILED  remove .NET ${dir#"$DOTNET_DIR"/}/$name" >&2
        failed+=(".NET prune")
      fi
    done
  done
}

before="$(dotnet_newest_sdk)"
if [ "$force" -eq 0 ] && [ "$update" -eq 0 ] && dotnet_has_major; then
  echo "ok      .NET SDK $DOTNET_CHANNEL"
elif dotnet_install; then
  after="$(dotnet_newest_sdk)"
  if [ "$after" = "$before" ]; then
    echo "ok      .NET SDK $after"
  elif [ -n "$before" ]; then
    echo "updated .NET SDK $before -> $after"
  else
    echo "added   .NET SDK $after"
  fi
  [ "$update" -eq 1 ] && dotnet_prune
else
  echo "FAILED  .NET SDK $DOTNET_CHANNEL" >&2
  failed+=(".NET SDK")
fi

if [ "$force" -eq 0 ] && [ -d "$HOME/.nuget/plugins/netcore/CredentialProvider.Microsoft" ]; then
  echo "ok      artifacts-credprovider"
elif curl -fsSL https://aka.ms/install-artifacts-credprovider.sh | sh >/dev/null; then
  echo "added   artifacts-credprovider"
else
  echo "FAILED  artifacts-credprovider" >&2
  failed+=("artifacts-credprovider")
fi

if [ ${#failed[@]} -gt 0 ]; then
  echo "Standalone CLIs not installed: ${failed[*]}" >&2
  exit 1
fi
