---
name: t3-orchestrate
description: Runs a swarm of T3 Code threads from one orchestrator thread. Launches child threads with emoji-prefixed titles, briefs them to report up and message their siblings, keeps one status table, and caps shared machine resources with slots. Use when asked to orchestrate, fan out into T3 tasks or threads, run a swarm, or have parallel threads coordinate ("orkestrer", "spawn t3 tasks").
---

# Orchestrate a T3 swarm

This thread becomes the **orchestrator**. Each unit of work runs in its own
top-level **child thread** that Magnus can open and watch. The orchestrator
plans, launches, relays and reports. The children do the work. Children talk
to the orchestrator and to each other with `t3_thread_send`; Magnus talks to
the orchestrator.

Model, provider, project and worktree rules come from `t3-create-task` step 2.
Read it before the first launch.

## Titles

| Emoji | Kind | Deliverable |
|---|---|---|
| 🎯 | orchestrator | this thread |
| 🔧 | ship | a code change on its own branch, ending in a draft PR |
| 🔍 | scout | a written report, no code |
| ✅ | verify | end-to-end proof that a change works |
| 👀 | review | findings on a PR or a diff |

- Orchestrator: `🎯 <TAG>: <goal>`.
- Child: `<emoji> <TAG> <id>: <imperative task>`.
  Examples: `🔧 AUTH F3: Fiks dobbel innlogging`, `🔍 PQC 2: Kartlegg TLS i api`.
- `<TAG>` is a 2 to 6 letter code for this swarm, taken from the work: an
  epic, feature, module or theme (`AUTH`, `PQC`, `SEED`). Every thread in the
  swarm carries it. Keep it even when thread groups are on: titles show in
  links, search and messages, where the group does not.
- When this thread was started by another thread, its title may already use
  `<TAG> <id>` of a planned child. Rename it to the 🎯 form in step 1.
- `<id>` is the item's own key: an issue `#123`, a finding `F3`, or a
  running number.
- Write the task in the language Magnus used. Keep the title under 60
  characters.

Set the title at launch. Renaming later is a correction.

## 1. Plan the swarm

1. Call `orchestrator_capabilities` once. `parentThreadId` is this thread's
   id; keep it and the provider ids.
2. Rename this thread to its 🎯 title with `t3_thread_update`.
3. **Group the swarm** when the tool `t3_thread_group` exists (Settings →
   Labs → Thread groups). Children started with `t3_thread_launch` join the
   group of the thread that launched them, so set this thread's group first:
   1. Read this thread's `group` in `t3_thread_list`. A thread started by
      another thread inherits that thread's group. When it has one, run
      `t3_thread_group` with `action: "ungroup"` first.
   2. Run `t3_thread_group` with `action: "group"` and
      `group: {id: <new UUID>, name: "<TAG>: <goal>"}`. Keep the id.
   3. The tool takes no icon. Tell Magnus he can set 🎯 on the group from
      the sidebar.
4. Split the work into items. For each, fix: kind, title, scope (files,
   repo, area), workspace, and which items it depends on. Independent ship
   items each get a worktree from `origin/<default>` with
   `startFromOrigin: true`. A dependent item starts from its parent item's
   branch.
5. List the **scarce resources** the items share on this machine: a dev
   stack, a database, a container, a fixed port, a browser profile, a device.
   Give each a resource name and a slot count. Take the count from Magnus's
   request; with none given, use 1.
6. Run `gh pr list` and check for overlap with open PRs, as the global
   workflow requires.
7. Post the plan as the first status table (see step 3) and start.

