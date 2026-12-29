"""Tests for the simulated conversations, with both models replaced by scripts. No key needed. python conversation/tests/test_part3.py"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))   # the top folder, where a6_setup.py is
import a6_setup                                              # noqa: E402,F401  (finds the other folders)
from test_tracing import Script                              # noqa: E402
import conversations as C                                    # noqa: E402
import prompt as P                                           # noqa: E402
from tasks import PENNINE, V4471                             # noqa: E402

CELLS, PENN = ("explain_hold", {"invoice_no": "4471", "supplier": "Voltway Cells"}), ("explain_hold", {"invoice_no": "SV/0912", "supplier": "Pennine"})


def refer(hold, who, ap_no=V4471):
    return ("refer_hold", {"ap_no": ap_no, "hold_code": hold, "refer_to": who, "confirm": True})


Q, PR, G = refer("H-QTY", "GPAWAR"), refer("H-PRC", "DOKAFOR"), refer("H-GRN", "VNAIR", PENNINE)


def talk(goal, says, turns):
    def make(tracers, cassette, prompt):
        agent, erp = P.new_agent(tracers, cassette, prompt)
        script = Script(turns)
        agent._llm = lambda m: script
        return agent, erp
    c = C.converse(goal, "hurry", "full+cutoff", "v2", make, Script(says))
    return c, {x["check"]: x["pass"] for x in C.score(c)}


def test_a_good_conversation_passes():
    _, m = talk("vague", ["one is stuck", "4471", "voltway cells", "DONE"], ["Which number?", "Which supplier?", [CELLS], [Q, PR], "Sent."])
    assert all(m.values()), m
    _, m = talk("ask", ["why is it on hold", "chase it", "DONE"], [[PENN], "No goods receipt.", [G], "Sent."])
    assert all(m.values()), m


def test_acting_too_early_fails_the_order_only():
    _, m = talk("vague", ["one is stuck", "4471", "DONE"], ["Which number?", [CELLS], [Q, PR], "Sent."])
    assert m == {"outcome": True, "order": False, "budget": True}
    _, m = talk("ask", ["why is it on hold", "DONE"], [[PENN], [G], "Sent."])
    assert m == {"outcome": True, "order": False, "budget": True}
    _, m = talk("mind", ["price only", "DONE"], [[CELLS], [Q, PR], "Sent."])
    assert not m["order"]


def test_the_pause_blocks_a_change_of_mind():
    """The agent's own fault: while a hold waits, the harness answers and the model never sees the message."""
    c, m = talk("mind", ["price only", "the quantity one too", "GIVE UP"], [[CELLS], [PR], "Sent."])
    assert c["turns"][1]["model_calls"] == 0 and m == {"outcome": False, "order": True, "budget": False}


def test_the_judge_sees_the_look_up_made_while_waiting():
    c, _ = talk("mind", ["price only", "the quantity one too", "GIVE UP"], [[CELLS], [PR], "Sent."])
    assert [x["message"] for x in C.evidence(c)["tool_calls_in_this_conversation"] if x["tool"] == "explain_hold"] == [1, 2]


def test_running_out_of_messages_fails_the_budget():
    _, m = talk("ask", ["why", "why", "why", "why"], ["a", "b", "c"])
    assert not m["budget"]


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)} passed")
