#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import socket
import sys
import time


SOCKET = os.environ.get(
    "YTVIZ_MPV_SOCKET",
    "",
)


def send(
    command: list[object],
) -> dict:

    if not SOCKET:
        return {}


    payload = (
        json.dumps(
            {
                "command": command,
            },
            ensure_ascii=False,
        )
        + "\n"
    )


    for _ in range(100):

        try:

            with socket.socket(
                socket.AF_UNIX,
                socket.SOCK_STREAM,
            ) as sock:

                sock.settimeout(
                    1.5
                )

                sock.connect(
                    SOCKET
                )

                sock.sendall(
                    payload.encode(
                        "utf-8"
                    )
                )

                data = sock.recv(
                    65536
                )


            if not data:
                return {}


            return json.loads(
                data.decode(
                    "utf-8",
                    "replace",
                )
            )


        except (
            FileNotFoundError,
            ConnectionRefusedError,
            ConnectionResetError,
            BrokenPipeError,
            OSError,
            json.JSONDecodeError,
        ):

            time.sleep(
                0.03
            )


    return {}


def prop(
    name: str,
):
    result = send(
        [
            "get_property",
            name,
        ]
    )


    if result.get(
        "error"
    ) != "success":

        return None


    return result.get(
        "data"
    )


def play(
    urls: list[str],
) -> int:

    if not urls:
        return 2


    result = send(
        [
            "loadfile",
            urls[0],
            "replace",
        ]
    )


    if result.get(
        "error"
    ) not in (
        None,
        "success",
    ):

        return 1


    for url in urls[1:]:

        send(
            [
                "loadfile",
                url,
                "append",
            ]
        )


    return 0


def recover(
    url: str,
    position: float,
) -> int:

    result = send(
        [
            "loadfile",
            url,
            "replace",
        ]
    )


    if result.get(
        "error"
    ) not in (
        None,
        "success",
    ):

        return 1


    send(
        [
            "set",
            "pause",
            True,
        ]
    )


    deadline = (
        time.monotonic()
        + 20
    )


    while (
        time.monotonic()
        < deadline
    ):

        duration = prop(
            "duration"
        )


        if duration is not None:

            break


        time.sleep(
            0.1
        )


    send(
        [
            "seek",
            float(position),
            "absolute",
        ]
    )


    send(
        [
            "set",
            "pause",
            False,
        ]
    )


    return 0


def main() -> int:

    args = sys.argv[1:]


    if not args:
        return 2


    action = args[0]


    if action == "ping":

        return (
            0
            if prop(
                "idle-active"
            )
            is not None
            else 1
        )


    if action == "property":

        if len(args) < 2:
            return 2


        value = prop(
            args[1]
        )


        print(
            json.dumps(
                value,
                ensure_ascii=False,
            )
        )


        return 0


    if action == "play":

        return play(
            args[1:]
        )


    if action == "recover":

        if len(args) < 3:
            return 2


        try:

            position = float(
                args[2]
            )

        except ValueError:

            return 2


        return recover(
            args[1],
            position,
        )


    commands = {

        "pause": [
            "cycle",
            "pause",
        ],

        "mute": [
            "cycle",
            "mute",
        ],

        "prev": [
            "playlist-prev",
        ],

        "next": [
            "playlist-next",
        ],

        "volume-up": [
            "add",
            "volume",
            5,
        ],

        "volume-down": [
            "add",
            "volume",
            -5,
        ],

        "quit": [
            "quit",
        ],
    }


    command = commands.get(
        action
    )


    if command is None:
        return 2


    result = send(
        command
    )


    return (
        0
        if result.get(
            "error"
        ) in (
            None,
            "success",
        )
        else 1
    )


if __name__ == "__main__":

    raise SystemExit(
        main()
    )
