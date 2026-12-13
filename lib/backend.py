#!/usr/bin/env python3

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path


BASE = Path(
    os.environ["YTVIZ_STATE_DIR"]
)

SOCKET = Path(
    os.environ["YTVIZ_MPV_SOCKET"]
)

STATE_FILE = (
    BASE / "presence-state.json"
)

META_FILE = (
    BASE / "track-meta.json"
)

RESUME_FILE = (
    BASE / "resume.json"
)

URL_FILE = (
    BASE / "current-url"
)

ROTUR_STATUS = (
    BASE / "rotur-status.json"
)

DISCORD_STATUS = (
    BASE / "discord-status.json"
)

ROTUR_KEY = Path(
    os.environ.get(
        "YTVIZ_ROTUR_KEY",
        "",
    )
)

DISCORD_CLIENT = Path(
    os.environ.get(
        "YTVIZ_DISCORD_CLIENT_FILE",
        "",
    )
)

DISCORD_ASSET = Path(
    os.environ.get(
        "YTVIZ_DISCORD_ASSET_FILE",
        "",
    )
)


ROTUR_URL = (
    "wss://api.rotur.dev/v2/status/ws"
)

ROTUR_ID = "yt-viz"


# ============================================================================
# FILE HELPERS
# ============================================================================

def read_json(
    path: Path,
) -> dict:

    try:

        return json.loads(
            path.read_text(
                errors="replace"
            )
        )

    except (
        OSError,
        ValueError,
        json.JSONDecodeError,
    ):

        return {}


def write_json(
    path: Path,
    value: dict,
) -> None:

    BASE.mkdir(
        parents=True,
        exist_ok=True,
    )


    temporary = Path(
        str(path)
        + ".tmp"
    )


    try:

        temporary.write_text(
            json.dumps(
                value,
                ensure_ascii=False,
            )
        )

        temporary.replace(
            path
        )

    except OSError:

        pass


# ============================================================================
# MPV IPC
# ============================================================================

def mpv_property(
    name: str,
):
    if not SOCKET.exists():

        return None


    payload = (
        json.dumps(
            {
                "command": [
                    "get_property",
                    name,
                ],
            }
        )
        + "\n"
    )


    try:

        with socket.socket(
            socket.AF_UNIX,
            socket.SOCK_STREAM,
        ) as sock:

            sock.settimeout(
                0.4
            )

            sock.connect(
                str(SOCKET)
            )

            sock.sendall(
                payload.encode()
            )

            data = sock.recv(
                16384
            )


        result = json.loads(
            data.decode(
                "utf-8",
                "replace",
            )
        )


        if result.get(
            "error"
        ) != "success":

            return None


        return result.get(
            "data"
        )


    except (
        OSError,
        ValueError,
        json.JSONDecodeError,
    ):

        return None


# ============================================================================
# METADATA
# ============================================================================

def fetch_metadata(
    url: str,
) -> None:

    raw_file = (
        BASE / "metadata.raw.json"
    )


    try:

        result = subprocess.run(
            [
                "yt-dlp",

                "--quiet",
                "--no-warnings",

                "--ignore-errors",

                "--no-playlist",

                "--skip-download",

                "--dump-single-json",

                "--",

                url,
            ],

            stdout=subprocess.PIPE,

            stderr=subprocess.DEVNULL,

            text=True,

            timeout=30,

            check=False,
        )


        if not result.stdout.strip():

            return


        data = json.loads(
            result.stdout
        )


        metadata = {

            "title":
                (
                    data.get("title")
                    or
                    data.get("fulltitle")
                    or
                    "YouTube"
                ),

            "artist":
                (
                    data.get("artist")
                    or
                    data.get("uploader")
                    or
                    data.get("channel")
                ),

            "album":
                data.get("album"),

            "thumbnail":
                data.get("thumbnail"),

            "url":
                (
                    data.get("webpage_url")
                    or
                    data.get("original_url")
                    or
                    url
                ),
        }


        write_json(
            META_FILE,
            metadata,
        )


        thumbnail = metadata.get(
            "thumbnail"
        )


        if thumbnail:

            threading.Thread(
                target=fetch_cover,
                args=(thumbnail,),
                daemon=True,
            ).start()


    except (
        OSError,
        ValueError,
        json.JSONDecodeError,
        subprocess.TimeoutExpired,
    ):

        pass


