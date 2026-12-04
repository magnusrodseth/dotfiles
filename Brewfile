# =============================================================================
# Brewfile
# =============================================================================
# Note: organized by category for readability. `brew bundle dump --force` will
# overwrite this structure, so prefer manual edits when adding new packages.

# === Taps ===
# `trusted:` below is not decoration. Homebrew 6 requires trust for non-official
# taps, and it omits untrusted taps from `brew bundle dump` silently, with no
# warning and no error. opencode, idb-companion and sgpt were therefore invisible
# to every dump-vs-Brewfile drift check until their INSTALL_RECEIPT.json files
# were read directly. Enumerate on-request formulae from receipts, not from dump.
#
# Trust otherwise lives only in ~/.config/homebrew/trust.json, which is untracked
# and machine-local, so a fresh clone would silently lose it and go blind again.
# Declaring it here makes it reproducible and reviewable in a diff. Note the two
# forms: `trusted: true` on a formula, and `trusted: { formulae: [...] }` on a
# tap (which is how a tap added by URL, like doppler, resolves).
tap "anomalyco/tap"
tap "aws/tap"
tap "beeftornado/rmtree"
tap "meta/fb"
tap "hashicorp/tap"
tap "homebrew/bundle"
tap "homebrew/services"
tap "jandedobbeleer/oh-my-posh"
tap "jesseduffield/lazydocker"
tap "jesseduffield/lazygit"
tap "mobile-dev-inc/tap"
tap "oven-sh/bun"
tap "steipete/tap"
tap "stripe/stripe-cli"
tap "supabase/tap"

# === Languages & SDKs ===
brew "deno"
brew "go"
brew "kotlin"
brew "node"
# Two versioned JDKs remain: @21 is pulled in by kotlin-language-server, @11 is
# required by pdftk-java. @17 was a leftover with no consumer and was removed on
# 28.07.2026. A plain openjdk (26) is also present as a dependency.
brew "openjdk@11"
brew "openjdk@21"
brew "perl"
brew "pipx"
brew "pnpm"
brew "poetry"
brew "powershell" # pwsh 7.x; the cask is gone. Pulls the dotnet formula, see .zshenv
brew "python@3.12"
# uv must stay brew-managed. It was previously installed by Astral's standalone
# script into ~/.cargo/bin, where nothing upgraded it: it sat at 0.4.28 (Oct
# 2024) for ~2 years while its cache grew to 105 GB unchecked. brew puts it on
# `brew upgrade` and makes `brew bundle check` (doctor.sh) notice its absence.
brew "uv"
brew "oven-sh/bun/bun", trusted: true

# === Databases ===
brew "supabase"

# === Build tools & libraries ===
brew "arm-none-eabi-gcc"
brew "berkeley-db", link: true
brew "cffi"
brew "cocoapods"
brew "cryptography"
brew "glib"
brew "cairo"
brew "harfbuzz"
brew "libavif"
brew "libffi"
brew "libfido2"
brew "libgit2"
brew "libidn2"
brew "libproxy"
brew "librsvg"
brew "libtiff"
brew "libxslt"
brew "luajit"
brew "make"
brew "netpbm"
brew "pango"
brew "pkgconf"
brew "portaudio"
brew "pycparser"
brew "qemu"
brew "tree-sitter"
brew "webp"
brew "jpeg-xl"
brew "aom"
brew "gd"
brew "gdk-pixbuf"
brew "gobject-introspection"
brew "gnutls"

# === Dev tools (CLI) ===
brew "ast-grep"
brew "atuin"
brew "bat"
brew "bottom"
brew "cmatrix"
brew "eza"
brew "fd"
brew "fzf"
brew "actionlint"
brew "git"
brew "git-delta"
brew "git-filter-repo"
brew "git-lfs"
# Staged-diff secret scan, wired into scripts/githooks/pre-commit. This repo is
# public and has leaked four credentials (Sanity, ngrok, Context7, Spotify);
# every other invariant here is enforced by a script, so this one is too.
brew "gitleaks"
brew "gh"
brew "gradle"
brew "meta/fb/idb-companion", trusted: true
brew "just"
brew "lazygit"
brew "mobile-dev-inc/tap/maestro", trusted: true
brew "mole"
brew "mosh"
brew "neovim"
brew "procs"
brew "ripgrep"
brew "rm-improved"
brew "ruff"
brew "rust-analyzer"
brew "stow"
brew "tmux"
brew "tree"
brew "xcodegen"
brew "yt-dlp"
brew "zoxide"
brew "zsh"
brew "jq"
brew "keyring"
brew "mkcert"
brew "telnet"

# === Language servers ===
brew "gopls"
brew "kotlin-language-server"
brew "lua-language-server"
brew "yaml-language-server"

# === Cloud & infra ===
brew "act"
brew "argocd"
brew "awscli"
brew "hcloud"
brew "trivy"
# security-watch scans lockfiles offline with it (scripts/security-watch)
brew "osv-scanner"
brew "railway"
# Must stay fully qualified with trusted:. terraform left homebrew-core over the
# BSL relicense, so a bare `brew "terraform"` resolves to hashicorp/tap and dies
# with "Refusing to load formula from untrusted tap", which aborted
# `brew bundle cleanup` entirely, leaving this file with no drift check at all.
brew "hashicorp/tap/terraform", trusted: true
brew "doppler"
brew "hashicorp/tap/terraform-ls", trusted: true
brew "jesseduffield/lazydocker/lazydocker", trusted: true
brew "stripe/stripe-cli/stripe", trusted: true
# Backs the `imsg` skill declared in scripts/skills/skill-lock.json; without
# it the skill installs fine and then fails at its first command.
brew "steipete/tap/imsg", trusted: true
# Terminal agent multiplexer (herdr.dev), installed on request.
brew "herdr"

# === Docs, content, media ===
brew "biber"
# Used by the Raycast strip-exif command (.config/raycast/extensions/).
brew "exiftool"
brew "ffmpeg"
brew "ghostscript"
brew "graphviz"
brew "imagemagick"
brew "markdown"
brew "mupdf"
brew "pandoc"
brew "pdftk-java"
brew "pygments"
brew "sphinx-doc"
brew "tesseract"
brew "typst"

# === AI / ML ===
brew "ollama"
brew "whisper.cpp"
brew "anomalyco/tap/opencode-v2", trusted: true

# === Mac App Store & shell ===
brew "mas"
brew "jandedobbeleer/oh-my-posh/oh-my-posh", trusted: true

# === Casks ===
cask "1password"
cask "1password-cli"
cask "anydesk"
cask "azure-cli" # moved from formula to cask in Homebrew
cask "brave-browser"
cask "chatgpt"
cask "claude"
cask "copilot-cli"
cask "dotnet-runtime"
cask "dropbox"
cask "figma"
cask "firefox"
cask "flux-app"
cask "font-fira-code-nerd-font"
cask "freedom"
cask "ghostty"
cask "google-drive"
cask "logi-options+"
cask "microsoft-auto-update"
cask "microsoft-outlook"
cask "microsoft-teams"
cask "ngrok"
cask "notion"
cask "obsidian"
cask "orbstack" # container runtime; Docker Desktop is deliberately absent
cask "raycast"
cask "readdle-spark"
cask "slack"
cask "spotify"
cask "t3-code"
cask "tableplus"
cask "thaw"
cask "vlc"
cask "wispr-flow"
cask "zed"

# === Go tools ===
go "honnef.co/go/tools/cmd/staticcheck"
