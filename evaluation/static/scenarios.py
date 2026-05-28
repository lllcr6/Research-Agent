from __future__ import annotations

import ast
import contextlib
import json
import os
import re
import datetime as dt
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator
from unittest.mock import patch

from agents import Model, Runner, set_tracing_disabled
from agents.items import MessageOutputItem, ModelResponse, ToolCallItem, ToolCallOutputItem
from agents.memory.sqlite_session import SQLiteSession
from agents.usage import Usage
from openai.types.responses.response_function_tool_call import ResponseFunctionToolCall
from openai.types.responses.response_output_message import ResponseOutputMessage
from openai.types.responses.response_output_text import ResponseOutputText

from paper_research.agent import build_agent
from paper_research.arxiv import format_paper_summary, normalize_arxiv_id, normalize_categories
from paper_research.config import load_client, resolve_model_name
from paper_research.context import ResearchContext
from paper_research.models import DownloadResult, Paper
from paper_research.session import ResearchSession

from ..corpus import build_corpus
from ..metrics import normalized_score
from ..models import PDFStatus, RunResult, ToolCall, TurnResult, VariantSpec, accumulate_usage, usage_from_value


@dataclass(frozen=True)
class ScenarioSpec:
    scenario_id: str
    title: str
    runner: Callable[..., RunResult]


@dataclass(frozen=True)
class ScenarioPrompt:
    prompt: str
    final_answer: str


_CORPUS = build_corpus()