def fetch_cover(
    thumbnail: str,
) -> None:

    raw = (
        BASE / "cover.tmp"
    )

    final = (
        BASE / "cover.png"
    )

    try:

        download = subprocess.run(
            [
                "curl",

                "--fail",
                "--silent",
                "--show-error",

                "--location",

                "--max-time",
                "15",

                "--output",
                str(raw),

                "--",
                thumbnail,
            ],

            stdout=subprocess.DEVNULL,

            stderr=subprocess.DEVNULL,

            timeout=20,

            check=False,
        )


        if (
            download.returncode != 0
            or not raw.exists()
        ):

            return


        converted = subprocess.run(
            [
                "magick",

                str(raw),

                "-auto-orient",

                "-resize",
                "1000x1000^",

                "-gravity",
                "center",

                "-extent",
                "1000x1000",

                str(final) + ".tmp",
            ],

            stdout=subprocess.DEVNULL,

            stderr=subprocess.DEVNULL,

            timeout=20,

            check=False,
        )


        if (
            converted.returncode == 0
            and Path(
                str(final)
                + ".tmp"
            ).exists()
        ):

            Path(
                str(final)
                + ".tmp"
            ).replace(
                final
            )


    except (
        OSError,
        subprocess.TimeoutExpired,
    ):

        pass


    finally:

        try:

            raw.unlink(
                missing_ok=True
            )

        except OSError:

            pass


# ============================================================================
# STATE
# ============================================================================

def build_state() -> dict:

    meta = read_json(
        META_FILE
    )


    title = mpv_property(
        "media-title"
    )

    idle = mpv_property(
        "idle-active"
    )

    paused = mpv_property(
        "pause"
    )

    position = mpv_property(
        "time-pos"
    )

    duration = mpv_property(
        "duration"
    )


    active = bool(
        title
        and not idle
    )


    now_ms = int(
        time.time()
        * 1000
    )


    if not active:

        return {
            "active": False,
            "updated_ms": now_ms,
        }


    try:

        position_f = float(
            position
        )

    except (
        TypeError,
        ValueError,
    ):

        position_f = 0.0


    try:

        duration_f = float(
            duration
        )

    except (
        TypeError,
        ValueError,
    ):

        duration_f = 0.0


    start_ms = (
        int(
            now_ms
            - position_f * 1000
        )
    )


    end_ms = None


    if (
        duration_f > 0
        and not paused
    ):

        end_ms = (
            start_ms
            + int(
                duration_f * 1000
            )
        )


    return {

        "active":
            True,

        "title":
            str(
                meta.get(
                    "title"
                )
                or title
            ),

        "artist":
            meta.get(
                "artist"
            ),

        "album":
            meta.get(
                "album"
            ),

        "thumbnail":
            meta.get(
                "thumbnail"
            ),

        "url":
            meta.get(
                "url"
            ),

        "position":
            position_f,

        "duration":
            duration_f,

        "paused":
            bool(paused),

        "start_ms":
            start_ms,

        "end_ms":
            end_ms,

        "volume":
            mpv_property(
                "volume"
            ),

        "mute":
            bool(
                mpv_property(
                    "mute"
                )
            ),

        "queue_pos":
            mpv_property(
                "playlist-pos"
            ),

        "queue_count":
            mpv_property(
                "playlist-count"
            ),

        "codec":
            mpv_property(
                "audio-codec"
            ),

        "sample_rate":
            mpv_property(
                "audio-samplerate"
            ),

        "updated_ms":
            now_ms,
    }


