import operator
from typing import Annotated, Any, TypedDict


class AgentState(TypedDict, total=False):
    question: str
    conversation: list[dict[str, str]]
    model_name: str
    turn_id: str
    chat_id: str
    trace_id: str
    plan: dict[str, Any]
    plan_version: int
    plan_versions: list[dict[str, Any]]
    feedback_history: list[str]
    approval_status: str
    approved_plan: dict[str, Any]
    # shortcut: results accumulate across turns in checkpoints (filtered by turn_id); prune old turns if threads get long.
    results: Annotated[list[dict[str, Any]], operator.add]
    ready_tasks: list[dict[str, Any]]
    answer: str


class SQLTaskState(TypedDict, total=False):
    question: str
    task: dict[str, Any]
    plan: dict[str, Any]
    breakdown: list[str]
    turn_id: str
    conversation: list[dict[str, str]]
    model_name: str
    trace_id: str
    chat_id: str
    dependency_results: list[dict[str, Any]]
    context: str
    db_results: Annotated[list[str], operator.add]
    retrieval_calls: int
    retry_count: int
    sql: str
    explain: list[str]
    error: str
    corrections: int
    retry: bool
    status: str
    columns: list[str]
    rows: list[dict[str, Any]]
    execution_ms: float
    result: dict[str, Any]
