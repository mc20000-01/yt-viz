# yt-viz

A tmux dashboard for YouTube Music: mpv plays the audio, cava draws a
spectrum, a search pane queues tracks, and a now-playing pane shows the
metadata and controls.

```
┌ SEARCH ──────────────┬ SPECTRUM ─────┐
│                      │  ▁▃▅█▅▃▁      │
├ NOW PLAYING ─────────┤               │
│                      │               │
└──────────────────────┴───────────────┘
```

## Requirements

`mpv` (with `yt-dlp` for the `ytdl://` hook), `cava`, `tmux`, `ytfzf` (with
`fzf` under it), `python3`, `yt-dlp`, and PulseAudio or PipeWire's pulse
compatibility layer.

## The `ytviz_audio` sink

cava needs to see the same stream mpv is playing without also picking up every
other sound on the machine. Both configs therefore point at a dedicated Pulse
null sink named `ytviz_audio`:

- `config/mpv.conf` → `audio-device=pulse/ytviz_audio`
- `config/cava.conf` → `source = ytviz_audio.monitor`

`lib/audio.py ensure [mpv-pid]` creates the null sink on first run and moves
the mpv stream onto it (`cleanup` removes it again). If you already have a sink
with that name, it is reused. You can inspect routing with `pactl list
sink-inputs` — the mpv client should be listed under `ytviz_audio`.

## Install

```sh
./install.sh     # copies bin/lib/config into ~/.local, adds `yt-viz` to PATH
yt-viz           # or `yt-viz --stop` to tear everything down
```

The launcher also (re)writes `~/.config/yt-viz/{mpv.conf,cava.conf}` on start,
so the copies here are the reference defaults — edit the repo ones and install
again if you want to keep changes.

## Layout

```
bin/yt-viz          dashboard launcher: mpv, backend, tmux panes, keybinds
config/mpv.conf     audio-only mpv, Pulse sink ytviz_audio
config/cava.conf    cava reading the ytviz_audio monitor
lib/backend.py      search/queue backend (Rotur + Discord RPC hooks)
lib/panel.py        now-playing pane
lib/audio.py        Pulse sink + stream routing
lib/mpvctl.py       mpv JSON-IPC control (play, next, volume, mute, quit)
lib/search.sh       fzf search/queue pane
lib/ytfzf-player    ytfzf shim used by the search pane
```

## Keys

`C` search · `F6` mute · `F8` previous · `F9` next · `F10`/`F11` volume.

State (socket, pidfiles, resume position) lives in `~/.local/state/yt-viz`.

## Optional integrations

`bin/yt-viz` reads three optional paths if you have them:
`~/.keys/rotur.key`, `~/.keys/discord.client_id` and `~/.keys/dcrpc.asset`.
Without them the dashboard still plays music; the Rotur/Discord features stay
quiet. No credentials are stored in this repo.

## License

MIT — see [LICENSE](LICENSE).
