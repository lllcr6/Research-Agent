from __future__ import annotations

import dataclasses
import json
import re
import sqlite3
import shutil
import threading
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse, unquote
from urllib.request import urlopen
try:
    from agents import Runner, set_tracing_disabled
    from agents.memory.sqlite_session import SQLiteSession
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    from ._compat_agents import Runner, set_tracing_disabled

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
from .history_export import export_history_sqlite_to_json
from .session import ResearchSession


SESSION_STORAGE_DIR = Path("agent_sessions")
SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
SESSION_STATE_FILENAME = "state.json"
SESSION_HISTORY_DB_FILENAME = "history.sqlite"
WEB_SESSION_META_FILENAME = "web.json"
WEB_SETTINGS_FILENAME = "web_settings.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _generate_session_id() -> str:
    from uuid import uuid4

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


@dataclasses.dataclass
class WebSettings:
    backend: str
    base_url: str
    model: str

    @classmethod
    def load(cls) -> "WebSettings":
        SESSION_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        path = SESSION_STORAGE_DIR / WEB_SETTINGS_FILENAME
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            backend = str(raw.get("backend") or _default_backend()).strip().lower()
            return cls(
                backend=backend,
                base_url=str(raw.get("base_url") or _default_base_url(backend)),
                model=str(raw.get("model") or _default_model(backend)),
            )
        backend = "ollama"
        return cls(backend=backend, base_url=_default_base_url(backend), model=_default_model(backend))

    def save(self) -> None:
        SESSION_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        path = SESSION_STORAGE_DIR / WEB_SETTINGS_FILENAME
        path.write_text(json.dumps(dataclasses.asdict(self), indent=2, sort_keys=True), encoding="utf-8")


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
    for row in rows:
        try:
            data = json.loads(row["message_data"])
        except json.JSONDecodeError:
            continue
        role = _message_role(data)
        if role is None:
            continue
        messages.append(
            {
                "id": int(row["id"]),
                "role": role,
                "content": _parse_message_content(data.get("content")),
                "created_at": str(row["created_at"]),
            }
        )
    return messages


def list_messages(session_id: str) -> list[dict[str, Any]]:
    return load_messages(session_id)


def _client_from_settings(settings: WebSettings) -> AsyncOpenAI:
    backend = settings.backend.strip().lower()
    if backend == "ollama":
        api_key = _first_env("OLLAMA_API_KEY", "OPENAI_API_KEY", "TRITON_API_KEY") or DEFAULT_OLLAMA_API_KEY
        return AsyncOpenAI(base_url=settings.base_url or DEFAULT_OLLAMA_BASE_URL, api_key=api_key)

    api_key = _first_env("OPENAI_API_KEY", "TRITON_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY or TRITON_API_KEY must be set in your environment or .env file.")
    return AsyncOpenAI(base_url=settings.base_url or DEFAULT_BASE_URL, api_key=api_key)


def _handle_interruptions(result, agent, history) -> object:
    state = result.to_state()
    interruptions = list(getattr(result, "interruptions", []) or [])
    for item in interruptions:
        state.approve(item)
    return Runner.run_sync(agent, state, session=history)


def run_chat_message(session_id: str, prompt: str, settings: WebSettings | None = None) -> dict[str, Any]:
    session_id = _normalize_session_id(session_id)
    settings = settings or WebSettings.load()
    context = _create_research_context(session_id)
    agent = build_agent(model_name=settings.model, client=_client_from_settings(settings))
    history = SQLiteSession(
        session_id=context.history_session_id,
        db_path=context.history_db_path or ":memory:",
    )
    try:
        result = Runner.run_sync(agent, prompt, context=context, session=history)
        while getattr(result, "interruptions", None):
            result = _handle_interruptions(result, agent, history)
        messages = load_messages(session_id)
        assistant_message = next((item for item in reversed(messages) if item["role"] == "assistant"), None)
        final_output = str(getattr(result, "final_output", "") or "").strip()
        response_text = assistant_message["content"] if assistant_message and assistant_message.get("content") else final_output
        record = _build_session_record(session_id)
        return {
            "session": record.to_dict(),
            "message": response_text,
            "final_output": final_output,
            "messages": messages,
        }
    finally:
        context.save()
        _export_history_json(context)


def _available_models(settings: WebSettings) -> list[str]:
    url = settings.base_url.rstrip("/") + "/models"
    try:
        with urlopen(url, timeout=5) as response:
            raw = response.read()
    except (URLError, OSError):  # noqa: PERF203
        return []

    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        return []

    models: list[str] = []
    for item in data.get("data", []):
        if not isinstance(item, dict):
            continue
        name = item.get("id") or item.get("name")
        if name:
            models.append(str(name))
    models.sort()
    return models


def test_settings_connection(settings: WebSettings | None = None) -> dict[str, Any]:
    settings = settings or WebSettings.load()
    models = _available_models(settings)
    return {
        "ok": bool(models) or settings.backend.strip().lower() != "ollama",
        "backend": settings.backend,
        "base_url": settings.base_url,
        "model": settings.model,
        "available_models": models,
    }


def read_settings() -> dict[str, Any]:
    settings = WebSettings.load()
    data = dataclasses.asdict(settings)
    data["available_models"] = _available_models(settings)
    data["connection"] = test_settings_connection(settings)
    return data


def update_settings(payload: dict[str, Any]) -> dict[str, Any]:
    current = WebSettings.load()
    backend = str(payload.get("backend") or current.backend).strip().lower()
    base_url = str(payload.get("base_url") or current.base_url).strip()
    model = str(payload.get("model") or current.model).strip()
    updated = WebSettings(backend=backend, base_url=base_url, model=model)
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
            if path.startswith("/assets/") or path in {"/styles.css", "/app.js"}:
                relative_path = path.removeprefix("/assets/") if path.startswith("/assets/") else path.removeprefix("/")
                asset_path = (self.store.web_dir / relative_path).resolve()
                web_root = self.store.web_dir.resolve()
                if web_root not in asset_path.parents and asset_path != web_root:
                    _text_response(self, HTTPStatus.FORBIDDEN, "Forbidden")
                    return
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
                _json_response(self, HTTPStatus.OK, self.store.test_settings_connection())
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
            result = self.store.run_chat_message(session_id, content)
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
        self.web_dir = web_dir or (Path(__file__).resolve().parents[1] / "web")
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

    def run_chat_message(self, session_id: str, prompt: str) -> dict[str, Any]:
        return run_chat_message(session_id, prompt)

    def read_settings(self) -> dict[str, Any]:
        with self.settings_lock:
            return read_settings()

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.settings_lock:
            return update_settings(payload)

    def test_settings_connection(self) -> dict[str, Any]:
        with self.settings_lock:
            return test_settings_connection()


def run_web_app(host: str = "127.0.0.1", port: int = 8000) -> None:
    set_tracing_disabled(True)
    SESSION_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((host, port), WebRequestHandler)
    server.store = WebAppStore()  # type: ignore[attr-defined]
    print(f"Paper Research web UI running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
