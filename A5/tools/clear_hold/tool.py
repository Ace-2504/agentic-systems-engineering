"""clear_hold: the whole clear_hold workflow as one tool (write). The model picks when; the code does how.

Input and output are described in tool.json next to this file.
The arguments are the fields that the workflow's read step would have taken from the message, so that step is skipped
and no model is called in here. Everything after it is the same code: the gates, the referrals, the saved run."""
import pathlib

from a5_setup import load_tools
from ledgerline.agent.tools import ToolError
from ledgerline.toolbox import Toolbox
from workflow import HINT_TO_CODE, RUNS, Workflow, waiting_runs


def _find(tb, invoice_no, supplier):
    return tb.call("explain_hold", {"invoice_no": invoice_no} | ({"supplier": supplier} if supplier else {}))


def _already_waiting(tb, folder, invoice_no, supplier, hold):
    """A saved run that already watches every hold asked for, or None. One run per invoice, whoever started it."""
    waiting = waiting_runs(folder)
    found = _find(tb, invoice_no, supplier) if waiting else {}
    open_holds = {h["code"] for h in found.get("holds") or []}
    asked = {HINT_TO_CODE[hold]} if hold else open_holds
    return next((r for r in waiting if found.get("ap_no") and r["facts"].get("ap_no") == found["ap_no"]
                 and asked <= {x["hold"] for x in r["facts"]["referrals"]}), None)


def run(s, invoice_no, supplier=None, hold=None, confirm=False):
    tb = Toolbox(s.erp, s.user_id, names=load_tools())                  # the workflow's three tools, in the user's session
    folder = pathlib.Path(getattr(s.erp, "runs_dir", RUNS))             # each sandbox has its own folder (a5_setup.py)

    # 1. Preview unless confirmed.
    if not confirm:
        out = _find(tb, invoice_no, supplier)
        if not out.get("ok"):
            raise ToolError(out["error"], out.get("next_step", ""), out.get("ledgerline_code"))
        if out.get("matches"):
            return {"ok": True, "preview": True, "next_step": out["next_step"]}
        return {"ok": True, "preview": True, "ap_no": out["ap_no"], "status": out["status"], "holds": out["holds"],
                "next_step": "Nothing has been sent. Call again with confirm=true to run the workflow."}

    # 2. Run it, or look again at the run that already watches this invoice.
    wf, old = Workflow(), _already_waiting(tb, folder, invoice_no, supplier, hold)
    if old:
        old["tell"] = "in chat"                                         # she reads the answer now: no e-mail as well
        r = wf.resume(old, tb, folder)
    else:
        r = wf.go(wf.start_with(f"(clear_hold) {invoice_no}", "tool", invoice_no, supplier, hold), tb, folder)

    f = r["facts"]                    # no run ID in the answer: the model has no use for it, and the AP number finds the run
    out = {"ok": r["status"] != "failed", "status": r["status"], "ap_no": f.get("ap_no"),
           "sent": [{"hold": x["hold"], "to": x["name"], "already_done": x["already_done"]} for x in f.get("referrals") or []],
           "already_running": bool(old), "reply": r["reply"]}
    if not out["ok"]:
        return {**out, "error": r["steps"][-1]["note"], "next_step": "Tell the user. The same request is safe to repeat later."}
    return {**out, "next_step": "Give the user the reply as it is."}
