# Exposure checklist

What a secret scanner misses. Give each item a verdict: **clean**, **fixed** (say how), or
**accepted** by the user. Search the full remote history, not only the checkout:
`git grep -n -E '<pattern>' $(git rev-list --remotes=origin --tags) -- .` covers every commit
(slow on big repos; drop to `origin/<default-branch>` plus tags when it is).

| Item | How to check | Typical fix |
|---|---|---|
| Deployment and backend URLs | grep for `convex.cloud`, `supabase.co`, `firebaseio`, `*.vercel.app`, `amazonaws.com`, internal hostnames and IPs | Move them to env vars. A URL is not a secret when every endpoint behind it checks auth; say so in the verdict |
| Personal data | grep for emails, phone numbers and names; look at seed data, fixtures, screenshots and test snapshots | Replace with invented data |
| Commit author emails | `git log --remotes=origin --format='%ae' \| sort -u` | Tell the user which addresses become public. Rewriting authors is a history rewrite: ask first |
| Instruction files | read `AGENTS.md`, `CLAUDE.md` and `.cursor/` for vault paths, 1Password item names, internal URLs and customer names | Generalise or remove |
| CI that forks can reach | `.github/workflows/*`: `pull_request_target`, secrets used on `pull_request`, self-hosted runners, `permissions: write-all` | Use `pull_request` with read-only permissions; keep secrets out of fork-triggered jobs |
| Issues and pull requests | `gh issue list --state all --json number,title,body` and `gh pr list --state all --json number,title,body`; grep the bodies and comments for tokens and URLs | Edit or delete the text, and rotate anything that leaked |
| Releases and their assets | `gh release list`; check attached files the same way as source | Delete the asset or the release |
| Wiki | `git clone https://github.com/<owner>/<repo>.wiki.git` when the wiki is on | Same as source |
| Third-party assets | logos, fonts, icons, extracted screenshots or styles from other sites | Check the license; add an "unofficial, not affiliated" note for trademarks |
| Large or generated files | `git rev-list --objects --all \| git cat-file --batch-check='%(objectsize) %(rest)' \| sort -n \| tail` | Fine to keep; mention anything over a few MB |
| Dev conveniences | dev passwords, seeded admin accounts, debug routes, `0.0.0.0` dev binds | Make sure none of them work against production |
