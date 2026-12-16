---
name: make-repo-public
description: Takes a private GitHub repository public safely. It scans the full history for leaked secrets, checks for other exposure, asks about a license, writes a developer README with a banner made in code, sets the description and topics in the owner's style, then flips visibility and turns on secret scanning. Use when asked to make a repo public, open-source a project, or "gjør repoet offentlig".
---

# Make a repo public

Going public is **one-way**: forks, clones and caches keep whatever was exposed, even if you
flip back. Every step before the flip is a **gate**. Walk them in order, and flip only when every
gate is green.

## 1. Pin the scope

What becomes public is everything on GitHub, not only `HEAD`:

- every branch and tag on the remote: `git ls-remote origin` (local-only refs stay private)
- issues, pull requests, releases, the wiki and Actions logs

Note which of these exist. Step 3 checks them.

## 2. Scan for secrets

```bash
python3 <this skill>/scripts/scan-secrets.py <repo> [--op op://vault/item/field ...]
```

It runs gitleaks over every remote branch and tag. It also searches every blob in that history
for the exact values in the repo's git-ignored env files, plus any 1Password references you pass
with `--op` (pass the app's login password and API keys when they live in 1Password). Then it
scans the working tree. It prints key names and paths, never values.

**Done when it exits 0.** Exit 1 means stop:

1. Rotate every leaked secret first. Rewriting history does not undo a leak: clones, CI logs
   and GitHub's caches may already hold it.
2. Report the key names and paths to the user.
3. Rewrite history (`git filter-repo`, then `git push --force-with-lease`) only after the user
   says yes to that rewrite, then run the scan again.

## 3. Check for exposure

Work through [references/exposure.md](references/exposure.md). It covers what a secret scanner
misses: deployment URLs, personal data, author emails, CI that forks can reach, and third-party
assets. **Done when every item has a verdict** (clean, fixed, or accepted by the user).

## 4. Ask about the license

A public repo with no `LICENSE` file means all rights reserved. Ask the user with options:
MIT, Apache-2.0, or no license. Show what the owner's other public repos use as a hint:

```bash
gh repo list <owner> --visibility public --limit 30 --json name,licenseInfo \
  --jq '.[] | "\(.name): \(.licenseInfo.spdxId // "none")"'
```

For MIT or Apache-2.0, add `LICENSE` from `gh api licenses/<mit|apache-2.0> --jq .body` with the
year and the owner's name filled in.

## 5. Write the README and the banner

Follow [references/readme.md](references/readme.md) for the description, topics and README in
the owner's style, and [references/banner.md](references/banner.md) for the banner. Show 2–3
banner variants inline and **wait for the user's pick** before you write the README.

## 6. Flip and harden

Commit and push the README, banner and license. Then:

```bash
gh repo edit <owner>/<repo> --description "<text>" --homepage "<url>" --add-topic <a,b,c>
gh repo edit <owner>/<repo> --visibility public --accept-visibility-change-consequences
gh api -X PATCH repos/<owner>/<repo> \
  -f 'security_and_analysis[secret_scanning][status]=enabled' \
  -f 'security_and_analysis[secret_scanning_push_protection][status]=enabled'
```

Flip only when the user asked for public in this conversation. A request to "prepare" the repo
stops after step 5.

## 7. Verify as an outsider

- `curl -s -o /dev/null -w '%{http_code}' https://github.com/<owner>/<repo>` returns 200.
- Each README image's `raw.githubusercontent.com` URL returns 200.
- `gh api repos/<owner>/<repo> --jq .security_and_analysis` shows both features `enabled`.
- When a push deploys the app (Vercel, Netlify), its latest deployment is ready.

## Report

A table with one row per gate (scope, secrets, exposure, license, README, flip, verification)
and its result. Then list what the user must do by hand. GitHub has no API for the social
preview image: Settings → Social preview takes `docs/banner.png`. Also name any plaintext
secret files left on disk that are no longer needed, and offer to delete them.
