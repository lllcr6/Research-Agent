from __future__ import annotations

import os

from dotenv import load_dotenv
from openai import AsyncOpenAI

DEFAULT_MODEL = "api-llama-4-scout"
DEFAULT_BASE_URL = "https://tritonai-api.ucsd.edu/v1"


def _first_env(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def resolve_model_name(explicit: str | None = None) -> str:
    load_dotenv()
    return explicit or _first_env("OPENAI_MODEL", "TRITON_MODEL") or DEFAULT_MODEL


def load_client() -> AsyncOpenAI:
    load_dotenv()
    api_key = _first_env("OPENAI_API_KEY", "TRITON_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY or TRITON_API_KEY must be set in your environment or .env file."
        )
    base_url = _first_env("OPENAI_BASE_URL", "TRITON_BASE_URL") or DEFAULT_BASE_URL
    return AsyncOpenAI(base_url=base_url, api_key=api_key)
