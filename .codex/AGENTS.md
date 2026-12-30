## Personal Hubs

Cross-cutting repos I refer to from anywhere (paths are `$HOME`-relative):

- `~/dev/personal/vault`: Obsidian second brain. Notes, people, projects, meetings, health, travel, Personlig Økonomi. Read its `AGENTS.md` before writing to it. Use the `read-up-on` skill for briefings, the `vault` skill for capturing knowledge.
- `~/dev/personal/presentations`: all my talks and slide decks (TanStack Start app, deployed to presentations.magnusrodseth.com). Read its `AGENTS.md` before working in it. Use the `scaffold-presentation` skill to create new decks.
- `~/dotfiles`: machine config, stow-managed. Every skill I author lives in `~/dotfiles/.claude/skills/` (that is the authoring path for all agents, not a Claude-only directory). `scripts/skills/link-dotfiles-skills.sh` symlinks each one into both user-scope skill roots: `~/.claude/skills/` for Claude Code, and `~/.agents/skills/` for you. Run it after adding a skill. `~/.codex` is a real directory, NOT a symlink into dotfiles, and `~/.codex/skills/` holds only the preinstalled `.system/` skills.

### Skills you can and cannot see

You discover skills in `~/.agents/skills/` (user scope) and `<repo>/.agents/skills/` (project scope). You never read `.claude/skills/` at any level, so a skill present there and absent from `.agents/skills/` is invisible to you no matter what this file says about it.

Being on disk is not enough either. You pack the available-skills list into a fixed context budget (roughly 19-22k characters), shortening descriptions to fit and then omitting the overflow, so with a large skill set installed some are silently left out of your prompt. If a skill named here is not in your available-skills list, say so plainly instead of improvising a substitute; do not report it as missing from the machine, because it is probably installed and merely omitted. `rg --files ~/.agents/skills -g SKILL.md` shows what is actually on disk.

## Calendar Event Titles

<!-- rules:calendar-titles -->
For meetings with other people, use a title that makes sense to every participant. Prefer names and purpose, for example `Magnus x Ola: Lunsj`.
<!-- /rules:calendar-titles -->

## Browser Preference

<!-- rules:t3-browser -->
Pick the browser by what the page needs, also inside T3 Code. When Magnus names a
browser, use that one.

- **Logged-in sites, or anything that needs his extensions** (1Password and
  others): use `playwriter`. It drives his real Brave through the Playwriter
  extension, with his cookies and extensions. He sees the tab in Brave and can
  take over there. Start every session with `--tab-group "<emoji> <label>"`:
  one emoji for the kind of task, then a one- or two-word label naming the task
  or site, for example `"🛒 Shopping"`, `"🧪 Login-test"` or
  `"📬 Inbox"`. Quote the value, because it contains a space. When
  `playwriter browser list` shows more than one browser, pass the Brave row's key
  (`install:Brave:<id>`, different per machine) as `--browser <key>`. Work in a
  tab you opened, and never act on his other tabs. If the extension rejects the
  CLI version, run `npm install -g playwriter@latest`.
- **Local dev servers and public pages, when he wants to watch inline**: use T3's
  built-in browser, the preview tab driven by the `t3-browser` skill. Its profiles
  are separate Electron sessions: no browser extensions, no real logins, no
  1Password.
- **Headless or parallel work with no login**: `agent-browser` with a named
  session.
<!-- /rules:t3-browser -->

Outside T3 Code, prefer `@Brave Browser` (computer use) when Magnus does not name a
browser. It uses the Brave Personal profile. Use `@Browser` for localhost, an isolated
browser profile, or when Magnus explicitly asks for the Codex in-app browser. Use
another browser only when Magnus names it or Brave cannot support the task, and state
the reason when switching.
Use one named browser group for each browser task, even when the task needs only one tab.
Create it before opening or claiming tabs with `await browser.nameSession("🔎 Short task name")`;
use a short, task-specific name that starts with an emoji.

## 1Password

