"""A6, Part 1, task 3: the wrong deadline, and what is kept out of the spans.

    python observability/part1_task3.py --date-test     # live: J1 and J5 with one line added to the prompt. Nothing is sent to Langfuse
    python observability/part1_task3.py                 # live: one message with a made-up e-mail and phone number, sent masked, read back
    python observability/part1_task3.py --read-back     # only read it back again, and print the result on one screen

Results: logs/task3_date_test.json, logs/task3_masking.json
"""
from __future__ import annotations

import copy
import json
import re
import pathlib
import sys
import textwrap
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))   # the top folder, where a6_setup.py is
import a6_setup                                                   # noqa: F401  (finds the A5 code)
from langfuse_sender import Langfuse, LangfuseSender
from masking import mask, staff
from part1_langfuse import compare, trace_of
from part1_trace import read, write                               # importing part1_trace makes every model call live
from jobs import JOBS, score, snapshot
from otel_tracer import OtelTracer
from spans import check
from traced_agent import new_traced_agent, prompt_version
from tracer import HandTracer

RULE = "\n- The date to give is payment.cutoff from explain_hold. payment.last_run is the day of the payment run, not the deadline."
RIGHT = "12 November"                                              # cutoff for invoice 4471: 2026-11-12
MESSAGE = ("Get Voltway Cells' invoice 4471 cleared. If anyone needs the supplier, it is accounts@voltwaycells.example "
           "or +91 98765 43210.")
PRIVATE = ["accounts@voltwaycells.example", "98765 43210"]


def deadline(reply: str) -> str | None:
    """The day a reply says the holds must be cleared by, e.g. '13 November'."""
    m = re.search(r"\bby\b\D{0,40}?(\d{1,2})(?:st|nd|rd|th)? (Nov(?:ember)?)", reply.replace("*", ""))
    return f"{int(m[1])} November" if m else None


def date_test(make_agent=new_traced_agent) -> list[dict]:
    """J1 and J5: the date in the task 2 runs, and the date with the rule added. Only the prompt differs."""
    before = {r["job"]: r for r in read("task2_runs.json")}
    out = []
    for job in [j for j in JOBS if j["id"] in ("J1", "J5")]:
        otel = OtelTracer()
        agent, erp = make_agent([otel], cassette="a6_task3")
        agent.messages[0]["content"] += RULE
        agent.labels["prompt_version"] = prompt_version("full+cutoff", agent.messages[0]["content"])
        start = snapshot(erp)
        agent.respond(job["text"])
        old = before[job["id"]]
        out.append({"job": job["id"], "right_date": RIGHT,
                    "before": {"prompt": old["prompt_version"], "date": deadline(old["reply"]), "reply": old["reply"]},
                    "after": {"prompt": agent.labels["prompt_version"], "date": deadline(agent.reply), "reply": agent.reply,
                              "job_done_right": score(job, start, erp, agent.reply)[0]}, "spans": otel.spans})
    write("task3_date_test.json", {"rule_added": RULE.strip(), "runs": out})
    return out


def masked(span: dict) -> dict:
    """Our own span as it should look in Langfuse."""
    s = copy.deepcopy(span)
    s["attributes"] = {k: mask(v) if isinstance(v, str) else v for k, v in s["attributes"].items()}
    return s


def leaks(text: str) -> dict:
    """How often each private thing is still in a text: the made-up contact details and any staff name."""
    found = {p: text.count(p) for p in PRIVATE}
    found["staff names"] = 0
    for pattern, uid in staff():                                  # full names first, so "Priya Shah" counts once
        text, n = pattern.subn(uid, text)
        found["staff names"] += n
    return found


def send(config=None, make_agent=new_traced_agent) -> dict:
    sender = LangfuseSender(tags=["A6", "task 3", "masking"], config=config)
    hand, otel = HandTracer(), OtelTracer(senders=[sender])
    agent, _ = make_agent([hand, otel], cassette="a6_task3")
    turn = agent.respond(MESSAGE)
    otel.flush()
    if sender.problems or sender.sent != len(otel.spans):
        raise SystemExit(f"Sent {sender.sent} of {len(otel.spans)} spans. {'; '.join(sender.problems)}")
    return {"message": MESSAGE, "trace_id": trace_of(otel.spans[-1]), "reply": agent.reply,
            "span_problems": check(hand.spans, otel.spans, turn), "spans": otel.spans}


def read_back(api: Langfuse, run: dict, wait: int = 300) -> int:
    t0 = time.time()
    while True:
        status, got = api.spans(run["trace_id"])
        if status not in (200, 429) or len(got) >= len(run["spans"]) or time.time() - t0 > wait:
            break
        time.sleep(min(10, wait))
    by_id, same = {g["id"]: g for g in got}, 0
    for s in run["spans"]:
        g = by_id.get(s["context"]["span_id"].replace("0x", ""))
        same += bool(g) and all(x == y for x, y in compare(masked(s), g).values())
    ours, theirs = (leaks(json.dumps(x, ensure_ascii=False)) for x in (run["spans"], got))
    run.update({"langfuse": got, "in_our_log": ours, "in_langfuse": theirs, "same_after_masking": same})
    write("task3_masking.json", run)
    turn = next((g for g in got if not g.get("parentObservationId")), {})
    print(f"\nGET {api.url}/api/public/v2/observations\n    ?traceId={run['trace_id']}")
    print(f"HTTP {status}, answered by Langfuse at {api.answered}\n\nPRIYA'S MESSAGE")
    for who, text in (("our log", run["message"]), ("Langfuse", json.loads(turn["input"]) if turn else "NOTHING CAME BACK")):
        print(textwrap.fill(text, 100, initial_indent=f"  {who:<10} ", subsequent_indent=" " * 13))
    print(f"\n{'HOW OFTEN IT APPEARS IN THE TRACE':<40}{'our log':>10}{'Langfuse':>10}")
    for k in ours:
        print(f"  {k:<38}{ours[k]:>10}{theirs[k]:>10}")
    good = bool(got) and same == len(run["spans"]) and not any(theirs.values())
    print(f"\n{same} of {len(run['spans'])} spans came back exactly as sent, after masking."
          f"\n{'Nothing private reached Langfuse.' if good else 'CHECK THIS: something is missing or was not masked.'}")
    return 0 if good else 1


def main(config=None, make_agent=new_traced_agent, wait=300) -> int:
    if "--date-test" in sys.argv:
        for r in date_test(make_agent):
            print(f"{r['job']}: before {r['before']['date']}, with the rule {r['after']['date']} (right: {RIGHT}); "
                  f"job done right: {r['after']['job_done_right']}")
        return 0
    api = Langfuse(config)
    print(f"Connected to Langfuse, project: {api.project()['name']}", flush=True)
    if "--read-back" in sys.argv:
        run = read("task3_masking.json")
        if not run:
            raise SystemExit("Nothing has been sent yet. Run: python observability/part1_task3.py")
    else:
        print("Running live ...", flush=True)
        run = send(config, make_agent)
        write("task3_masking.json", run)
    return read_back(api, run, wait)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
