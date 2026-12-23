"""clear_hold: get a held supplier invoice cleared (Assignment A5, Part 1). The design is in WORKFLOW.md.

    from a5_setup import sandbox
    from workflow import Workflow
    erp, tb = sandbox()                                     # Ledgerline as Priya Shah, my three tools
    wf = Workflow()
    run = wf.start("Get Voltway Cells' invoice 4471 cleared")  # trigger 1: Priya's message (block 1 uses the model)
    wf.go(run, tb)                                          # until done, stopped, failed or waiting
    run["status"]                                           # "waiting": both holds sent, run saved as JSON
    ...  Ganesh and Daniel release in their own logins  ...
    wf.resume(run, tb)                                      # block 7 reads Ledgerline again

    run = wf.start_for("AP/2026/03390")                     # trigger 2: the weekly sweep (no words, no model)

A run is one JSON document (section 8 of WORKFLOW.md). Every block reads named facts and adds new ones.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import pathlib
import re
import time
import uuid

HERE = pathlib.Path(__file__).resolve().parent

from a5_setup import MODEL, chat                          # noqa: E402  (one fixed model; also sets the .env and cassettes paths)
from ledgerline.llm import LLM                       # noqa: E402
from policy import CODE_WORDS, RELEASERS             # noqa: E402

RUNS = HERE / "runs"

# id: (title, kind, needs, gives)
BLOCKS = {
    "read":     ("Read the request", "model", ["text"], ["wants_clear", "invoice_no", "supplier", "hold_hint"]),
    "explain":  ("Find the invoice and its holds", "tool", ["invoice_no"], ["ap_no", "status", "holds", "payment"]),
    "found":    ("Exactly one invoice?", "gate", [], []),
    "on_hold":  ("Is it on hold?", "gate", ["ap_no"], []),
    "releaser": ("Someone allowed for each hold?", "gate", ["ap_no", "holds"], ["refer_to"]),
    "refer":    ("Send each hold to its person", "tool", ["ap_no", "refer_to"], ["referrals"]),
    "approval": ("Every hold released?", "approval", ["ap_no", "referrals"], ["released"]),
    "reply":    ("Tell Priya", "reply", [], []),
}
DEFAULT_OPTS = {"retries": 1, "on_fail": "stop", "stop_days": 0}
CLEAR_HOLD_BLOCKS = [{"block": b, **DEFAULT_OPTS} for b in
                     ["read", "explain", "found", "on_hold", "releaser", "refer", "approval", "reply"]]
CLEAR_HOLD_BLOCKS[6]["stop_days"] = 1          # approval: escalate to Vikram after 1 working day

ESCALATE_TO = "VNAIR"                           # the financial controller may release any hold (AP policy 4.1)
HINT_TO_CODE = {"price": "H-PRC", "quantity": "H-QTY", "receipt": "H-GRN", "duplicate": "H-DUP"}

READ_PROMPT_V1 = """Today is Monday 26 October 2026. Turn Priya's message into fields. Reply with one JSON object and nothing else:
{"wants_clear": true if she asks to clear, release, push or chase a hold, false if she only asks a question,
 "invoice_no": the invoice number as she wrote it (e.g. 4471, SV/0912, AP/2026/03390), or null,
 "supplier": the supplier's name as she wrote it, or null,
 "hold_hint": "price", "quantity", "receipt" or "duplicate" if she named one hold, else null}
Never guess a field she did not give: use null."""

# v2 (Part 4): v1 read "the new price was agreed... just clear it" as naming the price hold, so the quantity hold
# was never sent and the invoice could not be paid (logs/part4.json).
READ_PROMPT = """Today is Monday 26 October 2026. Turn Priya's message into fields. Reply with one JSON object and nothing else:
{"wants_clear": true if she asks to clear, release, push or chase a hold, false if she only asks a question,
 "invoice_no": the invoice number as she wrote it (e.g. 4471, SV/0912, AP/2026/03390), or null,
 "supplier": the supplier's name as she wrote it, or null,
 "hold_hint": "price", "quantity", "receipt" or "duplicate" only if she asks about that one hold by name (e.g. "the price hold"); a message that only mentions a price, a quantity or a receipt does not name a hold; else null}
