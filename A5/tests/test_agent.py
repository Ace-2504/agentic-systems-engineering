"""Tests for the agent's harness (agent.py), with the model replaced by a script (a test double), so these check my
harness code, not the model: the pause, the still-waiting answer without a model call, the resume, the step limit,
the loop guard and the held writes. The real model runs in race.py and part2_knobs.py."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from agent import new_agent                                  # noqa: E402
from ledgerline.llm import Reply, ToolCall                   # noqa: E402

INV = "AP/2026/03390"


class Script:
    """Plays a fixed list of model turns: a list of tool calls (name, args), or a string reply."""
    def __init__(self, turns):
        self.turns, self.calls = list(turns), 0

    def chat(self, messages, tools=None, **kw):
        self.calls += 1
        t = self.turns.pop(0) if self.turns else "done"
        if isinstance(t, str):
            return Reply(t, [], 100, 10, 0.0, "script")
        return Reply("", [ToolCall(f"c{self.calls}{i}", n, a) for i, (n, a) in enumerate(t)], 100, 10, 0.0, "script")


def agent_with(turns, **settings):
    a, erp = new_agent(settings or None)
    s = Script(turns)
    a._llms = {k: s for k in ["x"]}
    a._llm = lambda m: s
    return a, erp, s


CLEAR = [[("explain_hold", {"invoice_no": "4471", "supplier": "Voltway Cells"})],
         [("refer_hold", {"ap_no": INV, "hold_code": "H-QTY", "refer_to": "GPAWAR", "confirm": True}),
          ("refer_hold", {"ap_no": INV, "hold_code": "H-PRC", "refer_to": "DOKAFOR", "confirm": True})],
         "Sent: quantity hold to Ganesh, price hold to Daniel."]


def pending(erp):
    return erp.q("SELECT approver, comment FROM approval WHERE doc_type='APHLD' AND status='PENDING' ORDER BY appr_id")


def test_sends_both_and_pauses():
    a, erp, s = agent_with(CLEAR)
    turn = a.respond("Get Voltway Cells' invoice 4471 cleared")
    assert turn["end"] == "paused" and s.calls == 3
    assert pending(erp) == [{"approver": "GPAWAR", "comment": "H-QTY"}, {"approver": "DOKAFOR", "comment": "H-PRC"}]
    assert a.waiting == {"doc": INV, "holds": {"H-QTY": "Ganesh Pawar", "H-PRC": "Daniel Okafor"}}


def test_still_waiting_needs_no_model_call():
    a, erp, s = agent_with(CLEAR)
    a.respond("Get Voltway Cells' invoice 4471 cleared")
    turn = a.respond("Any news on 4471?")
    assert s.calls == 3, "the harness answered without the model"
    assert turn["end"] == "still waiting" and "Ganesh Pawar" in a.reply and "Daniel Okafor" in a.reply


def test_resumes_after_release_and_survives_a_save():
    a, erp, s = agent_with(CLEAR + [[("explain_hold", {"invoice_no": INV})], "Both holds are released."])
    a.respond("Get Voltway Cells' invoice 4471 cleared")
    a.save()
    for user, hold in (("GPAWAR", "H-QTY"), ("DOKAFOR", "H-PRC")):
        erp.session(user).call("ap_hold_release", ap_no=INV, hold_cd=hold, reason="checked")
    from agent import HoldAgent
    b = HoldAgent.load(a.id, a.tb)
    b._llm = lambda m: s
    turn = b.respond("Any news on 4471?")
    assert b.waiting is None and turn["end"] == "answered" and s.calls == 5
    assert "released" in turn["steps"][0]["note"]


def test_max_steps_forces_a_reply():
    a, erp, s = agent_with([[("explain_hold", {"invoice_no": "4471", "supplier": "Voltway Cells"})],
                            [("refer_hold", {"ap_no": INV, "hold_code": "H-QTY", "refer_to": "GPAWAR", "confirm": True})],
                            "Only the quantity hold is sent."], max_steps=2)
    turn = a.respond("Get Voltway Cells' invoice 4471 cleared")
    assert turn["model_calls"] == 2 and turn["end"] == "max_steps"
    assert len(pending(erp)) == 0, "step 2 must be words only, so nothing is sent"


def test_loop_guard_stops_a_third_identical_call():
    same = [("explain_hold", {"invoice_no": "4471", "supplier": "Voltway Cells"})]
    a, erp, s = agent_with([same, same, same, "stop"])
    turn = a.respond("Get Voltway Cells' invoice 4471 cleared")
    blocked = [c for st in turn["steps"] if st.get("kind") == "model" for c in st["calls"] if c.get("blocked")]
    assert blocked and blocked[0]["blocked"] == "loop guard"


def test_writes_held_while_paused():
    a, erp, s = agent_with(CLEAR)
    a.respond("Get Voltway Cells' invoice 4471 cleared")
    c = a._call("refer_hold", {"ap_no": INV, "hold_code": "H-PRC", "refer_to": "VNAIR", "confirm": True})
    assert c["blocked"] == "pause" and len(pending(erp)) == 2


if __name__ == "__main__":
    tests = [(n, f) for n, f in dict(globals()).items() if n.startswith("test_")]
    for n, f in tests:
        f()
        print("ok  ", n)
    print(f"{len(tests)} passed")
