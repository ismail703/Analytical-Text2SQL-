import json
import re
import sys
import time
from contextlib import contextmanager
from typing import Any

from app.config import settings

try:
    from langfuse import Langfuse, propagate_attributes
except Exception:
    Langfuse = None
    propagate_attributes = None

_SENSITIVE_COLUMN = re.compile(r"(password|passwd|hash|secret|token|email|phone|address|contact|ssn|national_id|card|full_name|first_name|last_name|date_of_birth|birth_date|dob)", re.I)
_SECRET_PATTERNS = (
    (re.compile(r"(postgres(?:ql)?://[^:\s/]+:)[^@\s/]+(@)", re.I), r"\1***\2"),
    (re.compile(r"\b(gsk_|pk-lf-|sk-lf-)[A-Za-z0-9_\-]+"), r"\1***"),
)
_client = None
_client_checked = False


class _NullSpan:
    def update(self, **kwargs):
        return self

    def update_trace(self, **kwargs):
        return self

    def score(self, **kwargs):
        return None


class _SafeSpan:
    def __init__(self, span):
        self._span = span

    def __getattr__(self, name):
        return getattr(self._span, name)

    def update(self, **kwargs):
        for key in ("input", "output", "metadata"):
            if key in kwargs and kwargs[key] is not None:
                kwargs[key] = sanitize(kwargs[key])
        try:
            return self._span.update(**kwargs)
        except Exception:
            return self

    def update_trace(self, **kwargs):
        for key in ("input", "output", "metadata"):
            if key in kwargs and kwargs[key] is not None:
                kwargs[key] = sanitize(kwargs[key])
        try:
            return self._span.update_trace(**kwargs)
        except Exception:
            return self


def scrub(value: Any) -> Any:
    if isinstance(value, str):
        for pattern, replacement in _SECRET_PATTERNS:
            value = pattern.sub(replacement, value)
        return value
    if isinstance(value, dict):
        return {str(key): scrub(item) for key, item in value.items() if not re.search(r"(api_key|secret|password|connection|database_url)", str(key), re.I)}
    if isinstance(value, (list, tuple)):
        return [scrub(item) for item in value]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return scrub(str(value))


def sanitize(value: Any, *, depth: int = 0) -> Any:
    value = scrub(value)
    if depth >= 6:
        return str(value)[:2000]
    if isinstance(value, dict):
        return {str(key): sanitize(item, depth=depth + 1) for key, item in list(value.items())[:100]}
    if isinstance(value, (list, tuple)):
        return [sanitize(item, depth=depth + 1) for item in value[:100]]
    if isinstance(value, str):
        return value[:20000]
    return value


def mask_rows(columns: list[str], rows: list[dict], limit: int | None = None) -> list[dict]:
    limit = settings.trace_sample_rows if limit is None else limit
    columns = list(columns or (list(rows[0]) if rows else []))
    masked = []
    for row in rows[:limit]:
        values = [row.get(column) for column in columns] if isinstance(row, dict) else row
        masked.append({column: ("***" if _SENSITIVE_COLUMN.search(str(column)) else value) for column, value in zip(columns, values)})
    return masked


def _mask_data(*, data, **kwargs):
    return sanitize(data)


def get_client():
    global _client, _client_checked
    if _client_checked:
        return _client
    _client_checked = True
    if Langfuse is None or not settings.langfuse_public_key or not settings.langfuse_secret_key:
        return None
    try:
        _client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            base_url=settings.langfuse_host,
            timeout=5,
            mask=_mask_data,
        )
    except Exception:
        _client = None
    return _client


def trace_id_for(seed: str) -> str:
    if Langfuse is not None:
        try:
            return Langfuse.create_trace_id(seed=seed)
        except Exception:
            pass
    import hashlib

    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


def langchain_callbacks(trace_id: str | None = None) -> list:
    if get_client() is None:
        return []
    try:
        from langfuse.langchain import CallbackHandler

        return [CallbackHandler(public_key=settings.langfuse_public_key, trace_context={"trace_id": trace_id} if trace_id else None)]
    except Exception:
        return []


