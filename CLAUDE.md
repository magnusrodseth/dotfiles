# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a macOS dotfiles repository using GNU `stow` for symlink management. The repo must be cloned to `$HOME/dotfiles` for symlinks to resolve correctly.

## Installation & Setup

```bash
# Full installation (requires sudo for macOS defaults)
./install.sh

# Manual stow (creates symlinks to ~/)
stow .
```

`install.sh` is **honest** (every step reports its real exit status),
**resilient** (a failing step is recorded but does not abort the run; the
script exits non-zero at the end listing what failed), and **idempotent**
(safe to re-run; it converges toward a fully set-up machine). It bootstraps the
required PATH entries in Bash and calls every sub-script with `bash`.

Steps, in order:
1. Ensure Homebrew, ensure stow
2. Init git submodules (`.tmux/plugins/*`; without this a fresh clone gets a
   broken tmux and a failing tpm step)
3. Sync shared agent rules into the three agent instruction files
   (`scripts/agents/sync-rules.sh sync`); runs before stow so the spliced
   content is what gets symlinked
4. Stow symlinks (`stow --restow .`)
5. Homebrew packages from `Brewfile` (fonts via `font-fira-code-nerd-font`)
6. Cargo packages from `scripts/cargo/cargo_packages.txt`
7. pnpm packages from `scripts/pnpm/pnpm_packages.txt`
8. npm global packages from `scripts/npm/npm_packages.txt` (this is where `gws`,
   `ctx7`, `agent-browser` and `playwriter` come from; skills depend on them)
9. Standalone CLIs from `scripts/standalone/install.sh`: Claude Code's native
   installer (the `claude` cask is the desktop app, not the CLI), `ntn`, uv
   tools (`basedpyright`), the .NET SDK into `~/.dotnet`, and the Azure
   Artifacts credential provider
10. Agent skills from `scripts/skills/skill-lock.json`
11. Link dotfiles-authored skills into `~/.agents/skills/`, then mirror that
    whole root into `~/.claude/skills/`
12. Apply the tracked Codex settings and remove duplicate or secret MCP values
    from `~/.codex/config.toml`
13. Add Claude Code's user-scoped MCP servers (`scripts/claude/mcp-servers.sh`;
    the Exa key comes from 1Password, so `op` must be signed in)
14. Enable repo git hooks (`core.hooksPath scripts/githooks`; pre-commit
    validates skills, rejects skills that duplicate a lock entry, checks script
    refs, and gitleaks-scans the staged diff; pre-push gitleaks-scans the
    pushed commits) and set `agent.sensitiveReview` for the agent review gate
15. Enable the git filter that keeps private values out of T3 Code's settings
16. macOS App Store apps
17. tmux plugin manager (tpm) setup
18. macOS system defaults
19. Default apps for developer file types (`scripts/macos/file-associations.sh`)
20. bat cache build

install.sh must never source `~/.zshenv`. It did until 28.07.2026, and since
that file is zsh (`typeset -U path`, `path=( ... )`), bash 3.2 died on it under
`set -u` before step 1 ran. PATH is bootstrapped natively in `bootstrap_env()`;
keep it in sync with `.zshenv` by hand.

After installing, run `bash scripts/doctor.sh` to verify the machine matches
the dotfiles' desired state. `doctor.sh` only reads state; it prints a ✓/✗
checklist (symlinks, Brewfile, cargo/pnpm/npm packages, skills, fonts, key
CLI tools, file-type defaults) and exits non-zero if anything is missing. This is
the convergence target: run install → run doctor → fix what's red → repeat until
green.

## Key Commands

```bash
# Verify machine state against the dotfiles (read-only checklist)
bash scripts/doctor.sh

# Package management
# Scripts are committed mode 644, so invoke them with `bash`, not `./`.
brew bundle                                   # Homebrew packages and fonts
bash scripts/cargo/packages.sh install        # Install Cargo packages
bash scripts/pnpm/packages.sh install         # Install pnpm packages
bash scripts/npm/packages.sh install          # Install npm global packages
bash scripts/standalone/install.sh --update   # .NET SDK to its channel's newest patch, prune older
bash scripts/skills/packages.sh install       # Restore agent skills from lock file
bash scripts/skills/validate-skills.sh --links  # SKILL.md frontmatter + symlinks

bash scripts/agents/sync-rules.sh sync             # splice shared rules into agent files
bash scripts/agents/sync-rules.sh check            # drift check, exit 1 if behind

# Security watch (read-only report; T3 runs it at 09:00 on weekdays)
bash scripts/security-watch/run.sh            # add --weekly, --no-news, --dry-run
python3 scripts/security-watch/test_security_watch.py

# Finished git worktrees next to repos in ~/dev (launchd runs it with --apply at 07:00)
python3 scripts/worktrees/cleanup_worktrees.py          # dry run
python3 scripts/worktrees/test_cleanup_worktrees.py

# Export current packages to lists
bash scripts/cargo/packages.sh export
bash scripts/pnpm/packages.sh export
bash scripts/npm/packages.sh export
bash scripts/skills/packages.sh export        # Snapshot skill-lock.json to dotfiles

# Drift check: what is installed but declared nowhere?
brew bundle cleanup --file=Brewfile           # dry run without --force

# macOS defaults
bash scripts/macos/defaults.sh

# Default apps for developer file types (Get Info > Change All, scripted)
bash scripts/macos/file-associations.sh status      # drift, exit 1 if any
bash scripts/macos/file-associations.sh apply       # converge (~95s, silent)
bash scripts/macos/file-associations.sh check ts    # explain one extension
```

