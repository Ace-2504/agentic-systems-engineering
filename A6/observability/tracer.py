"""A tracer built by hand (A6, Part 1, task 1). It follows the idea of NB6a, section 1.

A span is the record of one piece of work: a name, a start, an end, and the span it belongs to (its parent).
A trace is every span with the same trace id: here, one message from Priya and everything done to answer it.

    tr = HandTracer()
    with tr.span("turn", "Ask Northbridge", input="Get invoice 4471 cleared") as s:
        with tr.span("tool", "explain_hold", input={"invoice_no": "4471"}) as t:
            t.set(output={"ok": True})
        s.set(output="Done")
    tr.spans                    # plain dicts, in the order they finished
"""
from __future__ import annotations

import contextlib
import contextvars
import copy
import secrets
import time

NAMES = {"turn": "turn", "model": "model call", "tool": "tool call"}


class HandSpan:
    def __init__(self, record: dict):
        self.record = record

    def set(self, **facts):
        self.record["facts"].update(copy.deepcopy(facts))         # a copy: the conversation keeps growing after this

    def fail(self, why: str):
        self.record["status"], self.record["error"] = "error", why


class HandTracer:
    def __init__(self):
        self.spans: list[dict] = []
        self._open = contextvars.ContextVar("open span", default=None)      # the span running right now

    @contextlib.contextmanager
    def span(self, kind: str, what: str, **facts):
        parent = self._open.get()                                 # whatever is running now becomes the parent
        rec = {"name": f"{NAMES[kind]}: {what}", "kind": kind,
               "trace_id": parent["trace_id"] if parent else secrets.token_hex(16),
               "span_id": secrets.token_hex(8), "parent_id": parent["span_id"] if parent else None,
               "start": time.time(), "end": None, "status": "ok", "error": None, "facts": {}}
        s = HandSpan(rec)
        s.set(**facts)
        token = self._open.set(rec)
        try:
            yield s
        except Exception as e:
            s.fail(f"{type(e).__name__}: {e}")
            raise
        finally:                                                  # a span always ends, even when the work fails
            rec["end"] = time.time()
            self._open.reset(token)
            self.spans.append(rec)
