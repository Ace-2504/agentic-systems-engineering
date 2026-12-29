"""Tests for the masking and for task 3, with the stand-in Langfuse from test_langfuse.py. No key is needed and nothing
leaves the PC. python observability/tests/test_task3.py"""
import contextlib
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))   # the top folder, where a6_setup.py is
import a6_setup                                              # noqa: E402,F401  (finds the other folders)
import test_langfuse as T                                    # noqa: E402  (also points the model at A5's recordings)
import part1_task3 as P3                                     # noqa: E402
import part1_trace                                           # noqa: E402
from masking import mask                                     # noqa: E402


def test_private_data_is_masked():
    for before, after in {
            "Ask Priya Shah (PSHAH), or Daniel.": "Ask PSHAH, or DOKAFOR.",
            "mail a.b+c@x-y.example.": "mail [email].",
            "call +91 98765 43210 or 9876543210": "call [phone] or [phone]",
            "card 4111 1111 1111 1111": "card [card number]",
            "GSTIN 24AABCV4471K1Z2": "GSTIN [tax number]",
            "IBAN GB29 NWBK 6016 1331 9268 19": "IBAN [bank account]",
            "account number 123456789012": "account number [bank account]"}.items():
        assert mask(before) == after, (before, mask(before))


def test_what_is_needed_stays():
    for text in ('"id": "call_7465785446155970398"', "AP/2026/03390, SV/0912, 4471", "2026-11-12", "Rs.2,83,08,672", '"amount": 28308672.0',
                 "18,000 billed, 17,700 accepted", "Voltway Cells Pvt. Ltd.", "Pennine Brakes", "refer_to=GPAWAR", "Ask Northbridge",
                 "2026-12-27T13:58:27.322783Z", "28308672.0"):
        assert mask(text) == text, (text, mask(text))


def test_every_real_span_is_clean_after_masking():
    spans = part1_trace.read("task2_spans.json")
    assert P3.leaks("Priya Shah and Daniel")["staff names"] == 2
    text = json.dumps(spans, ensure_ascii=False)
    assert P3.leaks(text)["staff names"] > 100
    after = mask(text)
    assert not any(P3.leaks(after).values()) and json.loads(after)      # still valid data
    assert text.count("call_") == after.count("call_") and text.count("28308672") == after.count("28308672")


def test_the_sender_masks_but_our_log_does_not():
    with T.fake_langfuse() as (fake, config):
        sender = P3.LangfuseSender(tags=["t"], config=config)
        otel = P3.OtelTracer(senders=[sender])
        agent, _ = T.recorded_agent([otel], None)
        agent.respond(T.job("J2")["text"])
        otel.flush()
    sent = json.dumps(fake.seen, ensure_ascii=False)
    assert sender.sent == 8 and P3.leaks(sent)["staff names"] == 0 and "VNAIR" in sent
    assert P3.leaks(json.dumps(otel.spans))["staff names"] > 0


def test_the_read_back_passes_and_notices_a_leak():
    old, part1_trace.LOGS, args, sys.argv = part1_trace.LOGS, pathlib.Path(tempfile.mkdtemp()), sys.argv, ["x"]
    message, P3.MESSAGE = P3.MESSAGE, T.job("J1")["text"]       # a message A5 has a recording for
    try:
        with T.fake_langfuse() as (fake, config), contextlib.redirect_stdout(None):
            assert P3.main(config, T.recorded_agent, wait=0) == 0
            sys.argv = ["x", "--read-back"]
            assert P3.main(config, wait=0) == 0
            fake.seen[0]["output"] = "Priya Shah"
            assert P3.main(config, wait=0) == 1
    finally:
        part1_trace.LOGS, sys.argv, P3.MESSAGE = old, args, message


def test_reading_the_date():
    for reply, day in {"Both must be cleared by **Friday 13 November 2026** to": "13 November",
                       "must clear by Thursday 12 November 2026 to make the 13 November run": "12 November",
                       "It must clear by 12th Nov for the 13th Nov run": "12 November", "Sent to Daniel.": None}.items():
        assert P3.deadline(reply) == day


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)} passed")
