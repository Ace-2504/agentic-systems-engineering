"""A5 Part 1, the evidence: one run that waits, the saved JSON's size, the resume, and the same input run twice.

    python part1_demo.py

Block 1 calls the one fixed model (a5_setup.MODEL, free tier). Put GEMINI_API_KEY (and GEMINI_API_KEY_2) in .env
to run it live; the replies are recorded in cassettes/ so later runs replay them without a key. With neither a key
nor a recording, the demo uses trigger 2 (the weekly sweep's entry, which has no model step) and says so.
Everything printed is also written to logs/part1_demo.txt.
"""
import json
import pathlib
import shutil

from a5_setup import sandbox
from ledgerline.llm import ReplayMiss
from scheduler import tick
from workflow import Workflow, load

HERE = pathlib.Path(__file__).resolve().parent
RUNS = HERE / "runs_demo"
LOG = HERE / "logs" / "part1_demo.txt"
TEXT = "Get Voltway Cells' invoice 4471 cleared"
lines = []


def say(*parts):
    line = " ".join(str(p) for p in parts)
    print(line)
    lines.append(line)


def pending(erp, ap_no="AP/2026/03390"):
    return erp.q("SELECT appr_id, approver, comment FROM approval WHERE doc_type='APHLD' AND doc_no=? "
                 "AND status='PENDING' ORDER BY appr_id", ap_no)


def start(wf, erp, tb):
    try:
        return wf.go(wf.start(TEXT), tb, RUNS), "Priya's message (block 1: the model)"
    except ReplayMiss:
        return wf.go(wf.start_for("AP/2026/03390"), tb, RUNS), "the sweep's entry (no key and no recording)"


def show(run):
    say(f"  status: {run['status']} · at step {run['at'] + 1} · model calls {run['model_calls']} · "
        f"tool calls {run['tool_calls']} · tokens {run['tokens_in']}+{run['tokens_out']}")
    for st in run["steps"]:
        say(f"   {st['n']}. {st['title']:<34} {st['status']:<8} {st['note']}")
    say(f"  reply: {run['reply']}")


shutil.rmtree(RUNS, ignore_errors=True)
erp, tb = sandbox()
wf = Workflow()

say("== 1. A run that waits ==")
run, how = start(wf, erp, tb)
say(f"  started from {how}: {run['text']!r}")
show(run)
path = RUNS / f"{run['id']}.json"
say(f"  saved: {path.name}, {run['saved_bytes']} bytes (compact JSON; {path.stat().st_size} bytes on disk, indented)")
say("  Daniel's and Ganesh's inboxes:", json.dumps(pending(erp)))

say("\n== 2. The same input again: nothing is created twice ==")
again, _ = start(wf, erp, tb)
show(again)
say("  referrals in Ledgerline after two runs:", len(pending(erp)), json.dumps(pending(erp)))

say("\n== 3. Ganesh releases the quantity hold; an hour later, a tick resumes the run ==")
erp.session("GPAWAR").call("ap_hold_release", ap_no="AP/2026/03390", hold_cd="H-QTY", reason="300 packs short, credit note due")
erp.advance(hours=1)
rep = tick(tb, RUNS)
say(f"  tick at {rep['at'][:16]}: resumed {len(rep['resumed'])} run(s), swept {[s['ap_no'] for s in rep['swept']]}, "
    f"skipped {rep['skipped']}")
show(load(run["id"], RUNS))

say("\n== 4. Daniel releases the price hold; the next tick finishes the run ==")
erp.session("DOKAFOR").call("ap_hold_release", ap_no="AP/2026/03390", hold_cd="H-PRC", reason="new contract price")
erp.advance(hours=1)
rep = tick(tb, RUNS)
for f in rep["finished"]:
    say(f"  finished {f['id']}: {f['status']}")
show(load(run["id"], RUNS))

LOG.parent.mkdir(exist_ok=True)
LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