## Architecture

### Stow Configuration

`.stow-local-ignore` excludes from symlinking:
- `fonts/`, `macos/`, `scripts/`, `browser/`, `google-cloud-sdk/`
- `Brewfile`, `install.sh`
- The repo-root `CLAUDE.md` and `AGENTS.md`. Both patterns are anchored
  (`^/CLAUDE\.md$`), and must stay that way: a pattern with no `/` is compiled
  into a *segment* regexp and tested against every path component, so a bare
  `CLAUDE.md` also silently un-stowed `.claude/CLAUDE.md`, the globally-loaded
  instruction file.
- Agent trees that are machine-local or derived: `.agents`, `.agent`, `.cursor`,
  `.kiro`, `.windsurf`, `.claude/skills`, `.config/op`
- Nothing under `Library/` is excluded. All of it is stowed, including
  `Library/LaunchAgents/*.plist`, so `stow` installs launch agents on a new
  machine. The `!`-prefixed lines in the file are inert: stow has no negation
  syntax, so they exclude nothing and grant nothing.

### Shell (Zsh)

- Plugin manager: `zinit`
- Prompt: `oh-my-posh` (config at `.config/ohmyposh/config.toml`)
- History: `atuin` for cross-machine sync
- Key tools remapped: `vim`→`nvim`, `ls`→`eza`, `cd`→`zoxide`, `ps`→`procs`,
  `top`→`btm`, `cp`→`xcp`. There is no `cat`→`bat` alias; `bat` is configured
  (`.config/bat/`) but is invoked by name.
- `^R` is atuin. zsh-vi-mode rebuilds the keymap after `.zshrc` finishes, so
  every binding is re-applied through `zvm_after_init_commands`. Add new
  bindkeys there as well as inline, or they will be silently discarded.

Local secrets go in `zsh/ignored/` (auto-sourced, gitignored).

### Editor Configurations

- **Neovim**: LazyVim config in `.config/nvim/`
- **T3 Code**: `settings.json`, `client-settings.json` and `keybindings.json` are
  stowed into `~/.t3/userdata/`. Everything else there is runtime state, tokens
  and keys, so `.gitignore` default-denies `.t3/`. `install.sh` creates
  `~/.t3/userdata` before stowing; without it stow folds `~/.t3` into the repo.
  The app follows symlinks when it saves, so the links survive edits in the UI.
  A git clean filter (`scripts/t3/clean-settings.sh`) removes per-project
  commands, MCP server names, microphones and title examples from the two
  settings files before git stores them, because this repo is public. The live
  files keep them, so `git diff` shows less than they hold. A checkout that
  rewrites a file drops them locally too.
  Projects and scheduled tasks live only in T3's database. They move between
  machines as the 1Password documents `T3 projects manifest` and `T3 scheduled
  tasks`, never through git; the `t3-add-project` skill exports and restores both.
- **Default editor**: Zed (`$EDITOR="zed -w"` in `.zshenv`)
- Note: `.zshenv` holds env vars + PATH; `.zshrc` holds interactive shell config only.
  `.zprofile` runs after macOS's `path_helper` and `brew shellenv`, which both
  push system and Homebrew dirs ahead of `.zshenv`'s order. It re-prepends
  `~/.local/bin` and `~/.dotnet` so local CLIs and the pinned .NET SDK win in login
  shells. Installers (OrbStack) append to it through the
  symlink; review those lines in `git diff`.

### Claude Code Integration

Settings in `.claude/settings.json`:
- `permissions` is `{"defaultMode": "bypassPermissions"}`. There has never been
  an allow-list here. Note the `.zshrc` comment: this mode is ignored when read
  as project settings, which is why the shell aliases pass the CLI flag instead.