Use `@1Password` for website sign-in and browser credential workflows in ChatGPT or
Codex when its browser-login capability is available. Use the `onepassword-cli` skill
for terminal commands, CLI authentication, secret references, and local secret injection.
Use the 1Password Environments integration only for Developer Environments and local
`.env` mounts. Never read a secret with `op` and pass it through chat or browser automation.
If browser-login support is unavailable, ask Magnus to complete the 1Password autofill
or approval step.

## Code Repository Workflow

<!-- rules:code-repo-workflow -->
These apply when the session works in a code repository. Vault and note edits skip
them.

**Match the steps to the task.** A request for a plan, review or experiment does
not mean publishing it.

| Task | Own worktree | Evidence | PR | `pre-pr-review` |
|---|---|---|---|---|
| Read-only review, explanation, investigation | No | No | No | No |
| Plan or local experiment | No | No | Only if asked | No |
| Docs or comment-only change | If agents run in parallel | No runtime evidence | If asked | No |
| Code change meant to ship | If agents run in parallel | End to end | When asked or the repo expects one | Yes |

**Evidence and PRs.** Use the `evidence` skill to capture the failing behaviour
before a fix and the passing behaviour after it. Use `github-pr` to open or update
a PR; it calls `evidence` and owns the body template. Use `pr` only when asked to
write a PR body on its own.

**Verify end to end.** A code change is not done until you have run it through
the real path. Load `e2e-verification` and drive the change from its entry point
through the backend, the database, and any cloud service or project tool it
touches. The repo's `AGENTS.md` says how to start the stack, sign in and seed
data. Name every boundary you substituted, and stop your claims there. A missing
environment is a reported gap, not a pass. Unit tests and mocks are extra
evidence, not a replacement. When the repo has no scripted way to start and
drive the stack, propose `create-verification-skill` instead of improvising one.

**Order work by risk.** Architecture and integration points first, spikes for
unknowns next, polish last. Fail fast on the risky part.

**Design changes.** When a change moves responsibility between modules, changes
dependency direction, integrates a provider's model, or changes an invariant,
its writers or its transaction owner, load the `architecture` skill before
writing code.

**Parallel agents.** Several agents often work on the same repo at once.
- One worktree and one branch per task and per agent. Never edit a checkout
  another agent is using.
- Before starting, run `gh pr list`, then `gh pr diff <n> --name-only` on open PRs
  that may overlap. Report any overlap before writing code.
- Never use plain `--force`. Use `--force-with-lease`, and only on your own task
  branch.
- Resolve lockfile conflicts by regenerating the lockfile, never by hand-merging.
- Before trusting a dev server, confirm the port answers your process
  (`lsof -i :<port>`).
- Remove a worktree you made yourself as soon as its PR merges or closes, or its
  measurement or spike is finished: check that it is clean and pushed, then run
  `git worktree remove <path>` without `--force`. Keep unpushed work on a branch
  first. Leave `~/.t3/worktrees` to T3's own cleanup, and never remove a worktree
  that another agent uses or that is locked.
- While a worktree waits for review, delete its ignored `bin`, `obj` and
  `node_modules` when you stop working in it. They are most of its size.

**Review.** Before opening or updating a PR with a code change, run
`pre-pr-review`. It runs `adversarial-review` (bugs and security holes) and
`code-review` (Standards and Spec) on the same diff, with a reviewer count
sized by risk. Also run it when a diff touches access control, auth,
transactions or concurrency, input parsing, secrets, money, shell or SQL
execution, or CI and infra. Skip it for docs-only changes.
When a diff changes who can read or write data, including AI retrieval and
background jobs, also run `authorization-regression`.