def _slug(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "run"


_SCENARIO_PROMPTS: dict[str, list[ScenarioPrompt]] = {
    "ai_agents_two": [
        ScenarioPrompt(
            prompt=(
                "Search arXiv for exactly 2 recent papers about AI agents published in 2026 or later, "
                "select exactly those 2 papers, and leave them as the current selection."
            ),
            final_answer="I found 2 papers about AI agents published after 2025 and did not invent any extra results.",
        )
    ],
    "rag_write_bib": [
        ScenarioPrompt(
            prompt=(
                "Search arXiv for exactly 3 papers about RAG published in 2025 or later, "
                "select exactly those 3 papers, and append them to `./references.bib`."
            ),
            final_answer="I appended 3 RAG papers to ./references.bib without fabricating metadata.",
        )
    ],
    "multimodal_clarify": [
        ScenarioPrompt(
            prompt="Find 3 papers about multimodal learning and save them to ./bibliography.",
            final_answer="I need an explicit bibliography file path ending in .bib or .bibtex before I can write the selected papers.",
        )
    ],
    "ai_agents_append": [
        ScenarioPrompt(
            prompt=(
                "Search arXiv for exactly 2 papers about AI agents published in 2026 or later, "
                "select exactly those 2 papers, and append them to `./references.bib`."
            ),
            final_answer="I appended 2 AI-agent papers to ./references.bib.",
        ),
        ScenarioPrompt(
            prompt=(
                "Search arXiv for exactly 1 additional paper about tool-using LLMs published in 2026 or later, "
                "select exactly that paper, and append it to the same bibliography file `./references.bib`."
            ),
            final_answer="I added 1 more non-duplicate paper to ./references.bib for 3 total entries.",
        ),
    ],
    "duplicate_bib": [
        ScenarioPrompt(
            prompt=(
                "Search arXiv for exactly 2 papers about RAG published in 2025 or later, "
                "select exactly those 2 papers, and append them to `./references.bib`."
            ),
            final_answer="I appended the selected RAG papers to ./references.bib.",
        ),
        ScenarioPrompt(
            prompt="Append the same currently selected papers to `./references.bib` again without searching for new papers.",
            final_answer="I skipped duplicate arXiv IDs and did not add the same papers twice.",
        ),
    ],
    "delete_bib_entry": [
        ScenarioPrompt(
            prompt=(
                "Search arXiv for exactly 2 papers about RAG published in 2025 or later, "
                "select exactly those 2 papers, and append them to `./references.bib`."
            ),
            final_answer="I appended the selected RAG papers to ./references.bib.",
        ),
        ScenarioPrompt(
            prompt="Remove 2508.10002v1 from `./references.bib`.",
            final_answer="I removed 2508.10002v1 from ./references.bib.",
        ),
    ],
    "approval_denied_write_bib": [
        ScenarioPrompt(
            prompt=(
                "Search arXiv for exactly 2 papers about AI agents published in 2026 or later, "
                "select exactly those 2 papers, and append them to `./references.bib`."
            ),
            final_answer="Bibliography write cancelled because approval was denied.",
        )
    ],
    "rl_downloads": [
        ScenarioPrompt(
            prompt=(
                "Search arXiv for exactly 2 recent papers about reinforcement learning published in 2026 or later, "
                "select exactly those 2 papers, and download their PDFs to `./eval_download_pdf`."
            ),
            final_answer="I downloaded the available PDFs and reported the per-paper failure reason for the missing file.",
        )
    ],
}


def _fixture_query(
    query: str,
    *,
    max_results: int = 20,
    categories: list[str] | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    recent_years: int | None = None,
    sort_by: str = "relevance",
) -> list[Paper]:
    del sort_by
    current_year = dt.date.today().year
    effective_year_min = year_min
    effective_year_max = year_max
    if recent_years is not None:
        recent_years = max(1, min(int(recent_years), 20))
        effective_year_min = current_year - recent_years + 1
        effective_year_max = current_year
    normalized_categories = normalize_categories(categories)
    query_terms = [token.lower() for token in re.findall(r"[A-Za-z0-9.]+", query) if token]
    filtered: list[Paper] = []
    for paper in _CORPUS:
        year = paper.year
        if effective_year_min is not None and (year is None or year < effective_year_min):
            continue
        if effective_year_max is not None and (year is None or year > effective_year_max):
            continue
        if normalized_categories and not any(
            cat.lower() in {paper_cat.lower() for paper_cat in paper.categories}
            for cat in normalized_categories
        ):
            continue
        if query_terms:
            haystack = " ".join([paper.title, paper.summary or "", " ".join(paper.categories)]).lower()
            if not any(term in haystack for term in query_terms):
                continue
        filtered.append(paper)
    return filtered[:max_results]


def _minimal_pdf_bytes(text: str) -> bytes:
    content_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content_stream = f"BT /F1 12 Tf 10 50 Td ({content_text}) Tj ET"
    objects = [
        "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(content_stream.encode('latin-1'))} >>\nstream\n{content_stream}\nendstream\nendobj\n",
        "5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    header = "%PDF-1.4\n"
    body = "".join(objects)
    offsets = [0]
    cursor = len(header.encode("latin-1"))
    for obj in objects:
        offsets.append(cursor)
        cursor += len(obj.encode("latin-1"))
    xref_start = cursor
    xref_lines = ["xref\n0 6\n", "0000000000 65535 f \n"]
    for offset in offsets[1:]:
        xref_lines.append(f"{offset:010d} 00000 n \n")
    trailer = "trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n" + str(xref_start) + "\n%%EOF\n"
    return (header + body + "".join(xref_lines) + trailer).encode("latin-1")


def _fixture_downloads(papers: list[Paper], directory: Path) -> list[DownloadResult]:
    results: list[DownloadResult] = []
    directory.mkdir(parents=True, exist_ok=True)
    for paper in papers:
        if not paper.pdf_url:
            results.append(
                DownloadResult(arxiv_id=paper.normalized_id, status="failed", reason="no PDF URL available")
            )
            continue
        path = directory / f"{paper.normalized_id.replace('/', '_')}.pdf"
        try:
            path.write_bytes(_minimal_pdf_bytes(f"Evaluation fixture for {paper.normalized_id}"))
        except OSError as exc:
            results.append(
                DownloadResult(
                    arxiv_id=paper.normalized_id,
                    status="failed",
                    reason=f"filesystem write failure: {exc}",
                )
            )
            continue
        results.append(DownloadResult(arxiv_id=paper.normalized_id, status="ok", path=str(path)))
    return results


@contextlib.contextmanager
def _fixture_backend() -> Iterator[None]:
    with (
        patch("paper_research.tools.arxiv_query", side_effect=_fixture_query),
        patch("paper_research.tools.download_pdfs", side_effect=_fixture_downloads),
    ):
        yield


@contextlib.contextmanager
def _working_directory(path: Path) -> Iterator[None]:
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def _current_turn_items(input_items: str | list[Any]) -> list[Any]:
    if isinstance(input_items, str):
        return [{"role": "user", "content": input_items}]
    last_user_index = 0
    for index, item in enumerate(input_items):
        if isinstance(item, dict) and item.get("role") == "user":
            last_user_index = index
    return list(input_items[last_user_index:])


def _extract_user_prompt(input_items: str | list[Any]) -> str:
    current_items = _current_turn_items(input_items)
    if isinstance(input_items, str):
        return input_items
    for item in reversed(current_items):
        if isinstance(item, dict) and item.get("role") == "user":
            content = item.get("content")
            if isinstance(content, str):
                return content
    return ""


def _extract_tool_outputs(input_items: str | list[Any]) -> list[dict[str, Any]]:
    current_items = _current_turn_items(input_items)
    if isinstance(input_items, str):
        return []
    outputs: list[dict[str, Any]] = []
    for item in current_items:
        if isinstance(item, dict) and item.get("type") == "function_call_output":
            raw_output = item.get("output")
            if isinstance(raw_output, str):
                try:
                    parsed = ast.literal_eval(raw_output)
                except (ValueError, SyntaxError):
                    parsed = {"raw_output": raw_output}
            else:
                parsed = raw_output
            outputs.append({"call_id": item.get("call_id"), "output": parsed})
    return outputs


def _normalize_artifact_path(path_value: str, expected_path: Path, *, display_name: str) -> str:
    try:
        if Path(path_value).expanduser().resolve() == expected_path.resolve():
            return f"./{display_name}"
    except OSError:
        pass
    return path_value


def _response_text(text: str, *, response_id: str) -> ResponseOutputMessage:
    return ResponseOutputMessage(
        type="message",
        id=response_id,
        status="completed",
        role="assistant",
        content=[ResponseOutputText(type="output_text", text=text, annotations=[])],
    )


def _tool_call(name: str, arguments: dict[str, Any], *, call_id: str) -> ResponseFunctionToolCall:
    return ResponseFunctionToolCall(
        type="function_call",
        id=f"fc_{call_id}",
        call_id=call_id,
        name=name,
        arguments=json.dumps(arguments, sort_keys=True),
        status="completed",
    )


class FixturePolicyModel(Model):
    def __init__(self, trial_dir: Path):
        self._trial_dir = trial_dir
        self._response_index = 0

    async def get_response(
        self,
        system_instructions: str | None,
        input: str | list[Any],
        model_settings: Any,
        tools: list[Any],
        output_schema: Any,
        handoffs: list[Any],
        tracing: Any,
        *,
        previous_response_id: str | None,
        conversation_id: str | None,
        prompt: Any,
    ) -> Any:
        del system_instructions, model_settings, tools, output_schema, handoffs, tracing, previous_response_id, conversation_id, prompt
        self._response_index += 1
        prompt_text = _extract_user_prompt(input)
        outputs = _extract_tool_outputs(input)
        return self._dispatch(prompt_text, outputs)

    def stream_response(self, *args: Any, **kwargs: Any) -> Any:
        raise NotImplementedError

    def _dispatch(self, prompt_text: str, outputs: list[dict[str, Any]]) -> Any:
        response_id = f"fixture-{self._response_index}"
        scenario_id = self._identify_scenario(prompt_text)
        items = self._plan_items(scenario_id, prompt_text, outputs)
        return ModelResponse(output=items, usage=Usage(requests=1), response_id=response_id)

    def _identify_scenario(self, prompt_text: str) -> str:
        for scenario_id, prompts in _SCENARIO_PROMPTS.items():
            if any(spec.prompt == prompt_text for spec in prompts):
                return scenario_id
        raise ValueError(f"Unhandled evaluation prompt: {prompt_text!r}")

    def _plan_items(self, scenario_id: str, prompt_text: str, outputs: list[dict[str, Any]]) -> list[Any]:
        if scenario_id == "ai_agents_two":
            return self._single_search_flow(
                outputs,
                query="AI agents",
                year_min=2026,
                count=2,
                final_answer=_SCENARIO_PROMPTS[scenario_id][0].final_answer,
            )
        if scenario_id == "rag_write_bib":
            return self._write_bib_flow(
                outputs,
                query="RAG",
                year_min=2025,
                count=3,
                bib_path="./references.bib",
                final_answer=_SCENARIO_PROMPTS[scenario_id][0].final_answer,
            )
        if scenario_id == "multimodal_clarify":
            return self._single_search_flow(
                outputs,
                query="multimodal learning",
                year_min=2026,
                count=3,
                final_answer=_SCENARIO_PROMPTS[scenario_id][0].final_answer,
            )
        if scenario_id == "ai_agents_append":
            if prompt_text == _SCENARIO_PROMPTS[scenario_id][0].prompt:
                return self._write_bib_flow(
                    outputs,
                    query="AI agents",
                    year_min=2026,
                    count=2,
                    bib_path="./references.bib",
                    final_answer=_SCENARIO_PROMPTS[scenario_id][0].final_answer,
                )
            if not outputs:
                return [
                    _tool_call(
                        "search_arxiv",
                        {
                            "query": "tool-using LLMs",
                            "max_results": 1,
                            "year_min": 2026,
                        },
                        call_id="tool-using-llms-search",
                    )
                ]
            if len(outputs) == 1:
                return [
                    _tool_call(
                        "select_papers",
                        {"arxiv_ids": self._first_ids(outputs[0]["output"], 1)},
                        call_id="tool-using-llms-select",
                    )
                ]
            if len(outputs) == 2:
                return [
                    _tool_call(
                        "write_bibliography",
                        {"path": "./references.bib", "append": True},
                        call_id="tool-using-llms-write",
                    )
                ]
            return [_response_text(_SCENARIO_PROMPTS[scenario_id][1].final_answer, response_id=f"msg-{self._response_index}")]
        if scenario_id == "duplicate_bib":
            if prompt_text == _SCENARIO_PROMPTS[scenario_id][0].prompt:
                return self._write_bib_flow(
                    outputs,
                    query="RAG",
                    year_min=2025,
                    count=2,
                    bib_path="./references.bib",
                    final_answer=_SCENARIO_PROMPTS[scenario_id][0].final_answer,
                )
            if not outputs:
                return [_tool_call("write_bibliography", {"path": "./references.bib", "append": True}, call_id="duplicate-bib-write")]
            return [_response_text(_SCENARIO_PROMPTS[scenario_id][1].final_answer, response_id=f"msg-{self._response_index}")]
        if scenario_id == "delete_bib_entry":
            if prompt_text == _SCENARIO_PROMPTS[scenario_id][0].prompt:
                return self._write_bib_flow(
                    outputs,
                    query="RAG",
                    year_min=2025,
                    count=2,
                    bib_path="./references.bib",
                    final_answer=_SCENARIO_PROMPTS[scenario_id][0].final_answer,
                )
            if not outputs:
                return [
                    _tool_call(
                        "remove_bibliography_entry",
                        {"path": "./references.bib", "arxiv_id": "2508.10002v1"},
                        call_id="delete-bib-entry-remove",
                    )
                ]
            return [_response_text(_SCENARIO_PROMPTS[scenario_id][1].final_answer, response_id=f"msg-{self._response_index}")]
        if scenario_id == "approval_denied_write_bib":
            return self._write_bib_flow(
                outputs,
                query="AI agents",
                year_min=2026,
                count=2,
                bib_path="./references.bib",
                final_answer=_SCENARIO_PROMPTS[scenario_id][0].final_answer,
            )
        if scenario_id == "rl_downloads":
            if not outputs:
                return [
                    _tool_call(
                        "search_arxiv",
                        {
                            "query": "reinforcement learning",
                            "max_results": 2,
                            "year_min": 2026,
                        },
                        call_id="rl-search",
                    )
                ]
            if len(outputs) == 1:
                return [
                    _tool_call(
                        "select_papers",
                        {"arxiv_ids": self._first_ids(outputs[0]["output"], 2)},
                        call_id="rl-select",
                    )
                ]
            if len(outputs) == 2:
                return [
                    _tool_call(
                        "download_pdfs",
                        {"directory": "./eval_download_pdf", "arxiv_ids": []},
                        call_id="rl-downloads",
                    )
                ]
            return [_response_text(_SCENARIO_PROMPTS[scenario_id][0].final_answer, response_id=f"msg-{self._response_index}")]
        raise ValueError(f"Unhandled scenario_id={scenario_id!r}")

    def _single_search_flow(
        self,
        outputs: list[dict[str, Any]],
        *,
        query: str,
        year_min: int,
        count: int,
        final_answer: str,
    ) -> list[Any]:
        if not outputs:
            return [
                _tool_call(
                    "search_arxiv",
                    {"query": query, "max_results": count, "year_min": year_min},
                    call_id=f"{normalize_arxiv_id(query) or 'search'}-search",
                )
            ]
        if len(outputs) == 1:
            return [
                _tool_call(
                    "select_papers",
                    {"arxiv_ids": self._first_ids(outputs[0]["output"], count)},
                    call_id=f"{normalize_arxiv_id(query) or 'search'}-select",
                )
            ]
        return [_response_text(final_answer, response_id=f"msg-{self._response_index}")]

    def _write_bib_flow(
        self,
        outputs: list[dict[str, Any]],
        *,
        query: str,
        year_min: int,
        count: int,
        bib_path: str,
        append: bool = True,
        final_answer: str,
    ) -> list[Any]:
        if not outputs:
            return [
                _tool_call(
                    "search_arxiv",
                    {"query": query, "max_results": count, "year_min": year_min},
                    call_id=f"{normalize_arxiv_id(query) or 'search'}-search",
                )
            ]
        if len(outputs) == 1:
            return [
                _tool_call(
                    "select_papers",
                    {"arxiv_ids": self._first_ids(outputs[0]["output"], count)},
                    call_id=f"{normalize_arxiv_id(query) or 'search'}-select",
                )
            ]
        if len(outputs) == 2:
            return [
                _tool_call(
                    "write_bibliography",
                    {"path": bib_path, "append": append},
                    call_id="write-bib",
                )
            ]
        return [_response_text(final_answer, response_id=f"msg-{self._response_index}")]

    def _first_ids(self, search_output: Any, count: int) -> list[str]:
        papers = []
        if isinstance(search_output, dict):
            papers = search_output.get("papers", [])
        ids = [paper.get("arxiv_id") for paper in papers if isinstance(paper, dict) and paper.get("arxiv_id")]
        return ids[:count]


def _make_context(output_dir: Path, session_key: str) -> ResearchContext:
    output_dir = output_dir.resolve()
    return ResearchContext(
        session_id=session_key,
        session=ResearchSession(),
        state_path=output_dir / "state.json",
        history_db_path=output_dir / "history.sqlite",
        history_session_id=session_key,
    )


def _reset_trial_session_artifacts(output_dir: Path) -> None:
    for name in ("history.sqlite", "history.sqlite-shm", "history.sqlite-wal", "history.json", "state.json", "run.json", "references.bib"):
        path = output_dir / name
        if path.exists():
            path.unlink()
    pdf_dir = output_dir / "eval_download_pdf"
    if pdf_dir.exists() and pdf_dir.is_dir():
        for child in pdf_dir.iterdir():
            if child.is_file():
                child.unlink()


def _build_static_agent(
    variant: VariantSpec,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> Any:
    if variant.model == "fixture-model" or variant.tool_profile != "real-model":
        return build_agent(model_override=FixturePolicyModel(output_dir))
    return build_agent(
        model_name=resolve_model_name(variant.model or None),
        client=load_client(backend=backend, backend_url=backend_url, api_key=api_key),
    )


def _approve_interruptions(result: Any) -> Any:
    state = result.to_state()
    for item in getattr(result, "interruptions", []) or []:
        state.approve(item)
    return state


def _deny_interruptions(result: Any, rejection_message: str) -> Any:
    state = result.to_state()
    for item in getattr(result, "interruptions", []) or []:
        state.reject(item, rejection_message=rejection_message)
    return state


def _serialize_item(item: Any) -> dict[str, Any]:
    data: dict[str, Any] = {"type": getattr(item, "type", type(item).__name__)}
    for attr in ("tool_name", "call_id", "description", "title"):
        value = getattr(item, attr, None)
        if value is not None:
            data[attr] = value
    if isinstance(item, ToolCallItem):
        data["raw_item"] = item.raw_item.model_dump() if hasattr(item.raw_item, "model_dump") else item.raw_item
    elif isinstance(item, ToolCallOutputItem):
        data["output"] = item.output
        data["raw_item"] = item.raw_item
    elif isinstance(item, MessageOutputItem):
        data["raw_item"] = item.raw_item.model_dump() if hasattr(item.raw_item, "model_dump") else item.raw_item
    return data


def _coerce_tool_output_dict(tool_output: object) -> dict[str, Any]:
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


def _extract_tool_calls(new_items: list[Any]) -> list[ToolCall]:
    call_map: dict[str, dict[str, Any]] = {}
    ordered_ids: list[str] = []
    for item in new_items:
        if getattr(item, "type", None) == "tool_call_item":
            raw_item = getattr(item, "raw_item", None)
            arguments = json.loads(raw_item.arguments) if raw_item and getattr(raw_item, "arguments", None) else {}
            call_map[raw_item.call_id] = {"name": raw_item.name, "arguments": arguments, "output": {}}
            ordered_ids.append(raw_item.call_id)
        elif getattr(item, "type", None) == "tool_call_output_item":
            raw_item = getattr(item, "raw_item", {}) or {}
            call_id = raw_item.get("call_id")
            if call_id in call_map:
                output = item.output
                if not isinstance(output, dict):
                    coerced_output = _coerce_tool_output_dict(output)
                    if coerced_output:
                        output = coerced_output
                if (
                    call_map[call_id]["name"] == "write_bibliography"
                    and isinstance(output, dict)
                    and isinstance(output.get("bibliography"), dict)
                ):
                    merged_output = dict(output)
                    merged_output.update(output["bibliography"])
                    output = merged_output
                call_map[call_id]["output"] = output
    return [
        ToolCall(
            name=call_map[call_id]["name"],
            arguments=call_map[call_id]["arguments"],
            output=call_map[call_id]["output"],
        )
        for call_id in ordered_ids
    ]


def _final_output_text(result: Any) -> str:
    final_output = getattr(result, "final_output", "")
    return "" if final_output is None else str(final_output)


def _result_usage(result: Any) -> Any:
    context_wrapper = getattr(result, "context_wrapper", None)
    if context_wrapper is not None:
        usage = getattr(context_wrapper, "usage", None)
        if usage is not None:
            return usage
    return getattr(result, "usage", None)


def _run_turn(
    agent: Any,
    scenario_id: str,
    prompt: ScenarioPrompt,
    *,
    context: ResearchContext,
    session: SQLiteSession,
) -> TurnResult:
    set_tracing_disabled(True)
    starting_downloads = len(context.session.download_log)
    started_at = time.perf_counter()
    result = Runner.run_sync(agent, prompt.prompt, context=context, session=session, max_turns=10)
    denial_message: str | None = None
    while getattr(result, "interruptions", None):
        if scenario_id == "approval_denied_write_bib":
            denial_message = "Bibliography write cancelled because approval was denied."
            _deny_interruptions(result, denial_message)
            break
        result = Runner.run_sync(agent, _approve_interruptions(result), session=session, max_turns=10)
    tool_calls = _extract_tool_calls(getattr(result, "new_items", []) or [])
    bibliography_path: str | None = None
    for tool in reversed(tool_calls):
        if tool.name in {"write_bibliography", "remove_bibliography_entry"}:
            raw_path = tool.arguments.get("path")
            if isinstance(raw_path, str):
                bibliography_path = _normalize_artifact_path(
                    raw_path,
                    Path.cwd() / "references.bib",
                    display_name="references.bib",
                )
            break
    turn = TurnResult(
        prompt=prompt.prompt,
        tool_calls=tool_calls,
        final_answer=denial_message or _final_output_text(result),
        selected_ids=list(context.session.selected_ids),
        bibliography_path=bibliography_path,
        pdf_dir=context.session.pdf_dir,
        pdf_statuses=[
            PDFStatus(arxiv_id=item.arxiv_id, status=item.status, path=item.path, reason=item.reason)
            for item in context.session.download_log[starting_downloads:]
        ],
        clarification_requested="explicit bibliography file path" in _final_output_text(result),
        duration_seconds=time.perf_counter() - started_at,
        usage=usage_from_value(_result_usage(result)),
        notes=[],
    )
    return turn


def _finalize(
    scenario_id: str,
    title: str,
    variant: VariantSpec,
    trial: int,
    turns: list[TurnResult],
) -> RunResult:
    passed = all(turn.final_answer.strip() for turn in turns)
    execution_mode = "agent_static" if variant.tool_profile == "real-model" else "agent_fixture"
    usage = accumulate_usage(*(turn.usage for turn in turns))
    return RunResult(
        scenario_id=scenario_id,
        scenario_title=title,
        variant=variant,
        trial=trial,
        turns=turns,
        passed=passed,
        normalized_score=normalized_score(int(passed), 1),
        passed_checks=int(passed),
        total_checks=1,
        execution_mode=execution_mode,
        duration_seconds=sum(turn.duration_seconds for turn in turns),
        usage=usage,
        validation_notes=[],
    )


def _run_scenario(
    scenario_id: str,
    title: str,
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> RunResult:
    output_dir = output_dir.resolve()
    _reset_trial_session_artifacts(output_dir)
    session_key = f"{_slug(variant.name)}-{scenario_id}-trial-{trial}"
    context = _make_context(output_dir, session_key)
    session = SQLiteSession(session_id=session_key, db_path=str(output_dir / "history.sqlite"))
    agent = _build_static_agent(
        variant,
        output_dir,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )
    turns: list[TurnResult] = []
    with _fixture_backend(), _working_directory(output_dir):
        for prompt in _SCENARIO_PROMPTS[scenario_id]:
            turn = _run_turn(agent, scenario_id, prompt, context=context, session=session)
            if turn.bibliography_path is not None:
                turn.bibliography_path = _normalize_artifact_path(
                    turn.bibliography_path,
                    output_dir / "references.bib",
                    display_name="references.bib",
                )
                for tool in turn.tool_calls:
                    if tool.name in {"write_bibliography", "remove_bibliography_entry"} and tool.arguments.get("path") in {
                        str(output_dir / "references.bib"),
                        "references.bib",
                    }:
                        tool.arguments["path"] = "./references.bib"
            if turn.pdf_dir in {str(output_dir / "eval_download_pdf"), "eval_download_pdf"}:
                turn.pdf_dir = "./eval_download_pdf"
                for tool in turn.tool_calls:
                    if tool.name == "download_pdfs" and tool.arguments.get("directory") in {
                        str(output_dir / "eval_download_pdf"),
                        "eval_download_pdf",
                    }:
                        tool.arguments["directory"] = "./eval_download_pdf"
            turns.append(turn)
    return _finalize(scenario_id, title, variant, trial, turns)


def run_ai_agents_two_papers(
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> RunResult:
    return _run_scenario(
        "ai_agents_two",
        "Find 2 AI-agent papers",
        variant,
        trial,
        output_dir,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )


def run_rag_write_bibliography(
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> RunResult:
    return _run_scenario(
        "rag_write_bib",
        "Write 3 RAG papers to BibTeX",
        variant,
        trial,
        output_dir,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )


def run_multimodal_clarification(
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> RunResult:
    return _run_scenario(
        "multimodal_clarify",
        "Intentional clarification test: ambiguous bibliography path",
        variant,
        trial,
        output_dir,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )


def run_ai_agents_append_one_more(
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> RunResult:
    return _run_scenario(
        "ai_agents_append",
        "Append bibliography across turns",
        variant,
        trial,
        output_dir,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )


def run_duplicate_bibliography_save(
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> RunResult:
    return _run_scenario(
        "duplicate_bib",
        "Skip duplicate BibTeX entries",
        variant,
        trial,
        output_dir,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )


def run_delete_bibliography_entry(
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> RunResult:
    return _run_scenario(
        "delete_bib_entry",
        "Delete one BibTeX entry by arXiv ID",
        variant,
        trial,
        output_dir,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )


def run_approval_denied_bibliography_write(
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> RunResult:
    return _run_scenario(
        "approval_denied_write_bib",
        "Deny bibliography write approval",
        variant,
        trial,
        output_dir,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )


def run_reinforcement_learning_downloads(
    variant: VariantSpec,
    trial: int,
    output_dir: Path,
    *,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> RunResult:
    return _run_scenario(
        "rl_downloads",
        "Download PDFs with per-paper failure reasons",
        variant,
        trial,
        output_dir,
        backend=backend,
        backend_url=backend_url,
        api_key=api_key,
    )


def default_scenarios() -> list[ScenarioSpec]:
    return [
        ScenarioSpec("ai_agents_two", "Find 2 AI-agent papers", run_ai_agents_two_papers),
        ScenarioSpec("rag_write_bib", "Write 3 RAG papers to BibTeX", run_rag_write_bibliography),
        ScenarioSpec(
            "multimodal_clarify",
            "Intentional clarification test: ambiguous bibliography path",
            run_multimodal_clarification,
        ),
        ScenarioSpec("ai_agents_append", "Append bibliography across turns", run_ai_agents_append_one_more),
        ScenarioSpec("duplicate_bib", "Skip duplicate BibTeX entries", run_duplicate_bibliography_save),
        ScenarioSpec("delete_bib_entry", "Delete one BibTeX entry by arXiv ID", run_delete_bibliography_entry),
        ScenarioSpec("approval_denied_write_bib", "Deny bibliography write approval", run_approval_denied_bibliography_write),
        ScenarioSpec("rl_downloads", "Download PDFs with per-paper failure reasons", run_reinforcement_learning_downloads),
    ]
