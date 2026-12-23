"""Tests for block 1, the read step, with the real model (a5_setup.MODEL). Run with `python tests/test_read_step.py`.

The first run calls the free model and records each reply in cassettes/a5_workflow.jsonl; later runs replay the
recording, so they need no key and give the same result. Each case is one way Priya might ask."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from a5_setup import sandbox                                 # noqa: E402
from workflow import Workflow                                # noqa: E402

CASES = [
    ("Get Voltway Cells' invoice 4471 cleared",
     {"wants_clear": True, "invoice_no": "4471", "supplier": "Voltway Cells", "hold_hint": None}),
    ("Who can release the price hold on Voltway Cells' 4471?",
     {"wants_clear": False, "invoice_no": "4471", "supplier": "Voltway Cells", "hold_hint": "price"}),
    ("Pennine's SV/0912 is stuck, push it",
     {"wants_clear": True, "invoice_no": "SV/0912", "supplier": "Pennine", "hold_hint": None}),
    ("Please chase the quantity hold on AP/2026/03390",
     {"wants_clear": True, "invoice_no": "AP/2026/03390", "supplier": None, "hold_hint": "quantity"}),
    ("clear invoice 4471",
     {"wants_clear": True, "invoice_no": "4471", "supplier": None, "hold_hint": None}),
    ("Why is something on hold?",
     {"wants_clear": False, "invoice_no": None, "supplier": None, "hold_hint": None}),
]


def read(text):
    """Run only block 1 and return the fields it found."""
    _, tb = sandbox()
    wf = Workflow()
    run = wf.start(text)
    wf._step(run, tb)
    f = run["facts"]
    return {k: f.get(k) for k in ("wants_clear", "invoice_no", "supplier", "hold_hint")}, run


def same(got, want):
    norm = lambda v: v.lower().replace("’", "'").strip() if isinstance(v, str) else v
    return all(norm(got[k]) == norm(want[k]) or (k == "supplier" and want[k] and got[k] and
               norm(want[k]) in norm(got[k])) for k in want)


def test_read_step():
    wrong = []
    for text, want in CASES:
        got, run = read(text)
        ok = same(got, want)
        print(("ok  " if ok else "WRONG"), repr(text), "->", got)
        if not ok:
            wrong.append((text, want, got))
    assert not wrong, f"{len(wrong)} of {len(CASES)} read wrongly: {wrong}"


def test_no_number_stops_and_asks():
    _, run = read("Why is something on hold?")
    assert run["status"] == "stopped" and "Which invoice" in run["reply"]


if __name__ == "__main__":
    test_read_step()
    print("ok   test_read_step")
    test_no_number_stops_and_asks()
    print("ok   test_no_number_stops_and_asks")
    print("2 passed")
