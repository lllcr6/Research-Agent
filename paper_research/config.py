from __future__ import annotations

import os

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    def load_dotenv(*args, **kwargs):  # type: ignore[no-redef]
        return False

try:
    from openai import AsyncOpenAI
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    from ._compat_openai import AsyncOpenAI

DEFAULT_MODEL = "api-llama-4-scout"
DEFAULT_BASE_URL = "https://tritonai-api.ucsd.edu/v1"
DEFAULT_MODEL_BACKEND = "openai"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434/v1"
DEFAULT_OLLAMA_MODEL = "qwen3.5:2b"
DEFAULT_OLLAMA_API_KEY = "ollama"


def _first_env(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def resolve_model_backend(explicit: str | None = None) -> str:
    load_dotenv()
    if explicit:
        return explicit.strip().lower()

    env_backend = _first_env("MODEL_BACKEND")
    if env_backend:
        return env_backend.strip().lower()

    if _first_env("OLLAMA_BASE_URL", "OLLAMA_MODEL", "OLLAMA_API_KEY"):
        return "ollama"

    return DEFAULT_MODEL_BACKEND


def resolve_model_name(explicit: str | None = None, backend: str | None = None) -> str:
    load_dotenv()
    if explicit:
        return explicit

    if resolve_model_backend(backend) == "ollama":
        return _first_env("OLLAMA_MODEL") or DEFAULT_OLLAMA_MODEL

    return _first_env("OPENAI_MODEL", "TRITON_MODEL") or DEFAULT_MODEL


def resolve_backend_url(explicit: str | None = None, backend: str | None = None) -> str:
    load_dotenv()
    if explicit:
        return explicit

    if resolve_model_backend(backend) == "ollama":
        return _first_env("OLLAMA_BASE_URL") or DEFAULT_OLLAMA_BASE_URL

    return _first_env("OPENAI_BASE_URL", "TRITON_BASE_URL") or DEFAULT_BASE_URL


def resolve_api_key(explicit: str | None = None, backend: str | None = None) -> str | None:
    load_dotenv()
    if explicit:
        return explicit

    if resolve_model_backend(backend) == "ollama":
        return _first_env("OLLAMA_API_KEY") or DEFAULT_OLLAMA_API_KEY

    return _first_env("OPENAI_API_KEY", "TRITON_API_KEY")


def load_client(
    backend: str | None = None,
    *,
    backend_url: str | None = None,
    api_key: str | None = None,
) -> AsyncOpenAI:
    load_dotenv()
    resolved_backend = resolve_model_backend(backend)
    if resolved_backend == "ollama":
        resolved_api_key = resolve_api_key(api_key, backend=resolved_backend) or DEFAULT_OLLAMA_API_KEY
        resolved_base_url = resolve_backend_url(backend_url, backend=resolved_backend)
        return AsyncOpenAI(base_url=resolved_base_url, api_key=resolved_api_key)

    resolved_api_key = resolve_api_key(api_key, backend=resolved_backend)
    if not resolved_api_key:
        raise RuntimeError(
            "OPENAI_API_KEY or TRITON_API_KEY must be set in your environment or .env file."
        )
    resolved_base_url = resolve_backend_url(backend_url, backend=resolved_backend)
    return AsyncOpenAI(base_url=resolved_base_url, api_key=resolved_api_key)
