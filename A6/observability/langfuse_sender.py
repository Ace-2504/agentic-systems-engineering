"""Sends finished spans to Langfuse, and reads them back (A6, Part 1, task 2).

    sender = LangfuseSender(tags=["A6", "J1"])
    tracer = OtelTracer(senders=[sender])
    ...the agent runs...
    tracer.flush()
    sender.sent, sender.problems           # how many spans went, and what went wrong

The spans go out in OpenTelemetry's own format. The sender gives each copy Langfuse's names for what it should show
(kind of span, input, output, tokens, cost, labels) and masks personal data in it (masking.py). The spans we keep are not
changed. The keys come from .env.
"""
from __future__ import annotations

import base64
import json
import pathlib

import httpx
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import Event, ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.trace import Status, StatusCode

import a6_setup
from masking import mask as mask_personal_data

ENV = a6_setup.HERE / ".env"
KIND = {"invoke_agent": "agent", "chat": "generation", "execute_tool": "tool"}
INPUT = {"invoke_agent": "gen_ai.input.messages", "chat": "gen_ai.input.messages", "execute_tool": "gen_ai.tool.call.arguments"}
OUTPUT = {"invoke_agent": "gen_ai.output.messages", "chat": "gen_ai.output.messages", "execute_tool": "gen_ai.tool.call.result"}


def read_env(path: pathlib.Path) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def settings(path: pathlib.Path | None = None) -> dict:
    """The address and the sign-in headers. Langfuse gives either a public key (pk-lf-...) or the project ID."""
    env = read_env(path or ENV)
    missing = [k for k in ("LANGFUSE_SECRET_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_BASE_URL") if not env.get(k) or "..." in env[k]]
    if missing:
        raise SystemExit(f"Fill in {', '.join(missing)} in {path or ENV}")
    secret, public = env["LANGFUSE_SECRET_KEY"], env["LANGFUSE_PUBLIC_KEY"]
    if public.startswith("pk-lf-"):
        headers = {"Authorization": "Basic " + base64.b64encode(f"{public}:{secret}".encode()).decode()}
    else:
        headers = {"Authorization": f"Bearer {secret}", "langfuse-project-id": public}
    return {"url": env["LANGFUSE_BASE_URL"].rstrip("/"), "headers": headers}


def secrets() -> list[str]:
    """Every key in our .env files: none of them may ever leave in a span."""
    values = {**read_env(a6_setup.A5 / ".env"), **{f"a6 {k}": v for k, v in read_env(ENV).items()}}
    return [v for k, v in values.items() if "KEY" in k and "PUBLIC" not in k and len(v) >= 12]


def shown(op: str, attributes: dict, names: dict):
    """What Langfuse should show as the input or output: words for the turn, data for the rest."""
    value = json.loads(attributes[names[op]]) if names[op] in attributes else None
    return "".join(p.get("content", "") for m in value for p in m["parts"]) if op == "invoke_agent" and value else value


def for_langfuse(a: dict, error: str | None, tags: list[str]) -> dict:
    """One span's facts under Langfuse's names. The labels go on every span, so Langfuse can filter any of them."""
    op = a["gen_ai.operation.name"]
    out = {"langfuse.observation.type": KIND[op],
           "langfuse.observation.input": json.dumps(shown(op, a, INPUT), ensure_ascii=False),
           "langfuse.trace.name": "Ask Northbridge", "langfuse.trace.tags": tags,
           "session.id": a["gen_ai.conversation.id"],
           "langfuse.version": a["a6.prompt_version"], "langfuse.trace.metadata.prompt_version": a["a6.prompt_version"]}
    if OUTPUT[op] in a:
        out["langfuse.observation.output"] = json.dumps(shown(op, a, OUTPUT), ensure_ascii=False)
    if op == "invoke_agent" and "a6.cost_usd" in a:
        out["langfuse.observation.metadata.cost_usd"] = f"{a['a6.cost_usd']:.6f}"
    if op == "chat" and "gen_ai.usage.input_tokens" in a:
        out["langfuse.observation.usage_details"] = json.dumps({"input": a["gen_ai.usage.input_tokens"], "output": a["gen_ai.usage.output_tokens"]})
        out["langfuse.observation.cost_details"] = json.dumps({"total": a["a6.cost_usd"]})      # ours, so Langfuse does not guess
    if error is not None:
        out["langfuse.observation.level"], out["langfuse.observation.status_message"] = "ERROR", error
    return out


class LangfuseSender(SpanExporter):
    def __init__(self, tags: list[str], config: dict | None = None, mask=mask_personal_data):
        """mask: what every text goes through before it is sent; None sends the texts as they are."""
        config = config or settings()
        self.mask = mask or (lambda text: text)
        self.tags, self.sent, self.problems = tags, 0, []
        self._secrets = secrets()
        self._post = OTLPSpanExporter(endpoint=f"{config['url']}/api/public/otel/v1/traces",
                                      headers={**config["headers"], "x-langfuse-ingestion-version": "4"})

    def export(self, spans):
        copies = []
        for s in spans:
            a = dict(s.attributes)
            error = (s.status.description or "failed") if s.status.status_code == StatusCode.ERROR else None
            a.update(for_langfuse(a, error, self.tags))
            text = json.dumps([a, error, [dict(e.attributes or {}) for e in s.events]], default=str, ensure_ascii=False)
            if any(key in text for key in self._secrets):
                self.problems.append(f"{s.name}: not sent, it contains one of our keys")
                continue
            a = {k: self.mask(v) if isinstance(v, str) else v for k, v in a.items()}
            status = Status(s.status.status_code, self.mask(error)) if error is not None else s.status
            events = [Event(e.name, {k: self.mask(str(v)) for k, v in (e.attributes or {}).items()}, e.timestamp) for e in s.events]
            copies.append(ReadableSpan(name=s.name, context=s.context, parent=s.parent, resource=s.resource, attributes=a,
                                       events=events, links=s.links, kind=s.kind, status=status, start_time=s.start_time,
                                       end_time=s.end_time, instrumentation_scope=s.instrumentation_scope))
        if copies:
            if self._post.export(copies) is not SpanExportResult.SUCCESS:
                self.problems.append(f"Langfuse did not accept {len(copies)} spans")
                return SpanExportResult.FAILURE
            self.sent += len(copies)
        return SpanExportResult.SUCCESS

    def shutdown(self):
        self._post.shutdown()


class Langfuse:
    """The two questions we ask Langfuse's API: which project is this, and what did you store for this trace?"""

    def __init__(self, config: dict | None = None):
        config = config or settings()
        self.url = config["url"]
        self._http = httpx.Client(base_url=self.url, headers=config["headers"], timeout=60)

    def project(self) -> dict:
        r = self._http.get("/api/public/projects")
        if r.status_code != 200:
            raise SystemExit(f"Langfuse refused the keys (HTTP {r.status_code}). Check the three values in .env, and the region.")
        found = r.json()["data"]
        want = self._http.headers.get("langfuse-project-id")
        return next((p for p in found if p["id"] == want), found[0])

    def spans(self, trace_id: str) -> tuple[int, list[dict]]:
        """(HTTP status, the stored spans). Langfuse calls a span an observation."""
        r = self._http.get("/api/public/v2/observations", params={
            "traceId": trace_id, "limit": 100, "fields": "core,basic,io,model,usage,metadata,trace_context"})
        self.answered = r.headers.get("date", "no time given")            # Langfuse's own clock
        return r.status_code, (r.json().get("data") or []) if r.status_code == 200 else []
