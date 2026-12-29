"""Tests for sending to Langfuse and reading back, against a stand-in server on this machine. It takes the spans in the
real format and answers the read-back like Langfuse's API does. A5's recorded replies stand in for the model, so no key
is needed and nothing leaves the PC. python observability/tests/test_langfuse.py"""
import contextlib
import json
import os
import pathlib
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))   # the top folder, where a6_setup.py is
import a6_setup                                              # noqa: E402
os.environ["LEDGER_CASSETTES"] = str(a6_setup.A5 / "cassettes")
import langfuse_sender as L                                  # noqa: E402
import part1_langfuse as P                                   # noqa: E402
import part1_trace                                           # noqa: E402
os.environ["LEDGER_LLM_MODE"] = "replay"
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (ExportTraceServiceRequest,   # noqa: E402
                                                                      ExportTraceServiceResponse)
from traced_agent import new_traced_agent                    # noqa: E402

HEADERS = {"Authorization": "Bearer sk-lf-test", "langfuse-project-id": "proj1"}


class Fake:
    """Keeps what it is sent. damage(observation) changes what it gives back; status is its answer to a send."""
    def __init__(self, status=200, damage=None):
        self.seen, self.headers, self.status, self.damage = [], [], status, damage or (lambda o: o)

    def store(self, body):
        def val(v):
            k = v.WhichOneof("value")
            return [val(x) for x in v.array_value.values] if k == "array_value" else getattr(v, k)
        for rs in ExportTraceServiceRequest.FromString(body).resource_spans:
            for ss in rs.scope_spans:
                for s in ss.spans:
                    a = {x.key: val(x.value) for x in s.attributes}
                    u = json.loads(a.get("langfuse.observation.usage_details", "{}"))
                    self.seen.append({"id": s.span_id.hex(), "traceId": s.trace_id.hex(), "parentObservationId": s.parent_span_id.hex() or None,
                                      "name": a.get("gen_ai.tool.name", s.name), "type": a["langfuse.observation.type"].upper(), "input": a["langfuse.observation.input"],
                                      "output": a.get("langfuse.observation.output"), "level": a.get("langfuse.observation.level", "DEFAULT"),
                                      "userId": a["user.id"], "sessionId": a["session.id"], "version": a["langfuse.version"], "usageDetails": u,
                                      "costDetails": json.loads(a.get("langfuse.observation.cost_details", "{}")), "tags": a["langfuse.trace.tags"],
                                      "metadata": {k.rsplit(".", 1)[1]: v for k, v in a.items() if ".metadata." in k}})


