from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class AsyncOpenAI:
    base_url: str | None = None
    api_key: str | None = None

    def __getattr__(self, name: str) -> Any:
        raise AttributeError(name)
