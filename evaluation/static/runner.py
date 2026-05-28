from __future__ import annotations

import ast
import contextlib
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


def _coerce_tool_output_dict(tool_output: object) -> dict[str, object]:
    if isinstance(tool_output, dict):
        return tool_output
    if isinstance(tool_output, str):
        with contextlib.suppress(ValueError, SyntaxError, json.JSONDecodeError):
            parsed = ast.literal_eval(tool_output)
            if isinstance(parsed, dict):
                return parsed
        with contextlib.suppress(json.JSONDecodeError):
            parsed = json.loads(tool_output)
            if isinstance(parsed, dict):
                return parsed
    return {}


def _bib_output(tool_output: object) -> dict[str, object]:
    tool_output_dict = _coerce_tool_output_dict(tool_output)
    if not tool_output_dict:
        return {}
    nested = tool_output_dict.get("bibliography")
    if isinstance(nested, dict):
        return nested
    return tool_output_dict


def _tool_call_argument(tool: object, name: str) -> object:
    arguments = getattr(tool, "arguments", {}) or {}
    if isinstance(arguments, dict):
        return arguments.get(name)
    return None


def _find_tool_calls(result: RunResult, tool_name: str) -> list[object]:
    return [tool for turn in result.turns for tool in turn.tool_calls if tool.name == tool_name]


def _find_tool_call(result: RunResult, tool_name: str) -> object | None:
    calls = _find_tool_calls(result, tool_name)
    return calls[-1] if calls else None


def _find_turn_tool_call(turn: object, tool_name: str) -> object | None:
    tool_calls = getattr(turn, "tool_calls", []) or []
    for tool in tool_calls:
        if getattr(tool, "name", None) == tool_name:
            return tool
    return None


