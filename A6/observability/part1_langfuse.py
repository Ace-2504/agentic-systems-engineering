"""A6, Part 1, task 2: the six jobs live, sent to Langfuse with four labels on every turn, then read back from it.

    python observability/part1_langfuse.py --check       # do the keys work? No model is called, nothing is sent
    python observability/part1_langfuse.py               # run live, send, then read every trace back through Langfuse's API
    python observability/part1_langfuse.py --read-back   # only read back again
    python observability/part1_langfuse.py --proof       # ask Langfuse for J2 now, and print sent against returned on one screen
    python observability/part1_langfuse.py --again       # run and send everything once more, as new traces

J1 gets a second message, "Any news on 4471?", so one conversation has two turns. The harness answers it by itself.
Results: logs/task2_runs.json, logs/task2_spans.json, logs/task2_readback.json, logs/task2_report.txt
"""
from __future__ import annotations

import json
import pathlib
import sys
import textwrap
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))   # the top folder, where a6_setup.py is
import a6_setup                                                   # noqa: F401  (finds the A5 code)
import part1_trace
from langfuse_sender import INPUT, KIND, OUTPUT, Langfuse, LangfuseSender, shown
from part1_trace import RACE, SAME, differences, read, write     # importing part1_trace makes every model call live
from jobs import JOBS, score, snapshot
from otel_tracer import OtelTracer
from spans import check, tree
from traced_agent import new_traced_agent
from tracer import HandTracer

SECOND = {"J1": "Any news on 4471?"}
DETAIL = "J2"                                                     # the trace shown in full in the report


def trace_of(s: dict) -> str:
    return (s.get("trace_id") or s["context"]["trace_id"]).replace("0x", "")


def run_chat(job: dict, config=None, make_agent=new_traced_agent) -> tuple[list[dict], dict]:
    """One conversation with the agent. Returns a row per message, and the spans of each trace."""
    sender = LangfuseSender(tags=["A6", "task 2", job["id"]], config=config, mask=None)      # masking is task 3
    hand, otel = HandTracer(), OtelTracer(senders=[sender])
    agent, erp = make_agent([hand, otel], cassette="a6_task2")
    before, rows, stored = snapshot(erp), [], {}
    for text in [job["text"]] + ([SECOND[job["id"]]] if job["id"] in SECOND else []):
        turn = agent.respond(text)
        first = not rows
        h = [s for s in hand.spans if trace_of(s) == trace_of(hand.spans[-1])]
        o = [s for s in otel.spans if trace_of(s) == trace_of(otel.spans[-1])]
        calls = [c for st in turn["steps"] if st.get("kind") == "model" for c in st["calls"]]
        row = {"job": job["id"] if first else f"{job['id']} follow-up", "text": text, "trace_id": trace_of(o[-1]), **agent.labels,
               "cost_usd": turn["usd"], "end": turn["end"], "model_calls": turn["model_calls"], "tool_calls": turn["tool_calls"],
               "tokens_in": turn["tokens_in"], "tokens_out": turn["tokens_out"],
               "path": [c["name"] + ("(blocked)" if c.get("blocked") else "") for c in calls], "reply": agent.reply,
               "spans": len(o), "span_problems": check(h, o, turn)}
        if first:
            row["right"], row["why"] = score(job, before, erp, agent.reply)
            row["differs_from_a5"] = differences(row, RACE["agent r1", job["id"]], SAME)
        rows.append(row)
        stored[row["job"]] = o
    otel.flush()
    if sender.problems or sender.sent != len(otel.spans):
        raise SystemExit(f"{job['id']}: sent {sender.sent} of {len(otel.spans)} spans. {'; '.join(sender.problems)}")
    return rows, stored


def value(x):
    """Langfuse may return data as JSON text: open it until it is plain data or plain words."""
    while isinstance(x, str):
        try:
            x = json.loads(x)
        except ValueError:
            return x
    return x


