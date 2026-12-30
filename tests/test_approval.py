import json

import pytest
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

import app.agent as agent
from app.prompts import ANSWER, PLANNER, PLAN_REVISER, SQL_GENERATOR, SQL_REVIEW, VECTOR_DECOMPOSITION


class FakeResponse:
    def __init__(self, content):
        self.content = content


def _plan(goal):
    return {
        "goal": goal,
        "output_format": "table",
        "tasks": [{"id": "task_1", "goal": goal, "depends_on": []}],
    }


class FakeModel:
    def __init__(self):
        self.calls = []

    def invoke(self, messages, config=None, **kwargs):
        system = str(messages[0].content) if messages else ""
        human = str(messages[-1].content) if messages else ""
        payload = json.loads(human) if human.strip().startswith("{") else {}
        self.calls.append((system, payload))
        if system == PLANNER:
            return FakeResponse(json.dumps(_plan("Count sales")))
        if system == PLAN_REVISER:
            goal = "Revised: " + " / ".join(payload.get("feedback_history", []))
            return FakeResponse(json.dumps(_plan(goal)))
        if system == SQL_GENERATOR:
            return FakeResponse(json.dumps({"query": "SELECT COUNT(*) AS sale_count FROM sales"}))
        if system == SQL_REVIEW:
            return FakeResponse(json.dumps({"ok": True, "query": payload.get("query", "SELECT COUNT(*) AS sale_count FROM sales"), "reason": "matches the approved plan"}))
        if system == VECTOR_DECOMPOSITION:
            return FakeResponse(json.dumps({"schema_queries": ["sales"], "value": ["sales"], "example": ["count sales"]}))
        if system.startswith("Answer the user's analytical question"):
            return FakeResponse("There are 42 sales.")
        return FakeResponse("{}")


def _setup(monkeypatch):
    fake = FakeModel()
    executions = []

    def fake_execute(sql):
        executions.append(sql)
        return ["sale_count"], [{"sale_count": 42}]

    monkeypatch.setattr(agent, "language_model", lambda name=None: fake)
    monkeypatch.setattr(agent, "explain_query", lambda sql: ["Aggregate"])
    monkeypatch.setattr(agent, "execute_query", fake_execute)
    monkeypatch.setattr(agent, "generate_vect_db_queries", lambda *args, **kwargs: {"schema": ["sales"], "value": ["sales"], "example": ["count sales"]})
    monkeypatch.setattr(agent, "retrieve_schema", lambda *args, **kwargs: ["SCHEMA sales"])
    monkeypatch.setattr(agent, "retrieve_values", lambda *args, **kwargs: [])
    monkeypatch.setattr(agent, "retrieve_examples", lambda *args, **kwargs: [])
    graph = agent.build_agent(MemorySaver())
    return graph, fake, executions


def _interrupted(graph, config, output):
    if output.get("__interrupt__"):
        return True
    snapshot = graph.get_state(config)
    return any(getattr(task, "interrupts", ()) for task in (snapshot.tasks or ()))


def _start(graph, config):
    output = graph.invoke(
        {"question": "How many sales were there?", "conversation": [], "model_name": "fake", "turn_id": "turn-1", "chat_id": "chat-1", "trace_id": "0" * 32},
        config=config,
    )
    return output


def test_approve_plan_runs_sql_and_returns_result(monkeypatch):
    graph, fake, executions = _setup(monkeypatch)
    config = {"configurable": {"thread_id": "chat-approve"}}

    output = _start(graph, config)
    assert _interrupted(graph, config, output)
    values = graph.get_state(config).values
    assert values["approval_status"] == "awaiting_approval"
    assert values["plan_version"] == 1
    assert values["plan"]["goal"] == "Count sales"
    assert not executions

    output = graph.invoke(Command(resume={"action": "approve", "feedback": ""}), config=config)
    assert not _interrupted(graph, config, output)
    values = graph.get_state(config).values
    completed = [result for result in values["results"] if result.get("turn_id") == "turn-1"]
    assert values["approval_status"] == "approved"
    assert values["approved_plan"]["goal"] == "Count sales"
    assert values["answer"] == "There are 42 sales."
    assert executions == ["SELECT COUNT(*) AS sale_count FROM sales"]
    assert len(completed) == 1
    assert completed[0]["rows"] == [{"sale_count": 42}]
    assert completed[0]["chart"] == {"type": "table"}

    generator_payloads = [payload for system, payload in fake.calls if system == SQL_GENERATOR]
    assert generator_payloads and generator_payloads[0]["plan"]["goal"] == "Count sales"


