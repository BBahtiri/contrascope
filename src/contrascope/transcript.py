"""The message format of the Claude API. No other module looks inside a message."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

type Message = dict[str, Any]


@dataclass(frozen=True)
class Call:
    """A tool call the agent made, with what it got back."""

    tool: str
    args: dict[str, Any]
    result: str
    ok: bool = True


class Requested(NamedTuple):
    """A tool call in a reply, before the tool has run."""

    id: str
    tool: str
    args: dict[str, Any]


def requested(reply: Message) -> list[Requested]:
    return [
        Requested(block["id"], block["name"], block["input"])
        for block in _blocks(reply)
        if block["type"] == "tool_use"
    ]


def answer(calls: Sequence[tuple[Requested, Call]]) -> Message:
    """The user message that gives the agent the results of the calls in its last reply."""
    results: list[dict[str, Any]] = []
    for wanted, call in calls:
        block = {"type": "tool_result", "tool_use_id": wanted.id, "content": call.result}
        results.append(block if call.ok else {**block, "is_error": True})
    return {"role": "user", "content": results}


def made_calls(messages: Sequence[Message]) -> tuple[Call, ...]:
    """All calls that have a result, in the order of the results."""
    open_calls: dict[str, Requested] = {}
    made: list[Call] = []
    for message in messages:
        open_calls.update({wanted.id: wanted for wanted in requested(message)})
        for block in _blocks(message):
            if block["type"] == "tool_result" and block["tool_use_id"] in open_calls:
                wanted = open_calls.pop(block["tool_use_id"])
                ok = not block.get("is_error", False)
                made.append(Call(wanted.tool, wanted.args, _text(block.get("content", "")), ok))
    return tuple(made)


def with_call(messages: Sequence[Message], call: Call) -> list[Message]:
    """The conversation as if the agent had made this call next."""
    wanted = Requested(f"contrascope_{len(messages)}", call.tool, call.args)
    use = {"type": "tool_use", "id": wanted.id, "name": call.tool, "input": call.args}
    return [*messages, {"role": "assistant", "content": [use]}, answer([(wanted, call)])]


def _blocks(message: Message) -> list[dict[str, Any]]:
    content = message["content"]
    return content if isinstance(content, list) else []


def _text(content: str | list[dict[str, Any]]) -> str:
    if isinstance(content, str):
        return content
    return "".join(block["text"] for block in content if block["type"] == "text")
