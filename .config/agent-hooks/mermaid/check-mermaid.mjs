#!/usr/bin/env node
// Parses every ```mermaid block in a Markdown file with mermaid.parse, so a
// diagram GitHub would show as "Parse error" fails here first. GitHub does not
// publish its Mermaid version; the pinned one may differ in edge cases.
//
// Usage: node check-mermaid.mjs [--json] <file | ->
// Exit 0: every block parses, or there is none. Exit 1: a block failed; the
// report (or with --json the failures as JSON) is on stdout. Exit 2: usage.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

export function extractMermaidBlocks(markdown) {
  const lines = markdown.replace(/\r\n?/g, '\n').split('\n');
  const blocks = [];
  let open = null;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!open) {
      const start = /^ {0,3}(`{3,}|~{3,})\s*([^\s`]*)/.exec(line);
      if (start) open = { fence: start[1], mermaid: start[2].toLowerCase() === 'mermaid', startLine: i + 2, body: [] };
      continue;
    }
    const close = /^ {0,3}(`{3,}|~{3,})\s*$/.exec(line);
    if (close && close[1][0] === open.fence[0] && close[1].length >= open.fence.length) {
      if (open.mermaid) blocks.push({ startLine: open.startLine, text: open.body.join('\n') });
      open = null;
      continue;
    }
    open.body.push(line);
  }
  // an unclosed fence runs to the end of the document, as on GitHub
  if (open?.mermaid) blocks.push({ startLine: open.startLine, text: open.body.join('\n') });
  return blocks;
}

async function loadMermaid() {
  const { JSDOM } = await import('jsdom');
  const dom = new JSDOM('<!doctype html><html><body></body></html>', { pretendToBeVisual: true });
  // mermaid and DOMPurify read these browser globals when they load
  for (const key of ['window', 'document', 'DOMParser', 'Element', 'HTMLElement', 'SVGElement', 'Node']) {
    const value = key === 'window' ? dom.window : dom.window[key];
    Object.defineProperty(globalThis, key, { value, configurable: true, writable: true });
  }
  const { default: mermaid } = await import('mermaid');
  mermaid.initialize({ startOnLoad: false });
  return mermaid;
}

// mermaid counts lines after it strips frontmatter, directives and leading blank lines, so the
// reported line is found again from the text before the caret in the error excerpt
function locateLine(lines, message) {
  const [first = '', excerpt = '', marker = ''] = message.split('\n');
  const lineNo = Number(/on line (\d+)/i.exec(first)?.[1]);
  const caret = marker.indexOf('^');
  if (!Number.isInteger(lineNo) || caret < 0) return null;
  const tail = excerpt.slice(0, caret).replace(/^\.\.\./, '').split(/\s{2,}/).map((s) => s.trim()).filter(Boolean).pop();
  if (!tail) return null;
  const index = lines.findIndex((line, i) => i >= lineNo - 1 && line.includes(tail));
  return index < 0 ? null : index + 1;
}

export async function checkMarkdown(markdown) {
  const blocks = extractMermaidBlocks(markdown);
  if (blocks.length === 0) return { blocks: 0, failures: [] };
  const mermaid = await loadMermaid();
  const failures = [];
  for (const [index, block] of blocks.entries()) {
    try {
      await mermaid.parse(block.text);
    } catch (error) {
      const message = String(error?.message ?? error).trim();
      const lines = block.text.split('\n');
      const lineNo = locateLine(lines, message);
      const found = lineNo !== null;
      failures.push({ index: index + 1, message, lineNo, line: found ? lines[lineNo - 1] : null, docLine: found ? block.startLine + lineNo - 1 : null });
    }
  }
  return { blocks: blocks.length, failures };
}

export function formatFailures({ blocks, failures }) {
  const out = [`check-mermaid: ${failures.length} of ${blocks} mermaid block(s) do not parse:`];
  for (const f of failures) {
    out.push('', `Block ${f.index}:`);
    if (f.line !== null) out.push(`  line ${f.lineNo} of the block (line ${f.docLine} of the document): ${f.line.trim()}`);
    out.push(...f.message.split('\n').map((l) => `  ${l}`));
  }
  if (failures.some((f) => f.line?.includes(';'))) {
    out.push('', 'Hint: ";" ends a statement in Mermaid, so one inside a Note or a message splits the line. Use a comma instead.');
  }
  return out.join('\n');
}

const isMain = process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;
if (isMain) {
  const json = process.argv.includes('--json');
  const file = process.argv.slice(2).find((a) => a !== '--json');
  if (!file) {
    console.error('Usage: node check-mermaid.mjs [--json] <markdown file | ->');
    process.exit(2);
  }
  let markdown;
  try {
    markdown = readFileSync(file === '-' ? 0 : file, 'utf8');
  } catch (error) {
    console.error(`check-mermaid: cannot read ${file}: ${error.message}`);
    process.exit(2);
  }
  let result;
  try {
    result = await checkMarkdown(markdown);
  } catch (error) {
    console.error(`check-mermaid: ${error?.stack ?? error}`);
    process.exit(2);
  }
  if (json) {
    console.log(JSON.stringify(result));
    process.exit(result.failures.length === 0 ? 0 : 1);
  }
  if (result.failures.length === 0) {
    console.log(`check-mermaid: ${result.blocks} mermaid block(s) parse.`);
    process.exit(0);
  }
  console.log(formatFailures(result));
  process.exit(1);
}
