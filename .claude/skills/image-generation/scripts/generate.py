#!/usr/bin/env python3
"""
Generate or edit images via OpenAI GPT Image or Gemini Nano Banana.
Stdlib only. OpenAI needs OPENAI_API_KEY; Gemini uses GEMINI_API_KEY or 1Password.

Examples:
    generate.py "A watercolor fjord at dawn" --size 1024x1024 --quality high
    generate.py "Make the sky a sunset" --edit-image photo.png
    generate.py "Combine these" --edit-image a.png --edit-image b.png --n 2
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import NoReturn

API_BASE = "https://api.openai.com/v1"
GENERATE_URL = f"{API_BASE}/images/generations"
EDIT_URL = f"{API_BASE}/images/edits"
TIMEOUT_SECONDS = 300
DEFAULT_MODEL = "gpt-image-2.6-flare"
GPT_IMAGE_26_MODELS = {
    "gpt-image-2.6-flare",
    "gpt-image-2.6-sunburst",
}
GPT_IMAGE_25_MODELS = {
    "gpt-image-2.5-flare",
    "gpt-image-2.5-sunburst",
}
# Models that accept quality xhigh and max.
EXTENDED_QUALITY_MODELS = GPT_IMAGE_25_MODELS | GPT_IMAGE_26_MODELS
NON_CONFIGURABLE_FIDELITY_MODELS = {"gpt-image-2"}

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_MODELS = {
    "gemini-nano-banana-3",
    "gemini-nano-banana-2.1",
}
GEMINI_IMAGE_SIZES = ["1K", "2K", "4K", "8K"]
GEMINI_ASPECT_RATIOS = [
    "1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1", "4:3",
    "4:5", "5:4", "8:1", "9:16", "16:9", "21:9",
]
GEMINI_OP_ACCOUNT = "my.1password.eu"
GEMINI_OP_REF = "op://Private/Gemini API Key - Image Generation/credential"
MIME_EXT = {"image/png": "png", "image/jpeg": "jpeg", "image/webp": "webp"}


def ssl_context() -> ssl.SSLContext:
    """python.org builds of Python ship without CA roots, so verification
    fails until "Install Certificates.command" is run. Fall back to the macOS
    system bundle when the default store is empty."""
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs() and not os.environ.get("SSL_CERT_FILE"):
        system_bundle = "/etc/ssl/cert.pem"
        if os.path.isfile(system_bundle):
            ctx.load_verify_locations(system_bundle)
    return ctx


def die(msg: str, code: int = 1) -> NoReturn:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def require_api_key() -> str:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        die("OPENAI_API_KEY is not set. Export it in your shell first.")
    return key


def require_gemini_key() -> str:
    """GEMINI_API_KEY wins when set. Otherwise read the key from 1Password
    straight into this process, so it never lands on disk or in a terminal."""
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        return key
    try:
        result = subprocess.run(
            ["op", "read", "--account", GEMINI_OP_ACCOUNT, GEMINI_OP_REF],
            capture_output=True, text=True, timeout=60,
        )
    except FileNotFoundError:
        die("GEMINI_API_KEY is not set and the 1Password CLI (op) is not installed.")
    except subprocess.TimeoutExpired:
        die("op read timed out. Approve the Touch ID prompt and rerun.")
    key = result.stdout.strip()
    if result.returncode != 0 or not key:
        die(f"could not read {GEMINI_OP_REF} from 1Password: {result.stderr.strip()}")
    if key == "PASTE_KEY_HERE":
        die("the 1Password item still holds the placeholder. Paste the real key first.")
    return key


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="generate.py",
        description="OpenAI GPT Image generation and editing.",
    )
    p.add_argument("prompt", help="Text prompt (up to 32,000 chars).")
    p.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        choices=[
            "gpt-image-2.6-flare",
            "gpt-image-2.6-sunburst",
            "gpt-image-2.5-flare",
            "gpt-image-2.5-sunburst",
            "gpt-image-2",
            "gpt-image-1.5",
            "gpt-image-1",
            "gpt-image-1-mini",
            *sorted(GEMINI_MODELS),
        ],
        help="gemini-* models go to the Gemini API; the rest go to OpenAI.",
    )
    p.add_argument("--image-size", default=None, choices=GEMINI_IMAGE_SIZES,
                   help="Gemini only. Output resolution tier (API default 1K). 8K is Nano Banana 3 only.")
    p.add_argument("--aspect-ratio", default=None, choices=GEMINI_ASPECT_RATIOS,
                   help="Gemini only. Default matches the input image, or 1:1.")
    p.add_argument("--thinking", default=None, choices=["minimal", "medium", "high"],
                   help="Gemini only. Reasoning depth (API default medium). Use high for layer decomposition.")
    p.add_argument("--size", default="auto",
                   help="auto | 1024x1024 | 1536x1024 | 1024x1536 | WxH (GPT Image 2+, divisible by 16)")
    p.add_argument(
        "--quality",
        default="auto",
        choices=["auto", "low", "medium", "high", "xhigh", "max"],
        help="xhigh and max require a GPT Image 2.5 or 2.6 model.",
    )
    p.add_argument(
        "--complexity",
        default=None,
        choices=["low", "medium", "high"],
        help="GPT Image 2.6 only. How hard the model reasons about the prompt. "
             "The API uses high when omitted.",
    )
    p.add_argument("--n", type=int, default=1, help="Number of images (1-10).")
    p.add_argument("--format", dest="output_format", default="png",
                   choices=["png", "jpeg", "webp"])
    p.add_argument("--background", default="auto", choices=["auto", "transparent", "opaque"])
    p.add_argument("--compression", type=int, default=None,
                   help="0-100, jpeg/webp only.")
    p.add_argument("--moderation", default="auto", choices=["auto", "low"])
    p.add_argument("--output", default=None,
                   help="Output path. Default: image_<ts>_<i>.<ext> in cwd.")
    p.add_argument("--edit-image", action="append", default=[],
                   help="Path to input image. Repeat up to 16 to enter edit mode.")
    p.add_argument("--mask", default=None,
                   help="PNG mask (transparent = editable). Edit mode only.")
    p.add_argument("--input-fidelity", default=None, choices=["low", "high"],
                   help="Edit mode only. Higher preserves more of the source.")
    return p.parse_args()


def build_output_paths(args: argparse.Namespace) -> list[Path]:
    ext = args.output_format
    if args.output:
        base = Path(args.output).expanduser().resolve()
        if args.n == 1:
            return [base]
        stem, suffix = base.with_suffix(""), base.suffix or f".{ext}"
        return [Path(f"{stem}_{i+1}{suffix}") for i in range(args.n)]
    ts = int(time.time())
    return [Path.cwd() / f"image_{ts}_{i+1}.{ext}" for i in range(args.n)]


def post_json(url: str, api_key: str, payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    return _send(req)


def post_multipart(url: str, api_key: str, fields: list[tuple[str, str]],
                   files: list[tuple[str, Path]]) -> dict:
    boundary = f"----imgen{uuid.uuid4().hex}"
    lines: list[bytes] = []
    for name, value in fields:
        lines.append(f"--{boundary}".encode())
        lines.append(f'Content-Disposition: form-data; name="{name}"'.encode())
        lines.append(b"")
        lines.append(str(value).encode("utf-8"))
    for name, path in files:
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        lines.append(f"--{boundary}".encode())
        lines.append(
            f'Content-Disposition: form-data; name="{name}"; filename="{path.name}"'.encode()
        )
        lines.append(f"Content-Type: {ctype}".encode())
        lines.append(b"")
        lines.append(path.read_bytes())
    lines.append(f"--{boundary}--".encode())
    lines.append(b"")
    body = b"\r\n".join(lines)

    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    return _send(req)


def _send(req: urllib.request.Request, provider: str = "OpenAI") -> dict:
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS, context=ssl_context()) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        die(f"HTTP {e.code} from {provider}: {body}")
    except urllib.error.URLError as e:
        die(f"network error: {e.reason}")
    except TimeoutError:
        die(f"request timed out after {TIMEOUT_SECONDS}s")


def generate(args: argparse.Namespace, api_key: str) -> dict:
    payload: dict = {
        "model": args.model,
        "prompt": args.prompt,
        "n": args.n,
        "size": args.size,
        "quality": args.quality,
        "output_format": args.output_format,
        "background": args.background,
        "moderation": args.moderation,
    }
    if args.complexity:
        payload["complexity"] = args.complexity
    if args.compression is not None:
        payload["output_compression"] = args.compression
    return post_json(GENERATE_URL, api_key, payload)


def edit(args: argparse.Namespace, api_key: str) -> dict:
    images = [Path(p).expanduser().resolve() for p in args.edit_image]
    if len(images) > 16:
        die("max 16 --edit-image files.")
    for p in images:
        if not p.is_file():
            die(f"edit image not found: {p}")

    fields: list[tuple[str, str]] = [
        ("model", args.model),
        ("prompt", args.prompt),
        ("n", str(args.n)),
        ("size", args.size),
        ("quality", args.quality),
        ("output_format", args.output_format),
        ("background", args.background),
        ("moderation", args.moderation),
    ]
    if args.complexity:
        fields.append(("complexity", args.complexity))
    if args.compression is not None:
        fields.append(("output_compression", str(args.compression)))
    if args.input_fidelity:
        # GPT Image 2 always processes image inputs at high fidelity and does
        # not accept a configurable input_fidelity value.
        if args.model in NON_CONFIGURABLE_FIDELITY_MODELS:
            print(
                f"warning: --input-fidelity is not supported by {args.model}; "
                "image inputs already use high fidelity, so the flag is ignored.",
                file=sys.stderr,
            )
        else:
            fields.append(("input_fidelity", args.input_fidelity))

    files: list[tuple[str, Path]] = [("image[]" if len(images) > 1 else "image", p)
                                     for p in images]
    if args.mask:
        mask_path = Path(args.mask).expanduser().resolve()
        if not mask_path.is_file():
            die(f"mask not found: {mask_path}")
        files.append(("mask", mask_path))

    return post_multipart(EDIT_URL, api_key, fields, files)


def gemini_generate(args: argparse.Namespace, api_key: str) -> list[tuple[str, bytes]]:
    """One generateContent call returns one image, so --n loops. Returns
    (mime_type, bytes) for every image part across all calls."""
    parts: list[dict] = [{"text": args.prompt}]
    for raw in args.edit_image:
        path = Path(raw).expanduser().resolve()
        if not path.is_file():
            die(f"edit image not found: {path}")
        mime = mimetypes.guess_type(path.name)[0] or "image/png"
        parts.append({"inlineData": {"mimeType": mime,
                                     "data": base64.b64encode(path.read_bytes()).decode()}})
    image_config: dict = {}
    if args.aspect_ratio:
        image_config["aspectRatio"] = args.aspect_ratio
    if args.image_size:
        image_config["imageSize"] = args.image_size
    payload: dict = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
    }
    if image_config:
        payload["generationConfig"]["imageConfig"] = image_config
    if args.thinking:
        payload["generationConfig"]["thinkingConfig"] = {"thinkingLevel": args.thinking.upper()}

    url = f"{GEMINI_API_BASE}/models/{args.model}:generateContent"
    images: list[tuple[str, bytes]] = []
    for _ in range(args.n):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        )
        response = _send(req, "Gemini")
        found = False
        for cand in response.get("candidates") or []:
            for part in (cand.get("content") or {}).get("parts") or []:
                if part.get("thought"):
                    continue
                inline = part.get("inlineData")
                if inline and inline.get("data"):
                    images.append((inline.get("mimeType", "image/png"),
                                   base64.b64decode(inline["data"])))
                    found = True
                elif part.get("text"):
                    print(f"model text: {part['text'].strip()}", file=sys.stderr)
        if not found:
            die(f"no image returned. raw response: {json.dumps(response)[:600]}")
    return images


def save_gemini_results(images: list[tuple[str, bytes]], args: argparse.Namespace) -> list[Path]:
    """Gemini picks the format, so the extension follows each part's MIME type.
    Several parts per call (for example layers) get their own numbered files."""
    if args.output:
        base = Path(args.output).expanduser().resolve().with_suffix("")
    else:
        base = Path.cwd() / f"image_{int(time.time())}"
    written: list[Path] = []
    for i, (mime, data) in enumerate(images):
        ext = MIME_EXT.get(mime, "png")
        path = Path(f"{base}.{ext}") if len(images) == 1 and args.output else Path(f"{base}_{i+1}.{ext}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        written.append(path)
    return written


def save_results(response: dict, out_paths: list[Path]) -> list[Path]:
    data = response.get("data") or []
    if not data:
        die(f"no images returned. raw response: {json.dumps(response)[:400]}")
    if len(data) != len(out_paths):
        out_paths = out_paths[: len(data)]

    written: list[Path] = []
    for item, path in zip(data, out_paths):
        b64 = item.get("b64_json")
        if not b64:
            die(f"response missing b64_json: {json.dumps(item)[:200]}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(b64))
        written.append(path)
    return written


def main() -> None:
    args = parse_args()
    if not (1 <= args.n <= 10):
        die("--n must be between 1 and 10.")

    if args.model in GEMINI_MODELS:
        openai_only = {
            "--size": args.size != "auto", "--quality": args.quality != "auto",
            "--complexity": args.complexity, "--background": args.background != "auto",
            "--compression": args.compression is not None, "--mask": args.mask,
            "--input-fidelity": args.input_fidelity, "--moderation": args.moderation != "auto",
            "--format": args.output_format != "png",
        }
        bad = [flag for flag, used in openai_only.items() if used]
        if bad:
            die(f"OpenAI-only flags used with a Gemini model: {', '.join(bad)}. Use --image-size and --aspect-ratio for Gemini.")
        if len(args.edit_image) > 14:
            die("Gemini accepts at most 14 reference images.")
        if args.image_size == "8K" and args.model != "gemini-nano-banana-3":
            die("--image-size 8K requires gemini-nano-banana-3.")
        images = gemini_generate(args, require_gemini_key())
        for p in save_gemini_results(images, args):
            print(p)
        return

    if args.image_size or args.aspect_ratio or args.thinking:
        die("--image-size, --aspect-ratio and --thinking apply to Gemini models only.")
    if args.quality in {"xhigh", "max"} and args.model not in EXTENDED_QUALITY_MODELS:
        die("--quality xhigh and max require a GPT Image 2.5 or 2.6 model.")
    if args.complexity and args.model not in GPT_IMAGE_26_MODELS:
        die("--complexity requires gpt-image-2.6-flare or gpt-image-2.6-sunburst.")
    if args.background == "transparent" and args.output_format == "jpeg":
        die("transparent background requires png or webp output.")

    api_key = require_api_key()
    out_paths = build_output_paths(args)

    if args.edit_image:
        response = edit(args, api_key)
    else:
        if args.mask or args.input_fidelity:
            die("--mask and --input-fidelity require --edit-image.")
        response = generate(args, api_key)

    written = save_results(response, out_paths)
    for p in written:
        print(p)


if __name__ == "__main__":
    main()