- Hooks: the `PreToolUse` hook,
  `.config/agent-hooks/block-agent-attribution.sh`, blocks `git commit` and
  `gh pr`/`issue`/`api` calls that carry an agent `Co-Authored-By` trailer or
  "Generated with" footer. `.codex/hooks.json` runs the same script.
- A second `PreToolUse` hook, `.config/agent-hooks/require-sensitive-review.sh`,
  denies an agent's first `git commit` or `git push` in any repo with
  `git config agent.sensitiveReview true` (this one: it is public). The deny
  message tells the agent to review its diff for credentials, personal data and
  employer- or customer-internal facts, with a fresh-context reviewer above
  about 30 lines, then re-run with `# sensitive-review: done` as a shell
  comment after the command, never inside the message (the global `commit-msg`
  hook strips it from messages as a backstop). gitleaks only
  catches credentials; the rest has no pattern, so the hook asks for review.
- A third `PreToolUse` hook, `.config/agent-hooks/check-mermaid-blocks.sh`,
  denies `gh pr|issue create|edit|comment` when a ```` ```mermaid ```` block in
  the body (`--body`, `-b`, a heredoc, or a `--body-file`/`-F` file) fails
  `mermaid.parse`, and prints the block index, the error and the line. A `;`
  in a sequence-diagram Note broke a PR diagram on GitHub on 09.12.2026.
  Without a mermaid fence it exits before node starts. The deps are pinned in
  `.config/agent-hooks/mermaid/package-lock.json`; the first run `npm ci`s them
  into `~/.cache/agent-hooks/mermaid-<hash of lockfile and checker>`, so a
  changed lockfile gets a fresh install. With no node or no network on that
  first run it allows the call with a warning. `gh api` bodies are not checked.
  Tests: `bash scripts/agent-hooks/test-check-mermaid-blocks.sh`.
- `attribution` is `{"commit": "", "pr": ""}`. It does not stop the model from
  writing trailers itself: on 17.11.2026 a subagent added one anyway. Hence the
  hook above and the global git hooks below.
- `rtk` (a command-rewriting hook that compresses Bash output) is uninstalled
  and must not come back as a hook. It was removed on 21.11.2026. Measured
  against Claude Code's own ~30k-character output cap, it saved about 2M tokens
  over four months. Agents ran `rtk proxy` 840 times in five weeks to get
  around it. It also dropped test-file arguments, cut `ps` output (agents
  concluded live processes were dead) and added a newline to `curl | shasum`.
- `~/.claude/settings.json` is a stow link to `.claude/settings.json`.

### Global git hooks

`.gitconfig` sets `core.hooksPath = ~/.config/git/hooks`. `commit-msg` strips
agent `Co-Authored-By` trailers and "Generated with" footers; every other hook
name links to `chain`, which runs the repo's own `.git/hooks/<name>`, so
pre-commit and git-lfs keep working. A repo that sets `core.hooksPath` locally
(husky, lefthook, `scripts/githooks`) overrides this. Symlink `commit-msg` into
that repo's hook dir and list it in `.git/info/exclude`, as done in
`eksamensportalen-fagansvarlig`. `pre-commit install` refuses to run while a
global `hooksPath` is set; fix a stale `INSTALL_PYTHON` path in the generated
hook by hand instead.
- `enabledPlugins`: seven official LSP plugins plus `cloudflare@cloudflare`.
- `.claude/settings.local.json` also exists and is gitignored globally.
- User-scoped MCP servers live in `~/.claude.json`, which is machine state.
  `scripts/claude/mcp-servers.sh` declares them (exa, linkedin, vercel,
  askable-labs) and is idempotent; `--force` re-adds after a key rotates.
  vercel and askable-labs still need one OAuth sign-in per machine via `/mcp`.
- Per-project auto-memory (`~/.claude/projects/<key>/memory/`) is keyed by the
  absolute path, home directory included, so a plain copy between machines with
  different usernames is never loaded. `scripts/claude/memories.sh export`
  zips it with the home prefix replaced by `HOME`, leaving employer projects
  out by default; `import` maps it back and never overwrites. The zip travels
  as the 1Password document `Claude Code memories`, never through git.

Shell aliases (all pass `--dangerously-skip-permissions` explicitly):
- `clc` → `claude --continue`
- `clr` → `claude --resume`

`/ship` is the built-in Claude Ship command (commit, push, PR, review, steward).
The custom `/ship` command and the `ship` shell function were removed 24.11.2026
so they no longer shadow it.

### Codex and ChatGPT Desktop Integration

The Homebrew cask `chatgpt` installs the desktop app. The active npm prefix
installs `@openai/codex`, so clean login shells use the current standalone CLI
instead of depending on the app-bundled binary.

`~/.codex/config.toml` remains a real, mode-600 file because Desktop writes
machine state, plugin state, project trust, appearance, and hook trust into it.
The stable settings live in `.codex/personal.config.toml` and are merged into
the base file by `scripts/codex/apply-profile.sh`. Codex 0.153.2 rejects the old
top-level `profile = "..."` selector, and Desktop cannot pass `--profile`, so an
explicit merge is the only setup shared by both surfaces.

The tracked shell policy inherits only the core environment and excludes key,
token, password, and secret variables. The direct 1Password MCP uses desktop
app integration for browser credential workflows, so login values stay in
1Password.

Cloudflare and PostHog use Codex OAuth stored as machine state. Atlassian stays
disabled: its account worked only on the Gjensidige work machine, retired
30.11.2026.

Codex hooks are in `.codex/hooks.json`. PreToolUse runs the same three
`.config/agent-hooks` scripts as Claude Code. The Stop hook auto-commits and
pushes only when the current Git root is the local vault. New or changed hooks
must still be reviewed by the user through `/hooks`; do not write trust hashes
from an agent.

### OpenCode Configuration

Located at `.config/opencode/`:
- MCP servers: Playwright (local), Context7 (remote)
- Custom agents defined in `oh-my-opencode.json` (oracle, librarian, explore, etc.)

### Agent skill roots

One rule, enforced by `scripts/skills/link-dotfiles-skills.sh`:

```
~/.agents/skills/<name>   canonical: real dir (installed, see skill-lock.json)
                          or symlink into ~/dotfiles/.claude/skills (authored)
                          or dir with SKILL.md linked to an installed app
