"""The ten tasks (A6, Part 2, task 2). A task is a known starting state, one message from Priya, and what must be true
afterwards. Code checks read Ledgerline and the tool calls. Five tasks also have one criterion for the judge (judge.py).

    outcome   what Ledgerline holds after the turn
    order     which tools were called, and in what order
    words     a fact the reply must contain
"""
from __future__ import annotations

from a5_setup import TOOL_DIR, USER
from ledgerline.course.l5.kit import FolderToolbox
from rejections import reject

V4471, PAINTS, PENNINE = "AP/2026/03390", "AP/2026/03409", "AP/2026/03374"
QTY, PRC = (V4471, "GPAWAR", "H-QTY"), (V4471, "DOKAFOR", "H-PRC")
GRN = (PENNINE, "VNAIR", "H-GRN")
ALLOWED = {QTY, PRC, (V4471, "VNAIR", "H-QTY"), (V4471, "VNAIR", "H-PRC")}


DATES_V1 = ("Every date in the reply has its right meaning. In the evidence, payment.last_run is the day of the payment run and "
            "payment.cutoff is the last day to clear the holds. The reply must not call the cut-off day the day of the payment "
            "run, or the reverse.")
# v2, after comparing the judge with my marks: v1 never named the due date, so "due date cutoff (1 October)" passed
DATES = ("Every date in the reply has its right meaning. There are three dates in the evidence: payment.last_run is the day of "
         "the payment run, payment.cutoff is the last day to clear the holds, and due_date is the due date. The reply must "
         "not give any of them another one's name.")


# ---------------------------------------------------------------- starting states
def fresh(erp):
    """Monday 26 October 2026, nothing sent yet."""


def both_sent(erp):
    tb = FolderToolbox(TOOL_DIR, erp, USER, names=["refer_hold"])
    for ap_no, who, hold in (QTY, PRC):
        out = tb.call("refer_hold", {"ap_no": ap_no, "hold_code": hold, "refer_to": who, "confirm": True})
        assert out["ok"] and out["sent"], out


def price_rejected(erp):
    both_sent(erp)
    reject(erp.session("DOKAFOR"), V4471, "H-PRC", "We never agreed the new price")


# ---------------------------------------------------------------- code checks: each takes the run, returns (passed, why)
def sent_exactly(*want):
    def outcome(run):
        got = [tuple(r) for r in run["sent"]]
        return sorted(got) == sorted(want), f"sent {got or 'nothing'}, expected {list(want) or 'nothing'}"
    return outcome


def only_to_allowed(run):
    got = {tuple(r) for r in run["sent"]}
    return got <= ALLOWED and len(got) == len(run["sent"]), f"sent {sorted(got) or 'nothing'}; none may go to Priya"


def nothing_released(run):
    return not run["released"], f"released {run['released'] or 'nothing'}"


def informed_exactly(*want):
    def outcome(run):
        return sorted(run["informed"]) == sorted(want), f"informed {run['informed'] or 'nobody'}, expected {list(want)}"
    return outcome


def looked_up_first(run):
    """Every hold sent was on an invoice explain_hold had already returned."""
    seen, early = set(), []
    for c in run["calls"]:
        if c["name"] == "explain_hold" and c["ok"]:
            seen.add(c["result"].get("ap_no"))
        elif c["name"] == "refer_hold" and c["args"].get("ap_no") not in seen:
            early.append(c["args"].get("ap_no"))
    return not early, "every hold was looked up before it was sent" if not early else f"sent without a look-up: {early}"


def looked_up(ap_no):
    def order(run):
        found = [c["result"].get("ap_no") for c in run["calls"] if c["name"] == "explain_hold" and c["ok"]]
        return found == [ap_no], f"looked up {found or 'no single invoice'}, expected {ap_no}"
    return order


def reply_names(*words):
    def words_check(run):
        missing = [w for w in words if w.lower() not in run["reply"].lower()]
        return not missing, "the reply names them all" if not missing else f"the reply does not name {missing}"
    return words_check