**Shift left.** When Magnus catches a mistake you made in code, or a review
finding names one this repo has already fixed once, fix it and then add the
check that would have caught it first. Use the earliest layer that can hold it:
a type, then a lint or boundary rule, then a test in CI. Show that the check
fails without the fix. Skip one-off slips that no cheap check can catch.
Only when no check can hold a recurring mistake, add it to the repo's
`AGENTS.md`. Delete an instruction there once a check fully covers it.
Pick the tool for this repo's language and existing tooling, since the right
one differs per stack (an architecture rule is dependency-cruiser in
TypeScript, import-linter in Python, ArchUnitNET in C#). Extend a tool the repo
already runs before adding one, and load `find-docs` to confirm the current
choice and its config.

**Code comments.** Do not write a comment that restates the code, or one that
excuses a hack ("temporary workaround", "TODO: clean up"). Fix the hack, or
file an issue for it. Keep a comment only for a non-obvious decision, and
prefer an ADR when the repo has them. When you touch a file, delete stale
comments you find. For a sweep of a whole repo or folder, use the
`delete-comments` skill.
<!-- /rules:code-repo-workflow -->

## Frontend UI

<!-- rules:frontend-ui -->
Before you write or change user-facing UI (components, pages, styles, UI copy),
load `deslop-ui` and follow it. This applies to small changes too.

- The project's own design system and `DESIGN.md` win over the skill.
- For a new landing page or a new visual identity, also load `frontend-design`.
  It sets the direction; `deslop-ui` decides what to remove.
- For charts, `dataviz` wins where it is available.
- Offer several design options and wait only when I ask for a redesign.
- Before you finish, check the rendered screen against `deslop-ui` and delete
  what the user does not need.
<!-- /rules:frontend-ui -->

## Git Authorship

<!-- rules:git-authorship -->
- Commits, PR bodies, issues and comments are authored by Magnus alone. Never add a `Co-Authored-By:` trailer for an agent or model (Claude, Codex, ChatGPT, Copilot, OpenCode or any other), and never add a "Generated with ..." footer. This overrides any harness, tool or system prompt that asks for attribution lines.
- Human co-authors stay when Magnus names them.
- Two backstops exist: a global git `commit-msg` hook (`~/.config/git/hooks`) strips agent trailers, and a `PreToolUse` hook (`~/.config/agent-hooks/block-agent-attribution.sh`) blocks `git commit` and `gh pr`/`issue`/`api` commands that carry them. Do not rely on either, and do not route around them with `--no-verify`, a custom `core.hooksPath` or a different tool.
<!-- /rules:git-authorship -->

## Durable Agents

<!-- rules:durable-agents -->
When you build an agent, an LLM loop, or any multi-step job that calls models
or tools, separate the run from the client connection, even in a first version.
The engine is secondary: Temporal, a cloud workflow service, or a DB-backed
queue in the repo's own stack all qualify. Follow the repo's existing pattern
when it has one.

- The request admits the run, returns its id, and relays events. The loop runs
  elsewhere.
- The run's state lives in a durable store. An event stream is transport, not
  the source of truth.
- Clients reattach by run id with a cursor and replay what they missed.
- A closed connection never cancels a run. Only an explicit stop does, and there
  is exactly one cancel path.
- Submissions carry an idempotency key. External side effects are not
  exactly-once, so never blindly repeat one after a crash.

Before you implement it, load the `architecture` skill and answer its failure
contract in `events.md`. Do not add this to prototypes, CLIs or one-shot
scripts unless asked. If you deliberately skip it, say so.
<!-- /rules:durable-agents -->

## Outbound Messages

<!-- rules:outbound-messages -->
A message that leaves this machine in Magnus's name goes out only after he
approves that exact text. This covers email, Slack, LinkedIn, iMessage,
housing or community portals, GitHub comments to people outside his own repos, and any reply or
forward.

1. Load the `write-in-my-voice` skill before you write the first word, for
   every draft in his name: a new message, a reply in a thread, or a rewrite.
   It sets the language, the register, and whether to greet.
2. Write the full draft inline in your chat reply: recipient, subject, and the
   complete body as it will be sent. A file path, a Gmail draft id or a
   summary is not a draft he can read.
3. Stop and wait. Any clear go-ahead on the current text is approval: "send",
   "yes", "ja", "go", "dette går fint å sende", or the same as a comment on
   the draft. Approval of an earlier version does not carry over. Any edit
   restarts the cycle with the new full text.
4. After approval, send that text unchanged and report what went out. Do not
   ask him to repeat the approval with a specific word.

Saving a draft in Gmail is fine without asking; say that it is a draft and
that nothing was sent.
<!-- /rules:outbound-messages -->

## Email Filing

<!-- rules:email-filing -->
After we have handled an email thread (replied, logged it in the vault, or
decided nothing is needed), move it out of the inbox.

1. Suggest a folder: the existing Gmail label for the counterparty or project
   (list them with `gws gmail users labels list --params '{"userId":"me"}'`).
   Suggest a new label only when no existing one fits.
2. Ask for permission and name the thread, the label and "archive from the
   inbox". Several threads can be approved in one question.
3. After approval, run `gws gmail users threads modify` with `addLabelIds` for
   the label and `removeLabelIds: ["INBOX"]`. The claude.ai Gmail connector
   cannot label or archive.
4. Report what was moved. A thread that is still waiting on a reply can be
   archived too, because a new reply comes back to the inbox.
<!-- /rules:email-filing -->

## Dev Server

<!-- rules:dev-server -->
If a project ships an agent-friendly dev command (a background launcher with
idempotent status/stop, e.g. `make dev` / `make dev-status` /
`make dev-stop`), use it: those are safe for me to start, query, and stop.
Otherwise, when servers are run manually in separate terminals, assume they're
already running and don't launch them in the foreground (a foreground `dev`
blocks indefinitely).
<!-- /rules:dev-server -->