~/.claude/skills/<name>   ALWAYS a symlink -> ../../.agents/skills/<name>
```

Three agents read these and only one reads `.claude`: Claude Code reads
`~/.claude/skills`; Codex, the ChatGPT app, and **Zed** read `~/.agents/skills`.
Zed is the strict one, it scans only `.agents/skills`, exactly one level deep,
and rejects a skill outright if `name` is not `[a-z0-9-]{1,64}` or `description`
is empty. Every skill's `name + description` also shares a fixed 50KB catalog
budget, and on overflow Zed drops everything after the offender in path order
rather than just the large ones. `check-skill-integrity.sh` warns from 85% only when `CHECK_ZED_CATALOG=1` is set. It is off by default because Zed only reads single files here.

Authored skills still live in this repo under `.claude/skills/` (the
stow-managed authoring home); the link script is what makes `~/.agents`
canonical at runtime. Never vendor a skill that `skill-lock.json` already
installs: the installed copy wins in every agent and the committed one becomes
dead code. `scripts/skills/check-staged-skills.sh` rejects that at commit time.

App-owned skills are declared in `scripts/skills/app-skills.json`. The link script
connects an app's bundled skill files to the shared root and its OpenCode
mirrors. It replaces matching copies and refuses to overwrite local edits. Missing
apps are optional unless a live skill still depends on one. The file is empty
since Supacode was dropped on 12.11.2026.

Use both `-a claude-code zed` when refreshing upstream skills with `npx skills add`.
The current CLI selects copy mode for a single agent root. Selecting both keeps
the installed content in `~/.agents` with a Claude symlink. After changing skills,
export the lock, run the link script, and run both integrity and validation checks.

Before 02.08.2026 the two roots were linked independently and `npx skills` real
dirs silently shadowed the dotfiles copies. 42 skills had diverged, 4 of them
with real content differences that made Claude Code and Zed load different text
for the same skill name.

### Shared agent rules

Instructions that must apply in every agent live once, in
`scripts/agents/rules/<name>.md` (body only, no heading), and are spliced into
each agent's own instruction file by `scripts/agents/sync-rules.sh`:

```
scripts/agents/rules/          .claude/  .codex/  opencode/
  dev-server.md                   x         x
  task-completion.md              x         x
  refactoring.md                  x         x         x
  writing-style.md                x         x         x
  no-slop.md                      x         x         x
  norwegian.md                    x         x
  github-refs.md                  x         x         x
  file-links.md                   x         x         x
  calendar-titles.md              x         x         x
  context7.md                     x         x         x
  t3-browser.md                   x         x
  code-repo-workflow.md           x         x
  frontend-ui.md                  x         x
  git-authorship.md               x         x         x
  durable-agents.md               x         x
  outbound-messages.md            x         x
  email-filing.md                 x         x
  containers.md                   x         x         x
  turn-status.md                  x         x         x
