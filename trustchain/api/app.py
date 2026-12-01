"""FastAPI application. Run: uvicorn trustchain.api.app:app"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from trustchain.api.routes import router
from trustchain.api.websocket import ws_endpoint
from trustchain.core.config import ROOT

UI = ROOT / "ui"


def create_app() -> FastAPI:
    app = FastAPI(title="TrustChain AI", version="1.0")
    app.include_router(router)

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        await ws_endpoint(websocket)

    if (UI / "static").exists():
        app.mount("/static", StaticFiles(directory=UI / "static"), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(Path(UI / "index.html"))

    return app


app = create_app()
