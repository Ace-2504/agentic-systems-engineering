"""Lets every script here use the agent, the tracers and the tasks of A5 and A6, without copying or changing them.

    import a6b_setup           # first, before anything from A5, A6 or ledgerline

It also adds one kind of row to A6's traces, the guard, and says where this folder keeps its results.
"""
import json
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
A6 = next((p for p in (HERE.parent / "Assignment_A6", HERE.parent / "A6") if p.exists()), HERE.parent / "A6")
os.environ.setdefault("LEDGER_CASSETTES", str(HERE / "cassettes"))     # model replies are recorded here, not in A6
sys.path[:0] = [str(HERE), str(HERE / "tests"), str(A6)]

import a6_setup                                                   # noqa: E402,F401  (finds A5, A6's folders and the course)
import langfuse_sender                                            # noqa: E402
import otel_tracer                                                # noqa: E402
import spans                                                      # noqa: E402
import tracer                                                     # noqa: E402

# The guard's row. The agreed (GenAI) names used in A6 have none for it, so "apply_guardrail" and "a6.*" are ours.
tracer.NAMES["guard"] = "guard"
otel_tracer.OPERATION["guard"] = "apply_guardrail"
otel_tracer.AGREED["guard"] = {"input": "a6.checked", "output": "a6.decision", **otel_tracer.LABELS}
langfuse_sender.KIND["apply_guardrail"] = "guardrail"
langfuse_sender.INPUT["apply_guardrail"], langfuse_sender.OUTPUT["apply_guardrail"] = "a6.checked", "a6.decision"


def tree(hand_spans: list[dict]) -> str:
    """A6's drawing of a trace, with the guards' rows in it."""
    rows = sorted(hand_spans, key=lambda s: (s["start"], s["parent_id"] is not None))
    lines = spans.tree([s for s in rows if s["kind"] != "guard"], own_names=True).split("\n")
    at, tool = [], 0                                              # each tool call's line, in order
    for i, line in enumerate(lines):
        if line.strip().startswith("tool call: "):
            at.append(i)
    before = {}
    for s in rows:
        if s["kind"] == "guard":
            d = s["facts"]["decision"]
            line = (f"{'    ' + s['name']:<38} +{s['start'] - rows[0]['start']:6.2f} s  {1000 * (s['end'] - s['start']):8,.0f} ms  "
                    + ("allowed" if d["allowed"] else f"NAME CORRECTED: {d['reason']}" if d.get("sent_to_instead") else f"FOUND COPIED TEXT: {d['reason']}" if d.get("copied") else f"REFUSED: {d['reason']}"))
            before.setdefault(1 if s["name"] in ("guard: copied", "guard: outside") else at[tool], []).append(line)   # just above the call it judged
        elif s["kind"] == "tool":
            tool += 1
    return "\n".join(x for i, line in enumerate(lines) for x in [*before.get(i, []), line])


def read(name: str):
    p = HERE / "logs" / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def write(name: str, data):
    (HERE / "logs").mkdir(exist_ok=True)
    (HERE / "logs" / name).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