# ============================================================================
# ROTUR
# ============================================================================

def make_rotur_activity(
    state: dict,
) -> dict:

    media = {

        "title":
            str(
                state.get(
                    "title",
                    "YouTube",
                )
            ),
    }


    if state.get(
        "artist"
    ):

        media["artist"] = str(
            state["artist"]
        )


    if state.get(
        "album"
    ):

        media["album"] = str(
            state["album"]
        )


    activity = {

        "cmd":
            "add_activity",

        "id":
            ROTUR_ID,

        "title":
            "Listening to YouTube",

        "application": {
            "name":
                "YT•VIZ",
        },

        "status": (
            "Paused"
            if state.get(
                "paused"
            )
            else
            "Playing"
        ),

        "media":
            media,
    }


    if state.get(
        "thumbnail"
    ):

        activity[
            "image"
        ] = str(
            state["thumbnail"]
        )


    if state.get(
        "url"
    ):

        activity[
            "url"
        ] = str(
            state["url"]
        )


    if (
        not state.get(
            "paused"
        )
        and state.get(
            "start_ms"
        )
    ):

        activity[
            "start_time"
        ] = int(
            state["start_ms"]
        )


        if state.get(
            "end_ms"
        ):

            activity[
                "media"
            ][
                "end"
            ] = int(
                state["end_ms"]
            )


    return activity


def rotur_worker() -> None:

    try:

        import websockets


    except ImportError:

        write_json(
            ROTUR_STATUS,
            {
                "enabled": False,
                "connected": False,
                "message":
                    "websockets missing",
            },
        )

        return


    try:

        key = (
            ROTUR_KEY
            .read_text(
                errors="strict"
            )
            .strip()
        )

    except OSError:

        return


    if not key:

        return


    async def worker():

        delay = 2.0


        while True:

            try:

                write_json(
                    ROTUR_STATUS,
                    {
                        "enabled":
                            True,

                        "connected":
                            False,

                        "message":
                            "connecting",
                    },
                )


                async with websockets.connect(
                    ROTUR_URL,

                    ping_interval=20,

                    ping_timeout=20,

                    close_timeout=5,
                ) as ws:

                    await ws.send(
                        json.dumps(
                            {
                                "cmd":
                                    "auth",

                                "key":
                                    key,
                            }
                        )
                    )


                    reply = json.loads(
                        await asyncio.wait_for(
                            ws.recv(),
                            timeout=10,
                        )
                    )


                    if reply.get(
                        "cmd"
                    ) != "ready":

                        raise RuntimeError(
                            str(reply)
                        )


                    write_json(
                        ROTUR_STATUS,
                        {
                            "enabled":
                                True,

                            "connected":
                                True,

                            "message":
                                "connected",
                        },
                    )


                    previous = None


                    while True:

                        state = read_json(
                            STATE_FILE
                        )


                        if not state.get(
                            "active"
                        ):

                            await asyncio.sleep(
                                1
                            )

                            continue


                        position = state.get(
                            "position"
                        )


                        try:

                            bucket = int(
                                float(position)
                                / 5
                            )

                        except (
                            ValueError,
                            TypeError,
                        ):

                            bucket = 0


                        signature = (
                            state.get("title"),
                            state.get("artist"),
                            state.get("album"),
                            state.get("thumbnail"),
                            state.get("url"),
                            bool(
                                state.get(
                                    "paused"
                                )
                            ),
                            bucket,
                        )


                        if (
                            signature
                            != previous
                        ):

                            await ws.send(
                                json.dumps(
                                    make_rotur_activity(
                                        state
                                    ),
                                    ensure_ascii=False,
                                )
                            )


                            previous = signature


                        await asyncio.sleep(
                            1
                        )


            except Exception as exc:

                write_json(
                    ROTUR_STATUS,
                    {
                        "enabled":
                            True,

                        "connected":
                            False,

                        "message":
                            (
                                "reconnecting: "
                                + type(exc).__name__
                            ),
                    },
                )


                await asyncio.sleep(
                    delay
                )


                delay = min(
                    30,
                    delay * 1.5,
                )


    asyncio.run(
        worker()
    )


