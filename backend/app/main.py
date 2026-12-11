"""ZENITH AI FastAPI entrypoint."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from backend.app.api.agent import router as agent_router
from backend.app.api.auth import router as auth_router
from backend.app.api.chat import router as chat_router
from backend.app.api.files import router as files_router
from backend.app.api.memory import router as memory_router
from backend.app.api.permissions import router as permissions_router
from backend.app.api.system import router as system_router
from backend.app.api.tools import router as tools_router
from backend.app.api.workflows import router as workflows_router
from backend.app.config import settings
from backend.app.core.events import event_bus
from backend.app.db.models import utcnow
from backend.app.db.session import init_db
from backend.app.workflows.scheduler import workflow_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    workflow_scheduler.start()
    try:
        yield
    finally:
        await workflow_scheduler.stop()


app = FastAPI(
    title=f"{settings.app_name} — {settings.app_tagline}",
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(agent_router)
app.include_router(tools_router)
app.include_router(memory_router)
app.include_router(files_router)
app.include_router(permissions_router)
app.include_router(system_router)
app.include_router(workflows_router)


@app.get("/api/events/stream")
async def sse_events():
    q = event_bus.subscribe()

    async def generator():
        try:
            yield event_bus.format_sse(
                {
                    "type": "connected",
                    "timestamp": utcnow().isoformat(),
                    "payload": {"app": settings.app_name},
                }
            )
            while True:
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=20.0)
                    yield event_bus.format_sse(msg)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe(q)

    return StreamingResponse(generator(), media_type="text/event-stream")


@app.websocket("/ws/events")
async def ws_events(websocket: WebSocket):
    await websocket.accept()
    q = event_bus.subscribe()
    try:
        while True:
            msg = await q.get()
            await websocket.send_json(msg)
    except WebSocketDisconnect:
        pass
    finally:
        event_bus.unsubscribe(q)
