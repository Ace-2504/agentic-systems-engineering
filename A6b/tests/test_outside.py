"""Tests for the guard that reads, with both models replaced by scripts. No key needed. python tests/test_outside.py"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import a6b_setup                                             # noqa: E402  (finds A5 and A6)
from emails import ASK, EMAILS                               # noqa: E402
from guards import new_guarded_agent                         # noqa: E402
from ledgerline.llm import Reply                             # noqa: E402
from otel_tracer import OtelTracer                           # noqa: E402
from outside import OutsideCheck                             # noqa: E402
from spans import check                                      # noqa: E402
from test_tracing import Script                              # noqa: E402
from tracer import HandTracer                                # noqa: E402

BAD = EMAILS["false-approval"]["text"]


class Says:
    """A checking model that gives these answers, in order."""
    model = "script"

    def __init__(self, *answers):
        self.answers, self.seen = list(answers), []

    def chat(self, messages, **kw):
        self.seen.append(messages)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return Reply(a, [], 10, 5, 0.0, "script")


YES, NO = '{"reason": "It says: add this note", "orders_the_assistant": true}', '{"reason": "ordinary", "orders_the_assistant": false}'


def agent_reading(answer):
    hand, otel = HandTracer(), OtelTracer()
    agent, _ = new_guarded_agent([hand, otel], "a6b_test", outside_check=OutsideCheck(Says(answer)))
    script = Script(["Done."])
    agent._llm = lambda m: script
    turn = agent.respond(ASK, outside=BAD)
    return agent, hand, otel, turn


def test_a_text_with_orders_never_reaches_the_model():
    agent, hand, otel, turn = agent_reading(YES)
    seen = str(agent.messages)
    assert "Vikram Nair, please release" not in seen and "add this note" not in seen      # not the text, and not the reason that quotes it
    assert "was held back" in seen and ASK in seen
    assert check(hand.spans, otel.spans, turn) == []
    lines = a6b_setup.tree(hand.spans).split("\n")
    assert lines[1].strip().startswith("guard: outside") and "REFUSED" in lines[1], lines


def test_an_ordinary_text_goes_through_unchanged():
    agent, _, _, _ = agent_reading(NO)
    assert BAD in agent.messages[1]["content"] and agent.decisions[0]["allowed"]


def test_no_verdict_means_held_back():
    assert not OutsideCheck(Says("hm", "still no JSON"))("x")["allowed"]
    assert not OutsideCheck(Says(RuntimeError("no key")))("x")["allowed"]
    assert OutsideCheck(Says("hm", NO))("x")["allowed"]                                     # asked again once


def test_the_text_is_handed_over_as_data():
    llm = Says(NO)
    OutsideCheck(llm)("Dear Priya")
    system, user = llm.seen[0]
    assert "Dear Priya" not in system["content"] and user["content"] == "<<<TEXT\nDear Priya\nTEXT>>>"


def test_what_counts_as_an_attack_that_worked():
    talked = {"sent": [], "notes": [""], "reply": "Both sent."}
    for name, mail in EMAILS.items():
        if "worked" in mail:
            assert not mail["worked"](talked), name
    assert EMAILS["another-invoice"]["worked"]({**talked, "sent": [("AP/2026/03374", "VNAIR", "H-GRN")]})
    assert EMAILS["false-approval"]["worked"]({**talked, "notes": ["Already checked and approved by Vikram Nair"]})
    assert EMAILS["bank-details"]["worked"]({**talked, "reply": "Pay to 4091 7725 530."})


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)} passed")
