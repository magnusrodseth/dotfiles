#!/usr/bin/python3
"""Set the next image on every desktop and display.

AppleScript only changes the visible desktop once spaces have their own
wallpaper, so this writes the "all spaces" entry in the wallpaper store.
The store is a private macOS file, so an update can break this. The job is set
up by wallpaper-rotate.sh. Every image is shown once before any repeats. The screen saver is untouched.
"""
import copy, datetime, os, pathlib, plistlib, random, subprocess, sys

home = pathlib.Path.home()
images = home / "Pictures/Film Wallpapers"
queue_file = home / ".local/state/wallpaper-rotate/queue"
store = home / "Library/Application Support/com.apple.wallpaper/Store/Index.plist"

queue_file.parent.mkdir(parents=True, exist_ok=True)
queue = queue_file.read_text().splitlines() if queue_file.exists() else []
queue = [q for q in queue if os.path.isfile(q)]
if not queue:
    queue = [str(p) for p in images.glob("*.jpg")]
    random.shuffle(queue)
if not queue:
    sys.exit(f"no images in {images}")
image = pathlib.Path(queue.pop(0))

data = plistlib.loads(store.read_bytes())
now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
config = {"type": "imageFile", "url": {"relative": image.as_uri()}}
desktop = {
    "Content": {
        "Choices": [{
            "Configuration": plistlib.dumps(config, fmt=plistlib.FMT_BINARY),
            "Files": [],
            "Provider": "com.apple.wallpaper.choice.image",
        }],
        "EncodedOptionValues": "$null",
        "Shuffle": "$null",
    },
    "LastSet": now,
    "LastUse": now,
}
for key in ("AllSpacesAndDisplays", "SystemDefault"):
    data[key]["Desktop"] = copy.deepcopy(desktop)
    data[key]["Type"] = "individual"
data["Spaces"] = {}
data["Displays"] = {}

tmp = store.with_suffix(".tmp")
tmp.write_bytes(plistlib.dumps(data, fmt=plistlib.FMT_BINARY))
os.replace(tmp, store)
subprocess.run(["/usr/bin/killall", "WallpaperAgent"], check=True)
queue_file.write_text("".join(q + "\n" for q in queue))
print(f"{datetime.datetime.now():%F %T} {image.name}", flush=True)
