from collections import deque
from threading import Lock
from time import monotonic


class RateLimitExceeded(Exception):
    pass


class RateLimiter:

    def __init__(self, limit=30, window_seconds=60):
        self.limit = limit
        self.window_seconds = window_seconds
        self.requests = deque()
        self.lock = Lock()

    def check(self):

        with self.lock:

            now = monotonic()

            while (
                self.requests
                and now - self.requests[0]
                >= self.window_seconds
            ):
                self.requests.popleft()

            if len(self.requests) >= self.limit:
                raise RateLimitExceeded(
                    "Limite de requetes atteinte"
                )

            self.requests.append(now)