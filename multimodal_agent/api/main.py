"""FastAPI application – multimodal customer-service agent workbench API.

Start with::

    uvicorn api.main:app --host 0.0.0.0 --port 8000

The API wraps the existing ``CustomerServiceAgent``, ``BatchEvaluator`` and
knowledge-base tooling.  No core source file is modified.
"""

from __future__ import annotations

import base64
import binascii
import asyncio
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Optional

# Ensure the project root is on sys.path for ``from src.xxx`` imports.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from fastapi import FastAPI, File, Header, HTTPException, UploadFile  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from .schemas import (  # noqa: E402
    ChatRequest,
    ChatResponse,
    ErrorResponse,
    ImageUploadResponse,
    KBStatusResponse,
    OfficialChatRequest,
    OfficialChatResponse,
    OfficialChatData,
    ReadyResponse,
    SystemStatusResponse,
)
from .services.agent_service import AgentService  # noqa: E402
from .services.system_service import SystemService  # noqa: E402

# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="多模态客服智能体工作台",
    description="Multimodal Customer Service Agent Workbench API",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Static files – uploaded images
# ---------------------------------------------------------------------------

_UPLOADS_DIR = _PROJECT_ROOT / "data" / "uploads"
_OFFICIAL_UPLOADS_DIR = _UPLOADS_DIR / "official_api"
_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
_OFFICIAL_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

if _UPLOADS_DIR.is_dir():
    app.mount("/static/uploads", StaticFiles(directory=str(_UPLOADS_DIR)), name="uploads")

# ---------------------------------------------------------------------------
# Static files – web frontend (React SPA)
# ---------------------------------------------------------------------------

_WEB_DIST = _PROJECT_ROOT / "web" / "dist"
_WEB_ASSETS = _WEB_DIST / "assets"

if _WEB_ASSETS.is_dir():
    app.mount("/assets", StaticFiles(directory=str(_WEB_ASSETS)), name="web-assets")

# Mount knowledge-base images so the frontend can display them via
# /static/kb-images/<filename>
_KB_IMAGES_DIR = _PROJECT_ROOT / "知识库资料" / "插图"
if _KB_IMAGES_DIR.is_dir():
    app.mount("/static/kb-images", StaticFiles(directory=str(_KB_IMAGES_DIR)), name="kb-images")

# ---------------------------------------------------------------------------
# Services (lazy – created on first use)
# ---------------------------------------------------------------------------

_agent_service: AgentService | None = None
_system_service: SystemService | None = None
_startup_warmup_task: asyncio.Task | None = None


def _get_agent() -> AgentService:
    global _agent_service
    if _agent_service is None:
        _agent_service = AgentService()
    return _agent_service


def _get_system() -> SystemService:
    global _system_service
    if _system_service is None:
        _system_service = SystemService()
    return _system_service


@app.on_event("startup")
async def startup_warmup() -> None:
    """Preload the text RAG path before the first user question."""
    mode = os.getenv("KAFU_STARTUP_WARMUP", "blocking").strip().lower()
    if mode in {"0", "false", "off", "none"}:
        return
    agent = _get_agent()
    if mode == "background":
        global _startup_warmup_task
        _startup_warmup_task = asyncio.create_task(asyncio.to_thread(agent.warmup, False))
        return
    await asyncio.to_thread(agent.warmup, False)


# ===================================================================
# Routes
# ===================================================================


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/ready", response_model=ReadyResponse)
async def ready() -> ReadyResponse:
    agent = _get_agent()
    return ReadyResponse(**agent.readiness())


# -------------------------------------------------------------------
# Chat
# -------------------------------------------------------------------


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    """Answer a single customer-service question."""
    try:
        agent = _get_agent()
        image_paths = [req.image_path] if req.image_path else None
        result = await _answer_with_timeout(
            agent,
            question=req.query,
            image_paths=image_paths,
            use_vl_model=req.use_vl_model,
            session_id=req.session_id,
            request_id=None,
        )
        return ChatResponse(**result)
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        import traceback

        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/chat", response_model=OfficialChatResponse)
async def official_chat(
    req: OfficialChatRequest,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    x_request_id: Optional[str] = Header(default=None, alias="X-Request-Id"),
) -> OfficialChatResponse:
    """Official competition endpoint.

    This endpoint follows the appendix contract: POST /chat, Bearer token,
    JSON body with question + Base64 images, and code/msg/data response.
    """
    auth_error = _validate_bearer_token(authorization)
    if auth_error:
        return _official_error(401, auth_error, status_code=401)

    session_id = req.session_id or f"kf_session_{uuid.uuid4().hex}"
    try:
        image_paths = _save_base64_images(req.images, session_id=session_id)
        agent = _get_agent()
        result = await _answer_with_timeout(
            agent,
            question=req.question.strip(),
            image_paths=image_paths or None,
            use_vl_model=req.use_vl_model,
            session_id=session_id,
            request_id=x_request_id,
        )
        return OfficialChatResponse(
            code=0,
            msg="success",
            data=OfficialChatData(
                answer=result.get("answer", ""),
                session_id=session_id,
                timestamp=int(time.time()),
                confidence=result.get("confidence", ""),
                sources=result.get("sources", []),
                related_images=result.get("related_images", []),
                timing_metrics=result.get("timing_metrics", {}),
                log_path=result.get("log_path"),
            ),
        )
    except TimeoutError as exc:
        return _official_error(504, str(exc), status_code=504)
    except ValueError as exc:
        return _official_error(400, str(exc), status_code=400)
    except FileNotFoundError as exc:
        return _official_error(404, str(exc), status_code=404)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        return _official_error(500, str(exc), status_code=500)


