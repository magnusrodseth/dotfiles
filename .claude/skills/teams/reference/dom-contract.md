# Teams DOM contract

Mapped 02.12.2026 against new Teams for macOS (bundle `com.microsoft.teams2`, WebView2 151, UI language Norwegian) and Teams web in Brave (English UI). The connection table below is for the desktop driver; the web driver is in [web.md](web.md). Labels differ by UI language; `data-tid` values do not.

## Connection

| Fact | Value |
|---|---|
| Enable the port | launch with env `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333` (`open -g -b com.microsoft.teams2 --env …`) |
| Port override | `TEAMS_CDP_PORT` |
| Page targets | three `https://teams.microsoft.com/v2/` pages; only the main window has `[role=treeitem]` in its left rail |
| Open a chat | `open -g "msteams:/l/chat/<id>/conversations"` |
| Open a channel | `open -g "msteams:/l/channel/<id>/x"` (no tenant id needed) |
| Which conversation is open | the rail `treeitem` whose `data-tabster` JSON `observed.names` contains `LeftRailSelectedItem` (fragile: a Tabster internal). The open pane exposes no conversation id, so this is the only check |
| Port owner | the listener is `/Applications/Microsoft Teams.app/Contents/Helpers/Microsoft Teams WebView.app/…`; the CLI refuses any other owner |

`agent-desktop launch --cdp` starts the port too but reports `cdp_listener_unattributed`, because the listener belongs to the WebView helper process rather than `MSTeams`. The port works anyway.

Graph via `az`, the app's own API calls and macOS accessibility writes were ruled out first; see SKILL.md "Why this path".

## Entities and ids

| Entity | Id format | Where the DOM holds it |
|---|---|---|
| Chat (1:1) | `19:<guid>_<guid>@unq.gbl.spaces` | rail item `data-tabster` → `observed.names[0]` |
| Chat (group, meeting) | `19:<hex>@thread.v2`, `19:meeting_<b64>@thread.v2` | same |
| Own notes chat | `48:notes` | same |
| Channel | `19:<hex>@thread.skype` (modern channels may use `@thread.tacv2`) | rail item `data-testid` = `sc-channel-list-item-<id>` or `favorite-channel-list-item-<id>` |
| Message, post, reply | `data-mid` = server send time in epoch ms | message element |

## Stable anchors

| What | Selector |
|---|---|
| Rail chats / channels | `[role=treeitem][data-item-type=chat]`, `[data-item-type=channel]` |
| Unread chat | rail item `aria-labelledby` contains `chat_list_unread_text` (fragile: an id, not a `data-tid`) |
| Chat message | `[data-tid=chat-pane-message][data-mid]`, inside `[data-tid=chat-pane-item]` |
| Author, body | `#author-<mid>` (only on the first of consecutive messages), `#content-<mid>` |
| Edited marker | item text contains `Redigert` / `Edited` (fragile: a label per UI language) |
| Deleted | `[data-tid=message-tombstone]` in the item; undo is `[data-tid=message-undo-delete-btn]` |
| Reactions | `[data-tid=diverse-reaction-pill-button]`; emoji in `img[itemid]`; yours have `aria-pressed=true` |
| Message scroller | `[data-tid=message-pane-list-viewport]`; `scrollTop = 0` loads older messages |
| Compose box | `[data-tid=message-pane-footer] [data-tid=ckeditor]` (contenteditable, CKEditor) |
| Send | `[data-tid$=MessageCommands-send]` |
| Hover toolbar | a popover `[id="<mid>-popover-surface"]` in a portal, outside the message; scope buttons to it: `message-actions-edit`, `message-actions-more`, `message-actions-heart`, `-laugh`, `-surprised`, `-yes-tone<N>` |
| More menu | `message-actions-delete`, `-quoted-reply`, `-forward`, `-copy-link`, `-pin`, `-unread` |
| Inline edit | `[data-tid=chat-pane-item]:has([data-mid="<mid>"]) [data-tid=ckeditor]`, save with the item's `…MessageCommands-send` |
| Channel post | `[data-tid=channel-pane-message][data-mid]`, subject `#subject-line-<mid>`, scroller `[data-tid=channel-pane-viewport]` |
| Reply thread | open with `[data-tid=response-summary-button]`; replies are `[data-tid=channel-replies-pane-message]`; close with `[data-tid=close-l2-view-button]` |
| New post (unverified) | `[data-tid=compose-start-post]` opens it; subject `input[data-tid=post-compose-subject-editor]`; body `ckeditor`; publish `[data-tid=post]`; close `[data-tid=discard-new-draft-message]` |
| Activity | app bar button `[data-tid="14d6962d-6eeb-4f48-8890-de55454bb136"]` (Teams' Activity app id); items `[data-tid=activity-feed-list-item]` |

App bar `data-tid`s are Teams app ids: Chat `3b64df9d-7e97-4d9c-ac5c-2e0a5d8e6f40`, Calendar `ef56c0de-36fc-4ef8-b417-3d82ba9d073c`.

## Traps

| Symptom | Cause | Handling |
|---|---|---|
| `type` / `set-value` via `agent-desktop` return `ACTION_FAILED`, field unchanged | CKEditor ignores AX value writes | write with CDP `Input.insertText` |
| Send button selector matches nothing | `sendMessageCommands-send` becomes `newMessageCommands-send` once the box has content | suffix match `[data-tid$=MessageCommands-send]` |
| Editor holds extra characters | Teams was frontmost and caught the user's keystrokes, or a saved draft | open links with `open -g`; select all and delete before typing |
| Page blank, window gone, rail empty after `Page.reload` | the native host loses its window when the page reloads | never reload; quit and `start` again |
| Click reports "covered by another element" | hover wrappers overlay hidden buttons | DOM `.click()` fallback when hit-testing fails |
| Hover toolbar missing | it renders only on pointer hover | CDP `mouseMoved` over the message first |
| Newline sends the message | Enter submits | Shift+Enter between lines; reads show a paragraph break as `\n\n` |
| Delete has no confirmation | deletes at once and leaves a tombstone with undo | verify the tombstone |
| Opening Activity marks an item read | the first item is selected on open | read-only use still changes read state |
| Rail lists only recent chats | the rail is not the full chat list | open older chats by id |
| No `[role=treeitem]` on the main page | Activity and Calendar views hide the chat rail | detect the main page by `[data-tid=app-bar-wrapper]`; click the Chat app button before opening a chat |
| `data-mid` is not a number | a message being sent has a temporary client id | ignore non-numeric mids; wait for the server id |
| A deleted message has no tombstone | only the client that deleted it shows the tombstone; other clients drop the message | verify a delete on the client that made it |
| Author missing on a message | Teams groups consecutive messages | carry the previous author forward |

## Re-deriving a selector

Inventory the current `data-tid` values on the page, then match by meaning:

```js
const m = {}; document.querySelectorAll('[data-tid]').forEach(e => { const t = e.getAttribute('data-tid'); m[t] = (m[t] || 0) + 1 });
Object.entries(m).sort()
```

For hover-only controls, send a `mouseMoved` over a message first. Avoid hashed classes (`___cqaz2i0`, `fui-*`); they change per build.

## Not mapped

Search, calendar, creating a new chat with someone, file attachments, and channel writes. Verify a round trip in `48:notes` (or a throwaway channel you own) before adding any of these.
