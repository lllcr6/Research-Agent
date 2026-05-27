from __future__ import annotations

import dataclasses
import json
import re
import sqlite3
import shutil
import subprocess
import threading
import sys
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse, unquote
from urllib.request import Request, urlopen
try:
    from agents import Runner, set_tracing_disabled
    from agents.memory.sqlite_session import SQLiteSession
    from agents.lifecycle import RunHooksBase
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    from ._compat_agents import Runner, set_tracing_disabled
    from ._compat_agents import RunHooksBase

    class SQLiteSession:  # type: ignore[no-redef]
        def __init__(self, session_id: str, db_path: str | Path):
            self.session_id = session_id
            self.db_path = db_path

try:
    from openai import AsyncOpenAI
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    from ._compat_openai import AsyncOpenAI

from .agent import build_agent
from .config import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_API_KEY,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
)
from .context import ResearchContext
from .history_export import export_history_json_for_context, export_history_sqlite_to_json
from .paths import get_session_storage_dir, get_web_assets_dir
from .session import ResearchSession


SESSION_STORAGE_DIR = get_session_storage_dir()
SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
SESSION_STATE_FILENAME = "state.json"
SESSION_HISTORY_DB_FILENAME = "history.sqlite"
WEB_SESSION_META_FILENAME = "web.json"
WEB_SETTINGS_FILENAME = "web_settings.json"
WEB_PROGRESS_FILENAME = "web_progress.json"
WEB_TURNS_FILENAME = "web_turns.json"
PROGRESS_EVENT_LIMIT = 50

_PROGRESS_LOCKS: dict[str, threading.Lock] = {}
_PROGRESS_LOCKS_LOCK = threading.Lock()
_TURN_LOCKS: dict[str, threading.Lock] = {}
_TURN_LOCKS_LOCK = threading.Lock()
_APPROVAL_REQUESTS: dict[str, "PendingApprovalRequest"] = {}
_APPROVAL_REQUESTS_LOCK = threading.Lock()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _generate_session_id() -> str:
    from uuid import uuid4

    return uuid4().hex[:12]


def _generate_approval_id() -> str:
    from uuid import uuid4

    return f"approval-{uuid4().hex[:12]}"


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


def _session_dir(session_id: str) -> Path:
    return SESSION_STORAGE_DIR / session_id


def _session_paths(session_id: str) -> tuple[Path, Path]:
    session_dir = _session_dir(session_id)
    return session_dir / SESSION_STATE_FILENAME, session_dir / SESSION_HISTORY_DB_FILENAME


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


def _first_env(*names: str) -> str | None:
    import os

    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def _default_backend() -> str:
    backend = _first_env("MODEL_BACKEND")
    if backend:
        return backend.strip().lower()
    return "ollama"


def _default_base_url(backend: str) -> str:
    if backend == "ollama":
        return _first_env("OLLAMA_BASE_URL") or DEFAULT_OLLAMA_BASE_URL
    return _first_env("OPENAI_BASE_URL", "TRITON_BASE_URL") or DEFAULT_BASE_URL


def _default_model(backend: str) -> str:
    if backend == "ollama":
        return _first_env("OLLAMA_MODEL") or DEFAULT_OLLAMA_MODEL
    return _first_env("OPENAI_MODEL", "TRITON_MODEL") or DEFAULT_MODEL


def _normalize_backend(value: str | None) -> str:
    backend = str(value or "").strip().lower()
    if backend == "ollama":
        return "ollama"
    return "llm_api"


def _payload_value(payload: dict[str, Any], key: str, fallback: str) -> str:
    value = payload.get(key)
    if value is None:
        return fallback
    text = str(value).strip()
    return text or fallback


def _approval_item_preview(item: Any) -> dict[str, str]:
    tool_name = _truncate_text(
        getattr(item, "qualified_name", None)
        or getattr(item, "qualified_tool_name", None)
        or getattr(item, "tool_name", None)
        or getattr(item, "name", None)
        or "tool",
        80,
    )
    arguments = _format_json_preview(
        getattr(item, "arguments", None) or getattr(item, "tool_arguments", None) or "{}",
        260,
    )
    return {
        "tool_name": tool_name,
        "title": f"Tool call: {tool_name}",
        "arguments": arguments or "{}",
    }


@dataclasses.dataclass
class PendingApprovalRequest:
    approval_id: str
    session_id: str
    turn_id: str
    context: ResearchContext
    agent: Any
    state: Any
    history: Any
    hooks: RunProgressHooks
    interruptions: list[Any]
    prompt: str
    created_at: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "created_at": self.created_at,
            "items": [_approval_item_preview(item) for item in self.interruptions],
        }


@dataclasses.dataclass
class WebSettings:
    backend: str
    ollama_base_url: str
    ollama_model: str
    api_base_url: str
    api_model: str
    api_key: str

    @classmethod
    def load(cls) -> "WebSettings":
        SESSION_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        path = SESSION_STORAGE_DIR / WEB_SETTINGS_FILENAME
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            backend = _normalize_backend(raw.get("backend") or _default_backend())
            base_url = str(raw.get("base_url") or "").strip()
            model = str(raw.get("model") or "").strip()
            return cls(
                backend=backend,
                ollama_base_url=str(
                    raw.get("ollama_base_url")
                    or (base_url if backend == "ollama" else _default_base_url("ollama"))
                    or _default_base_url("ollama")
                ),
                ollama_model=str(
                    raw.get("ollama_model")
                    or (model if backend == "ollama" else _default_model("ollama"))
                    or _default_model("ollama")
                ),
                api_base_url=str(
                    raw.get("api_base_url")
                    or (base_url if backend != "ollama" else _default_base_url("llm_api"))
                    or _default_base_url("llm_api")
                ),
                api_model=str(
                    raw.get("api_model")
                    or (model if backend != "ollama" else _default_model("llm_api"))
                    or _default_model("llm_api")
                ),
                api_key=str(raw.get("api_key") or ""),
            )
        backend = _normalize_backend(_default_backend())
        return cls(
            backend=backend,
            ollama_base_url=_default_base_url("ollama"),
            ollama_model=_default_model("ollama"),
            api_base_url=_default_base_url("llm_api"),
            api_model=_default_model("llm_api"),
            api_key="",
        )

    @classmethod
    def from_payload(
        cls,
        payload: dict[str, Any] | None = None,
        current: "WebSettings" | None = None,
    ) -> "WebSettings":
        current = current or cls.load()
        payload = payload or {}
        backend = _normalize_backend(payload.get("backend") or current.backend)
        active_base_url = _payload_value(
            payload,
            "base_url",
            current.ollama_base_url if backend == "ollama" else current.api_base_url,
        )
        active_model = _payload_value(
            payload,
            "model",
            current.ollama_model if backend == "ollama" else current.api_model,
        )
        ollama_base_url = _payload_value(payload, "ollama_base_url", current.ollama_base_url)
        ollama_model = _payload_value(payload, "ollama_model", current.ollama_model)
        api_base_url = _payload_value(payload, "api_base_url", current.api_base_url)
        api_model = _payload_value(payload, "api_model", current.api_model)
        if backend == "ollama":
            ollama_base_url = active_base_url
            ollama_model = active_model
        else:
            api_base_url = active_base_url
            api_model = active_model
        api_key = payload.get("api_key")
        if api_key is None:
            api_key = current.api_key
        else:
            api_key = str(api_key).strip()
        return cls(
            backend=backend,
            ollama_base_url=ollama_base_url,
            ollama_model=ollama_model,
            api_base_url=api_base_url,
            api_model=api_model,
            api_key=str(api_key),
        )

    def active_base_url(self) -> str:
        return self.ollama_base_url if self.backend == "ollama" else self.api_base_url

    def active_model(self) -> str:
        return self.ollama_model if self.backend == "ollama" else self.api_model

    def active_api_key(self) -> str:
        if self.backend == "ollama":
            return _first_env("OLLAMA_API_KEY", "OPENAI_API_KEY", "TRITON_API_KEY") or DEFAULT_OLLAMA_API_KEY
        return self.api_key.strip() or _first_env("OPENAI_API_KEY", "TRITON_API_KEY") or ""

    def save(self) -> None:
        SESSION_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        path = SESSION_STORAGE_DIR / WEB_SETTINGS_FILENAME
        data = dataclasses.asdict(self)
        data["base_url"] = self.active_base_url()
        data["model"] = self.active_model()
        path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


