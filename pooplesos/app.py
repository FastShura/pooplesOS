"""FastAPI application, REST endpoints, and live WebSocket feed."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from pooplesos.ble import BleScanner
from pooplesos.config import STATIC_DIR, Settings
from pooplesos.demo import DemoFeed
from pooplesos.engine import PatrolEngine
from pooplesos.store import Store
from pooplesos.wifi import WifiScanner

log = logging.getLogger("pooplesos.app")


class MarkRequest(BaseModel):
    note: str | None = None


class ListEntryRequest(BaseModel):
    kind: str = Field(pattern="^(mac|oui|ssid|ble_name|pattern)$")
    value: str
    note: str | None = None


class MuteRequest(BaseModel):
    muted: bool


class ConnectionManager:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._clients.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(websocket)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        async with self._lock:
            clients = list(self._clients)
        stale: list[WebSocket] = []
        for client in clients:
            try:
                await client.send_json(payload)
            except Exception:
                stale.append(client)
        for client in stale:
            await self.disconnect(client)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    store = Store(settings.db_path)
    engine = PatrolEngine(settings, store=store)
    manager = ConnectionManager()
    demo = DemoFeed() if settings.demo_mode else None
    wifi_scanner: WifiScanner | None = None
    ble_scanner: BleScanner | None = None
    tasks: list[asyncio.Task[Any]] = []

    def on_wifi(observation: Any) -> None:
        engine.observe_wifi(observation)

    def on_ble(observation: Any) -> None:
        if engine.ble_enabled:
            engine.observe_ble(observation)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal wifi_scanner, ble_scanner
        if settings.demo_mode:
            engine.wifi_status = {"status": "demo", "iface": "demo0", "channel": 36, "frames": 0, "error": ""}
            engine.ble_status = {"status": "stopped", "available": True, "adverts": 0, "error": ""}
            tasks.append(asyncio.create_task(_demo_loop(), name="demo-loop"))
        else:
            if settings.enable_wifi:
                wifi_scanner = WifiScanner(
                    settings.wifi_iface,
                    on_observation=on_wifi,
                    dwell=settings.hop_dwell_seconds,
                )
                wifi_scanner.start()
            ble_scanner = BleScanner(on_observation=on_ble)
            if settings.enable_ble_on_start:
                engine.set_ble(True)
                await ble_scanner.start()
            tasks.append(asyncio.create_task(_status_loop(), name="status-loop"))
        tasks.append(asyncio.create_task(_broadcast_loop(), name="broadcast-loop"))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            if wifi_scanner:
                wifi_scanner.stop()
            if ble_scanner:
                await ble_scanner.stop()
            store.close()

    async def _demo_loop() -> None:
        assert demo is not None
        frames = 0
        while True:
            for observation in demo.wifi_observations():
                engine.observe_wifi(observation)
                frames += 1
            engine.wifi_status = {
                "status": "demo",
                "iface": "demo0",
                "channel": 36 if frames % 2 == 0 else 6,
                "frames": frames,
                "error": "",
            }
            if engine.ble_enabled:
                adverts = 0
                for observation in demo.ble_observations():
                    engine.observe_ble(observation)
                    adverts += 1
                engine.ble_status = {
                    "status": "scanning",
                    "available": True,
                    "adverts": engine.ble_status.get("adverts", 0) + adverts,
                    "error": "",
                }
            else:
                engine.ble_status = {"status": "stopped", "available": True, "adverts": 0, "error": ""}
            await asyncio.sleep(0.8)

    async def _status_loop() -> None:
        while True:
            if wifi_scanner:
                engine.wifi_status = wifi_scanner.snapshot_status()
            if ble_scanner:
                engine.ble_status = ble_scanner.snapshot_status()
            await asyncio.sleep(1.0)

    async def _broadcast_loop() -> None:
        while True:
            await manager.broadcast({"type": "state", "payload": engine.state()})
            await asyncio.sleep(0.7)

    app = FastAPI(title="pooplesOS", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.store = store

    static_dir = Path(STATIC_DIR)
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/favicon.ico")
    async def favicon() -> FileResponse:
        icon = static_dir / "favicon.svg"
        if icon.exists():
            return FileResponse(icon, media_type="image/svg+xml")
        raise HTTPException(status_code=404, detail="favicon missing")

    @app.get("/")
    async def index() -> FileResponse:
        index_path = static_dir / "index.html"
        if not index_path.exists():
            raise HTTPException(status_code=500, detail="UI bundle missing")
        return FileResponse(index_path)

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"ok": True, "mode": engine.mode, "version": "1.0.0"}

    @app.get("/api/status")
    async def status() -> dict[str, Any]:
        payload = engine.state()
        payload.pop("devices", None)
        payload.pop("sightings", None)
        return payload

    @app.get("/api/devices")
    async def devices() -> dict[str, Any]:
        return {"devices": engine.live_devices(), "last_refresh": engine.last_refresh}

    @app.get("/api/sightings")
    async def sightings() -> dict[str, Any]:
        return {"sightings": store.list_sightings()}

    @app.get("/api/correlations")
    async def correlations() -> dict[str, Any]:
        return {"correlations": engine.correlations()}

    @app.get("/api/watchlist")
    async def watchlist() -> dict[str, Any]:
        return {"watchlist": store.list_watchlist(), "ignore_list": store.list_ignore()}

    @app.post("/api/mark")
    async def mark(body: MarkRequest | None = None) -> dict[str, Any]:
        note = body.note if body else None
        sighting = engine.mark_patrol(note=note)
        return {"ok": True, "sighting": sighting}

    @app.post("/api/ble/start")
    async def ble_start() -> dict[str, Any]:
        engine.set_ble(True)
        if ble_scanner is not None:
            await ble_scanner.start()
        engine.ble_status = {**engine.ble_status, "status": "scanning"}
        return {"ok": True, "ble_enabled": True, "ble": engine.ble_status}

    @app.post("/api/ble/stop")
    async def ble_stop() -> dict[str, Any]:
        engine.set_ble(False)
        if ble_scanner is not None:
            await ble_scanner.stop()
        engine.ble_status = {**engine.ble_status, "status": "stopped"}
        return {"ok": True, "ble_enabled": False, "ble": engine.ble_status}

    @app.post("/api/audio/mute")
    async def audio_mute(body: MuteRequest) -> dict[str, Any]:
        engine.set_mute(body.muted)
        return {"ok": True, "audio_muted": engine.audio_muted}

    @app.post("/api/promote")
    async def promote(body: ListEntryRequest) -> dict[str, Any]:
        entry = engine.promote(body.kind, body.value, note=body.note)
        return {"ok": True, "entry": entry, "watchlist": store.list_watchlist()}

    @app.post("/api/ignore")
    async def ignore(body: ListEntryRequest) -> dict[str, Any]:
        entry = engine.ignore(body.kind, body.value, note=body.note)
        return {"ok": True, "entry": entry, "ignore_list": store.list_ignore()}

    @app.post("/api/unignore")
    async def unignore(body: ListEntryRequest) -> dict[str, Any]:
        engine.unignore(body.kind, body.value)
        return {"ok": True, "ignore_list": store.list_ignore()}

    @app.post("/api/unpromote")
    async def unpromote(body: ListEntryRequest) -> dict[str, Any]:
        engine.unpromote(body.kind, body.value)
        return {"ok": True, "watchlist": store.list_watchlist()}

    @app.websocket("/ws")
    async def websocket_feed(websocket: WebSocket) -> None:
        await manager.connect(websocket)
        try:
            await websocket.send_json({"type": "state", "payload": engine.state()})
            while True:
                message = await websocket.receive_text()
                if message == "ping":
                    await websocket.send_json({"type": "pong"})
        except WebSocketDisconnect:
            await manager.disconnect(websocket)
        except Exception:
            await manager.disconnect(websocket)

    return app
