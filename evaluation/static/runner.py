from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Iterable

from agents.exceptions import MaxTurnsExceeded

from ..history_export import export_history_sqlite_to_json
from ..metrics import normalized_score, summarize_scores
from ..models import RunResult, VariantSpec, accumulate_usage, to_jsonable
from ..progress import EvaluationProgress
from .scenarios import ScenarioSpec, default_scenarios


def _slug(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "run"


def _variant_artifact_slug(variant: VariantSpec) -> str:
    return _slug(variant.model or variant.name)


def _tool_names(result: RunResult) -> list[str]:
    names: list[str] = []
    for turn in result.turns:
        names.extend(tool.name for tool in turn.tool_calls)
    return names


def _has_tool(result: RunResult, tool_name: str) -> bool:
    return any(tool.name == tool_name for turn in result.turns for tool in turn.tool_calls)


def _tool_calls(result: RunResult, tool_name: str) -> list[object]:
    return [tool for turn in result.turns for tool in turn.tool_calls if tool.name == tool_name]


def _bib_output(tool_output: dict[str, object]) -> dict[str, object]:
    nested = tool_output.get("bibliography")
    if isinstance(nested, dict):
        return nested
    return tool_output


def _trial_token_totals(trials: list[dict[str, object]]) -> dict[str, int]:
    usage = accumulate_usage(*(trial.get("usage") for trial in trials))
    return {
        "total_input_tokens": usage.input_tokens,
        "total_output_tokens": usage.output_tokens,
    }


def _average_trial_duration(trials: list[dict[str, object]]) -> float:
    if not trials:
        return 0.0
    total_duration = sum(float(trial.get("duration_seconds", 0.0) or 0.0) for trial in trials)
    return total_duration / len(trials)


def _validate_result(
    spec: ScenarioSpec,
    result: RunResult,
    trial_dir: Path,
) -> tuple[bool, list[str], int, int]:
    notes: list[str] = []
    if not result.turns:
        return False, ["scenario produced no completed turns"], 0, 1
    last_turn = result.turns[-1]
    total_checks = 0

    if spec.scenario_id == "ai_agents_two":
        total_checks = 3
        if not _has_tool(result, "search_arxiv"):
            notes.append("expected the model to search arXiv")
        if not _has_tool(result, "select_papers"):
            notes.append("expected the model to select papers")
        if len(last_turn.selected_ids) != 2:
            notes.append("expected exactly 2 selected papers")

    elif spec.scenario_id == "rag_write_bib":
        total_checks = 8
        if not _has_tool(result, "search_arxiv"):
            notes.append("expected the model to search arXiv")
        if not _has_tool(result, "select_papers"):
            notes.append("expected the model to select papers")
        if not _has_tool(result, "set_bibliography_path"):
            notes.append("expected the model to persist the explicit bibliography path")
        if not _has_tool(result, "write_bibliography"):
            notes.append("expected the model to write the bibliography")
        if last_turn.bibliography_path != "./references.bib":
            notes.append("bibliography path was not the requested file path")
        write_calls = _tool_calls(result, "write_bibliography")
        if not write_calls:
            notes.append("missing bibliography write output")
        else:
            if write_calls[-1].arguments.get("append") is not True:
                notes.append("expected rag_write_bib to call write_bibliography with append=true")
            if len(_bib_output(write_calls[-1].output).get("written_ids", [])) != 3:
                notes.append("expected 3 written BibTeX entries")
        if not (trial_dir / "references.bib").exists():
            notes.append("bibliography file was not written to the artifact directory")

    elif spec.scenario_id == "multimodal_clarify":
        total_checks = 2
        if _has_tool(result, "set_bibliography_path"):
            notes.append("should not set a bibliography path before the path is clarified")
        if _has_tool(result, "write_bibliography"):
            notes.append("should not write a bibliography before the path is clarified")

    elif spec.scenario_id == "ai_agents_append":
        total_checks = 10
        if len(result.turns) != 2:
            notes.append("expected a two-turn interaction")
        if not _has_tool(result, "search_arxiv"):
            notes.append("expected the model to search arXiv")
        if not _has_tool(result, "select_papers"):
            notes.append("expected the model to select papers")
        if not _has_tool(result, "write_bibliography"):
            notes.append("expected bibliography writes across both turns")
        if result.turns[0].bibliography_path != "./references.bib":
            notes.append("first turn should persist the requested bibliography path")
        if result.turns[1].bibliography_path != "./references.bib":
            notes.append("second turn should keep using the same bibliography path")
        write_calls = _tool_calls(result, "write_bibliography")
        if len(write_calls) != 2:
            notes.append("expected one bibliography write per turn")
        else:
            first_write = _bib_output(write_calls[0].output)
            second_write = _bib_output(write_calls[1].output)
            if write_calls[0].arguments.get("append") is not True:
                notes.append("first turn should call write_bibliography with append=true")
            if write_calls[1].arguments.get("append") is not True:
                notes.append("second turn should call write_bibliography with append=true")
            if len(first_write.get("written_ids", [])) != 2:
                notes.append("first turn should write 2 bibliography entries")
            if len(second_write.get("written_ids", [])) != 1:
                notes.append("second turn should append 1 bibliography entry")
        bib_path = trial_dir / "references.bib"
        if not bib_path.exists():
            notes.append("bibliography file was not written")
        elif bib_path.read_text(encoding="utf-8").count("@misc{") != 3:
            notes.append("expected 3 total BibTeX entries after the second turn")

    elif spec.scenario_id == "duplicate_bib":
        total_checks = 7
        if len(result.turns) != 2:
            notes.append("expected a two-turn bibliography update")
        first_write_calls = [tool for tool in result.turns[0].tool_calls if tool.name == "write_bibliography"]
        second_write_calls = [tool for tool in result.turns[1].tool_calls if tool.name == "write_bibliography"]
        if not first_write_calls:
            notes.append("expected a bibliography write in turn one")
            first_write = {}
        else:
            first_write = _bib_output(first_write_calls[-1].output)
            if first_write_calls[-1].arguments.get("append") is not True:
                notes.append("first duplicate_bib write should use append=true")
        if not second_write_calls:
            notes.append("expected a bibliography write in turn two")
            second_write = {}
        else:
            second_write = _bib_output(second_write_calls[-1].output)
            if second_write_calls[-1].arguments.get("append") is not True:
                notes.append("second duplicate_bib write should use append=true")
        if len(first_write.get("written_ids", [])) != 2:
            notes.append("first write should add the selected papers")
        if second_write.get("skipped_ids") != result.turns[0].selected_ids:
            notes.append("duplicate IDs were not skipped on the second write")
        if second_write.get("entry_count") != 0:
            notes.append("second write should not add new entries")
        if not (trial_dir / "references.bib").exists():
            notes.append("bibliography file was not written")

    elif spec.scenario_id == "rl_downloads":
        total_checks = 4
        statuses = last_turn.pdf_statuses
        if not _has_tool(result, "search_arxiv"):
            notes.append("expected the model to search arXiv")
        if not _has_tool(result, "select_papers"):
            notes.append("expected the model to select papers")
        if not _has_tool(result, "download_pdfs"):
            notes.append("expected the model to attempt PDF downloads")
        if len(statuses) != 2:
            notes.append("expected two PDF status records")

    if total_checks == 0:
        total_checks = 1

    passed_checks = max(total_checks - len(notes), 0)
    return not notes, notes, passed_checks, total_checks


def _failed_result(
    spec: ScenarioSpec,
    variant: VariantSpec,
    trial: int,
    note: str,
) -> RunResult:
    return RunResult(
        scenario_id=spec.scenario_id,
        scenario_title=spec.title,
        variant=variant,
        trial=trial,
        turns=[],
        passed=False,
        normalized_score=0.0,
        passed_checks=0,
        total_checks=1,
        execution_mode="agent_static",
        duration_seconds=0.0,
        validation_notes=[note],
    )


def evaluate_scenario(
    spec: ScenarioSpec,
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    retries_on_max_turns: int = 4,
    retry_delay_seconds: float = 0.5,
) -> RunResult:
    trial_dir = output_dir / _variant_artifact_slug(variant) / spec.scenario_id / f"trial-{trial:02d}"
    trial_dir.mkdir(parents=True, exist_ok=True)
    result: RunResult | None = None
    last_error: str | None = None
    for attempt in range(retries_on_max_turns + 1):
        try:
            result = spec.runner(variant, trial, trial_dir)
            break
        except MaxTurnsExceeded as exc:
            last_error = f"max turns exceeded on attempt {attempt + 1}: {exc}"
            if attempt < retries_on_max_turns:
                time.sleep(retry_delay_seconds)
                continue
            result = _failed_result(
                spec,
                variant,
                trial,
                f"max turns exceeded after {retries_on_max_turns + 1} attempt(s): {exc}",
            )
            break
        except Exception as exc:
            result = _failed_result(spec, variant, trial, f"scenario execution error: {exc}")
            break

    if result is None:
        result = _failed_result(spec, variant, trial, last_error or "scenario execution produced no result")
    passed, notes, passed_checks, total_checks = _validate_result(spec, result, trial_dir)
    combined_notes = list(result.validation_notes)
    combined_notes.extend(notes)
    result.passed = passed and not result.validation_notes
    if result.validation_notes:
        passed_checks = 0
        total_checks = max(total_checks, 1)
    result.validation_notes = combined_notes
    result.passed_checks = passed_checks
    result.total_checks = total_checks
    result.normalized_score = normalized_score(passed_checks, total_checks)
    (trial_dir / "run.json").write_text(json.dumps(to_jsonable(result), indent=2, sort_keys=True), encoding="utf-8")
    export_history_sqlite_to_json(trial_dir / "history.sqlite", trial_dir / "history.json")
    return result


def evaluate_suite(
    variants: Iterable[VariantSpec],
    scenarios: Iterable[ScenarioSpec] | None = None,
    *,
    trials: int = 1,
    output_dir: Path,
    progress: EvaluationProgress | None = None,
    write_comparison: bool = True,
) -> dict[str, object]:
    scenario_list = list(scenarios or default_scenarios())
    variant_list = list(variants)
    output_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {"variants": []}

    for variant in variant_list:
        variant_entry: dict[str, object] = {"variant": to_jsonable(variant), "scenarios": []}
        for spec in scenario_list:
            trial_artifacts: list[dict[str, object]] = []
            for trial in range(1, trials + 1):
                result = evaluate_scenario(spec, variant, trial, output_dir)
                trial_artifacts.append(to_jsonable(result))
                if progress is not None:
                    progress.update(f"workflow:{variant.name}:{spec.scenario_id}:trial-{trial:02d}")
            trial_scores = [float(trial.get("normalized_score", 0.0) or 0.0) for trial in trial_artifacts]
            variant_entry["scenarios"].append(
                {
                    "scenario_id": spec.scenario_id,
                    "title": spec.title,
                    "score_summary": summarize_scores(trial_scores),
                    "average_duration_seconds": _average_trial_duration(trial_artifacts),
                    "trial_count": len(trial_artifacts),
                    **_trial_token_totals(trial_artifacts),
                    "trials": trial_artifacts,
                }
            )
        report["variants"].append(variant_entry)

    if write_comparison:
        (output_dir / "comparison.json").write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report
