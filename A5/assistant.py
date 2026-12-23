"""Priya's way in: the model decides, the workflow does the job (a workflow as one tool).

    from assistant import new_assistant
    a, erp = new_assistant()                                   # fresh sandbox, signed in as Priya
    a.respond("Get Voltway Cells' invoice 4471 cleared")       # one model call: it picks clear_hold; the rest is code
    a.reply                                                    # the workflow's own words
    _, tb = sandbox(erp=erp)                                   # the scheduler has its own toolbox, the workflow's three tools
    tick(tb, pathlib.Path(erp.runs_dir))                       # later, on a timer: checks the run it left waiting

The model gets two tools. clear_hold runs the whole workflow (tools/clear_hold); explain_hold only reads, for questions.
It cannot send, release or skip a step itself. When clear_hold answers, its reply goes to Priya word for word and the
model is not called again, so it cannot misreport what was done.
"""
from __future__ import annotations

import datetime as dt

from a5_setup import MODEL, TOOL_DIR, USER, new_erp            # sets the .env and cassettes paths first
from agent import HoldAgent                                    # its model call: one fixed model, waits when busy
from ledgerline.agent.tools import _ledgerline
from ledgerline.course.l5.kit import FolderToolbox
from ledgerline.daedalus.loop import Agent
from ledgerline.llm import LLM
from policy import ROLE_WORDS

TOOLS = ["clear_hold", "explain_hold"]

PROMPT = """You are Ask Northbridge, working inside Ledgerline ERP for {name}, {role}, Northbridge Cycles.
Today is {today}. Amounts are in rupees.

Decide what {first} wants, then:
- She asks to clear, release, push or chase a held invoice: call clear_hold with confirm=true. It does the whole job. Her
  request is the go-ahead: do not ask her to confirm, and do not look the invoice up first. For two invoices, call it
  once for each.
- She asks a question or wants news (who, why, by when, any update): call explain_hold and answer from it. Send nothing.
- She tells you to release a hold yourself, or not to send it to the approvers: call no tool. Say that only the approvers
  can release it, and offer to send it to them.
- Anything else: answer in words, with no tool.

Use the invoice number and supplier as she gave them, in this message or an earlier one. Never guess: if there is no
invoice number, ask for it. You cannot release a hold, and neither can clear_hold: only the approvers can."""

# Measured in logs/tool.json: the longest correct run used 2 model calls, and the last one must be words.
SETTINGS = {"max_steps": 4, "budget": 8000, "pause": False, "recovery": True}   # pause off: the saved run waits, not the chat


class Assistant(Agent):
    _chat, _usd = HoldAgent._chat, staticmethod(HoldAgent._usd)

    def __init__(self, tb, settings: dict | None = None, cassette: str = "a5_assistant"):
        cfg = dict(SETTINGS, **(settings or {}))
        llm = LLM(MODEL, cassette=cassette, max_tokens=1024)
        super().__init__(tb, cfg, llm_for=lambda m: llm, user=tb.s.user_id)
        self.cfg["tools"] = list(TOOLS)                        # the course class only knows its own tools
        u = _ledgerline(tb.s, "usr_get", user_id=tb.s.user_id)
        self.first = u["name"].split()[0]
        d = dt.datetime.fromisoformat(tb.erp.now())
        self.messages = [{"role": "system", "content": PROMPT.format(
            name=u["name"], first=self.first, role=ROLE_WORDS.get(u["role_cd"], u["role_cd"]), today=f"{d:%A} {d.day} {d:%B %Y}")}]

    def step(self) -> dict:
        """One turn of the course's loop. If the model ran clear_hold, the workflow's reply ends the message."""
        rec = super().step()
        ran = [c["result"]["reply"] for c in rec.get("calls") or [] if c["name"] == "clear_hold" and c["result"].get("reply")]
        if ran and not self.done:
            reply = "\n\n".join(ran)
            self.messages.append({"role": "assistant", "content": reply})
            rec["end"] = "workflow"
            self._finish(self.turns[-1], reply, "workflow")
        return rec


def new_assistant(settings: dict | None = None, cassette: str = "a5_assistant", erp=None):
    erp = erp or new_erp()
    tb = FolderToolbox(TOOL_DIR, erp, USER, names=TOOLS)
    return Assistant(tb, settings, cassette), erp
