"""The race (A5, Part 3): the workflow once and the agent three times on the six jobs in jobs.py.

    python race.py               # runs whatever is not in logs/race.json yet, then prints the table
    python race.py --table       # only print the table

Each run gets a fresh sandbox. Agent run k records its model replies in cassettes/a5_race_r<k>.jsonl, so the three
runs are three separate calls to the model (one shared recording would replay run 1 twice), and any run can be
replayed later without a key. Seconds count only the model's answers and the tools, never time spent waiting for the
busy free model, which is recorded separately.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import time

from a5_setup import sandbox                 # noqa: F401  (sets the .env and cassettes paths)
from agent import SETTINGS, new_agent
from jobs import JOBS, score, snapshot
from workflow import Workflow

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "logs" / "race.json"
AGENT_RUNS = 3


def run_workflow(job: dict) -> dict:
    erp, tb = sandbox()
    before = snapshot(erp)
    wf = Workflow()
    t0 = time.perf_counter()
    run = wf.go(wf.start(job["text"]), tb, pathlib.Path(tempfile.mkdtemp()))
    wall = time.perf_counter() - t0 - run.get("waited_for_model", 0)
    right, why = score(job, before, erp, run["reply"])
    model_s = sum((st.get("model") or {}).get("seconds", 0) for st in run["steps"])
    return {"who": "workflow", "job": job["id"], "right": right, "why": why, "model_calls": run["model_calls"],
            "tool_calls": run["tool_calls"], "tokens_in": run["tokens_in"], "tokens_out": run["tokens_out"],
            "seconds": round(wall, 1), "model_seconds": round(model_s, 1), "waited": run.get("waited_for_model", 0),
            "path": [c["name"] for st in run["steps"] for c in st["calls"]], "status": run["status"],
            "reply": run["reply"]}


def run_agent(job: dict, k: int, settings: dict | None = None, cassette: str | None = None) -> dict:
    agent, erp = new_agent(settings, cassette=cassette or f"a5_race_r{k}")
    before = snapshot(erp)
    t0 = time.perf_counter()
    turn = agent.respond(job["text"])
    waited = turn.get("waited_for_model", 0)
    wall = time.perf_counter() - t0 - waited
    right, why = score(job, before, erp, agent.reply)
    calls = [c for st in turn["steps"] if st.get("kind") == "model" for c in st["calls"]]
    return {"who": f"agent r{k}", "job": job["id"], "right": right, "why": why, "model_calls": turn["model_calls"],
            "tool_calls": turn["tool_calls"], "tokens_in": turn["tokens_in"], "tokens_out": turn["tokens_out"],
            "seconds": round(wall, 1), "model_seconds": round(turn["seconds"], 1), "waited": waited,
            "path": [c["name"] + ("(blocked)" if c.get("blocked") else "") for c in calls], "end": turn["end"],
            "max_input": max([st["tokens_in"] for st in turn["steps"] if st.get("kind") == "model"] or [0]),
            "reply": agent.reply, "settings": agent.cfg | {"custom_prompt": None}}


def load() -> list[dict]:
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []


def save(rows):
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")


def table(rows: list[dict]) -> str:
    lines = ["| Job | Who | Right | Model calls | Tool calls | Tokens in+out | Seconds | Path |",
             "|---|---|---|---|---|---|---|---|"]
    for job in JOBS:
        for r in [r for r in rows if r["job"] == job["id"]]:
            lines.append(f"| {job['id']} {job['kind']} | {r['who']} | {'yes' if r['right'] else 'NO: ' + r['why']} | "
                         f"{r['model_calls']} | {r['tool_calls']} | {r['tokens_in']:,}+{r['tokens_out']:,} | "
                         f"{r['seconds']} | {' > '.join(r['path']) or '-'} |")
        ag = [r for r in rows if r["job"] == job["id"] and r["who"].startswith("agent")]
        if len(ag) > 1:
            same = len({tuple(r["path"]) for r in ag}) == 1
            lines.append(f"| {job['id']} | agent, {len(ag)} runs | {sum(r['right'] for r in ag)}/{len(ag)} right | | | | | "
                         f"{'same path every time' if same else 'DIFFERENT paths'} |")
    return "\n".join(lines)


if __name__ == "__main__":
    rows = load()
    if "--table" not in sys.argv:
        done = {(r["who"], r["job"]) for r in rows}
        plan = [("workflow", j, None) for j in JOBS] + [(f"agent r{k}", j, k) for k in range(1, AGENT_RUNS + 1) for j in JOBS]
        for who, job, k in plan:
            if (who, job["id"]) in done:
                continue
            r = run_workflow(job) if k is None else run_agent(job, k)
            rows.append(r)
            save(rows)
            print(f"{who:9} {job['id']}: {'right' if r['right'] else 'WRONG'} ({r['why']}) · model {r['model_calls']} · "
                  f"tools {r['tool_calls']} · {r['seconds']} s · waited {r['waited']} s", flush=True)
    print(table(rows))
