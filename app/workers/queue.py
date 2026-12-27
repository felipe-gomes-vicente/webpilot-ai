"""Lightweight Redis FIFO task queue for out-of-process automation workers."""

from typing import Protocol
from uuid import UUID

from pydantic import BaseModel
from redis import Redis

from app.schemas.automation import AutomationRequest


class QueuedJob(BaseModel):
    """Serializable job payload pushed to Redis."""

    execution_id: UUID
    request: AutomationRequest


class RedisClientProtocol(Protocol):
    """Minimal subset of redis.Redis used by RedisTaskQueue."""

    def rpush(self, name: str, value: str) -> object: ...

    def blpop(self, keys: str, timeout: int = 0) -> object: ...

    def ping(self) -> object: ...


class RedisTaskQueue:
    """Enqueues and dequeues automation jobs via Redis RPUSH / BLPOP."""

    def __init__(
        self,
        *,
        redis_url: str = "",
        queue_name: str = "webpilot:automations",
        client: RedisClientProtocol | None = None,
    ) -> None:
        self.queue_name = queue_name
        self._client: RedisClientProtocol = client or Redis.from_url(
            redis_url,
            decode_responses=True,
        )

    def ping(self) -> bool:
        """Return True if Redis responds to PING."""
        return bool(self._client.ping())

    def enqueue(self, execution_id: UUID, request: AutomationRequest) -> QueuedJob:
        """Serialize and push a job to the tail of the queue."""
        job = QueuedJob(execution_id=execution_id, request=request)
        self._client.rpush(self.queue_name, job.model_dump_json())
        return job

    def dequeue(self, *, timeout_seconds: int = 2) -> QueuedJob | None:
        """Block up to timeout_seconds for the next job, returning None on timeout."""
        result = self._client.blpop(self.queue_name, timeout=timeout_seconds)
        if not result or not isinstance(result, (tuple, list)) or len(result) < 2:
            return None
        raw_payload = result[1]
        if isinstance(raw_payload, bytes):
            raw_payload = raw_payload.decode("utf-8")
        return QueuedJob.model_validate_json(str(raw_payload))
