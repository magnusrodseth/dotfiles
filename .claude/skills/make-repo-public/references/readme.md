# README, description and topics

## Learn the owner's style first

```bash
gh repo list <owner> --visibility public --limit 15 \
  --json name,description,repositoryTopics,homepageUrl,updatedAt \
  --jq 'sort_by(.updatedAt) | reverse | .[] | "\(.name) | \(.description) | \(.homepageUrl) | \([.repositoryTopics[]?.name] | join(","))"'
gh api repos/<owner>/<similar-repo>/readme --jq .content | base64 -d
```

Copy what the recent repos share: an emoji prefix or none, description length, whether a
homepage is set, how many topics and which kind (stack plus domain), README tone and sections,
the author line. Pick the most similar repo (same stack or same kind of project) as the model.

## Description and topics

- **Description**: one sentence on what it is, then what it is built with, in the owner's form.
- **Homepage**: the live URL when there is one, even when it sits behind a login.
- **Topics**: 8–12, lowercase with hyphens. Cover the domain, the framework, the data layer,
  the UI kit, the language and the host.

## README sections

Write for a developer who wants to run it, in the repo's working language (English unless the
owner's READMEs say otherwise). Use the sections the repo has material for:

1. Title, banner (`docs/banner.png` with a relative path and real alt text), one paragraph on
   what it does, and the live link
2. Features: what a user can do, not how it is built
3. Tech stack: a table of layer and choice
4. How it works: a `mermaid` diagram of the moving parts, plus the security model when the app
   has auth
5. Getting started: prerequisites, then commands in order, then a table of environment
   variables with where each one lives
6. Scripts: from `package.json`, `Makefile` or `justfile`, one line each
7. Project structure: a `text` tree of the top folders with one line each
8. Deploying
9. Disclaimer, when the project uses someone else's brand or data
10. License, when step 4 added one
11. Author, in the owner's form

## Verify every claim

Each version, script, env var, limit and security property in the README must match the code.
Check them with `grep` against `package.json`, config and source before you commit. Remove a
claim you cannot point to a line for.
