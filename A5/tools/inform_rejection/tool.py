"""inform_rejection: tell the financial controller and the purchase manager that a hold was rejected (write).

Input and output are described in tool.json next to this file.
Services: ap_inv_get (is the hold still open), usr_get (who the people are), ntf_send (the message)."""
import rejections
from ledgerline.agent.tools import ToolError, _ledgerline
from ledgerline.erp.engine import ServiceTimeout
from policy import INFORM_ON_REJECTION, ROLE_WORDS


def run(s, ap_no, hold_code, confirm=False):
    ap_no = ap_no.strip().upper()

    # 1. The hold is open and was rejected. The model cannot invent a rejection: it is read from the record.
    inv = _ledgerline(s, "ap_inv_get", ap_no=ap_no)
    if not any(h["hold_cd"] == hold_code and not h["released_on"] for h in inv["holds"]):
        raise ToolError(f"{ap_no} has no open {hold_code} hold.", "Use explain_hold to see the invoice's open holds.")
    rec = rejections.get(s.erp, ap_no, hold_code)
    if not rec:
        raise ToolError(f"The {hold_code} hold on {ap_no} was not rejected.",
                        "Use explain_hold: a rejected hold shows who rejected it. Inform nobody.")

    # 2. Who hears about it is fixed by policy, not chosen by the caller. Whoever rejected it already knows.
    people = []
    for uid in INFORM_ON_REJECTION:
        if uid not in (rec["by"], s.user_id):
            u = _ledgerline(s, "usr_get", user_id=uid)
            people.append({"user_id": uid, "name": u["name"], "role": ROLE_WORDS.get(u["role_cd"], u["role_cd"])})
    out = {"ok": True, "ap_no": ap_no, "hold_code": hold_code, "informed": people,
           "rejected_by": {"name": rec["name"], "role": rec["role"]}, "reason": rec["reason"]}
    todo = [p for p in people if p["user_id"] not in rec["informed"]]
    names = " and ".join(p["name"] for p in people)

    # 3. Never twice.
    if not todo:
        return {**out, "sent": False, "already_done": True,
                "next_step": f"{names} already informed. Nothing new was sent. Tell the user who rejected it and why."}

    # 4. Preview unless confirmed.
    if not confirm:
        return {**out, "sent": False, "already_done": False, "preview": True,
                "next_step": f"Nothing has been sent. Call again with confirm=true to inform {names}."}

    # 5. Send, and record each person as soon as they are told. If the reply is lost the message may or may not have
    # gone: Ledgerline has no service to look, so it is not sent again and the caller is told.
    unsure = []
    for p in todo:
        try:
            _ledgerline(s, "ntf_send", channel="EMAIL", recipient=INFORM_ON_REJECTION[p["user_id"]],
                        msg=rejections.words(rec) + ". The invoice stays on hold.")
        except ServiceTimeout:
            unsure.append(p["name"])
        rec["informed"].append(p["user_id"])
        rejections.save(s.erp, rec)
    if unsure:
        return {**out, "sent": True, "already_done": False, "unconfirmed": unsure,
                "next_step": f"Ledgerline did not confirm the message to {' and '.join(unsure)}. Tell the user to check with them."}
    return {**out, "sent": True, "already_done": False,
            "next_step": f"{names} informed. Tell the user which hold was rejected, by whom and why."}
