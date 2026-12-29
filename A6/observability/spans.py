"""Reading spans: draw the tree, and check that a trace is complete and that both tracers recorded the same thing."""
from __future__ import annotations

import datetime as dt
import json

from otel_tracer import AGREED, OPERATION, as_messages, plain


def _seconds(iso: str) -> float:
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def common(s: dict) -> dict:
    """A span from either tracer in one shape, with its facts under the agreed names."""
    if "facts" in s:                                              # by hand
        kind, facts = s["kind"], {}
        for k, v in s["facts"].items():
            if v is not None:
                v = as_messages(kind, k, v) if k in ("input", "output") and kind != "tool" else v
                facts[AGREED[kind].get(k, f"a6.{k}")] = plain(v)
        return {"name": f"{OPERATION[kind]} {s['name'].split(': ', 1)[1]}", "kind": kind, "trace": s["trace_id"],
                "id": s["span_id"], "parent": s["parent_id"], "start": s["start"], "end": s["end"],
                "error": s["error"], "facts": facts}
    a = s["attributes"]                                           # OpenTelemetry
    own = ("gen_ai.operation.name", "gen_ai.agent.name", "gen_ai.tool.name", "gen_ai.tool.type")
    return {"name": s["name"], "kind": next(k for k, op in OPERATION.items() if op == a["gen_ai.operation.name"]),
            "trace": s["context"]["trace_id"], "id": s["context"]["span_id"], "parent": s["parent_id"],
            "start": _seconds(s["start_time"]), "end": _seconds(s["end_time"]),
            "error": s["status"].get("description") if s["status"]["status_code"] == "ERROR" else None,
            "facts": {k: v for k, v in a.items() if k not in own}}


def in_order(spans: list[dict]) -> list[dict]:
    return sorted((common(s) for s in spans), key=lambda s: (s["start"], s["parent"] is not None))


def check(hand: list[dict], otel: list[dict], turn: dict) -> list[str]:
    """Every problem found, for one message. An empty list means the trace is complete and the two tracers agree."""
    bad = []
    H, O = in_order(hand), in_order(otel)
    for who, S in (("by hand", H), ("OpenTelemetry", O)):
        ids = {s["id"]: s for s in S}
        roots = [s for s in S if s["parent"] is None]
        if len(roots) != 1 or roots[0]["kind"] != "turn":
            bad.append(f"{who}: {len(roots)} spans without a parent, expected only the turn")
        if len({s["trace"] for s in S}) != 1:
            bad.append(f"{who}: more than one trace id")
        for s in S:
            f = s["facts"]
            if not s["end"] or s["end"] < s["start"]:
                bad.append(f"{who}: {s['name']} has no valid end")
            for side in ("input", "output"):
                if AGREED[s["kind"]][side] not in f:
                    bad.append(f"{who}: {s['name']} has no {side}")
            if s["parent"]:
                p = ids.get(s["parent"])
                if p is None or p["kind"] != "turn":
                    bad.append(f"{who}: the parent of {s['name']} is not the turn")
                elif s["start"] < p["start"] or s["end"] > p["end"]:
                    bad.append(f"{who}: {s['name']} is not inside its parent's time")
            if s["kind"] == "model" and not {"gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens", "a6.cost_usd"} <= set(f):
                bad.append(f"{who}: {s['name']} is missing tokens or cost")
        models = [s for s in S if s["kind"] == "model"]
        tools = [s for s in S if s["kind"] == "tool" and s["facts"]["a6.called_by"] == "model"]
        for label, got, want in (
                ("model calls", len(models), turn["model_calls"]), ("tool calls", len(tools), turn["tool_calls"]),
                ("input tokens", sum(s["facts"]["gen_ai.usage.input_tokens"] for s in models), turn["tokens_in"]),
                ("output tokens", sum(s["facts"]["gen_ai.usage.output_tokens"] for s in models), turn["tokens_out"])):
            if got != want:
                bad.append(f"{who}: the spans show {got} {label}, the agent counted {want}")
    if len(H) != len(O):
        return bad + [f"{len(H)} spans by hand, {len(O)} with OpenTelemetry"]
    place = [{s["id"]: i for i, s in enumerate(S)} for S in (H, O)]
    for i, (h, o) in enumerate(zip(H, O)):
        for k in ("name", "facts", "error"):
            if h[k] != o[k]:
                bad.append(f"span {i + 1}: {k} differs between the tracers")
        if place[0].get(h["parent"]) != place[1].get(o["parent"]):
            bad.append(f"span {i + 1}: the parent differs between the tracers")
    return bad


def tree(spans: list[dict], own_names: bool = False) -> str:
    """The trace as an indented tree: how long each step took, tokens and cost, and what went wrong."""
    names = {s["span_id"]: s["name"] for s in spans} if own_names else {}
    S = in_order(spans)
    t0 = S[0]["start"]
    lines = []

    def draw(parent, depth):
        for s in [s for s in S if s["parent"] == parent]:
            f = s["facts"]
            note = ""
            if s["kind"] == "model":
                note = f"{f['gen_ai.usage.input_tokens']:,} tokens in, {f['gen_ai.usage.output_tokens']:,} out, ${f['a6.cost_usd']:.2f}"
                if f.get("a6.waited_seconds"):
                    note += f", {f['a6.waited_seconds']} s of it waiting for the busy model"
            elif s["kind"] == "tool":
                note = ", ".join(f"{k}={v}" for k, v in json.loads(f[AGREED["tool"]["input"]]).items() if k != "note")
                note += " (called by the harness)" if f["a6.called_by"] == "harness" else ""
                note += f" (blocked: {f['a6.blocked']})" if f.get("a6.blocked") else ""
            else:
                note = f"{f['gen_ai.usage.input_tokens']:,} tokens in, ended: {f['a6.end']}"
            name = "    " * depth + names.get(s["id"], s["name"])
            lines.append(f"{name:<38} +{s['start'] - t0:6.2f} s  {1000 * (s['end'] - s['start']):8,.0f} ms  {note}")
            if s["error"]:
                lines.append(f"{'    ' * (depth + 1)}FAILED: {s['error']}")
            draw(s["id"], depth + 1)

    draw(None, 0)
    return "\n".join(lines)
