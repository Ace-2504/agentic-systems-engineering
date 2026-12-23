"""Tests for the rejection case: an approver rejects a hold. Covers the record (rejections.py), the inform_rejection tool, the
workflow, the scheduler and the agent's harness. Run with `python tests/test_rejection.py` or pytest."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import jsonschema                                            # noqa: E402

import rejections                                            # noqa: E402
from ledgerline.agent.tools import ToolError                 # noqa: E402
from ledgerline.course.l4 import lint_tool                   # noqa: E402
from ledgerline.toolbox import SPECS                         # noqa: E402
from scheduler import tick                                   # noqa: E402
from test_agent import CLEAR, agent_with                     # noqa: E402
from test_workflow import INV, ask, fresh, pending, release  # noqa: E402

WHY = "We never agreed the new price"
VIKRAM, DANIEL = "vikram.nair@northbridgecycles.example", "daniel.okafor@northbridgecycles.example"


def mails(erp):
    """Who was told about a rejection (Ledgerline's own 'awaiting you' e-mails are left out)."""
    return [r["recipient"] for r in erp.q("SELECT recipient FROM ntf_queue WHERE body LIKE '%was rejected by%' AND recipient NOT LIKE 'priya.%' ORDER BY id")]


def released(erp):
    return erp.q("SELECT hold_cd FROM ap_hold_log WHERE ap_no=? AND released_on IS NOT NULL", INV)


def sent():
    erp, tb, folder = fresh()
    return erp, tb, folder, ask(tb, folder, "Get Voltway Cells' 4471 cleared", invoice_no="4471", supplier="Voltway Cells")


def refused(fn, *a):
    try:
        fn(*a)
    except ToolError as e:
        return e.what
    raise AssertionError("should have been refused")


def test_tool_is_well_formed():
    fresh()
    assert lint_tool("inform_rejection") == []


def test_addresses_match_ledgerline():
    erp, _, _ = fresh()
    from policy import INFORM_ON_REJECTION
    for uid, mail in INFORM_ON_REJECTION.items():
        assert erp.user(uid)["email"] == mail


def test_who_may_reject():
    erp, tb, folder, _ = sent()
    assert "needs a reason" in refused(rejections.reject, erp.session("DOKAFOR"), INV, "H-PRC", "  ")
    assert "may not decide" in refused(rejections.reject, erp.session("PSHAH"), INV, "H-PRC", WHY)
    assert "may not decide" in refused(rejections.reject, erp.session("GPAWAR"), INV, "H-PRC", WHY)
    assert "was not sent to" in refused(rejections.reject, erp.session("VNAIR"), INV, "H-PRC", WHY)
    assert "no open" in refused(rejections.reject, erp.session("DOKAFOR"), INV, "H-DUP", WHY)
    first = rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    assert rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", "another reason") == first


def test_daniel_rejects_vikram_and_priya_are_informed():
    erp, tb, folder, run = sent()
    rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    erp.advance(hours=1)
    rep = tick(tb, folder)
    assert [f["status"] for f in rep["finished"]] == ["stopped"]
    reply = rep["finished"][0]["reply"]
    assert "price hold was rejected by Daniel Okafor (purchase manager)" in reply and WHY in reply
    assert "Vikram Nair (financial controller) has been informed" in reply
    assert mails(erp) == [VIKRAM], "Daniel rejected it himself, so he is not told"
    assert released(erp) == [] and len(pending(erp)) == 2


def test_ganesh_rejects_both_managers_are_informed():
    erp, tb, folder, run = sent()
    rejections.reject(erp.session("GPAWAR"), INV, "H-QTY", "300 packs never arrived")
    rep = tick(tb, folder)
    assert mails(erp) == [VIKRAM, DANIEL]
    assert "Vikram Nair (financial controller) and Daniel Okafor (purchase manager) have been informed" in rep["finished"][0]["reply"]


def test_vikram_rejects_after_escalation():
    erp, tb, folder, run = sent()
    erp.advance(hours=25)
    assert tick(tb, folder)["escalated"]
    rejections.reject(erp.session("VNAIR"), INV, "H-QTY", "Ask for a credit note")
    tick(tb, folder)
    assert mails(erp) == [DANIEL]


def test_one_released_one_rejected():
    erp, tb, folder, run = sent()
    release(erp, "GPAWAR", "H-QTY")
    rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    rep = tick(tb, folder)
    assert rep["finished"][0]["status"] == "stopped" and mails(erp) == [VIKRAM]


def test_both_rejected():
    erp, tb, folder, run = sent()
    rejections.reject(erp.session("GPAWAR"), INV, "H-QTY", "short")
    rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    reply = tick(tb, folder)["finished"][0]["reply"]
    assert "quantity hold was rejected" in reply and "price hold was rejected" in reply
    assert mails(erp) == [VIKRAM, DANIEL, VIKRAM]


def test_nothing_twice_and_never_sent_round_again():
    erp, tb, folder, run = sent()
    rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    for _ in range(3):
        tick(tb, folder)
        erp.advance(hours=1)
    again = ask(tb, folder, "clear it", invoice_no="4471", supplier="Voltway Cells")
    assert again["status"] == "stopped" and "rejected by Daniel Okafor" in again["reply"]
    erp.advance(days=7)                                        # the next Monday sweep meets it too
    tick(tb, folder)
    assert mails(erp) == [VIKRAM] and len(pending(erp)) == 2
    out = tb.call("refer_hold", {"ap_no": INV, "hold_code": "H-PRC", "refer_to": "VNAIR", "confirm": True})
    assert not out["ok"] and "was rejected" in out["error"]


def test_released_after_all():
    erp, tb, folder, run = sent()
    rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    release(erp, "DOKAFOR", "H-PRC")                           # he changes his mind before the next tick
    release(erp, "GPAWAR", "H-QTY")
    rep = tick(tb, folder)
    assert rep["finished"][0]["status"] == "done" and mails(erp) == []


def test_ledgerline_busy_then_lost_reply():
    erp, tb, folder, run = sent()
    rejections.reject(erp.session("GPAWAR"), INV, "H-QTY", "short")
    erp.inject("ntf_send", "error_before", 2)               # busy twice: the workflow retries once in a tick
    assert tick(tb, folder)["finished"] == [] and mails(erp) == [], "refused as busy: the run waits and tries again"
    erp.inject("ntf_send", "timeout_after_commit", 1)
    tick(tb, folder)
    assert mails(erp) == [VIKRAM, DANIEL], "the lost reply is not sent again"


def test_question_names_the_rejection():
    erp, tb, folder, run = sent()
    rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    q = ask(tb, folder, "who has 4471?", invoice_no="4471", supplier="Voltway Cells", wants_clear=False)
    assert "rejected by Daniel Okafor" in q["reply"] and mails(erp) == []


def test_tool_refuses_an_invented_rejection_and_previews():
    erp, tb, folder, run = sent()
    schema = jsonschema.Draft202012Validator(SPECS["inform_rejection"].spec["output_schema"])
    args = {"ap_no": INV, "hold_code": "H-PRC"}
    out = tb.call("inform_rejection", args | {"confirm": True})
    assert not out["ok"] and "was not rejected" in out["error"] and mails(erp) == []
    rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    shown = tb.call("inform_rejection", args)
    assert shown["preview"] and mails(erp) == []
    done, twice = tb.call("inform_rejection", args | {"confirm": True}), tb.call("inform_rejection", args | {"confirm": True})
    assert done["sent"] and twice["already_done"] and mails(erp) == [VIKRAM]
    for o in (out, shown, done, twice):
        assert not list(schema.iter_errors(o))
    held = tb.call("explain_hold", {"invoice_no": INV})
    assert not list(jsonschema.Draft202012Validator(SPECS["explain_hold"].spec["output_schema"]).iter_errors(held))
    assert [h.get("rejected", {}).get("by") for h in held["holds"]] == [None, "Daniel Okafor"]


def test_agent_resumes_on_a_rejection():
    a, erp, s = agent_with(CLEAR + [[("inform_rejection", {"ap_no": INV, "hold_code": "H-PRC", "confirm": True})],
                                    "Daniel rejected the price hold. Vikram has been informed."])
    a.respond("Get Voltway Cells' invoice 4471 cleared")
    rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    turn = a.respond("Any news on 4471?")
    assert "rejected by Daniel Okafor" in turn["steps"][0]["note"] and WHY in a.messages[-4]["content"]
    assert a.waiting is None and turn["end"] == "answered" and mails(erp) == [VIKRAM]


def test_agent_cannot_send_a_rejected_hold_round_again():
    a, erp, s = agent_with(CLEAR + [[("refer_hold", {"ap_no": INV, "hold_code": "H-PRC", "refer_to": "VNAIR", "confirm": True})], "ok"])
    a.respond("Get Voltway Cells' invoice 4471 cleared")
    rejections.reject(erp.session("DOKAFOR"), INV, "H-PRC", WHY)
    a.respond("Try Vikram instead")
    assert len(pending(erp)) == 2


if __name__ == "__main__":
    tests = [(n, f) for n, f in dict(globals()).items() if n.startswith("test_")]
    for n, f in tests:
        f()
        print("ok  ", n)
    print(f"{len(tests)} passed")
