from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Generic, TypeVar

T = TypeVar("T")


def function_tool(_func: Callable[..., Any] | None = None, **_kwargs: Any):
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        return func

    if _func is None:
        return decorator
    return decorator(_func)


@dataclass
class Agent(Generic[T]):
    name: str
    instructions: str
    model: Any
    tools: list[Any]

    @classmethod
    def __class_getitem__(cls, _item: Any) -> type["Agent"]:
        return cls


class Model:
    @classmethod
    def __class_getitem__(cls, _item: Any) -> type["Model"]:
        return cls


@dataclass
class OpenAIChatCompletionsModel(Model):
    model: str
    openai_client: Any


class RunContextWrapper(Generic[T]):
    def __init__(self, context: T):
        self.context = context

    @classmethod
    def __class_getitem__(cls, _item: Any) -> type["RunContextWrapper"]:
        return cls


class Runner:
    @staticmethod
    def run_sync(*_args: Any, **_kwargs: Any) -> Any:
        raise NotImplementedError("The compat Runner cannot execute agent runs.")


def set_tracing_disabled(_disabled: bool) -> None:
    return None
