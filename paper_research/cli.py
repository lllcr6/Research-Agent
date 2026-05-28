from __future__ import annotations

import argparse
import re
from pathlib import Path
from uuid import uuid4

try:
    from agents import Runner, set_tracing_disabled
    from agents.memory.sqlite_session import SQLiteSession
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    from ._compat_agents import Runner, set_tracing_disabled

    class SQLiteSession:  # type: ignore[no-redef]
        def __init__(self, session_id: str, db_path: str | Path):
            self.session_id = session_id
            self.db_path = db_path

from .agent import build_agent
from .config import load_client, resolve_model_name
from .context import ResearchContext
from .history_export import export_history_sqlite_to_json
from .paths import get_session_storage_dir
from .session import ResearchSession
from .web_api import run_web_app

SESSION_STORAGE_DIR = get_session_storage_dir()
SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
SESSION_STATE_FILENAME = "state.json"
SESSION_HISTORY_DB_FILENAME = "history.sqlite"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="OpenAI-compatible paper research agent")
    parser.add_argument("prompt", nargs="*", help="User request to start the session")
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
    parser.add_argument("--model", default=None, help="Model name override")
    parser.add_argument(
        "--session-id",
        help="Reuse an existing session ID or set the ID for a new session",
    )
    parser.add_argument(
        "--history-db",
        help="SQLite database for SDK conversation history",
    )
    parser.add_argument(
        "--pdf-dir",
        help="Default directory for downloaded PDFs",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Keep accepting follow-up prompts in a loop",
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="Run the browser UI instead of the terminal interface",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host for the browser UI server")
    parser.add_argument("--port", type=int, default=8000, help="Port for the browser UI server")
    return parser


def _generate_session_id() -> str:
    return uuid4().hex[:12]


def _normalize_session_id(raw_session_id: str) -> str:
    session_id = raw_session_id.strip()
    if not session_id:
        raise ValueError("session_id cannot be empty.")
    if session_id in {".", ".."}:
        raise ValueError("session_id must not be '.' or '..'.")
    if not SESSION_ID_PATTERN.fullmatch(session_id):
        raise ValueError(
            "session_id must contain only letters, numbers, dots, dashes, or underscores."
        )
    return session_id


def _session_paths(session_id: str) -> tuple[Path, Path]:
    session_dir = SESSION_STORAGE_DIR / session_id
    state_path = session_dir / SESSION_STATE_FILENAME
    history_db_path = session_dir / SESSION_HISTORY_DB_FILENAME
    return state_path, history_db_path


def _ensure_parent_dir(path: Path | None) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)


def _history_json_path(history_db_path: Path | None) -> Path | None:
    if history_db_path is None or str(history_db_path) == ":memory:":
        return None
    return history_db_path.with_suffix(".json")


def _export_history_json(context: ResearchContext) -> None:
    if context.history_db_path is None:
        return
    output_path = _history_json_path(context.history_db_path)
    if output_path is None:
        return
    export_history_sqlite_to_json(context.history_db_path, output_path)


def _flush_history_artifacts(context: ResearchContext) -> None:
    context.save()
    _export_history_json(context)


def load_context(args: argparse.Namespace) -> ResearchContext:
    session_id = _normalize_session_id(args.session_id) if args.session_id else _generate_session_id()
    SESSION_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    state_path, default_history_db_path = _session_paths(session_id)
    session = ResearchSession.load(state_path)
    pdf_dir = Path(args.pdf_dir).expanduser() if args.pdf_dir else None
    history_db_path = Path(args.history_db).expanduser() if args.history_db else default_history_db_path
    _ensure_parent_dir(state_path)
    _ensure_parent_dir(history_db_path)
    context = ResearchContext(
        session_id=session_id,
        session=session,
        state_path=state_path,
        history_db_path=history_db_path,
        history_session_id=session_id,
        default_pdf_dir=pdf_dir,
    )
    return context


def format_session_state(context: ResearchContext) -> str:
    lines = [
        f"Session ID: {context.session_id}",
        f"Selected papers: {len(context.session.selected_ids)}",
        f"PDF directory: {context.session.pdf_dir or '(unset)'}",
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


def run_with_interruptions(
    context: ResearchContext,
    prompt: str,
    model_name: str | None,
    backend: str | None = None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> str:
    resolved_model_name = (
        resolve_model_name(model_name, backend=backend)
        if backend is not None
        else resolve_model_name(model_name)
    )
    agent = build_agent(
        model_name=resolved_model_name,
        client=load_client(backend=backend, backend_url=backend_url, api_key=api_key),
    )
    history = SQLiteSession(
        session_id=context.history_session_id,
        db_path=context.history_db_path or ":memory:",
    )
    try:
        result = Runner.run_sync(agent, prompt, context=context, session=history)
        while getattr(result, "interruptions", None):
            next_input, denial_message = _handle_interruptions(result)
            if denial_message is not None:
                return denial_message
            result = Runner.run_sync(agent, next_input, session=history)
        final_output = str(getattr(result, "final_output", "") or "")
        if final_output.strip():
            return final_output
        if context.session.selected_ids:
            return format_selected_papers(context)
        if context.session.last_results:
            return format_search_results(context)
        return "No final text was produced, but the run completed."
    finally:
        _flush_history_artifacts(context)


def run_interactive(
    context: ResearchContext,
    model_name: str | None,
    backend: str | None,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> None:
    print(
        f"Paper research agent ready. Session ID: {context.session_id}. "
        "Type a request, or ':state', ':reset', ':quit'."
    )
    resolved_model_name = (
        resolve_model_name(model_name, backend=backend)
        if backend is not None
        else resolve_model_name(model_name)
    )
    agent = build_agent(
        model_name=resolved_model_name,
        client=load_client(backend=backend, backend_url=backend_url, api_key=api_key),
    )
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
                    print(denial_message)
                    break
                result = Runner.run_sync(agent, next_input, session=history)
            else:
                final_output = str(getattr(result, "final_output", "") or "")
                if final_output.strip():
                    print(final_output)
                elif context.session.selected_ids:
                    print(format_selected_papers(context))
                elif context.session.last_results:
                    print(format_search_results(context))
                else:
                    print("No final text was produced, but the run completed.")
        except Exception as exc:  # noqa: BLE001
            print(f"Error: {exc}")
        finally:
            _flush_history_artifacts(context)


def main() -> None:
    set_tracing_disabled(True)
    args = build_arg_parser().parse_args()
    if args.web:
        run_web_app(host=args.host, port=args.port)
        return
    context = load_context(args)
    prompt = " ".join(args.prompt).strip()
    if args.interactive or not prompt:
        run_interactive(context, args.model, args.backend, args.backend_url, args.api_key)
        return
    print(run_with_interruptions(context, prompt, args.model, args.backend, args.backend_url, args.api_key))
