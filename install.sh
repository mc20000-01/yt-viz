#!/usr/bin/env bash
# Install yt-viz into ~/.local (the paths bin/yt-viz expects).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB="${PREFIX:-$HOME/.local/lib}/yt-viz"
BIN="${PREFIX:-$HOME/.local/bin}"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/yt-viz"

mkdir -p "$LIB" "$BIN" "$CONFIG"

install -m 0755 "$HERE/lib/audio.py" "$HERE/lib/backend.py" "$HERE/lib/panel.py" \
               "$HERE/lib/mpvctl.py" "$HERE/lib/search.sh" "$HERE/lib/ytfzf-player" "$LIB/"
install -m 0755 "$HERE/bin/yt-viz" "$BIN/yt-viz"
install -m 0644 "$HERE/config/mpv.conf" "$HERE/config/cava.conf" "$CONFIG/"

echo "installed yt-viz -> $BIN/yt-viz"
echo "lib             -> $LIB"
echo "config          -> $CONFIG"
echo
echo "make sure the Pulse sink exists and mpv stayed on it:"
echo "  pactl list sinks short | grep ytviz_audio"