def test_multiple_feedback_rounds_then_approve(monkeypatch):
    graph, fake, executions = _setup(monkeypatch)
    config = {"configurable": {"thread_id": "chat-feedback"}}

    output = _start(graph, config)
    assert _interrupted(graph, config, output)

    output = graph.invoke(Command(resume={"action": "feedback", "feedback": "Break results down by branch"}), config=config)
    assert _interrupted(graph, config, output)
    values = graph.get_state(config).values
    assert values["plan_version"] == 2
    assert values["feedback_history"] == ["Break results down by branch"]
    assert values["approval_status"] == "awaiting_approval"
    assert not executions

    output = graph.invoke(Command(resume={"action": "feedback", "feedback": "Restrict to 2025"}), config=config)
    assert _interrupted(graph, config, output)
    values = graph.get_state(config).values
    assert values["plan_version"] == 3
    assert values["feedback_history"] == ["Break results down by branch", "Restrict to 2025"]
    assert values["plan"]["goal"] == "Revised: Break results down by branch / Restrict to 2025"

    revisions = [payload for system, payload in fake.calls if system == PLAN_REVISER]
    assert len(revisions) == 2
    assert revisions[0]["previous_plan"]["goal"] == "Count sales"
    assert revisions[1]["previous_plan"]["goal"] == "Revised: Break results down by branch"
    assert revisions[1]["feedback_history"] == ["Break results down by branch", "Restrict to 2025"]

    output = graph.invoke(Command(resume={"action": "approve", "feedback": ""}), config=config)
    assert not _interrupted(graph, config, output)
    values = graph.get_state(config).values
    assert values["approval_status"] == "approved"
    assert values["approved_plan"]["goal"] == "Revised: Break results down by branch / Restrict to 2025"
    assert values["answer"] == "There are 42 sales."
    assert len(executions) == 1


def test_cancel_plan_runs_no_queries(monkeypatch):
    graph, fake, executions = _setup(monkeypatch)
    config = {"configurable": {"thread_id": "chat-cancel"}}

    output = _start(graph, config)
    assert _interrupted(graph, config, output)

    output = graph.invoke(Command(resume={"action": "cancel", "feedback": ""}), config=config)
    assert not _interrupted(graph, config, output)
    values = graph.get_state(config).values
    assert values["approval_status"] == "cancelled"
    assert values["answer"] == "Plan cancelled. No queries were run."
    assert not executions
    assert not [result for result in values.get("results", []) if result.get("turn_id") == "turn-1"]


def test_plan_summary_is_simple_and_has_no_version(monkeypatch):
    graph, _, _ = _setup(monkeypatch)
    config = {"configurable": {"thread_id": "chat-simple-plan"}}
    _start(graph, config)

    payload = agent.plan_approval_payload(graph.get_state(config).values)
    assert payload["plan"] == _plan("Count sales")
    assert "version" not in payload
    assert "version" not in payload["summary"].lower()
    assert "Filters" not in payload["summary"]
    assert "Sorting" not in payload["summary"]
    assert payload["summary"] == "**Analysis plan**\n**Goal:** Count sales\n**Output format:** Table"


def test_invoke_json_retries_empty_and_malformed_responses(monkeypatch):
    responses = [FakeResponse(""), FakeResponse("not json"), FakeResponse(json.dumps(_plan("Retried plan")))]
    calls = []

    class Model:
        def invoke(self, messages, config=None, **kwargs):
            calls.append(list(messages))
            return responses[len(calls) - 1]

    monkeypatch.setattr(agent, "invoke_model", lambda model, messages, **kwargs: model.invoke(messages))
    plan = agent._invoke_json(Model(), agent.TaskPlan, [SystemMessage(content="system"), HumanMessage(content="{}")], trace_id=None, model_name="fake")

    assert plan.goal == "Retried plan"
    assert len(calls) == 3
    assert "Return only the JSON object" in str(calls[1][-1].content)
