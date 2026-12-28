"""The Claude API as an agent's model call, with a budget. Every reply is kept in a file."""

import hashlib
import json
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from contrascope.model import Complete
from contrascope.transcript import Message

PRICES = {"claude-opus-5-6": (4.00, 20.00), "claude-haiku-5-5": (0.10, 0.50)}
"""US dollars for a million input and output tokens, December 2026."""


class OverBudget(Exception):
    pass


class Stopped(Exception):
    """The model did not finish its reply: it refused or ran out of tokens."""


class Claude:
    """The n-th identical request takes the n-th saved reply, so a new start repeats nothing."""

    def __init__(self, model: str, max_usd: float, saved: Path, client: Any = None) -> None:
        if model not in PRICES:
            raise ValueError(f"no price is known for {model}, only for {', '.join(PRICES)}")
        self.model, self.max_usd, self.usd = model, max_usd, 0.0
        self._saved = saved
        self._replies: dict[str, deque[dict[str, Any]]] = defaultdict(deque)
        if saved.exists():
            self._load(saved.read_bytes())
        if client is None:
            from anthropic import AsyncAnthropic

            client = AsyncAnthropic(max_retries=5)
        self._client = client

    def _load(self, content: bytes) -> None:
        whole = content.rfind(b"\n") + 1
        for number, text in enumerate(content[:whole].splitlines(), 1):
            try:
                line = json.loads(text)
                self.usd += line["usd"]
                self._replies[line["key"]].append(line)
            except (ValueError, KeyError, TypeError) as error:
                raise ValueError(f"{self._saved}, line {number}: not a saved reply") from error
        if whole < len(content):  # the program was stopped while it saved the last reply
            with self._saved.open("r+b") as file:
                file.truncate(whole)

    def bind(self, system: str, tools: list[dict[str, Any]]) -> Complete:
        async def complete(messages: list[Message]) -> Message:
            text = json.dumps([self.model, system, tools, messages], sort_keys=True)
            key = hashlib.sha256(text.encode()).hexdigest()
            if self._replies[key]:
                line = self._replies[key].popleft()
            else:
                line = {"key": key, **await self._ask(system, tools, messages)}
                self._save(line)
            if line["stop_reason"] not in ("end_turn", "tool_use"):
                raise Stopped(line["stop_reason"])
            return {"role": "assistant", "content": line["reply"]}

        return complete

    async def _ask(
        self, system: str, tools: list[dict[str, Any]], messages: list[Message]
    ) -> dict[str, Any]:
        if self.usd >= self.max_usd:
            raise OverBudget(f"${self.usd:.2f} of ${self.max_usd:.2f} are used")
        # No fallback model: another model's answer would spoil the comparison.
        reply = await self._client.messages.create(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=messages,
            tools=tools,
            output_config={"effort": "medium"},
        )
        paid_in, paid_out = PRICES[self.model]
        usd = (reply.usage.input_tokens * paid_in + reply.usage.output_tokens * paid_out) / 1e6
        self.usd += usd
        return {
            "usd": usd,
            "system": system,
            "messages": messages,
            "reply": [block.to_dict() for block in reply.content],
            "stop_reason": reply.stop_reason,
        }

    def _save(self, line: dict[str, Any]) -> None:
        self._saved.parent.mkdir(parents=True, exist_ok=True)
        with self._saved.open("a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")