def compare(span: dict, got: dict) -> dict:
    """What we recorded against what Langfuse stored, for one span: {what: (ours, theirs)}."""
    a, op = span["attributes"], span["attributes"]["gen_ai.operation.name"]
    meta, usage = got.get("metadata") or {}, got.get("usageDetails") or {}
    name = a["gen_ai.tool.name"] if op == "execute_tool" else span["name"]      # Langfuse lists a tool by its own name alone
    out = {"name": (name, got.get("name")), "kind": (KIND[op], (got.get("type") or "").lower()),
           "parent": ((span["parent_id"] or "").replace("0x", "") or None, got.get("parentObservationId") or None),
           "input": (value(shown(op, a, INPUT)), value(got.get("input"))),
           "output": (value(shown(op, a, OUTPUT)), value(got.get("output"))),
           "failed": (span["status"]["status_code"] == "ERROR", got.get("level") == "ERROR"),
           "who": (a["user.id"], got.get("userId")), "conversation": (a["gen_ai.conversation.id"], got.get("sessionId")),
           "prompt version": (a["a6.prompt_version"], got.get("version") or value(meta.get("prompt_version")))}
    if op == "chat":
        cost = (got.get("costDetails") or {}).get("total", got.get("totalCost"))
        out.update({"tokens in": (a["gen_ai.usage.input_tokens"], usage.get("input")),
                    "tokens out": (a["gen_ai.usage.output_tokens"], usage.get("output")),
                    "cost": (a["a6.cost_usd"], None if cost is None else float(cost))})
    if op == "invoke_agent":
        cost = value(meta.get("cost_usd"))
        out["cost"] = (a["a6.cost_usd"], None if cost is None else float(cost))
    return out


def read_back(api: Langfuse, rows: list[dict], stored: dict, wait: int = 300) -> list[dict]:
    out, project = [], api.project()["id"]
    for row in rows:
        mine, t0 = stored[row["job"]], time.time()
        while True:                                               # a new trace can take a little while to appear
            status, got = api.spans(row["trace_id"])
            if status not in (200, 429) or len(got) >= len(mine) or time.time() - t0 > wait:
                break
            time.sleep(min(10, wait))
        by_id = {g["id"]: g for g in got}
        checked = []
        for s in mine:
            g = by_id.get(s["context"]["span_id"].replace("0x", ""))
            pairs = compare(s, g) if g else {}
            checked.append({"span": s["name"], "arrived": bool(g), "same": [k for k, (x, y) in pairs.items() if x == y],
                            "different": {k: {"ours": x, "langfuse": y} for k, (x, y) in pairs.items() if x != y}, "langfuse": g})
        out.append({"job": row["job"], "trace_id": row["trace_id"], "http": status, "sent": len(mine), "stored": len(got),
                    "link": f"{api.url}/project/{project}/traces/{row['trace_id']}", "spans": checked})
        print(f"{row['job']}: {len(got)} of {len(mine)} spans read back", flush=True)
    return out


def short(x, n=300) -> str:
    s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + f" ...(cut here, {len(s):,} characters in all)"


