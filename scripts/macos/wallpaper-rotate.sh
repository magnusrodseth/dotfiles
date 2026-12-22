#!/usr/bin/env bash
#
# Rotate the desktop picture through ~/Pictures/Film Wallpapers with launchd.
#
#   install   restore the album from iCloud if it is missing, link the script
#             into ~/.local/bin, write the LaunchAgent and load it
#   status    read-only: exit 0 when all of that is in place, 1 on drift,
#             2 when there is no album to rotate
#
# The images are film stills, so they are never committed: this repo is public.
# The plist needs absolute paths, so it is generated here and gitignored.

set -uo pipefail

LABEL="com.magnusrodseth.wallpaper-rotate"
ALBUM="$HOME/Pictures/Film Wallpapers"
BACKUP="$HOME/Library/Mobile Documents/com~apple~CloudDocs/Film Wallpapers/Bilder"
SOURCE="$HOME/dotfiles/scripts/macos/rotate-wallpaper.py"
BIN="$HOME/.local/bin/rotate-wallpaper"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/wallpaper-rotate.log"
SERVICE="gui/$(id -u)/$LABEL"
HOURS="8 11 14"

render_plist() {
  local day hour
  cat <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>$LABEL</string>
	<key>ProgramArguments</key>
	<array>
		<string>/usr/bin/python3</string>
		<string>$BIN</string>
	</array>
	<key>StandardErrorPath</key>
	<string>$LOG</string>
	<key>StandardOutPath</key>
	<string>$LOG</string>
	<key>StartCalendarInterval</key>
	<array>
XML
  for day in 1 2 3 4 5; do
    for hour in $HOURS; do
      printf '\t\t<dict><key>Weekday</key><integer>%s</integer><key>Hour</key><integer>%s</integer><key>Minute</key><integer>0</integer></dict>\n' "$day" "$hour"
    done
  done
  printf '\t</array>\n</dict>\n</plist>\n'
}

has_images() { compgen -G "$1/*.jpg" >/dev/null; }
is_loaded()  { launchctl print "$SERVICE" >/dev/null 2>&1; }

status() {
  local rc=0
  has_images "$ALBUM" || { echo "no images in $ALBUM"; return 2; }
  [ "$(readlink "$BIN" 2>/dev/null)" = "$SOURCE" ] || { echo "$BIN does not link to $SOURCE"; rc=1; }
  [ "$(render_plist)" = "$(cat "$PLIST" 2>/dev/null)" ] || { echo "$PLIST is missing or out of date"; rc=1; }
  is_loaded || { echo "$LABEL is not loaded"; rc=1; }
  return $rc
}

install() {
  if ! has_images "$ALBUM"; then
    if ! has_images "$BACKUP"; then
      echo "No album in $ALBUM and no iCloud copy yet; skipped. Re-run when iCloud Drive has synced."
      return 0
    fi
    mkdir -p "$ALBUM" && rsync -a "$BACKUP/" "$ALBUM/" || return 1
  fi
  mkdir -p "$(dirname "$BIN")" "$(dirname "$PLIST")" "$(dirname "$LOG")" || return 1
  ln -sf "$SOURCE" "$BIN" || return 1
  status >/dev/null && { echo "already set up"; return 0; }

  render_plist >"$PLIST" && plutil -lint -s "$PLIST" || return 1
  if is_loaded; then
    launchctl bootout "$SERVICE" || return 1
    # bootout returns before launchd has let go of the label.
    local tries=0
    while is_loaded && [ "$tries" -lt 20 ]; do sleep 0.25; tries=$((tries + 1)); done
  fi
  launchctl bootstrap "gui/$(id -u)" "$PLIST" || return 1
  status
}

case "${1:-}" in
  install) install ;;
  status)  status ;;
  *) echo "usage: $(basename "$0") install|status" >&2; exit 64 ;;
esac
