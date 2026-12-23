"""The `monitor` service: `python -m app.network.monitor`.

Until checks exist (work order B), the loop only proves it is alive by touching a
heartbeat file, which the compose health check reads with `--healthcheck`.
"""

import sys
import time
from pathlib import Path

HEARTBEAT = Path("/tmp/outpost-monitor-heartbeat")
BEAT_SECONDS = 5
STALE_SECONDS = 30


def is_alive(heartbeat: Path, now: float, stale_after: float = STALE_SECONDS) -> bool:
    try:
        return now - heartbeat.stat().st_mtime < stale_after
    except FileNotFoundError:
        return False


def run(heartbeat: Path = HEARTBEAT) -> None:
    print("monitor: started; network checks are not enabled yet", flush=True)
    while True:
        heartbeat.touch()
        time.sleep(BEAT_SECONDS)


def main(argv: list[str]) -> int:
    if "--healthcheck" in argv:
        return 0 if is_alive(HEARTBEAT, time.time()) else 1
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
