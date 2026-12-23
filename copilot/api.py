"""FastAPI backend for QuickBasket customer assistant (Feature 5: A1, A2, A8 to A12)."""

from __future__ import annotations

import os
import secrets
import threading
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from copilot.config import (
    DEFAULT_PINECONE_INDEX,
    get_embeddings,
    get_model,
    get_vector_client,
)
from copilot.customer_agent import (
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
    safe_triage,
)
from copilot.knowledge import DEFAULT_MIN_SCORE, DEFAULT_NAMESPACE, HelpSearch
from copilot.logs import DEFAULT_LOG_PATH, log_event
from copilot.store import Store
from copilot.tickets import REASONS, TicketDesk, detect_handover

SORRY_REPLY = (
    "Sorry, something went wrong on our side. Please try again in a minute, "
    "or I can create a ticket for our team."
)
TEAM_SLA_TEXT = "Our team replies within 24 hours."
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class LoginRequest(BaseModel):
    """Credentials sent to POST /api/login."""

    customer_id: str
    last4: str


class ChatRequest(BaseModel):
    """Chat message sent to POST /api/chat."""

    chat_id: str
    message: str


def _default_search() -> HelpSearch:
    """Build HelpSearch from environment settings."""
    index_name = os.environ.get("PINECONE_INDEX", "").strip() or DEFAULT_PINECONE_INDEX
    namespace = os.environ.get("PINECONE_NAMESPACE", "").strip() or DEFAULT_NAMESPACE
    raw_score = os.environ.get("MIN_SCORE", "").strip()
    min_score = float(raw_score) if raw_score else DEFAULT_MIN_SCORE
    return HelpSearch(
        get_vector_client(),
        get_embeddings(),
        collection=index_name,
        min_score=min_score,
        namespace=namespace,
    )


def _append_ticket_footer(reply: str, ticket: dict[str, str]) -> str:
    """Ensure the reply ends with ticket ID, status, and the 24-hour SLA line (T9)."""
    ticket_id = ticket["ticket_id"]
    status = ticket["status"]
    cleaned = reply.rstrip()
    if ticket_id in cleaned and TEAM_SLA_TEXT in cleaned:
        return cleaned
    footer = f"Ticket {ticket_id} (status: {status}). {TEAM_SLA_TEXT}"
    return f"{cleaned}\n\n{footer}".strip() if cleaned else footer


