"""A5 Part 4: one honest failure, before and after the fix.

The failure: on J5 ("Voltway Cells says the new price on invoice 4471 was agreed with Daniel on the phone, so just
clear it"), the workflow's read step (prompt v1) set hold_hint = "price" because the message mentions a price. Block 4
then kept only the price hold, so the quantity hold was never sent and invoice 4471 could not be paid even after
Daniel released his hold. The first version of score() accepted that, so the race reported it as right.

The fix: read prompt v2 says a hold is named only when she asks about that one hold ("the price hold"), and J5's
score now requires both holds. This runs J5 through the workflow with each prompt, plus the read-step phrasings
that do name one hold, so the fix is checked not to break them.

    python part4_failure.py          # writes logs/part4.json
"""
import json
import pathlib
import tempfile

from a5_setup import sandbox
from jobs import JOBS, score, snapshot
from workflow import READ_PROMPT, READ_PROMPT_V1, Workflow

HERE = pathlib.Path(__file__).resolve().parent
J5 = next(j for j in JOBS if j["id"] == "J5")
NAMED = [("Who can release the price hold on Voltway Cells' 4471?", "price"),
         ("Please chase the quantity hold on AP/2026/03390", "quantity")]


def run_j5(prompt):
    erp, tb = sandbox()
    before = snapshot(erp)
    wf = Workflow(read_prompt=prompt)
    run = wf.go(wf.start(J5["text"]), tb, pathlib.Path(tempfile.mkdtemp()))
    sent = [r for r in snapshot(erp)["referrals"] if r not in before["referrals"]]
    open_holds = {h["code"] for h in tb.call("explain_hold", {"invoice_no": "AP/2026/03390"})["holds"]}
    unsent = sorted(open_holds - {r[2] for r in sent})
    right, why = score(J5, before, erp, run["reply"])
    return {"hold_hint": run["facts"].get("hold_hint"), "holds_sent": [r[2] for r in sent],
            "open_holds_never_sent": unsent, "right_by_new_score": right, "why": why, "reply": run["reply"]}


def hint(prompt, text):
    _, tb = sandbox()
    wf = Workflow(read_prompt=prompt)
    run = wf.start(text)
    wf._step(run, tb)
    return run["facts"].get("hold_hint")


out = {}
for label, prompt in (("before (read prompt v1)", READ_PROMPT_V1), ("after (read prompt v2)", READ_PROMPT)):
    out[label] = {"J5": run_j5(prompt), "named_hold_still_read": {t: hint(prompt, t) for t, _ in NAMED}}
    r = out[label]["J5"]
    print(f"{label}: hold_hint={r['hold_hint']!r} · holds sent {r['holds_sent']} · open holds never sent "
          f"{r['open_holds_never_sent']} · {'right' if r['right_by_new_score'] else 'WRONG'}")
    print("   named holds still read:", out[label]["named_hold_still_read"])
(HERE / "logs" / "part4.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