@dataclasses.dataclass
class ChatSessionRecord:
    id: str
    name: str
    created_at: str
    updated_at: str
    message_count: int

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def _session_meta_path(session_id: str) -> Path:
    return _session_dir(session_id) / WEB_SESSION_META_FILENAME


def _load_session_meta(session_id: str) -> dict[str, Any]:
    meta_path = _session_meta_path(session_id)
    if not meta_path.exists():
        return {}
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _save_session_meta(session_id: str, meta: dict[str, Any]) -> None:
    meta_path = _session_meta_path(session_id)
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")


def _session_name(session_id: str, meta: dict[str, Any]) -> str:
    return str(meta.get("name") or f"chat_{session_id}")


def _history_stats(history_db_path: Path | None) -> tuple[int, str]:
    if history_db_path is None or not history_db_path.exists():
        return 0, ""
    with sqlite3.connect(str(history_db_path)) as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS message_count, COALESCE(MAX(created_at), '') AS updated_at
            FROM agent_messages
            """
        ).fetchone()
    if row is None:
        return 0, ""
    return int(row[0] or 0), str(row[1] or "")


def _session_created_at_from_meta(meta: dict[str, Any], fallback: str) -> str:
    value = str(meta.get("created_at") or "").strip()
    return value or fallback


def _path_mtime_iso(path: Path | None) -> str:
    if path is None or not path.exists():
        return ""
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()


def _progress_path(session_id: str) -> Path:
    return _session_dir(session_id) / WEB_PROGRESS_FILENAME


def _progress_lock(session_id: str) -> threading.Lock:
    with _PROGRESS_LOCKS_LOCK:
        lock = _PROGRESS_LOCKS.get(session_id)
        if lock is None:
            lock = threading.Lock()
            _PROGRESS_LOCKS[session_id] = lock
        return lock


def _turns_path(session_id: str) -> Path:
    return _session_dir(session_id) / WEB_TURNS_FILENAME


def _turn_lock(session_id: str) -> threading.Lock:
    with _TURN_LOCKS_LOCK:
        lock = _TURN_LOCKS.get(session_id)
        if lock is None:
            lock = threading.Lock()
            _TURN_LOCKS[session_id] = lock
        return lock


def _truncate_text(value: Any, limit: int = 220) -> str:
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _format_json_preview(value: Any, limit: int = 220) -> str:
    if value is None:
        return ""
    parsed: Any = value
    if isinstance(value, str):
        candidate = value.strip()
        if not candidate:
            return ""
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            return _truncate_text(candidate, limit)
    try:
        pretty = json.dumps(parsed, indent=2, sort_keys=True)
    except TypeError:
        return _truncate_text(value, limit)
    return pretty if len(pretty) <= limit else _truncate_text(pretty, limit)


def _progress_default_state(session_id: str) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "active": False,
        "status": "Idle",
        "updated_at": _utc_now(),
        "final_output": "",
        "error": "",
        "events": [],
    }


def _turn_default_state(session_id: str) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "next_turn_index": 1,
        "turns": [],
    }


def _normalize_turn_record(turn: dict[str, Any]) -> dict[str, Any]:
    return {
        "turn_id": str(turn.get("turn_id") or ""),
        "turn_index": int(turn.get("turn_index") or 0),
        "prompt": str(turn.get("prompt") or ""),
        "active": bool(turn.get("active")),
        "status": str(turn.get("status") or "Idle"),
        "updated_at": str(turn.get("updated_at") or _utc_now()),
        "created_at": str(turn.get("created_at") or _utc_now()),
        "final_output": str(turn.get("final_output") or ""),
        "error": str(turn.get("error") or ""),
        "approval_required": bool(turn.get("approval_required")),
        "approval_id": str(turn.get("approval_id") or ""),
        "approval_requested_at": str(turn.get("approval_requested_at") or ""),
        "approval_decided_at": str(turn.get("approval_decided_at") or ""),
        "approval_decision": str(turn.get("approval_decision") or ""),
        "approval_items": [
            {
                "tool_name": str(item.get("tool_name") or ""),
                "title": str(item.get("title") or ""),
                "arguments": str(item.get("arguments") or ""),
            }
            for item in (turn.get("approval_items") or [])
            if isinstance(item, dict)
        ],
        "events": [
            {
                "kind": str(event.get("kind") or "event"),
                "title": str(event.get("title") or ""),
                "detail": str(event.get("detail") or ""),
                "created_at": str(event.get("created_at") or ""),
                "level": str(event.get("level") or "info"),
            }
            for event in (turn.get("events") or [])
            if isinstance(event, dict)
        ][-PROGRESS_EVENT_LIMIT:],
    }


def _turn_state_to_progress(session_id: str, turn: dict[str, Any]) -> dict[str, Any]:
    state = _progress_default_state(session_id)
    state["active"] = bool(turn.get("active"))
    state["status"] = str(turn.get("status") or state["status"])
    state["updated_at"] = str(turn.get("updated_at") or state["updated_at"])
    state["final_output"] = str(turn.get("final_output") or "")
    state["error"] = str(turn.get("error") or "")
    state["events"] = list(turn.get("events") or [])[-PROGRESS_EVENT_LIMIT:]
    state["turn_id"] = str(turn.get("turn_id") or "")
    state["turn_index"] = int(turn.get("turn_index") or 0)
    state["prompt"] = str(turn.get("prompt") or "")
    state["approval_required"] = bool(turn.get("approval_required"))
    state["approval_id"] = str(turn.get("approval_id") or "")
    state["approval_requested_at"] = str(turn.get("approval_requested_at") or "")
    state["approval_decided_at"] = str(turn.get("approval_decided_at") or "")
    state["approval_decision"] = str(turn.get("approval_decision") or "")
    state["approval_items"] = list(turn.get("approval_items") or [])
    return state


def _turns_from_legacy_progress(session_id: str, legacy: dict[str, Any]) -> dict[str, Any]:
    events = list(legacy.get("events") or [])
    if not events:
        return _turn_default_state(session_id)

    turns: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    turn_index = 0

    def finalize_current(is_last_segment: bool) -> None:
        nonlocal current
        if current is None:
            return
        finalized = dict(current)
        finalized_events = list(finalized.get("events") or [])
        status = str(finalized.get("status") or "Idle")
        final_output = str(finalized.get("final_output") or "")
        error = str(finalized.get("error") or "")
        active = bool(finalized.get("active"))
        for event in finalized_events:
            kind = str(event.get("kind") or "")
            if kind == "complete":
                status = "Completed"
                final_output = str(event.get("detail") or final_output)
                error = ""
                active = False
            elif kind == "error":
                status = "Failed"
                error = str(event.get("detail") or error)
                final_output = ""
                active = False
        if is_last_segment and bool(legacy.get("active")):
            active = True
            if status == "Idle":
                status = str(legacy.get("status") or "Working")
        elif status == "Idle":
            status = "Completed"
        finalized["status"] = status
        finalized["final_output"] = final_output
        finalized["error"] = error
        finalized["active"] = active
        turns.append(_normalize_turn_record(finalized))
        current = None

    for index, event in enumerate(events):
        if not isinstance(event, dict):
            continue
        kind = str(event.get("kind") or "event")
        if kind == "user_prompt":
            if current is not None:
                finalize_current(is_last_segment=False)
            turn_index += 1
            current = {
                "turn_id": f"{session_id}-legacy-turn-{turn_index}",
                "turn_index": turn_index,
                "prompt": str(event.get("detail") or ""),
                "active": bool(legacy.get("active")) and index == len(events) - 1,
                "status": str(event.get("title") or "Queued request"),
                "updated_at": str(event.get("created_at") or _utc_now()),
                "created_at": str(event.get("created_at") or _utc_now()),
                "final_output": "",
                "error": "",
                "events": [event],
            }
            continue
        if current is None:
            continue
        current_events = list(current.get("events") or [])
        current_events.append(event)
        current["events"] = current_events[-PROGRESS_EVENT_LIMIT:]
        current["updated_at"] = str(event.get("created_at") or _utc_now())
        if kind == "complete":
            current["status"] = "Completed"
            current["final_output"] = str(event.get("detail") or current.get("final_output") or "")
            current["error"] = ""
            current["active"] = False
        elif kind == "error":
            current["status"] = "Failed"
            current["error"] = str(event.get("detail") or current.get("error") or "")
            current["final_output"] = ""
            current["active"] = False

    if current is not None:
        finalize_current(is_last_segment=True)

    if not turns:
        return _turn_default_state(session_id)

    return {
        "session_id": session_id,
        "next_turn_index": len(turns) + 1,
        "turns": turns,
    }


def _progress_load_unlocked(session_id: str) -> dict[str, Any]:
    path = _progress_path(session_id)
    if not path.exists():
        return _progress_default_state(session_id)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _progress_default_state(session_id)
    state = _progress_default_state(session_id)
    if isinstance(raw, dict):
        state["active"] = bool(raw.get("active"))
        state["status"] = str(raw.get("status") or state["status"])
        state["updated_at"] = str(raw.get("updated_at") or state["updated_at"])
        state["final_output"] = str(raw.get("final_output") or "")
        state["error"] = str(raw.get("error") or "")
        events = raw.get("events") or []
        if isinstance(events, list):
            parsed_events: list[dict[str, Any]] = []
            for event in events:
                if not isinstance(event, dict):
                    continue
                parsed_events.append(
                    {
                        "kind": str(event.get("kind") or "event"),
                        "title": str(event.get("title") or ""),
                        "detail": str(event.get("detail") or ""),
                        "created_at": str(event.get("created_at") or ""),
                        "level": str(event.get("level") or "info"),
                    }
                )
            state["events"] = parsed_events[-PROGRESS_EVENT_LIMIT:]
    return state


def _turns_load_unlocked(session_id: str) -> dict[str, Any]:
    path = _turns_path(session_id)
    if not path.exists():
        legacy = _progress_load_unlocked(session_id)
        if legacy.get("events") or legacy.get("final_output") or legacy.get("error") or legacy.get("status") != "Idle":
            state = _turns_from_legacy_progress(session_id, legacy)
            _turns_save_unlocked(session_id, state)
            return state
        return _turn_default_state(session_id)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _turn_default_state(session_id)
    state = _turn_default_state(session_id)
    if isinstance(raw, dict):
        next_turn_index = int(raw.get("next_turn_index") or 1)
        state["next_turn_index"] = max(1, next_turn_index)
        turns = raw.get("turns") or []
        if isinstance(turns, list):
            parsed_turns: list[dict[str, Any]] = []
            for turn in turns:
                if not isinstance(turn, dict):
                    continue
                parsed_turns.append(_normalize_turn_record(turn))
            state["turns"] = parsed_turns
    return state


def _turns_save_unlocked(session_id: str, state: dict[str, Any]) -> None:
    path = _turns_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "session_id": session_id,
        "next_turn_index": int(state.get("next_turn_index") or 1),
        "turns": [_normalize_turn_record(turn) for turn in list(state.get("turns") or [])],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _turns_get_unlocked(session_id: str, turn_id: str | None = None) -> dict[str, Any]:
    state = _turns_load_unlocked(session_id)
    turns = list(state.get("turns") or [])
    if turn_id:
        for turn in turns:
            if str(turn.get("turn_id") or "") == turn_id:
                return turn
    active_turns = [turn for turn in turns if turn.get("active")]
    if active_turns:
        return active_turns[-1]
    if turns:
        return turns[-1]
    return _progress_default_state(session_id)


def _turns_begin_turn(session_id: str, *, turn_id: str, prompt: str) -> dict[str, Any]:
    with _turn_lock(session_id):
        state = _turns_load_unlocked(session_id)
        turns = list(state.get("turns") or [])
        turn_index = int(state.get("next_turn_index") or len(turns) + 1)
        now = _utc_now()
        turn = {
            "turn_id": turn_id,
            "turn_index": turn_index,
            "prompt": prompt,
            "active": True,
            "status": "Queued request",
            "updated_at": now,
            "created_at": now,
            "final_output": "",
            "error": "",
            "approval_required": False,
            "approval_id": "",
            "approval_requested_at": "",
            "approval_decided_at": "",
            "approval_decision": "",
            "approval_items": [],
            "events": [],
        }
        turns.append(turn)
        state["turns"] = turns
        state["next_turn_index"] = turn_index + 1
        _turns_save_unlocked(session_id, state)
        return turn


def _turns_update(
    session_id: str,
    turn_id: str,
    *,
    active: bool | None = None,
    status: str | None = None,
    final_output: str | None = None,
    error: str | None = None,
    prompt: str | None = None,
    approval_required: bool | None = None,
    approval_id: str | None = None,
    approval_requested_at: str | None = None,
    approval_decided_at: str | None = None,
    approval_decision: str | None = None,
    approval_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    with _turn_lock(session_id):
        state = _turns_load_unlocked(session_id)
        turns = list(state.get("turns") or [])
        now = _utc_now()
        updated_turn: dict[str, Any] | None = None
        for index, turn in enumerate(turns):
            if str(turn.get("turn_id") or "") != turn_id:
                continue
            if active is not None:
                turn["active"] = active
            if status is not None:
                turn["status"] = status
            if final_output is not None:
                turn["final_output"] = final_output
            if error is not None:
                turn["error"] = error
            if prompt is not None:
                turn["prompt"] = prompt
            if approval_required is not None:
                turn["approval_required"] = approval_required
            if approval_id is not None:
                turn["approval_id"] = approval_id
            if approval_requested_at is not None:
                turn["approval_requested_at"] = approval_requested_at
            if approval_decided_at is not None:
                turn["approval_decided_at"] = approval_decided_at
            if approval_decision is not None:
                turn["approval_decision"] = approval_decision
            if approval_items is not None:
                turn["approval_items"] = approval_items
            turn["updated_at"] = now
            turns[index] = _normalize_turn_record(turn)
            updated_turn = turns[index]
            break
        if updated_turn is None:
            raise KeyError(f"Turn '{turn_id}' not found for session '{session_id}'.")
        state["turns"] = turns
        _turns_save_unlocked(session_id, state)
        return updated_turn


def _turns_append(
    session_id: str,
    turn_id: str,
    *,
    kind: str,
    title: str,
    detail: str = "",
    level: str = "info",
    active: bool | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    with _turn_lock(session_id):
        state = _turns_load_unlocked(session_id)
        turns = list(state.get("turns") or [])
        now = _utc_now()
        updated_turn: dict[str, Any] | None = None
        for index, turn in enumerate(turns):
            if str(turn.get("turn_id") or "") != turn_id:
                continue
            if active is not None:
                turn["active"] = active
            if status is not None:
                turn["status"] = status
            event = {
                "kind": kind,
                "title": title,
                "detail": detail,
                "created_at": now,
                "level": level,
            }
            events = list(turn.get("events") or [])
            events.append(event)
            turn["events"] = events[-PROGRESS_EVENT_LIMIT:]
            turn["updated_at"] = now
            turns[index] = _normalize_turn_record(turn)
            updated_turn = turns[index]
            break
        if updated_turn is None:
            raise KeyError(f"Turn '{turn_id}' not found for session '{session_id}'.")
        state["turns"] = turns
        _turns_save_unlocked(session_id, state)
        return updated_turn


def _approval_requests_store(request: PendingApprovalRequest) -> None:
    with _APPROVAL_REQUESTS_LOCK:
        _APPROVAL_REQUESTS[request.approval_id] = request


def _approval_requests_pop(approval_id: str) -> PendingApprovalRequest | None:
    with _APPROVAL_REQUESTS_LOCK:
        return _APPROVAL_REQUESTS.pop(approval_id, None)


def _approval_requests_get(approval_id: str) -> PendingApprovalRequest | None:
    with _APPROVAL_REQUESTS_LOCK:
        return _APPROVAL_REQUESTS.get(approval_id)


def _approval_requests_clear_session(session_id: str) -> None:
    with _APPROVAL_REQUESTS_LOCK:
        stale = [approval_id for approval_id, request in _APPROVAL_REQUESTS.items() if request.session_id == session_id]
        for approval_id in stale:
            _APPROVAL_REQUESTS.pop(approval_id, None)


def _progress_save_unlocked(session_id: str, state: dict[str, Any]) -> None:
    path = _progress_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "session_id": session_id,
        "active": bool(state.get("active")),
        "status": str(state.get("status") or "Idle"),
        "updated_at": str(state.get("updated_at") or _utc_now()),
        "final_output": str(state.get("final_output") or ""),
        "error": str(state.get("error") or ""),
        "events": list(state.get("events") or [])[-PROGRESS_EVENT_LIMIT:],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _progress_update(
    session_id: str,
    *,
    active: bool | None = None,
    status: str | None = None,
    final_output: str | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    with _progress_lock(session_id):
        state = _progress_load_unlocked(session_id)
        if active is not None:
            state["active"] = active
        if status is not None:
            state["status"] = status
        if final_output is not None:
            state["final_output"] = final_output
        if error is not None:
            state["error"] = error
        state["updated_at"] = _utc_now()
        _progress_save_unlocked(session_id, state)
        return state


def _progress_append(
    session_id: str,
    *,
    kind: str,
    title: str,
    detail: str = "",
    level: str = "info",
    active: bool | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    with _progress_lock(session_id):
        state = _progress_load_unlocked(session_id)
        if active is not None:
            state["active"] = active
        if status is not None:
            state["status"] = status
        event = {
            "kind": kind,
            "title": title,
            "detail": detail,
            "created_at": _utc_now(),
            "level": level,
        }
        events = list(state.get("events") or [])
        events.append(event)
        state["events"] = events[-PROGRESS_EVENT_LIMIT:]
        state["updated_at"] = event["created_at"]
        _progress_save_unlocked(session_id, state)
        return state


def read_progress(session_id: str) -> dict[str, Any]:
    session_id = _normalize_session_id(session_id)
    with _progress_lock(session_id):
        return _progress_load_unlocked(session_id)


@dataclasses.dataclass
class RunProgressHooks(RunHooksBase[ResearchContext, Any]):
    session_id: str
    turn_id: str
    agent_start_label: str | None = None

    def _record(
        self,
        *,
        kind: str,
        title: str,
        detail: str = "",
        level: str = "info",
        active: bool | None = None,
        status: str | None = None,
    ) -> None:
        event_title = (
            self.agent_start_label
            if kind == "agent_start" and self.agent_start_label
            else title
        )
        _turns_append(
            self.session_id,
            self.turn_id,
            kind=kind,
            title=event_title,
            detail=detail,
            level=level,
            active=active,
            status=status,
        )

    async def on_agent_start(self, context, agent) -> None:  # noqa: ANN001
        is_resume = bool(self.agent_start_label)
        self._record(
            kind="agent_start",
            title=f"Agent started: {getattr(agent, 'name', 'assistant')}",
            detail="Continuing after the tool call was approved." if is_resume else "Preparing the next response.",
            status="Resuming agent" if is_resume else "Starting agent",
        )

    async def on_llm_start(self, context, agent, system_prompt, input_items) -> None:  # noqa: ANN001
        detail_parts = [f"Input items: {len(input_items)}"]
        model_name = getattr(getattr(agent, "model", None), "model", None) or getattr(getattr(agent, "model", None), "name", None)
        if model_name:
            detail_parts.append(f"Model: {model_name}")
        self._record(
            kind="llm_start",
            title="Model request started",
            detail=" · ".join(detail_parts),
            status="Sending to the model",
        )

    async def on_llm_end(self, context, agent, response) -> None:  # noqa: ANN001
        items = list(getattr(response, "output", []) or [])
        summary: list[str] = []
        for item in items:
            item_type = str(getattr(item, "type", "") or item.__class__.__name__)
            item_name = str(getattr(item, "tool_name", "") or getattr(item, "name", "") or "").strip()
            if item_type == "tool_call_item" and item_name:
                summary.append(f"tool call {item_name}")
            elif item_type == "reasoning_item":
                summary.append("reasoning item recorded")
            elif item_type in {"message", "message_output_created"}:
                summary.append("assistant draft message")
            else:
                summary.append(item_type.replace("_", " "))
        detail = ", ".join(summary) if summary else "Model returned no visible items."
        self._record(
            kind="llm_end",
            title="Model response received",
            detail=detail,
            status="Waiting for the assistant",
        )

    async def on_tool_start(self, context, agent, tool) -> None:  # noqa: ANN001
        tool_name = _truncate_text(getattr(context, "qualified_tool_name", None) or getattr(context, "tool_name", None) or getattr(tool, "name", None) or "tool", 80)
        args = _format_json_preview(getattr(context, "tool_arguments", ""), 260)
        self._record(
            kind="tool_start",
            title=f"Tool call: {tool_name}",
            detail=f"Arguments: {args}" if args else "Arguments: (none)",
            status=f"Running {tool_name}",
        )

    async def on_tool_end(self, context, agent, tool, result) -> None:  # noqa: ANN001
        tool_name = _truncate_text(getattr(context, "qualified_tool_name", None) or getattr(context, "tool_name", None) or getattr(tool, "name", None) or "tool", 80)
        output = _format_json_preview(result, 320)
        self._record(
            kind="tool_end",
            title=f"Tool finished: {tool_name}",
            detail=f"Output: {output}" if output else "Output: (none)",
            status=f"Wrapped up {tool_name}",
        )
        research_context = getattr(context, "context", None)
        if research_context is not None:
            try:
                export_history_json_for_context(research_context)
            except Exception:
                pass

    async def on_agent_end(self, context, agent, output) -> None:  # noqa: ANN001
        self._record(
            kind="agent_end",
            title=f"Agent finished: {getattr(agent, 'name', 'assistant')}",
            detail="Run completed.",
            level="success",
            active=False,
            status="Wrapping up",
        )

    async def on_handoff(self, context, from_agent, to_agent) -> None:  # noqa: ANN001
        self._record(
            kind="handoff",
            title=f"Handoff to {getattr(to_agent, 'name', 'next agent')}",
            detail=f"From {getattr(from_agent, 'name', 'current agent')}.",
            status="Switching agents",
        )


def _build_session_record(session_id: str) -> ChatSessionRecord:
    state_path, history_db_path = _session_paths(session_id)
    meta = _load_session_meta(session_id)
    created_at = _session_created_at_from_meta(meta, "") or _path_mtime_iso(state_path) or _path_mtime_iso(history_db_path)
    message_count, updated_at = _history_stats(history_db_path)
    if not created_at:
        created_at = updated_at or _utc_now()
    if not updated_at:
        updated_at = created_at
    return ChatSessionRecord(
        id=session_id,
        name=_session_name(session_id, meta),
        created_at=created_at,
        updated_at=updated_at,
        message_count=message_count,
    )


def list_sessions() -> list[ChatSessionRecord]:
    SESSION_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    records: list[ChatSessionRecord] = []
    for child in SESSION_STORAGE_DIR.iterdir():
        if not child.is_dir():
            continue
        session_id = child.name
        try:
            normalized = _normalize_session_id(session_id)
        except ValueError:
            continue
        state_path = child / SESSION_STATE_FILENAME
        history_db_path = child / SESSION_HISTORY_DB_FILENAME
        meta_path = child / WEB_SESSION_META_FILENAME
        if not state_path.exists() and not history_db_path.exists() and not meta_path.exists():
            continue
        records.append(_build_session_record(normalized))
    records.sort(key=lambda item: (item.updated_at, item.created_at, item.id), reverse=True)
    return records


def _create_research_context(session_id: str) -> ResearchContext:
    session_id = _normalize_session_id(session_id)
    state_path, history_db_path = _session_paths(session_id)
    _ensure_parent_dir(state_path)
    _ensure_parent_dir(history_db_path)
    session = ResearchSession.load(state_path)
    return ResearchContext(
        session_id=session_id,
        session=session,
        state_path=state_path,
        history_db_path=history_db_path,
        history_session_id=session_id,
    )


def create_session(name: str | None = None) -> ChatSessionRecord:
    SESSION_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    session_id = _generate_session_id()
    context = _create_research_context(session_id)
    context.save()
    meta = {
        "name": name or f"chat_{session_id}",
        "created_at": _utc_now(),
        "updated_at": _utc_now(),
    }
    _save_session_meta(session_id, meta)
    return _build_session_record(session_id)


def rename_session(session_id: str, name: str) -> ChatSessionRecord:
    session_id = _normalize_session_id(session_id)
    context = _create_research_context(session_id)
    context.save()
    meta = _load_session_meta(session_id)
    if not meta:
        meta = {
            "created_at": _utc_now(),
        }
    meta["name"] = name.strip() or f"chat_{session_id}"
    meta["updated_at"] = _utc_now()
    _save_session_meta(session_id, meta)
    return _build_session_record(session_id)


def delete_session(session_id: str) -> None:
    session_id = _normalize_session_id(session_id)
    session_dir = _session_dir(session_id)
    if not session_dir.exists():
        raise FileNotFoundError(f"Session '{session_id}' does not exist.")
    _approval_requests_clear_session(session_id)
    shutil.rmtree(session_dir)


def _parse_message_content(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, dict):
        text = content.get("text") or content.get("content")
        return str(text).strip() if text is not None else ""
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                if item.strip():
                    parts.append(item.strip())
                continue
            if isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if text is not None:
                    text_value = str(text).strip()
                    if text_value:
                        parts.append(text_value)
        return "\n".join(parts).strip()
    return str(content).strip()


def _message_role(data: dict[str, Any]) -> str | None:
    role = data.get("role")
    if role in {"user", "assistant"}:
        return str(role)
    if data.get("type") == "message" and role in {"user", "assistant"}:
        return str(role)
    return None


def load_messages(session_id: str) -> list[dict[str, Any]]:
    session_id = _normalize_session_id(session_id)
    _, history_db_path = _session_paths(session_id)
    if not history_db_path.exists():
        return []
    turns_state = _turns_load_unlocked(session_id)
    turns_by_index = {
        int(turn.get("turn_index") or 0): turn
        for turn in list(turns_state.get("turns") or [])
        if int(turn.get("turn_index") or 0) > 0
    }

    with sqlite3.connect(str(history_db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, created_at, message_data
            FROM agent_messages
            WHERE session_id = ?
            ORDER BY id ASC
            """,
            (session_id,),
        ).fetchall()

    messages: list[dict[str, Any]] = []
    turn_index = 0
    for row in rows:
        try:
            data = json.loads(row["message_data"])
        except json.JSONDecodeError:
            continue
        role = _message_role(data)
        if role is None:
            continue
        if role == "user":
            turn_index += 1
            turn = turns_by_index.get(turn_index)
            messages.append(
                {
                    "id": int(row["id"]),
                    "role": role,
                    "content": _parse_message_content(data.get("content")),
                    "created_at": str(row["created_at"]),
                    "turn_index": turn_index,
                    "turn_id": str(turn.get("turn_id") or "") if turn else "",
                }
            )
            if turn:
                messages.append(
                    {
                        "id": f"progress-{turn.get('turn_id')}",
                        "role": "assistant",
                        "type": "progress",
                        "turn_id": str(turn.get("turn_id") or ""),
                        "turn_index": turn_index,
                        "status": str(turn.get("status") or "Idle"),
                        "note": "Visible model and tool activity for this turn.",
                        "events": list(turn.get("events") or []),
                        "final_output": str(turn.get("final_output") or ""),
                        "error": str(turn.get("error") or ""),
                        "active": bool(turn.get("active")),
                        "created_at": str(turn.get("created_at") or row["created_at"]),
                        "updated_at": str(turn.get("updated_at") or row["created_at"]),
                        "prompt": str(turn.get("prompt") or ""),
                        "approval_required": bool(turn.get("approval_required")),
                        "approval_id": str(turn.get("approval_id") or ""),
                        "approval_requested_at": str(turn.get("approval_requested_at") or ""),
                        "approval_decided_at": str(turn.get("approval_decided_at") or ""),
                        "approval_decision": str(turn.get("approval_decision") or ""),
                        "approval_items": list(turn.get("approval_items") or []),
                    }
                )
            continue
        messages.append(
            {
                "id": int(row["id"]),
                "role": role,
                "content": _parse_message_content(data.get("content")),
                "created_at": str(row["created_at"]),
                "turn_index": turn_index,
                "turn_id": str(turns_by_index.get(turn_index, {}).get("turn_id") or ""),
            }
        )
    return messages


