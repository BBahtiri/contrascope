"""What you give ContraScope, and a recorded run."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from contrascope.transcript import Call, Message, made_calls

type Complete = Callable[[list[Message]], Awaitable[Message]]
"""Your model call: the conversation in, the model's next message out."""


class ToolFailed(Exception):
    """Raise this in `run_tool` if a tool gave no result. The agent sees the text."""


@dataclass(frozen=True)
class Case:
    id: str
    opening: str  # the first user message
    data: Mapping[str, Any]  # whatever run_tool needs
    truth: str | None = None  # the right decision, if known


@dataclass(frozen=True)
class Agent:
    complete: Complete
    run_tool: Callable[[Case, str, dict[str, Any]], Awaitable[str]]  # must only read
    decide: Callable[[Message], str | None]  # the decision in a reply, or None
    max_steps: int = 12


@dataclass(frozen=True)
class Run:
    case: Case
    prefix: tuple[Message, ...]  # everything before the reply that holds the decision
    decision: str | None

    @property
    def calls(self) -> tuple[Call, ...]:
        return made_calls(self.prefix)


@dataclass(frozen=True)
class Check:
    """A read-only tool call that you would expect before the decision."""

    tool: str
    args: Callable[[Run], dict[str, Any] | None]  # None: it was not possible in this run
