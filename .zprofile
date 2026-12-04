# Login-shell PATH. Runs after .zshenv and after /etc/zprofile's path_helper, so
# it is the last word on PATH order for login shells (terminals, agent shells).
eval "$(/opt/homebrew/bin/brew shellenv)"

# Added by Toolbox App
export PATH="$PATH:$HOME/Library/Application Support/JetBrains/Toolbox/scripts"

# Added by OrbStack: command-line tools and integration
# This won't be added again if you remove it.
source ~/.orbstack/shell/init.zsh 2>/dev/null || :

# path_helper and `brew shellenv` above undo the order .zshenv set.
# Put these back first: ~/.local/bin tools must win over same-named macOS binaries in
# /usr/bin, and ~/.dotnet (SDK 10) over /usr/local/share/dotnet (runtime-only cask,
# via /etc/paths.d) and Homebrew's dotnet formula. doctor.sh checks the result.
typeset -U path PATH
path=("$HOME/.local/bin" "$HOME/.dotnet" "$HOME/.dotnet/tools" $path)
