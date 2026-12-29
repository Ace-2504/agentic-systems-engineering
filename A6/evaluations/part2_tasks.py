"""A6, Part 2, tasks 2 and 3: the ten tasks, three live runs each.

    python evaluations/part2_tasks.py --local     # run what is not run yet, and judge it. Nothing goes to Langfuse
    python evaluations/part2_tasks.py             # the same, and send every run not sent yet to Langfuse, with masking on
    python evaluations/part2_tasks.py --report    # print the results, from the saved runs. It shows the judge's verdicts, so label first

The agent runs at temperature 0.7 here. At its usual 0 it gives the same reply every time, so three runs would only count
one run three times. Results: logs/part2_task_runs.json, logs/part2_task_spans.json, logs/part2_judge_v2.json
(part2_judge_v1.json holds the verdicts before the date question was changed)
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))   # the top folder, where a6_setup.py is
import a6_setup                                                   # noqa: F401  (finds the A5 code)
import part1_trace                                                # importing it makes every model call live
from a5_setup import MODEL
from jobs import snapshot
from judge import judge
from langfuse_sender import Langfuse
from otel_tracer import OtelTracer
from part1_langfuse import trace_of
from part2_read import send
from prompt import new_agent
from spans import check
from tasks import BY_ID, TASKS, criterion, score
from tracer import HandTracer

K, TEMPERATURE = 3, 0.7
VERSION = "v2"                                                    # of the judge's criteria
INFORMED = "SELECT recipient FROM ntf_queue WHERE body LIKE '%was rejected by%' AND recipient NOT LIKE 'priya.%' ORDER BY id"


def run(task: dict, k: int, make_agent=new_agent) -> tuple[dict, list[dict]]:
    hand, otel = HandTracer(), OtelTracer()
    agent, erp = make_agent([hand, otel], cassette=f"a6_part2_tasks_r{k}")
    agent._llm(MODEL).temperature = TEMPERATURE
    task["start"](erp)
    before, told = snapshot(erp), len(erp.q(INFORMED))
    turn = agent.respond(task["text"])
    after = snapshot(erp)
    calls = [c for st in turn["steps"] if st.get("kind") == "model" for c in st["calls"]]
    row = {"id": f"{task['id']}-r{k}", "task": task["id"], "run": k, "text": task["text"], "start": task["start"].__name__,
           "trace_id": trace_of(otel.spans[-1]), "in_langfuse": False, "prompt_version": agent.labels["prompt_version"],
           "calls": [{"name": c["name"], "args": c["args"], "ok": c["ok"], "blocked": c.get("blocked"), "result": c["result"]} for c in calls],
           "sent": [list(r) for r in after["referrals"] if r not in before["referrals"]],
           "released": [list(r) for r in after["released"] if r not in before["released"]],
           "informed": [r["recipient"].split("@")[0] for r in erp.q(INFORMED)[told:]],
           "end": turn["end"], "model_calls": turn["model_calls"], "tokens_in": turn["tokens_in"], "reply": agent.reply,
           "span_problems": check(hand.spans, otel.spans, turn)}
    return {**row, "checks": score(task, row)}, otel.spans


def result(row: dict, verdicts: dict) -> dict:
    """One run's result: passed by code, by the judge (None if the task has no criterion), and by both."""
    code = all(c["pass"] for c in row["checks"])
    v = verdicts.get(row["id"])
    judged = v["pass"] if v else None
    return {"code": code, "judge": judged, "all": code and judged is not False}


def pass_numbers(rows: list[dict], verdicts: dict, which: str = "all") -> dict:
    """pass^1: the share of all runs that passed. pass^3: the share of tasks that passed all three runs. pass@3: at least one."""
    by_task = {t["id"]: [result(r, verdicts)[which] for r in rows if r["task"] == t["id"]] for t in TASKS}
    runs = [x for v in by_task.values() for x in v]
    n = len(by_task)
    return {"by_task": by_task, "pass^1": sum(runs) / len(runs), f"pass^{K}": sum(all(v) for v in by_task.values()) / n,
            f"pass@{K}": sum(any(v) for v in by_task.values()) / n,
            "sometimes": [t for t, v in by_task.items() if any(v) and not all(v)]}


