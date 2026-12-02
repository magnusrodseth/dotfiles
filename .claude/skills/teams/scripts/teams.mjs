#!/usr/bin/env node
// Drives Microsoft Teams through one of two drivers that share one DOM contract:
//   desktop (default): the macOS app's embedded WebView2 over its DevTools port. Zero dependencies.
//   web (--web or TEAMS_BACKEND=web): Teams web in the user's browser through the playwriter extension.
// Contract and traps: ../reference/dom-contract.md, ../reference/web.md
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const argv = process.argv.slice(2);
const WEB = argv.includes('--web') || process.env.TEAMS_BACKEND === 'web';
const PORT = Number(process.env.TEAMS_CDP_PORT || 9333);
const ENV_KEY = 'WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS';
const TEAMS_APP_DIR = '/Applications/Microsoft Teams.app/';
const TEAMS_HOST = /^https:\/\/teams\.(cloud\.microsoft|microsoft\.com)\//;
const WEB_TAB_MARK = 'teams-cli-tab';
const APP_BAR = '[data-tid=app-bar-wrapper]';
const CHAT_APP = '[data-tid="3b64df9d-7e97-4d9c-ac5c-2e0a5d8e6f40"]';
const ACTIVITY_APP = '[data-tid="14d6962d-6eeb-4f48-8890-de55454bb136"]';
const CHAT_MSG = '[data-tid=chat-pane-message]';
const COMPOSE = '[data-tid=message-pane-footer] [data-tid=ckeditor]';
const COMPOSE_SEND = '[data-tid=message-pane-footer] [data-tid$=MessageCommands-send]';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const expr = (fn, args) => `(${fn})(...${JSON.stringify(args)})`;
const norm = (s) => (s || '').replace(/ /g, ' ').replace(/\s+/g, ' ').trim();
const same = (a, b) => norm(a) === norm(b);

// ok() and fail() unwind to main(), which closes the driver before exiting.
class Exit { constructor(code, line) { this.code = code; this.line = line; } }
function out(obj) { process.stdout.write(JSON.stringify(obj) + '\n'); }
function ok(extra = '') { throw new Exit(0, `TEAMS_OK${extra ? ' ' + extra : ''}`); }
function fail(code, msg) { throw new Exit(1, `TEAMS_ERR ${code} ${msg}`); }

// Only these id shapes are chats. Channels (@thread.skype, @thread.tacv2) are refused for writes.
const isChat = (id) => id === '48:notes' || /^19:[^@\s]+@(unq\.gbl\.spaces|thread\.v2)$/.test(id);
const isChannel = (id) => /^19:[^@\s]+@thread\.(skype|tacv2)$/.test(id);
const linkPath = (id) => (isChannel(id) ? `l/channel/${encodeURIComponent(id)}/x` : `l/chat/${encodeURIComponent(id)}/conversations`);

// ---------- desktop driver ----------

// Every listener must run an executable inside the Teams app bundle, else any local process could pose as Teams.
// The path comes from lsof's txt entry (the mapped executable), because ps comm is argv[0], which a process sets itself.
function listenerIsTeams() {
  const run = (args) => execFileSync('lsof', args, { stdio: ['ignore', 'pipe', 'ignore'] }).toString();
  try {
    const pids = run(['-nP', `-iTCP:${PORT}`, '-sTCP:LISTEN', '-t']).trim().split('\n').filter(Boolean);
    return pids.length > 0 && pids.every((pid) => {
      const exe = run(['-a', '-p', pid, '-d', 'txt', '-Fn']).split('\n').find((l) => l.startsWith('n'));
      return !!exe && exe.slice(1).startsWith(TEAMS_APP_DIR);
    });
  } catch { return false; }
}

async function targets() {
  try {
    const r = await fetch(`http://127.0.0.1:${PORT}/json/list`, { signal: AbortSignal.timeout(2000) });
    return (await r.json()).filter((t) => t.type === 'page' && TEAMS_HOST.test(t.url)
      && t.webSocketDebuggerUrl?.startsWith(`ws://127.0.0.1:${PORT}/devtools/page/`));
  } catch { return null; }
}