def list_messages(session_id: str) -> list[dict[str, Any]]:
    return load_messages(session_id)


def read_session_progress(session_id: str, turn_id: str | None = None) -> dict[str, Any]:
    session_id = _normalize_session_id(session_id)
    try:
        with _turn_lock(session_id):
            turn = _turns_get_unlocked(session_id, turn_id)
            if turn.get("turn_id"):
                return _turn_state_to_progress(session_id, turn)
        return read_progress(session_id)
    except Exception:
        return _progress_default_state(session_id)


def _client_from_settings(settings: WebSettings) -> AsyncOpenAI:
    backend = _normalize_backend(settings.backend)
    if backend == "ollama":
        api_key = _first_env("OLLAMA_API_KEY", "OPENAI_API_KEY", "TRITON_API_KEY") or DEFAULT_OLLAMA_API_KEY
        return AsyncOpenAI(base_url=settings.ollama_base_url or DEFAULT_OLLAMA_BASE_URL, api_key=api_key)

    api_key = settings.api_key.strip() or _first_env("OPENAI_API_KEY", "TRITON_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY or TRITON_API_KEY must be set in your environment or .env file.")
    return AsyncOpenAI(base_url=settings.api_base_url or DEFAULT_BASE_URL, api_key=api_key)


def _build_final_response(session_id: str, turn_id: str, final_output: str = "") -> dict[str, Any]:
    messages = load_messages(session_id)
    assistant_message = next((item for item in reversed(messages) if item["role"] == "assistant"), None)
    if assistant_message and assistant_message.get("content"):
        final_output = str(assistant_message["content"])
    record = _build_session_record(session_id)
    return {
        "session": record.to_dict(),
        "message": final_output,
        "final_output": final_output,
        "messages": messages,
        "turn_id": turn_id,
    }


