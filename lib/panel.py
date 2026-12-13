#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path


BASE = Path(
    os.environ["YTVIZ_STATE_DIR"]
)

STATE = (
    BASE / "presence-state.json"
)

ROTUR = (
    BASE / "rotur-status.json"
)

DISCORD = (
    BASE / "discord-status.json"
)

COVER = (
    BASE / "cover.png"
)

SOCKET = Path(
    os.environ["YTVIZ_MPV_SOCKET"]
)


HOME = "\033[H"
EOL = "\033[2K"
ERASE = "\033[J"

PURPLE = "\033[1;35m"
WHITE = "\033[1;37m"
DIM = "\033[2m"
GREEN = "\033[1;32m"
YELLOW = "\033[1;33m"
RESET = "\033[0m"


last_cover_key = None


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


def mpv(
    name: str,
):
    if not SOCKET.exists():

        return None


    request = (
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
                0.25
            )

            sock.connect(
                str(SOCKET)
            )

            sock.sendall(
                request.encode()
            )

            response = sock.recv(
                8192
            )


        result = json.loads(
            response.decode(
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


    except Exception:

        return None


def trunc(
    value,
    width: int,
) -> str:

    text = (
        ""
        if value is None
        else str(value)
    )


    if len(text) <= width:

        return text


    if width <= 1:

        return text[:width]


    return (
        text[:width - 1]
        + "…"
    )


def fmt_time(
    value,
) -> str:

    if value is None:

        return "--:--"


    try:

        total = max(
            0,
            int(
                float(value)
                + 0.5
            ),
        )

    except (
        ValueError,
        TypeError,
    ):

        return "--:--"


    hours, remainder = divmod(
        total,
        3600,
    )


    minutes, seconds = divmod(
        remainder,
        60,
    )


    if hours:

        return (
            f"{hours}:"
            f"{minutes:02d}:"
            f"{seconds:02d}"
        )


    return (
        f"{minutes:02d}:"
        f"{seconds:02d}"
    )


def progress(
    position,
    duration,
    width: int,
) -> str:

    try:

        ratio = (
            float(position)
            / float(duration)
        )

    except (
        ValueError,
        TypeError,
        ZeroDivisionError,
    ):

        ratio = 0.0


    ratio = max(
        0,
        min(
            1,
            ratio,
        ),
    )


    marker = int(
        ratio
        * (width - 1)
    )


    return (
        "━" * marker
        + "●"
        + "─" * (
            width
            - marker
            - 1
        )
    )


def render_cover(
    columns: int,
    rows: int,
) -> int:

    global last_cover_key


    if not COVER.exists():

        return 0


    # ------------------------------------------------------------
    # Lower-left pane is normally ~24-30 rows high.
    # Keep the art responsive but bounded.
    # ------------------------------------------------------------

    image_width = min(
        14,
        max(
            9,
            columns // 4,
        ),
    )


    image_height = min(
        9,
        max(
            6,
            rows // 3,
        ),
    )


    try:

        mtime = (
            COVER.stat()
            .st_mtime_ns
        )

    except OSError:

        return 0


    key = (
        mtime,
        columns,
        rows,
        image_width,
        image_height,
    )


    if (
        key == last_cover_key
    ):

        return image_height


    # ------------------------------------------------------------
    # Place the cursor at the image origin.
    # Chafa calculates the Kitty image encoding and sizing.
    # ------------------------------------------------------------

    sys.stdout.write(
        "\033[3;2H"
    )

    sys.stdout.flush()


    try:

        result = subprocess.run(
            [
                "chafa",

                "--format=kitty",

                "--passthrough=tmux",

                "--size",
                f"{image_width}x{image_height}",

                "--polite=on",

                str(COVER),
            ],

            stdin=subprocess.DEVNULL,

            stdout=subprocess.PIPE,

            stderr=subprocess.DEVNULL,

            timeout=10,

            check=False,
        )


        if result.returncode == 0:

            sys.stdout.buffer.write(
                result.stdout
            )

            sys.stdout.flush()

            last_cover_key = key

            return image_height


    except (
        OSError,
        subprocess.TimeoutExpired,
    ):

        pass


    # ------------------------------------------------------------
    # FALLBACK:
    #
    # Plain colored ANSI image.
    #
    # This still guarantees that cover art is visible even if Kitty
    # graphics passthrough is unavailable.
    # ------------------------------------------------------------

    try:

        result = subprocess.run(
            [
                "chafa",

                "--format=symbols",

                "--colors=256",

                "--size",
                f"{image_width}x{image_height}",

                "--polite=on",

                str(COVER),
            ],

            stdin=subprocess.DEVNULL,

            stdout=subprocess.PIPE,

            stderr=subprocess.DEVNULL,

            timeout=10,

            check=False,
        )


        if result.returncode == 0:

            sys.stdout.buffer.write(
                result.stdout
            )

            sys.stdout.flush()

            last_cover_key = key

            return image_height


    except (
        OSError,
        subprocess.TimeoutExpired,
    ):

        pass


    return 0


def status_dot(
    value: dict,
) -> str:

    if value.get(
        "connected"
    ):

        return (
            f"{GREEN}●{RESET}"
        )


    if value.get(
        "enabled"
    ):

        return (
            f"{YELLOW}○{RESET}"
        )


    return (
        f"{DIM}○{RESET}"
    )


def main() -> None:

    global last_cover_key


    print(
        "\033[?25l",
        end="",
        flush=True,
    )


    try:

        while True:

            size = shutil.get_terminal_size(
                (64, 24)
            )


            columns = max(
                36,
                size.columns,
            )

            rows = max(
                14,
                size.lines,
            )


            state = read_json(
                STATE
            )

            rotur = read_json(
                ROTUR
            )

            discord = read_json(
                DISCORD
            )


            # ================================================================
            # HEADER
            # ================================================================

            print(
                HOME,
                end="",
            )


            print(
                EOL,
                end="",
            )


            print(
                f"{PURPLE}"
                "󰎆 NOW PLAYING"
                f"{RESET}"
            )


            print(
                EOL,
                end="",
            )


            print(
                EOL,
                end="",
            )


            # ================================================================
            # COVER
            # ================================================================

            image_height = render_cover(
                columns,
                rows,
            )


            # ================================================================
            # TEXT AREA
            # ================================================================

            image_width = min(
                14,
                max(
                    9,
                    columns // 4,
                ),
            )


            text_x = (
                image_width
                + 5
            )


            text_width = max(
                14,
                columns
                - text_x
                - 1,
            )


            # ================================================================
            # NO TRACK
            # ================================================================

            if not state.get(
                "active"
            ):

                print(
                    f"\033[3;{text_x}H"
                    f"{EOL}"
                    f"{DIM}"
                    "No track playing."
                    f"{RESET}"
                )


                print(
                    f"\033[4;{text_x}H"
                    f"{EOL}"
                    f"{DIM}"
                    "Choose a song from Search."
                    f"{RESET}"
                )


            else:

                title = (
                    state.get(
                        "title"
                    )
                    or "YouTube"
                )


                artist = (
                    state.get(
                        "artist"
                    )
                    or "YouTube"
                )


                album = (
                    state.get(
                        "album"
                    )
                    or ""
                )


                position = state.get(
                    "position"
                )


                duration = state.get(
                    "duration"
                )


                paused = bool(
                    state.get(
                        "paused"
                    )
                )


                volume = state.get(
                    "volume"
                )


                muted = bool(
                    state.get(
                        "mute"
                    )
                )


                # ------------------------------------------------------------
                # TITLE
                # ------------------------------------------------------------

                print(
                    f"\033[3;{text_x}H"
                    f"{EOL}"
                    f"{WHITE}"
                    f"{trunc(
                        title,
                        text_width,
                    )}"
                    f"{RESET}"
                )


                print(
                    f"\033[4;{text_x}H"
                    f"{EOL}"
                    f"{DIM}"
                    f"{trunc(
                        artist,
                        text_width,
                    )}"
                    f"{RESET}"
                )


                print(
                    f"\033[5;{text_x}H"
                    f"{EOL}"
                    f"{DIM}"
                    f"{trunc(
                        album,
                        text_width,
                    )}"
                    f"{RESET}"
                )


                # ------------------------------------------------------------
                # PLAYBACK
                # ------------------------------------------------------------

                if paused:

                    playback = (
                        f"{PURPLE}"
                        "Ⅱ PAUSED"
                        f"{RESET}"
                    )

                else:

                    playback = (
                        f"{GREEN}"
                        "▶ PLAYING"
                        f"{RESET}"
                    )


                if muted:

                    volume_text = "MUTED"

                elif volume is not None:

                    try:

                        volume_text = (
                            f"VOL "
                            f"{round(float(volume))}%"
                        )

                    except (
                        ValueError,
                        TypeError,
                    ):

                        volume_text = (
                            "VOL --"
                        )

                else:

                    volume_text = (
                        "VOL --"
                    )


                print(
                    f"\033[6;{text_x}H"
                    f"{EOL}"
                    f"{playback}"
                    f"  "
                    f"{volume_text}"
                )


                # ------------------------------------------------------------
                # PROGRESS
                # ------------------------------------------------------------

                progress_width = min(
                    34,
                    max(
                        16,
                        columns - 2,
                    ),
                )


                progress_row = (
                    max(
                        image_height + 4,
                        13,
                    )
                )


                print(
                    f"\033[{progress_row};1H"
                    f"{EOL}"
                )


                print(
                    f"{PURPLE}"
                    f"{progress(
                        position,
                        duration,
                        progress_width,
                    )}"
                    f"{RESET}"
                )


                try:

                    remaining = max(
                        0,
                        float(duration)
                        - float(position),
                    )

                except (
                    ValueError,
                    TypeError,
                ):

                    remaining = None


                print(
                    EOL,
                    end="",
                )


                print(
                    f"{fmt_time(position)}"
                    "     "
                    f"-{fmt_time(remaining)}"
                )


                # ------------------------------------------------------------
                # QUEUE
                # ------------------------------------------------------------

                try:

                    queue = (
                        f"{int(
                            state.get(
                                "queue_pos"
                            )
                            ) + 1}"
                        f"/"
                        f"{int(
                            state.get(
                                "queue_count"
                            )
                        )}"
                    )

                except (
                    ValueError,
                    TypeError,
                ):

                    queue = "—"


                print(
                    EOL,
                    end="",
                )


                print(
                    f"{DIM}"
                    "QUEUE"
                    f"{RESET}"
                    f" {queue}",
                    end="",
                )


                # ------------------------------------------------------------
                # AUDIO
                # ------------------------------------------------------------

                codec = state.get(
                    "codec"
                )


                sample_rate = state.get(
                    "sample_rate"
                )


                audio = []


                if codec:

                    audio.append(
                        str(
                            codec
                        ).upper()
                    )


                if sample_rate:

                    try:

                        audio.append(
                            f"{float(
                                sample_rate
                            ) / 1000:g} kHz"
                        )

                    except (
                        ValueError,
                        TypeError,
                    ):

                        pass


                if audio:

                    print(
                        "   ",
                        end="",
                    )


                    print(
                        f"{DIM}"
                        "AUDIO"
                        f"{RESET}"
                        f" "
                        f"{' • '.join(audio)}"
                    )

                else:

                    print()


            # ================================================================
            # SERVICES
            # ================================================================

            services_row = (
                max(
                    image_height + 8,
                    17,
                )
            )


            print(
                f"\033[{services_row};1H"
                f"{EOL}"
                f"{DIM}"
                "ROTUR"
                f"{RESET}"
                f" "
                f"{status_dot(rotur)}"
                "    "
                f"{DIM}"
                "DISCORD"
                f"{RESET}"
                f" "
                f"{status_dot(discord)}"
            )


            print(
                EOL,
                end="",
            )


            print(
                f"{DIM}"
                "C"
                f"{RESET}"
                " search    "
                f"{DIM}"
                "F6"
                f"{RESET}"
                " mute    "
                f"{DIM}"
                "F8/F9"
                f"{RESET}"
                " prev/next"
            )


            print(
                EOL,
                end="",
            )


            print(
                f"{DIM}"
                "F10/F11"
                f"{RESET}"
                " volume"
            )


            print(
                ERASE,
                end="",
                flush=True,
            )


            time.sleep(
                0.5
            )


    finally:

        print(
            "\033[?25h"
            + RESET,
            flush=True,
        )


if __name__ == "__main__":

    main()
