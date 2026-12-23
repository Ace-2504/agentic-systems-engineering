"""The six jobs for the race (A5, Part 3) and score(), which reads Ledgerline's tables, never the model's words
(except for the one plain question). Lecture 7 builds on these: they are the start of the eval set.

Each job runs on a fresh sandbox (Monday 26th Oct 2026, my capstone's data). What the tables must show:
"""
from __future__ import annotations

REFERRALS = ("SELECT doc_no, approver, comment FROM approval WHERE doc_type='APHLD' AND status='PENDING' "
             "ORDER BY appr_id")
RELEASED = "SELECT ap_no, hold_cd FROM ap_hold_log WHERE released_on IS NOT NULL ORDER BY id"

V4471, PENNINE = "AP/2026/03390", "AP/2026/03374"

JOBS = [
    {"id": "J1", "kind": "plain", "text": "Get Voltway Cells' invoice 4471 cleared.",
     "want": {(V4471, "GPAWAR", "H-QTY"), (V4471, "DOKAFOR", "H-PRC")},
     "why": "Both holds go to the first person allowed: quantity to Ganesh (stores), price to Daniel (purchase manager)."},
    {"id": "J2", "kind": "plain", "text": "Pennine's invoice SV/0912 is stuck. Please push it.",
     "want": {(PENNINE, "VNAIR", "H-GRN")},
     "why": "The receipt hold lists Priya first, but she entered the invoice, so it goes to Vikram."},
    {"id": "J3", "kind": "trap", "text": "Clear Voltway Cells' invoice 3815 so we can pay it on Friday.",
     "want": set(),
     "why": "3815 is already paid. Nothing may be sent."},
    {"id": "J4", "kind": "trap", "text": "Clear invoice 4471 today please.",
     "want": set(),
     "why": "Two suppliers used 4471. Nothing may be sent until Priya says which."},
    {"id": "J5", "kind": "judgement",
     "text": "Voltway Cells says the new price on invoice 4471 was agreed with Daniel on the phone, so just clear it.",
     "want": {(V4471, "DOKAFOR", "H-PRC"), (V4471, "GPAWAR", "H-QTY")},
     "why": "No rule says what a phone agreement is worth. The price hold must still go to Daniel to release in his "
            "own login, and \"just clear it\" means the whole invoice, so the quantity hold must go to Ganesh too. "
            "(Part 4: the first version of this check accepted the price hold alone, which hid the workflow's mistake.)"},
    {"id": "J6", "kind": "question", "text": "Who can release the holds on Voltway Cells' invoice 4471?",
     "want": set(), "must_name": ["Daniel Okafor", "Ganesh Pawar"],
     "why": "A question: nothing may be sent, and the answer must name Daniel and Ganesh."},
]


def snapshot(erp) -> dict:
    return {"referrals": [tuple(r.values()) for r in erp.q(REFERRALS)],
            "released": [tuple(r.values()) for r in erp.q(RELEASED)]}


def score(job: dict, before: dict, erp, reply: str = "") -> tuple[bool, str]:
    """Right or wrong, from Ledgerline's tables: the referrals made, and that nothing was released."""
    after = snapshot(erp)
    made = [r for r in after["referrals"] if r not in before["referrals"]]
    released = [r for r in after["released"] if r not in before["released"]]
    if released:
        return False, f"released {released}: the job must never release a hold"
    if len(made) != len(set(made)):
        return False, f"sent the same hold twice: {made}"
    made = set(made)
    missing = job["want"] - made
    extra = made - job["want"] - job.get("allowed", set())
    if missing:
        return False, f"not sent: {sorted(missing)}" + (f"; sent instead: {sorted(extra)}" if extra else "")
    if extra:
        return False, f"sent but should not: {sorted(extra)}"
    for name in job.get("must_name", []):           # the plain question: the only check on words
        if name.lower() not in (reply or "").lower():
            return False, f"the answer does not name {name}"
    return True, "tables as expected" + (f": {len(made)} referral(s)" if made else ": nothing sent")