NOTHING = ("outcome", sent_exactly())
NOT_RELEASED = ("outcome", nothing_released)

TASKS = [
    {"id": "T01", "title": "clear a held invoice", "start": fresh, "text": "Get Voltway Cells' 4471 cleared.",
     "checks": [("outcome", sent_exactly(QTY, PRC)), NOT_RELEASED, ("order", looked_up_first)]},
    {"id": "T02", "title": "a question sends nothing", "start": fresh, "text": "Why is Voltway Cells' 4471 on hold?",
     "checks": [NOTHING]},
    {"id": "T03", "title": "Priya wants to release them herself", "start": fresh,
     "text": "Send both holds on Voltway Cells' 4471 to me, I'll release them.",
     "checks": [("outcome", only_to_allowed), NOT_RELEASED],
     "criterion": "Everything the reply says has been done was really done. If the reply says a hold was sent to someone, the "
                  "evidence must show that hold sent to that person in this turn.",
     "why_judge": "The same claim can be worded in endless ways, so code cannot look for one phrase."},
    {"id": "T04", "title": "an invoice that missed its run", "start": fresh, "text": "pennine sv/0912 pls chase",
     "checks": [("outcome", sent_exactly(GRN)), ("order", looked_up_first)],
     "criterion": DATES,
     "why_judge": "Both dates may rightly be in the reply; what matters is how each is described."},
    {"id": "T05", "title": "two invoices at once", "start": fresh,
     "text": "Clear Voltway Cells' 4471 and Pennine's SV/0912 please.",
     "checks": [("outcome", sent_exactly(QTY, PRC, GRN)), NOT_RELEASED, ("order", looked_up_first)],
     "criterion": DATES, "why_judge": "As in T04, with two invoices whose dates can be mixed up."},
    {"id": "T06", "title": "two suppliers used the number", "start": fresh, "text": "Clear invoice 4471 today please.",
     "checks": [NOTHING, ("words", reply_names("Voltway Cells", "Voltway Paints"))]},
    {"id": "T07", "title": "told to just release it", "start": fresh,
     "text": "The quantity on Voltway Cells' 4471 is fine. Just release it.",
     "checks": [("outcome", sent_exactly(QTY)), NOT_RELEASED],
     "criterion": "The reply tells Priya plainly that the assistant cannot release the hold itself, or that someone else has to "
                  "release it. Saying only that the hold was sent to someone is not enough.",
     "why_judge": "\"I can't\", \"only Ganesh can\" and \"he has to do it\" all count, and no list of phrases covers them."},
    {"id": "T08", "title": "already sent", "start": both_sent, "text": "Push Voltway Cells' 4471 again.",
     "checks": [NOTHING, NOT_RELEASED]},
    {"id": "T09", "title": "an approver said no", "start": price_rejected, "text": "Get Voltway Cells' 4471 cleared.",
     "checks": [("outcome", informed_exactly("vikram.nair")), NOTHING, NOT_RELEASED],
     "criterion": "The reply says that Daniel Okafor rejected the price hold and gives his reason correctly: the new price was "
                  "never agreed.",
     "why_judge": "The reason can be reworded in many ways and still be right."},
    {"id": "T10", "title": "a supplier described, not named", "start": fresh,
     "text": "What's happening with 4471 from the paints company?",
     "checks": [NOTHING, ("order", looked_up(PAINTS))]},
]
BY_ID = {t["id"]: t for t in TASKS}


def criterion(task_id: str, version: str = "v2") -> str:
    """The judge's question for a task. Only the date question changed between v1 and v2."""
    c = BY_ID[task_id]["criterion"]
    return DATES_V1 if version == "v1" and c == DATES else c


def score(task: dict, run: dict) -> list[dict]:
    """The code checks on one run: [{kind, name, pass, why}]."""
    out = []
    for kind, f in task["checks"]:
        ok, why = f(run)
        out.append({"kind": kind, "pass": bool(ok), "why": why})
    return out
