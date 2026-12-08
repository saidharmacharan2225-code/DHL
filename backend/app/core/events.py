"""In-process publish/subscribe bus feeding the Server-Sent Events stream.

The simulation engine runs its ticks in a worker thread, so publish() hands
messages to the event loop with call_soon_threadsafe. For a multi-instance
deployment, swap this class for a Redis or NATS backed implementation with the
same publish/subscribe surface.
"""

import asyncio
import json
import logging
from datetime import UTC, datetime

logger = logging.getLogger(__name__)


class EventBus:
    def __init__(self, queue_size: int = 500):
        self._subscribers: set[asyncio.Queue] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue_size = queue_size

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=self._queue_size)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    def _deliver(self, message: str) -> None:
        for q in list(self._subscribers):
            if q.full():
                try:
                    q.get_nowait()  # drop the oldest message for slow consumers
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(message)

    def publish(self, event_type: str, data: dict) -> None:
        message = json.dumps(
            {"type": event_type, "data": data, "emitted_at": datetime.now(UTC).isoformat()},
            default=str,
        )
        if self._loop is None or self._loop.is_closed():
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self._loop:
            self._deliver(message)
        else:
            self._loop.call_soon_threadsafe(self._deliver, message)


bus = EventBus()
