import json
from types import SimpleNamespace

import app.charts as charts
from app.models import ChartSpec


def test_infer_chart_types():
    trend_columns = ["month", "revenue"]
    trend_rows = [{"month": "2025-01-01", "revenue": 10}, {"month": "2025-02-01", "revenue": 12}]
    assert charts.infer_chart_type(trend_columns, trend_rows) == "line"

    assert charts.infer_chart_type(["total"], [{"total": 42}]) == "kpi"

    scatter_columns = ["visits", "revenue"]
    scatter_rows = [{"visits": 5, "revenue": 100}, {"visits": 8, "revenue": 160}]
    assert charts.infer_chart_type(scatter_columns, scatter_rows) == "scatter"

    share_columns = ["provider", "patients"]
    share_rows = [{"provider": "CNSS", "patients": 100}, {"provider": "CNOPS", "patients": 50}]
    assert charts.infer_chart_type(share_columns, share_rows, goal="Share of patients by insurance provider") == "pie"

    assert charts.infer_chart_type(share_columns, share_rows, goal="Compare patients by insurance provider") == "bar"

    long_rows = [{"provider": f"A very long insurance provider label {index}", "patients": index + 1} for index in range(4)]
    assert charts.infer_chart_type(["provider", "patients"], long_rows, goal="Compare providers") == "horizontal_bar"

    wide_columns = [f"col_{index}" for index in range(9)]
    wide_rows = [{column: 1 for column in wide_columns}]
    assert charts.infer_chart_type(wide_columns, wide_rows) == "table"


def test_validate_chart_spec_rejects_mismatches_and_invalid_data():
    columns = ["provider", "patients"]
    rows = [{"provider": "CNSS", "patients": 100}, {"provider": "CNOPS", "patients": 50}]
    valid = ChartSpec(type="bar", x="provider", y="patients", series=None, title="Patients by provider")
    result = charts.validate_chart_spec(valid, "bar", columns, rows)
    assert result == {"type": "bar", "x": "provider", "y": "patients", "series": None, "title": "Patients by provider"}

    assert charts.validate_chart_spec(valid, "pie", columns, rows) is None

    missing_column = ChartSpec(type="bar", x="unknown", y="patients", title="Bad")
    assert charts.validate_chart_spec(missing_column, "bar", columns, rows) is None

    negative_rows = [{"provider": "A", "patients": -5}, {"provider": "B", "patients": 10}]
    pie = ChartSpec(type="pie", x="provider", y="patients", title="Share")
    assert charts.validate_chart_spec(pie, "pie", columns, negative_rows) is None

    many_rows = [{"provider": f"P{index}", "patients": index + 1} for index in range(7)]
    assert charts.validate_chart_spec(pie, "pie", columns, many_rows) is None

    kpi = ChartSpec(type="kpi", x=None, y="total", title="Total")
    assert charts.validate_chart_spec(kpi, "kpi", ["total"], [{"total": 5}, {"total": 6}]) is None
    assert charts.validate_chart_spec(kpi, "kpi", ["total"], [{"total": 5}])["type"] == "kpi"


def test_select_chart_falls_back_to_table_on_invalid_spec(monkeypatch):
    columns = ["provider", "patients"]
    rows = [{"provider": "CNSS", "patients": 100}, {"provider": "CNOPS", "patients": 50}]
    task = {"id": "task_1", "goal": "Compare patients by provider", "kpis": ["Patients"], "output_format": "bar"}
    monkeypatch.setattr(charts, "invoke_model", lambda *args, **kwargs: SimpleNamespace(content=json.dumps({"type": "bar", "x": "missing", "y": "patients", "series": None, "title": "Bad"})))
    assert charts.select_chart(object(), trace_id=None, model_name="fake", question="Compare patients", task=task, plan={}, columns=columns, rows=rows) == {"type": "table"}

    monkeypatch.setattr(charts, "invoke_model", lambda *args, **kwargs: SimpleNamespace(content=json.dumps({"type": "bar", "x": "provider", "y": "patients", "series": None, "title": "Patients by provider"})))
    chart = charts.select_chart(object(), trace_id=None, model_name="fake", question="Compare patients", task=task, plan={}, columns=columns, rows=rows)
    assert chart == {"type": "bar", "x": "provider", "y": "patients", "series": None, "title": "Patients by provider"}


def test_select_chart_uses_table_without_llm_for_table_format(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("LLM must not be called for table output")

    monkeypatch.setattr(charts, "invoke_model", fail)
    task = {"id": "task_1", "goal": "Details", "output_format": "table"}
    rows = [{"provider": "CNSS", "patients": 100}]
    assert charts.select_chart(object(), trace_id=None, model_name="fake", question="Details", task=task, plan={}, columns=["provider", "patients"], rows=rows) == {"type": "table"}
    assert charts.select_chart(object(), trace_id=None, model_name="fake", question="Details", task=task, plan={}, columns=["provider", "patients"], rows=[]) is None
