from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .live.runner import evaluate_suite as evaluate_grounding_suite
from .models import VariantSpec
from .progress import EvaluationProgress
from .live.scenarios import default_live_scenarios
from .static.runner import evaluate_suite as evaluate_workflow_suite
from .static.scenarios import default_scenarios as default_workflow_scenarios


def _slug(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "run"


def _variant_artifact_slug(variant: VariantSpec) -> str:
    return _slug(variant.model or variant.name or "run")


def _overall_score_summary(scenarios: list[dict[str, Any]]) -> dict[str, float]:
    if not scenarios:
        return {"avg": 0.0, "max": 0.0, "min": 0.0}

    avg_scores = [
        float(scenario.get("score_summary", {}).get("avg", 0.0) or 0.0)
        for scenario in scenarios
    ]
    min_scores = [
        float(scenario.get("score_summary", {}).get("min", 0.0) or 0.0)
        for scenario in scenarios
    ]
    max_scores = [
        float(scenario.get("score_summary", {}).get("max", 0.0) or 0.0)
        for scenario in scenarios
    ]

    return {
        "avg_of_avg": sum(avg_scores) / len(avg_scores),
        "avg_of_max": sum(max_scores) / len(max_scores),
        "avg_of_min": sum(min_scores) / len(min_scores),
    }


def _scenario_total_metric(scenarios: list[dict[str, Any]], key: str) -> int:
    return sum(int(scenario.get(key, 0) or 0) for scenario in scenarios)


def _overall_average_duration_seconds(scenarios: list[dict[str, Any]]) -> float:
    total_trials = sum(int(scenario.get("trial_count", 0) or 0) for scenario in scenarios)
    if total_trials <= 0:
        return 0.0
    weighted_total = sum(
        float(scenario.get("average_duration_seconds", 0.0) or 0.0) * int(scenario.get("trial_count", 0) or 0)
        for scenario in scenarios
    )
    return weighted_total / total_trials


def _write_model_summary(artifacts_dir: Path, variant: VariantSpec, scenarios: list[dict[str, Any]]) -> dict[str, Any]:
    model_dir = artifacts_dir / _variant_artifact_slug(variant)
    model_dir.mkdir(parents=True, exist_ok=True)
    summary = {
        "summary": {
            "overall_scenarios": len(scenarios),
            "overall_score_summary": _overall_score_summary(scenarios),
            "overall_average_duration_seconds": _overall_average_duration_seconds(scenarios),
            "total_input_tokens": _scenario_total_metric(scenarios, "total_input_tokens"),
            "total_output_tokens": _scenario_total_metric(scenarios, "total_output_tokens"),
        },
        "scenarios": [
            {
                "scenario_id": scenario["scenario_id"],
                "score_summary": scenario["score_summary"],
                "average_duration_seconds": scenario.get("average_duration_seconds", 0.0),
                "total_input_tokens": scenario.get("total_input_tokens", 0),
                "total_output_tokens": scenario.get("total_output_tokens", 0),
            }
            for scenario in scenarios
        ],
    }
    (model_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    return summary


def evaluate_all(
    variant: VariantSpec,
    *,
    trials: int = 1,
    artifacts_dir: Path,
    bibliography_path: Path | None = None,
    max_turns: int = 20,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    total_steps = trials * (len(default_workflow_scenarios()) + len(default_live_scenarios()))
    progress = EvaluationProgress(total=max(total_steps, 1))

    try:
        workflow_report = evaluate_workflow_suite(
            [variant],
            trials=trials,
            output_dir=artifacts_dir,
            backend=backend,
            backend_url=backend_url,
            api_key=api_key,
            progress=progress,
            write_comparison=False,
        )
        grounding_report = evaluate_grounding_suite(
            [variant],
            trials=trials,
            output_dir=artifacts_dir,
            bibliography_path=bibliography_path,
            max_turns=max_turns,
            backend=backend,
            backend_url=backend_url,
            api_key=api_key,
            progress=progress,
            write_comparison=False,
        )
    finally:
        progress.close()

    workflow_entry = (workflow_report.get("variants") or [{}])[0]
    grounding_entry = (grounding_report.get("variants") or [{}])[0]
    scenarios = list(workflow_entry.get("scenarios", [])) + list(grounding_entry.get("scenarios", []))
    return _write_model_summary(artifacts_dir, variant, scenarios)