**Gate.** The default for ship items: verify end to end locally, push, open
a **draft PR**, and stop. Children never merge, never mark a PR ready, and
never close a PR. A stricter gate from Magnus (for example "no PR before I
have verified locally") replaces it for the whole swarm.

**Complete when:** every item has a kind, title, workspace and dependency
list, and every shared resource has a name and slot count.

## 2. Launch and brief

Launch every child idle first, so each brief can list all its siblings:

- `t3_thread_launch` with `title`, `projectId`, `modelSelection`,
  `workspaceStrategy`, `notifyOnCompletion: true`, a `clientRequestId` per
  item, and `delegatedFrom` set to this thread (environment, id, title).
  Leave out `message`. T3 records no parent link for these threads
  (`parentThreadId` stays null, also with groups on), so the brief is the
  only way a child knows its orchestrator. `t3_thread_launch` has no `group`
  field; the child joins this thread's group by itself.
- Use `t3_thread_launch`, not `delegate_task`, for swarm children. A
  `delegate_task` child also joins the group, but it is a subagent that T3
  settles when its run ends, so it cannot hold a brief, report and take
  slot turns.
- With groups on, check after launch that every child's `group.id` in
  `t3_thread_list` matches this thread's. Move a stray child with
  `t3_thread_group`.
- After a lost reply or an error, retry with the same `clientRequestId`.
  First check `t3_thread_list` for the title, so a retry never duplicates a
  thread.

Then send each child its brief with `t3_thread_send`, `mode: "auto"`. Use
[BRIEF.md](BRIEF.md) word for word, filled in. The brief carries the roster,
the gate, the report protocol and the slot commands. A child without it
cannot find its siblings.

Items that wait on another item get their brief only when that item reports
`DONE`.

**Complete when:** every launched child holds a brief, and the status table
lists every thread with its `link`.

## 3. Supervise

Wait without polling. Children report on their own, and
`notifyOnCompletion` wakes this thread when a run ends. Between events, end
your turn. A `t3_thread_wait` loop, sleep, or repeated `t3_thread_read`
spends tokens and adds nothing.

On each report line:

| Report | Action |
|---|---|
| `STARTED`, `PROGRESS` | Update the table. Tell Magnus nothing. |
| `QUESTION` | Decide it yourself, unless it is one of Magnus's decisions (see below). |
| `BLOCKED` | Unblock it: send the missing context or your decision. Ask Magnus only for one of his decisions, or for something only he can provide. |
| `SLOT-WAIT` | Note it. When a release names this child as `next:`, send it "slot free, acquire again". |
| `DONE` | Check its evidence and PR link, brief the items that depended on it, then update the table. |
| `FAILED` | Read the thread's error, then send one recovery turn to the same thread. Launching a duplicate loses its history. |

A run that ends with no report line gets one steer: "Send your status line to
the orchestrator." Do the same when the completion notice arrives first.

**Magnus's decisions.** These go to Magnus, also when the plan seems to
answer them:

- merging, marking a PR ready, or releasing
- a change to an API contract that others depend on
- spending money
- access to production or its data
- a change to the swarm's scope or gate

You decide everything else. Record each such decision with its reason under
the status table, so Magnus can overrule it.

**Asking Magnus.** Collect open questions into one message. For each one,
name the thread (`link`), what it owns, the problem in plain words with its
background, the options, and your recommendation. Explain it so it makes
sense without reading the child thread.

**Status table.** Post it after each change of state, never after each
message. Keep it in one shape:

| Thread | Owns | State | PR | Needs from Magnus |
|---|---|---|---|---|

- State is one of `queued`, `running`, `slot-wait`, `blocked`, `done`,
  `failed`.
- Show slot holders and queues from `scripts/slots.sh status` under the
  table when any resource is in use.

**Complete when:** every child is `done` with evidence or a PR, or is
reported to Magnus as blocked or failed with its reason.

## 4. Close

1. Settle a child only when `t3_thread_read` shows it idle or completed
   *and* its `DONE` line has arrived. A running thread refuses the settle
   ("is still running"). A sibling's message can start a child again after
   its `DONE`; then wait for its next completion and settle once more.
   A settled child stays in the group.
2. Run `slots.sh status`. Release any slot a finished child still holds.
3. Post the final table: every thread, its outcome, every PR as a link, and
   what waits on Magnus (reviews, merges, decisions). Below it, list each
   friction that two or more children reported, with one proposed fix: a
   check, a script, or a skill or `AGENTS.md` edit. Magnus picks which to
   make. With groups on, say that he can pin, snooze or settle the whole
   swarm from the group header's ⋯ menu.
4. Clean up the worktrees the swarm made. List them with
   `git worktree list`. Remove one with `git worktree remove <path>` when all
   of these hold:
   - Its thread is settled and no other thread works in it.
   - `git status --porcelain` is empty there.
   - Its commits are on `origin/<default>`, or its PR is merged with this
     exact head.

   Git refuses a dirty worktree. Leave a refused one in place, without
   `--force`, and list it for Magnus with the reason. Worktrees in
   `~/.t3/worktrees` belong to T3: leave those to T3's own cleanup and report
   their size when it is large. Delete the swarm's own scratch folders too.
5. Settle this orchestrator only when Magnus says the swarm is done.

## Slots

`scripts/slots.sh` is a counting lock shared by every thread on this
machine. It works for any named resource, so a project's stack names live in
the brief, not in the script.

```bash
S=~/.agents/skills/t3-orchestrate/scripts/slots.sh
bash $S run <resource> <max> <holder> -- <cmd...>  # queue, run, release
bash $S wait <job>                                 # follow it again, same exit code
bash $S cancel <job>                               # stop it, free the slot
bash $S acquire <resource> <max> <holder> [note]   # 0 = held, 75 = queued
bash $S release <resource> <holder>                # prints "next: <holder>"
bash $S status [resource]
```

Use `run` for anything that is one command: a build, a test suite, a render.
The job is detached, so a tool timeout stops only the caller. The job keeps
its place and its output, and `run` prints the job id for `wait`. When the job
dies, its slot frees itself. Use `acquire` for a slot held across commands,
such as a dev stack or a reserved playtest.

The holder is the child's thread id. Queued holders keep their place in line.
State lives in `~/.local/state/t3-orchestrate/slots/`, so it survives
restarts. An `acquire` entry has no process to watch. The orchestrator
releases it with the thread's id when that thread is gone.

`scripts/ps-slot` is a front for the same queue with fixed pools (`stack`,
`heavy`). Test both with `python3 scripts/test_slots.py`.
