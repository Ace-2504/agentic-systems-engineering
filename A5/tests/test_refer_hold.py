"""Tests for refer_hold. Plain asserts: run with `python tests/test_refer_hold.py` or with pytest.
Each test gets a fresh Ledgerline (fin_payables + my capstone's records), as Priya Shah (PSHAH)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import jsonschema                                            # noqa: E402

from a5_setup import load_tools, new_erp, USER               # noqa: E402
from ledgerline.course.l4 import lint_tool                   # noqa: E402
from ledgerline.toolbox import SPECS, Toolbox                # noqa: E402

load_tools()
NAME = "refer_hold"
OUT = jsonschema.Draft202012Validator(SPECS[NAME].spec["output_schema"])
INV = "AP/2026/03390"          # Voltway Cells' 4471: H-QTY and H-PRC open


def call(args, erp=None, user=USER):
    erp = erp or new_erp()
    out = Toolbox(erp, user, names=[NAME]).call(NAME, args)
    assert not list(OUT.iter_errors(out)), f"output schema broken: {[e.message for e in OUT.iter_errors(out)]}"
    return out, erp


def pending(erp, ap_no=INV):
    return erp.q("SELECT approver, comment FROM approval WHERE doc_type='APHLD' AND doc_no=? AND status='PENDING'", ap_no)


def failed(out, code=None):
    assert out["ok"] is False and out["error"] and out["next_step"]
    if code is not None:
        assert out["ledgerline_code"] == code, out


def test_lint_clean():
    assert lint_tool(NAME) == [], lint_tool(NAME)


def test_preview_sends_nothing():
    out, erp = call({"ap_no": INV, "hold_code": "H-PRC", "refer_to": "DOKAFOR"})
    assert out["ok"] and out["preview"] and not out["sent"]
    assert out["referred_to"] == {"user_id": "DOKAFOR", "name": "Daniel Okafor", "role": "purchase manager"}
    assert pending(erp) == []


def test_confirm_sends_once():
    out, erp = call({"ap_no": INV, "hold_code": "H-PRC", "refer_to": "DOKAFOR", "note": "new price", "confirm": True})
    assert out["ok"] and out["sent"] and not out["already_done"]
    assert pending(erp) == [{"approver": "DOKAFOR", "comment": "H-PRC"}]


def test_second_call_sends_nothing():
    args = {"ap_no": INV, "hold_code": "H-PRC", "refer_to": "DOKAFOR", "confirm": True}
    _, erp = call(args)
    out, _ = call(args, erp)
    assert out["ok"] and out["already_done"] and not out["sent"]
    assert len(pending(erp)) == 1, "Ledgerline's own service would have made two"


def test_lost_reply_is_not_resent():
    erp = new_erp()
    erp.inject("ap_hold_refer", "timeout_after_commit")      # saved in Ledgerline, but the reply is lost
    out, _ = call({"ap_no": INV, "hold_code": "H-QTY", "refer_to": "GPAWAR", "confirm": True}, erp)
    assert out["ok"] and out["sent"]
    assert len(pending(erp)) == 1


def test_busy_before_write_is_safe_to_repeat():
    erp = new_erp()
    erp.inject("ap_hold_refer", "error_before")              # refused before anything was saved
    out, _ = call({"ap_no": INV, "hold_code": "H-QTY", "refer_to": "GPAWAR", "confirm": True}, erp)
    failed(out, "ERR-SYS-0503")
    assert pending(erp) == []
    out, _ = call({"ap_no": INV, "hold_code": "H-QTY", "refer_to": "GPAWAR", "confirm": True}, erp)
    assert out["sent"] and len(pending(erp)) == 1


def test_person_not_allowed():
    out, erp = call({"ap_no": INV, "hold_code": "H-PRC", "refer_to": "ECLARKE", "confirm": True})
    failed(out, "ERR-AP-0306")
    assert pending(erp) == []


def test_not_to_the_person_who_entered_it():
    out, erp = call({"ap_no": "AP/2026/03374", "hold_code": "H-GRN", "refer_to": "PSHAH", "confirm": True})
    failed(out, "")
    assert pending(erp, "AP/2026/03374") == []


def test_hold_not_open():
    out, _ = call({"ap_no": INV, "hold_code": "H-GRN", "refer_to": "VNAIR", "confirm": True})
    failed(out, "")


def test_no_such_invoice():
    out, _ = call({"ap_no": "AP/2026/99999", "hold_code": "H-PRC", "refer_to": "DOKAFOR"})
    failed(out, "ERR-AP-0001")


def test_no_such_user():
    out, _ = call({"ap_no": INV, "hold_code": "H-PRC", "refer_to": "NOBODY"})
    failed(out)


def test_bad_hold_code_refused_at_the_door():
    out, erp = call({"ap_no": INV, "hold_code": "PRICE", "refer_to": "DOKAFOR", "confirm": True})
    failed(out)
    assert not any(c.svc == "ap_hold_refer" for c in erp.calls)


if __name__ == "__main__":
    tests = [(n, f) for n, f in dict(globals()).items() if n.startswith("test_")]
    for n, f in tests:
        f()
        print("ok  ", n)
    print(f"{len(tests)} passed")
