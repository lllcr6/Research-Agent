from __future__ import annotations

import argparse
from pathlib import Path

from agents import Runner, set_tracing_disabled
from agents.memory.sqlite_session import SQLiteSession

from .agent import build_agent
from .config import load_client, resolve_model_name
from .context import ResearchContext
from .session import ResearchSession


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Triton-backed paper research agent")
    parser.add_argument("prompt", nargs="*", help="User request to start the session")
    parser.add_argument("--model", default=None, help="Triton model name")
    parser.add_argument(
        "--state-file",
        default=".paper_research_session.json",
        help="Where to persist the research state",
    )
    parser.add_argument(
        "--history-db",
        help="SQLite database for SDK conversation history",
    )
    parser.add_argument(
        "--bibliography",
        help="Default BibTeX output path for write operations",
    )
    parser.add_argument(
        "--pdf-dir",
        help="Default directory for downloaded PDFs",
    )
    parser.add_argument(
        "--download-pdfs",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Download PDFs automatically when writing the bibliography",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Keep accepting follow-up prompts in a loop",
    )
    return parser


def load_context(args: argparse.Namespace) -> ResearchContext:
    state_path = Path(args.state_file).expanduser() if args.state_file else None
    session = ResearchSession.load(state_path)
    bibliography_path = Path(args.bibliography).expanduser() if args.bibliography else None
    pdf_dir = Path(args.pdf_dir).expanduser() if args.pdf_dir else None
    history_db_path = Path(args.history_db).expanduser() if args.history_db else (
        state_path.with_suffix(".sqlite") if state_path else None
    )
    history_session_id = (state_path.stem if state_path else "paper_research").replace(".", "_")
    context = ResearchContext(
        session=session,
        state_path=state_path,
        history_db_path=history_db_path,
        history_session_id=history_session_id,
        default_bibliography_path=bibliography_path,
        default_pdf_dir=pdf_dir,
        download_pdfs_default=args.download_pdfs,
    )
    if context.default_bibliography_path is not None:
        context.default_bibliography_path = context.normalize_bibliography_path(
            context.default_bibliography_path
        )
    return context


def format_session_state(context: ResearchContext) -> str:
    lines = [
        f"Selected papers: {len(context.session.selected_ids)}",
        f"Bibliography path: {context.session.bibliography_path or '(unset)'}",
        f"PDF directory: {context.session.pdf_dir or '(unset)'}",
        f"Download PDFs by default: {context.session.download_pdfs}",
    ]
    if context.session.selected_ids:
        lines.append("Selected IDs:")
        lines.extend(f"  - {paper_id}" for paper_id in context.session.selected_ids)
    return "\n".join(lines)


def format_search_results(context: ResearchContext) -> str:
    papers = context.session.last_results
    if not papers:
        return "No search results are currently stored."
    lines = [f"Found {len(papers)} paper(s):"]
    for paper in papers:
        year = paper.year or "unknown"
        lines.append(f"- {paper.normalized_id} | {paper.title} | {year}")
    return "\n".join(lines)


def format_selected_papers(context: ResearchContext) -> str:
    papers = context.session.selected_papers()
    if not papers:
        return "No papers are currently selected."
    lines = [f"Selected {len(papers)} paper(s):"]
    for paper in papers:
        year = paper.year or "unknown"
        lines.append(f"- {paper.normalized_id} | {paper.title} | {year}")
    return "\n".join(lines)


def _prompt_for_approval(item) -> bool:
    tool_name = (
        getattr(item, "qualified_name", None)
        or getattr(item, "name", None)
        or getattr(item, "tool_name", None)
        or "tool"
    )
    arguments = getattr(item, "arguments", None) or "{}"
    prompt = f"Approve {tool_name} with args {arguments}? [y/N] "
    try:
        answer = input(prompt).strip().lower()
    except EOFError:
        return False
    return answer in {"y", "yes"}


def _handle_interruptions(result) -> tuple[object, str | None]:
    state = result.to_state()
    interruptions = list(getattr(result, "interruptions", []) or [])

    for item in interruptions:
        if _prompt_for_approval(item):
            state.approve(item)
        else:
            state.reject(item, rejection_message="User rejected the bibliography write.")
            return state, "Bibliography write cancelled because approval was denied."

    return state, None


def run_with_interruptions(context: ResearchContext, prompt: str, model_name: str | None) -> str:
    agent = build_agent(model_name=resolve_model_name(model_name), client=load_client())
    history = SQLiteSession(
        session_id=context.history_session_id,
        db_path=context.history_db_path or ":memory:",
    )
    result = Runner.run_sync(agent, prompt, context=context, session=history)
    while getattr(result, "interruptions", None):
        next_input, denial_message = _handle_interruptions(result)
        if denial_message is not None:
            context.save()
            return denial_message
        result = Runner.run_sync(agent, next_input, session=history)
    context.save()
    final_output = str(getattr(result, "final_output", "") or "")
    if final_output.strip():
        return final_output
    if context.session.selected_ids:
        return format_selected_papers(context)
    if context.session.last_results:
        return format_search_results(context)
    return "No final text was produced, but the run completed."


def run_interactive(context: ResearchContext, model_name: str | None) -> None:
    print("Paper research agent ready. Type a request, or ':state', ':reset', ':quit'.")
    agent = build_agent(model_name=resolve_model_name(model_name), client=load_client())
    history = SQLiteSession(
        session_id=context.history_session_id,
        db_path=context.history_db_path or ":memory:",
    )
    while True:
        try:
            user_input = input("> ").strip()
        except EOFError:
            print()
            break
        if not user_input:
            continue
        if user_input in {":quit", ":exit"}:
            break
        if user_input == ":state":
            print(format_session_state(context))
            continue
        if user_input == ":reset":
            context.session.selected_ids = []
            context.save()
            print("Selection cleared.")
            continue
        try:
            result = Runner.run_sync(agent, user_input, context=context, session=history)
            while getattr(result, "interruptions", None):
                next_input, denial_message = _handle_interruptions(result)
                if denial_message is not None:
                    context.save()
                    print(denial_message)
                    break
                result = Runner.run_sync(agent, next_input, session=history)
            else:
                context.save()
                final_output = str(getattr(result, "final_output", "") or "")
                if final_output.strip():
                    print(final_output)
                elif context.session.selected_ids:
                    print(format_selected_papers(context))
                elif context.session.last_results:
                    print(format_search_results(context))
                else:
                    print("No final text was produced, but the run completed.")
            context.save()
        except Exception as exc:  # noqa: BLE001
            print(f"Error: {exc}")


def main() -> None:
    set_tracing_disabled(True)
    args = build_arg_parser().parse_args()
    context = load_context(args)
    prompt = " ".join(args.prompt).strip()
    if args.interactive or not prompt:
        run_interactive(context, args.model)
        return
    print(run_with_interruptions(context, prompt, args.model))
