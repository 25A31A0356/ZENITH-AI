"""Async SSE/WebSocket pub-sub event bus for real-time task progress."""
import asyncio
from datetime import datetime, timezone
import json
from typing import Any, Dict, Set


class EventBus:
    def __init__(self) -> None:
        self._subscribers: Set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=256)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    async def publish(self, event_type: str, payload: Dict[str, Any]) -> None:
        envelope = {
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }
        dead: list[asyncio.Queue] = []
        for q in list(self._subscribers):
            try:
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait(envelope)
            except Exception:
                dead.append(q)
        for q in dead:
            self._subscribers.discard(q)

    @staticmethod
    def format_sse(envelope: Dict[str, Any]) -> str:
        return f"event: {envelope['type']}\ndata: {json.dumps(envelope, default=str)}\n\n"


event_bus = EventBus()
