---
name: t3-visual-kit
description: Builds T3 Code html_render pages from a fixed component kit (cards, stat tiles with sparklines, badges, tables, bar and share charts, heatmaps, gantt, agent traces, file trees, steps, callouts) styled only with the shadcn-style theme variables T3 injects, so every visual reply looks the same and follows the T3 theme in light and dark. Use whenever you are about to call html_render or html_preview in T3 Code, or are asked for a chart, dashboard, status card, table or other visual reply in a T3 thread.
---

# T3 visual kit

T3 injects shadcn-named CSS variables (`--background`, `--card`, `--primary`, `--muted-foreground`, `--border`, `--success`, `--warning`, `--destructive`, `--info`, `--chart-1` to `--chart-6`, `--radius`, `--font-sans`, `--font-mono`) into every render. [kit.css](kit.css) turns them into `vk-*` component classes, and [kit.js](kit.js) draws the `data-*` components from plain numbers. Write only the body markup with those classes. Do not write your own CSS for anything the kit covers, and never use a fixed color.

## Steps

1. **Write the body fragment** to a file in the scratchpad, using the components below. No `<html>`, `<head>` or outer wrapper; the script adds them.
2. **Wrap it** (inlines kit.css and kit.js): `bash ~/.agents/skills/t3-visual-kit/scripts/wrap.sh body.html page.html [head.html]`. The optional head file holds extra `<script>` tags, for example a chart library from a CDN.
3. **Preview** with `html_preview` on `page.html`, once with `appearance: "dark"` and once with `"light"`. Read the screenshot and the console. Done means: no console errors, no clipped or overlapping text, and both themes readable.
4. **Render** with `html_render`, passing the `contentHeight` from the preview as `height`. Without Full access, pass the file's content as `html` instead of `path`.

## Components

| Need | Markup |
|---|---|
| Section box | `<div class="vk-card">` with `<div class="vk-head"><div><h3 class="vk-title">…</h3><p class="vk-subtitle">…</p></div>…badge…</div>` |
| Layout | `vk-row` (wrap, gap 8), `vk-grid` (auto tiles ≥150px), `vk-grid-2` (two columns ≥260px) |
| Stat tile | `<div class="vk-card vk-stat"><span class="vk-stat-label">…</span><span class="vk-stat-value">…</span><span class="vk-stat-delta vk-up">+12%</span></div>` (`vk-down` for bad) |
| Status badge | `<span class="vk-badge success">Passed</span>`; variants `success warning danger info accent`, none = neutral, add `plain` to drop the dot |
| Table | `<div class="vk-table-wrap"><table class="vk-table">…</table></div>`; add `class="num"` to numeric `th`/`td` |
| Key/value list | `<ul class="vk-list"><li><span>…</span><span class="vk-mono">…</span></li></ul>` |
| Callout | `<div class="vk-callout warning"><strong>Title</strong>Text</div>`; variants `success warning danger`, none = info |
| Progress | `<div class="vk-progress success"><span style="--value:72%"></span></div>` |
| Bar chart | `<div class="vk-bars"><div class="vk-bar"><span class="vk-bar-label">api</span><div class="vk-bar-track"><span style="--value:80%;--c:var(--chart-2)"></span></div><span class="vk-bar-value">412</span></div></div>` |
| Steps / timeline | `<ol class="vk-steps"><li class="done">Build</li><li class="active">Tests</li><li>Deploy</li></ol>`; also `failed` |
| Diff stat | `<span class="vk-diff"><span class="add">+120</span> <span class="del">−34</span></span>` |
| Code | `<pre class="vk-code"><code>…</code></pre>`; inline `<code>` and `<kbd>` are styled |
| Text | `vk-muted`, `vk-small`, `vk-mono`; `<hr class="vk-sep">` |
| Sparkline | `<div data-spark="42,51,38,66"></div>` as the last child of a stat tile; `data-c="var(--destructive)"` sets the color |
| Share of a whole | `<div class="vk-dist"><span style="--v:52;--c:var(--chart-1)"></span>…</div><div class="vk-legend"><span style="--c:var(--chart-1)">TypeScript<b>52%</b></span>…</div>` |
| Heatmap | `<div class="vk-heat" data-heat="0,3,1,…"></div>`; values fill 7 rows column by column (one column per week); `style="--rows:24"` for hours; `data-max` caps the scale |
| Agent trace | `<ul class="vk-trace"><li><span class="vk-tool">Edit</span><span>kit.css</span><span class="vk-trace-t">0,1 s</span></li></ul>`; `li.failed` marks an error |
| Gantt / timeline | `<div class="vk-gantt"><span>Build</span><div class="vk-gantt-track"><span style="--s:0%;--w:22%"></span></div>…<div class="vk-gantt-axis"><span>0 s</span>…<span>120 s</span></div></div>` |
| File tree with diff | `<div class="vk-tree"><div class="dir">src/</div><div style="--d:1"><span>app.ts</span><span class="vk-diff"><span class="add">+12</span></span></div></div>` |

Bar `--value` and gantt `--s`/`--w` are percentages of the largest value or the total span; compute them, do not guess. Use a share bar, not a pie or donut, for parts of a whole.

Flowcharts and sequence diagrams do not belong in a render: write a ```` ```mermaid ```` block in the reply, which T3 draws in its own theme.

## Charts beyond bars

For line, area or scatter charts, load Chart.js from cdnjs in the head file and draw in `<div class="vk-chart"><canvas></canvas></div>`. Read colors at runtime so the chart follows the theme:

```js
const v = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
// borderColor: v('--chart-1'), grid color: v('--border'), tick color: v('--muted-foreground')
```

Set `animation: false` and `maintainAspectRatio: false`; the wrapper gives the canvas its fixed 220px height. A bare `<canvas>` with `maintainAspectRatio: false` grows with its card and breaks the measured height.

## Layout rules T3 enforces

No background, border or padding on `html`, `body` or the outer element. No `vh` or `height:100%`. Content sets the height. The page column is 728px on desktop and about 360px on phones, so check the narrow case when a table has many columns.