# -------------------------------------------------------------------
# Image upload
# -------------------------------------------------------------------


@app.post("/api/upload-image", response_model=ImageUploadResponse)
async def upload_image(file: UploadFile = File(...)) -> ImageUploadResponse:
    """Upload an image; returns the server-side path and a preview URL."""
    try:
        import uuid

        safe_name = f"{uuid.uuid4().hex}_{Path(file.filename or 'upload.jpg').name}"
        dest = _UPLOADS_DIR / safe_name
        content = await file.read()
        dest.write_bytes(content)
        return ImageUploadResponse(
            image_path=str(dest),
            preview_url=f"/static/uploads/{safe_name}",
            filename=safe_name,
        )
    except Exception as exc:
        import traceback

        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc))


# -------------------------------------------------------------------
# System status
# -------------------------------------------------------------------


@app.get("/api/system/status", response_model=SystemStatusResponse)
async def system_status() -> SystemStatusResponse:
    """Return system health: CUDA, model paths, ChromaDB."""
    try:
        svc = _get_system()
        return SystemStatusResponse(**svc.get_system_status())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# -------------------------------------------------------------------
# Knowledge base status
# -------------------------------------------------------------------


@app.get("/api/kb/status", response_model=KBStatusResponse)
async def kb_status() -> KBStatusResponse:
    """Return knowledge-base health and summary."""
    try:
        svc = _get_system()
        return KBStatusResponse(**svc.get_kb_status())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


def _validate_bearer_token(authorization: str | None) -> str | None:
    expected = os.getenv("KAFU_API_TOKEN", "dev-token")
    if not authorization:
        return "missing Authorization bearer token"
    prefix = "Bearer "
    if not authorization.startswith(prefix):
        return "invalid Authorization header"
    token = authorization[len(prefix):].strip()
    if not token or token != expected:
        return "invalid bearer token"
    return None


def _save_base64_images(images: list[str], session_id: str) -> list[str]:
    if len(images) > 3:
        raise ValueError("images supports at most 3 files")

    saved: list[str] = []
    for index, data_url in enumerate(images, start=1):
        saved.append(str(_save_one_base64_image(data_url, session_id, index)))
    return saved


def _save_one_base64_image(data_url: str, session_id: str, index: int) -> Path:
    if not data_url:
        raise ValueError(f"image {index} is empty")

    match = re.fullmatch(
        r"data:image/(?P<ext>png|jpg|jpeg|webp);base64,(?P<body>.+)",
        data_url.strip(),
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        raise ValueError(
            f"image {index} must be a full data URL: data:image/{{png|jpg|jpeg|webp}};base64,..."
        )

    ext = match.group("ext").lower()
    ext = "jpg" if ext == "jpeg" else ext
    body = re.sub(r"\s+", "", match.group("body"))
    try:
        content = base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"image {index} is not valid Base64") from exc

    max_bytes = 5 * 1024 * 1024
    if len(content) > max_bytes:
        raise ValueError(f"image {index} exceeds 5MB")

    safe_session = re.sub(r"[^0-9A-Za-z_.-]+", "_", session_id)[:80] or "session"
    dest = _OFFICIAL_UPLOADS_DIR / f"{safe_session}_{uuid.uuid4().hex}_{index}.{ext}"
    dest.write_bytes(content)
    return dest


def _official_error(code: int, msg: str, status_code: int) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"code": code, "msg": msg, "data": None})


async def _answer_with_timeout(
    agent: AgentService,
    question: str,
    image_paths: list[str] | None,
    use_vl_model: bool,
    session_id: str,
    request_id: str | None,
) -> dict:
    return await asyncio.to_thread(
        agent.answer,
        question=question,
        image_paths=image_paths,
        use_vl_model=use_vl_model,
        session_id=session_id,
        request_id=request_id,
    )


# -------------------------------------------------------------------
# SPA fallback – serve index.html for all unmatched GET paths
# -------------------------------------------------------------------

_SPA_INDEX = _WEB_DIST / "index.html"


@app.get("/{full_path:path}")
async def spa_fallback(full_path: str) -> HTMLResponse:
    """Serve the React SPA for any path not handled by API or static routes."""
    # Never intercept API or static paths – those are handled by dedicated routes
    if full_path.startswith("api/") or full_path.startswith("static/") or full_path.startswith("assets/"):
        raise HTTPException(status_code=404, detail="Not found")
    if not _SPA_INDEX.is_file():
        raise HTTPException(status_code=404, detail="Frontend not built. Run: cd web && npm run build")
    return HTMLResponse(_SPA_INDEX.read_text(encoding="utf-8"))


# ===================================================================
# Entry-point
# ===================================================================

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
