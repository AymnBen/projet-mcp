if __package__:
    from .rate_limit import RateLimiter, RateLimitExceeded
else:
    from rate_limit import RateLimiter, RateLimitExceeded


LIMITER = RateLimiter(limit=30, window_seconds=60)

import json
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4


LOG_FILE = (
    Path(__file__).resolve().parents[1]
    / "logs"
    / "audit.jsonl"
)


def log_action(tool, status, parameters, actor, request_id):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
        "actor": actor,
        "tool": tool,
        "status": status,
        "parameters": parameters
    }

    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry) + "\n")


def audit_call(tool, function, actor="mcp", **params):

    request_id = str(uuid4())

    log_action(tool, "STARTED", params, actor, request_id)

    try:

        LIMITER.check()

        result = function(**params)

    except RateLimitExceeded:

        log_action(
            tool, "RATE_LIMITED",
            params, actor, request_id
        )

        raise

    except Exception:

        log_action(
            tool, "FAILED",
            params, actor, request_id
        )

        raise

    log_action(
        tool, "SUCCESS",
        params, actor, request_id
    )

    return result