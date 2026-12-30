import json
import math
import re
from datetime import date, datetime
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.config import settings
from app.models import OUTPUT_FORMATS, ChartSpec
from app.prompts import CHART_SPEC
from app.tracing import invoke_model, mask_rows, observation

_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}(-\d{2})?([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?)?$")
_SHARE_WORDS = ("share", "percent", "percentage", "proportion", "distribution", "breakdown", "split", "composition", "coverage", "mix", "among", "part of")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and not (isinstance(value, float) and (math.isnan(value) or math.isinf(value)))


def _is_date_like(value: Any) -> bool:
    if isinstance(value, (date, datetime)):
        return True
    return isinstance(value, str) and bool(_DATE_PATTERN.match(value.strip()))


def _columns_of(columns: list[str], rows: list[dict]) -> list[str]:
    if columns:
        return list(columns)
    return list(rows[0]) if rows else []


def _numeric_columns(columns: list[str], rows: list[dict]) -> list[str]:
    numeric = []
    for column in columns:
        values = [row.get(column) for row in rows if isinstance(row, dict)]
        non_null = [value for value in values if value is not None]
        if non_null and all(_is_number(value) for value in non_null):
            numeric.append(column)
    return numeric


def _date_columns(columns: list[str], rows: list[dict], numeric: list[str]) -> list[str]:
    dates = []
    for column in columns:
        if column in numeric:
            continue
        values = [row.get(column) for row in rows[:20] if isinstance(row, dict) and row.get(column) is not None]
        if values and all(_is_date_like(value) for value in values):
            dates.append(column)
    return dates


def infer_chart_type(columns: list[str], rows: list[dict], goal: str = "", kpis: list[str] | None = None) -> str:
    if not rows:
        return "table"
    columns = _columns_of(columns, rows)
    if len(columns) > 8:
        return "table"
    numeric = _numeric_columns(columns, rows)
    if not numeric:
        return "table"
    if len(rows) == 1 and len(numeric) == 1:
        return "kpi"
    dates = _date_columns(columns, rows, numeric)
    if dates:
        return "line"
    if len(numeric) >= 2:
        return "scatter"
    categories = [column for column in columns if column not in numeric and column not in dates]
    if categories:
        category = categories[0]
        y_column = numeric[0]
        category_values = {row.get(category) for row in rows if row.get(category) is not None}
        y_values = [row.get(y_column) for row in rows if isinstance(row, dict) and _is_number(row.get(y_column))]
        non_negative = all(value >= 0 for value in y_values)
        text = f"{goal} {' '.join(kpis or [])}".lower()
        if 1 <= len(category_values) <= 6 and non_negative and any(word in text for word in _SHARE_WORDS):
            return "pie"
        long_labels = any(isinstance(value, str) and len(value) > 18 for value in category_values) or len(category_values) > 8
        return "horizontal_bar" if long_labels else "bar"
    if len(numeric) == 2:
        return "scatter"
    return "table"


def resolve_expected_type(task: dict, plan: dict, columns: list[str], rows: list[dict]) -> str:
    output_format = (task or {}).get("output_format") or (plan or {}).get("output_format")
    if output_format in OUTPUT_FORMATS:
        return output_format
    return infer_chart_type(columns, rows, goal=str((task or {}).get("goal") or (plan or {}).get("goal") or ""), kpis=(task or {}).get("kpis") or (plan or {}).get("kpis") or [])


def _extract_json(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("Chart spec response was not JSON.")
    payload = json.loads(text[start:end + 1])
    if not isinstance(payload, dict):
        raise ValueError("Chart spec response was not an object.")
    return payload


def validate_chart_spec(spec: ChartSpec, expected_type: str, columns: list[str], rows: list[dict], default_title: str = "") -> dict[str, Any] | None:
    if spec.type != expected_type or expected_type not in OUTPUT_FORMATS or expected_type == "table":
        return None
    if not rows or spec.y not in columns:
        return None
    x = spec.x
    if spec.type != "kpi" and x not in columns:
        return None
    if x is not None and x not in columns:
        return None
    series = spec.series
    if series is not None and series not in columns:
        return None
    numeric = set(_numeric_columns(columns, rows))
    numeric_values = [row.get(spec.y) for row in rows if isinstance(row, dict) and row.get(spec.y) is not None]
    if spec.type == "kpi":
        if len(rows) != 1 or (numeric_values and not all(_is_number(value) for value in numeric_values)):
            return None
    else:
        if spec.y not in numeric:
            return None
    if spec.type in {"bar", "horizontal_bar", "line", "pie"} and not x:
        return None
    if spec.type == "scatter":
        if x == spec.y or x not in numeric or spec.y not in numeric or len(rows) < 2:
            return None
    if spec.type == "pie":
        category_values = {row.get(x) for row in rows if row.get(x) is not None}
        if not numeric_values or not 1 <= len(category_values) <= 6 or any(value < 0 for value in numeric_values):
            return None
    fallback_title = f"{spec.y}" if spec.type == "kpi" else f"{spec.y} by {x}"
    title = re.sub(r"\s+", " ", spec.title).strip()[:160] or re.sub(r"\s+", " ", default_title).strip()[:160] or fallback_title
    return {"type": spec.type, "x": x, "y": spec.y, "series": series, "title": title}


def select_chart(model, *, trace_id: str | None, model_name: str | None, question: str, task: dict, plan: dict, columns: list[str], rows: list[dict]) -> dict[str, Any] | None:
    columns = _columns_of(columns, rows)
    if not rows:
        return None
    goal = str((task or {}).get("goal") or (plan or {}).get("goal") or "")
    kpis = (task or {}).get("kpis") or (plan or {}).get("kpis") or []
    expected = resolve_expected_type(task, plan, columns, rows)
    metadata = {"task_id": (task or {}).get("id"), "expected_type": expected, "row_count": len(rows), "columns": len(columns)}
    with observation("chart_selection", input={"question": question[:500], "task_goal": goal[:500], "columns": columns, "row_count": len(rows), "expected_type": expected}, metadata=metadata, trace_id=trace_id) as span:
        if expected == "table":
            chart = {"type": "table"}
            span.update(output=chart, metadata={**metadata, "fallback": False, "llm_used": False})
            return chart
        payload = {
            "question": question,
            "task_goal": goal,
            "kpis": kpis,
            "expected_type": expected,
            "columns": columns,
            "row_count": len(rows),
            "numeric_columns": _numeric_columns(columns, rows),
            "sample_rows": mask_rows(columns, rows, settings.trace_sample_rows),
        }
        spec = None
        try:
            response = invoke_model(model, [SystemMessage(content=CHART_SPEC), HumanMessage(content=json.dumps(payload, default=str))], trace_id=trace_id, model_name=model_name, trace_name="chart_spec_llm")
            spec = ChartSpec.model_validate(_extract_json(str(response.content)))
            chart = validate_chart_spec(spec, expected, columns, rows, default_title=goal)
        except Exception as error:
            span.update(metadata={**metadata, "validation_error": str(error)[:300]})
            chart = None
        if chart is None:
            chart = {"type": "table"}
            span.update(output=chart, metadata={**metadata, "fallback": True})
        else:
            span.update(output=chart, metadata={**metadata, "fallback": False})
        return chart
