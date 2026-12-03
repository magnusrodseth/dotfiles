---
name: pureservice-todo
description: Reads, adds, edits, completes, nests and deletes tasks in Magnus's "Pureservice" list in Google Tasks through gws, and enriches terse tasks with context from T3 threads, the Pureservice repos and GitHub. Use when Magnus mentions his Pureservice todo, Google Todo or Google Tasks list for Pureservice, asks to put something on it, or asks to clean up or enrich it.
---

# Pureservice todo

The list is the Google Tasks list titled `Pureservice`. Use `scripts/pstodo.sh` for every read and write; it finds the list by title, so no id is hard-coded. Run `pstodo.sh help` for the commands.

```bash
P=~/.agents/skills/pureservice-todo/scripts/pstodo.sh
$P list                                 # id, parent, status, due, title
$P add "Tittel" "Notat" [parent-id]     # parent-id makes it a subtask
$P edit <id> '{"title":"...","notes":"..."}'
$P done <id>
$P move <id> <parent-id>                # nest an existing task
```

## Rules

- Write the title as the outcome, in Norwegian, short enough to read in the phone widget. Put the context in `notes`.
- Google Tasks does not autolink `#123`. Write GitHub references as full URLs in notes.
- `due` keeps only the date. The API drops the time.
- Adding a task Magnus asked for, or ticking one off, needs no extra confirmation. Rewriting or deleting tasks he wrote does: run `$P backup` first and give him the backup path.
- Read `$P show` before editing, so notes you did not write are kept.

## Enrich a task

Use this branch when Magnus asks to enrich, rewrite or add context to tasks. Skip a task whose notes already carry a link and a next step, and say which one you skipped.

1. `$P backup`, then `$P show`.
2. For each task, gather context until every heading below is either filled from a source or marked unknown:
   - T3 threads: `t3_thread_search` with two or three keywords from the title, then `t3_thread_read` the latest assistant messages of the hits.
   - Research notes and plans in the Pureservice repos (find them with the `ps-repos` or `where-is` skill).
   - The platform code when the task names a feature: confirm what exists today.
   - GitHub issues and PRs the threads link to (`gh issue view`, `gh pr view`).
3. Write notes with these headings, leaving out any that have nothing to say:
   `Hvorfor` (problem, with numbers from the source) · `I dag` or `Status` · `Neste steg` · `Åpent` · `Henger sammen med` (other tasks in the list) · `T3-tråd` (thread title).
4. Never invent a fact to fill a heading. Mark an assumption as `Antagelse:`.
5. Apply with `$P edit`, then `$P list` to confirm. Report the new titles and what each note now adds.
