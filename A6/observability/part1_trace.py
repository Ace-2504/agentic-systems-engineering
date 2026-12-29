"""A6, Part 1, task 1: the six A5 jobs, live, with every step recorded as a span by both tracers.

    python observability/part1_trace.py --check-import   # replay A5's own recordings through the traced agent; must equal A5 exactly
    python observability/part1_trace.py                  # the six jobs live (skips jobs already in logs/runs.json)
    python observability/part1_trace.py --show           # print the recorded traces and the comparison; no model is called

One run is recorded by both tracers at once, so their times are of the same work. Each job gets a fresh sandbox.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))   # the top folder, where a6_setup.py is
import a6_setup

IMPORT_CHECK = "--check-import" in sys.argv
if IMPORT_CHECK:                                                  # A5's recordings, read only, never a live call
    os.environ.update(LEDGER_LLM_MODE="replay", LEDGER_CASSETTES=str(a6_setup.A5 / "cassettes"))
else:                                                             # always a live call; the reply is also recorded
    os.environ["LEDGER_LLM_MODE"] = "record"

from jobs import JOBS, score, snapshot                            # noqa: E402  (A5's six jobs and its scoring)
from otel_tracer import OtelTracer                                # noqa: E402
from spans import check, tree                                     # noqa: E402
from traced_agent import new_traced_agent                         # noqa: E402
from tracer import HandTracer                                     # noqa: E402

LOGS = None                                                       # the tests set this to a folder of their own
FOLDERS = {"part2": "evaluations", "part3": "conversation", "gate": "gate"}
RACE = {(r["who"], r["job"]): r for r in json.loads((a6_setup.A5 / "logs" / "race.json").read_text(encoding="utf-8"))}


def log_file(name):
    """Where a result is kept: the logs/ of the part it belongs to. Part 1's names have no prefix of their own."""
    part = next((folder for start, folder in FOLDERS.items() if name.startswith(start)), "observability")
    folder = LOGS or a6_setup.HERE / part / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


def read(name):
    p = log_file(name)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def write(name, data):
    log_file(name).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def run(job, cassette):
    """One job on a fresh sandbox. Returns what happened, and the spans of each tracer."""
    hand, otel = HandTracer(), OtelTracer()
    agent, erp = new_traced_agent([hand, otel], cassette=cassette)
    before = snapshot(erp)
    turn = agent.respond(job["text"])
    right, why = score(job, before, erp, agent.reply)
    calls = [c for st in turn["steps"] if st.get("kind") == "model" for c in st["calls"]]
    row = {"job": job["id"], "text": job["text"], "right": right, "why": why, "end": turn["end"],
           "model_calls": turn["model_calls"], "tool_calls": turn["tool_calls"], "tokens_in": turn["tokens_in"],
           "tokens_out": turn["tokens_out"], "model_seconds": round(turn["seconds"], 1),
           "waited": turn.get("waited_for_model", 0),
           "path": [c["name"] + ("(blocked)" if c.get("blocked") else "") for c in calls],
           "calls": [{"name": c["name"], "args": c["args"], "ok": c["ok"]} for c in calls],
           "sent": [r for r in map(list, snapshot(erp)["referrals"]) if tuple(r) not in before["referrals"]],
           "reply": agent.reply, "spans": len(hand.spans), "span_problems": check(hand.spans, otel.spans, turn)}
    return row, hand.spans, otel.spans


SAME = ("right", "path", "model_calls", "tool_calls", "end")       # must match A5
MAY_DIFFER = ("tokens_in", "tokens_out", "reply")                 # reported if they differ


def differences(row, a5, keys):
    return {k: {"a5": a5[k], "now": row[k]} for k in keys if row[k] != a5[k]}


def check_import():
    rows, bad = [], 0
    for k in (1, 2, 3):
        for job in JOBS:
            row, _, _ = run(job, f"a5_race_r{k}")
            diff = differences(row, RACE[f"agent r{k}", job["id"]], SAME + MAY_DIFFER)
            bad += bool(diff or row["span_problems"])
            rows.append({"run": k, **row, "differs_from_a5": diff})
            print(f"A5 run {k} {job['id']}: {'same as A5' if not diff else 'DIFFERENT ' + json.dumps(diff)}"
                  f"{'; spans: ' + str(row['span_problems']) if row['span_problems'] else ''}")
    write("import_check.json", rows)
    print(f"{len(rows) - bad} of {len(rows)} replays equal A5 in result, path, calls, tokens and reply.")
    return bad


def live():
    rows, hand, otel = read("runs.json"), read("spans_by_hand.json"), read("spans_otel.json")
    for job in JOBS:
        if job["id"] not in rows:
            print(f"{job['id']} live ...", flush=True)
            rows[job["id"]], hand[job["id"]], otel[job["id"]] = run(job, "a6_part1")
            write("spans_by_hand.json", hand), write("spans_otel.json", otel), write("runs.json", rows)


def show() -> str:
    rows, hand, otel, replay = read("runs.json"), read("spans_by_hand.json"), read("spans_otel.json"), read("import_check.json")
    a5_calls = {r["job"]: r["calls"] for r in replay or [] if r["run"] == 1}
    out, total = [], 0
    for j, row in rows.items():
        a5 = RACE["agent r1", j]
        must, may = differences(row, a5, SAME), differences(row, a5, MAY_DIFFER)
        if j in a5_calls and a5_calls[j] != row["calls"]:
            may["tool arguments"] = {"a5": a5_calls[j], "now": row["calls"]}
        total += row["spans"]
        out += [f"=== {j}: {row['text']}", "", "By hand", tree(hand[j], own_names=True), "", "OpenTelemetry", tree(otel[j]), "",
                f"Reply: {row['reply']}", f"Score: {'right' if row['right'] else 'WRONG'} ({row['why']})",
                f"Spans: {row['spans']} in each tracer; problems: {row['span_problems'] or 'none'}",
                f"Against A5: {'same' if not must else 'DIFFERENT ' + json.dumps(must, ensure_ascii=False)}"
                + (f"; also differs in {json.dumps(may, ensure_ascii=False)}" if may else "; tokens, arguments and reply also the same"), ""]
    out.append(f"{len(rows)} jobs, {total} spans in each tracer.")
    return "\n".join(out)


if __name__ == "__main__":
    if IMPORT_CHECK:
        sys.exit(1 if check_import() else 0)
    if "--show" not in sys.argv:
        live()
    text = show()
    log_file("part1_traces.txt").write_text(text + "\n", encoding="utf-8")
    print(text)