```

Each target takes its own list, in `MANIFEST`. OpenCode is deliberately thin: it
carries the output rules, `calendar-titles`, `context7`, `git-authorship`, `containers`, `turn-status`, and the shared
refactoring workflow.
`no-slop.md` and `github-refs.md` govern every sentence it writes. `refactoring.md`
keeps refactoring review consistent across agents. Widen its list on purpose,
not for symmetry.

The target file owns the `##` heading and the position. The script owns only the
bytes between `<!-- rules:<name> -->` and `<!-- /rules:<name> -->`, and rewrites
them verbatim from the source. `sync` converges, `check` exits non-zero on drift
and is wired into `doctor.sh`. A rule file that no target lists is also an error:
it reaches no agent at all.

Three things are deliberate here:

- **Sources live under `scripts/`** because `.stow-local-ignore` already excludes
  that whole directory. Only the spliced copies reach `$HOME`, so there is no
  second path by which an agent could pick up a rule.
- **Not a symlink and not an import.** Codex expands neither. `.codex/AGENTS.md`
  ended with a bare `@RTK.md` for months and Codex received three literal
  characters, so those rules applied nowhere (verified 25.07.2026 with `codex
  debug prompt-input`). The same class of silent failure is what `check` exists
  to catch.
- **Claude Code is spliced like everything else**, even though it auto-loads
  `~/.claude/rules/*.md` with no `@import` and could have read the sources
  directly. That free ride was the original design and lasted one afternoon: on
  11.08.2026 the em-dash rule moved out of `.claude/CLAUDE.md` into a new file
  under `.claude/rules/`, and because stow had not yet linked it, Claude Code
  had the rule in neither place. One delivery mechanism, three targets, nothing
  undocumented in the path.

What is deliberately **not** shared: `## Personal Hubs`. It differs between
Claude Code and Codex on purpose. The Codex copy is written in second person to
Codex and carries the "Skills you can and cannot see" section about its 19-22k
character skill-catalog budget. Flattening it into one shared body would lose
that. The test for sharing a section is not its size, it
is whether the text is addressed to one agent.

### Default apps for file types

`scripts/macos/file-associations.txt` lists the developer extensions that
should open in Zed; `file-associations.sh apply` points them all there.

macOS stores what "Get Info → Change All" does in
`~/Library/Preferences/com.apple.launchservices.secure.plist`, and that file is
deliberately **not** tracked. It is a binary plist (useless in a diff), it is
TCC-protected (a terminal without Full Disk Access cannot even read it), it is
owned by the `lsd` daemon, which caches it in memory and overwrites hand-edits,
and it mixes these bindings with browser/mail/URL-scheme defaults. Intent is
declared in the `.txt` instead and applied through the LaunchServices API.

Four things about this are non-obvious, and all four were learned the hard way:

- **Bindings are per-UTI, not per-extension.** Several developer extensions are
  squatted on by an unrelated type: `.key` is a Keynote presentation, `.pub` an
  MS Publisher document, `.exs` a Logic sampler instrument, `.fs` a GLSL
  fragment shader. Binding those steals the real type. They are listed as
  exclusions at the bottom of the `.txt`, and the engine independently refuses
  any extension resolving to a movie/audio/image/presentation UTI. `.ts` and
  `.mts` are the two deliberate exceptions (they are MPEG-2 transport stream and
  AVCHD video to macOS), allowlisted in `mediaAllowed`.
- **It must run through `/usr/bin/swift`.** The identical
  `LSSetDefaultRoleHandlerForContentType` call from an ad-hoc-signed binary
  raises a modal "keep using X?" panel per extension. `duti` is ad-hoc-signed,
  so a full run there is ~84 dialogs; through Apple-signed `/usr/bin/swift` the
  same calls apply silently. `duti` was tried and rejected for this, and because
  it cannot set dynamic UTIs at all (error -50 on roughly half the list) and
  reports success for a bundle ID matching no installed app.
- **The API is asynchronous.** It returns `noErr` when `lsd` *accepts* the
  change, not when it applies it; the daemon then drains at ~1.7 UTIs/sec, so a
  full run takes ~95s. Reading back sooner reports the old handlers and looks
  like total failure. `apply` polls to convergence instead of sleeping.
- **Extensions no app declares still work.** ~88 of these (`.nix`, `.svelte`,
  `.tf`, `.zig`) resolve to dynamic `dyn.*` UTIs that no installed app claims.
  They bind fine and silently, since there is no incumbent to displace.