class Cdp {
  constructor(url) { this.url = url; this.id = 0; this.pending = new Map(); }
  open() {
    return new Promise((resolve, reject) => {
      this.ws = new WebSocket(this.url);
      this.ws.onopen = () => resolve(this);
      this.ws.onerror = (e) => reject(new Error('websocket error ' + (e.message || '')));
      this.ws.onmessage = (ev) => {
        const m = JSON.parse(ev.data);
        if (m.id && this.pending.has(m.id)) {
          const { resolve: res, reject: rej } = this.pending.get(m.id);
          this.pending.delete(m.id);
          m.error ? rej(new Error(m.error.message)) : res(m.result);
        }
      };
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      setTimeout(() => { if (this.pending.delete(id)) reject(new Error(`timeout ${method}`)); }, 15000);
    });
  }
  async eval(fn, ...args) {
    const r = await this.send('Runtime.evaluate', { expression: expr(fn, args), returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  }
  close() { try { this.ws.close(); } catch {} }
}

class DesktopDriver {
  constructor(cdp) { this.cdp = cdp; }
  eval(fn, ...args) { return this.cdp.eval(fn, ...args); }
  key(type, key, code, modifiers = 0, extra = {}) { return this.cdp.send('Input.dispatchKeyEvent', { type, key, code, modifiers, ...extra }); }
  async describe() { return { backend: 'desktop', port: PORT, title: await this.eval(() => document.title) }; }

  async target(selector) {
    return this.eval((s) => {
      const e = document.querySelector(s);
      if (!e) return null;
      e.scrollIntoView({ block: 'nearest' });
      const r = e.getBoundingClientRect();
      const x = r.x + r.width / 2, y = r.y + r.height / 2;
      const top = document.elementFromPoint(x, y);
      return { x, y, direct: !!top && (top === e || e.contains(top)) };
    }, selector);
  }
  async hover(selector) {
    const p = await this.target(selector);
    if (!p) fail('NOT_FOUND', selector);
    await this.cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: p.x, y: p.y });
    await sleep(400);
  }
  // Teams overlays some buttons (hover toolbars, reply summaries) with wrappers; those get a DOM click.
  async click(selector) {
    const hit = await this.target(selector);
    if (!hit) fail('NOT_FOUND', selector);
    if (hit.direct) {
      for (const type of ['mousePressed', 'mouseReleased']) {
        await this.cdp.send('Input.dispatchMouseEvent', { type, x: hit.x, y: hit.y, button: 'left', clickCount: 1 });
      }
    } else {
      await this.eval((s) => document.querySelector(s).click(), selector);
    }
  }
  async typeInto(selector, text) {
    const focused = await this.eval((s) => { const e = document.querySelector(s); if (!e) return false; e.focus(); return document.activeElement === e || e.contains(document.activeElement); }, selector);
    if (!focused) fail('NOT_FOUND', selector);
    await this.key('keyDown', 'a', 'KeyA', 4, { commands: ['selectAll'] });
    await this.key('keyUp', 'a', 'KeyA', 4);
    await this.key('keyDown', 'Backspace', 'Backspace', 0, { windowsVirtualKeyCode: 8 });
    await this.key('keyUp', 'Backspace', 'Backspace', 0, { windowsVirtualKeyCode: 8 });
    const lines = text.split('\n');
    for (let i = 0; i < lines.length; i++) {
      if (i > 0) { // Shift+Enter: plain Enter sends
        await this.key('keyDown', 'Enter', 'Enter', 8, { windowsVirtualKeyCode: 13 });
        await this.key('keyUp', 'Enter', 'Enter', 8, { windowsVirtualKeyCode: 13 });
      }
      if (lines[i]) await this.cdp.send('Input.insertText', { text: lines[i] });
    }
  }
  async deepLink(id) { execFileSync('open', ['-g', `msteams:/${linkPath(id)}`]); }
  async close() { this.cdp.close(); }
}

