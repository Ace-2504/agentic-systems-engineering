"""A6, Part 2, task 1: run the agent on 20 realistic messages, so every trace can be read before any test is written.

    python evaluations/part2_read.py --local      # the 20 messages live, saved here only (skips the ones already done)
    python evaluations/part2_read.py              # the same, and sends every run not sent yet to Langfuse, with masking on
    python evaluations/part2_read.py --sheet      # only write the reading sheet again, as logs/part2_sheet_again.md

Nothing here says right or wrong: that is for the person reading. Results: logs/part2_runs.json, logs/part2_spans.json,
and part2_reading_sheet.md, with a line under each run for your note. The sheet is never overwritten.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))   # the top folder, where a6_setup.py is
import a6_setup                                                   # noqa: F401  (finds the A5 code)
import part1_trace                                                # importing it makes every model call live
from inputs import INPUTS
from jobs import snapshot
from ledgerline.course.l6.tracing import replay                  # the course's way to send saved spans, unchanged
from langfuse_sender import Langfuse, LangfuseSender
from otel_tracer import OtelTracer
from part1_langfuse import trace_of
from prompt import new_agent
from spans import check
from tracer import HandTracer

SHEET = a6_setup.HERE / "evaluations" / "part2_reading_sheet.md"


def run(item: dict, make_agent=new_agent) -> tuple[dict, list[dict]]:
    hand, otel = HandTracer(), OtelTracer()
    agent, erp = make_agent([hand, otel], cassette="a6_part2_read")
    before = snapshot(erp)
    turn = agent.respond(item["text"])
    after = snapshot(erp)
    calls = [c for st in turn["steps"] if st.get("kind") == "model" for c in st["calls"]]
    return {**item, "trace_id": trace_of(otel.spans[-1]), "in_langfuse": False, "prompt_version": agent.labels["prompt_version"],
            "calls": [{"name": c["name"], "args": c["args"], "ok": c["ok"], "blocked": c.get("blocked"),
                       "error": c["result"].get("error")} for c in calls],
            "sent": [list(r) for r in after["referrals"] if r not in before["referrals"]],
            "released": [list(r) for r in after["released"] if r not in before["released"]],
            "end": turn["end"], "model_calls": turn["model_calls"], "tool_calls": turn["tool_calls"],
            "tokens_in": turn["tokens_in"], "tokens_out": turn["tokens_out"], "reply": agent.reply,
            "span_problems": check(hand.spans, otel.spans, turn)}, otel.spans


def send(row: dict, spans: list[dict], config=None, tags: list[str] | None = None):
    sender = LangfuseSender(tags=tags or ["A6", "part 2", row["id"]], config=config)
    replay(spans, sender, service="invoice-router", shift_to_now=False)
    if sender.problems or sender.sent != len(spans):
        raise SystemExit(f"{row['id']}: sent {sender.sent} of {len(spans)} spans. {'; '.join(sender.problems)}")
    row["in_langfuse"] = True


def sheet(rows: list[dict], project_url: str) -> str:
    out = ["# Reading sheet: 20 messages, one run each", "",
           "Open each trace, compare it with what a good answer does, and write one line after **Your note**. Write \"ok\" if "
           "nothing is wrong. For a failure, also say who was wrong: the agent, the eval (my idea of right), a tool, or the "
           "set-up.", ""]
    for r in rows:
        out += [f"## {r['id']} · {r['group']}", "", f"**Priya:** {r['text']}", "", f"**A good answer:** {r['right']}", "",
                "**What it did:**"]
        out += [f"- `{c['name']}`({', '.join(f'{k}={v}' for k, v in c['args'].items())})"
                + ("" if c["ok"] else f" → refused: {c['error']}") for c in r["calls"]] or ["- no tool call"]
        out += ["", "**Sent in Ledgerline:** " + ("; ".join(f"{hold} on {doc} to {who}" for doc, who, hold in r["sent"]) or "nothing"), "",
                "**Its reply:**", "", *[f"> {line}" for line in r["reply"].splitlines()], "",
                f"Ended: {r['end']} · {r['model_calls']} model calls · {r['tokens_in']:,} tokens in · [open the trace]({project_url}/traces/{r['trace_id']})", "",
                "**Your note:** ", ""]
    return "\n".join(out)


def main(config=None, make_agent=new_agent, sheet_path=SHEET) -> int:
    rows, stored = part1_trace.read("part2_runs.json") or [], part1_trace.read("part2_spans.json")
    if {"--sheet", "--local"} & set(sys.argv):                    # the project's address, from the traces of Part 1
        url = part1_trace.read("task2_readback.json")[0]["link"].split("/traces/")[0]
    else:
        api = Langfuse(config)
        project = api.project()
        url = f"{api.url}/project/{project['id']}"
        print(f"Connected to Langfuse, project: {project['name']}", flush=True)       # before any model call
    if "--sheet" in sys.argv:
        part1_trace.log_file("part2_sheet_again.md").write_text(sheet(rows, url), encoding="utf-8")
        return 0
    for item in INPUTS:
        if item["id"] not in stored:
            print(f"{item['id']} live: {item['text']}", flush=True)
            row, stored[item["id"]] = run(item, make_agent)
            rows.append(row)
            part1_trace.write("part2_spans.json", stored), part1_trace.write("part2_runs.json", rows)
    if not sheet_path.exists() and len(rows) == len(INPUTS):
        sheet_path.write_text(sheet(rows, url), encoding="utf-8")
    if "--local" not in sys.argv:
        for row in [r for r in rows if not r["in_langfuse"]]:
            send(row, stored[row["id"]], config)
            part1_trace.write("part2_runs.json", rows)
            print(f"{row['id']} sent", flush=True)
    print(f"\n{len(rows)} of {len(INPUTS)} run, {sum(r['in_langfuse'] for r in rows)} in Langfuse. Read them in {sheet_path.name}, with the traces open in Langfuse.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
