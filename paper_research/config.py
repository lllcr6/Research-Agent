from __future__ import annotations

import os

from dotenv import load_dotenv
from openai import AsyncOpenAI

DEFAULT_MODEL = "api-llama-4-scout"
DEFAULT_BASE_URL = "https://tritonai-api.ucsd.edu/v1"


def resolve_model_name(explicit: str | None = None) -> str:
    load_dotenv()
    return explicit or os.getenv("TRITON_MODEL", DEFAULT_MODEL)


def load_client() -> AsyncOpenAI:
    load_dotenv()
    api_key = os.environ.get("TRITON_API_KEY")
    if not api_key:
        raise RuntimeError(
            "TRITON_API_KEY is not set. Add it to your environment or .env file."
        )
    base_url = os.environ.get("TRITON_BASE_URL", DEFAULT_BASE_URL)
    return AsyncOpenAI(base_url=base_url, api_key=api_key)
