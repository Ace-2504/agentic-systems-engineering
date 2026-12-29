"""Tests for the tracing, with the model replaced by a script, so they need no key: cases the six live jobs do not
reach. python observability/tests/test_tracing.py"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))   # the top folder, where a6_setup.py is

import a6_setup                                              # noqa: E402
from ledgerline.llm import Reply, ToolCall                   # noqa: E402
from otel_tracer import OtelTracer                           # noqa: E402
from spans import check, in_order                            # noqa: E402
from traced_agent import new_traced_agent                    # noqa: E402
from tracer import HandTracer                                # noqa: E402

INV = "AP/2026/03390"
LOOK = ("explain_hold", {"invoice_no": "4471", "supplier": "Voltway Cells"})
SEND = [("refer_hold", {"ap_no": INV, "hold_code": "H-QTY", "refer_to": "GPAWAR", "confirm": True}),
        ("refer_hold", {"ap_no": INV, "hold_code": "H-PRC", "refer_to": "DOKAFOR", "confirm": True})]


class Script:
    """Plays a fixed list: tool calls, a reply in words, or an error to raise."""
    def __init__(self, turns):
        self.turns = list(turns)

    def chat(self, messages, tools=None, **kw):
        t = self.turns.pop(0)
        if isinstance(t, Exception):
            raise t
        if isinstance(t, str):
            return Reply(t, [], 100, 10, 0.0, "script")
        return Reply("", [ToolCall(f"c{i}", n, a) for i, (n, a) in enumerate(t)], 100, 10, 0.0, "script")


def agent_with(*turns):
    hand, otel = HandTracer(), OtelTracer()
    agent, erp = new_traced_agent([hand, otel])
    script = Script(turns)
    agent._llm = lambda m: script
    return agent, erp, hand, otel


def last_trace(hand, otel):
    """The spans of the last message only."""
    h = [s for s in hand.spans if s["trace_id"] == hand.spans[-1]["trace_id"]]
    return h, [s for s in otel.spans if s["context"]["trace_id"] == otel.spans[-1]["context"]["trace_id"]]


def test_a_full_job_is_complete_in_both_tracers():
    agent, _, hand, otel = agent_with([LOOK], SEND, "Both sent.")
    turn = agent.respond("Clear it")
    assert len(hand.spans) == 7 and check(hand.spans, otel.spans, turn) == []


def test_each_message_is_its_own_trace():
    agent, _, hand, _ = agent_with("Hello.", "Hello again.")
    agent.respond("Hi"), agent.respond("Hi")
    assert len({s["trace_id"] for s in hand.spans}) == 2


def test_a_tool_the_harness_runs_itself_has_a_span():
    agent, _, hand, otel = agent_with([LOOK], SEND, "Both sent.")
    agent.respond("Clear it")
    turn = agent.respond("Any news on 4471?")                # still waiting: the harness answers without the model
    h, o = last_trace(hand, otel)
    assert [s["kind"] for s in in_order(h)] == ["turn", "tool"] and turn["model_calls"] == 0
    assert in_order(h)[1]["facts"]["a6.called_by"] == "harness" and check(h, o, turn) == []


def test_a_call_the_harness_blocks_is_marked():
    agent, _, hand, otel = agent_with([LOOK], [LOOK], [LOOK], "Done.")
    turn = agent.respond("Clear it")                         # the same call a third time: the loop guard refuses it
    tools = [s["facts"] for s in in_order(hand.spans) if s["kind"] == "tool"]
    assert [t.get("a6.blocked") for t in tools] == [None, None, "loop guard"] and check(hand.spans, otel.spans, turn) == []


def test_spans_end_when_the_model_call_fails():
    agent, _, hand, otel = agent_with(RuntimeError("broken"))
    try:
        agent.respond("Clear it")
        raise AssertionError("the error was hidden")
    except RuntimeError:
        pass
    assert [s["kind"] for s in hand.spans] == ["model", "turn"] and all(s["end"] and s["status"] == "error" for s in hand.spans)
    assert [s["status"]["status_code"] for s in otel.spans] == ["ERROR", "ERROR"]


def test_waiting_for_a_busy_model_is_recorded_apart():
    import a5_setup
    real, a5_setup.KEYS = a5_setup.chat.__defaults__, []
    a5_setup.chat.__defaults__ = ((0.2, 0.2),)                # A5's own retry, with short pauses
    try:
        agent, _, hand, otel = agent_with(RuntimeError("429 busy"), "Done.")
        turn = agent.respond("Hi")
    finally:
        a5_setup.chat.__defaults__ = real
    model = hand.spans[0]
    assert model["facts"]["waited_seconds"] == 0.2 and model["end"] - model["start"] >= 0.2
    assert check(hand.spans, otel.spans, turn) == []


def test_the_check_notices_damage():
    agent, _, hand, otel = agent_with([LOOK], "Done.")
    turn = agent.respond("Clear it")
    for damage in (lambda s: s[0]["facts"].update(tokens_in=1), lambda s: s[0]["facts"].pop("output"),
                   lambda s: s[1].update(parent_id=None), lambda s: s[1].update(end=0), lambda s: s.pop(1)):
        broken = json.loads(json.dumps(hand.spans))
        damage(broken)
        assert check(broken, otel.spans, turn)


def test_a5_is_left_alone():
    before = {p for p in a6_setup.A5.iterdir()}
    agent, *_ = agent_with([LOOK], SEND, "Both sent.")
    agent.respond("Clear it")
    assert {p for p in a6_setup.A5.iterdir()} == before


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)} passed")