async function mainDesktopPage() {
  if (!listenerIsTeams()) return null;
  for (const t of (await targets()) || []) {
    const c = await new Cdp(t.webSocketDebuggerUrl).open().catch(() => null);
    if (!c) continue;
    const bar = await c.eval((s) => document.querySelectorAll(s).length, APP_BAR).catch(() => 0);
    if (bar > 0) return c;
    c.close();
  }
  return null;
}

async function connectDesktop() {
  if (!(await targets())) fail('NO_CDP', `nothing on 127.0.0.1:${PORT}. Run: teams.mjs start`);
  if (!listenerIsTeams()) fail('FOREIGN_LISTENER', `port ${PORT} is not owned by ${TEAMS_APP_DIR}`);
  const c = await mainDesktopPage();
  if (!c) fail('NO_MAIN_PAGE', 'no Teams page renders the app bar (still loading, or the window was lost: run start --restart)');
  return new DesktopDriver(c);
}

// ---------- web driver ----------

function tenantId() {
  if (process.env.TEAMS_TENANT_ID) return process.env.TEAMS_TENANT_ID;
  try { return execFileSync('az', ['account', 'show', '--query', 'tenantId', '-o', 'tsv'], { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim(); }
  catch { return ''; }
}
const tenantQuery = () => { const t = tenantId(); return t ? `?tenantId=${encodeURIComponent(t)}` : ''; };

class WebDriver {
  constructor(conn, page) { this.conn = conn; this.page = page; }
  eval(fn, ...args) { return this.page.evaluate(expr(fn, args)); }
  async describe() { return { backend: 'web', url: this.page.url().split('?')[0], title: await this.page.title() }; }
  async hover(selector) { await this.page.locator(selector).first().hover({ timeout: 10000 }); await sleep(300); }
  async click(selector) {
    const l = this.page.locator(selector).first();
    if (!(await l.count())) fail('NOT_FOUND', selector);
    try { await l.click({ timeout: 5000 }); }
    catch { await l.evaluate((e) => e.click()); }
  }
  async typeInto(selector, text) {
    const l = this.page.locator(selector).first();
    if (!(await l.count())) fail('NOT_FOUND', selector);
    await l.click();
    await this.page.keyboard.press('Meta+a');
    await this.page.keyboard.press('Backspace');
    const lines = text.split('\n');
    for (let i = 0; i < lines.length; i++) {
      if (i > 0) await this.page.keyboard.press('Shift+Enter');
      if (lines[i]) await this.page.keyboard.insertText(lines[i]);
    }
  }
  async deepLink(id) {
    await this.page.goto(`https://teams.cloud.microsoft/${linkPath(id)}${tenantQuery()}`, { waitUntil: 'domcontentloaded' });
    await waitForApp(this.page);
  }
  async close() { await this.conn.close().catch(() => {}); }
}

async function waitForApp(page) {
  for (let i = 0; i < 60; i++) {
    // evaluate throws while a navigation replaces the document; that counts as not ready
    const st = await page.evaluate((s) => ({
      bar: !!document.querySelector(s),
      launcher: !!document.getElementById('openTeamsClientInBrowser'),
    }), APP_BAR).catch(() => ({}));
    if (st.bar) return;
    // Deep links land on an "open in the desktop app?" page first.
    if (st.launcher) await page.evaluate(() => document.getElementById('openTeamsClientInBrowser').click()).catch(() => {});
    if (page.url().startsWith('https://login.microsoftonline.com/') && i > 10) {
      fail('AUTH_LOOP', 'Teams web is stuck at Microsoft sign-in; see reference/web.md');
    }
    await sleep(1000);
  }
  fail('WEB_TIMEOUT', 'Teams web did not render the app bar within 60s');
}

const markedByCli = (page) => page.evaluate((k) => sessionStorage.getItem(k) === '1', WEB_TAB_MARK).catch(() => false);

// Reuses only a tab this CLI opened earlier, recognised by a sessionStorage mark,
// so a Teams tab the user enabled in playwriter is never driven.
async function connectWeb() {
  let mod;
  try {
    const root = execFileSync('npm', ['root', '-g']).toString().trim();
    mod = await import(pathToFileURL(`${root}/playwriter/dist/index.js`).href);
  } catch { fail('NO_PLAYWRITER', 'install it: npm install -g playwriter@latest'); }
  const want = (process.env.TEAMS_BROWSER || 'Brave').toLowerCase();
  const conn = await mod.connectViaExtension({
    tabGroup: '💬 Teams',
    // Not patchright: its page.evaluate never recovers after the deep-link launcher redirects.
    selectBrowser: (bs) => bs.find((b) => b.browser.toLowerCase().includes(want)),
  }).catch((e) => fail('NO_EXTENSION', `${want}: ${e.message.split('\n')[0]}`));
  driverInUse = { close: () => conn.close() };
  const context = conn.browser.contexts()[0];
  if (!context) fail('NO_CONTEXT', 'playwriter returned no browser context');
  let page = null;
  for (const p of context.pages().filter((p) => TEAMS_HOST.test(p.url())).reverse()) {
    if (await markedByCli(p)) { page = p; break; }
  }
  if (!page) {
    page = await context.newPage();
    await page.goto(`https://teams.microsoft.com/v2/${tenantQuery()}`, { waitUntil: 'domcontentloaded' });
  }
  const driver = new WebDriver(conn, page);
  driverInUse = driver;
  await waitForApp(page);
  await page.evaluate((k) => sessionStorage.setItem(k, '1'), WEB_TAB_MARK);
  return driver;
}

let driverInUse = null;
async function connect() {
  driverInUse = await (WEB ? connectWeb() : connectDesktop());
  return driverInUse;
}

// ---------- page-side readers (serialised into the page) ----------

const PAGE = {
  railItems: () => [...document.querySelectorAll('[role=treeitem][data-item-type=chat], [role=treeitem][data-item-type=channel]')].map((e) => {
    const names = (() => { try { return JSON.parse(e.getAttribute('data-tabster') || '{}').observed?.names || []; } catch { return []; } })();
    const testid = e.getAttribute('data-testid') || '';
    const type = e.getAttribute('data-item-type');
    let id = names.find((n) => /^(19|48):/.test(n)) || (testid.match(/(19:[^ ]+@thread\.(?:skype|tacv2))/) || [])[1] || null;
    const label = e.getAttribute('aria-labelledby') || '';
    return {
      type, id,
      title: e.innerText.split('\n')[0].trim(),
      unread: /unread/i.test(label) || /Ulest|Unread/.test(e.getAttribute('aria-label') || ''),
      selected: names.includes('LeftRailSelectedItem'),
      favorite: testid.startsWith('favorite-') || (e.getAttribute('data-fui-tree-item-value') || '').includes('UserDefined'),
    };
  }),
  readChat: () => {
    let lastAuthor = null;
    return [...document.querySelectorAll('[data-tid=chat-pane-message]')].map((m) => {
      const mid = m.getAttribute('data-mid');
      const item = m.closest('[data-tid=chat-pane-item]');
      const a = document.getElementById('author-' + mid)?.innerText?.trim();
      if (a) lastAuthor = a;
      const content = document.getElementById('content-' + mid);
      return {
        mid, author: a || lastAuthor,
        time: /^\d+$/.test(mid) ? new Date(Number(mid)).toISOString() : null,
        text: content && !item?.querySelector('[data-tid=message-tombstone]') ? content.innerText.trim() : '',
        edited: !!item && /\b(Redigert|Edited)\b/.test(item.innerText.split('\n').slice(0, 4).join(' ')),
        deleted: !!item?.querySelector('[data-tid=message-tombstone]'),
        reactions: item ? [...item.querySelectorAll('[data-tid=diverse-reaction-pill-button]')].map((p) => ({
          emoji: p.querySelector('img')?.getAttribute('itemid') || p.querySelector('img')?.alt || null,
          count: Number((p.innerText.match(/\d+/) || ['0'])[0]),
          mine: p.getAttribute('aria-pressed') === 'true',
        })) : [],
      };
    });
  },
  readChannel: () => [...document.querySelectorAll('[data-tid=channel-pane-message]')].map((p) => {
    const mid = p.getAttribute('data-mid');
    return {
      mid, author: document.getElementById('author-' + mid)?.innerText?.trim() || null,
      time: /^\d+$/.test(mid) ? new Date(Number(mid)).toISOString() : null,
      subject: document.getElementById('subject-line-' + mid)?.innerText?.trim() || null,
      text: document.getElementById('content-' + mid)?.innerText?.trim() || '',
      replies: Number(((p.querySelector('[data-tid=response-summary-button]')?.innerText || '').match(/\d+/) || ['0'])[0]),
    };
  }),
  activity: () => [...document.querySelectorAll('[data-tid=activity-feed-list-item]')].map((it) => {
    const parts = it.innerText.split('\n').map((s) => s.trim()).filter(Boolean);
    return { title: parts[0] || null, preview: parts[1] || null, rest: parts.slice(2) };
  }),
};

// ---------- shared actions ----------

async function selectedId(c) {
  const items = await c.eval(PAGE.railItems);
  return items.find((i) => i.selected)?.id || null;
}

function railSelector(id) {
  return isChannel(id)
    ? `[role=treeitem][data-item-type=channel][data-testid$="${id}"]`
    : `[role=treeitem][data-item-type=chat][data-tabster*='"${id}"']`;
}

async function poll(fn, tries = 40, ms = 500) {
  for (let i = 0; i < tries; i++) {
    await sleep(ms);
    const v = await fn();
    if (v) return v;
  }
  return null;
}

// Success only when the rail marks exactly this id as selected. A chat that never shows up
// in the rail fails here rather than risk acting on whatever conversation is open.
async function showRail(c) {
  if (await c.eval(() => !!document.querySelector('[role=treeitem]'))) return;
  await c.click(CHAT_APP); // Activity and Calendar hide the chat rail
  await poll(() => c.eval(() => !!document.querySelector('[role=treeitem]')), 20, 250);
}

async function openConversation(c, id) {
  if ((await selectedId(c)) === id) return;
  await showRail(c);
  if ((await selectedId(c)) === id) return;
  if (await c.eval((s) => !!document.querySelector(s), railSelector(id))) await c.click(railSelector(id));
  else await c.deepLink(id);
  if (await poll(async () => (await selectedId(c)) === id, 40, 250)) return;
  fail('OPEN_UNVERIFIED', `${id} is not selected in the chat rail; open it in Teams once, then retry`);
}

async function assertStillOpen(c, id) {
  if ((await selectedId(c)) !== id) fail('CONVERSATION_CHANGED', `${id} is no longer the open conversation; nothing was sent`);
}

async function waitFor(c, fn, arg, ms = 10000) {
  return poll(() => c.eval(fn, arg), Math.ceil(ms / 250), 250);
}

// Always replaces the box content: it may hold a saved draft or stray keystrokes.
async function typeVerified(c, selector, text) {
  await c.typeInto(selector, text);
  const got = await c.eval((s) => document.querySelector(s)?.innerText ?? null, selector);
  if (!same(got, text)) fail('TYPE_MISMATCH', `editor holds ${JSON.stringify(got)}`);
}

const msgSel = (mid) => `${CHAT_MSG}[data-mid="${mid}"]`;
const toolbar = (mid) => `[id="${mid}-popover-surface"]`;
const itemSel = (mid) => `[data-tid=chat-pane-item]:has([data-mid="${mid}"])`;

async function openToolbar(c, mid) {
  await c.hover(msgSel(mid));
  if (!(await waitFor(c, (s) => !!document.querySelector(s), toolbar(mid), 3000))) fail('NO_TOOLBAR', `hover toolbar for ${mid} did not open`);
}

async function loadMessages(c, limit, reader) {
  let rows = await c.eval(reader);
  for (let i = 0; i < 30 && rows.length < limit; i++) {
    const n = rows.length;
    await c.eval(() => { const v = document.querySelector('[data-tid=message-pane-list-viewport], [data-tid=channel-pane-viewport]'); if (v) v.scrollTop = 0; });
    await sleep(1500);
    rows = await c.eval(reader);
    if (rows.length === n) break;
  }
  return rows.slice(-limit);
}

function readText(args) {
  const i = args.indexOf('--text');
  let text = null;
  if (i >= 0) text = args[i + 1] ?? null;
  else if (args.includes('--stdin')) text = readFileSync(0, 'utf8');
  if (text === null) fail('USAGE', 'pass --text "<message>" or --stdin');
  text = text.trim();
  if (!text) fail('USAGE', 'message text is empty');
  return text;
}
function flag(args, name, dflt) { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : dflt; }
function limit(args, dflt) {
  const n = Number(flag(args, '--limit', dflt));
  if (!Number.isInteger(n) || n < 1) fail('USAGE', '--limit must be a positive integer');
  return n;
}
function requireId(id) {
  if (!id || !(isChat(id) || isChannel(id))) fail('USAGE', `${id || '(none)'} is not a chat or channel id`);
}
function requireChat(id) {
  if (!id) fail('USAGE', 'missing conversation id');
  if (!isChat(id)) fail('UNSUPPORTED', `${id} is not a chat id; channel writes are not verified (reference/dom-contract.md)`);
}
function requireMid(mid) {
  if (!/^\d+$/.test(mid || '')) fail('USAGE', 'message id must be the numeric data-mid from read');
}

async function messageByMid(c, mid) {
  const rows = await c.eval(PAGE.readChat);
  return rows.find((r) => r.mid === mid) || null;
}

const REACTIONS = { like: ['message-actions-yes', 'yes'], heart: ['message-actions-heart', 'heart'], laugh: ['message-actions-laugh', 'laugh'], surprised: ['message-actions-surprised', 'surprised'] };

const commands = {
  async start(args) {
    if (WEB) { await connect(); return ok('web tab ready'); }
    const running = (() => { try { execFileSync('pgrep', ['-x', 'MSTeams']); return true; } catch { return false; } })();
    if (running && (await targets()) && listenerIsTeams()) return ok('already running with CDP');
    if (running && !args.includes('--restart')) fail('RUNNING_WITHOUT_CDP', 'Teams runs without the DevTools port. Rerun with --restart (quits Teams; check no call is active), or use --web');
    if (running) await quitTeams();
    execFileSync('open', ['-g', '-b', 'com.microsoft.teams2', '--env', `${ENV_KEY}=--remote-debugging-port=${PORT}`]);
    for (let i = 0; i < 120; i++) {
      await sleep(500);
      const c = await mainDesktopPage();
      if (c) { c.close(); return ok(`port ${PORT}`); }
    }
    fail('START_TIMEOUT', 'Teams did not render the app bar within 60s');
  },
  async stop() {
    if (WEB) return ok('nothing to stop for --web');
    await quitTeams();
    execFileSync('open', ['-g', '-b', 'com.microsoft.teams2']);
    ok('Teams relaunched without the DevTools port');
  },
  async status() {
    const c = await connect();
    out(await c.describe());
    ok();
  },
  async chats(args) {
    const c = await connect();
    await showRail(c);
    let items = (await c.eval(PAGE.railItems)).filter((i) => i.type === 'chat');
    if (args.includes('--unread')) items = items.filter((i) => i.unread);
    items.forEach(out); ok(`${items.length}`);
  },
  async channels() {
    const c = await connect();
    await showRail(c);
    const items = (await c.eval(PAGE.railItems)).filter((i) => i.type === 'channel');
    const seen = new Set();
    items.filter((i) => !seen.has(i.id) && seen.add(i.id)).forEach(out); ok(`${seen.size}`);
  },
  async open([id]) {
    requireId(id);
    const c = await connect(); await openConversation(c, id); ok(id);
  },
  async read([id, ...args]) {
    requireId(id);
    const n = limit(args, 30);
    const c = await connect();
    await openConversation(c, id);
    await waitFor(c, () => !!document.querySelector('[data-tid=chat-pane-message-list], [data-tid=channel-pane-viewport], [data-tid=chat-pane-message]'));
    await sleep(800);
    const rows = await loadMessages(c, n, isChannel(id) ? PAGE.readChannel : PAGE.readChat);
    rows.forEach(out); ok(`${rows.length}`);
  },
  async send([id, ...args]) {
    requireChat(id);
    const text = readText(args);
    const c = await connect();
    await openConversation(c, id);
    if (!(await waitFor(c, (s) => !!document.querySelector(s), COMPOSE))) fail('NO_EDITOR', 'compose box not found');
    // Mids are server send times, so the new message must be newer than everything rendered now.
    // A set of seen mids is not enough: the list is virtualised and renders older rows later.
    const newest = Math.max(0, ...(await c.eval(PAGE.readChat)).map((r) => Number(r.mid)).filter(Number.isFinite));
    await typeVerified(c, COMPOSE, text);
    await assertStillOpen(c, id);
    await c.click(COMPOSE_SEND);
    // A new server mid (numeric) carrying the text, stable across two reads.
    let last = null;
    const sent = await poll(async () => {
      const fresh = (await c.eval(PAGE.readChat)).filter((r) => /^\d+$/.test(r.mid) && Number(r.mid) > newest && same(r.text, text));
      const row = fresh.at(-1);
      if (row && row.mid === last) return row;
      last = row?.mid || null;
      return null;
    });
    if (sent) { out(sent); ok(sent.mid); }
    fail('SEND_UNVERIFIED', 'message not seen in the list after 20s; read the chat before any retry');
  },
  async edit([id, mid, ...args]) {
    requireChat(id); requireMid(mid);
    const text = readText(args);
    const c = await connect();
    await openConversation(c, id);
    const current = await messageByMid(c, mid);
    if (!current) fail('NOT_FOUND', `message ${mid}`);
    if (same(current.text, text)) fail('NO_CHANGE', `message ${mid} already has this text`);
    await openToolbar(c, mid);
    await assertStillOpen(c, id);
    await c.click(`${toolbar(mid)} [data-tid=message-actions-edit]`);
    const ed = `${itemSel(mid)} [data-tid=ckeditor]`;
    if (!(await waitFor(c, (s) => !!document.querySelector(s), ed))) fail('NO_EDITOR', 'inline editor did not open (only your own messages are editable)');
    await typeVerified(c, ed, text);
    await assertStillOpen(c, id);
    await c.click(`${itemSel(mid)} [data-tid$=MessageCommands-send]`);
    const m = await poll(async () => { const r = await messageByMid(c, mid); return r && r.edited && same(r.text, text) ? r : null; }, 30);
    if (m) { out(m); ok(mid); }
    fail('EDIT_UNVERIFIED', `message ${mid} does not show the new text`);
  },
  async delete([id, mid]) {
    requireChat(id); requireMid(mid);
    const c = await connect();
    await openConversation(c, id);
    if (!(await messageByMid(c, mid))) fail('NOT_FOUND', `message ${mid}`);
    await openToolbar(c, mid);
    await assertStillOpen(c, id);
    await c.click(`${toolbar(mid)} [data-tid=message-actions-more]`);
    // The menu renders in a portal with no link to its message, so require exactly one open menu.
    const items = await waitFor(c, () => document.querySelectorAll('[data-tid=message-actions-delete]').length);
    if (!items) fail('NO_MENU', 'delete is missing (only your own messages are deletable)');
    if (items !== 1) fail('AMBIGUOUS_MENU', `${items} delete items are open; nothing was deleted`);
    await assertStillOpen(c, id);
    await c.click('[data-tid=message-actions-delete]');
    const m = await poll(async () => { const r = await messageByMid(c, mid); return r?.deleted ? r : null; }, 20);
    if (m) { out(m); ok(mid); }
    fail('DELETE_UNVERIFIED', `message ${mid} shows no tombstone`);
  },
  async react([id, mid, emoji = 'heart']) {
    requireChat(id); requireMid(mid);
    if (!REACTIONS[emoji]) fail('USAGE', `emoji must be one of ${Object.keys(REACTIONS).join(', ')}`);
    const [tid, itemid] = REACTIONS[emoji];
    const mine = (m) => m.reactions.some((r) => r.mine && (r.emoji || '').startsWith(itemid));
    const c = await connect();
    await openConversation(c, id);
    const before = await messageByMid(c, mid);
    if (!before) fail('NOT_FOUND', `message ${mid}`);
    await openToolbar(c, mid);
    await assertStillOpen(c, id);
    await c.click(`${toolbar(mid)} [data-tid^=${tid}]`);
    const m = await poll(async () => { const r = await messageByMid(c, mid); return r && mine(r) !== mine(before) ? r : null; }, 20);
    if (m) { out(m); ok(mine(m) ? 'added' : 'removed'); }
    fail('REACT_UNVERIFIED', 'reaction state did not change');
  },
  async activity(args) {
    const n = limit(args, 20);
    const c = await connect();
    await c.click(ACTIVITY_APP);
    await waitFor(c, () => document.querySelectorAll('[data-tid=activity-feed-list-item]').length > 0);
    const rows = (await c.eval(PAGE.activity)).slice(0, n);
    rows.forEach(out); ok(`${rows.length}`);
  },
};

async function quitTeams() {
  execFileSync('osascript', ['-e', 'quit app id "com.microsoft.teams2"']);
  for (let i = 0; i < 40; i++) { await sleep(500); try { execFileSync('pgrep', ['-x', 'MSTeams']); } catch { return; } }
  fail('QUIT_TIMEOUT', 'Teams did not quit within 20s');
}

const USAGE = `usage: teams.mjs <command> [--web]
  --web (or TEAMS_BACKEND=web)         drive Teams web in the browser via playwriter instead of the desktop app
  start [--restart]                    desktop: launch Teams with the DevTools port; web: open the Teams tab
  stop                                 desktop: relaunch Teams without the DevTools port
  status                               backend and current page
  chats [--unread]                     chats in the left rail (JSONL)
  channels                             channels in the left rail (JSONL)
  open <id>                            open a chat or channel by id
  read <id> [--limit N]                messages (chat) or top-level posts (channel), oldest first
  send <chat-id> --text T | --stdin    send to a chat; prints the new message
  edit <chat-id> <mid> --text T | --stdin   replace the text of your own message
  delete <chat-id> <mid>               delete your own message
  react <chat-id> <mid> [like|heart|laugh|surprised]   toggle your reaction
  activity [--limit N]                 activity feed items`;

async function finish(e) {
  const exit = e instanceof Exit ? e : new Exit(1, `TEAMS_ERR EXCEPTION ${String(e?.message || e).split('\n')[0]}`);
  if (driverInUse) await driverInUse.close().catch(() => {});
  console.log(exit.line);
  process.exit(exit.code);
}

// playwright-core can throw from its own CDP message handler, outside any await in this file.
process.on('uncaughtException', finish);
process.on('unhandledRejection', finish);

async function main() {
  const [cmd, ...rest] = argv.filter((a) => a !== '--web');
  try {
    if (!commands[cmd]) { console.log(USAGE); fail('USAGE', cmd ? `unknown command ${cmd}` : 'no command'); }
    await commands[cmd](rest);
    fail('NO_RESULT', `${cmd} returned without a result`);
  } catch (e) {
    await finish(e);
  }
}
await main();
