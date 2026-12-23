"""The scheduler for clear_hold (WORKFLOW.md, section 9). Ledgerline can't tell us when a hold is released,
so this checks on a timer. Each run of it is one tick:

    1. resume every waiting run in runs/        (block 7 reads Ledgerline: released, rejected or still open; it also
                                                 escalates after 1 working day)
    2. on Monday mornings, the weekly sweep:    start a run for each held invoice that has no waiting run yet
    3. inform Priya by e-mail:                  each run that finished, and on Monday one list of every held invoice

    from scheduler import tick
    report = tick(tb)                     # tb: the toolbox (Ledgerline as Priya); returns what it did

In real use, Windows Task Scheduler (or cron) runs `python scheduler.py tick` every hour in office hours, against
the real Ledgerline. In the sandbox, Ledgerline lives in memory, so the demos call tick() by hand and move the
sandbox clock with erp.advance(hours=1).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import sys
import time

from ledgerline.agent.tools import ToolError, _ledgerline
from ledgerline.erp.engine import ServiceTimeout
from policy import REQUESTER_EMAIL
from workflow import RUNS, Workflow, waiting_runs

SWEEP_DAY, SWEEP_FROM_HOUR = 0, 9        # Monday, from 9:00: Daniel and Ganesh have until the Thursday cut-off
LOCK_MINUTES = 30


class Busy(Exception):
    """Another tick holds the lock."""


class Lock:
    """One tick at a time. A second tick that finds the lock stops at once. A tick takes seconds, so a lock older than
    LOCK_MINUTES was left by one that was killed: it is taken over, or no tick would ever run again."""
    def __init__(self, folder: pathlib.Path):
        self.path = folder / "tick.lock"

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and time.time() - self.path.stat().st_mtime > LOCK_MINUTES * 60:
            self.path.unlink(missing_ok=True)
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)   # fails if the file exists
        except FileExistsError:
            raise Busy(f"{self.path} exists: another tick is running")
        os.write(self.fd, str(os.getpid()).encode())
        return self

    def __exit__(self, *exc):
        os.close(self.fd)
        self.path.unlink(missing_ok=True)


def _week(now: dt.datetime) -> str:
    y, w, _ = now.isocalendar()
    return f"{y}-W{w:02d}"


def _write(path: pathlib.Path, doc: dict) -> None:
    path.write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8")


def _inform(tb, folder: pathlib.Path, report: dict) -> None:
    """E-mail Priya everything she has not been told: finished runs and Monday's list. Each is marked once sent, so
    nothing is told twice. If Ledgerline is busy it stays unmarked and the next tick sends it. A lost reply may mean it
    was sent: Ledgerline has no service to look, so it is not sent again."""
    for path in sorted(folder.glob("w*.json")) + sorted(folder.glob("sweep-*.done")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("tell") != "pending" or doc.get("status") == "waiting":
            continue
        try:
            _ledgerline(tb.s, "ntf_send", channel="EMAIL", recipient=REQUESTER_EMAIL[tb.s.user_id], msg=doc["reply"])
            doc["tell"] = "sent"
        except ServiceTimeout:
            doc["tell"] = "unconfirmed"
        except ToolError as e:
            report["not_told"].append({"id": doc["id"], "error": e.args[0]})
            continue
        _write(path, doc)
        report["told"].append({"id": doc["id"], "tell": doc["tell"], "message": doc["reply"]})


def tick(tb, folder: pathlib.Path = RUNS, wf: Workflow | None = None) -> dict:
    """One tick. Safe to repeat: resuming only reads, refer_hold never sends twice, the sweep skips invoices that
    already have a waiting run, and each week's sweep runs once."""
    missing = {"explain_hold", "refer_hold", "inform_rejection"} - set(tb.names)
    if missing:                   # without them the gates would report "nobody allowed" instead of an error
        raise ValueError(f"the scheduler's toolbox has no {', '.join(sorted(missing))}: use a5_setup.sandbox()")
    wf = wf or Workflow()
    now = dt.datetime.fromisoformat(tb.erp.now())
    report = {"at": now.isoformat(), "resumed": [], "finished": [], "escalated": [], "swept": [], "skipped": [],
              "told": [], "not_told": []}
    try:
        with Lock(folder):
            # 1. Resume every waiting run.
            for run in waiting_runs(folder):
                had = bool(run["facts"].get("escalated"))
                run["tell"] = "pending"          # saved with the run: if it finishes now, Priya is still to be told
                wf.resume(run, tb, folder)
                report["resumed"].append(run["id"])
                if run["status"] != "waiting":
                    report["finished"].append({"id": run["id"], "status": run["status"], "reply": run["reply"]})
                sent = [e for e in run["facts"].get("escalated") or [] if not e["already_done"]]
                if sent and not had:      # Vikram already had it (e.g. Pennine's receipt hold): nothing new to report
                    report["escalated"].append({"id": run["id"], "ap_no": run["facts"]["ap_no"]})
            # 2. The weekly sweep, once a week, on Monday from 9:00.
            marker = folder / f"sweep-{_week(now)}.done"
            if now.weekday() == SWEEP_DAY and now.hour >= SWEEP_FROM_HOUR and not marker.exists():
                watched = {r["facts"].get("ap_no"): r["reply"] for r in waiting_runs(folder)}
                lines = []
                for row in _ledgerline(tb.s, "ap_inv_list", status="HD")["rows"]:
                    if row["ap_no"] in watched:
                        report["skipped"].append(row["ap_no"])       # one run per invoice
                        lines.append(watched[row["ap_no"]])
                        continue
                    run = wf.go(wf.start_for(row["ap_no"]), tb, folder)
                    report["swept"].append({"ap_no": row["ap_no"], "id": run["id"], "status": run["status"]})
                    lines.append(run["reply"])
                _write(marker, {"id": marker.stem, "swept": report["swept"], "tell": "pending" if lines else "nothing on hold",
                                "reply": f"Monday check: {len(lines)} invoice(s) on hold.\n" + "\n".join("- " + x for x in lines)})
            # 3. Inform Priya.
            _inform(tb, folder, report)
    except Busy as e:
        report["busy"] = str(e)
    return report


if __name__ == "__main__" and sys.argv[1:] == ["tick"]:
    # Real use: point this at the real Ledgerline session. Here it builds the sandbox, which starts fresh each time,
    # so the command only shows that a tick runs end to end.
    from a5_setup import sandbox
    _, tb = sandbox()
    print(json.dumps(tick(tb), indent=1))
