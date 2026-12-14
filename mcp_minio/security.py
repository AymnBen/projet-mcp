import json
import re
import time

from pathlib import Path
from datetime import datetime, timezone
from collections import deque
from threading import Lock


LOG_FILE = (
    Path(__file__).resolve().parents[1]
    / "logs"
    / "minio-audit.jsonl"
)

REQUESTS = deque()
LOCK = Lock()


def log_action(action, status, request_id):

    LOG_FILE.parent.mkdir(
        parents=True, exist_ok=True
    )

    entry = {
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "request_id": request_id,
        "actor": "mcp-minio",
        "tool": action,
        "status": status
    }

    with LOCK:
        with LOG_FILE.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")


def check_rate_limit():

    with LOCK:
        now = time.monotonic()

        while REQUESTS and now - REQUESTS[0] >= 60:
            REQUESTS.popleft()

        if len(REQUESTS) >= 30:
            raise ValueError("Rate limit exceeded")

        REQUESTS.append(now)


def validate_bucket_name(bucket_name):

    if bucket_name != "models":
        raise ValueError("Nom de bucket invalide")

    return True


def validate_object_path(path):

    if (
        not path
        or ".." in path
        or path.startswith("/")
        or "\\" in path
        or any(ord(c) < 32 for c in path)
    ):
        raise ValueError("Chemin d'objet invalide")

    return True


def validate_version(version):

    if (
        not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}",
            version
        )
        or ".." in version
    ):
        raise ValueError("Version invalide")

    return True