def report(rows, stored, back) -> str:
    out = ["SENT", ""]
    for r in rows:
        out += [f"{r['job']}: {r['text']}", f"  who {r['user']} | conversation {r['conversation']} | prompt {r['prompt_version']} | cost ${r['cost_usd']:.2f}",
                f"  {r['spans']} spans, problems: {r['span_problems'] or 'none'}"
                + (f"; {'right' if r['right'] else 'WRONG'}, against A5: {r['differs_from_a5'] or 'same'}" if "right" in r else ""), ""]
    out += ["READ BACK FROM LANGFUSE", ""]
    for b in back:
        arrived = [s for s in b["spans"] if s["arrived"]]
        bad = {s["span"]: s["different"] for s in arrived if s["different"]}
        out.append(f"{b['job']}: {len(arrived)} of {b['sent']} spans arrived; {'input, output, labels, tokens and cost all as sent' if len(arrived) == b['sent'] and not bad else 'DIFFERENT: ' + short(bad, 1500)}")
        out.append(f"  {b['link']}")
    b = next((b for b in back if b["job"] == DETAIL), None)
    if b:
        out += ["", f"{DETAIL} AS LANGFUSE RETURNED IT", ""]
        for s in b["spans"]:
            g = s["langfuse"]
            out.append(s["span"] + ("" if g else ": DID NOT ARRIVE"))
            if g:
                out += [f"  input:  {short(value(g.get('input')))}", f"  output: {short(value(g.get('output')))}"]
        out += ["", "The same trace, as we recorded it", tree(stored[DETAIL])]
    return "\n".join(out)


def proof(api: Langfuse, rows: list[dict], stored: dict) -> int:
    """One trace, asked for now: what we sent (our log) against what Langfuse's API answers."""
    row, mine = next(r for r in rows if r["job"] == DETAIL), stored[DETAIL]
    status, got = api.spans(row["trace_id"])
    by_id = {g["id"]: g for g in got}
    pairs = [(s, by_id.get(s["context"]["span_id"].replace("0x", ""))) for s in mine]
    print(f"\nGET {api.url}/api/public/v2/observations\n    ?traceId={row['trace_id']}")
    print(f"HTTP {status}, answered by Langfuse at {api.answered}")
    for title, want in (("THE TURN", lambda s: s["parent_id"] is None),
                        ("THE REFUSED refer_hold", lambda s: s["status"]["status_code"] == "ERROR")):
        s, g = next((s, g) for s, g in pairs if want(s))
        print(f"\n{title}   span {s['context']['span_id'].replace('0x', '')}")
        both = compare(s, g) if g else {}
        for side in ("input", "output"):
            ours, theirs = both.get(side, ("?", "NOTHING CAME BACK"))
            print(f"  {side}")
            for who, x in (("sent", ours), ("came back", theirs)):
                text = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
                print(textwrap.fill(text, 100, initial_indent=f"    {who:<10} ", subsequent_indent=" " * 15))
            print(f"    same       {'YES' if ours == theirs else 'NO'}")
    good = sum(bool(g) and all(compare(s, g)[k][0] == compare(s, g)[k][1] for k in ("input", "output")) for s, g in pairs)
    print(f"\n{good} of {len(mine)} spans in this trace came back with the same input and output.")
    return 0 if good == len(mine) else 1


def main(config=None, make_agent=new_traced_agent, wait=300):
    api = Langfuse(config)
    print(f"Connected to Langfuse, project: {api.project()['name']}", flush=True)       # before any model call
    if "--check" in sys.argv:
        return 0
    again = "--again" in sys.argv
    rows, stored = ([] if again else read("task2_runs.json") or []), ({} if again else read("task2_spans.json"))
    if "--proof" in sys.argv and stored:
        return proof(api, rows, stored)
    if not {"--read-back", "--proof"} & set(sys.argv):
        for job in JOBS:
            if job["id"] not in stored:
                print(f"{job['id']} live ...", flush=True)
                r, s = run_chat(job, config, make_agent)
                rows += r
                stored.update(s)
                write("task2_spans.json", stored), write("task2_runs.json", rows)
    if not rows:
        raise SystemExit("Nothing has been sent yet. Run: python observability/part1_langfuse.py")
    print("Reading back ...", flush=True)
    back = read_back(api, rows, stored, wait)
    write("task2_readback.json", back)
    text = report(rows, stored, back)
    part1_trace.log_file("task2_report.txt").write_text(text + "\n", encoding="utf-8")
    print("\n" + text)
    return 0 if all(s["arrived"] and not s["different"] for b in back for s in b["spans"]) else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")          # Windows terminals
    sys.exit(main())
