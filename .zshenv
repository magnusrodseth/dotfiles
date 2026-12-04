#!/bin/zsh
# .zshenv: env vars + PATH for ALL shells (interactive, non-interactive, scripts).
# Keep this fast: no subprocess spawns beyond brew shellenv.

# Homebrew (must come first so subsequent which lookups work)
if [[ -f "/opt/homebrew/bin/brew" ]]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi

# Locale & XDG
export LC_ALL=en_US.UTF-8
export XDG_CONFIG_HOME="$HOME/.config"

# Default editor (used by git, scripts, etc.)
export EDITOR="zed -w"
export VISUAL="$EDITOR"

# Java
export JAVA_HOME="/opt/homebrew/opt/openjdk@21"

# pnpm. Both entries are needed: pnpm <=9 put global shims directly in
# $PNPM_HOME, pnpm 11 puts them in $PNPM_HOME/bin. Old shims still live in the
# former, so dropping either breaks half the global CLIs.
export PNPM_HOME="$HOME/Library/pnpm"

# Android SDK
export ANDROID_HOME="$HOME/Library/Android/sdk"

# 1Password / SpareBank1 CLI: default to the personal account (two accounts registered)
export OP_ACCOUNT=my.1password.eu
export SB1_STORE=op
export SB1_OP_ACCOUNT=my.1password.eu

# 1Password / Skatteetaten CLI (skt): same personal account
export SKT_STORE=op
export SKT_OP_ACCOUNT=my.1password.eu

# Cargo
[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"

# Local bin env (uv installer, etc.)
[ -f "$HOME/.local/bin/env" ] && . "$HOME/.local/bin/env"

# .NET SDK from dotnet-install.sh (scripts/standalone/install.sh). Homebrew's
# `dotnet` formula (pulled by powershell) is a newer major and fails repos that
# pin 10.0 in global.json, so it is kept unlinked. Login shells get ~/.dotnet
# first from .zprofile, since brew shellenv and path_helper reorder PATH there.
export DOTNET_ROOT="$HOME/.dotnet"

# PATH (single consolidated assignment; later entries win on collision via case check)
typeset -U path PATH  # dedupe
path=(
  "$HOME/.local/bin"
  "$PNPM_HOME"
  "$PNPM_HOME/bin"
  "$HOME/.bun/bin"
  "$HOME/.deno/bin"
  "$HOME/.resend/bin"
  "$HOME/.cargo/bin"
  "$HOME/.dotnet"
  "$HOME/.dotnet/tools"
  "$JAVA_HOME/bin"
  "$ANDROID_HOME/platform-tools"
  "/Library/TeX/texbin"
  $path
)
export PATH

# Agent shells: pass an unmatched glob through literally, as bash does, instead
# of aborting the whole command. Agents write `grep --include=*.tsx` and
# `rg -g *.ts` unquoted, and zsh's default `nomatch` killed those commands with
# "no matches found" in three sessions the week of 13.11.2026. Interactive
# shells keep zsh's default. Claude Code builds its shell snapshot from the
# options set here, so this reaches every Bash tool call.
if [[ "$CLAUDECODE" == "1" || -n "$CLAUDE_CODE_CHILD_SESSION" ]]; then
  setopt no_nomatch
fi
