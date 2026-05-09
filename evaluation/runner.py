from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable, Any

from .live.runner import evaluate_suite as evaluate_grounding_suite
from .models import VariantSpec, to_jsonable
from .progress import EvaluationProgress
from .live.scenarios import default_live_scenarios
from .static.runner import evaluate_suite as evaluate_workflow_suite
from .static.scenarios import default_scenarios as default_workflow_scenarios


def _slug(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "run"


def _variant_key(variant: dict[str, Any]) -> str:
    return str(variant.get("model") or variant.get("name") or "")


def _report_variant(variant: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in variant.items() if key != "name"}


def _variant_artifact_slug_from_dict(variant: dict[str, Any]) -> str:
    return _slug(str(variant.get("model") or variant.get("name") or "run"))


def _scenario_scores(entry: dict[str, Any]) -> list[float]:
    return [
        float(scenario.get("score_summary", {}).get("avg", 0.0) or 0.0)
        for scenario in entry.get("scenarios", [])
    ]


def _score_summary(scores: list[float]) -> dict[str, float]:
    if not scores:
        return {"avg": 0.0, "max": 0.0, "min": 0.0}
    return {
        "avg": sum(scores) / len(scores),
        "max": max(scores),
        "min": min(scores),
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

def _merge_variant_entries(
    workflow_variants: list[dict[str, Any]],
    grounding_variants: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    workflow_by_name = {
        _variant_key(entry["variant"]): entry
        for entry in workflow_variants
    }
    grounding_by_name = {
        _variant_key(entry["variant"]): entry
        for entry in grounding_variants
    }

    merged: list[dict[str, Any]] = []
    for variant_name in sorted(set(workflow_by_name) | set(grounding_by_name)):
        workflow_entry = workflow_by_name.get(variant_name, {"variant": {"model": variant_name}, "scenarios": []})
        grounding_entry = grounding_by_name.get(variant_name, {"variant": {"model": variant_name}, "scenarios": []})
        variant = workflow_entry.get("variant") or grounding_entry.get("variant") or {"model": variant_name}
        scenarios = list(workflow_entry.get("scenarios", [])) + list(grounding_entry.get("scenarios", []))
        merged.append(
            {
                "variant": _report_variant(variant),
                "scenarios": scenarios,
                "summary": {
                    "overall_scenarios": len(scenarios),
                    "overall_score_summary": _score_summary(_scenario_scores({"scenarios": scenarios})),
                    "overall_average_duration_seconds": _overall_average_duration_seconds(scenarios),
                    "total_input_tokens": _scenario_total_metric(scenarios, "total_input_tokens"),
                    "total_output_tokens": _scenario_total_metric(scenarios, "total_output_tokens"),
                },
            }
        )
    return merged


def _write_model_summaries(artifacts_dir: Path, merged_variants: list[dict[str, Any]]) -> None:
    for entry in merged_variants:
        variant = entry["variant"]
        model_dir = artifacts_dir / _variant_artifact_slug_from_dict(variant)
        model_dir.mkdir(parents=True, exist_ok=True)
        summary = {
            "variant": variant,
            "summary": entry["summary"],
            "scenarios": [
                {
                    "scenario_id": scenario["scenario_id"],
                    "score_summary": scenario["score_summary"],
                    "average_duration_seconds": scenario.get("average_duration_seconds", 0.0),
                    "total_input_tokens": scenario.get("total_input_tokens", 0),
                    "total_output_tokens": scenario.get("total_output_tokens", 0),
                }
                for scenario in entry["scenarios"]
            ],
        }
        (model_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")


def evaluate_all(
    variants: Iterable[VariantSpec],
    *,
    trials: int = 1,
    artifacts_dir: Path,
    output_path: Path,
    bibliography_path: Path | None = None,
    max_turns: int = 20,
) -> dict[str, Any]:
    variant_list = list(variants)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    total_steps = len(variant_list) * trials * (len(default_workflow_scenarios()) + len(default_live_scenarios()))
    progress = EvaluationProgress(total=max(total_steps, 1))

    try:
        workflow_report = evaluate_workflow_suite(
            variant_list,
            trials=trials,
            output_dir=artifacts_dir,
            progress=progress,
            write_comparison=False,
        )
        grounding_report = evaluate_grounding_suite(
            variant_list,
            trials=trials,
            output_dir=artifacts_dir,
            bibliography_path=bibliography_path,
            max_turns=max_turns,
            progress=progress,
            write_comparison=False,
        )
    finally:
        progress.close()

    merged_variants = _merge_variant_entries(
        list(workflow_report.get("variants", [])),
        list(grounding_report.get("variants", [])),
    )
    _write_model_summaries(artifacts_dir, merged_variants)

    report = {
        "artifacts_dir": str(artifacts_dir),
        "variants": merged_variants,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(to_jsonable(report), indent=2, sort_keys=True), encoding="utf-8")
    return report