Drift is expected: installing or updating VS Code, Xcode or a JetBrains IDE
hands bindings back. `doctor.sh` warns rather than fails, and `apply` is
idempotent, so re-running is the fix.

`.html`/`.htm` are excluded by preference, not collision, so double-clicking
still previews in the browser.

### Raycast

Config at `.config/raycast/`. Import the `*.rayconfig` via Raycast Settings →
Advanced → Import/Export.

**Extensions do not come from this repo.** The entire `.config/raycast/extensions/`
tree is gitignored (not just the source maps), because the compiled JS is
gitignored anyway and a fresh checkout would only ever restore icon-only
`assets/` folders that Raycast then reports as "Could not find command's
executable JS file". They are restored per-machine by Raycast Cloud Sync after
signing in. `doctor.sh` checks for extensions missing their compiled JS as the
safety net. `.config/raycast/config.json` is untracked too: it holds an account
access token that was once committed to this public repo.

### AI Agent Configurations

- `.config/opencode/` - OpenCode (see above)
- `.claude/` - Claude Code (settings, commands, skills)
- `.codex/`, `.agents/`, `.agent/`, `.cursor/`, `.kiro/`, `.windsurf/` - mostly
  derived output. `.codex` allowlists the instructions, hooks, stable settings,
  and 1Password reference template. The live config, auth, sessions, and plugin
  caches remain ignored.

### Worktree cleanup

Two cleaners, one per location, because worktrees filled the disk to 97% on
22.12.2026:

- **`~/.t3/worktrees`**: T3 Code itself, through `storageCleanup` in its
  `settings.json` (settled for 1 day, PR merged, or inactive for 7 days). It
  never touches worktrees outside its own folder.
- **`~/dev/*/<repo>.worktrees`**: `scripts/worktrees/cleanup_worktrees.py`,
  run by `Library/LaunchAgents/com.magnusrodseth.worktree-cleanup.plist` daily
  at 07:00, or at wake. The checks are in the script's docstring; one that
  cannot run keeps the worktree. It also clears idle `bin`, `obj` and
  `node_modules` in the worktrees it keeps. It reads T3's private SQLite schema for open
  threads, so a T3 update can make every removal fail closed: look for
  `FAILED` in `~/Library/Logs/worktree-cleanup.log`. It also sends a
  notification below 80 GiB free.

`du` overstates what a worktree frees, because APFS clones share blocks.
Measure with `df`.

On a new machine the agent loads at the next login after `stow`. To load it now:
`launchctl bootstrap gui/$UID ~/Library/LaunchAgents/com.magnusrodseth.worktree-cleanup.plist`

### Security watch

`scripts/security-watch/` reports known-vulnerable and malicious packages on
this machine and in the repos under `~/dev`. It is **read-only**: it never
upgrades, edits a repo or pushes, and writes only its own state under
`~/.local/state/security-watch/` (`latest/report.md` and `report.json` per
run, `seen.json` for dedupe, the offline OSV databases, the KEV cache).

