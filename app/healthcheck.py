"""Docker healthcheck: fails when the polling loop stops updating the heartbeat."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path


def main() -> int:
    """Return 0 when the heartbeat is fresh enough."""
    data_dir = Path(os.getenv("DATA_DIR", "/data"))
    max_age = int(os.getenv("HEALTHCHECK_MAX_AGE_SECONDS", "7200"))
    heartbeat = data_dir / "heartbeat"
    if not heartbeat.exists():
        print(f"heartbeat file {heartbeat} is missing")
        return 1
    age = time.time() - heartbeat.stat().st_mtime
    if age > max_age:
        print(f"heartbeat is {int(age)}s old, limit is {max_age}s")
        return 1
    print(f"ok, heartbeat is {int(age)}s old")
    return 0


if __name__ == "__main__":
    sys.exit(main())
