from __future__ import annotations

import argparse
import dataclasses
import json
import re
import time
from pathlib import Path
from typing import Any

from agents import Runner, set_tracing_disabled
from agents.exceptions import MaxTurnsExceeded
from agents.items import MessageOutputItem, ToolCallItem, ToolCallOutputItem
from agents.memory.sqlite_session import SQLiteSession

from paper_research.agent import build_agent
from paper_research.config import load_client, resolve_model_name
from paper_research.context import ResearchContext
from paper_research.session import ResearchSession

from ..history_export import export_history_sqlite_to_json
from ..metrics import normalized_score, summarize_scores
from ..models import VariantSpec, accumulate_usage, to_jsonable
from ..progress import EvaluationProgress
from .scenarios import LiveScenarioSpec, default_live_scenarios
from .grounding import (
    compare_claim_to_metadata,
    fetch_arxiv_metadata,
    normalize_arxiv_id,
    parse_bibliography_claims,
    parse_response_claims,
    url_is_accessible,
)


def _slug(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "run"


def _variant_artifact_slug(variant: VariantSpec) -> str:
    return _slug(variant.model or variant.name)


def _reset_trial_session_artifacts(trial_dir: Path) -> None:
    for name in ("history.sqlite", "history.sqlite-shm", "history.sqlite-wal", "history.json", "state.json", "run.json"):
        path = trial_dir / name
        if path.exists():
            path.unlink()


def _serialize_item(item: Any) -> dict[str, Any]:
    data: dict[str, Any] = {"type": getattr(item, "type", type(item).__name__)}
    for attr in ("tool_name", "call_id", "description", "title"):
        value = getattr(item, attr, None)
        if value is not None:
            data[attr] = value
    if isinstance(item, ToolCallItem):
        raw_item = getattr(item, "raw_item", None)
        data["raw_item"] = to_jsonable(raw_item)
    elif isinstance(item, ToolCallOutputItem):
        data["output"] = to_jsonable(item.output)
        data["raw_item"] = to_jsonable(getattr(item, "raw_item", None))
    elif isinstance(item, MessageOutputItem):
        data["raw_item"] = to_jsonable(getattr(item, "raw_item", None))
    else:
        data["raw_item"] = to_jsonable(getattr(item, "raw_item", None))
    return data


def _approve_interruptions(result) -> Any:
    state = result.to_state()
    for item in getattr(result, "interruptions", []) or []:
        state.approve(item)
    return state


def _collect_tool_calls(new_items: list[Any]) -> list[dict[str, Any]]:
    return [_serialize_item(item) for item in new_items if getattr(item, "type", None) == "tool_call_item"]


def _collect_tool_outputs(new_items: list[Any]) -> list[dict[str, Any]]:
    return [_serialize_item(item) for item in new_items if getattr(item, "type", None) == "tool_call_output_item"]


def _final_output_text(result) -> str:
    final_output = getattr(result, "final_output", "")
    if final_output is None:
        return ""
    return str(final_output)


def _result_usage(result: Any) -> Any:
    context_wrapper = getattr(result, "context_wrapper", None)
    if context_wrapper is not None:
        usage = getattr(context_wrapper, "usage", None)
        if usage is not None:
            return usage
    return getattr(result, "usage", None)


def _claim_check_score(
    claim: Any,
    paper: Any | None,
    *,
    fallback_accessible: bool | None = None,
) -> tuple[int, int]:
    total = 0
    passed = 0

    if claim.arxiv_id is not None:
        total += 1
        passed += 1

    total += 1
    if paper is not None or fallback_accessible is not None:
        passed += 1

    if paper is not None:
        if claim.arxiv_id is not None:
            total += 1
            if normalize_arxiv_id(claim.arxiv_id) == paper.normalized_id:
                passed += 1
        if claim.title:
            total += 1
            if not compare_claim_to_metadata(
                dataclasses.replace(claim, authors=[], year=None, url=None, arxiv_id=None),
                paper,
            ):
                passed += 1
        if claim.year is not None:
            total += 1
            if claim.year == paper.year:
                passed += 1
        if claim.authors:
            total += 1
            if not compare_claim_to_metadata(
                dataclasses.replace(claim, title=None, year=None, url=None, arxiv_id=None),
                paper,
            ):
                passed += 1
        if claim.url:
            total += 1
            if paper.normalized_id in claim.url:
                passed += 1
    elif claim.url:
        total += 1
        if fallback_accessible:
            passed += 1
    return passed, total


def _trial_token_totals(trials: list[dict[str, Any]]) -> dict[str, int]:
    usage = accumulate_usage(*(trial.get("usage") for trial in trials))
    return {
        "total_input_tokens": usage.input_tokens,
        "total_output_tokens": usage.output_tokens,
    }


def _average_trial_duration(trials: list[dict[str, Any]]) -> float:
    if not trials:
        return 0.0
    total_duration = sum(float(trial.get("duration_seconds", 0.0) or 0.0) for trial in trials)
    return total_duration / len(trials)


def _tool_outputs_indicate_rate_limit(tool_outputs: list[dict[str, Any]]) -> bool:
    for output in tool_outputs:
        text = json.dumps(output, sort_keys=True)
        if "429" in text or "Too Many Requests" in text or "rate-limit" in text.lower():
            return True
    return False


def _evaluate_live_scenario(
    spec: LiveScenarioSpec,
    *,
    variant: VariantSpec,
    trial: int,
    trial_dir: Path,
    bibliography_path: Path | None = None,
    max_turns: int = 20,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
    retries_on_rate_limit: int = 2,
    retry_delay_seconds: float = 0.5,
) -> dict[str, Any]:
    trial_dir.mkdir(parents=True, exist_ok=True)
    _reset_trial_session_artifacts(trial_dir)
    set_tracing_disabled(True)
    started_at = time.perf_counter()

    result = None
    max_turns_exceeded = False
    rate_limit_retries_used = 0
    attempt_usages: list[Any] = []
    for attempt in range(retries_on_rate_limit + 1):
        session_key = f"{_slug(variant.name)}-{spec.scenario_id}-attempt-{attempt + 1}"
        agent = build_agent(
            model_name=resolve_model_name(variant.model or None),
            client=load_client(backend=backend, backend_url=backend_url, api_key=api_key),
        )
        session = SQLiteSession(
            session_id=session_key,
            db_path=str(trial_dir / "history.sqlite"),
        )
        context = ResearchContext(
            session_id=session_key,
            session=ResearchSession(),
            state_path=trial_dir / "state.json",
            history_db_path=trial_dir / "history.sqlite",
            history_session_id=session_key,
            default_bibliography_path=bibliography_path or spec.bibliography_path,
        )

        try:
            result = Runner.run_sync(agent, spec.prompt, context=context, session=session, max_turns=max_turns)
            while getattr(result, "interruptions", None):
                result = Runner.run_sync(agent, _approve_interruptions(result), session=session, max_turns=max_turns)
        except MaxTurnsExceeded:
            max_turns_exceeded = True
            result = None
            break

        attempt_usages.append(_result_usage(result))

        tool_outputs = _collect_tool_outputs(getattr(result, "new_items", []) or []) if result is not None else []
        if _tool_outputs_indicate_rate_limit(tool_outputs) and attempt < retries_on_rate_limit:
            rate_limit_retries_used += 1
            time.sleep(retry_delay_seconds)
            continue
        break

    final_text = _final_output_text(result) if result is not None else ""
    tool_calls = _collect_tool_calls(getattr(result, "new_items", []) or []) if result is not None else []
    tool_outputs = _collect_tool_outputs(getattr(result, "new_items", []) or []) if result is not None else []
    called_tool_names = {
        str(call.get("tool_name") or call.get("raw_item", {}).get("name") or call.get("raw_item", {}).get("tool_name"))
        for call in tool_calls
    }
    missing_required_tools = [
        tool_name
        for tool_name in spec.required_tool_calls
        if tool_name not in called_tool_names
    ]
    bibliography_claims = parse_bibliography_claims(Path(bibliography_path)) if bibliography_path else []
    response_claims = parse_response_claims(final_text)
    claims = bibliography_claims or response_claims
    ids = [claim.arxiv_id for claim in claims if claim.arxiv_id]
    metadata = fetch_arxiv_metadata(ids)

    comparisons: list[dict[str, Any]] = []
    notes: list[str] = []
    fallback_checks: list[dict[str, Any]] = []
    for claim in claims:
        if claim.arxiv_id is None:
            notes.append(f"missing arXiv ID for {claim.source} claim")
            continue
        paper = metadata.get(claim.arxiv_id)
        if paper is None:
            if claim.url:
                accessible, reason = url_is_accessible(claim.url)
                fallback_checks.append(
                    {
                        "claim": dataclasses.asdict(claim),
                        "accessible": accessible,
                        "reason": reason,
                    }
                )
                if not accessible:
                    notes.append(f"URL not accessible for {claim.arxiv_id}: {reason}")
            else:
                notes.append(f"no metadata returned for {claim.arxiv_id} and no URL to verify")
            continue
        mismatches = compare_claim_to_metadata(claim, paper)
        comparisons.append(
            {
                "claim": dataclasses.asdict(claim),
                "paper": paper.to_dict(),
                "mismatches": mismatches,
            }
        )
        notes.extend(mismatches)

    if len(claims) < spec.min_claims:
        notes.append(f"expected at least {spec.min_claims} grounded claims, found {len(claims)}")
    if missing_required_tools:
        notes.append(
            "missing required tool call(s): " + ", ".join(missing_required_tools)
        )
    if max_turns_exceeded:
        notes.append(f"max turns ({max_turns}) exceeded before the agent finished")
    if rate_limit_retries_used:
        notes.append(
            f"INFO: retried after arXiv rate limit {rate_limit_retries_used} time(s) with {retry_delay_seconds:.1f}s pause"
        )
    verification_mode = "metadata" if metadata else ("url_fallback" if fallback_checks else "none")
    infra_failure = bool(ids) and verification_mode == "none"
    if infra_failure:
        notes.append("metadata lookup returned no results and no fallback verification was available")
    if ids and not metadata and fallback_checks and any(not item["accessible"] for item in fallback_checks):
        notes.append("one or more fallback URL checks failed")
    blocking_notes = [note for note in notes if not note.startswith("INFO:")]
    passed = not blocking_notes and len(claims) >= spec.min_claims
    total_checks = 2 + len(spec.required_tool_calls)
    passed_checks = 0
    if len(claims) >= spec.min_claims:
        passed_checks += 1
    passed_checks += len(spec.required_tool_calls) - len(missing_required_tools)
    if not max_turns_exceeded:
        passed_checks += 1

    fallback_by_id = {
        str(item["claim"].get("arxiv_id")): bool(item["accessible"])
        for item in fallback_checks
        if item.get("claim")
    }
    for claim in claims:
        paper = metadata.get(claim.arxiv_id) if claim.arxiv_id else None
        claim_passed, claim_total = _claim_check_score(
            claim,
            paper,
            fallback_accessible=fallback_by_id.get(claim.arxiv_id) if claim.arxiv_id else None,
        )
        passed_checks += claim_passed
        total_checks += claim_total
    usage = accumulate_usage(*attempt_usages)
    artifact = {
        "scenario_id": spec.scenario_id,
        "scenario_title": spec.title,
        "trial": trial,
        "prompt": spec.prompt,
        "variant": to_jsonable(variant),
        "execution_mode": "agent_live",
        "final_answer": final_text,
        "tool_calls": tool_calls,
        "tool_outputs": tool_outputs,
        "required_tool_calls": list(spec.required_tool_calls),
        "missing_required_tool_calls": missing_required_tools,
        "bibliography_path": str(bibliography_path) if bibliography_path else None,
        "response_claims": [dataclasses.asdict(claim) for claim in response_claims],
        "bibliography_claims": [dataclasses.asdict(claim) for claim in bibliography_claims],
        "fetched_metadata": {key: paper.to_dict() for key, paper in metadata.items()},
        "comparisons": comparisons,
        "fallback_checks": fallback_checks,
        "verification_mode": verification_mode,
        "infra_failure": infra_failure,
        "duration_seconds": time.perf_counter() - started_at,
        "usage": to_jsonable(usage),
        "max_turns_exceeded": max_turns_exceeded,
        "max_turns": max_turns,
        "rate_limit_retries_used": rate_limit_retries_used,
        "blocking_validation_notes": blocking_notes,
        "validation_notes": notes,
        "passed": passed,
        "passed_checks": passed_checks,
        "total_checks": total_checks,
        "normalized_score": normalized_score(passed_checks, total_checks),
    }
    (trial_dir / "run.json").write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
    export_history_sqlite_to_json(trial_dir / "history.sqlite", trial_dir / "history.json")
    return artifact


def evaluate_live_scenario(
    spec: LiveScenarioSpec,
    *,
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    bibliography_path: Path | None = None,
    max_turns: int = 20,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    trial_dir = output_dir / _variant_artifact_slug(variant) / spec.scenario_id / f"trial-{trial:02d}"
    artifact = _evaluate_live_scenario(
        spec,
        variant=variant,
        trial=trial,
        trial_dir=trial_dir,
        bibliography_path=bibliography_path,
        max_turns=max_turns,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )
    return artifact


def evaluate_suite(
    variants: list[VariantSpec] | tuple[VariantSpec, ...] | list[Any],
    scenarios: list[LiveScenarioSpec] | None = None,
    *,
    trials: int = 1,
    output_dir: Path,
    bibliography_path: Path | None = None,
    max_turns: int = 20,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
    progress: EvaluationProgress | None = None,
    write_comparison: bool = True,
) -> dict[str, Any]:
    scenario_list = list(scenarios or default_live_scenarios())
    variant_list = list(variants)
    output_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {"variants": []}

    for variant in variant_list:
        variant_entry: dict[str, Any] = {"variant": to_jsonable(variant), "scenarios": []}
        for spec in scenario_list:
            trial_artifacts: list[dict[str, Any]] = []
            for trial in range(1, trials + 1):
                artifact = evaluate_live_scenario(
                    spec,
                    variant=variant,
                    trial=trial,
                    output_dir=output_dir,
                    bibliography_path=bibliography_path,
                    max_turns=max_turns,
                    backend=backend,
                    backend_url=backend_url,
                    api_key=api_key,
                )
                trial_artifacts.append(artifact)
                if progress is not None:
                    progress.update(f"grounding:{variant.name}:{spec.scenario_id}:trial-{trial:02d}")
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the live grounded evaluation against the real agent")
    parser.add_argument("--output-dir", default="evaluation/live-runs", help="Directory for live artifacts")
    parser.add_argument(
        "--backend",
        choices=["openai", "ollama"],
        default=None,
        help="Model backend override",
    )
    parser.add_argument(
        "--backend-url",
        default=None,
        help="Backend base URL override (used for either backend, otherwise falls back to .env)",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Backend API key override (primarily for OpenAI-compatible backends)",
    )
    parser.add_argument("--model", default=None, help="Optional Triton model override")
    parser.add_argument("--variant", default="live", help="Variant name to label the run")
    parser.add_argument("--trials", type=int, default=1, help="How many times to run each fixed live prompt")
    parser.add_argument(
        "--bibliography",
        default=None,
        help="Optional bibliography file path to ground against, if the agent writes one",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    report = evaluate_suite(
        [VariantSpec(name=args.variant, model=args.model or "")],
        trials=args.trials,
        output_dir=Path(args.output_dir),
        bibliography_path=Path(args.bibliography).expanduser() if args.bibliography else None,
        backend=args.backend,
        backend_url=args.backend_url,
        api_key=args.api_key,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
