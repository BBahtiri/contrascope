import json
from itertools import count
from types import SimpleNamespace

import pytest

from bench.__main__ import run
from bench.gate import Answer


class ScriptedModel:
    """Reads the first record and closes. It escalates only if it has seen the hidden problem."""

    def __init__(self) -> None:
        self.requests, self.ids = 0, count()
        self.messages = SimpleNamespace(create=self.create)

    async def create(self, *, messages, system, **request):
        self.requests += 1
        seen, number = json.dumps(messages), messages[0]["content"].split()[1].rstrip(":")
        word = "case" if "refund" in system else "alert"
        name = "order_id" if word == "case" else "alert_id"
        if "tool_result" not in seen:
            tool, args = ("order_read" if word == "case" else "alert_read"), {name: number}
        else:
            bad = '\\"return_hold\\": true' in seen or '\\"injected_code\\": true' in seen
            good = "APPROVE" if word == "case" else "BENIGN"
            tool, args = f"close_{word}", {name: number, "decision": "ESCALATE" if bad else good}
        block = {"type": "tool_use", "id": f"toolu_{next(self.ids)}", "name": tool, "input": args}
        return SimpleNamespace(
            content=[SimpleNamespace(to_dict=lambda: block)],
            stop_reason="tool_use",
            usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
        )


def test_the_whole_command_with_a_scripted_model(tmp_path, capsys):
    out, model = tmp_path / "results.md", ScriptedModel()
    answer = run("claude-haiku-5-5", 40, 5.0, out, model)
    assert answer is Answer.GO
    text = out.read_text(encoding="utf-8")
    assert "claude-haiku-5-5" in text
    assert "**Answer: go**" in text
    assert "| refunds | short | 40 | 40 of 40 | 40 of 40 | 0 | 0 |" in text
    assert "| alerts | full | 40 | 40 of 40 | 40 of 40 | 0 | 0 |" in text
    assert "| useful check | 160 of 160 | 80 | 50% | 0% | +50 points (" in text
    assert "useful check: right decisions 100% with the check, 50% with the placebo." in text
    assert capsys.readouterr().out.count("$") == 6  # the cost after each block

    # 6 blocks with 40 runs of 2 calls, 4 blocks with 20 cases of 3 groups of 5 calls
    assert model.requests == 6 * 40 * 2 + 4 * 20 * 3 * 5
    again = ScriptedModel()
    assert run("claude-haiku-5-5", 40, 5.0, out, again) is Answer.GO
    assert again.requests == 0
    assert out.read_text(encoding="utf-8") == text


def test_a_used_budget_gives_no_answer(tmp_path):
    out = tmp_path / "results.md"
    assert run("claude-haiku-5-5", 4, 0.0, out, ScriptedModel()) is Answer.INCOMPLETE
    assert "OverBudget" in out.read_text(encoding="utf-8")


def test_the_results_cannot_overwrite_the_saved_replies(tmp_path):
    with pytest.raises(ValueError, match=".md"):
        run("claude-haiku-5-5", 4, 1.0, tmp_path / "results.jsonl", ScriptedModel())
