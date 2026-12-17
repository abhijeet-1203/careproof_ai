"""In-process WebSocket broadcast manager for live monitoring."""
import asyncio
from typing import Set, Optional


class ConnectionManager:
    def __init__(self):
        self.active: Set = set()
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    async def connect(self, ws):
        await ws.accept()
        self.active.add(ws)

    def disconnect(self, ws):
        self.active.discard(ws)

    async def broadcast(self, message: dict):
        dead = []
        for ws in list(self.active):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.active.discard(ws)

    def push_threadsafe(self, message: dict):
        """Broadcast from a worker thread (sync FastAPI endpoint)."""
        if self.loop is not None and self.loop.is_running() and self.active:
            try:
                asyncio.run_coroutine_threadsafe(self.broadcast(message), self.loop)
            except Exception:
                pass

    @property
    def count(self) -> int:
        return len(self.active)


manager = ConnectionManager()