@contextmanager
def observation(name: str, *, as_type: str = "span", input: Any = None, output: Any = None, metadata: Any = None, trace_id: str | None = None, **kwargs):
    client = get_client()
    if client is None:
        yield _NullSpan()
        return
    manager = None
    span = _NullSpan()
    try:
        manager = client.start_as_current_observation(
            name=name,
            as_type=as_type,
            input=sanitize(input),
            output=sanitize(output),
            metadata=sanitize(metadata),
            trace_context={"trace_id": trace_id} if trace_id else None,
            **kwargs,
        )
        span = _SafeSpan(manager.__enter__())
    except Exception:
        manager = None
        span = _NullSpan()
    try:
        yield span
    except BaseException:
        if manager is not None:
            try:
                manager.__exit__(*sys.exc_info())
            except Exception:
                pass
        raise
    else:
        if manager is not None:
            try:
                manager.__exit__(None, None, None)
            except Exception:
                pass


@contextmanager
def trace_run(*, trace_id: str, session_id: str, question: str, turn_id: str, model_name: str | None, metadata: dict | None = None):
    client = get_client()
    if client is None:
        yield _NullSpan()
        return
    manager = None
    span = _NullSpan()
    try:
        manager = client.start_as_current_observation(
            name="pharmacy_question",
            as_type="agent",
            trace_context={"trace_id": trace_id},
            input=sanitize({"question": question, "model": model_name, "turn_id": turn_id}),
            metadata=sanitize({"thread_id": session_id, "turn_id": turn_id, **(metadata or {})}),
        )
        span = _SafeSpan(manager.__enter__())
    except Exception:
        manager = None
        span = _NullSpan()
    propagated = None
    if propagate_attributes is not None:
        try:
            propagated = propagate_attributes(session_id=session_id, trace_name="pharmacy_question", metadata={"thread_id": session_id})
            propagated.__enter__()
        except Exception:
            propagated = None
    try:
        yield span
    except BaseException:
        if propagated is not None:
            try:
                propagated.__exit__(*sys.exc_info())
            except Exception:
                pass
        if manager is not None:
            try:
                manager.__exit__(*sys.exc_info())
            except Exception:
                pass
        raise
    else:
        if propagated is not None:
            try:
                propagated.__exit__(None, None, None)
            except Exception:
                pass
        if manager is not None:
            try:
                manager.__exit__(None, None, None)
            except Exception:
                pass


def invoke_model(model, messages, *, trace_id: str | None = None, model_name: str | None = None, trace_name: str = "llm_call"):
    callbacks = langchain_callbacks(trace_id)
    if callbacks:
        return model.invoke(messages, config={"callbacks": callbacks})
    if get_client() is None:
        return model.invoke(messages)
    started = time.perf_counter()
    prompt = [{"role": getattr(message, "type", type(message).__name__), "content": getattr(message, "content", str(message))} for message in messages]
    with observation(trace_name, as_type="generation", input={"messages": prompt}, model=model_name, model_parameters={"temperature": settings.llm_temperature}, trace_id=trace_id) as span:
        response = model.invoke(messages)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        usage = getattr(response, "usage_metadata", None) or {}
        usage_details = {}
        for source, dest in (("input_tokens", "input"), ("output_tokens", "output"), ("total_tokens", "total")):
            if isinstance(usage.get(source), int):
                usage_details[dest] = usage[source]
        update = {"output": {"content": getattr(response, "content", str(response))}, "metadata": {"latency_ms": latency_ms, "model": model_name}}
        if usage_details:
            update["usage_details"] = usage_details
        span.update(**update)
        return response


def flush_tracing():
    client = get_client()
    if client is not None:
        try:
            client.flush()
        except Exception:
            pass


def shutdown_tracing():
    client = get_client()
    if client is not None:
        try:
            client.shutdown()
        except Exception:
            pass
