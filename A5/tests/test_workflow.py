"""Tests for the clear_hold workflow and the scheduler. Run with `python tests/test_workflow.py` or pytest.

The read step's model is replaced here by a test double (ReadAs) that returns fixed fields, so these tests check
the workflow's own code: the gates, the referrals, waiting, resuming, escalation and the sweep. The real model is
used by part1_demo.py."""
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from a5_setup import new_erp, sandbox                       # noqa: E402
from scheduler import tick                                   # noqa: E402
from workflow import Workflow, load                          # noqa: E402

INV = "AP/2026/03390"           # Voltway Cells' 4471: H-QTY and H-PRC open, entered by Priya


class ReadAs:
    """Test double for the model: always reads the message as these fields."""
    def __init__(self, **fields):
        self.fields = {"wants_clear": True, "invoice_no": None, "supplier": None, "hold_hint": None} | fields

    def chat(self, messages, **kw):
        return type("R", (), {"content": json.dumps(self.fields), "tokens_in": 0, "tokens_out": 0, "seconds": 0.0})()


def fresh():
    folder = pathlib.Path(tempfile.mkdtemp())
    erp, tb = sandbox()
    return erp, tb, folder


def pending(erp, ap_no=INV):
    return erp.q("SELECT approver, comment FROM approval WHERE doc_type='APHLD' AND doc_no=? AND status='PENDING' "
                 "ORDER BY appr_id", ap_no)


def ask(tb, folder, text, **fields):
    wf = Workflow(llm=ReadAs(**fields))
    return wf.go(wf.start(text), tb, folder)


def release(erp, user, hold, ap_no=INV):
    out = erp.session(user).call("ap_hold_release", ap_no=ap_no, hold_cd=hold, reason="checked")
    assert out["rc"] == "S", out


def test_waits_with_both_holds_sent_and_saved():
    erp, tb, folder = fresh()
    run = ask(tb, folder, "Get Voltway Cells' 4471 cleared", invoice_no="4471", supplier="Voltway Cells")
    assert run["status"] == "waiting", run["reply"]
    assert pending(erp) == [{"approver": "GPAWAR", "comment": "H-QTY"}, {"approver": "DOKAFOR", "comment": "H-PRC"}]
    assert (folder / f"{run['id']}.json").exists() and run["saved_bytes"] > 0
    assert "12th Nov" in run["reply"] and "13th Nov" in run["reply"]


def test_twice_creates_nothing_twice():
    erp, tb, folder = fresh()
    for _ in range(2):
        run = ask(tb, folder, "Get Voltway Cells' 4471 cleared", invoice_no="4471", supplier="Voltway Cells")
    assert len(pending(erp)) == 2, "one referral per hold, not four"
    assert all(r["already_done"] for r in run["facts"]["referrals"])


def test_resume_after_release_finishes():
    erp, tb, folder = fresh()
    run = ask(tb, folder, "clear it", invoice_no="4471", supplier="Voltway Cells")
    release(erp, "GPAWAR", "H-QTY")
    run = Workflow().resume(load(run["id"], folder), tb, folder)
    assert run["status"] == "waiting" and "price" in run["reply"] and "quantity" not in run["reply"]
    release(erp, "DOKAFOR", "H-PRC")
    run = Workflow().resume(load(run["id"], folder), tb, folder)
    assert run["status"] == "done" and "clear to pay" in run["reply"], run["reply"]
    assert run["model_calls"] == 1, "resuming never calls the model again"


def test_two_suppliers_asks_which():
    _, tb, folder = fresh()
    run = ask(tb, folder, "clear 4471", invoice_no="4471")
    assert run["status"] == "stopped" and "Voltway Paints" in run["reply"]


def test_no_such_invoice():
    _, tb, folder = fresh()
    run = ask(tb, folder, "clear 447", invoice_no="447")
    assert run["status"] == "stopped" and "No invoice numbered 447" in run["reply"]


def test_question_sends_nothing():
    erp, tb, folder = fresh()
    run = ask(tb, folder, "Who can release the holds on Voltway Cells' 4471?", wants_clear=False, invoice_no="4471",
              supplier="Voltway Cells")
    assert run["status"] == "done" and "Daniel Okafor" in run["reply"] and "Nothing was sent" in run["reply"]
    assert pending(erp) == []


def test_not_on_hold():
    erp, tb, folder = fresh()
    run = ask(tb, folder, "clear invoice 3815", invoice_no="AP/2026/03301")
    assert run["status"] == "stopped" and "paid" in run["reply"]
    assert pending(erp, "AP/2026/03301") == []


def test_one_named_hold_only():
    erp, tb, folder = fresh()
    run = ask(tb, folder, "push the price hold on Voltway Cells' 4471", invoice_no="4471", supplier="Voltway Cells",
              hold_hint="price")
    assert run["status"] == "waiting"
    assert pending(erp) == [{"approver": "DOKAFOR", "comment": "H-PRC"}]


def test_never_to_the_person_who_entered_it():
    erp, tb, folder = fresh()          # Pennine's receipt hold: the policy lists Priya first, but she entered it
    run = ask(tb, folder, "clear Pennine's SV/0912", invoice_no="SV/0912", supplier="Pennine")
    assert run["status"] == "waiting"
    assert pending(erp, "AP/2026/03374") == [{"approver": "VNAIR", "comment": "H-GRN"}]
    assert "paid late" in run["reply"], "its cut-off has passed"


def test_escalates_once_after_one_working_day():
    erp, tb, folder = fresh()
    ask(tb, folder, "clear it", invoice_no="4471", supplier="Voltway Cells", hold_hint="quantity")
    erp.advance(hours=3)
    assert tick(tb, folder)["escalated"] == [], "not yet: less than a working day"
    erp.advance(days=1)
    report = tick(tb, folder)
    assert [e["ap_no"] for e in report["escalated"]] == [INV], report["escalated"]
    tick(tb, folder)
    assert pending(erp) == [{"approver": "GPAWAR", "comment": "H-QTY"}, {"approver": "VNAIR", "comment": "H-QTY"}]


def test_monday_sweep_once_and_no_double_runs():
    erp, tb, folder = fresh()          # the sandbox clock starts on Monday 26th Oct, 9:00
    ask(tb, folder, "clear it", invoice_no="4471", supplier="Voltway Cells")       # Priya got there first
    report = tick(tb, folder)
    assert report["skipped"] == [INV], "Priya's run already watches 4471"
    assert [s["ap_no"] for s in report["swept"]] == ["AP/2026/03374"]
    assert tick(tb, folder)["swept"] == [], "one sweep a week"
    assert len(pending(erp)) == 2 and len(pending(erp, "AP/2026/03374")) == 1


def test_lock_stops_a_second_tick():
    _, tb, folder = fresh()
    (folder / "tick.lock").write_text("123")
    assert "busy" in tick(tb, folder)


if __name__ == "__main__":
    tests = [(n, f) for n, f in dict(globals()).items() if n.startswith("test_")]
    for n, f in tests:
        f()
        print("ok  ", n)
    print(f"{len(tests)} passed")