def _queue_approval_request(
    *,
    session_id: str,
    turn_id: str,
    context: ResearchContext,
    agent,
    history,
    hooks,
    prompt: str,
    result,
) -> dict[str, Any]:
    interruptions = list(getattr(result, "interruptions", []) or [])
    if not interruptions:
        final_output = str(getattr(result, "final_output", "") or "").strip()
        return _build_final_response(session_id, turn_id, final_output=final_output)

    approval_id = _generate_approval_id()
    approval_items = [_approval_item_preview(item) for item in interruptions]
    state = None
    to_state = getattr(result, "to_state", None)
    if callable(to_state):
        state = to_state()
    pending = PendingApprovalRequest(
        approval_id=approval_id,
        session_id=session_id,
        turn_id=turn_id,
        context=context,
        agent=agent,
        state=state,
        history=history,
        hooks=hooks,
        interruptions=interruptions,
        prompt=prompt,
        created_at=_utc_now(),
    )
    _approval_requests_store(pending)
    _turns_update(
        session_id,
        turn_id,
        active=True,
        status="Approval required",
        approval_required=True,
        approval_id=approval_id,
        approval_requested_at=pending.created_at,
        approval_items=approval_items,
        approval_decision="",
        approval_decided_at="",
    )
    _turns_append(
        session_id,
        turn_id,
        kind="approval_request",
        title="Approval required",
        detail=f"User approval required for {len(approval_items)} tool call(s).",
        level="info",
        active=True,
        status="Approval required",
    )
    return {
        "session": _build_session_record(session_id).to_dict(),
        "message": "",
        "final_output": "",
        "messages": load_messages(session_id),
        "turn_id": turn_id,
        "approval_required": True,
        "approval": pending.to_payload(),
    }