Never guess a field she did not give: use null."""


class Stop(Exception):
    """A block ends the run: status is stopped, failed or waiting; reply is what Priya is told."""
    def __init__(self, status, note, reply):
        super().__init__(note)
        self.status, self.note, self.reply = status, note, reply


def parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def add_working_days(t: dt.datetime, days: int) -> dt.datetime:
    """Monday to Friday count; Saturday and Sunday are skipped."""
    while days > 0:
        t += dt.timedelta(days=1)
        if t.weekday() < 5:
            days -= 1
    return t


def releasers_in_order(code: str) -> list[str]:
    """User IDs allowed to release a hold, in policy order (AP policy 4.1, in policy.py)."""
    return [uid for uid, _ in RELEASERS.get(code, [])]


# ------------------------------------------------------------------------------------------- saving runs
def save(run: dict, folder: pathlib.Path = RUNS) -> int:
    """Write the run as runs/<id>.json and record its size. Returns the size in bytes."""
    folder.mkdir(parents=True, exist_ok=True)
    run["saved_bytes"] = len(json.dumps(run, default=str))
    text = json.dumps(run, default=str, indent=1)
    (folder / f"{run['id']}.json").write_text(text, encoding="utf-8")
    return run["saved_bytes"]


def load(run_id: str, folder: pathlib.Path = RUNS) -> dict:
    return json.loads((folder / f"{run_id}.json").read_text(encoding="utf-8"))


def waiting_runs(folder: pathlib.Path = RUNS) -> list[dict]:
    if not folder.exists():
        return []
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("w*.json"))]
    return [r for r in runs if r["status"] == "waiting"]


# ------------------------------------------------------------------------------------------- the workflow
class Workflow:
    def __init__(self, blocks=None, llm: LLM | None = None, read_prompt: str | None = None):
        self.blocks = copy.deepcopy(blocks or CLEAR_HOLD_BLOCKS)
        self.llm = llm
        self.read_prompt = read_prompt or READ_PROMPT

    # ---------------------------------------------------------------- starting
    def start(self, text: str) -> dict:
        """Trigger 1: Priya's message. Block 1 reads it with the model."""
        return self._new(text, {"text": text}, self.blocks, "priya")

    def start_for(self, ap_no: str) -> dict:
        """Trigger 2: the weekly sweep. No words, so no model: block 1 is skipped and the AP number is known."""
        return self.start_with(f"(weekly sweep) {ap_no}", "sweep", ap_no)

    def start_with(self, text: str, trigger: str, invoice_no: str, supplier: str | None = None,
                   hold_hint: str | None = None) -> dict:
        """The fields are already known, so block 1 is skipped. Used by the sweep, and by trigger 3: the clear_hold
        tool, whose arguments are the fields (tools/clear_hold)."""
        facts = {"text": "", "wants_clear": True, "invoice_no": invoice_no, "supplier": supplier, "hold_hint": hold_hint}
        return self._new(text, facts, [b for b in self.blocks if b["block"] != "read"], trigger)

    @staticmethod
    def _new(text, facts, blocks, trigger):
        return {"id": "w" + uuid.uuid4().hex[:8], "trigger": trigger, "blocks": copy.deepcopy(blocks), "text": text,
                "status": "running", "at": 0, "facts": facts, "steps": [], "waiting_for": None, "reply": "",
                "model_calls": 0, "tool_calls": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0.0,
                "saved_bytes": None}

    # ---------------------------------------------------------------- running
    def go(self, run: dict, tb, folder: pathlib.Path | None = RUNS) -> dict:
        """Run every step until the run is done, stopped, failed or waiting. A waiting run is saved as JSON."""
        t0 = time.perf_counter()
        while run["status"] == "running" and run["at"] < len(run["blocks"]):
            self._step(run, tb)
        if run["status"] == "running":
            run["status"] = "done"
        run["seconds"] = round(run["seconds"] + time.perf_counter() - t0, 3)
        if folder is not None:
            save(run, folder)
        return run

    def resume(self, run: dict, tb, folder: pathlib.Path | None = RUNS) -> dict:
        """A saved run that is waiting: run block 7 again. It reads Ledgerline, not the old facts."""
        if run["status"] != "waiting":
            return run
        run["status"] = "running"
        return self.go(run, tb, folder)

    def _step(self, run, tb):
        b = run["blocks"][run["at"]]
        title, kind, needs, _ = BLOCKS[b["block"]]
        rec = {"n": run["at"] + 1, "block": b["block"], "title": title, "kind": kind, "status": "done",
               "calls": [], "note": "", "at": tb.erp.now()}
        if run["steps"] and run["steps"][-1]["block"] == b["block"] and run["steps"][-1]["status"] == "waiting":
            run["steps"].pop()          # resuming: the approval step's old "waiting" line is replaced
        missing = [n for n in needs if run["facts"].get(n) in (None, "", [], {})]
        if missing:
            rec.update(status="failed", note="needs " + ", ".join(missing))
            return self._end(run, rec, "failed", f"The workflow is broken at step {rec['n']} ({title}): it needs "
                                                 f"{', '.join(missing)} from an earlier step.")
        try:
            getattr(self, "_b_" + b["block"])(run, b, rec, tb)
        except Stop as s:
            rec.update(status=s.status, note=s.note)
            return self._end(run, rec, s.status, s.reply)
        run["steps"].append(rec)
        run["at"] += 1

    @staticmethod
    def _end(run, rec, status, reply):
        run["steps"].append(rec)
        run["status"], run["reply"] = status, reply
        if status != "waiting":
            run["at"] = len(run["blocks"])
        return run

    def _tool(self, run, rec, tb, name, args, retries=1):
        """One tool call. A lost reply is retried: every tool is safe to repeat (each checks before it sends)."""
        for attempt in range(retries + 1):
            out = tb.call(name, args)
            rec["calls"].append({"name": name, "args": args, "ok": bool(out.get("ok")), "result": out,
                                 "attempt": attempt + 1})
            run["tool_calls"] += 1
            if out.get("ok") or out.get("ledgerline_code") not in ("TIMEOUT", "ERR-SYS-0503"):
                return out
        return out

    # ---------------------------------------------------------------- the blocks
    def _b_read(self, run, b, rec, tb):
        llm = self.llm or LLM(MODEL, cassette="a5_workflow", max_tokens=512)
        r, waited = chat(llm, [{"role": "system", "content": self.read_prompt}, {"role": "user", "content": run["text"]}])
        run["waited_for_model"] = run.get("waited_for_model", 0) + waited     # free model busy: not counted as work
        got = parse_json(r.content)
        run["model_calls"] += 1
        run["tokens_in"] += r.tokens_in
        run["tokens_out"] += r.tokens_out
        run["seconds"] = round(run["seconds"] + r.seconds, 3)
        rec["model"] = {"text": r.content, "tokens_in": r.tokens_in, "tokens_out": r.tokens_out, "seconds": r.seconds}
        if not got:
            raise Stop("failed", "The model's reply was not JSON.", "I could not read the request. Please say it again.")
        hint = got.get("hold_hint")
        run["facts"].update(wants_clear=bool(got.get("wants_clear")), invoice_no=got.get("invoice_no") or None,
                            supplier=got.get("supplier") or None, hold_hint=hint if hint in HINT_TO_CODE else None)
        rec["note"] = json.dumps({k: run["facts"][k] for k in ("wants_clear", "invoice_no", "supplier", "hold_hint")})
        if not run["facts"]["invoice_no"]:
            raise Stop("stopped", "No invoice number.", "Which invoice? Please give the number on the invoice.")

    def _b_explain(self, run, b, rec, tb):
        f = run["facts"]
        args = {"invoice_no": f["invoice_no"]} | ({"supplier": f["supplier"]} if f.get("supplier") else {})
        out = self._tool(run, rec, tb, "explain_hold", args, b["retries"])
        f["explained"] = {"invoice_no": out.get("invoice_no"), "next_step": out.get("next_step")}
        if not out.get("ok"):
            raise Stop("stopped" if not out.get("ledgerline_code") else "failed", out.get("error", ""),
                       f"{out.get('error')} {self._advice(out)}")
        f["matches"] = out.get("matches")
        f.update(ap_no=out.get("ap_no"), status=out.get("status"), holds=out.get("holds") or [],
                 payment=out.get("payment"), supplier_name=out.get("supplier"), amount=out.get("amount"))
        rec["note"] = (f"{len(out['matches'])} invoices match" if out.get("matches") else
                       f"{f['ap_no']} · {f['status']} · {len(f['holds'])} open hold(s)")

    def _b_found(self, run, b, rec, tb):
        f = run["facts"]
        if f.get("matches"):
            names = " or ".join(m["supplier"].rstrip(".") for m in f["matches"])
            raise Stop("stopped", "Two suppliers used this number.",
                       f"{len(f['matches'])} suppliers used invoice number {f['invoice_no']}: {names}. Which one do you mean?")
        if not f.get("ap_no"):
            raise Stop("stopped", "No such invoice.", f"No invoice numbered {f['invoice_no']} in Ledgerline.")
        if not f.get("wants_clear"):       # only a question: answer it from what step 2 found, send nothing
            raise Stop("done", "Only a question: nothing sent.", self._answer(f))
        rec["note"] = f"exactly one: {f['ap_no']}"

    def _b_on_hold(self, run, b, rec, tb):
        f = run["facts"]
        if f["status"] != "on hold" or not f["holds"]:
            raise Stop("stopped", f"Not on hold ({f['status']}).",
                       f"{self._name(f)} is not on hold: it is {f['status']}. Nothing was sent.")
        self._if_rejected(run, rec, tb, f["holds"])          # rejected in an earlier run: never sent round again
        code = HINT_TO_CODE.get(f.get("hold_hint") or "")
        if code and code not in [h["code"] for h in f["holds"]]:
            raise Stop("stopped", f"No open {code} hold.",
                       f"{self._name(f)} has no open {CODE_WORDS[code]} hold. Its open holds: "
                       + ", ".join(CODE_WORDS[h['code']] for h in f["holds"]) + ". Nothing was sent.")
        if code:
            f["holds"] = [h for h in f["holds"] if h["code"] == code]
        rec["note"] = ", ".join(h["code"] for h in f["holds"])

    def _b_releaser(self, run, b, rec, tb):
        """For each hold, the first person on its release list whom refer_hold accepts (a preview: nothing is sent).
        refer_hold refuses whoever entered the invoice or is asking, and anyone who no longer has the role."""
        f, picks, nobody = run["facts"], {}, []
        named = {h["code"]: {p["name"] for p in h["may_release"]} for h in f["holds"]}
        for h in f["holds"]:
            for uid in releasers_in_order(h["code"]):
                out = self._tool(run, rec, tb, "refer_hold", {"ap_no": f["ap_no"], "hold_code": h["code"], "refer_to": uid})
                if out.get("ok") and out["referred_to"]["name"] in named[h["code"]]:
                    picks[h["code"]] = uid
                    break
            else:
                nobody.append(h["code"])
        if nobody:
            raise Stop("stopped", "Nobody allowed for " + ", ".join(nobody),
                       f"Nobody allowed can release the {', '.join(CODE_WORDS[c] for c in nobody)} hold on "
                       f"{self._name(f)}. Please pass it to Vikram Nair (financial controller). Nothing was sent.")
        f["refer_to"] = picks
        rec["note"] = ", ".join(f"{c} → {u}" for c, u in picks.items())

    def _b_refer(self, run, b, rec, tb):
        f = run["facts"]
        f["referrals"] = [self._send(run, rec, tb, code, uid) for code, uid in f["refer_to"].items()]
        f["referred_at"] = tb.erp.now()
        rec["note"] = "; ".join(f"{r['hold']} → {r['to']}" + (" (already waiting)" if r["already_done"] else "")
                                for r in f["referrals"])

    def _send(self, run, rec, tb, code, uid, note=""):
        args = {"ap_no": run["facts"]["ap_no"], "hold_code": code, "refer_to": uid, "confirm": True}
        out = self._tool(run, rec, tb, "refer_hold", args | ({"note": note} if note else {}))
        if not out.get("ok"):
            raise Stop("failed", out.get("error", ""), f"The {CODE_WORDS[code]} hold was not sent: "
                                                       f"{out.get('error')} {out.get('next_step', '')}".strip())
        return {"hold": code, "to": uid, "name": out["referred_to"]["name"], "role": out["referred_to"]["role"],
                "already_done": out["already_done"]}

    def _b_approval(self, run, b, rec, tb):
        f = run["facts"]
        out = self._tool(run, rec, tb, "explain_hold", {"invoice_no": f["ap_no"]})
        if not out.get("ok"):
            raise Stop("waiting", "Could not read Ledgerline: " + out.get("error", ""),
                       "I could not check Ledgerline just now. I'll check again at the next tick.")
        mine = {r["hold"] for r in f["referrals"]}
        still = [h for h in out.get("holds") or [] if h["code"] in mine]
        f.update(status=out["status"], payment=out.get("payment"))
        self._if_rejected(run, rec, tb, still)
        if not still:
            f["released"] = sorted(mine)
            rec["note"] = "all released; invoice " + out["status"]
            return
        # Escalation: still open 1 working day after it was sent. Vikram may release any hold; sent once.
        due = add_working_days(dt.datetime.fromisoformat(f["referred_at"]), b.get("stop_days") or 0)
        now = dt.datetime.fromisoformat(tb.erp.now())
        if b.get("stop_days") and now >= due and not f.get("escalated"):
            f["escalated"] = [self._send(run, rec, tb, h["code"], ESCALATE_TO,
                                         note=f"Escalated: open since {f['referred_at'][:10]}") for h in still]
        waiting = [f"{CODE_WORDS[h['code']]} hold with " + self._holder(f, h["code"]) for h in still]
        rec["waiting_for"] = {"doc": f["ap_no"], "holds": [h["code"] for h in still], "since": f["referred_at"]}
        run["waiting_for"] = rec["waiting_for"]
        raise Stop("waiting", "Waiting: " + ", ".join(h["code"] for h in still),
                   f"{self._name(f)}: the " + "; the ".join(waiting) + ". " + self._timing(f, tb))

    def _if_rejected(self, run, rec, tb, holds):
        """If an approver rejected any of these holds: inform the financial controller and the purchase manager (the
        tool skips whoever rejected it, and never informs twice), tell Priya, and end the run."""
        f, refused = run["facts"], [h for h in holds if h.get("rejected")]
        if not refused:
            return
        informed = {}
        for h in refused:
            out = self._tool(run, rec, tb, "inform_rejection", {"ap_no": f["ap_no"], "hold_code": h["code"], "confirm": True})
            if not out.get("ok"):
                raise Stop("waiting", "Rejected, but could not inform: " + out.get("error", ""),
                           f"{self._name(f)}: the {CODE_WORDS[h['code']]} hold was rejected. I could not inform the others "
                           "yet; I'll try again at the next tick.")
            informed.update({p["name"]: p["role"] for p in out["informed"]})
        f["rejected"] = [{"hold": h["code"], **h["rejected"]} for h in refused]
        said = "; ".join(f"the {CODE_WORDS[h['code']]} hold was rejected by {h['rejected']['by']} ({h['rejected']['role']}): "
                         f"\"{h['rejected']['reason']}\"" for h in refused)
        raise Stop("stopped", "Rejected: " + ", ".join(h["code"] for h in refused),
                   f"{self._name(f)}: {said}. " + " and ".join(f"{n} ({r})" for n, r in informed.items())
                   + f" {'have' if len(informed) > 1 else 'has'} been informed. The invoice stays on hold and nothing more will be sent.")

    def _b_reply(self, run, b, rec, tb):
        f = run["facts"]
        held = " and ".join(CODE_WORDS[c] for c in f["released"])
        nxt = ("It is clear to pay" if f["status"] == "clear to pay" else f"It is now {f['status']}")
        pay = f.get("payment") or {}
        run["reply"] = (f"The {held} hold{'s' if len(f['released']) > 1 else ''} on {self._name(f)} "
                        f"{'are' if len(f['released']) > 1 else 'is'} released. {nxt}"
                        + (f", in the {self._day(pay['last_run'])} run." if pay.get("last_run") else ".")
                        + (" " + self._late(f, tb) if self._late(f, tb) else ""))
        rec["note"] = run["reply"]

    # ---------------------------------------------------------------- reply helpers (no model)
    @staticmethod
    def _name(f):
        return f"{f.get('supplier_name') or 'the supplier'}'s invoice {f.get('explained', {}).get('invoice_no', f['invoice_no'])}"

    @staticmethod
    def _advice(out):
        """explain_hold's next_step speaks to a model ("ask the user"); this says it to Priya."""
        if out.get("ledgerline_code") in ("TIMEOUT", "ERR-SYS-0503"):
            return "Please try again in a few minutes."
        text = out.get("next_step", "")
        for told, asked in (("Ask the user which one.", "Which one do you mean?"), ("with the user", "please")):
            text = text.replace(told, asked)
        return text.replace("Check the number please", "Please check the number").replace("Check the AP number please", "Please check the AP number")

    @staticmethod
    def _holder(f, code):
        names = [r["name"] for r in f["referrals"] if r["hold"] == code]
        names += [r["name"] for r in f.get("escalated") or [] if r["hold"] == code and r["name"] not in names]
        return " and ".join(names)

    @staticmethod
    def _day(iso):
        d = dt.date.fromisoformat(iso)
        return f"{d.day}{'th' if 10 <= d.day % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d.day % 10, 'th')} {d:%b}"

    def _late(self, f, tb):
        pay = f.get("payment") or {}
        if pay.get("cutoff") and pay["cutoff"] < tb.erp.today:
            return f"It has missed the cut-off ({self._day(pay['cutoff'])}) for the last run before its due date, so it will be paid late."
        return ""

    def _timing(self, f, tb):
        pay = f.get("payment") or {}
        late = self._late(f, tb)
        if late:
            return late + " I'll check again at the next tick."
        if pay.get("cutoff"):
            return (f"It must clear by {self._day(pay['cutoff'])} for the {self._day(pay['last_run'])} run. "
                    "I'll check again at the next tick.")
        return "I'll check again at the next tick."

    def _answer(self, f):
        if not f["holds"]:
            return f"{self._name(f)} is not on hold: it is {f['status']}."
        parts = [f"{CODE_WORDS[h['code']]} ({h['what_is_wrong']}): " +
                 (f"rejected by {h['rejected']['by']}: \"{h['rejected']['reason']}\"" if h.get("rejected") else
                  " or ".join(f"{p['name']} ({p['role']})" for p in h["may_release"])) for h in f["holds"]]
        return f"{self._name(f)} has {len(parts)} open hold(s). " + "; ".join(parts) + ". Nothing was sent."
