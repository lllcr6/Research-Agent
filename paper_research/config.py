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


def load_client(backend: str | None = None) -> AsyncOpenAI:
    load_dotenv()
    resolved_backend = resolve_model_backend(backend)
    if resolved_backend == "ollama":
        api_key = _first_env("OLLAMA_API_KEY", "OPENAI_API_KEY", "TRITON_API_KEY") or DEFAULT_OLLAMA_API_KEY
        base_url = _first_env("OLLAMA_BASE_URL", "OPENAI_BASE_URL", "TRITON_BASE_URL") or DEFAULT_OLLAMA_BASE_URL
        return AsyncOpenAI(base_url=base_url, api_key=api_key)

    api_key = _first_env("OPENAI_API_KEY", "TRITON_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY or TRITON_API_KEY must be set in your environment or .env file."
        )
    base_url = _first_env("OPENAI_BASE_URL", "TRITON_BASE_URL") or DEFAULT_BASE_URL
    return AsyncOpenAI(base_url=base_url, api_key=api_key)