def _finalize_completed_run(
    *,
    session_id: str,
    turn_id: str,
    context: ResearchContext,
    final_output: str,
) -> dict[str, Any]:
    _turns_update(
        session_id,
        turn_id,
        active=False,
        status="Completed",
        final_output=final_output,
        error="",
        approval_required=False,
        approval_id="",
        approval_requested_at="",
        approval_decided_at=_utc_now(),
        approval_decision="approved",
        approval_items=[],
    )
    context.save()
    _export_history_json(context)
    return _build_final_response(session_id, turn_id, final_output=final_output)


def _finalize_denied_run(
    *,
    session_id: str,
    turn_id: str,
    context: ResearchContext,
    reason: str,
) -> dict[str, Any]:
    _turns_update(
        session_id,
        turn_id,
        active=False,
        status="Approval denied",
        final_output="",
        error=reason,
        approval_required=False,
        approval_id="",
        approval_requested_at="",
        approval_decided_at=_utc_now(),
        approval_decision="denied",
        approval_items=[],
    )
    _turns_append(
        session_id,
        turn_id,
        kind="approval_denied",
        title="Approval denied",
        detail=reason,
        level="error",
        active=False,
        status="Approval denied",
    )
    context.save()
    _export_history_json(context)
    messages = load_messages(session_id)
    record = _build_session_record(session_id)
    return {
        "session": record.to_dict(),
        "message": "",
        "final_output": "",
        "messages": messages,
        "turn_id": turn_id,
        "approval_required": False,
        "approval": None,
    }