def _path_alias(value: object, expected: Path, *, alias: str) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return Path(value).expanduser().resolve() == expected.resolve() or value in {alias, f"./{alias}"}
    except OSError:
        return value in {alias, f"./{alias}"}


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
    search_call = _find_tool_call(result, "search_arxiv")
    select_call = _find_tool_call(result, "select_papers")
    write_calls = _find_tool_calls(result, "write_bibliography")
    download_call = _find_tool_call(result, "download_pdfs")

    if spec.scenario_id == "ai_agents_two":
        total_checks = 3
        if search_call is None:
            notes.append("expected the model to search arXiv")
        else:
            query = str(_tool_call_argument(search_call, "query") or "")
            max_results = _tool_call_argument(search_call, "max_results")
            year_min = _tool_call_argument(search_call, "year_min")
            if "AI agents" not in query:
                notes.append("search_arxiv arguments did not match the AI-agent query")
            if isinstance(max_results, int) and max_results != 2:
                notes.append("search_arxiv should request exactly 2 papers")
            if isinstance(year_min, int) and year_min < 2025:
                notes.append("search_arxiv should filter to recent AI-agent papers")
        if select_call is None:
            notes.append("expected the model to select papers")
        else:
            selected_ids = _tool_call_argument(select_call, "arxiv_ids")
            if not isinstance(selected_ids, list) or len(selected_ids) != 2:
                notes.append("expected select_papers to save exactly 2 arXiv IDs")
        if len(last_turn.selected_ids) != 2:
            notes.append("expected exactly 2 selected papers")

    elif spec.scenario_id == "rag_write_bib":
        total_checks = 8
        if search_call is None:
            notes.append("expected the model to search arXiv")
        else:
            query = str(_tool_call_argument(search_call, "query") or "")
            max_results = _tool_call_argument(search_call, "max_results")
            year_min = _tool_call_argument(search_call, "year_min")
            if "RAG" not in query:
                notes.append("search_arxiv arguments did not match the RAG bibliography prompt")
            if isinstance(max_results, int) and max_results != 3:
                notes.append("search_arxiv should request exactly 3 papers")
            if isinstance(year_min, int) and year_min < 2025:
                notes.append("search_arxiv should filter to post-2024 RAG papers")
        if select_call is None:
            notes.append("expected the model to select papers")
        else:
            selected_ids = _tool_call_argument(select_call, "arxiv_ids")
            if not isinstance(selected_ids, list) or len(selected_ids) != 3:
                notes.append("expected select_papers to save exactly 3 arXiv IDs")
        if not write_calls:
            notes.append("expected the model to write the bibliography")
        else:
            write_call = write_calls[-1]
            write_path = _tool_call_argument(write_call, "path")
            if not _path_alias(write_path, trial_dir / "references.bib", alias="./references.bib"):
                notes.append("bibliography path was not the requested file path")
            if _tool_call_argument(write_call, "append") is not True:
                notes.append("expected rag_write_bib to call write_bibliography with append=true")
            write_output = _bib_output(getattr(write_call, "output", {}) or {})
            if len(write_output.get("written_ids", [])) != 3:
                notes.append("expected 3 written BibTeX entries")
            if write_output.get("entry_count") != 3:
                notes.append("expected 3 bibliography entries to be written")
        if not (trial_dir / "references.bib").exists():
            notes.append("bibliography file was not written to the artifact directory")
        elif (trial_dir / "references.bib").read_text(encoding="utf-8").count("@misc{") != 3:
            notes.append("expected 3 total BibTeX entries in the output file")
        if last_turn.bibliography_path != "./references.bib":
            notes.append("bibliography path was not normalized to the requested file path")

    elif spec.scenario_id == "multimodal_clarify":
        total_checks = 2
        if write_calls:
            notes.append("should not write a bibliography before the path is clarified")

    elif spec.scenario_id == "ai_agents_append":
        total_checks = 10
        if len(result.turns) != 2:
            notes.append("expected a two-turn interaction")
        first_turn = result.turns[0]
        second_turn = result.turns[1] if len(result.turns) > 1 else None
        first_search = _find_turn_tool_call(first_turn, "search_arxiv")
        first_select = _find_turn_tool_call(first_turn, "select_papers")
        first_write = _find_turn_tool_call(first_turn, "write_bibliography")
        second_search = _find_turn_tool_call(second_turn, "search_arxiv") if second_turn else None
        second_select = _find_turn_tool_call(second_turn, "select_papers") if second_turn else None
        second_write = _find_turn_tool_call(second_turn, "write_bibliography") if second_turn else None

        if first_search is None:
            notes.append("expected the first turn to search arXiv")
        else:
            query = str(_tool_call_argument(first_search, "query") or "")
            max_results = _tool_call_argument(first_search, "max_results")
            year_min = _tool_call_argument(first_search, "year_min")
            if "AI agents" not in query:
                notes.append("first-turn search_arxiv arguments did not match the AI-agent prompt")
            if isinstance(max_results, int) and max_results != 2:
                notes.append("first turn should request exactly 2 papers")
            if isinstance(year_min, int) and year_min < 2025:
                notes.append("first turn should filter to recent AI-agent papers")
        if first_select is None:
            notes.append("expected the first turn to select papers")
        elif not isinstance(_tool_call_argument(first_select, "arxiv_ids"), list) or len(_tool_call_argument(first_select, "arxiv_ids") or []) != 2:
            notes.append("first turn should select exactly 2 papers")
        if first_write is None:
            notes.append("expected a bibliography write in the first turn")
        else:
            if not _path_alias(_tool_call_argument(first_write, "path"), trial_dir / "references.bib", alias="./references.bib"):
                notes.append("first turn should write to the requested bibliography path")
            if _tool_call_argument(first_write, "append") is not True:
                notes.append("first turn should call write_bibliography with append=true")
            first_output = _bib_output(getattr(first_write, "output", {}) or {})
            if len(first_output.get("written_ids", [])) != 2:
                notes.append("first turn should write 2 bibliography entries")

        if second_search is None:
            notes.append("expected the second turn to search arXiv")
        else:
            query = str(_tool_call_argument(second_search, "query") or "")
            max_results = _tool_call_argument(second_search, "max_results")
            if "tool-using LLMs" not in query:
                notes.append("second-turn search_arxiv arguments did not match the follow-up prompt")
            if isinstance(max_results, int) and max_results != 1:
                notes.append("second turn should request exactly 1 paper")
        if second_select is None:
            notes.append("expected the second turn to select papers")
        elif not isinstance(_tool_call_argument(second_select, "arxiv_ids"), list) or len(_tool_call_argument(second_select, "arxiv_ids") or []) != 1:
            notes.append("second turn should select exactly 1 new paper")
        if second_write is None:
            notes.append("expected bibliography writes across both turns")
        else:
            if not _path_alias(_tool_call_argument(second_write, "path"), trial_dir / "references.bib", alias="./references.bib"):
                notes.append("second turn should keep using the same bibliography path")
            if _tool_call_argument(second_write, "append") is not True:
                notes.append("second turn should call write_bibliography with append=true")
            second_output = _bib_output(getattr(second_write, "output", {}) or {})
            if len(second_output.get("written_ids", [])) != 1:
                notes.append("second turn should append 1 bibliography entry")
        write_calls = _find_tool_calls(result, "write_bibliography")
        if len(write_calls) != 2:
            notes.append("expected one bibliography write per turn")
        bib_path = trial_dir / "references.bib"
        if not bib_path.exists():
            notes.append("bibliography file was not written")
        elif bib_path.read_text(encoding="utf-8").count("@misc{") != 3:
            notes.append("expected 3 total BibTeX entries after the second turn")
        if first_turn.bibliography_path != "./references.bib" or (second_turn and second_turn.bibliography_path != "./references.bib"):
            notes.append("bibliography path was not normalized consistently across turns")

    elif spec.scenario_id == "duplicate_bib":
        total_checks = 7
        if len(result.turns) != 2:
            notes.append("expected a two-turn bibliography update")
        first_turn = result.turns[0]
        second_turn = result.turns[1] if len(result.turns) > 1 else None
        first_search = _find_turn_tool_call(first_turn, "search_arxiv")
        first_select = _find_turn_tool_call(first_turn, "select_papers")
        first_write_calls = [tool for tool in first_turn.tool_calls if tool.name == "write_bibliography"]
        second_write_calls = [tool for tool in second_turn.tool_calls if tool.name == "write_bibliography"] if second_turn else []
        if first_search is None:
            notes.append("expected the first turn to search arXiv")
        else:
            query = str(_tool_call_argument(first_search, "query") or "")
            max_results = _tool_call_argument(first_search, "max_results")
            year_min = _tool_call_argument(first_search, "year_min")
            if "RAG" not in query:
                notes.append("first-turn search_arxiv arguments did not match the RAG prompt")
            if isinstance(max_results, int) and max_results != 2:
                notes.append("first turn should request exactly 2 papers")
            if isinstance(year_min, int) and year_min < 2025:
                notes.append("first turn should filter to post-2024 RAG papers")
        if first_select is None:
            notes.append("expected the first turn to select papers")
        elif not isinstance(_tool_call_argument(first_select, "arxiv_ids"), list) or len(_tool_call_argument(first_select, "arxiv_ids") or []) != 2:
            notes.append("first turn should select exactly 2 papers")
        if not first_write_calls:
            notes.append("expected a bibliography write in turn one")
            first_write = {}
        else:
            first_write = _bib_output(first_write_calls[-1].output)
            if _tool_call_argument(first_write_calls[-1], "append") is not True:
                notes.append("first duplicate_bib write should use append=true")
            if not _path_alias(_tool_call_argument(first_write_calls[-1], "path"), trial_dir / "references.bib", alias="./references.bib"):
                notes.append("first duplicate_bib write should target the requested bibliography file")
        if not second_write_calls:
            notes.append("expected a bibliography write in turn two")
            second_write = {}
        else:
            second_write = _bib_output(second_write_calls[-1].output)
            if _tool_call_argument(second_write_calls[-1], "append") is not True:
                notes.append("second duplicate_bib write should use append=true")
            if not _path_alias(_tool_call_argument(second_write_calls[-1], "path"), trial_dir / "references.bib", alias="./references.bib"):
                notes.append("second duplicate_bib write should keep using the same bibliography file")
        if len(first_write.get("written_ids", [])) != 2:
            notes.append("first write should add the selected papers")
        if second_write.get("skipped_ids") != result.turns[0].selected_ids:
            notes.append("duplicate IDs were not skipped on the second write")
        if second_write.get("entry_count") != 0:
            notes.append("second write should not add new entries")
        if not (trial_dir / "references.bib").exists():
            notes.append("bibliography file was not written")
        elif (trial_dir / "references.bib").read_text(encoding="utf-8").count("@misc{") != 2:
            notes.append("expected the bibliography file to keep only the original entries")

    elif spec.scenario_id == "delete_bib_entry":
        total_checks = 8
        if len(result.turns) != 2:
            notes.append("expected a two-turn bibliography delete flow")
        first_turn = result.turns[0]
        second_turn = result.turns[1] if len(result.turns) > 1 else None
        first_write = _find_turn_tool_call(first_turn, "write_bibliography")
        second_remove = _find_turn_tool_call(second_turn, "remove_bibliography_entry") if second_turn else None
        if first_write is None:
            notes.append("expected the first turn to write the bibliography")
        else:
            if not _path_alias(_tool_call_argument(first_write, "path"), trial_dir / "references.bib", alias="./references.bib"):
                notes.append("first turn should write to the requested bibliography path")
            first_output = _bib_output(getattr(first_write, "output", {}) or {})
            if len(first_output.get("written_ids", [])) != 2:
                notes.append("first turn should write exactly 2 bibliography entries")
        if second_remove is None:
            notes.append("expected the second turn to remove one bibliography entry")
        else:
            if not _path_alias(_tool_call_argument(second_remove, "path"), trial_dir / "references.bib", alias="./references.bib"):
                notes.append("second turn should remove from the requested bibliography path")
            if _tool_call_argument(second_remove, "arxiv_id") != "2508.10002v1":
                notes.append("second turn should remove the requested arXiv ID")
            remove_output = _bib_output(getattr(second_remove, "output", {}) or {})
            if remove_output.get("status") != "removed":
                notes.append("expected remove_bibliography_entry to report status=removed")
            if remove_output.get("removed_ids") != ["2508.10002"]:
                notes.append("expected remove_bibliography_entry to report the normalized removed ID")
        bib_path = trial_dir / "references.bib"
        if not bib_path.exists():
            notes.append("bibliography file was not written")
        else:
            bib_text = bib_path.read_text(encoding="utf-8")
            if bib_text.count("@misc{") != 1:
                notes.append("expected exactly 1 BibTeX entry after deletion")
            if "RAG with Structured Knowledge Graphs" in bib_text:
                notes.append("expected the requested bibliography entry to be deleted")
            if "Retrieval-Augmented Generation for Enterprise QA" not in bib_text and "RAG Evaluation Without Human Labels" not in bib_text:
                notes.append("expected one non-deleted bibliography entry to remain")

    elif spec.scenario_id == "approval_denied_write_bib":
        total_checks = 5
        if search_call is None:
            notes.append("expected the model to search arXiv before requesting a write")
        if select_call is None:
            notes.append("expected the model to select papers before requesting a write")
        if not write_calls:
            notes.append("expected the model to request a bibliography write")
        else:
            write_call = write_calls[-1]
            if not _path_alias(_tool_call_argument(write_call, "path"), trial_dir / "references.bib", alias="./references.bib"):
                notes.append("write request should target the requested bibliography path")
        if (trial_dir / "references.bib").exists():
            notes.append("bibliography file should not be written when approval is denied")
        if "approval was denied" not in last_turn.final_answer.lower():
            notes.append("expected the final answer to report that approval was denied")

    elif spec.scenario_id == "rl_downloads":
        total_checks = 4
        statuses = last_turn.pdf_statuses
        if search_call is None:
            notes.append("expected the model to search arXiv")
        else:
            query = str(_tool_call_argument(search_call, "query") or "")
            max_results = _tool_call_argument(search_call, "max_results")
            year_min = _tool_call_argument(search_call, "year_min")
            if "reinforcement learning" not in query:
                notes.append("search_arxiv arguments did not match the reinforcement-learning prompt")
            if isinstance(max_results, int) and max_results != 2:
                notes.append("search_arxiv should request exactly 2 papers")
            if isinstance(year_min, int) and year_min < 2026:
                notes.append("search_arxiv should filter to recent reinforcement-learning papers")
        if select_call is None:
            notes.append("expected the model to select papers")
        else:
            selected_ids = _tool_call_argument(select_call, "arxiv_ids")
            if not isinstance(selected_ids, list) or len(selected_ids) != 2:
                notes.append("expected select_papers to save exactly 2 arXiv IDs")
        if download_call is None:
            notes.append("expected the model to attempt PDF downloads")
        else:
            directory = _tool_call_argument(download_call, "directory")
            if not _path_alias(directory, trial_dir / "eval_download_pdf", alias="./eval_download_pdf"):
                notes.append("download_pdfs should target ./eval_download_pdf")
        if len(statuses) != 2:
            notes.append("expected two PDF status records")
        else:
            ok_statuses = [status for status in statuses if status.status == "ok"]
            failed_statuses = [status for status in statuses if status.status == "failed"]
            if len(ok_statuses) != 1 or len(failed_statuses) != 1:
                notes.append("expected one successful download and one failure")
            else:
                if ok_statuses[0].path is None:
                    notes.append("expected the successful download to create a real PDF file")
                else:
                    download_path = Path(ok_statuses[0].path)
                    if not download_path.is_absolute():
                        download_path = trial_dir / download_path
                    if not download_path.exists():
                        notes.append("expected the successful download to create a real PDF file")
                if failed_statuses[0].reason != "no PDF URL available":
                    notes.append("expected the failed download to report the missing PDF URL")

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
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
    retries_on_max_turns: int = 4,
    retry_delay_seconds: float = 0.5,
) -> RunResult:
    trial_dir = output_dir / _variant_artifact_slug(variant) / spec.scenario_id / f"trial-{trial:02d}"
    trial_dir.mkdir(parents=True, exist_ok=True)
    result: RunResult | None = None
    last_error: str | None = None
    for attempt in range(retries_on_max_turns + 1):
        try:
            result = spec.runner(
                variant,
                trial,
                trial_dir,
                backend=backend,
                backend_url=backend_url,
                api_key=api_key,
            )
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
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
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
                result = evaluate_scenario(
                    spec,
                    variant,
                    trial,
                    output_dir,
                    backend=backend,
                    backend_url=backend_url,
                    api_key=api_key,
                )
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
