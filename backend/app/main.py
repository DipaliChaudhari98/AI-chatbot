"""
ParcelPilot AI Backend — FastAPI Application

Endpoints:
  GET  /health             → health check
  POST /chat               → AI agent chat
  POST /actions/confirm    → confirm a prepared action
  POST /actions/cancel     → cancel a prepared action
  GET  /issues             → proactive issue detection dashboard
  GET  /audit              → audit log (internal support only)
"""
import logging
from datetime import datetime, timezone
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import settings
from app.security.access_control import UserContext
from app.agent import run_agent
from app.tools.actions import execute_confirmed_action, cancel_action
from app.services.issue_detection import detect_issues

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("main")

# ---------------------------------------------------------------------------
# Audit log (in-memory for demo; in production would write to DB)
# ---------------------------------------------------------------------------
audit_log: List[dict] = []

def write_audit(user: UserContext, entry: dict) -> None:
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user.user_id,
        "role": user.role,
        "account_id": user.account_id,
        **entry,
    }
    audit_log.append(record)
    log.info("AUDIT: %s", record)


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
from contextlib import asynccontextmanager
from app.ingestion.pdf_ingestion import ingest_all_pdfs

@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting up: Ingesting PDFs into Ephemeral ChromaDB...")
    try:
        ingest_all_pdfs()
    except Exception as e:
        log.error("Failed to ingest PDFs on startup: %s", e)
    yield
    log.info("Shutting down...")

app = FastAPI(
    title="ParcelPilot AI Backend",
    version="1.0.0",
    description="AI support agent for ParcelPilot — powered by OpenAI, Supabase, and ChromaDB.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Auth helper — reads mock headers
# ---------------------------------------------------------------------------

def get_user_context(
    x_user_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
    x_account_id: Optional[str] = Header(default=None),
) -> UserContext:
    """
    Extract user context from request headers.
    In production this would validate a JWT.
    """
    return UserContext(
        user_id=x_user_id or "anonymous",
        role=x_user_role or "customer",
        account_id=x_account_id or None,
    )


# ---------------------------------------------------------------------------
# Request/response models
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    conversation_history: Optional[List[dict]] = None


class ChatResponse(BaseModel):
    answer: str
    tools_used: List[dict]
    pending_action: Optional[dict]
    sources: List[str]
    confidence: str


class ConfirmActionRequest(BaseModel):
    pending_action: dict
    confirmed: bool  # True = confirm, False = cancel


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
    x_account_id: Optional[str] = Header(default=None),
):
    user = get_user_context(x_user_id, x_user_role, x_account_id)
    log.info("POST /chat user=%s role=%s message='%s'", user.user_id, user.role, request.message[:80])

    result = run_agent(
        message=request.message,
        user=user,
        conversation_history=request.conversation_history,
    )

    write_audit(user, {
        "endpoint": "/chat",
        "question": request.message,
        "tools_used": [t["name"] for t in result["tools_used"]],
        "sources": result["sources"],
        "confidence": result["confidence"],
        "had_pending_action": result["pending_action"] is not None,
    })

    return ChatResponse(
        answer=result["answer"],
        tools_used=result["tools_used"],
        pending_action=result["pending_action"],
        sources=result["sources"],
        confidence=result["confidence"],
    )


@app.post("/actions/confirm")
def confirm_action(
    request: ConfirmActionRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
    x_account_id: Optional[str] = Header(default=None),
):
    user = get_user_context(x_user_id, x_user_role, x_account_id)
    pending = request.pending_action

    if not pending or "action_type" not in pending:
        raise HTTPException(status_code=400, detail="Invalid pending_action payload.")

    if request.confirmed:
        result = execute_confirmed_action(pending, user)
        action_status = "confirmed"
    else:
        result = cancel_action(pending, user)
        action_status = "cancelled"

    write_audit(user, {
        "endpoint": "/actions/confirm",
        "action_type": pending.get("action_type"),
        "ticket_id": pending.get("ticket_id"),
        "confirmation_status": action_status,
        "result": result,
    })

    return result


@app.get("/issues")
def get_issues(
    x_user_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
    x_account_id: Optional[str] = Header(default=None),
):
    user = get_user_context(x_user_id, x_user_role, x_account_id)

    # Only internal support can access the proactive dashboard
    if user.is_customer:
        raise HTTPException(
            status_code=403,
            detail="Access denied: the issues dashboard is for internal support use only.",
        )

    summary = detect_issues()
    write_audit(user, {"endpoint": "/issues"})
    return summary


@app.get("/audit")
def get_audit_log(
    x_user_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
    x_account_id: Optional[str] = Header(default=None),
):
    user = get_user_context(x_user_id, x_user_role, x_account_id)
    if user.is_customer:
        raise HTTPException(status_code=403, detail="Access denied.")
    return {"audit_log": audit_log, "count": len(audit_log)}
