#!/usr/bin/env python3
"""Render memes from templates.json with ImageMagick.

Box coordinates are fractions (0-1) of the image width and height, so they
hold at any resolution of the same image.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from datetime import date
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REGISTRY = SKILL_DIR / "templates.json"
MEME_HOME = Path(os.environ.get("MEME_HOME", Path.home() / "Pictures" / "memes"))
TEMPLATE_DIR = MEME_HOME / "templates"

FONT_DIR = Path("/System/Library/Fonts/Supplemental")
FONTS = {
    "impact": FONT_DIR / "Impact.ttf",
    "arial": FONT_DIR / "Arial.ttf",
    "arial-bold": FONT_DIR / "Arial Bold.ttf",
    "arial-black": FONT_DIR / "Arial Black.ttf",
    "comic": FONT_DIR / "Comic Sans MS Bold.ttf",
    "courier": FONT_DIR / "Courier New Bold.ttf",
}

STYLES = {
    "classic": {"font": "impact", "color": "white", "stroke": "black", "upper": True},
    "label": {"font": "arial-black", "color": "white", "stroke": "black", "upper": False},
    "plain": {"font": "arial-bold", "color": "black", "stroke": None, "upper": False},
    "sign": {"font": "arial-black", "color": "#0b1418", "stroke": None, "upper": True},
}

GRAVITY = {"center": "center", "left": "west", "right": "east", "top": "north", "bottom": "south"}


def load_registry():
    return json.loads(REGISTRY.read_text())


def save_registry(reg):
    REGISTRY.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n")


def image_path(tpl):
    return TEMPLATE_DIR / tpl["file"]


def dims(path):
    out = subprocess.run(["magick", "identify", "-format", "%w %h", f"{path}[0]"],
                         check=True, capture_output=True, text=True).stdout
    w, h = out.split()
    return int(w), int(h)


def fetch_one(tid, tpl):
    dest = image_path(tpl)
    if dest.exists():
        return f"{tid}: present"
    if not tpl.get("source"):
        return f"{tid}: MISSING, local-only template, no source to fetch"
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(tpl["source"], headers={"User-Agent": "meme-maker/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    return f"{tid}: fetched"


def cmd_list(args):
    reg = load_registry()
    q = (args.query or "").lower()
    for tid, t in reg.items():
        hay = f"{tid} {t['name']} {t['use_when']}".lower()
        if q and q not in hay:
            continue
        have = "ok" if image_path(t).exists() else "missing"
        boxes = ", ".join(b["name"] for b in t["boxes"]) or "(no boxes yet)"
        print(f"{tid}  [{have}]  {t['name']}\n    use when: {t['use_when']}\n    boxes: {boxes}")


def cmd_fetch(args):
    reg = load_registry()
    ids = args.ids or list(reg)
    failed = False
    for tid in ids:
        if tid not in reg:
            print(f"{tid}: unknown template", file=sys.stderr)
            failed = True
            continue
        try:
            msg = fetch_one(tid, reg[tid])
        except Exception as e:  # network errors are reported per template
            msg, failed = f"{tid}: FAILED {e}", True
        print(msg)
        failed |= "MISSING" in msg
    sys.exit(1 if failed else 0)


def cmd_add(args):
    reg = load_registry()
    if args.id in reg and not args.force:
        sys.exit(f"{args.id} already exists; pass --force to replace the image")
    if not re.fullmatch(r"[a-z0-9-]+", args.id):
        sys.exit("id must be [a-z0-9-]")
    src = Path(args.image).expanduser()
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    dest_name = f"{args.id}{src.suffix.lower()}"
    shutil.copyfile(src, TEMPLATE_DIR / dest_name)
    entry = reg.get(args.id, {"boxes": []})
    entry.update({"name": args.name, "use_when": args.use_when, "source": args.source, "file": dest_name})
    reg[args.id] = entry
    save_registry(reg)
    w, h = dims(TEMPLATE_DIR / dest_name)
    print(f"added {args.id} ({w}x{h}) at {TEMPLATE_DIR / dest_name}; now define its boxes")


def cmd_grid(args):
    """Overlay a labelled 10% grid so box fractions can be read off the image."""
    reg = load_registry()
    src = image_path(reg[args.id]) if args.id in reg else Path(args.id).expanduser()
    w, h = dims(src)
    draw, fs = [], max(12, int(min(w, h) / 40))
    for i in range(1, 10):
        x, y = int(w * i / 10), int(h * i / 10)
        draw += ["-draw", f"line {x},0 {x},{h}", "-draw", f"line 0,{y} {w},{y}"]
    labels = []
    for i in range(1, 10):
        x, y = int(w * i / 10), int(h * i / 10)
        labels += ["-annotate", f"+{x + 3}+{fs + 2}", f".{i}", "-annotate", f"+3+{y - 3}", f".{i}"]
    out = Path(args.out)
    subprocess.run(["magick", f"{src}[0]", "-stroke", "#ff00ff", "-strokewidth", str(max(1, w // 600)), *draw,
                    "-stroke", "none", "-fill", "#ff00ff", "-undercolor", "#ffffffcc",
                    "-font", str(FONTS["arial-bold"]), "-pointsize", str(fs), *labels, str(out)], check=True)
    print(out)


def box_layer(box, text, W, H):
    style = dict(STYLES[box.get("style", "classic")])
    for k in ("font", "color", "stroke"):
        if k in box:
            style[k] = box[k]
    if style["upper"] and box.get("upper", True):
        text = text.upper()
    font = str(FONTS.get(style["font"], style["font"]))
    bw, bh = round(box["w"] * W), round(box["h"] * H)
    pad = round(box.get("pad", 0.06) * min(bw, bh))
    bw, bh = max(1, bw - 2 * pad), max(1, bh - 2 * pad)
    gravity = GRAVITY[box.get("align", "center")]
    auto = subprocess.run(["magick", "-size", f"{bw}x{bh}", "-font", font, "-gravity", gravity,
                           f"caption:{text}", "-format", "%[caption:pointsize]", "info:"],
                          check=True, capture_output=True, text=True).stdout.strip()
    pt = float(auto)
    if "max_size" in box:
        pt = min(pt, box["max_size"] * H)
    layer = ["(", "-size", f"{bw}x{bh}", "-background", "none", "-font", font, "-pointsize", f"{pt:.1f}",
             "-gravity", gravity, "-fill", style["color"]]
    if style["stroke"]:
        layer += ["-stroke", style["stroke"], "-strokewidth", f"{max(1.5, pt / 16):.1f}"]
    layer += [f"caption:{text}"]
    if style["stroke"]:
        # Redraw the fill without stroke on top so the outline does not eat into thin glyphs.
        layer += ["(", "-size", f"{bw}x{bh}", "-background", "none", "-font", font, "-pointsize",
                  f"{pt:.1f}", "-gravity", gravity, "-fill", style["color"], "-stroke", "none",
                  f"caption:{text}", ")", "-compose", "over", "-composite"]
    if box.get("rotate"):
        layer += ["-background", "none", "-rotate", str(box["rotate"])]
    layer += [")"]
    cx, cy = (box["x"] + box["w"] / 2) * W, (box["y"] + box["h"] / 2) * H
    return layer, cx, cy, pt


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "meme"


def cmd_render(args):
    reg = load_registry()
    if args.id not in reg:
        sys.exit(f"unknown template {args.id}; run `list`")
    tpl = reg[args.id]
    src = image_path(tpl)
    if not src.exists():
        print(fetch_one(args.id, tpl), file=sys.stderr)
    if not src.exists():
        sys.exit(f"template image missing: {src}")
    names = {b["name"]: b for b in tpl["boxes"]}
    texts = {}
    for item in args.set or []:
        name, sep, text = item.partition("=")
        if not sep or name not in names:
            sys.exit(f"bad --set {item!r}; boxes are: {', '.join(names)}")
        texts[name] = text.replace("\\n", "\n")
    if not texts:
        sys.exit(f"no text given; boxes are: {', '.join(names)}")
    W, H = dims(src)
    cmd = ["magick", f"{src}[0]", "-background", "none"]
    for name, text in texts.items():
        box = names[name]
        if box.get("bg"):
            x0, y0 = box["x"] * W, box["y"] * H
            cmd += ["-gravity", "northwest", "-fill", box["bg"], "-stroke", "none", "-draw",
                    f"rectangle {x0:.0f},{y0:.0f} {x0 + box['w'] * W:.0f},{y0 + box['h'] * H:.0f}"]
        layer, cx, cy, pt = box_layer(box, text, W, H)
        # Composite each layer centred on its box, so rotated layers stay in place.
        cmd += layer + ["-gravity", "center", "-geometry",
                        f"{cx - W / 2:+.0f}{cy - H / 2:+.0f}", "-compose", "over", "-composite"]
        print(f"{name}: {pt:.0f}pt", file=sys.stderr)
    if args.debug:
        cmd += ["-gravity", "northwest", "-fill", "none", "-stroke", "#ff00ff", "-strokewidth", "2"]
        for b in tpl["boxes"]:
            x0, y0 = b["x"] * W, b["y"] * H
            cmd += ["-draw", f"rectangle {x0:.0f},{y0:.0f} {x0 + b['w'] * W:.0f},{y0 + b['h'] * H:.0f}"]
    out = Path(args.out) if args.out else MEME_HOME / f"{date.today().isoformat()}-{args.id}-{slug(' '.join(texts.values()))}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(cmd + [str(out)], check=True)
    print(out)


def cmd_clip(args):
    p = Path(args.file).resolve()
    script = f'set the clipboard to (read (POSIX file "{p}") as «class PNGf»)'
    subprocess.run(["osascript", "-e", script], check=True)
    print(f"copied {p} to clipboard")


def main():
    ap = argparse.ArgumentParser(prog="meme")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list", help="list templates")
    p.add_argument("query", nargs="?")
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser("fetch", help="download missing template images")
    p.add_argument("ids", nargs="*")
    p.set_defaults(fn=cmd_fetch)
    p = sub.add_parser("add", help="register a new template image")
    p.add_argument("id")
    p.add_argument("image")
    p.add_argument("--name", required=True)
    p.add_argument("--use-when", required=True)
    p.add_argument("--source", help="public URL to re-fetch the image on another machine")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_add)
    p = sub.add_parser("grid", help="write a copy with a 10%% grid for reading box fractions")
    p.add_argument("id", help="template id or image path")
    p.add_argument("out")
    p.set_defaults(fn=cmd_grid)
    p = sub.add_parser("render", help="render a meme")
    p.add_argument("id")
    p.add_argument("--set", action="append", metavar="BOX=TEXT", help="use \\n for a forced line break")
    p.add_argument("-o", "--out")
    p.add_argument("--debug", action="store_true", help="outline every box")
    p.set_defaults(fn=cmd_render)
    p = sub.add_parser("clip", help="copy a PNG to the clipboard")
    p.add_argument("file")
    p.set_defaults(fn=cmd_clip)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