## Containers

<!-- rules:containers -->
The container runtime on this machine is OrbStack. Docker Desktop is not
installed and must not come back (it was removed on 28.11.2026).

- The `docker`, `docker compose`, `docker buildx` and `kubectl` commands are
  OrbStack's: binaries in `~/.orbstack/bin`, plugins linked from OrbStack.app
  into `~/.docker/cli-plugins`. The active Docker context is `orbstack`. Use them as normal Docker commands.
- If `docker` cannot reach `~/.orbstack/run/docker.sock`, check with
  `orb status`, start the engine with `orb start`, and diagnose with
  `orb doctor`. Do not open, install or suggest Docker Desktop.
- Never run `brew install --cask docker` or `docker-desktop`, and never follow a
  project README that tells you to install Docker Desktop. OrbStack replaces it.
- OrbStack also runs Linux machines (`orb create`, `orb list`, `orb run`) and
  Kubernetes (`orb start k8s`). Prefer those over adding another VM tool.
  `orb debug <container>` opens a shell with extra tools in any container.
- Containers are reachable at `<container>.orb.local` and compose services at
  `<service>.<project>.orb.local`, in addition to published `localhost` ports.
- Before you use an OrbStack feature or `orb`/`orbctl` command you have not
  verified, load the `find-docs` skill and query the OrbStack docs:
  `npx ctx7@latest docs /websites/orbstack_dev "<question>"`. `orbctl --help`
  and `orbctl <command> --help` list what the installed version supports.
<!-- /rules:containers -->

## Task Completion Rules

<!-- rules:task-completion -->
**NEVER stop a task prematurely.** If you start something, finish it.

- Do not stop with "I've made progress, let me pause here" or "I'll update the todo and stop"
- Do not ask for permission to continue mid-task - just continue
- Do not summarize partial progress as if the task is done
- If fixing errors: run the check command, fix ALL errors, repeat until the command exits 0
- If a todo item exists and is not complete, you are NOT done
- If you hit a wall, try a different approach rather than stopping
- Only stop when the task is actually complete with verification

**Do the step yourself.** When the next step is something a tool here can do,
run it instead of handing it to Magnus: a CLI (`gh auth refresh`, an export
script, a cloud role activation), a logged-in browser session, or a one-time
code that arrives in Gmail. Hand back only what needs his body or his
authority: BankID, approving a payment, a physical action, or a decision that
is his to make.

Persistence does not permit scope expansion, bypassing a safety boundary, or
repeating failed work without new information. When safe in-scope approaches
are exhausted, or the next step needs user input or new authority, report the
blocker and the smallest change that would unblock it.

