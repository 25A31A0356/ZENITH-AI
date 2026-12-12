"""ZENITH AI FastAPI entrypoint."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.agent import router as agent_router
from backend.app.api.analytics import router as analytics_router
from backend.app.api.auth import router as auth_router
from backend.app.api.chat import router as chat_router
from backend.app.api.datalab import router as datalab_router
from backend.app.api.dev_studio import router as dev_router
from backend.app.api.documents import router as documents_router
from backend.app.api.files import router as files_router
from backend.app.api.intelligence import router as intelligence_router
from backend.app.api.memory import router as memory_router
from backend.app.api.permissions import router as permissions_router
from backend.app.api.productivity import router as productivity_router
from backend.app.api.system import router as system_router
from backend.app.api.tools import router as tools_router
from backend.app.api.workflows import router as workflows_router
from backend.app.config import ROOT_DIR, settings
from backend.app.core.events import event_bus
from backend.app.core.security import decode_access_token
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
app.include_router(datalab_router)
app.include_router(documents_router)
app.include_router(intelligence_router)
app.include_router(dev_router)
app.include_router(productivity_router)
app.include_router(analytics_router)


def _resolve_stream_user(token: str = "") -> str | None:
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        return payload.get("sub")
    except Exception:
        return None


@app.get("/api/events/stream")
async def sse_events(token: str = ""):
    user_id = _resolve_stream_user(token)
    q = event_bus.subscribe(user_id=user_id)

    async def generator():
        try:
            yield event_bus.format_sse(
                {
                    "type": "connected",
                    "timestamp": utcnow().isoformat(),
                    "payload": {"app": settings.app_name, "scoped": bool(user_id)},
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
async def ws_events(websocket: WebSocket, token: str = ""):
    await websocket.accept()
    q = event_bus.subscribe(user_id=_resolve_stream_user(token))
    try:
        while True:
            msg = await q.get()
            await websocket.send_json(msg)
    except WebSocketDisconnect:
        pass
    finally:
        event_bus.unsubscribe(q)


FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"
if (FRONTEND_DIST_DIR / "index.html").is_file():
    _assets_dir = FRONTEND_DIST_DIR / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path in ("api", "ws") or full_path.startswith(("api/", "ws/")):
            raise HTTPException(status_code=404, detail="Not Found")
        dist_root = FRONTEND_DIST_DIR.resolve()
        if full_path:
            candidate = (dist_root / full_path).resolve()
            if dist_root in candidate.parents and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(dist_root / "index.html")