def _run_with_explicit_approval(
    *,
    session_id: str,
    turn_id: str,
    context: ResearchContext,
    agent,
    history,
    hooks,
    prompt: str,
    result,
) -> dict[str, Any]:
    interruptions = list(getattr(result, "interruptions", []) or [])
    if interruptions:
        return _queue_approval_request(
            session_id=session_id,
            turn_id=turn_id,
            context=context,
            agent=agent,
            history=history,
            hooks=hooks,
            prompt=prompt,
            result=result,
        )

    final_output = str(getattr(result, "final_output", "") or "").strip()
    return _finalize_completed_run(
        session_id=session_id,
        turn_id=turn_id,
        context=context,
        final_output=final_output,
    )


def _resume_pending_approval(approval_id: str, decision: str) -> dict[str, Any]:
    pending = _approval_requests_pop(approval_id)
    if pending is None:
        raise FileNotFoundError(f"Approval request '{approval_id}' not found.")
    if pending.state is None:
        raise RuntimeError("Approval state is unavailable for this request.")

    if decision == "deny":
        for item in pending.interruptions:
            try:
                pending.state.reject(item, rejection_message="User rejected the tool call.")
            except Exception:
                pass
        return _finalize_denied_run(
            session_id=pending.session_id,
            turn_id=pending.turn_id,
            context=pending.context,
            reason="User rejected the tool call.",
        )

    for item in pending.interruptions:
        pending.state.approve(item)

    pending.hooks.agent_start_label = f"Agent resumed after tool call approval: {getattr(pending.agent, 'name', 'assistant')}"
    result = Runner.run_sync(pending.agent, pending.state, session=pending.history, hooks=pending.hooks)
    while getattr(result, "interruptions", None):
        return _queue_approval_request(
            session_id=pending.session_id,
            turn_id=pending.turn_id,
            context=pending.context,
            agent=pending.agent,
            history=pending.history,
            hooks=pending.hooks,
            prompt=pending.prompt,
            result=result,
        )

    final_output = str(getattr(result, "final_output", "") or "").strip()
    return _finalize_completed_run(
        session_id=pending.session_id,
        turn_id=pending.turn_id,
        context=pending.context,
        final_output=final_output,
    )


def run_chat_message(
    session_id: str,
    prompt: str,
    settings: WebSettings | None = None,
    *,
    turn_id: str | None = None,
) -> dict[str, Any]:
    session_id = _normalize_session_id(session_id)
    settings = settings or WebSettings.load()
    context = _create_research_context(session_id)
    agent = build_agent(model_name=settings.active_model(), client=_client_from_settings(settings))
    turn_id = str(turn_id or _generate_session_id())
    history = SQLiteSession(
        session_id=context.history_session_id,
        db_path=context.history_db_path or ":memory:",
    )
    _turns_begin_turn(session_id, turn_id=turn_id, prompt=prompt)
    hooks = RunProgressHooks(session_id=session_id, turn_id=turn_id)
    _turns_update(session_id, turn_id, active=True, status="Queued request", prompt=prompt)
    _turns_append(
        session_id,
        turn_id,
        kind="user_prompt",
        title="Queued request",
        detail=_truncate_text(prompt, 260),
        status="Queued request",
    )
    try:
        result = Runner.run_sync(agent, prompt, context=context, session=history, hooks=hooks)
        return _run_with_explicit_approval(
            session_id=session_id,
            turn_id=turn_id,
            context=context,
            agent=agent,
            history=history,
            hooks=hooks,
            prompt=prompt,
            result=result,
        )
    except Exception as exc:
        _turns_update(
            session_id,
            turn_id,
            active=False,
            status="Failed",
            error=_truncate_text(exc, 300),
        )
        _turns_append(
            session_id,
            turn_id,
            kind="error",
            title="Run failed",
            detail=_truncate_text(exc, 300),
            level="error",
            active=False,
            status="Failed",
        )
        raise
    finally:
        context.save()
        _export_history_json(context)


