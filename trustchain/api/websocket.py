"""Live event stream (decisions, breaker transitions, learning) over a WebSocket."""
from __future__ import annotations

import asyncio

from fastapi import WebSocket, WebSocketDisconnect

from trustchain.api.deps import get_system


class Hub:
    def __init__(self):
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.loop = asyncio.get_running_loop()
        self.clients.add(ws)

    def publish(self, event: dict) -> None:
        """Safe to call from any thread."""
        if not self.clients or self.loop is None:
            return
        for ws in list(self.clients):
            asyncio.run_coroutine_threadsafe(self._send(ws, event), self.loop)

    async def _send(self, ws: WebSocket, event: dict) -> None:
        try:
            await ws.send_json(event)
        except Exception:
            self.clients.discard(ws)


hub = Hub()


async def ws_endpoint(ws: WebSocket) -> None:
    await hub.connect(ws)
    sys_ = get_system()
    if hub.publish not in sys_.listeners:
        sys_.listeners.append(hub.publish)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.clients.discard(ws)
