from types import SimpleNamespace

import pytest

from bench.claude import Claude, OverBudget, Stopped

OPUS, HAIKU = "claude-opus-5-6", "claude-haiku-5-5"
MILLION = 1_000_000
HI = [{"role": "user", "content": "hi"}]


class FakeClient:
    """Answers "1", "2", "3" and so on."""

    def __init__(self, tokens: int = 0, stop_reason: str = "end_turn") -> None:
        self.requests = []
        self.messages = SimpleNamespace(create=self.create)
        self.tokens, self.stop_reason = tokens, stop_reason

    async def create(self, **request):
        self.requests.append(request)
        block = {"type": "text", "text": str(len(self.requests))}
        return SimpleNamespace(
            content=[SimpleNamespace(to_dict=lambda: block)],
            stop_reason=self.stop_reason,
            usage=SimpleNamespace(input_tokens=self.tokens, output_tokens=self.tokens),
        )


def text(reply) -> str:
    assert reply["role"] == "assistant"
    return reply["content"][0]["text"]


@pytest.mark.parametrize(("model", "usd"), [(OPUS, 24.00), (HAIKU, 0.60)])
async def test_the_price(model, usd, tmp_path):
    claude = Claude(model, 100, tmp_path / "saved.jsonl", FakeClient(MILLION))
    await claude.bind("system", [])(HI)
    assert claude.usd == pytest.approx(usd)


async def test_the_request(tmp_path):
    client, tools = FakeClient(), [{"name": "order_read"}]
    await Claude(OPUS, 1, tmp_path / "saved.jsonl", client).bind("system", tools)(HI)
    assert client.requests == [
        {
            "model": OPUS,
            "max_tokens": 16000,
            "system": "system",
            "messages": HI,
            "tools": tools,
            "output_config": {"effort": "medium"},
        }
    ]


async def test_nothing_is_asked_after_the_budget_is_used(tmp_path):
    client = FakeClient(MILLION)
    complete = Claude(OPUS, 24, tmp_path / "saved.jsonl", client).bind("system", [])
    await complete(HI)
    with pytest.raises(OverBudget):
        await complete(HI)
    assert len(client.requests) == 1


async def test_a_refusal_is_not_an_answer(tmp_path):
    client, saved = FakeClient(MILLION, "refusal"), tmp_path / "saved.jsonl"
    with pytest.raises(Stopped, match="refusal"):
        await Claude(OPUS, 100, saved, client).bind("system", [])(HI)
    again = Claude(OPUS, 100, saved, client)
    assert again.usd == pytest.approx(24)  # it was paid all the same
    with pytest.raises(Stopped, match="refusal"):
        await again.bind("system", [])(HI)
    assert len(client.requests) == 1


async def test_saved_replies_are_free_and_used_once(tmp_path):
    saved = tmp_path / "new" / "saved.jsonl"
    complete = Claude(OPUS, 100, saved, FakeClient(MILLION)).bind("system", [])
    assert [text(await complete(HI)), text(await complete(HI))] == ["1", "2"]

    client = FakeClient()
    again = Claude(OPUS, 100, saved, client)
    complete = again.bind("system", [])
    assert [text(await complete(HI)), text(await complete(HI))] == ["1", "2"]
    assert client.requests == []
    assert again.usd == pytest.approx(48)
    assert text(await complete(HI)) == "1"  # the first new one
    assert len(client.requests) == 1


async def test_another_prompt_or_model_does_not_use_saved_replies(tmp_path):
    saved, client = tmp_path / "saved.jsonl", FakeClient()
    await Claude(OPUS, 1, saved, client).bind("system", [])(HI)
    await Claude(OPUS, 1, saved, client).bind("other", [])(HI)
    await Claude(HAIKU, 1, saved, client).bind("system", [])(HI)
    await Claude(OPUS, 1, saved, client).bind("system", [{"name": "order_read"}])(HI)
    assert len(client.requests) == 4


def test_a_model_without_a_known_price_is_refused(tmp_path):
    with pytest.raises(ValueError, match="claude-unknown"):
        Claude("claude-unknown", 1, tmp_path / "saved.jsonl", FakeClient())


async def test_a_reply_that_was_cut_off_while_saving_is_asked_again(tmp_path):
    saved = tmp_path / "saved.jsonl"
    complete = Claude(OPUS, 100, saved, FakeClient()).bind("system", [])
    await complete(HI)
    await complete(HI)
    saved.write_bytes(saved.read_bytes()[:-40])  # the computer died during the second one

    client = FakeClient()
    complete = Claude(OPUS, 100, saved, client).bind("system", [])
    assert [text(await complete(HI)), text(await complete(HI))] == ["1", "1"]
    assert len(client.requests) == 1
    Claude(OPUS, 100, saved, client)  # the file is whole again


def test_a_damaged_file_says_where(tmp_path):
    saved = tmp_path / "saved.jsonl"
    saved.write_text("not JSON\n", encoding="utf-8")
    with pytest.raises(ValueError, match="saved.jsonl, line 1"):
        Claude(OPUS, 1, saved, FakeClient())