def _available_models_with_status(base_url: str, api_key: str | None = None) -> tuple[list[str], str | None]:
    url = base_url.rstrip("/") + "/models"
    request = Request(url)
    if api_key:
        request.add_header("Authorization", f"Bearer {api_key}")
    try:
        with urlopen(request, timeout=5) as response:
            raw = response.read()
    except HTTPError as exc:
        if exc.code in {401, 403}:
            return [], f"Authentication failed for {url}. Check api_base_url and api_key."
        return [], f"Could not load models ({exc.code})."
    except (URLError, OSError):  # noqa: PERF203
        return [], f"Could not reach {url}. Check api_base_url."

    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        return [], "Model list response was not valid JSON."

    models: list[str] = []
    for item in data.get("data", []):
        if not isinstance(item, dict):
            continue
        name = item.get("id") or item.get("name")
        if name:
            models.append(str(name))
    models.sort()
    if not models:
        return [], "No models were returned by the endpoint."
    return models, None


def _available_models(base_url: str, api_key: str | None = None) -> list[str]:
    models, _ = _available_models_with_status(base_url, api_key=api_key)
    return models


def _available_models_for_settings(settings: WebSettings) -> dict[str, Any]:
    ollama_models, ollama_message = _available_models_with_status(
        settings.ollama_base_url or DEFAULT_OLLAMA_BASE_URL,
        api_key=None,
    )
    api_models, api_message = _available_models_with_status(
        settings.api_base_url or DEFAULT_BASE_URL,
        api_key=settings.api_key.strip() or _first_env("OPENAI_API_KEY", "TRITON_API_KEY"),
    )
    return {
        "ollama_available_models": ollama_models,
        "api_available_models": api_models,
        "ollama_models_message": ollama_message,
        "api_models_message": api_message,
    }


def test_settings_connection(
    settings: WebSettings | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    settings = WebSettings.from_payload(payload, settings or WebSettings.load()) if payload else (settings or WebSettings.load())
    backend = _normalize_backend(settings.backend)
    if backend == "ollama":
        base_url = settings.ollama_base_url or DEFAULT_OLLAMA_BASE_URL
        api_key = None
        model = settings.ollama_model
    else:
        base_url = settings.api_base_url or DEFAULT_BASE_URL
        api_key = settings.api_key.strip() or _first_env("OPENAI_API_KEY", "TRITON_API_KEY")
        model = settings.api_model
    models, message = _available_models_with_status(base_url, api_key=api_key)
    models_message = message or ("Connected" if models else "No models available.")
    message_key = "ollama_models_message" if backend == "ollama" else "api_models_message"
    return {
        "ok": bool(models),
        "backend": backend,
        "base_url": base_url,
        "model": model,
        "available_models": models,
        "message": models_message,
        message_key: models_message,
    }


def read_settings() -> dict[str, Any]:
    settings = WebSettings.load()
    data = dataclasses.asdict(settings)
    data["base_url"] = settings.active_base_url()
    data["model"] = settings.active_model()
    data["active_backend"] = settings.backend
    data.update(_available_models_for_settings(settings))
    data["available_models"] = (
        data["ollama_available_models"]
        if settings.backend == "ollama"
        else data["api_available_models"]
    )
    data["connection"] = test_settings_connection(settings)
    return data


def update_settings(payload: dict[str, Any]) -> dict[str, Any]:
    current = WebSettings.load()
    updated = WebSettings.from_payload(payload, current)
    updated.save()
    return read_settings()


def _json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, Any]) -> None:
    data = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(data)


def _text_response(handler: BaseHTTPRequestHandler, status: int, body: str, content_type: str = "text/plain; charset=utf-8") -> None:
    data = body.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(data)


def _read_json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    content_length = int(handler.headers.get("Content-Length", "0") or "0")
    if content_length <= 0:
        return {}
    raw = handler.rfile.read(content_length)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("Request body must be valid JSON.") from exc
    if not isinstance(parsed, dict):
        raise ValueError("Request body must be a JSON object.")
    return parsed


def _serve_static_file(handler: BaseHTTPRequestHandler, path: Path) -> None:
    if not path.exists() or not path.is_file():
        _text_response(handler, HTTPStatus.NOT_FOUND, "Not found")
        return

    suffix = path.suffix.lower()
    content_type = {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".svg": "image/svg+xml",
        ".json": "application/json; charset=utf-8",
    }.get(suffix, "application/octet-stream")
    _text_response(handler, HTTPStatus.OK, path.read_text(encoding="utf-8"), content_type=content_type)


def _dialog_cancelled(stderr: str) -> bool:
    lowered = stderr.strip().lower()
    return "user canceled" in lowered or "user cancelled" in lowered


def _normalize_selected_path(raw_path: str) -> str:
    selected = Path(raw_path.strip()).expanduser()
    if not selected.is_absolute():
        selected = selected.resolve()
    return str(selected)


def _pick_composer_path(kind: str) -> dict[str, Any]:
    if kind not in {"bib", "folder"}:
        raise ValueError("File picker kind must be 'bib' or 'folder'.")

    if sys.platform == "darwin":
        if kind == "bib":
            script = 'set selectedFile to choose file with prompt "Select a .bib file"\nPOSIX path of selectedFile'
        else:
            script = 'set selectedFolder to choose folder with prompt "Select a folder"\nPOSIX path of selectedFolder'
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        if result.returncode != 0:
            stderr = (result.stderr or "").strip()
            if _dialog_cancelled(stderr):
                return {"canceled": True, "path": None}
            raise RuntimeError(stderr or "Could not open the file picker.")
        selected_path = result.stdout.strip()
    else:
        try:
            import tkinter as tk
            from tkinter import filedialog
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("File selection is not available on this platform.") from exc

        root = tk.Tk()
        root.withdraw()
        try:
            if kind == "bib":
                selected_path = filedialog.askopenfilename(
                    title="Select a .bib file",
                    filetypes=[("BibTeX files", "*.bib"), ("All files", "*.*")],
                )
            else:
                selected_path = filedialog.askdirectory(title="Select a folder")
        finally:
            root.destroy()

        if not selected_path:
            return {"canceled": True, "path": None}

    normalized_path = _normalize_selected_path(selected_path)
    selected = Path(normalized_path)
    if kind == "bib" and selected.suffix.lower() != ".bib":
        raise ValueError("Please choose a .bib file.")
    if kind == "folder" and not selected.is_dir():
        raise ValueError("Please choose a folder.")
    return {"canceled": False, "path": normalized_path}


