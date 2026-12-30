import time
import uuid
from contextlib import ExitStack, asynccontextmanager
from typing import Any

import psycopg2
from psycopg2.extras import Json
from fastapi import FastAPI, HTTPException
from groq import Groq
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

from app.agent import build_agent, plan_approval_payload
from app.config import settings
from app.models import ChatCreate, ChatMessageRequest, PlanAction
from app.rag import index_assets
from app.tracing import sanitize, shutdown_tracing, trace_id_for, trace_run

_model_cache: dict[str, Any] = {"until": 0.0, "models": []}


def _connect_chat():
    return psycopg2.connect(settings.chat_database_url, connect_timeout=5)


def _init_chat_db():
    with _connect_chat() as connection, connection.cursor() as cursor:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chats (
                id UUID PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS chat_messages (
                id BIGSERIAL PRIMARY KEY,
                chat_id UUID NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK (role IN ('user','assistant')),
                content TEXT NOT NULL,
                result_json JSONB,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS ix_chat_messages_chat ON chat_messages(chat_id, id);
        """)


def _message_history(chat_id: str, before_id: int | None = None) -> list[dict[str, str]]:
    with _connect_chat() as connection, connection.cursor() as cursor:
        if before_id is None:
            cursor.execute("SELECT role, content FROM chat_messages WHERE chat_id=%s ORDER BY id DESC LIMIT 12", (chat_id,))
        else:
            cursor.execute("SELECT role, content FROM chat_messages WHERE chat_id=%s AND id<%s ORDER BY id DESC LIMIT 12", (chat_id, before_id))
        return [{"role": role, "content": content} for role, content in reversed(cursor.fetchall())]


def _save_message(chat_id: str, role: str, content: str, result: dict | None = None):
    with _connect_chat() as connection, connection.cursor() as cursor:
        cursor.execute("INSERT INTO chat_messages (chat_id,role,content,result_json) VALUES (%s,%s,%s,%s) RETURNING id", (chat_id, role, content, Json(result) if result is not None else None))
        message_id = cursor.fetchone()[0]
        cursor.execute("UPDATE chats SET title=CASE WHEN title='New analysis' AND %s='user' THEN left(%s,48) ELSE title END, updated_at=now() WHERE id=%s", (role, content, chat_id))
        return message_id


def _resolve_pending_plan(chat_id: str, action: str, feedback: str):
    with _connect_chat() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE chat_messages SET result_json = COALESCE(result_json, '{}'::jsonb) || %s::jsonb
            WHERE id = (
                SELECT id FROM chat_messages
                WHERE chat_id=%s AND role='assistant' AND result_json->>'status'='awaiting_approval'
                ORDER BY id DESC LIMIT 1
            )
            """,
            (Json({"status": "resolved", "decision": action, "decision_feedback": feedback}), chat_id),
        )


def _supported_models() -> list[dict[str, Any]]:
    # shortcut: probes every active Groq model every 10 minutes and consumes quota; switch to an explicit allowlist when quota matters.
    now = time.monotonic()
    if _model_cache["until"] > now:
        return _model_cache["models"]
    if not settings.llm_api_key:
        return []
    client = Groq(api_key=settings.llm_api_key)
    discovered = client.models.list().data
    supported = []
    excluded_prefixes = ("whisper-", "canopylabs/", "prompt-guard", "guard-")
    for model in discovered:
        if getattr(model, "active", True) is False:
            continue
        model_id = model.id
        if any(model_id.startswith(prefix) or prefix in model_id for prefix in excluded_prefixes):
            continue
        try:
            result = client.chat.completions.create(
                model=model_id,
                messages=[{"role": "user", "content": "Return exactly the word ok."}],
                max_tokens=8,
            )
            if result.choices:
                supported.append({"id": model_id, "name": model_id, "context_window": getattr(model, "context_window", None)})
        except Exception:
            continue
    _model_cache.update(until=now + 600, models=supported)
    return supported


@asynccontextmanager
async def lifespan(app: FastAPI):
    _init_chat_db()
    index_assets()
    with ExitStack() as stack:
        checkpointer = stack.enter_context(
            PostgresSaver.from_conn_string(settings.chat_database_url)
        )
        checkpointer.setup()
        app.state.agent = build_agent(checkpointer)
        try:
            yield
        finally:
            shutdown_tracing()


app = FastAPI(title="Pharmacy Analytics", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/config")
def public_config():
    return {
        "query_timeout_seconds": settings.query_timeout_seconds,
        "query_row_limit": settings.query_row_limit,
        "chart_row_limit": settings.chart_row_limit,
        "max_retries": settings.max_retries,
        "reference_date": settings.reference_date,
    }


@app.get("/models")
def list_models():
    try:
        return {"models": _supported_models()}
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Groq model discovery failed: {error}") from error


@app.post("/chats", status_code=201)
def create_chat(request: ChatCreate):
    chat_id = str(uuid.uuid4())
    title = request.title.strip()[:120] or "New analysis"
    with _connect_chat() as connection, connection.cursor() as cursor:
        cursor.execute("INSERT INTO chats (id,title) VALUES (%s,%s)", (chat_id, title))
    return {"id": chat_id, "title": title}


@app.get("/chats")
def list_chats():
    with _connect_chat() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT id,title,updated_at FROM chats ORDER BY updated_at DESC LIMIT 100")
        return {"chats": [{"id": str(i), "title": title, "updated_at": updated.isoformat()} for i, title, updated in cursor.fetchall()]}


def _validate_chat_id(chat_id: str):
    try:
        uuid.UUID(chat_id)
    except ValueError as error:
        raise HTTPException(status_code=422, detail="chat_id must be a UUID") from error


def _has_pending(snapshot) -> bool:
    return any(getattr(task, "interrupts", ()) for task in (getattr(snapshot, "tasks", ()) or ()))


def _thread_config(chat_id: str) -> dict:
    return {"configurable": {"thread_id": chat_id}}


@app.get("/chats/{chat_id}")
def get_chat(chat_id: str):
    _validate_chat_id(chat_id)
    with _connect_chat() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT title FROM chats WHERE id=%s", (chat_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Chat not found")
        cursor.execute("SELECT id,role,content,result_json,created_at FROM chat_messages WHERE chat_id=%s ORDER BY id", (chat_id,))
        messages = [{"id": mid, "role": role, "content": content, "result": result, "created_at": created.isoformat()} for mid, role, content, result, created in cursor.fetchall()]
    pending = None
    try:
        snapshot = app.state.agent.get_state(_thread_config(chat_id))
        if _has_pending(snapshot):
            pending = plan_approval_payload(snapshot.values or {})
    except Exception:
        pending = None
    return {"id": chat_id, "title": row[0], "messages": messages, "pending_plan": pending}


def _chat_exists(chat_id: str) -> bool:
    with _connect_chat() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM chats WHERE id=%s", (chat_id,))
        return cursor.fetchone() is not None


def _complete(graph_state: dict, chat_id: str, turn_id: str):
    results = [result for result in graph_state.get("results", []) if result.get("turn_id") == turn_id]
    status = "cancelled" if graph_state.get("approval_status") == "cancelled" else "complete"
    payload = {
        "status": status,
        "answer": graph_state.get("answer", ""),
        "plan": graph_state.get("approved_plan") or graph_state.get("plan", {}),
        "approval_status": graph_state.get("approval_status", "approved"),
        "feedback_history": graph_state.get("feedback_history", []),
        "results": results,
    }
    _save_message(chat_id, "assistant", payload["answer"], payload)
    return payload


def _save_pending_plan(chat_id: str, graph_state: dict) -> dict:
    payload = plan_approval_payload(graph_state)
    _save_message(chat_id, "assistant", payload["summary"], payload)
    return payload


def _update_root(root, payload: dict):
    if root is None:
        return
    try:
        root.update(output=sanitize(payload))
    except Exception:
        pass


@app.post("/chats/{chat_id}/messages")
def send_message(chat_id: str, request: ChatMessageRequest):
    _validate_chat_id(chat_id)
    if not _chat_exists(chat_id):
        raise HTTPException(status_code=404, detail="Chat not found")
    content = request.content.strip()
    if not content:
        raise HTTPException(status_code=422, detail="Question cannot be blank.")
    if not settings.llm_api_key:
        raise HTTPException(status_code=503, detail="Set GROQ_API_KEY in the backend environment to use the agent.")
    config = _thread_config(chat_id)
    try:
        snapshot = app.state.agent.get_state(config)
        if _has_pending(snapshot):
            raise HTTPException(status_code=409, detail="The current plan is awaiting your approval. Approve, revise or cancel it before asking a new question.")
    except HTTPException:
        raise
    except Exception:
        pass
    model_name = request.model or settings.llm_model
    available = _supported_models()
    if model_name not in {model["id"] for model in available}:
        raise HTTPException(status_code=503, detail="Groq returned no available model with tool-calling support, or the selected model is not supported.")
    current_id = _save_message(chat_id, "user", content)
    conversation = _message_history(chat_id, current_id)
    turn_id = str(uuid.uuid4())
    trace_id = trace_id_for(turn_id)
    try:
        with trace_run(trace_id=trace_id, session_id=chat_id, question=content, turn_id=turn_id, model_name=model_name, metadata={"endpoint": "messages"}) as root:
            app.state.agent.invoke(
                {
                    "question": content,
                    "conversation": conversation,
                    "model_name": model_name,
                    "turn_id": turn_id,
                    "chat_id": chat_id,
                    "trace_id": trace_id,
                },
                config=config,
            )
            state = app.state.agent.get_state(config)
            values = state.values or {}
            if _has_pending(state):
                payload = _save_pending_plan(chat_id, values)
                _update_root(root, {"status": "awaiting_approval", "plan": payload.get("plan")})
                return payload
            payload = _complete(values, chat_id, turn_id)
            _update_root(root, {"status": payload.get("status"), "approval_status": payload.get("approval_status"), "answer": payload.get("answer", "")[:4000], "results": [{"task_id": item.get("task_id"), "status": item.get("status"), "row_count": len(item.get("rows", [])), "chart": item.get("chart")} for item in payload.get("results", [])]})
            return payload
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Agent run failed: {error}") from error


@app.post("/chats/{chat_id}/plan")
def plan_action(chat_id: str, request: PlanAction):
    _validate_chat_id(chat_id)
    if not _chat_exists(chat_id):
        raise HTTPException(status_code=404, detail="Chat not found")
    if not settings.llm_api_key:
        raise HTTPException(status_code=503, detail="Set GROQ_API_KEY in the backend environment to use the agent.")
    config = _thread_config(chat_id)
    snapshot = app.state.agent.get_state(config)
    if not _has_pending(snapshot):
        raise HTTPException(status_code=409, detail="There is no plan awaiting approval for this chat.")
    values = snapshot.values or {}
    turn_id = values.get("turn_id") or str(uuid.uuid4())
    trace_id = values.get("trace_id") or trace_id_for(turn_id)
    decision = {"action": request.action, "feedback": request.feedback}
    try:
        with trace_run(
            trace_id=trace_id,
            session_id=chat_id,
            question=values.get("question", ""),
            turn_id=turn_id,
            model_name=values.get("model_name"),
            metadata={"endpoint": "plan", "action": request.action},
        ) as root:
            app.state.agent.invoke(Command(resume=decision), config=config)
            _resolve_pending_plan(chat_id, request.action, request.feedback)
            state = app.state.agent.get_state(config)
            updated = state.values or {}
            if _has_pending(state):
                payload = _save_pending_plan(chat_id, updated)
                _update_root(root, {"status": "awaiting_approval", "decision": request.action, "feedback": request.feedback, "plan": payload.get("plan")})
                return payload
            payload = _complete(updated, chat_id, turn_id)
            _update_root(root, {"status": payload.get("status"), "decision": request.action, "feedback": request.feedback or "", "approval_status": payload.get("approval_status"), "answer": payload.get("answer", "")[:4000], "results": [{"task_id": item.get("task_id"), "status": item.get("status"), "row_count": len(item.get("rows", [])), "chart": item.get("chart")} for item in payload.get("results", [])]})
            return payload
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Agent run failed: {error}") from error