# ============================================================================
# DISCORD
# ============================================================================

def discord_worker() -> None:

    try:

        from pypresence import Presence
        from pypresence.types import ActivityType


    except ImportError:

        write_json(
            DISCORD_STATUS,
            {
                "enabled": False,
                "connected": False,
                "message":
                    "pypresence missing",
            },
        )

        return


    if (
        not DISCORD_CLIENT.exists()
    ):

        write_json(
            DISCORD_STATUS,
            {
                "enabled": False,
                "connected": False,
                "message":
                    "client id missing",
            },
        )

        return


    client_id = (
        DISCORD_CLIENT
        .read_text(
            errors="replace"
        )
        .strip()
    )


    if not client_id:

        return


    asset = None


    if DISCORD_ASSET.exists():

        asset = (
            DISCORD_ASSET
            .read_text(
                errors="replace"
            )
            .strip()
            or None
        )


    rpc = None

    previous = None

    next_refresh = 0.0


    while True:

        try:

            if rpc is None:

                write_json(
                    DISCORD_STATUS,
                    {
                        "enabled":
                            True,

                        "connected":
                            False,

                        "message":
                            "connecting",
                    },
                )


                rpc = Presence(
                    client_id
                )


                rpc.connect()


                write_json(
                    DISCORD_STATUS,
                    {
                        "enabled":
                            True,

                        "connected":
                            True,

                        "message":
                            "connected",
                    },
                )


                previous = None

                next_refresh = 0.0


            state = read_json(
                STATE_FILE
            )


            if not state.get(
                "active"
            ):

                if previous is not None:

                    try:

                        rpc.clear()

                    except Exception:

                        pass


                    previous = None


                time.sleep(
                    1
                )

                continue


            position = state.get(
                "position"
            )


            try:

                bucket = int(
                    float(position)
                    / 10
                )

            except (
                ValueError,
                TypeError,
            ):

                bucket = 0


            signature = (
                state.get("title"),
                state.get("artist"),
                state.get("album"),
                state.get("url"),
                state.get("thumbnail"),
                bool(
                    state.get(
                        "paused"
                    )
                ),
                bucket,
            )


            now = time.monotonic()


            if (
                signature != previous
                or now >= next_refresh
            ):

                kwargs = {

                    "activity_type":
                        ActivityType.LISTENING,

                    "name":
                        "YT•VIZ",

                    "details":
                        str(
                            state.get(
                                "title",
                                "YouTube",
                            )
                        ),

                    "state":
                        (
                            "By "
                            + str(
                                state.get(
                                    "artist"
                                )
                                or "YouTube"
                            )
                        ),
                }


                if (
                    not state.get(
                        "paused"
                    )
                    and state.get(
                        "start_ms"
                    )
                ):

                    kwargs[
                        "start"
                    ] = int(
                        state["start_ms"]
                    )


                    if state.get(
                        "end_ms"
                    ):

                        kwargs[
                            "end"
                        ] = int(
                            state["end_ms"]
                        )


                youtube_url = state.get(
                    "url"
                )


                thumbnail = state.get(
                    "thumbnail"
                )


                # ------------------------------------------------------------
                # IMAGE STRATEGY
                #
                # 1. Try current YouTube thumbnail URL.
                # 2. If that fails, try configured Discord asset.
                # 3. If neither works, send no image.
                #
                # This prevents the bogus "?" asset from being used.
                # ------------------------------------------------------------

                image_kwargs = dict(
                    kwargs
                )


                if thumbnail:

                    image_kwargs[
                        "large_image"
                    ] = str(
                        thumbnail
                    )


                    image_kwargs[
                        "large_text"
                    ] = str(
                        state.get(
                            "title",
                            "YT•VIZ",
                        )
                    )


                if youtube_url:

                    image_kwargs[
                        "large_url"
                    ] = str(
                        youtube_url
                    )


                    image_kwargs[
                        "buttons"
                    ] = [
                        {
                            "label":
                                "Open YouTube",

                            "url":
                                str(
                                    youtube_url
                                ),
                        }
                    ]


                try:

                    rpc.update(
                        **image_kwargs
                    )


                except Exception:

                    # --------------------------------------------------------
                    # Try the uploaded app asset.
                    # --------------------------------------------------------

                    fallback = dict(
                        kwargs
                    )


                    if asset:

                        fallback[
                            "large_image"
                        ] = asset

                        fallback[
                            "large_text"
                        ] = str(
                            state.get(
                                "title",
                                "YT•VIZ",
                            )
                        )


                    if youtube_url:

                        fallback[
                            "large_url"
                        ] = str(
                            youtube_url
                        )


                        fallback[
                            "buttons"
                        ] = [
                            {
                                "label":
                                    "Open YouTube",

                                "url":
                                    str(
                                        youtube_url
                                    ),
                            }
                        ]


                    try:

                        rpc.update(
                            **fallback
                        )

                    except Exception:

                        # ----------------------------------------------------
                        # Absolute fallback: plain activity.
                        # No question-mark image.
                        # ----------------------------------------------------

                        try:

                            rpc.update(
                                **kwargs
                            )

                        except Exception:

                            raise


                previous = signature

                next_refresh = (
                    now + 15
                )


            time.sleep(
                1
            )


        except Exception as exc:

            write_json(
                DISCORD_STATUS,
                {
                    "enabled":
                        True,

                    "connected":
                        False,

                    "message":
                        (
                            "reconnecting: "
                            + type(exc).__name__
                        ),
                },
            )


            if rpc is not None:

                try:

                    rpc.close()

                except Exception:

                    pass


            rpc = None

            time.sleep(
                3
            )