class WebRequestHandler(BaseHTTPRequestHandler):
    server_version = "PaperResearchWeb/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    @property
    def store(self) -> "WebAppStore":
        return self.server.store  # type: ignore[attr-defined]

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            if path == "/":
                _serve_static_file(self, self.store.web_dir / "index.html")
                return
            if method == "GET" and not path.startswith("/api/"):
                relative_path = path.removeprefix("/")
                if relative_path:
                    asset_path = (self.store.web_dir / relative_path).resolve()
                    web_root = self.store.web_dir.resolve()
                    if web_root not in asset_path.parents and asset_path != web_root:
                        _text_response(self, HTTPStatus.FORBIDDEN, "Forbidden")
                        return
                    if asset_path.exists() and asset_path.is_file():
                        _serve_static_file(self, asset_path)
                        return
            if path == "/api/sessions" and method == "GET":
                _json_response(self, HTTPStatus.OK, {"sessions": [record.to_dict() for record in self.store.list_sessions()]})
                return
            if path == "/api/sessions" and method == "POST":
                body = _read_json_body(self)
                session = self.store.create_session(name=body.get("name"))
                _json_response(self, HTTPStatus.CREATED, {"session": session.to_dict()})
                return
            if path.startswith("/api/sessions/"):
                self._handle_session_route(method, path)
                return
            if path == "/api/settings" and method == "GET":
                _json_response(self, HTTPStatus.OK, self.store.read_settings())
                return
            if path == "/api/settings" and method == "PUT":
                body = _read_json_body(self)
                _json_response(self, HTTPStatus.OK, self.store.update_settings(body))
                return
            if path == "/api/settings/test" and method == "POST":
                body = _read_json_body(self)
                _json_response(self, HTTPStatus.OK, self.store.test_settings_connection(body))
                return
            if path == "/api/file-picker" and method == "POST":
                body = _read_json_body(self)
                kind = str(body.get("kind") or "").strip().lower()
                _json_response(self, HTTPStatus.OK, _pick_composer_path(kind))
                return
            _text_response(self, HTTPStatus.NOT_FOUND, "Not found")
        except ValueError as exc:
            _json_response(self, HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except FileNotFoundError as exc:
            _json_response(self, HTTPStatus.NOT_FOUND, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            _json_response(self, HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def _handle_session_route(self, method: str, path: str) -> None:
        parts = [part for part in path.split("/") if part]
        if len(parts) < 3:
            _text_response(self, HTTPStatus.NOT_FOUND, "Not found")
            return
        session_id = unquote(parts[2])
        if len(parts) == 3 and method == "PATCH":
            body = _read_json_body(self)
            name = str(body.get("name") or "").strip()
            if not name:
                raise ValueError("Session name cannot be empty.")
            session = self.store.rename_session(session_id, name)
            _json_response(self, HTTPStatus.OK, {"session": session.to_dict()})
            return
        if len(parts) == 3 and method == "DELETE":
            self.store.delete_session(session_id)
            _json_response(self, HTTPStatus.OK, {"deleted": True, "session_id": session_id})
            return
        if len(parts) == 4 and parts[3] == "messages" and method == "GET":
            record = self.store.get_session(session_id)
            messages = self.store.load_messages(session_id)
            _json_response(
                self,
                HTTPStatus.OK,
                {
                    "session": record.to_dict(),
                    "messages": messages,
                },
            )
            return
        if len(parts) == 4 and parts[3] == "messages" and method == "POST":
            body = _read_json_body(self)
            content = str(body.get("content") or "").strip()
            if not content:
                raise ValueError("Message content cannot be empty.")
            result = self.store.run_chat_message(session_id, content, turn_id=str(body.get("turn_id") or "").strip() or None)
            _json_response(self, HTTPStatus.OK, result)
            return
        if len(parts) == 4 and parts[3] == "progress" and method == "GET":
            turn_id = str(parse_qs(parsed.query).get("turn_id", [""])[0]).strip() or None
            try:
                progress = self.store.read_session_progress(session_id, turn_id=turn_id)
            except Exception:
                progress = _progress_default_state(session_id)
            _json_response(self, HTTPStatus.OK, {"progress": progress})
            return
        if len(parts) == 5 and parts[3] == "approvals" and method == "POST":
            approval_id = unquote(parts[4])
            body = _read_json_body(self)
            action = str(body.get("action") or "").strip().lower()
            if action not in {"approve", "deny"}:
                raise ValueError("Approval action must be either 'approve' or 'deny'.")
            result = self.store.respond_to_approval(session_id, approval_id, action)
            _json_response(self, HTTPStatus.OK, result)
            return
        if len(parts) == 3 and method == "GET":
            record = self.store.get_session(session_id)
            _json_response(self, HTTPStatus.OK, {"session": record.to_dict()})
            return
        _text_response(self, HTTPStatus.NOT_FOUND, "Not found")

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_PATCH(self) -> None:  # noqa: N802
        self._dispatch("PATCH")

    def do_PUT(self) -> None:  # noqa: N802
        self._dispatch("PUT")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")


class WebAppStore:
    def __init__(self, web_dir: Path | None = None):
        self.web_dir = web_dir or get_web_assets_dir()
        self.settings_lock = threading.Lock()
        self.session_mutation_lock = threading.Lock()

    def list_sessions(self) -> list[ChatSessionRecord]:
        return list_sessions()

    def get_session(self, session_id: str) -> ChatSessionRecord:
        session_id = _normalize_session_id(session_id)
        record = _build_session_record(session_id)
        if not (_session_dir(session_id) / SESSION_STATE_FILENAME).exists() and not (_session_dir(session_id) / SESSION_HISTORY_DB_FILENAME).exists():
            raise FileNotFoundError(f"Session '{session_id}' does not exist.")
        return record

    def create_session(self, name: str | None = None) -> ChatSessionRecord:
        with self.session_mutation_lock:
            return create_session(name=name)

    def rename_session(self, session_id: str, name: str) -> ChatSessionRecord:
        with self.session_mutation_lock:
            return rename_session(session_id, name)

    def delete_session(self, session_id: str) -> None:
        with self.session_mutation_lock:
            delete_session(session_id)

    def load_messages(self, session_id: str) -> list[dict[str, Any]]:
        return load_messages(session_id)

    def read_session_progress(self, session_id: str, turn_id: str | None = None) -> dict[str, Any]:
        return read_session_progress(session_id, turn_id=turn_id)

    def run_chat_message(self, session_id: str, prompt: str, turn_id: str | None = None) -> dict[str, Any]:
        return run_chat_message(session_id, prompt, turn_id=turn_id)

    def respond_to_approval(self, session_id: str, approval_id: str, action: str) -> dict[str, Any]:
        session_id = _normalize_session_id(session_id)
        pending = _approval_requests_get(approval_id)
        if pending is None:
            raise FileNotFoundError(f"Approval request '{approval_id}' not found.")
        if pending.session_id != session_id:
            raise FileNotFoundError(f"Approval request '{approval_id}' not found for session '{session_id}'.")
        return _resume_pending_approval(approval_id, action)

    def read_settings(self) -> dict[str, Any]:
        with self.settings_lock:
            return read_settings()

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.settings_lock:
            return update_settings(payload)

    def test_settings_connection(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        with self.settings_lock:
            return test_settings_connection(payload=payload)


def run_web_app(host: str = "127.0.0.1", port: int = 8000, *, open_browser: bool = False) -> None:
    set_tracing_disabled(True)
    SESSION_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((host, port), WebRequestHandler)
    actual_port = server.server_address[1]
    server.store = WebAppStore()  # type: ignore[attr-defined]
    if open_browser:
        browser_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
        browser_url = f"http://{browser_host}:{actual_port}"
        browser_timer = threading.Timer(0.5, webbrowser.open, args=(browser_url,), kwargs={"new": 1})
        browser_timer.daemon = True
        browser_timer.start()
    print(f"Paper Research web UI running at http://{host}:{actual_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
