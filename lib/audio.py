#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path


SINK_NAME = "ytviz_audio"

BASE = Path(
    os.environ.get(
        "YTVIZ_STATE_DIR",
        str(
            Path.home()
            / ".local/state/yt-viz"
        ),
    )
)


MODULE_FILE = (
    BASE / "audio-modules.json"
)


STATUS_FILE = (
    BASE / "audio-status.json"
)


def run(
    args: list[str],
) -> subprocess.CompletedProcess[str]:

    return subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )


def pactl(
    args: list[str],
) -> subprocess.CompletedProcess[str]:

    return run(
        [
            "pactl",
            *args,
        ]
    )


def sink_exists() -> bool:

    result = pactl(
        [
            "list",
            "short",
            "sinks",
        ]
    )


    if result.returncode != 0:

        return False


    for line in result.stdout.splitlines():

        parts = line.split()

        if (
            len(parts) >= 2
            and parts[1] == SINK_NAME
        ):

            return True


    return False


def get_default_sink() -> str | None:

    result = pactl(
        [
            "get-default-sink",
        ]
    )


    if result.returncode != 0:

        return None


    value = result.stdout.strip()


    return value or None


def create_sink() -> int | None:

    result = pactl(
        [
            "load-module",
            "module-null-sink",
            f"sink_name={SINK_NAME}",
            "sink_properties=device.description=YT-VIZ-Audio",
        ]
    )


    if result.returncode != 0:

        return None


    try:

        return int(
            result.stdout.strip()
        )

    except ValueError:

        return None


def loopback_exists() -> int | None:

    result = pactl(
        [
            "list",
            "modules",
            "short",
        ]
    )


    if result.returncode != 0:

        return None


    for line in result.stdout.splitlines():

        if (
            "module-loopback"
            not in line
        ):

            continue


        if (
            f"source={SINK_NAME}.monitor"
            not in line
        ):

            continue


        parts = line.split(
            maxsplit=2
        )


        if not parts:

            continue


        try:

            return int(
                parts[0]
            )

        except ValueError:

            continue


    return None


def create_loopback(
    sink: str,
) -> int | None:

    result = pactl(
        [
            "load-module",
            "module-loopback",
            f"source={SINK_NAME}.monitor",
            f"sink={sink}",
            "latency_msec=10",
        ]
    )


    if result.returncode != 0:

        return None


    try:

        return int(
            result.stdout.strip()
        )

    except ValueError:

        return None


def sink_index(
    name: str,
) -> str | None:

    result = pactl(
        [
            "list",
            "short",
            "sinks",
        ]
    )


    if result.returncode != 0:

        return None


    for line in result.stdout.splitlines():

        parts = line.split()

        if (
            len(parts) >= 2
            and parts[1] == name
        ):

            return parts[0]


    return None


def find_mpv_sink_inputs(
    pid: int,
) -> list[tuple[str, str | None]]:

    result = pactl(
        [
            "list",
            "sink-inputs",
        ]
    )


    if result.returncode != 0:

        return []


    blocks = re.split(
        r"(?=Sink Input #\d+)",
        result.stdout,
    )


    found = []


    for block in blocks:

        match = re.search(
            r"Sink Input #(\d+)",
            block,
        )


        if not match:

            continue


        stream_id = match.group(1)


        pid_match = re.search(
            r'application\.process\.id = "([^"]+)"',
            block,
        )


        if not pid_match:

            continue


        if (
            pid_match.group(1)
            != str(pid)
        ):

            continue


        sink_match = re.search(
            r"^\s*Sink:\s*(\d+)",
            block,
            re.MULTILINE,
        )


        current_sink = (
            sink_match.group(1)
            if sink_match
            else None
        )


        found.append(
            (
                stream_id,
                current_sink,
            )
        )


    return found


def route_pid(
    pid: int,
) -> bool:

    target_index = sink_index(
        SINK_NAME
    )


    if target_index is None:

        return False


    streams = find_mpv_sink_inputs(
        pid
    )


    if not streams:

        return False


    changed = False


    for stream_id, current_sink in streams:

        if current_sink == target_index:

            continue


        result = pactl(
            [
                "move-sink-input",
                stream_id,
                SINK_NAME,
            ]
        )


        if result.returncode == 0:

            changed = True


    return changed or bool(
        streams
    )


def write_status(
    data: dict,
) -> None:

    BASE.mkdir(
        parents=True,
        exist_ok=True,
    )


    temporary = Path(
        str(STATUS_FILE)
        + ".tmp"
    )


    temporary.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        )
    )


    temporary.replace(
        STATUS_FILE
    )


def ensure(
    mpv_pid: int | None = None,
) -> bool:

    if not sink_exists():

        sink_module = create_sink()

    else:

        sink_module = None


    target = get_default_sink()


    if target is None:

        write_status(
            {
                "ok": False,
                "message":
                    "Could not find default sink",
            }
        )

        return False


    loop_module = (
        loopback_exists()
    )


    if loop_module is None:

        loop_module = create_loopback(
            target
        )


    if mpv_pid is not None:

        route_pid(
            mpv_pid
        )


    write_status(
        {
            "ok":
                loop_module is not None,

            "sink":
                SINK_NAME,

            "default_sink":
                target,

            "mpv_pid":
                mpv_pid,

            "sink_module":
                sink_module,

            "loopback_module":
                loop_module,
        }
    )


    return (
        loop_module is not None
    )


def cleanup() -> None:

    data = {}

    try:

        data = json.loads(
            MODULE_FILE.read_text(
                errors="replace"
            )
        )

    except Exception:

        pass


    loopback = data.get(
        "loopback_module"
    )

    sink_module = data.get(
        "sink_module"
    )


    if loopback:

        pactl(
            [
                "unload-module",
                str(loopback),
            ]
        )


    if sink_module:

        pactl(
            [
                "unload-module",
                str(sink_module),
            ]
        )


    write_status(
        {
            "ok": False,
            "message": "stopped",
        }
    )


def save_modules() -> None:

    sink_module = create_sink()

    target = get_default_sink()


    loopback = (
        create_loopback(target)
        if target
        else None
    )


    data = {

        "sink_module":
            sink_module,

        "loopback_module":
            loopback,

        "sink":
            SINK_NAME,

        "default_sink":
            target,
    }


    BASE.mkdir(
        parents=True,
        exist_ok=True,
    )


    MODULE_FILE.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> int:

    if len(sys.argv) < 2:

        return 2


    action = sys.argv[1]


    if action == "ensure":

        pid = None


        if len(sys.argv) >= 3:

            try:

                pid = int(
                    sys.argv[2]
                )

            except ValueError:

                pass


        return (
            0
            if ensure(pid)
            else 1
        )


    if action == "cleanup":

        cleanup()

        return 0


    if action == "route":

        if len(sys.argv) < 3:

            return 2


        try:

            pid = int(
                sys.argv[2]
            )

        except ValueError:

            return 2


        return (
            0
            if route_pid(pid)
            else 1
        )


    return 2


if __name__ == "__main__":

    raise SystemExit(
        main()
    )
