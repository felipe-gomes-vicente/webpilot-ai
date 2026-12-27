"""Unit tests for RedisTaskQueue using an in-memory fake Redis client."""

from collections import deque
from uuid import uuid4

from app.schemas.automation import AutomationRequest
from app.workers.queue import RedisTaskQueue


class FakeRedisClient:
    def __init__(self) -> None:
        self._queues: dict[str, deque[str]] = {}

    def rpush(self, name: str, value: str) -> int:
        queue = self._queues.setdefault(name, deque())
        queue.append(value)
        return len(queue)

    def blpop(self, keys: str, timeout: int = 0) -> tuple[str, str] | None:
        queue = self._queues.get(keys)
        if not queue:
            return None
        return (keys, queue.popleft())

    def ping(self) -> bool:
        return True


def test_redis_task_queue_enqueue_dequeue_roundtrip() -> None:
    fake = FakeRedisClient()
    queue = RedisTaskQueue(queue_name="test:queue", client=fake)

    assert queue.ping() is True
    assert queue.dequeue(timeout_seconds=1) is None

    execution_id = uuid4()
    request = AutomationRequest(
        url="https://books.toscrape.com/",
        instruction="Extract books",
        fields=["title", "price"],
        max_pages=2,
    )
    enqueued = queue.enqueue(execution_id, request)
    assert enqueued.execution_id == execution_id

    dequeued = queue.dequeue(timeout_seconds=1)
    assert dequeued is not None
    assert dequeued.execution_id == execution_id
    assert dequeued.request.url == "https://books.toscrape.com/"
    assert dequeued.request.fields == ["title", "price"]
    assert dequeued.request.max_pages == 2
    assert queue.dequeue(timeout_seconds=1) is None
