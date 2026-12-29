"""Tests for the 20-message run, with a scripted model and the stand-in Langfuse. No key is needed and nothing leaves the
PC. python evaluations/tests/test_part2_read.py"""
import contextlib
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))   # the top folder, where a6_setup.py is
import a6_setup                                              # noqa: E402,F401  (finds the other folders)
import test_langfuse as T                                    # noqa: E402
from test_tracing import LOOK, SEND, Script                  # noqa: E402
import part1_task3                                           # noqa: E402
import part1_trace                                           # noqa: E402
import part2_read as P                                       # noqa: E402
import prompt                                                # noqa: E402
from inputs import INPUTS                                    # noqa: E402


def scripted(tracers, cassette):
    agent, erp = prompt.new_agent(tracers, cassette)
    script = Script([[LOOK], SEND, "Sent to Ganesh Pawar and Daniel Okafor."])
    agent._llm = lambda m: script
    return agent, erp


def test_the_prompt_is_the_one_tested_in_task_3():
    tested = part1_trace.read("task3_date_test.json")["runs"][0]
    agent, _ = prompt.new_agent([], "x")
    assert agent.labels["prompt_version"] == tested["after"]["prompt"] and agent.messages[0]["content"].endswith(part1_task3.RULE.strip())


def test_twenty_different_messages_none_from_a5():
    from jobs import JOBS
    texts = {i["text"].lower() for i in INPUTS}
    assert len(texts) == 20 == len({i["id"] for i in INPUTS}) and not texts & {j["text"].lower() for j in JOBS}


def test_a_whole_run_and_a_sheet_that_is_never_overwritten():
    folder = pathlib.Path(tempfile.mkdtemp())
    old, part1_trace.LOGS, args, sys.argv = part1_trace.LOGS, folder, sys.argv, ["x"]
    try:
        with T.fake_langfuse() as (fake, config), contextlib.redirect_stdout(None):
            part1_trace.write("task2_readback.json", [{"link": "https://x/project/proj1/traces/1"}])
            sys.argv = ["x", "--local"]
            assert P.main(config, scripted, folder / "sheet.md") == 0 and not fake.seen                # nothing leaves the PC
            sys.argv = ["x"]
            assert P.main(config, scripted, folder / "sheet.md") == 0 and len(fake.seen) == 20 * 7
            (folder / "sheet.md").write_text("my notes")
            assert P.main(config, scripted, folder / "sheet.md") == 0 and len(fake.seen) == 20 * 7     # nothing is run twice
            assert (folder / "sheet.md").read_text() == "my notes"
        rows = part1_trace.read("part2_runs.json")
        text = P.sheet(rows, "https://x/project/proj1")
        mine = part1_trace.read("part2_spans.json")["R01"]
    finally:
        part1_trace.LOGS, sys.argv = old, args
    assert all(len(r["sent"]) == 2 and not r["span_problems"] and not r["released"] for r in rows)
    assert text.count("**Your note:**") == 20 and "H-QTY on AP/2026/03390 to GPAWAR" in text
    assert "Ganesh Pawar" not in json.dumps(fake.seen) and f"/project/proj1/traces/{rows[0]['trace_id']}" in text
    got = {o["id"]: o for o in fake.seen}
    for s in mine:                                           # saved spans arrive with their own ids, parents and labels
        o = got[s["context"]["span_id"][2:]]
        assert o["traceId"] == rows[0]["trace_id"] and (o["parentObservationId"] or "") == (s["parent_id"] or "")[2:]
        assert o["version"] == "full+cutoff-4e5d76" and "R01" in o["tags"]


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)} passed")
