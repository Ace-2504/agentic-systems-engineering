"""refer_hold: send one hold on a supplier invoice to a person allowed to release it (write).

Input and output are described in tool.json next to this file.
Services: ap_inv_get (is the hold open, who entered the invoice), usr_get (who the person is),
po_pending_appr (is it already in their inbox), ap_hold_refer (send it)."""
import rejections
from ledgerline.agent.tools import ToolError, _ledgerline
from ledgerline.erp.engine import ServiceTimeout
from policy import ROLE_WORDS


def in_inbox(s, ap_no, user_id):
    """Is a referral for this invoice already waiting in this person's inbox?
    Ledgerline's inbox shows the invoice number but not the hold code (see WORKFLOW.md, known limits)."""
    rows = _ledgerline(s, "po_pending_appr", approver=user_id)["rows"]
    return any(r["doc_type"] == "APHLD" and r["doc_no"] == ap_no for r in rows)


def run(s, ap_no, hold_code, refer_to, note="", confirm=False):
    ap_no, refer_to = ap_no.strip().upper(), refer_to.strip().upper()

    # 1. The invoice and the hold, read fresh from Ledgerline.
    try:
        inv = _ledgerline(s, "ap_inv_get", ap_no=ap_no)
    except ToolError as e:
        if e.code == "ERR-AP-0001":
            raise ToolError(f"No invoice {ap_no} in Ledgerline.", "Check the AP number with explain_hold.", e.code)
        raise
    if not any(h["hold_cd"] == hold_code and not h["released_on"] for h in inv["holds"]):
        raise ToolError(f"{ap_no} has no open {hold_code} hold.",
                        "Use explain_hold to see the invoice's open holds; a released hold needs nothing.")

    refused = [h["hold_cd"] for h in inv["holds"] if not h["released_on"] and rejections.get(s.erp, ap_no, h["hold_cd"])]
    if refused:
        raise ToolError(f"The {refused[0]} hold on {ap_no} was rejected, so no hold on it may be sent.",
                        "Use inform_rejection, then tell the user who rejected it and why.")

    # 2. The person.
    try:
        u = _ledgerline(s, "usr_get", user_id=refer_to)
    except ToolError:
        raise ToolError(f"No Ledgerline user {refer_to}.", "Use explain_hold to see who may release this hold.")
    person = {"user_id": refer_to, "name": u["name"], "role": ROLE_WORDS.get(u["role_cd"], u["role_cd"])}

    # 3. Separation of duties: Ledgerline does not check this, so the tool does.
    if refer_to in (inv["entered_by"], s.user_id):
        raise ToolError(f"{u['name']} entered this invoice (or is asking), so must not release a hold on it.",
                        "Send it to the next person allowed to release it; explain_hold lists them.")

    out = {"ok": True, "ap_no": ap_no, "hold_code": hold_code, "referred_to": person}

    # 4. Never twice: already waiting in that person's inbox?
    if in_inbox(s, ap_no, refer_to):
        return {**out, "sent": False, "already_done": True,
                "next_step": f"Already waiting for {u['name']}. Nothing new was sent; check later with explain_hold."}

    # 5. Preview unless confirmed.
    if not confirm:
        return {**out, "sent": False, "already_done": False, "preview": True,
                "next_step": f"Nothing has been sent. Call again with confirm=true to send the {hold_code} hold "
                             f"to {u['name']}."}

    # 6. Send. A lost reply is never resent blindly: the inbox says whether it arrived.
    try:
        _ledgerline(s, "ap_hold_refer", ap_no=ap_no, hold_cd=hold_code, refer_to=refer_to, note=note or "")
    except ServiceTimeout:
        if not in_inbox(s, ap_no, refer_to):
            raise ToolError("Ledgerline timed out and the hold was not sent.", "Call again with the same arguments.",
                            "TIMEOUT")
    except ToolError as e:
        if e.code == "ERR-AP-0306":
            raise ToolError(f"{u['name']} is not allowed to release {hold_code}.",
                            "Use explain_hold to see who may release this hold.", e.code)
        raise
    return {**out, "sent": True, "already_done": False,
            "next_step": f"Waiting for {u['name']} to release it in Ledgerline. Check later with explain_hold."}