# ============================================================================
# MAIN BACKEND
# ============================================================================

def main() -> None:

    BASE.mkdir(
        parents=True,
        exist_ok=True,
    )


    threading.Thread(
        target=rotur_worker,
        daemon=True,
    ).start()


    threading.Thread(
        target=discord_worker,
        daemon=True,
    ).start()


    last_media_url = None


    while True:

        state = build_state()


        write_json(
            STATE_FILE,
            state,
        )


        # ================================================================
        # PERSIST RESUME DATA
        # ================================================================

        if state.get(
            "active"
        ):

            url = state.get(
                "url"
            )


            if url:

                write_json(
                    RESUME_FILE,
                    {
                        "active":
                            True,

                        "url":
                            url,

                        "position":
                            state.get(
                                "position",
                                0,
                            ),

                        "title":
                            state.get(
                                "title"
                            ),

                        "updated_ms":
                            int(
                                time.time()
                                * 1000
                            ),
                    },
                )


        # ================================================================
        # DETECT TRACK CHANGES DIRECTLY FROM MPV
        # ================================================================

        media_url = mpv_property(
            "path"
        )


        if (
            isinstance(
                media_url,
                str,
            )
            and media_url.startswith(
                "http"
            )
            and media_url
            != last_media_url
        ):

            last_media_url = media_url


            try:

                URL_FILE.write_text(
                    media_url
                )

            except OSError:

                pass


            # ------------------------------------------------------------
            # Clear old metadata immediately so the panel doesn't show
            # the previous song's cover for the new one.
            # ------------------------------------------------------------

            write_json(
                META_FILE,
                {
                    "title":
                        str(
                            mpv_property(
                                "media-title"
                            )
                            or "YouTube"
                        ),

                    "artist":
                        None,

                    "album":
                        None,

                    "thumbnail":
                        None,

                    "url":
                        media_url,
                },
            )


            threading.Thread(
                target=fetch_metadata,
                args=(media_url,),
                daemon=True,
            ).start()


        time.sleep(
            0.5
        )


if __name__ == "__main__":

    main()
