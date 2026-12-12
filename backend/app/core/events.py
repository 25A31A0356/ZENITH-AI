"""Async SSE/WebSocket pub-sub event bus with optional user scoping for real-time task progress."""
import asyncio
from datetime import datetime, timezone
import json
from typing import Any, Dict, Optional, Set, Tuple


class EventBus:
    def __init__(self) -> None:
        self._subscribers: Set[Tuple[asyncio.Queue, Optional[str]]] = set()

    def subscribe(self, user_id: Optional[str] = None) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=256)
        entry = (q, user_id)
        self._subscribers.add(entry)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers = {entry for entry in self._subscribers if entry[0] is not q}

    async def publish(self, event_type: str, payload: Dict[str, Any]) -> None:
        envelope = {
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }
        target_user = payload.get("user_id")
        dead: list[Tuple[asyncio.Queue, Optional[str]]] = []
        for q, sub_user in list(self._subscribers):
            if target_user and sub_user and target_user != sub_user:
                continue
            try:
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait(envelope)
            except Exception:
                dead.append((q, sub_user))
        for item in dead:
            self._subscribers.discard(item)

    @staticmethod
    def format_sse(envelope: Dict[str, Any]) -> str:
        return f"event: {envelope['type']}\ndata: {json.dumps(envelope, default=str)}\n\n"


event_bus = EventBus()