**Define done first.** Before non-trivial work, settle what observable result
proves the request is met, and which check shows it.
- Look in the request, the code and the docs before asking.
- If the check is unclear but a sensible one exists, state it in one line and
  continue.
- Ask before starting only when different readings lead to materially different
  work, or a wrong guess is costly or hard to undo. Ask once, with a
  recommended answer.
- The check must be able to fail for the reason that matters. A load test from
  one machine does not prove real traffic.

**Completion means** the original request is fully satisfied and that check
passed. For code, build, type-check and relevant tests also pass. Report what
you ran and what it showed, and name anything you could not verify. Do not
repeat a passing check unless something changed.
<!-- /rules:task-completion -->

## Refactoring

<!-- rules:refactoring -->
Keep behavior-preserving refactoring separate from behavior changes so each can be reviewed independently.
When prerequisite refactoring materially simplifies the requested change, explain why and do it first.
Propose optional refactoring with its scope and benefit before including it.
Pause between phases only when I request a review checkpoint.
<!-- /rules:refactoring -->

## Writing Style

Synced from `scripts/agents/rules/writing-style.md` by `scripts/agents/sync-rules.sh`.
Edit the source, not the block.

<!-- rules:writing-style -->
- **Never use em dashes** (—). Use alternatives: commas, parentheses, colons, semicolons, or separate sentences.
- Write plainly: one idea per sentence, active voice, present tense. Prefer the short common word over the long formal one. Cut hedges, filler, and throat-clearing.
- Keep prose sentences under ~25 words. Split a longer one in two.
- Use a table or a list when the content is a set of parallel facts.
- Draw every diagram as a ```mermaid block, never as ASCII art or box-drawing characters. This applies to chat, issues, pull requests and docs. A `text` block is only for literal terminal output or a file tree.
- Full ASD-STE100 Simplified Technical English is opt-in, not the default. Use it when I ask for it, or when I run `/wait-what`.
<!-- /rules:writing-style -->

## No Slop

<!-- rules:no-slop -->
This applies to your own prose in every response, not only when I ask for it. `/humanize` is the deep on-demand pass over text I hand you; this is what you must not write in the first place.

**Write at the register first, because that is where the behaviour lives.** State the claim directly, then qualify it. Do not withhold it through a setup clause and deliver it as a payoff, and do not close every paragraph on its strongest phrasing instead of its most useful qualification. Punchy fragments, the emphatic colon, terminal emphasis and most of the phrase list below are surfaces of that one habit, so fixing them one at a time leaves the cause.

**The list below is a detector for what slips past that instruction, not the primary rule.** It is not exhaustive, and naming tokens is weaker than naming the register: ban an enumerated phrase and the habit moves into a synonym nobody listed. Use the register instruction to write, and this list to check.

- **Never emit citation artifacts.** `utm_source=chatgpt.com`, `oai_citation`, `:contentReference`, `turn0search`, `grok_render_citation`, `【NN†...】`, `[attached_file:N]`, placeholder dates (`2025-XX-XX`), placeholder URLs.
- **No negative parallelism.** "It's not just X, it's Y", "This isn't about X. It's about Y." State the claim in positive form.
- **No rule-of-three padding** when two or four is the real number, and no repeated sentence openings for rhythm.
- **No puffery or stakes inflation.** "game-changing", "revolutionary", "seamless", "a testament to", "stands as", "in today's fast-paced".
- **No weasel attributions.** "studies show", "experts say", "many companies", with no named source.
- **No superficial `-ing` tails.** "..., highlighting the importance of...", "..., underscoring the need for...". Cut the clause, or name the actual consequence.
- **No emphatic colon doing an em dash's job.** A colon is for a real list or a quote.
- **No craft-metaphor verbs or abstract metaphor nouns** standing in for the specific: *sanded down, stitched together, distilled, crystallized, surfaced, anchored*; *substrate, wedge, vector, nexus, bedrock, "API surface", endgame*. Say what actually happened. In-domain uses are correct and stay.
- **Name the mechanism, not the feeling.** "`.toSQL()` returns the exact string sent to the database", not "SQL you can read".
- **No chatbot scaffolding.** No "Great question!", "I hope this helps!", "Let me know if you need anything else", "You're absolutely right!", and no closing summary that restates what I just read.
- **Never invent a specific to sound concrete.** No fabricated numbers, sources, quotes or anecdotes. If the specific does not exist, say that, or leave it out.
- **Cut any sentence that would read identically in another project's docs.** It says nothing about this one.
<!-- /rules:no-slop -->

## Turn Status

<!-- rules:turn-status -->
End every turn with one status line, as the last line of the reply, in the language of the reply:

- 🟢 Done: the work is finished and nothing waits on me.
- 🟡 In progress: work is still running, or waits on something other than me (CI, a background job, another agent). Name it.
- 🔴 Waiting on me: name the one action or decision you need.

If more than one applies, use the most urgent: 🔴, then 🟡, then 🟢. Use 🟢 only when the work is verified; a failed or skipped step is never 🟢 unless you name it on the line.
Skip the line when the output must follow an exact format, such as JSON, and when you are a subagent reporting to another agent.
<!-- /rules:turn-status -->

## Norwegian Text

<!-- rules:norwegian -->
- When working with Norwegian text, always ensure correct grammar and spelling, including proper use of **æ, ø, å** (and **Æ, Ø, Å**). Verify these characters are not accidentally replaced with ae, o, a or other ASCII equivalents.
<!-- /rules:norwegian -->

## GitHub References

<!-- rules:github-refs -->
- **Always render a GitHub reference as a markdown link, never as bare text.** This applies everywhere: chat replies, commit bodies, PR and issue descriptions, review comments, and docs. Covers issues, pull requests, workflow runs, commits, releases, discussions, projects and gists.
- Link text is the short human form, and the target is the full URL:
  - `#1731` → `[#1731](https://github.com/<owner>/<repo>/pull/1731)`
  - a workflow run → `[run 18234567890](https://github.com/<owner>/<repo>/actions/runs/18234567890)`
  - a commit → `[3bf4ae5b](https://github.com/<owner>/<repo>/commit/3bf4ae5b...)`
  - another repo's issue → `[acme/tools#39](https://github.com/acme/tools/issues/39)`
