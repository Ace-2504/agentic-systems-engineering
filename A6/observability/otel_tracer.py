"""The same tracer on OpenTelemetry, with the agreed (GenAI) names (A6, Part 1, task 1).

It has the same span(), set() and fail() as tracer.py, so the agent does not know which one records it. What changes is
the names: invoke_agent, chat and execute_tool, and gen_ai.* for the facts. Facts with no agreed name start with "a6.".
Spans stay in memory. OtelTracer(senders=[...]) also gives a copy of each finished span to a sender (langfuse_sender.py).
"""
from __future__ import annotations

import contextlib
import json

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind, Status, StatusCode

from ledgerline.course.obs.otel import to_semconv_messages        # the course's converter to the agreed message shape

OPERATION = {"turn": "invoke_agent", "model": "chat", "tool": "execute_tool"}
AGREED = {                                                        # our fact -> its agreed name, by kind of span
    "turn": {"input": "gen_ai.input.messages", "output": "gen_ai.output.messages",
             "tokens_in": "gen_ai.usage.input_tokens", "tokens_out": "gen_ai.usage.output_tokens"},
    "model": {"input": "gen_ai.input.messages", "output": "gen_ai.output.messages",
              "tokens_in": "gen_ai.usage.input_tokens", "tokens_out": "gen_ai.usage.output_tokens",
              "provider": "gen_ai.provider.name", "model": "gen_ai.request.model",
              "temperature": "gen_ai.request.temperature", "max_tokens": "gen_ai.request.max_tokens",
              "tools": "gen_ai.tool.definitions"},
    "tool": {"input": "gen_ai.tool.call.arguments", "output": "gen_ai.tool.call.result"},
}
LABELS = {"user": "user.id", "conversation": "gen_ai.conversation.id"}      # on every span; prompt_version has no agreed name
for names in AGREED.values():
    names.update(LABELS)


def as_messages(kind: str, side: str, value):
    """A turn's input and output are text, a model call's are chat messages. Both become [{role, parts}]."""
    if kind == "turn":
        value = [{"role": "user" if side == "input" else "assistant", "content": value}]
    return to_semconv_messages(value if isinstance(value, list) else [value])


def plain(value):
    """OpenTelemetry stores only simple values, so lists and dicts become JSON text."""
    return value if isinstance(value, (str, bool, int, float)) else json.dumps(value, default=str, ensure_ascii=False)


class OtelSpan:
    def __init__(self, span, kind: str):
        self.span, self.kind = span, kind

    def set(self, **facts):
        for k, v in facts.items():
            if v is None:
                continue
            if k in ("input", "output") and self.kind != "tool":
                v = as_messages(self.kind, k, v)
            self.span.set_attribute(AGREED[self.kind].get(k, f"a6.{k}"), plain(v))

    def fail(self, why: str):
        self.span.set_status(Status(StatusCode.ERROR, why))


class OtelTracer:
    def __init__(self, senders=()):
        self.memory = InMemorySpanExporter()
        self.provider = TracerProvider(resource=Resource.create({"service.name": "invoice-router"}))
        self.provider.add_span_processor(SimpleSpanProcessor(self.memory))
        for s in senders:                                         # in the background, so sending does not slow the agent
            self.provider.add_span_processor(BatchSpanProcessor(s))
        self.tracer = self.provider.get_tracer("a6")

    @contextlib.contextmanager
    def span(self, kind: str, what: str, **facts):
        with self.tracer.start_as_current_span(f"{OPERATION[kind]} {what}",
                                               kind=SpanKind.CLIENT if kind == "model" else SpanKind.INTERNAL) as sp:
            sp.set_attribute("gen_ai.operation.name", OPERATION[kind])
            if kind == "turn":
                sp.set_attribute("gen_ai.agent.name", what)
            elif kind == "tool":
                sp.set_attribute("gen_ai.tool.name", what)
                sp.set_attribute("gen_ai.tool.type", "function")
            s = OtelSpan(sp, kind)
            s.set(**facts)
            yield s                                               # an exception marks the span as an error by itself

    def flush(self):
        """Wait until every finished span has been handed to the senders."""
        self.provider.force_flush()

    @property
    def spans(self) -> list[dict]:
        """The finished spans as plain dicts, in the order they finished."""
        return [json.loads(s.to_json()) for s in self.memory.get_finished_spans()]