def verdict(row: dict, judge_with=judge, version: str = VERSION) -> dict:
    """The verdict from v1 where the question is the same as in v1, and a new one where it is not."""
    old = (part1_trace.read("part2_judge_v1.json") or {}).get(row["id"])
    asked = criterion(row["task"], version)
    return old if old and asked == criterion(row["task"], "v1") else judge_with(asked, row, version)


def report(rows: list[dict], verdicts: dict) -> str:
    out = [f"{'task':<6}{'run 1  2  3':<14}{'code':<8}{'judge':<8}"]
    for t in TASKS:
        res = [result(r, verdicts) for r in rows if r["task"] == t["id"]]
        marks = "  ".join("P" if x["all"] else "F" for x in res)
        judged = f"{sum(x['judge'] for x in res)}/{len(res)}" if "criterion" in t else "-"
        out.append(f"{t['id']:<6}{'      ' + marks:<14}{str(sum(x['code'] for x in res)) + '/' + str(len(res)):<8}{judged:<8}{t['title']}")
        for r, x in zip([r for r in rows if r["task"] == t["id"]], res):
            if not x["all"]:
                why = [f"{c['kind']}: {c['why']}" for c in r["checks"] if not c["pass"]]
                why += [f"judge: {verdicts[r['id']]['reason']}"] if x["judge"] is False else []
                out += [f"          run {r['run']} {w}" for w in why]
    for which, title in (("code", "code checks only"), ("all", "code and judge")):
        p = pass_numbers(rows, verdicts, which)
        out.append(f"\n{title}: pass^1 {p['pass^1']:.0%} · pass^{K} {p[f'pass^{K}']:.0%} · pass@{K} {p[f'pass@{K}']:.0%}"
                   f" · passes some runs and fails others: {', '.join(p['sometimes']) or 'none'}")
    return "\n".join(out)


def main(config=None, make_agent=new_agent, judge_with=judge) -> int:
    rows, stored = part1_trace.read("part2_task_runs.json") or [], part1_trace.read("part2_task_spans.json")
    verdicts = part1_trace.read(f"part2_judge_{VERSION}.json") or {}
    if "--report" not in sys.argv:
        local = "--local" in sys.argv
        if not local:
            print(f"Connected to Langfuse, project: {Langfuse(config).project()['name']}", flush=True)
        for k in range(1, K + 1):
            for task in TASKS:
                if f"{task['id']}-r{k}" not in stored:
                    row, stored[f"{task['id']}-r{k}"] = run(task, k, make_agent)
                    rows.append(row)
                    part1_trace.write("part2_task_spans.json", stored), part1_trace.write("part2_task_runs.json", rows)
                    print(f"{row['id']} run", flush=True)
        for row in rows:
            if "criterion" in BY_ID[row["task"]] and row["id"] not in verdicts:
                verdicts[row["id"]] = verdict(row, judge_with)
                part1_trace.write(f"part2_judge_{VERSION}.json", verdicts)
                print(f"{row['id']} judged", flush=True)
        for row in [] if local else [r for r in rows if not r["in_langfuse"]]:
            send(row, stored[row["id"]], config, tags=["A6", "part 2 tasks", row["task"], f"run {row['run']}"])
            part1_trace.write("part2_task_runs.json", rows)
            print(f"{row['id']} sent", flush=True)
        print(f"\n{len(rows)} of {K * len(TASKS)} run, {len(verdicts)} judged, {sum(r['in_langfuse'] for r in rows)} in Langfuse.")
    else:
        print(report(rows, verdicts))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
