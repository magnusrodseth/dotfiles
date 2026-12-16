# Banner in code

The banner is an HTML page rendered to PNG. Keep its source in the repo
(`docs/banner/banner.html`) so it can be regenerated when the app changes.

## Inputs

- **Brand values** from the repo: CSS custom properties or the Tailwind theme, the fonts
  (load the woff2 files from `node_modules/@fontsource*` with relative `url()`s), and a
  `taste/` canvas when the repo has one.
- **Real screenshots** of the app, when it has a UI. Take them with seeded dev data, never
  production data, at a phone viewport and device scale 3:
  `agent-browser set viewport 390 844 3`, then `agent-browser screenshot docs/banner/<page>.png`.
  Wait for drawers and charts to finish animating.

## Variants

Build 2–3 variants on a 1280×640 canvas, one `<section>` each, picked by `location.hash`:

| Variant | Layout | Suits |
|---|---|---|
| Editorial | Light ground; kicker, a large serif or display headline and a one-line pitch on the left; stack as pills; two phone frames tilted on the right, bleeding off the bottom | Most apps, and GitHub's light theme |
| Dark | The brand's darkest colour as ground; a centred headline; three phones in a row, the middle one raised | Apps with a strong dark identity |
| Typographic | No screenshots; one hero element drawn in code (a big number, a chart, a heatmap, a terminal) plus a headline | CLIs, libraries, and apps whose UI is private |

Use the app's own words for the kicker and the product's promise for the headline. Phone frame:
a rounded rectangle in the ink colour with the screenshot inside, about 290 px wide.

## Render and choose

```bash
agent-browser set viewport 1280 640 2
agent-browser open "file://$PWD/docs/banner/banner.html#a"
agent-browser eval 'document.fonts.check("16px <Font>")'   # must be true
agent-browser screenshot docs/banner/banner-a.png
```

Look at each PNG yourself and fix overlaps, clipped text and empty corners before you show it.
Show the variants inline as images with a one-line description each and a recommendation, then
wait for the pick. Afterwards:

- Strip the HTML down to the chosen variant and add a comment saying how it is rendered.
- Save the PNG as `docs/banner.png`, and delete the other PNGs and any screenshot the chosen
  variant does not use.
- Add a line to the repo's `AGENTS.md` on how to regenerate the banner.
