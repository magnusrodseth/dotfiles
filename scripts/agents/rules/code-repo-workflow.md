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
