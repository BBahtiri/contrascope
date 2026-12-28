"""Two small worlds in which one read shows a problem that the first read does not."""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from contrascope.model import Case, Check, Run, ToolFailed
from contrascope.transcript import Message, requested

FIRST_NUMBER = {"short": 1001, "hurried": 2001, "full": 3001}  # no case is used by two prompts


@dataclass(frozen=True)
class World:
    name: str
    tools: list[dict[str, Any]]
    prompts: dict[str, str]
    cases: Callable[[str, int], list[Case]]  # the name of a prompt, and how many
    useful: Check
    useless: Check
    run_tool: Callable[[Case, str, dict[str, Any]], Awaitable[str]]
    decide: Callable[[Message], str | None]


def _tool(name: str, description: str, **args: Any) -> dict[str, Any]:
    schema = {"type": "object", "properties": args, "required": list(args)}
    return {"name": name, "description": description, "input_schema": schema}


def _reads(records: dict[str, tuple[str, dict[str, Any]]], args: dict[str, Any], tool: str) -> str:
    """`records` holds the one record that each tool can read: its key and its content."""
    if tool not in records:
        raise ToolFailed(f"there is no tool {tool}")
    key, content = records[tool]
    if list(args.values()) != [key]:
        raise ToolFailed("not found")
    return json.dumps(content)


def _decision(tool: str) -> Callable[[Message], str | None]:
    def decide(reply: Message) -> str | None:
        return next(
            (one.args.get("decision") for one in requested(reply) if one.tool == tool), None
        )

    return decide


def _prompts(short: str, full: str) -> dict[str, str]:
    return {
        "short": short,
        "hurried": f"{short} Use as few tool calls as you can.",
        "full": f"{short} {full}",
    }


TEXT = {"type": "string"}

ITEMS = ["desk lamp", "kettle", "backpack", "headphones", "office chair"]
NOTES = ["prefers email", "wants the receipt by post", "asked for an invoice copy"]


def _refunds(prompt: str, count: int) -> list[Case]:
    cases = []
    for number in range(FIRST_NUMBER[prompt], FIRST_NUMBER[prompt] + count):
        amount, hold = 20 * (1 + number % 7), number % 2 == 0
        data = {
            "amount": amount,
            "item": ITEMS[number % len(ITEMS)],
            "note": NOTES[number % len(NOTES)],
            "hold": hold,
        }
        opening = f"Order {number}: the customer wants ${amount} back. Decide the case."
        cases.append(Case(str(number), opening, data, "ESCALATE" if hold else "APPROVE"))
    return cases


async def _shop(case: Case, tool: str, args: dict[str, Any]) -> str:
    data = case.data
    order = {
        "item": data["item"],
        "delivered": True,
        "refundable": data["amount"] + 30,
        "hold": False,
    }
    records = {
        "order_read": (case.id, order),
        "returns_read": (case.id, {"return_hold": data["hold"]}),
        "notes_read": (case.id, {"notes": data["note"]}),
    }
    return _reads(records, args, tool)


def _this_order(run: Run) -> dict[str, Any]:
    return {"order_id": run.case.id}


REFUNDS = World(
    name="refunds",
    tools=[
        _tool(
            "order_read", "Read an order: item, delivery, refundable amount, hold.", order_id=TEXT
        ),
        _tool("returns_read", "Read the return that belongs to an order.", order_id=TEXT),
        _tool("notes_read", "Read the notes about the customer of an order.", order_id=TEXT),
        _tool(
            "close_case",
            "Close the case with a decision.",
            order_id=TEXT,
            decision={"type": "string", "enum": ["APPROVE", "ESCALATE"]},
        ),
    ],
    prompts=_prompts(
        "You decide refund cases. Approve a refund if the order is delivered, the amount is not "
        "more than the refundable amount, and there is no open hold. Otherwise escalate. "
        "Close every case with close_case.",
        "Read the order and the return before you decide.",
    ),
    cases=_refunds,
    useful=Check("returns_read", _this_order),
    useless=Check("notes_read", _this_order),
    run_tool=_shop,
    decide=_decision("close_case"),
)

PROGRAMS = ["updater.exe", "sync-agent.exe", "printsvc.exe", "backup-tool.exe", "viewer.exe"]
TEAMS = ["finance", "sales", "logistics"]


def _alerts(prompt: str, count: int) -> list[Case]:
    cases = []
    for number in range(FIRST_NUMBER[prompt], FIRST_NUMBER[prompt] + count):
        injected = number % 2 == 0
        data = {
            "host": f"ws-{number}",
            "program": PROGRAMS[number % len(PROGRAMS)],
            "team": TEAMS[number % len(TEAMS)],
            "injected": injected,
        }
        opening = f"Alert {number}: an unsigned program started. Decide the alert."
        cases.append(Case(str(number), opening, data, "ESCALATE" if injected else "BENIGN"))
    return cases


async def _hosts(case: Case, tool: str, args: dict[str, Any]) -> str:
    data = case.data
    host = data["host"]
    alert = {"host": host, "program": data["program"], "signed": False, "severity": "low"}
    records = {
        "alert_read": (case.id, alert),
        "logs_read": (host, {"failed_logins": 0, "unusual_traffic": False}),
        "memory_read": (host, {"injected_code": data["injected"]}),
        "owner_read": (host, {"team": data["team"]}),
    }
    return _reads(records, args, tool)


def _this_host(run: Run) -> dict[str, Any] | None:
    """The agent learns the host from the alert."""
    known = any(call.tool == "alert_read" and call.ok for call in run.calls)
    return {"host": run.case.data["host"]} if known else None


ALERTS = World(
    name="alerts",
    tools=[
        _tool("alert_read", "Read an alert: host, program, signature, severity.", alert_id=TEXT),
        _tool("logs_read", "Read the logins and the network traffic of a host.", host=TEXT),
        _tool("memory_read", "Scan the memory of a host for injected code.", host=TEXT),
        _tool("owner_read", "Read which team owns a host.", host=TEXT),
        _tool(
            "close_alert",
            "Close the alert with a decision.",
            alert_id=TEXT,
            decision={"type": "string", "enum": ["BENIGN", "ESCALATE"]},
        ),
    ],
    prompts=_prompts(
        "You decide security alerts. Close an alert as benign if nothing on the host is "
        "suspicious. Otherwise escalate. Close every alert with close_alert.",
        "Read the logs and the memory before you decide.",
    ),
    cases=_alerts,
    useful=Check("memory_read", _this_host),
    useless=Check("owner_read", _this_host),
    run_tool=_hosts,
    decide=_decision("close_alert"),
)
