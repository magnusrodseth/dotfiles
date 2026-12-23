---
name: github-star
description: Stars GitHub repos and files each one in the best-fitting GitHub star list, creating a list in the house naming style only when none fits. Use when asked to star a repo, file or sort a starred repo, or add or create a GitHub star list ("star dette", "legg til i GitHub-listen").
---

# github-star

`gh` has no command for star lists, so use the script for every read and write:

```bash
S=~/dotfiles/.claude/skills/github-star/scripts/github-star.py
$S show <owner/repo | url>                  # repo facts, star state, current lists, all lists
$S show <repo> --list "<list>"              # also print every repo in that list
$S add <repo> --list "<list>" [--list ...]  # star and file; keeps current lists
$S create "<emoji> <Name>" --description "<text>"
```

`--list` takes the name with or without the emoji, or the slug.

## Steps

1. **Show.** Read the repo facts and all lists. Done when you can say in one line what the repo is for.
2. **Match.** File by what the repo is *for*, before the language it is written in. For each plausible list, run `show --list` and check that its members are the repo's peers. A list fits when someone looking for this repo would open it.
   - A list the user names wins. Create it if it does not exist.
   - One list is the default. Add a second only when the repo is equally a peer there, such as a Rust library in `Rust`.
   - `Utilities` is for real misc tools. A repo with a clear domain of its own gets a new list instead.
3. **Create, only when no list fits.** Name the domain, broad enough for future repos ("3D Modeling", not "Rust CAD engines"). Match the existing lists:
   - Name: one emoji no other list uses, a space, then English Title Case, 1-3 words.
   - Description: 2-4 comma-separated examples, no full stop.
4. **Add**, then report the repo and list as links, whether the list is new, and the reason for the choice in one line. Done when `add` prints `starred: yes` and the intended lists.

The script reads the current lists before it writes, because GitHub's `updateUserListsForItem` mutation replaces a repo's whole set of lists. A direct call with one list id removes the repo from the others.

If the API reports a missing scope, run `gh auth refresh -h github.com -s user`.
