from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

OUTPUT_FORMATS = ("table", "line", "bar", "horizontal_bar", "pie", "scatter", "kpi")
OutputFormat = Literal["table", "line", "bar", "horizontal_bar", "pie", "scatter", "kpi"]
ChartType = Literal["line", "bar", "horizontal_bar", "pie", "scatter", "kpi"]

_FORMAT_ALIASES = {
    "horizontalbar": "horizontal_bar",
    "bar_horizontal": "horizontal_bar",
    "kpi_card": "kpi",
    "metric": "kpi",
    "number": "kpi",
    "line_chart": "line",
    "linechart": "line",
    "bar_chart": "bar",
    "barchart": "bar",
    "pie_chart": "pie",
    "piechart": "pie",
    "scatter_plot": "scatter",
    "scatterplot": "scatter",
}


def _normalize_format(value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    normalized = "_".join(value.strip().lower().replace("-", " ").split())
    normalized = _FORMAT_ALIASES.get(normalized.replace("_", ""), _FORMAT_ALIASES.get(normalized, normalized))
    if normalized in {"", "auto", "any", "infer"}:
        return None
    return normalized if normalized in OUTPUT_FORMATS else None


class Task(BaseModel):
    id: str
    goal: str
    depends_on: list[str] = Field(default_factory=list)


class TaskPlan(BaseModel):
    goal: str = ""
    output_format: OutputFormat | None = None
    tasks: list[Task] = Field(default_factory=list)

    @field_validator("goal", mode="before")
    @classmethod
    def _goal(cls, value):
        return "" if value is None else str(value).strip()

    @field_validator("output_format", mode="before")
    @classmethod
    def _format_field(cls, value):
        return _normalize_format(value)


class VectorDBQueries(BaseModel):
    schema_queries: list[str] = Field(default_factory=list)
    value: list[str] = Field(default_factory=list)
    example: list[str] = Field(default_factory=list)


class SQLDraft(BaseModel):
    query: str


class SQLReview(BaseModel):
    ok: bool
    query: str = ""
    reason: str = ""


class ChartSpec(BaseModel):
    type: ChartType
    x: str | None = None
    y: str
    series: str | None = None
    title: str = Field(default="", max_length=200)

    @field_validator("x", "series", mode="before")
    @classmethod
    def _optional_column(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, value):
        return "" if value is None else str(value).strip()


class TaskResult(BaseModel):
    task_id: str
    sql: str = ""
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    status: str
    error: str | None = None
    chart: dict[str, Any] | None = None


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    model: str | None = None


class ChatCreate(BaseModel):
    title: str = "New analysis"


class PlanAction(BaseModel):
    action: Literal["approve", "feedback", "cancel"]
    feedback: str = Field(default="", max_length=4000)

    @model_validator(mode="after")
    def _require_feedback(self):
        self.feedback = self.feedback.strip()
        if self.action == "feedback" and not self.feedback:
            raise ValueError("Feedback cannot be blank.")
        return self
