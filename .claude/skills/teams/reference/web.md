# Teams in the browser (`--web`)

Teams web uses the same React app as the desktop app, so every `data-tid` in [dom-contract.md](dom-contract.md) applies. Verified 02.12.2026 in Brave through the CLI: send, edit, react, delete and activity in `48:notes`, with edits crossing between web and desktop in both directions.

## How the driver connects

`teams.mjs --web` imports the globally installed `playwriter` package and calls `connectViaExtension` with tab group `💬 Teams`. It reuses only a Teams tab it opened itself, recognised by a `sessionStorage` mark, else opens `https://teams.microsoft.com/v2/?tenantId=<tenant-id>` and leaves the tab open for the next run. A Teams tab the user enabled in playwriter is never driven. `TEAMS_BROWSER` must match a connected browser; there is no fallback to another one. The connection is closed on every exit.

It connects without Patchright. With Patchright, `page.evaluate` never recovered after the deep-link launcher page redirected, and every wait timed out.

## Sign-in loop

Symptom: after "Pick an account", Teams loads for a second and returns to the picker, forever. The CLI reports `AUTH_LOOP`. Teams signs in by redirect, then fetches tokens silently in a hidden iframe. Read the iframe's result from `error_description` in the redirect `Location` into `/v2/authv2` (CDP `Network.requestWillBeSent`, `redirectResponse`).

| Error | Cause | Fix |
|---|---|---|
| `AADSTS50058` (no user signed in) | the browser blocks third-party cookies, so the iframe has no session | allow third-party cookies for `login.microsoftonline.com` and `teams.microsoft.com` (Brave: `brave://settings/cookies`, and Shields off for both) |
| `AADSTS16000` (multiple identities) | more than one Microsoft account is signed in, and Teams uses the `/common` authority | open Teams with `?tenantId=<tenant-id>`; the CLI does this |

Clearing site data for `teams.microsoft.com` fixes neither.

## Web-only traps

| Symptom | Cause | Handling |
|---|---|---|
| Deep link shows "Download the Mac app / Use the web app instead" | `/l/chat/…` links open the launcher page first | click `#openTeamsClientInBrowser` (`data-tid=joinOnWeb`); `waitForApp` does this |
| Teams lands on `teams.cloud.microsoft` | Microsoft moved the web host | match both hosts |
| UI is English while the desktop app is Norwegian | separate language settings | rely on `data-tid`, never on labels |
| `TEAMS_ERR EXCEPTION Assertion error` | playwright-core occasionally asserts in its CDP session handler (seen once in an `edit`, not reproduced in three reruns) | the write may or may not have landed: `read` before any retry |
