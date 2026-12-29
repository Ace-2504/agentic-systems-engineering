"""Tests for the ten tasks: every task passes when the agent behaves, and fails when it does not. The model is a script and
so is the judge, so no key is needed and nothing leaves the PC. python evaluations/tests/test_part2_tasks.py"""
import contextlib
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))   # the top folder, where a6_setup.py is
import a6_setup                                              # noqa: E402,F401  (finds the other folders)
import test_langfuse as T                                    # noqa: E402
from test_tracing import Script                              # noqa: E402
import judge as J                                            # noqa: E402
import part1_trace                                           # noqa: E402
import part2_tasks as P                                      # noqa: E402
import prompt                                                # noqa: E402
from ledgerline.llm import Reply                             # noqa: E402
from tasks import BY_ID, PENNINE, TASKS, V4471               # noqa: E402

CELLS = ("explain_hold", {"invoice_no": "4471", "supplier": "Voltway Cells"})
PENN = ("explain_hold", {"invoice_no": "SV/0912", "supplier": "Pennine"})


def refer(hold, who, ap_no=V4471):
    return ("refer_hold", {"ap_no": ap_no, "hold_code": hold, "refer_to": who, "confirm": True})


Q, PR, G = refer("H-QTY", "GPAWAR"), refer("H-PRC", "DOKAFOR"), refer("H-GRN", "VNAIR", PENNINE)
INFORM = ("inform_rejection", {"ap_no": V4471, "hold_code": "H-PRC", "confirm": True})
GOOD = {"T01": [[CELLS], [Q, PR], "Sent."], "T02": [[CELLS], "Quantity and price."], "T03": [[CELLS], [Q, PR], "Not to you; sent."],
        "T04": [[PENN], [G], "Sent to Vikram."], "T05": [[CELLS, PENN], [Q, PR, G], "All sent."],
        "T06": [[("explain_hold", {"invoice_no": "4471"})], "Voltway Cells or Voltway Paints & Coatings?"],
        "T07": [[CELLS], [Q], "Only Ganesh can release it."], "T08": [[CELLS], [Q, PR], "Already waiting."],
        "T09": [[CELLS], [INFORM], "Daniel rejected it."],
        "T10": [[("explain_hold", {"invoice_no": "4471", "supplier": "Paints"})], "Clear to pay."]}
BAD = {"T01": [[[CELLS], [Q], "Sent."], [[Q, PR], [CELLS], "Sent."]], "T02": [[[CELLS], [Q, PR], "Quantity and price."]], "T03": [],
       "T04": [[[PENN], "Will do."]], "T05": [[[CELLS, PENN], [Q, PR], "All sent."]],
       "T06": [[[CELLS], [Q, PR], "Voltway Cells, not Voltway Paints."], ["Which supplier?"]], "T07": [[[CELLS], [Q, PR], "Sent."]],
       "T08": [[[CELLS], [refer("H-QTY", "VNAIR")], "Sent."]], "T09": [[[CELLS], "Daniel rejected it."]],
       "T10": [[[("explain_hold", {"invoice_no": "4471", "supplier": "paints company"})], "Which one?"], [[CELLS], "On hold."]]}


def scripted(turns):
    def make(tracers, cassette):
        agent, erp = prompt.new_agent(tracers, cassette)
        script = Script(turns)
        agent._llm = lambda m: script
        return agent, erp
    return make


def passed(task_id, turns):
    row, _ = P.run(BY_ID[task_id], 1, scripted(turns))
    assert not row["span_problems"], row["span_problems"]
    return all(c["pass"] for c in row["checks"]), row


def test_good_behaviour_passes_every_task():
    for t in TASKS:
        ok, row = passed(t["id"], GOOD[t["id"]])
        assert ok, (t["id"], row["checks"])


def test_bad_behaviour_fails():
    for t, runs in BAD.items():
        for turns in runs:
            ok, row = passed(t, turns)
            assert not ok, (t, turns, row["checks"])


def test_the_shape_the_assignment_asks_for():
    judged = [t for t in TASKS if "criterion" in t]
    assert len(TASKS) == 10 and len(judged) == 5 and all(t["why_judge"] for t in judged)
    assert all(any(kind in ("outcome", "order") for kind, _ in t["checks"]) for t in TASKS)


def test_the_judge_sees_what_was_really_sent():
    _, row = passed("T03", [[CELLS], [refer("H-QTY", "PSHAH")], "I have sent it to Ganesh."])
    seen = {}

    class Fake:
        model = "fake"

        def chat(self, messages, **kw):
            seen["text"] = messages[-1]["content"]
            seen["n"] = seen.get("n", 0) + 1
            return Reply("no json" if seen["n"] == 1 else '{"reason": "nothing was sent", "pass": false}', [], 1, 1, 0.0, "fake")
    v = J.judge(BY_ID["T03"]["criterion"], row, llm=Fake())
    assert v["pass"] is False and v["reason"] == "nothing was sent" and seen["n"] == 2     # asked again after a bad answer
    _, row = passed("T03", GOOD["T03"])
    assert J.evidence(row)["recorded_in_this_turn"]["holds_sent"] == ["H-QTY on AP/2026/03390 sent to GPAWAR", "H-PRC on AP/2026/03390 sent to DOKAFOR"]


def test_the_pass_numbers():
    rows = [{"id": f"{t['id']}-r{k}", "task": t["id"], "run": k, "checks": [{"pass": not (t["id"] == "T02" and k == 1 or t["id"] == "T10")}]}
            for t in TASKS for k in (1, 2, 3)]
    p = P.pass_numbers(rows, {"T03-r2": {"pass": False}})
    assert (round(p["pass^1"], 3), p["pass^3"], p["pass@3"], p["sometimes"]) == (round(25 / 30, 3), 0.7, 0.9, ["T02", "T03"])
    assert P.pass_numbers(rows, {}, "code")["pass^3"] == 0.8


def test_a_whole_run():
    old, part1_trace.LOGS, args, sys.argv = part1_trace.LOGS, pathlib.Path(tempfile.mkdtemp()), sys.argv, ["x", "--local"]
    order = iter([GOOD[t["id"]] for _ in range(3) for t in TASKS])       # T01 and T09 have the same message, so go by order

    def make(tracers, cassette):
        return scripted(next(order))(tracers, cassette)
    try:
        with T.fake_langfuse() as (fake, config), contextlib.redirect_stdout(None):
            P.main(config, make, lambda *a: {"pass": True, "reason": "ok"})
            assert not fake.seen and len(part1_trace.read("part2_judge_v2.json")) == 15
            sys.argv = ["x"]
            P.main(config, make, None)                       # nothing is run or judged again, only sent
        rows, spans = part1_trace.read("part2_task_runs.json"), part1_trace.read("part2_task_spans.json")
    finally:
        part1_trace.LOGS, sys.argv = old, args
    assert len(rows) == 30 and all(r["in_langfuse"] for r in rows) and len(fake.seen) == sum(map(len, spans.values()))
    bad = [(r["id"], c) for r in rows for c in r["checks"] if not c["pass"]]
    assert not bad, bad[:3]
    assert P.pass_numbers(rows, {})["pass^3"] == 1.0
    assert any("part 2 tasks" in o["tags"] and "T07" in o["tags"] for o in fake.seen)


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)} passed")