A T3 scheduled task ("Security watch", in T3's *No project*) runs
`bash ~/dotfiles/scripts/security-watch/run.sh` at 09:00 on weekdays in a new
thread. A `clean` run settles its thread; `alarm`, `findings`, `error` and the
Friday `digest` leave it open. If the laptop is asleep at 09:00, that day is
skipped. The task lives outside the dotfiles project on purpose: a scheduled
run in a git project gets its own worktree and branch, one per day.

- **What is scanned:** every lockfile in repos whose `origin` owner is in
  `own_owners`, plus repos of other owners only when the allowlist names them
  (with an optional exclusive `until` date). `deny_owners` is checked first,
  against every host label and path segment of every remote url and pushurl,
  and wins over both: an employer's repos are never read, even if cloned
  under `~/dev`. `BUILTIN_DENY_SHA256` holds the same owners as hashes, so the
  rule holds without the 1Password config and without naming them here.
  osv-scanner gets explicit `-L` lockfiles from `git ls-files`, never a
  directory or `--recursive`, because `ls-files` does not enter a nested
  repo. Skipped repos are counted by reason, never named, in every state file. On the machine: global npm
  (`npm ls -g --all`), the global pnpm lockfile, cargo
  installs, uv tools, Claude Code, and the `npx`/`uvx` MCP servers configured
  for Claude Code, Codex and OpenCode (`@latest` is resolved against the
  registry). Pending macOS updates are listed. Fridays add a digest of
  moderate/low counts, `brew outdated`, and
  skills whose upstream folder hash changed.
- **The allowlist lives in 1Password** (`op://Private/security-watch
  allowlist/notesPlain`, personal account), not here, because this repo is
  public and it names client repos. Each successful read is cached locally; a
  locked 1Password falls back to the cache and the report says how old it is.
  With neither, repos owned by others are skipped and the run is marked as
  failed.
- **osv-scanner runs with `--offline`.** Without it, osv-scanner resolves
  manifests such as `pom.xml` through deps.dev, which sends internal package
  coordinates to a third party. Offline,
  Maven projects without a lockfile are not scanned. The databases are public
  zips downloaded straight from OSV's bucket, refreshed after 20 hours.
- **What counts as a finding:** a `MAL-` advisory or a CVE in CISA KEV is an
  alarm (macOS notification); critical/high with a fixed version is a finding;
  everything else waits for the Friday digest. Only keys not reported before
  count, and the triage tier is part of the key, so a known moderate that
  lands in KEV is reported again. A key unseen for 30 days is forgotten.
- **Release age (`release-age` stage, added 18.12.2026):** every package
  manager skips versions younger than 3 days, so a hijacked release is usually
  yanked before it lands here. The settings are stowed: `.config/uv/uv.toml`,
  `.config/pip/pip.conf`, `.config/pnpm/config.yaml` (pnpm 12 reads settings
  there, not from `rc`) and `.bunfig.toml`. `.config/.bunfig.toml` is a symlink
  to it, because a shell sets `XDG_CONFIG_HOME` and bun then reads only that
  path, while apps started from the Dock read `~/.bunfig.toml`. npm is set by
  `install.sh` with `npm config set`, because `~/.npmrc` holds the auth token.
  The stage asks npm, pnpm and pip for their effective value and reads the uv
  and bun files. A missing or shorter setting is a finding, reported in the
  same section as crypto and deduped the same way. To take a same-day fix, override
  one command: `--min-release-age=0` (npm), `UV_EXCLUDE_NEWER=false` (uv).
- **Post-quantum readiness (`crypto` stage, added 03.12.2026):** after the
  US ONCD/NSA/CISA statement of 02.12.2026 urging a fast move to NIST PQC.
  It checks only crypto this machine controls: SSH private keys in `~/.ssh`
  (weak, or unused, including a default-named key like `id_rsa` that ssh
  offers to every server without being configured), a missing git
  `allowedSignersFile`, whether SSH prefers `mlkem768x25519`/`sntrup761x25519`,
  whether node and python3 link OpenSSL 3.5+ (needed for `X25519MLKEM768`),
  `Cargo.lock`s with rustls but no `aws-lc-rs` (the `ring` provider has no
  hybrid ML-KEM), and private keys committed to scanned repos. The key
  pattern needs key material after the PEM header, so a doc line like
  `e.g. "-----BEGIN ...` is not a hit. Provider-run crypto (hosted TLS,
  OAuth/JWT signing) is out of reach and not checked. New items count as
  findings; known ones, and the in-use Ed25519 key as info, are in the
  Friday digest.
- **Does upgrading help?** The `upstream` stage checks each reported
  npm-global and pnpm-global finding. It resolves the top-level package at
  `@latest` with `npm install --package-lock-only --ignore-scripts` in a temp
  dir, so only metadata is fetched and no package code runs. Every copy of the
  vulnerable package in that tree is tested against the advisory's OSV ranges.
  Each finding gets a `fix_status`:
  - `upgrade`: the latest release is clean, and the existing command helps.
  - `blocked_upstream`: the latest release still pulls an affected version.
    For pnpm-global the fix becomes `pnpm.overrides` lines, one per affected
    major line. npm-global has no overrides, so its fix says to uninstall or
    wait. Without a fixed version, pnpm-global says the same.
  - `unknown`: a top-level package was not checked. Resolution failed, or the
    package is linked or local, or its owner is denied. Linked, local and
    denied names never go to the registry. The stage is degraded and
    blocking, so the run reports `error` if there is nothing else to report.
  - `unchecked`: repos and the other machine kinds.

  `major_bump` marks a fix that leaves the installed semver line. pnpm-global
  findings are checked against every registry package in
  `~/Library/pnpm/global/5/package.json`, because the lockfile does not say
  which one pulls a package in. Packages with bundled dependencies fail
  resolution when npm's config blocks tarball downloads, and end as
  `unknown`.
- **The news step** is a headless `claude -p` call on the subscription (the
  script strips `ANTHROPIC_API_KEY`), Sonnet, with only WebSearch and WebFetch,
  no MCP servers and no settings, returning JSON validated against
  `news_schema.json`. It is never shown the inventory; matching on exact name
  and version happens locally, and matches are labelled unverified. Its text
  fields are web content, so they are sanitised to one plain line.
- Every stage is guarded: a crash or timeout fails that stage, the report is
  still written, and the run is `error` rather than `clean` whenever part of
  the scan did not happen (a failed stage, a missing tool, a database or KEV
  copy older than 72 hours, a lockfile osv-scanner could not parse).
- A full run takes about 2 to 3 minutes; the OSV scan is about 80 seconds of
  that.
- **On a new machine:** `install.sh` installs `osv-scanner`, `gh` and the
  `1password-cli` cask from the `Brewfile`; `run.sh` also needs `python3` 3.11
  or newer, `git` and `claude`. Without `gh` the Friday skills check degrades.
  Sign `op` in to the personal account so the allowlist can be read. Clone the
  repos to scan under `~/dev` (the projects manifest lists them). Then restore
  the scheduled task from `T3 scheduled tasks` with the `t3-add-project` skill.
  State under `~/.local/state/security-watch/` is not carried over: the OSV
  databases and KEV download again. Without `seen.json` the first run counts
  every current alarm and finding as new, and the report says so.

### Other top-level directories

- `browser/` - Browser extension configs (Dark Reader, Vimium, wallpapers)
- `macos/Wallpapers/` - Desktop wallpapers (assets, not stowed)
- `scripts/macos/` - macOS setup scripts (defaults, App Store install, file
  associations)

## File Organization

```
.zshrc, .zshenv           # Shell configuration
.tmux.conf                # Tmux with Catppuccin theme
.gitconfig                # Git: SSH commit signing, delta pager, gh credential helper
Brewfile                  # Homebrew taps, formulae and casks
.claude/                  # Claude Code settings & commands
.config/
  nvim/                   # LazyVim
  lazygit/                # Git TUI
  ghostty/                # Terminal
  ohmyposh/               # Shell prompt
  opencode/               # OpenCode AI config
scripts/
  cargo/                  # Rust package management
  pnpm/                   # pnpm global package management
  npm/                    # npm global package management (gws, ctx7, agent-browser)
  skills/                 # Agent skill lock file, linking, validation
  githooks/               # pre-commit: skills, script refs, gitleaks
  macos/                  # System defaults & App Store
zsh/
  functions/              # Custom shell functions
  ignored/                # Local secrets (gitignored)
```

## Notes

- Zoxide can be disabled with `DISABLE_ZOXIDE=1`
- oh-my-posh is disabled in Apple Terminal
- bat cache must be rebuilt after theme changes: `bat cache --build`
- VS Code was removed on 04.12.2026 (Zed is the editor). Its cask, the
  Brewfile `vscode` extension block, the stowed `Code/User` settings and the
  doctor check went with it
- `.zshrc` short-circuits for Claude Code shells (`CLAUDECODE=1`) to skip interactive plugin loading
- Four JDKs are installed, not one: `openjdk@11` (required by `pdftk-java`), `openjdk@17` (a leftover nothing depends on), `openjdk@21` (pulled in by `kotlin-language-server`), and a plain `openjdk` 26 as a dependency. All three versioned ones are declared in `Brewfile` so the state shows up in a diff. This line previously claimed @21 was pinned as the only JDK, which had not been true for some time
- The container runtime is OrbStack. Docker Desktop was uninstalled on
  28.11.2026, and the shared `containers` rule tells every agent not to bring it
  back. Its uninstaller also deleted OrbStack's links in `/usr/local/bin` and
  `~/.docker/cli-plugins`; `docker` now comes from `~/.orbstack/bin` (put on
  PATH by OrbStack's own hook in `.zprofile`), and `doctor.sh`
  checks that compose and buildx still resolve
- Slow completion-generators (uv, ngrok) are deferred until after first prompt via a precmd hook
- `uv` must stay brew-managed. A cargo-installed `uv` was purged on 28.07.2026;
  `.zshenv` puts `~/.cargo/bin` ahead of `/opt/homebrew/bin`, so a cargo copy
  silently shadows brew's. `scripts/cargo/packages.sh export` now refuses to
  write non-crates.io installs for this reason
- The commit path is guarded: `scripts/githooks/pre-commit` runs gitleaks over
  the staged diff. This repo is public; see `.gitleaks.toml` for the
  allowlist, and keep it narrow
- When adding a new tool whose config lives in a stowed dir, gitignore its runtime state (caches, `*-cache.json`, `*.mdb`/lock DBs, `*.bak*`) **before** the first commit so it never enters the tree; `doctor.sh`'s "Repo hygiene" check fails loud if any slips through
