---
name: meme-maker
description: Make a meme from a named template or a described situation, with the user's own text, rendered locally with ImageMagick and checked visually. Also adds new templates from an image. Invoke with /meme-maker.
disable-model-invocation: true
---

# Meme maker

The user picks the joke. You pick or confirm the template, place the user's text, and **look at the result** before handing it over.

Script: `python3 ~/.agents/skills/meme-maker/scripts/meme.py <cmd>`. Registry: `templates.json` beside this file (box layout, `use_when`, source URL). Images: `~/Pictures/memes/templates/`, outside git, because they are copyrighted stills. Output: `~/Pictures/memes/`.

## Make a meme

1. **Pick the template.**
   - User named one: match it against `meme.py list <query>`.
   - User described a situation: run `meme.py list`, then propose 1-3 templates whose `use_when` fits, one line each on why. Let the user choose.
   - No template fits: say so, and offer to add one (below).
2. **Get the text from the user.** Show the template's box names and what each box means in that template. Do not write the joke yourself. Suggest wording only when asked. Keep the user's language and spelling (æ, ø, å) exactly.
3. **Render:** `meme.py render <id> --set box=text [--set ...]`. Use `\n` in a value for a forced line break. Missing images download automatically.
4. **Look at the output with Read.** It passes when every line is fully inside the image and legible against its background. Text must not cover the face or object the joke depends on, and no glyphs may be clipped. On a fail, fix and re-render:
   - Wrong position or size: adjust the box in `templates.json` (fractions 0-1 of width and height). Render with `--debug` to see box outlines.
   - Text too small: suggest a shorter wording to the user, or a forced line break.
   - Bad contrast: switch `style` or set `color`/`stroke` on that box.
   A box fix that helps every future use goes into `templates.json`. A one-off goes in a copy of the template under a new id.
5. **Deliver:** show the image inline (markdown image with the absolute path), then run `meme.py clip <file>` to copy it to the clipboard.

## Add a template

1. `meme.py add <id> <image> --name "..." --use-when "..." [--source <public URL>]`. Without `--source` the template exists only on this machine; say so.
2. `meme.py grid <id> <scratch>.png` and read it. The magenta 10% grid gives the box fractions.
3. Add `boxes` to the entry in `templates.json`: `name` (what goes there, for example `rejected`), `x y w h` and `style`.
4. Render with sample text and `--debug`, then look at it. Iterate until the step-4 check passes.

## Box fields

| Field | Values |
|---|---|
| `style` | `classic` (white Impact, black outline, uppercase), `label` (white Arial Black, outline), `plain` (black Arial Bold), `sign` (dark Arial Black, uppercase, for text painted into the scene) |
| `font` | `impact`, `arial`, `arial-bold`, `arial-black`, `comic`, `courier`, or a font file path |
| `color`, `stroke` | any ImageMagick colour; `stroke: null` removes the outline |
| `align` | `center` (default), `left`, `right`, `top`, `bottom` |
| `rotate` | degrees, for tilted signs and cards |
| `bg` | fills the box first, to paint over text baked into the image |
| `upper` | `false` keeps the user's case on a `classic` or `sign` box |
| `max_size` | font size cap as a fraction of image height |
| `pad` | inner padding as a fraction of the box's shorter side (default 0.06) |

Text auto-fits its box: the largest size where the wrapped text fits.
