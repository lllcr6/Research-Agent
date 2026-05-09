from __future__ import annotations

import dataclasses
from typing import Any

try:
    from pydantic import BaseModel
except Exception:  # pragma: no cover - pydantic is available in the runtime, but keep this defensive.
    BaseModel = object  # type: ignore[assignment]


@dataclasses.dataclass(frozen=True)
class VariantSpec:
    name: str
    model: str = "fixture-model"
    system_prompt: str = "fixture-system-prompt"
    tool_profile: str = "default"


@dataclasses.dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]
    output: dict[str, Any]


@dataclasses.dataclass(frozen=True)
class PDFStatus:
    arxiv_id: str
    status: str
    path: str | None = None
    reason: str | None = None


@dataclasses.dataclass
class UsageSummary:
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


@dataclasses.dataclass
class TurnResult:
    prompt: str
    tool_calls: list[ToolCall]
    final_answer: str
    selected_ids: list[str]
    bibliography_path: str | None
    pdf_dir: str | None
    pdf_statuses: list[PDFStatus]
    clarification_requested: bool = False
    duration_seconds: float = 0.0
    usage: UsageSummary = dataclasses.field(default_factory=UsageSummary)
    notes: list[str] = dataclasses.field(default_factory=list)


@dataclasses.dataclass(frozen=True)
class EvaluationCheck:
    name: str
    passed: bool
    detail: str | None = None


@dataclasses.dataclass
class RunResult:
    scenario_id: str
    scenario_title: str
    variant: VariantSpec
    trial: int
    turns: list[TurnResult]
    passed: bool
    normalized_score: float = 0.0
    passed_checks: int = 0
    total_checks: int = 0
    checks: list[EvaluationCheck] = dataclasses.field(default_factory=list)
    execution_mode: str = "workflow"
    duration_seconds: float = 0.0
    usage: UsageSummary = dataclasses.field(default_factory=UsageSummary)
    validation_notes: list[str] = dataclasses.field(default_factory=list)


def score_from_checks(checks: list[EvaluationCheck]) -> tuple[float, int, int]:
    total_checks = len(checks)
    if total_checks == 0:
        return 0.0, 0, 0
    passed_checks = sum(1 for check in checks if check.passed)
    return passed_checks / total_checks, passed_checks, total_checks


def usage_from_value(value: Any) -> UsageSummary:
    if value is None:
        return UsageSummary()
    if isinstance(value, UsageSummary):
        return dataclasses.replace(value)
    if isinstance(value, dict):
        return UsageSummary(
            requests=int(value.get("requests", 0) or 0),
            input_tokens=int(value.get("input_tokens", 0) or 0),
            output_tokens=int(value.get("output_tokens", 0) or 0),
            total_tokens=int(value.get("total_tokens", 0) or 0),
        )
    return UsageSummary(
        requests=int(getattr(value, "requests", 0) or 0),
        input_tokens=int(getattr(value, "input_tokens", 0) or 0),
        output_tokens=int(getattr(value, "output_tokens", 0) or 0),
        total_tokens=int(getattr(value, "total_tokens", 0) or 0),
    )


def accumulate_usage(*items: Any) -> UsageSummary:
    total = UsageSummary()
    for item in items:
        usage = usage_from_value(item)
        total.requests += usage.requests
        total.input_tokens += usage.input_tokens
        total.output_tokens += usage.output_tokens
        total.total_tokens += usage.total_tokens
    return total


def to_jsonable(value: Any) -> Any:
    if dataclasses.is_dataclass(value):
        return {key: to_jsonable(item) for key, item in dataclasses.asdict(value).items()}
    if isinstance(value, BaseModel):
        return {key: to_jsonable(item) for key, item in value.model_dump().items()}
    if hasattr(value, "model_dump") and callable(getattr(value, "model_dump")):
        dumped = value.model_dump()
        if isinstance(dumped, dict):
            return {key: to_jsonable(item) for key, item in dumped.items()}
    if isinstance(value, dict):
        return {key: to_jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_jsonable(item) for item in value]
    if isinstance(value, tuple):
        return [to_jsonable(item) for item in value]
    if hasattr(value, "__dict__") and not isinstance(value, type):
        attrs = {
            key: to_jsonable(item)
            for key, item in vars(value).items()
            if not key.startswith("_")
        }
        if attrs:
            return attrs
    return value