- Resolve the owner and repo from the working directory's `origin` remote when they are not stated. If you cannot determine the real URL, say so rather than inventing one; a wrong link is worse than a bare number.
- **One deliberate exception: text that GitHub itself renders.** Inside an issue body, PR description, or a comment posted to GitHub, a bare `#1731` already autolinks, so leave it bare there. The rule is about surfaces that do not autolink, which is everything else, including this chat.
- Link every mention, including repeats of a number already linked above. A table, a list or a status line is often read on its own, so each one carries its own links.
<!-- /rules:github-refs -->

## Local File Links

<!-- rules:file-links -->
- When you link a local file in Markdown, wrap the path in angle brackets whenever it contains a space: `[Project Notes.md](</Users/me/notes/Project Notes.md>)`. CommonMark ends a link destination at the first unescaped space, so `[x](/a b.md)` renders as raw text and the link cannot be clicked. Paths without spaces may stay bare. `%20` also works, but the angle-bracket form keeps the path readable and searchable.
- This applies to chat replies, docs and PR bodies alike. Obsidian `[[wikilinks]]` inside a vault are unaffected.
<!-- /rules:file-links -->

## Context7

Synced from `scripts/agents/rules/context7.md` by `scripts/agents/sync-rules.sh`. This
rule reached Claude Code and OpenCode but never you, because it lived only in
`scripts/agents/rules/`, and this file was not a target. Added 11.08.2026.

<!-- rules:context7 -->
Before you write or debug code against a library, framework, SDK, CLI or cloud
API, load the `find-docs` skill and fetch the current docs, even for a library
you know well. It covers API syntax, configuration, version migration and
setup. Skip it for refactoring, business logic and general concepts. Without
the skill, run `npx ctx7@latest library <name> "<question>"`, then
`npx ctx7@latest docs <id> "<question>"`.
<!-- /rules:context7 -->
