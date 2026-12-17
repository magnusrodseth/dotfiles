---
name: catch-up
description: Gives a 15-second, read-only summary of where the current thread stands - what it is, what is done, what is left and the next step. Use when Magnus says "catch up", "catch me up", "hvor var vi" or "oppdater meg" about the work in this thread. For "catch me up on X", where X is a topic, person or project in the vault, use read-up-on.
---

# Catch Up

Get Magnus back into flow on an old thread with minimal reading. Report only.

## Read-only

Change nothing: no edits, commits, rebases, pushes, comments, closed PRs or
issues, stopped processes or settled threads. `git fetch` is the one allowed
write. When one of these would help, name it as the next step and wait.

## 1. Check the live state

The thread's own history may be stale. Check what applies:

- **Work tree:** branch, uncommitted changes, unpushed commits, and how far the
  branch is behind the freshly fetched default branch.
- **PRs and issues from this thread:** open, merged or closed, CI state, and
  unanswered review comments.
- **Still needed:** whether the problem still exists on the default branch, and
  whether someone else has a merged fix or an open PR that is further along.
- **Still running:** background jobs, dev servers or agents this thread started.

Say which source did not answer instead of guessing its state.

## 2. Summarize

Plain words, in the language Magnus writes. No commit log and no diff
walkthrough.

- **What this is:** one sentence on the problem and why it matters.
- **Where it stands:** what is built, with PR or issue links and live CI and
  review state.
- **What is left:** one to three bullets with real blockers or remaining work.
- **Next step:** one concrete action or decision, recommendation first.

When the evidence is clear that the work is no longer needed, lead with that
and the proof, and make the next step a proposal to drop it.

Adapted from `catch-up` in [t3dotgg/tstack](https://github.com/t3dotgg/tstack) (MIT).
