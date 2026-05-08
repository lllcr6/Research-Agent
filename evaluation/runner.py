from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable, Any

from .live.runner import evaluate_suite as evaluate_grounding_suite
from .models import VariantSpec, to_jsonable
from .progress import EvaluationProgress
from .static.runner import evaluate_suite as evaluate_workflow_suite
from .static.scenarios import default_scenarios as default_workflow_scenarios
from .live.scenarios import default_live_scenarios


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


def _annotate_scenarios(scenarios: list[dict[str, Any]], evaluation_type: str) -> list[dict[str, Any]]:
    annotated: list[dict[str, Any]] = []
    for scenario in scenarios:
        enriched = dict(scenario)
        enriched["evaluation_type"] = evaluation_type
        annotated.append(enriched)
    return annotated


def _scenario_passes(entry: dict[str, Any]) -> tuple[int, int]:
    scenarios = entry.get("scenarios", [])
    total = len(scenarios)
    passed = sum(1 for scenario in scenarios if float(scenario.get("pass_at_k", {}).get("1", 0.0)) >= 1.0)
    return passed, total


def _scenario_total_duration(scenarios: list[dict[str, Any]]) -> float:
    return sum(float(scenario.get("total_duration_seconds", 0.0) or 0.0) for scenario in scenarios)


def _scenario_total_metric(scenarios: list[dict[str, Any]], key: str) -> int:
    return sum(int(scenario.get(key, 0) or 0) for scenario in scenarios)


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
        workflow_scenarios = _annotate_scenarios(list(workflow_entry.get("scenarios", [])), "workflow")
        grounding_scenarios = _annotate_scenarios(list(grounding_entry.get("scenarios", [])), "grounding")
        scenarios = workflow_scenarios + grounding_scenarios
        workflow_passed, workflow_total = _scenario_passes({"scenarios": workflow_scenarios})
        grounding_passed, grounding_total = _scenario_passes({"scenarios": grounding_scenarios})
        merged.append(
            {
                "variant": _report_variant(variant),
                "scenarios": scenarios,
                "summary": {
                    "workflow_passed": workflow_passed,
                    "workflow_total": workflow_total,
                    "grounding_passed": grounding_passed,
                    "grounding_total": grounding_total,
                    "overall_passed": workflow_passed + grounding_passed,
                    "overall_total": workflow_total + grounding_total,
                    "total_duration_seconds": _scenario_total_duration(scenarios),
                    "total_requests": _scenario_total_metric(scenarios, "total_requests"),
                    "total_input_tokens": _scenario_total_metric(scenarios, "total_input_tokens"),
                    "total_output_tokens": _scenario_total_metric(scenarios, "total_output_tokens"),
                    "total_tokens": _scenario_total_metric(scenarios, "total_tokens"),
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
                    "evaluation_type": scenario.get("evaluation_type"),
                    "pass_at_k": scenario["pass_at_k"],
                    "total_duration_seconds": scenario.get("total_duration_seconds", 0.0),
                    "total_requests": scenario.get("total_requests", 0),
                    "total_input_tokens": scenario.get("total_input_tokens", 0),
                    "total_output_tokens": scenario.get("total_output_tokens", 0),
                    "total_tokens": scenario.get("total_tokens", 0),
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
