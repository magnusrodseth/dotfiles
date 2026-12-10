# /// script
# requires-python = ">=3.10"
# dependencies = ["kokoro-onnx==0.6.1", "soundfile==0.14.0"]
# ///
"""Add a spoken English voice track to a captioned evidence video.

Usage:
  uv run narrate.py VIDEO CAPTIONS.json -o OUT.mp4 [--voice af_heart] [--engine kokoro|say]

CAPTIONS.json is the sidecar: [{"start": s, "end": s, "text": "...", "speech": "..."?}].
Each cue's `speech` (or `text`) is spoken at its `start`. Exits 1 when a clip
cannot fit its window even at the fastest rate; shorten that cue's `speech`.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

MODEL_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILES = {
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
KOKORO_SPEEDS = (1.0, 1.1, 1.2, 1.3)
SAY_VOICE = "Samantha"
SAY_RATES = (180, 200, 220, 240)
MARGIN = 0.2


def cache_dir() -> Path:
    root = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return root / "evidence-tts" / "kokoro-v1.0"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_model() -> Path:
    d = cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    for name, digest in MODEL_FILES.items():
        dest = d / name
        if dest.exists() and sha256(dest) == digest:
            continue
        print(f"downloading {name} to {d}", file=sys.stderr)
        tmp = dest.with_suffix(dest.suffix + ".part")
        urllib.request.urlretrieve(MODEL_BASE + name, tmp)
        if sha256(tmp) != digest:
            tmp.unlink()
            raise RuntimeError(f"{name}: sha256 mismatch")
        tmp.replace(dest)
    return d


def duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    )
    return float(out)


def kokoro_synth(voice: str):
    import soundfile as sf
    from kokoro_onnx import Kokoro

    d = ensure_model()
    k = Kokoro(str(d / "kokoro-v1.0.onnx"), str(d / "voices-v1.0.bin"))
    if voice not in k.get_voices():
        raise ValueError(f"unknown Kokoro voice {voice!r}")

    def synth(text: str, window: float, out: Path):
        for speed in KOKORO_SPEEDS:
            audio, sr = k.create(text, voice=voice, speed=speed, lang="en-us")
            if len(audio) / sr <= window - MARGIN:
                break
        sf.write(out, audio, sr)
        return f"speed {speed}", len(audio) / sr

    return synth, ".wav"


def say_synth():
    if not shutil.which("say"):
        raise RuntimeError("macOS say not found")

    def synth(text: str, window: float, out: Path):
        for rate in SAY_RATES:
            subprocess.run(["say", "-v", SAY_VOICE, "-r", str(rate), "-o", str(out), "--", text], check=True)
            d = duration(out)
            if d <= window - MARGIN:
                break
        return f"rate {rate}", d

    return synth, ".aiff"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", type=Path)
    p.add_argument("captions", type=Path)
    p.add_argument("-o", "--output", type=Path, required=True)
    p.add_argument("--voice", default="af_heart", help="Kokoro voice (default af_heart)")
    p.add_argument("--engine", choices=("kokoro", "say"), default="kokoro")
    a = p.parse_args()

    cues = json.loads(a.captions.read_text())
    if not cues:
        print(f"{a.captions} has no cues", file=sys.stderr)
        return 1
    engine = a.engine
    try:
        synth, ext = kokoro_synth(a.voice) if engine == "kokoro" else say_synth()
    except Exception as e:
        if engine != "kokoro":
            raise
        print(f"kokoro unavailable ({e}); falling back to say -v {SAY_VOICE}", file=sys.stderr)
        engine = "say"
        synth, ext = say_synth()

    overflow = []
    with tempfile.TemporaryDirectory() as tmp:
        inputs, filters = [], []
        for i, cue in enumerate(cues, 1):
            text = cue.get("speech") or cue["text"]
            window = cue["end"] - cue["start"]
            clip = Path(tmp) / f"line-{i:02}{ext}"
            setting, d = synth(text, window, clip)
            fits = d <= window - MARGIN
            print(f"{i:02} {engine} {setting} clip {d:.2f}s window {window:.2f}s {'ok' if fits else 'TOO LONG'}")
            if not fits:
                overflow.append(i)
            inputs += ["-i", str(clip)]
            filters.append(f"[{i}]adelay={int(cue['start'] * 1000)}:all=1[a{i}]")
        labels = "".join(f"[a{i}]" for i in range(1, len(cues) + 1))
        graph = ";".join(filters) + f";{labels}amix=inputs={len(cues)}:normalize=0,apad[a]"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(a.video), *inputs, "-filter_complex", graph,
             "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-shortest", str(a.output)],
            check=True,
        )
    print(f"wrote {a.output}")
    if overflow:
        print(f"cues {overflow} overlap the next caption; shorten their `speech` text", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
