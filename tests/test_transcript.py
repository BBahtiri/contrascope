from helpers import call

from contrascope.transcript import Call, made_calls, with_call

START = [{"role": "user", "content": "hi"}]


def test_an_inserted_call_reads_back():
    longer = with_call(START, Call("returns_read", {"order_id": "a"}, "held"))
    assert made_calls(longer) == (Call("returns_read", {"order_id": "a"}, "held"),)
    assert [m["role"] for m in longer] == ["user", "assistant", "user"]
    assert len(START) == 1  # the original is untouched


def test_two_inserted_calls_have_different_ids():
    first, second = Call("order_read", {}, "1"), Call("notes_read", {}, "2")
    longer = with_call(with_call(START, first), second)
    assert made_calls(longer) == (first, second)
    assert longer[1]["content"][0]["id"] != longer[3]["content"][0]["id"]


def test_a_failed_call_reads_back_as_failed():
    failed = Call("order_read", {}, "timeout", ok=False)
    longer = with_call(START, failed)
    assert longer[-1]["content"][0]["is_error"] is True
    assert made_calls(longer) == (failed,)


def test_result_text_may_come_as_blocks():
    longer = with_call(START, Call("order_read", {}, "held"))
    longer[-1]["content"][0]["content"] = [{"type": "text", "text": "held"}]
    assert made_calls(longer) == (Call("order_read", {}, "held"),)


def test_a_call_without_a_result_is_not_made():
    assert made_calls([*START, call("order_read", order_id="a")]) == ()