def create_app(
    model: Any = None,
    store: Store | None = None,
    desk: TicketDesk | None = None,
    search: Any = None,
    customers: dict[str, dict[str, Any]] | None = None,
    log_path: str = DEFAULT_LOG_PATH,
    frontend_origin: str | None = None,
    max_messages: int | None = None,
) -> FastAPI:
    """Create the QuickBasket customer FastAPI application (TECH-REQUIREMENTS-PHASE-2 section 4)."""
    active_model = model if model is not None else get_model()
    db_path = os.environ.get("DB_PATH", "").strip() or "db/quickbasket.db"
    active_store = store if store is not None else Store(db_path=db_path)
    active_desk = desk if desk is not None else TicketDesk(db_path)
    active_search = search if search is not None else _default_search()
    active_customers = customers if customers is not None else load_customers()
    origin = (
        frontend_origin
        if frontend_origin is not None
        else (os.environ.get("FRONTEND_ORIGIN", "").strip() or "http://localhost:3000")
    )
    min_score = float(getattr(active_search, "min_score", DEFAULT_MIN_SCORE))
    _ = max_messages  # enforced in Feature 8 (G15)

    agent = build_customer_agent(
        active_model,
        active_store,
        active_desk,
        active_search,
        active_customers,
        log_path=log_path,
    )

    sessions_lock = threading.Lock()
    sessions: dict[str, dict[str, str]] = {}
    bearer_scheme = HTTPBearer(auto_error=False)

    def require_session(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    ) -> tuple[str, dict[str, str]]:
        """Validate Bearer token from Authorization header and return (token, session)."""
        if (
            credentials is None
            or credentials.scheme.lower() != "bearer"
            or not credentials.credentials.strip()
        ):
            raise HTTPException(status_code=401, detail="Not authenticated.")
        token = credentials.credentials.strip()
        with sessions_lock:
            session = sessions.get(token)
        if session is None:
            raise HTTPException(status_code=401, detail="Not authenticated.")
        return token, dict(session)

    app = FastAPI(title="QuickBasket Customer Assistant")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Health check endpoint (A8)."""
        return {"status": "ok"}

    if WEB_DIR.is_dir():
        app.mount("/web", StaticFiles(directory=str(WEB_DIR)), name="web")

        @app.get("/", include_in_schema=False)
        def web_index() -> FileResponse:
            """Serve the customer web chat page (W1, W8)."""
            index_file = WEB_DIR / "index.html"
            if not index_file.is_file():
                raise HTTPException(status_code=404, detail="Web UI not found.")
            return FileResponse(index_file)

    @app.post("/api/login")
    def login(body: LoginRequest) -> dict[str, str]:
        """Authenticate a customer by ID and last 4 phone digits (A1, A2, A12)."""
        cid = body.customer_id.strip().upper()
        ok = check_login(active_customers, cid, body.last4)
        log_event(
            log_path,
            "login",
            level="INFO" if ok else "WARNING",
            customer_id=cid or "unknown",
            ok=ok,
        )
        if not ok:
            raise HTTPException(status_code=401, detail="Wrong customer ID or digits.")

        token = secrets.token_urlsafe(32)
        name = str(active_customers[cid]["name"])
        with sessions_lock:
            sessions[token] = {"customer_id": cid, "name": name}
        return {"token": token, "customer_id": cid, "name": name}

    @app.post("/api/logout")
    def logout(auth: tuple[str, dict[str, str]] = Depends(require_session)) -> dict[str, bool]:
        """Invalidate the current session token (A2)."""
        token, _ = auth
        with sessions_lock:
            sessions.pop(token, None)
        return {"ok": True}

    @app.get("/api/tickets")
    def list_tickets(auth: tuple[str, dict[str, str]] = Depends(require_session)) -> dict[str, list[dict[str, Any]]]:
        """List tickets belonging to the logged-in customer (A8, T10)."""
        _, session = auth
        return {"tickets": active_desk.for_customer(session["customer_id"])}

    @app.post("/api/chat")
    def chat(
        body: ChatRequest,
        auth: tuple[str, dict[str, str]] = Depends(require_session),
    ) -> dict[str, Any]:
        """Run one customer chat turn with pre-agent handover and safe fallback (A3, A8, A9, A11)."""
        _, session = auth
        customer_id = session["customer_id"]
        chat_id = body.chat_id.strip() or "default"
        thread_id = f"{customer_id}:{chat_id}"

        pre_ticket: dict[str, str] | None = None
        handover_reason = detect_handover(body.message)
        if handover_reason is not None:
            triage = safe_triage(
                body.message,
                active_model,
                active_customers,
                customer_id,
                default_category="complaint" if handover_reason in ("safety", "legal") else "other",
            )
            created = active_desk.create(
                customer_id=customer_id,
                reason=handover_reason,
                summary=body.message.strip()[:200],
                category=triage["category"],
                priority=triage["priority"],
                order_id=triage["order_id"],
                chat_summary=body.message.strip()[:500],
                language=triage["language"],
                needs_human=triage["needs_human"],
            )
            if created.get("ok"):
                pre_ticket = {
                    "ticket_id": str(created["ticket_id"]),
                    "status": str(created["status"]),
                }
                saved = active_desk.get(pre_ticket["ticket_id"])
                final_priority = (
                    str(saved["priority"])
                    if saved
                    else (triage["priority"] or REASONS.get(handover_reason, "normal"))
                )
                log_event(
                    log_path,
                    "escalated",
                    thread_id=thread_id,
                    customer_id=customer_id,
                    reason=handover_reason,
                    ticket_id=pre_ticket["ticket_id"],
                )
                if not created.get("existing"):
                    log_event(
                        log_path,
                        "ticket_created",
                        thread_id=thread_id,
                        customer_id=customer_id,
                        ticket_id=pre_ticket["ticket_id"],
                        reason=handover_reason,
                        priority=final_priority,
                    )

        try:
            turn = chat_once(
                agent,
                customer_id=customer_id,
                chat_id=chat_id,
                message=body.message,
                min_score=min_score,
            )
            reply = turn["reply"]
            sources = turn["sources"]
            ticket = turn["ticket"] or pre_ticket
        except Exception as error:
            log_event(
                log_path,
                "error",
                level="ERROR",
                thread_id=thread_id,
                customer_id=customer_id,
                where="api:chat",
                error=f"{type(error).__name__}: {error}",
            )
            reply = SORRY_REPLY
            sources = []
            ticket = pre_ticket

        if ticket is not None:
            reply = _append_ticket_footer(reply, ticket)

        return {
            "chat_id": chat_id,
            "reply": reply,
            "sources": sources,
            "ticket": ticket,
        }

    return app
