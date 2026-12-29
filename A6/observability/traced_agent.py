"""The A5 agent with every step recorded as a span (A6, Part 1, task 1).

    from traced_agent import new_traced_agent
    agent, erp = new_traced_agent([HandTracer(), OtelTracer()])
    agent.respond("Get Voltway Cells' invoice 4471 cleared.")

TracedAgent does nothing of its own: each method opens a span, lets the A5 agent do its work, and writes down what went
in and what came out. The prompt, tools, limits and model are A5's.

    respond()  one message from Priya    -> turn span
    _chat()    one call to the model     -> model span, inside the turn
    _call()    one tool the model asked  -> tool span, inside the turn
    tb.call()  one tool the harness runs itself, with no model  -> tool span marked called_by=harness

On a model span, model_seconds is the try that answered. waited_seconds is everything before it when the free model was
busy: the refused tries and the pauses between them.
"""
from __future__ import annotations

import contextlib
import hashlib
import pathlib
import time

import a6_setup                                                   # noqa: F401  (finds the A5 code)
from a5_setup import MODEL, TOOL_DIR, USER, new_erp
from agent import TOOLS, HoldAgent
from ledgerline.course.l5.kit import FolderToolbox

AGENT = "Ask Northbridge"
PROVIDER, MODEL_ID = "gcp.gemini", MODEL.split(":", 1)[1]
COST = {"cost_usd": 0.0, "cost_note": "free tier: nothing was charged"}


class Watched:
    """Priya's toolbox. A call made while no tool span is open comes from the harness, so it gets its own span."""

    def __init__(self, tb, agent):
        self._tb, self._agent = tb, agent

    def __getattr__(self, name):
        return getattr(self._tb, name)

    def call(self, name, args=None):
        if self._agent._in_tool:
            return self._tb.call(name, args)
        with self._agent.record("tool", name, input=args or {}, called_by="harness") as spans:
            out = self._tb.call(name, args)
            close_tool(spans, out)
            return out


def close_tool(spans, out: dict, blocked: str | None = None):
    for s in spans:
        s.set(output=out, ok=bool(out.get("ok")), blocked=blocked)
        if not out.get("ok"):
            s.fail(str(out.get("error", "")))


def prompt_version(name: str, text: str) -> str:
    """The prompt's name and a short code worked out from its text, so any edit to the prompt gives a new version."""
    return f"{name}-{hashlib.sha256(text.encode()).hexdigest()[:6]}"


class TracedAgent(HoldAgent):
    def __init__(self, tb, tracers, settings=None, cassette="a6_agent"):
        super().__init__(tb, settings, cassette)
        self.tracers, self._in_tool = list(tracers), False
        self.tb = Watched(tb, self)
        self.labels = {"user": USER, "conversation": self.id,
                       "prompt_version": prompt_version(self.cfg["prompt"], self.messages[0]["content"])}

    @contextlib.contextmanager
    def record(self, kind, what, **facts):
        """The same span in every tracer, with the labels: who, which conversation, which prompt version."""
        with contextlib.ExitStack() as stack:
            yield [stack.enter_context(t.span(kind, what, **facts, **self.labels)) for t in self.tracers]

    def respond(self, text):
        with self.record("turn", AGENT, input=text) as spans:
            turn = super().respond(text)
            for s in spans:
                s.set(output=turn["reply"], end=turn["end"], model_calls=turn["model_calls"], tool_calls=turn["tool_calls"],
                      tokens_in=turn["tokens_in"], tokens_out=turn["tokens_out"], cost_usd=turn["usd"])
            return turn

    def _chat(self, tools, extra=None, words_only=False):
        turn, llm = self.turns[-1], self._llm(MODEL)
        before = turn.get("waited_for_model", 0)
        with self.record("model", MODEL_ID, input=self.messages + (extra or []), provider=PROVIDER, model=MODEL_ID,
                         temperature=getattr(llm, "temperature", None), max_tokens=getattr(llm, "max_tokens", None),
                         tools=[t["function"]["name"] for t in tools or []]) as spans:
            t0 = time.perf_counter()
            r, model = super()._chat(tools, extra, words_only)
            busy = turn.get("waited_for_model", 0) > before       # A5's retry had to pause: the free model was busy
            waited = round(time.perf_counter() - t0 - r.seconds, 1) if busy else 0
            for s in spans:
                s.set(output=r.message(), tokens_in=r.tokens_in, tokens_out=r.tokens_out, **COST, model_seconds=r.seconds,
                      waited_seconds=waited, replayed=r.replayed)
            return r, model

    def _call(self, name, args):
        with self.record("tool", name, input=args, called_by="model") as spans:
            self._in_tool = True
            try:
                c = super()._call(name, args)
            finally:
                self._in_tool = False
            close_tool(spans, c["result"], c.get("blocked"))
            return c

    def save(self, folder=None):                                  # a waiting job is saved with its sandbox, not in A5
        return super().save(folder or pathlib.Path(self.tb.erp.runs_dir))


def new_traced_agent(tracers, settings=None, cassette="a6_agent", erp=None):
    """What A5's new_agent() does, with the traced agent."""
    erp = erp or new_erp()
    return TracedAgent(FolderToolbox(TOOL_DIR, erp, USER, names=TOOLS), tracers, settings, cassette), erp
