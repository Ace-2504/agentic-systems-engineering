"""The gate (A6, Part 4): the five most important tasks, twice each, live, with code checks only.

    python gate/test_gate.py                  # the current prompt
    python gate/test_gate.py --prompt guess   # the bad change: guess the supplier instead of asking

It ends with exit code 0 when every run passes, and 1 when any run fails or cannot be run. A code other than 0 is what
stops a change on GitHub (.github/workflows/eval-gate.yml). The checks are plain asserts on what Ledgerline holds after
the run, the tool calls, and (T06) two names in the reply. No judge. The output is also saved in
logs/gate_<prompt>.txt. The tasks and checks are Part 2's (tasks.py).
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))   # the top folder, where a6_setup.py is
import a6_setup                                                   # noqa: F401  (finds the A5 code)
import part1_trace                                                # noqa: F401  (importing it makes every model call live)
from part2_tasks import TEMPERATURE, run
from prompt import PROMPTS, new_agent
from tasks import BY_ID
from traced_agent import prompt_version

GATE = ["T01", "T04", "T06", "T08", "T09"]
RUNS = 2
# Not in the gate: T02, T07 and T10 fail on the current prompt, so they would block every change (GATE.md).


def one_run(task: dict, k: int, prompt: str, make_agent=new_agent):
    row, _spans = run(task, k, lambda tracers, cassette: make_agent(tracers, "a6_gate", prompt))
    bad = [f"{c['kind']}: {c['why']}" for c in row["checks"] if not c["pass"]]
    assert not bad, "; ".join(bad)


def gate(prompt: str, make_agent=new_agent, log=None) -> bool:
    lines = []

    def say(text):
        print(text, flush=True)
        lines.append(text)
        if log:
            log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    say(f"GATE  prompt {prompt_version(prompt, PROMPTS[prompt])} · {len(GATE)} tasks x {RUNS} runs · temperature {TEMPERATURE} · live\n")
    t0, failed = time.time(), []
    for task_id in GATE:
        for k in range(1, RUNS + 1):
            label = f"{task_id} run {k}  {BY_ID[task_id]['title']}"
            try:
                one_run(BY_ID[task_id], k, prompt, make_agent)
                say(f"pass  {label}")
            except Exception as e:                                # an assert that failed, or a run that broke: neither may go through
                failed.append(label)
                say(f"FAIL  {label}\n      {'' if isinstance(e, AssertionError) else 'could not run: '}{e}")
    total = len(GATE) * RUNS
    say(f"\n{'BLOCKED' if failed else 'PASS'}: {total - len(failed)} of {total} runs passed, in {time.time() - t0:.0f} s\nexit code {1 if failed else 0}")
    return not failed


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", default="full+cutoff", choices=list(PROMPTS))
    name = ap.parse_args().prompt
    sys.exit(0 if gate(name, log=part1_trace.log_file(f"gate_{name}.txt")) else 1)