@contextlib.contextmanager
def fake_langfuse(**kw):
    fake = Fake(**kw)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def answer(self, code, body, kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            fake.headers.append(dict(self.headers))
            if self.path != "/api/public/otel/v1/traces":
                return self.answer(404, b"{}")
            if fake.status == 200:
                fake.store(body)
            self.answer(fake.status, ExportTraceServiceResponse().SerializeToString(), "application/x-protobuf")

        def do_GET(self):
            u = urlparse(self.path)
            if u.path.endswith("/projects"):
                return self.answer(200, json.dumps({"data": [{"id": "proj1", "name": "test"}]}).encode())
            t = parse_qs(u.query)["traceId"][0]
            self.answer(200, json.dumps({"data": [fake.damage(dict(o)) for o in fake.seen if o["traceId"] == t]}).encode())

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield fake, {"url": f"http://127.0.0.1:{server.server_port}", "headers": HEADERS}
    finally:
        server.shutdown()


def recorded_agent(tracers, cassette):
    return new_traced_agent(tracers, cassette="a5_race_r1")


def job(j):
    return next(x for x in P.JOBS if x["id"] == j)


def test_everything_sent_comes_back_the_same():
    old, part1_trace.LOGS, args, sys.argv = part1_trace.LOGS, pathlib.Path(tempfile.mkdtemp()), sys.argv, ["x"]
    try:
        with fake_langfuse() as (fake, config), contextlib.redirect_stdout(None):
            assert P.main(config, recorded_agent, wait=0) == 0
            assert len(fake.seen) == 36                      # the six jobs' 34 spans, and 2 for "Any news on 4471?"
            assert P.main(config, recorded_agent, wait=0) == 0 and len(fake.seen) == 36        # a second run sends nothing twice
            sys.argv = ["x", "--proof"]
            assert P.main(config, recorded_agent) == 0 and len(fake.seen) == 36
            next(o for o in fake.seen if o["level"] == "ERROR")["output"] = "changed"
            assert P.main(config, recorded_agent) == 1
        rows = part1_trace.read("task2_runs.json")
    finally:
        part1_trace.LOGS, sys.argv = old, args
    assert len(rows) == 7 and not any(r["span_problems"] or r.get("differs_from_a5") for r in rows)
    assert rows[0]["conversation"] == rows[1]["conversation"] and len({r["conversation"] for r in rows}) == 6
    assert rows[1]["model_calls"] == 0 and len({r["trace_id"] for r in rows}) == 7


def test_every_span_has_the_labels():
    with fake_langfuse() as (fake, config):
        rows, _ = P.run_chat(job("J2"), config, recorded_agent)
    assert {(o["userId"], o["sessionId"], o["version"], tuple(o["tags"])) for o in fake.seen} == {
        ("PSHAH", rows[0]["conversation"], rows[0]["prompt_version"], ("A6", "task 2", "J2"))}
    assert [o["metadata"]["cost_usd"] for o in fake.seen if o["type"] == "AGENT"] == ["0.000000"]
    assert sum(o["level"] == "ERROR" for o in fake.seen) == 1           # the refused call
    h = {k.lower(): v for k, v in fake.headers[0].items()}
    assert h["authorization"] == "Bearer sk-lf-test" and h["langfuse-project-id"] == "proj1" and h["x-langfuse-ingestion-version"] == "4"


def test_a_changed_prompt_is_a_new_version():
    from traced_agent import prompt_version
    assert prompt_version("full", "Be careful.") == prompt_version("full", "Be careful.") != prompt_version("full", "Be quick.")


def test_a_key_in_a_span_is_never_sent():
    real, L.secrets = L.secrets, lambda: ["Priya Shah entered"]        # words that are in one of J2's tool results
    try:
        with fake_langfuse() as (fake, config):
            try:
                P.run_chat(job("J2"), config, recorded_agent)
                raise AssertionError("it did not complain")
            except SystemExit as e:
                assert "one of our keys" in str(e)
            assert not any("Priya Shah entered" in json.dumps(o) for o in fake.seen)
    finally:
        L.secrets = real


def test_a_refused_send_is_reported():
    with fake_langfuse(status=401) as (_, config):
        try:
            P.run_chat(job("J3"), config, recorded_agent)
            raise AssertionError("it did not complain")
        except SystemExit as e:
            assert "sent 0 of 4" in str(e)


def test_the_read_back_notices_damage():
    for name, damage in {"input": lambda o: o | {"input": None}, "output": lambda o: o | {"output": "other"},
                         "who": lambda o: o | {"userId": None}, "tokens in": lambda o: o | {"usageDetails": {}}}.items():
        with fake_langfuse(damage=damage) as (_, config), contextlib.redirect_stdout(None):
            rows, stored = P.run_chat(job("J3"), config, recorded_agent)
            back = P.read_back(L.Langfuse(config), rows, stored, wait=0)
        assert any(name in s["different"] for s in back[0]["spans"]), name


def test_both_kinds_of_langfuse_key():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / ".env"
        p.write_text("LANGFUSE_SECRET_KEY='sk-lf-1'\nLANGFUSE_PUBLIC_KEY=pk-lf-1\nLANGFUSE_BASE_URL=https://x/\n")
        assert L.settings(p)["headers"]["Authorization"].startswith("Basic ") and L.settings(p)["url"] == "https://x"
        p.write_text("LANGFUSE_SECRET_KEY=sk-lf-1\nLANGFUSE_PUBLIC_KEY=\"proj\"\nLANGFUSE_BASE_URL=https://x\n")
        assert L.settings(p)["headers"] == {"Authorization": "Bearer sk-lf-1", "langfuse-project-id": "proj"}


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)} passed")
