"""Fail-fast Redis compute queue for server mode and in-process queue for local mode."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from threading import Condition
from typing import Any

import redis


class ComputeQueueError(RuntimeError):
    """Raised when the configured compute broker is unavailable."""


class ComputeQueueBackend(ABC):
    @abstractmethod
    def ping(self) -> None:
        """Verify broker connectivity; raise ComputeQueueError if unavailable."""

    @abstractmethod
    def enqueue(self, job_id: str) -> None:
        """Push a durable job identifier onto the queue."""

    @abstractmethod
    def dequeue(self, timeout_seconds: float = 1.0) -> str | None:
        """Pop the next job identifier or return None on timeout."""


class RedisComputeQueue(ComputeQueueBackend):
    """Production Redis list broker. Never silently degrades to SQLite or threads."""

    def __init__(
        self,
        redis_url: str,
        *,
        queue_key: str = "bioagent:compute:queue",
        socket_timeout: float = 5.0,
    ) -> None:
        if not redis_url or not redis_url.strip():
            raise ComputeQueueError("REDIS_UNAVAILABLE")
        self._queue_key = queue_key
        self._client: Any = redis.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=socket_timeout,
            socket_timeout=socket_timeout,
        )

    def ping(self) -> None:
        try:
            ok = self._client.ping()
        except Exception as exc:
            raise ComputeQueueError("REDIS_UNAVAILABLE") from exc
        if not ok:
            raise ComputeQueueError("REDIS_UNAVAILABLE")

    def enqueue(self, job_id: str) -> None:
        try:
            self._client.rpush(self._queue_key, job_id)
        except Exception as exc:
            raise ComputeQueueError("REDIS_UNAVAILABLE") from exc

    def dequeue(self, timeout_seconds: float = 1.0) -> str | None:
        timeout_int = max(1, int(timeout_seconds))
        try:
            item = self._client.blpop([self._queue_key], timeout=timeout_int)
        except Exception as exc:
            raise ComputeQueueError("REDIS_UNAVAILABLE") from exc
        if not item:
            return None
        return str(item[1])


class InProcessComputeQueue(ComputeQueueBackend):
    """Local-mode only queue used when BIOAGENT_DEPLOY_MODE=local."""

    def __init__(self) -> None:
        self._items: deque[str] = deque()
        self._cond = Condition()

    def ping(self) -> None:
        return None

    def enqueue(self, job_id: str) -> None:
        with self._cond:
            self._items.append(job_id)
            self._cond.notify()

    def dequeue(self, timeout_seconds: float = 1.0) -> str | None:
        with self._cond:
            if not self._items:
                self._cond.wait(timeout=max(0.0, timeout_seconds))
            if not self._items:
                return None
            return self._items.popleft()
