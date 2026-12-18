import asyncio
import logging
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import Settings, get_settings
from .db import Database
from .schemas import (
    DocumentMetadata,
    InteractionLog,
    RagQueryRequest,
    RagQueryResponse,
    RobotCommandRequest,
    TextKnowledgeRequest,
)
from .services.gemini_service import GeminiService
from .services.rag_service import RAGService
from .services.robot_manager import RobotManager
from .services.tts_service import TTSService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("vedanti")


class AppState:
    settings: Settings
    db: Database
    rag: RAGService
    gemini: GeminiService
    tts: TTSService
    robot_manager: RobotManager


state = AppState()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db = Database(settings.db_path)
    rag = RAGService(settings, db)
    gemini = GeminiService(settings)
    tts = TTSService(settings.audio_sample_rate)
    robot_manager = RobotManager(settings, db, rag, gemini, tts)

    state.settings = settings
    state.db = db
    state.rag = rag
    state.gemini = gemini
    state.tts = tts
    state.robot_manager = robot_manager

    if shutil.which("ffmpeg"):
        asyncio.create_task(robot_manager.warm_tts_cache())

    logger.info("Vedanti backend initialized (data_dir=%s)", settings.data_dir)
    yield
    logger.info("Vedanti backend shutting down")


app = FastAPI(
    title="Vedanti AI Teacher API",
    description="Backend & School RAG Command Center for the Vedanti classroom robot.",
    version="1.0.0",
    lifespan=lifespan,
)

settings_boot = get_settings()
origins = (
    ["*"]
    if settings_boot.cors_origins.strip() == "*"
    else [o.strip() for o in settings_boot.cors_origins.split(",") if o.strip()]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def verify_dashboard_pin(x_dashboard_pin: Optional[str] = Header(default=None)) -> None:
    expected = state.settings.dashboard_access_pin
    if expected and x_dashboard_pin != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing dashboard PIN.")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "gemini_configured": bool(state.settings.gemini_api_key),
        "robot_connected": state.robot_manager.robot_ws is not None,
        "document_count": len(state.db.list_documents()),
    }


@app.post("/api/auth/verify")
def verify_pin(x_dashboard_pin: Optional[str] = Header(default=None)):
    expected = state.settings.dashboard_access_pin
    if not expected:
        return {"authenticated": True, "pin_required": False}
    if x_dashboard_pin != expected:
        raise HTTPException(status_code=401, detail="Incorrect school admin PIN.")
    return {"authenticated": True, "pin_required": True}


@app.get("/api/robot/status", dependencies=[Depends(verify_dashboard_pin)])
def robot_status():
    return state.robot_manager.status_payload()


@app.post("/api/robot/command", dependencies=[Depends(verify_dashboard_pin)])
async def robot_command(req: RobotCommandRequest):
    return await state.robot_manager.execute_dashboard_command(
        command=req.command,
        text=req.text,
        language=req.language,
        standard=req.standard,
        muted=req.muted,
        duration_ms=req.duration_ms,
        speed=req.speed,
    )


@app.get(
    "/api/logs",
    response_model=List[InteractionLog],
    dependencies=[Depends(verify_dashboard_pin)],
)
def get_logs(limit: int = Query(default=50, ge=1, le=200)):
    return state.db.list_logs(limit=limit)


@app.get(
    "/api/documents",
    response_model=List[DocumentMetadata],
    dependencies=[Depends(verify_dashboard_pin)],
)
def list_documents():
    return state.db.list_documents()


@app.post(
    "/api/documents/upload",
    response_model=DocumentMetadata,
    dependencies=[Depends(verify_dashboard_pin)],
)
async def upload_document(
    file: UploadFile = File(...),
    standard: str = Form("All"),
    subject: str = Form("General"),
    language: str = Form("multi"),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        return await asyncio.to_thread(
            state.rag.ingest_document,
            filename=file.filename,
            content=content,
            standard=standard,
            subject=subject,
            language=language,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Document ingestion failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc


@app.post(
    "/api/documents/text",
    response_model=DocumentMetadata,
    dependencies=[Depends(verify_dashboard_pin)],
)
async def upload_text_knowledge(req: TextKnowledgeRequest):
    safe_title = "".join(
        ch if ch.isalnum() or ch in (" ", "-", "_") else "_" for ch in req.title.strip()
    ).strip() or "School Note"
    filename = safe_title if safe_title.lower().endswith(".txt") else f"{safe_title}.txt"

    try:
        return await asyncio.to_thread(
            state.rag.ingest_document,
            filename=filename,
            content=req.content.strip().encode("utf-8"),
            standard=req.standard,
            subject=req.subject,
            language=req.language,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Text knowledge ingestion failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc


@app.delete("/api/documents/{doc_id}", dependencies=[Depends(verify_dashboard_pin)])
def delete_document(doc_id: str):
    deleted = state.rag.delete_document(doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"deleted": True, "id": doc_id}


@app.post(
    "/api/rag/query",
    response_model=RagQueryResponse,
    dependencies=[Depends(verify_dashboard_pin)],
)
async def rag_query(req: RagQueryRequest):
    try:
        result = await state.robot_manager.process_text_query(
            question=req.question,
            standard=req.standard,
            speak_on_robot=req.speak_on_robot,
        )
        return RagQueryResponse(**result)
    except Exception as exc:
        logger.exception("RAG query failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.websocket("/ws/robot")
async def robot_websocket(ws: WebSocket, token: str = Query(default="")):
    if state.settings.robot_auth_token and token != state.settings.robot_auth_token:
        await ws.close(code=1008, reason="Unauthorized robot token")
        return

    await ws.accept()
    client_ip = ws.client.host if ws.client else "unknown"
    logger.info("Pico W connected from %s", client_ip)
    await state.robot_manager.register_robot(ws, client_ip)

    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if "bytes" in msg and msg["bytes"] is not None:
                await state.robot_manager.handle_audio_frame(msg["bytes"])
            elif "text" in msg and msg["text"] is not None:
                # Optional JSON heartbeat/telemetry from Pico W
                logger.debug("Robot text msg: %s", msg["text"])
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning("Robot websocket closed with error: %s", exc)
    finally:
        await state.robot_manager.unregister_robot(ws)
        logger.info("Pico W disconnected (%s)", client_ip)


@app.websocket("/ws/dashboard")
async def dashboard_websocket(ws: WebSocket, pin: str = Query(default="")):
    expected = state.settings.dashboard_access_pin
    if expected and pin != expected:
        await ws.close(code=1008, reason="Invalid dashboard PIN")
        return

    await ws.accept()
    state.robot_manager.dashboard_clients.add(ws)
    await ws.send_json(state.robot_manager.status_payload())

    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        state.robot_manager.dashboard_clients.discard(ws)


# Serve built React dashboard when present (production Docker / single-port deploy)
STATIC_FRONTEND = Path(__file__).resolve().parent.parent / "static"
if STATIC_FRONTEND.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_FRONTEND), html=True), name="frontend")
