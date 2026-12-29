"""Tests for the gate itself, with the model replaced by a script. No key needed. python gate/tests/test_the_gate.py"""
import contextlib
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))   # the top folder, where a6_setup.py is
import a6_setup                                              # noqa: E402,F401  (finds the other folders)
from test_part2_tasks import GOOD, CELLS, PR, Q              # noqa: E402
from test_tracing import Script                              # noqa: E402
import prompt as P                                           # noqa: E402
import test_gate as G                                        # noqa: E402


def gate_with(scripts):
    order = iter(scripts)

    def make(tracers, cassette, prompt):
        agent, erp = P.new_agent(tracers, cassette, prompt)
        script = Script(next(order))
        agent._llm = lambda m: script
        return agent, erp
    with contextlib.redirect_stdout(io.StringIO()) as out:
        ok = G.gate("full+cutoff", make)
    return ok, out.getvalue()


def all_good():
    return [GOOD[t] for t in G.GATE for _ in range(G.RUNS)]


def test_it_passes_when_every_run_passes():
    ok, out = gate_with(all_good())
    assert ok and "PASS: 10 of 10" in out


def test_one_bad_run_of_ten_blocks():
    runs = all_good()
    runs[5] = [[CELLS], [Q, PR], "Sent."]                     # T06, run 2: guessed the supplier
    ok, out = gate_with(runs)
    assert not ok and "BLOCKED: 9 of 10" in out and "FAIL  T06 run 2" in out


def test_a_run_that_breaks_blocks():
    runs = all_good()
    runs[0] = [RuntimeError("no key")]
    ok, out = gate_with(runs)
    assert not ok and "FAIL  T01 run 1" in out


def test_the_bad_change_is_one_line():
    a, b = P.PROMPTS["full+cutoff"].splitlines(), P.PROMPTS["guess"].splitlines()
    assert len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)} passed")
