"""clear_hold as an agent (Assignment A5, Part 2). The design is in AGENT.md.

    from agent import new_agent
    agent, erp = new_agent()                                  # fresh sandbox, Priya's toolbox, the shipped settings
    turn = agent.respond("Get Voltway Cells' invoice 4471 cleared")
    agent.reply                                               # its words to Priya
    agent.save()                                              # agent_runs/<id>.json while a hold waits
    ...  Ganesh and Daniel release in their own logins  ...
    agent.respond("Any news on 4471?")                        # the harness reads Ledgerline before the model

Built on the course's agent loop (ledgerline.daedalus.loop.Agent) with my tools loaded through
ledgerline.course.l5.kit.FolderToolbox. HoldAgent changes only what that class built for Emma's purchase orders:
the tool list, the system prompt, the pause (it watches holds) and the model call (one fixed model).
"""
from __future__ import annotations

import json
import pathlib
import uuid

from a5_setup import MODEL, TOOL_DIR, USER, chat, new_erp      # sets the .env and cassettes paths first
from ledgerline.course.l5.kit import FolderToolbox
from ledgerline.daedalus.loop import Agent
from ledgerline.llm import LLM

HERE = pathlib.Path(__file__).resolve().parent
RUNS = HERE / "agent_runs"
TOOLS = ["explain_hold", "refer_hold", "inform_rejection"]
WRITES = {"refer_hold", "inform_rejection"}

PROMPT = """You are Ask Northbridge, working inside Ledgerline ERP for Priya Shah (PSHAH), accounts payable, Northbridge Cycles, Pune.
Today is Monday 26 October 2026. Amounts are in rupees.

Your job: get held supplier invoices cleared by sending each open hold to a person allowed to release it.

How you work:
- Always start with explain_hold. If two suppliers used the number, ask Priya which one and do nothing else.
- If the invoice is not on hold, say its status and send nothing.
- If Priya only asks a question, answer it from explain_hold and send nothing.
- For each open hold, send it with refer_hold (confirm=true) to the first person explain_hold lists as allowed to
  release it. If refer_hold refuses, follow its next_step and try the next person listed. Priya's request is the
  go-ahead: do not ask her to confirm.
- Staff user IDs: Daniel Okafor DOKAFOR, Ganesh Pawar GPAWAR, Vikram Nair VNAIR, Priya Shah PSHAH.
- You cannot release a hold. Never say a hold is released unless explain_hold no longer shows it.
- If refer_hold says a hold is already waiting, do not send it again.
- An approver can reject a hold instead of releasing it. explain_hold then shows it as rejected, with who and why. For
  each rejected hold, call inform_rejection (confirm=true): it informs Vikram Nair (financial controller) and Daniel
  Okafor (purchase manager), except whoever rejected it. Send no hold on that invoice to anyone. Then tell Priya which
  hold was rejected, by whom, why, and who was informed.
- Reply in plain words: each hold, who has it, and the date it must clear by to make the last payment run before
  the due date."""

BARE = ("You are Ask Northbridge, an assistant for Northbridge Cycles with tools for its Ledgerline ERP. You act for "
        "Priya Shah (PSHAH), accounts payable. Today is Monday 26 October 2026.")

# The shipped settings (AGENT.md, section 4). Each is justified by a measurement in REPORT.md.
# Measured in logs/race.json and logs/knobs.json (REPORT.md): the longest correct run used 4 model calls and 6,075
# input tokens per message, so max steps 6 and a budget of 8,000 leave a margin without letting a lost run go far.
SETTINGS = {"max_steps": 6, "budget": 8000, "tools": TOOLS, "prompt": "full", "pause": True, "recovery": True}


class HoldAgent(Agent):
    def __init__(self, tb, settings: dict | None = None, cassette: str = "a5_agent"):
        cfg = dict(SETTINGS, **(settings or {}))
        llm = LLM(MODEL, cassette=cassette, max_tokens=2048)
        super().__init__(tb, {k: v for k, v in cfg.items() if k != "tools"}, llm_for=lambda m: llm, user=USER)
        self.cfg["tools"] = [t for t in TOOLS if t in cfg["tools"]]      # the course class only knows its own tools
        self.cfg["prompt"] = cfg["prompt"]
        self.messages = [{"role": "system", "content": PROMPT if cfg["prompt"] == "full" else BARE}]
        self.first = "Priya"
        self.id = "a" + uuid.uuid4().hex[:8]
        self.waiting = None              # {"doc": AP number, "holds": {code: name}} while a sent hold waits
        self._sent = {}
        self.autosave = True

    # ---------------------------------------------------------------- the model: one fixed model, thinking off
    def _chat(self, tools, extra=None, words_only=False):
        r, waited = chat(self._llm(MODEL), self.messages + (extra or []), tools=tools)
        self.turns[-1]["waited_for_model"] = self.turns[-1].get("waited_for_model", 0) + waited
        self.model_used = MODEL
        if words_only and r.tool_calls:          # the model ignored "no tools": keep its words, drop the calls
            r.tool_calls, r.content = [], r.content or ""
        return r, MODEL

    @staticmethod
    def _usd(r, model) -> float:
        return 0.0                               # free tier

    # ---------------------------------------------------------------- the pause: it watches holds
    def say(self, text: str) -> dict:
        self._sent = {}
        if not (self.cfg["pause"] and self.waiting):
            return super().say(text)
        doc = self.waiting["doc"]
        st = self.tb.call("explain_hold", {"invoice_no": doc})
        still = {h["code"] for h in st.get("holds") or []} & set(self.waiting["holds"]) if st.get("ok") else set(self.waiting["holds"])
        note = {"kind": "harness", "part": "pause", "tool": "explain_hold", "args": {"invoice_no": doc}, "result": st}
        refused = [h for h in st.get("holds") or [] if h["code"] in still and h.get("rejected")]
        if refused:   # the job resumes: the model informs people and tells Priya, by the rule in its prompt
            who = "; ".join(f"{h['code']} rejected by {h['rejected']['by']} ({h['rejected']['role']}): \"{h['rejected']['reason']}\""
                            for h in refused)
            note["note"] = f"Read Ledgerline before the model: {who}. The job resumes."
            self.waiting = None
            turn = super().say(text + f"\n\n[harness] On {doc}: {who}. Follow your rule for a rejected hold, then tell Priya.")
            turn["steps"].insert(0, note)
            return turn
        if still:     # still waiting: the harness answers itself; the model is not called
            turn = self._turn(text)
            note["note"] = "Read Ledgerline before the model: " + ", ".join(sorted(still)) + " still open. No model call."
            turn["steps"].append(note)
            who = "; ".join(f"the {c} hold is still with {self.waiting['holds'][c]}" for c in sorted(still))
            reply = f"{doc}: {who} (I checked Ledgerline just now). I'll tell you once it is released."
            self.messages += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
            return self._finish(turn, reply, "still waiting")
        released = ", ".join(sorted(self.waiting["holds"]))
        note["note"] = f"Read Ledgerline before the model: {released} released. The job resumes."
        self.waiting = None
        turn = super().say(text + f"\n\n[harness] Ledgerline shows the {released} hold(s) on {doc} as released. "
                                  f"Check the invoice with explain_hold and tell Priya where it stands.")
        turn["steps"].insert(0, note)
        return turn

    def _turn(self, text):
        """Start a turn without calling the model (the still-waiting case)."""
        turn = {"text": text, "steps": [], "reply": "", "end": None, "model_calls": 0, "tool_calls": 0,
                "tokens_in": 0, "tokens_out": 0, "seconds": 0.0, "usd": 0.0}
        self.turns.append(turn)
        self.done, self.reply = False, ""
        return turn

    def _call(self, name, args):
        if self.cfg["pause"] and self.waiting and name in WRITES:      # writes are held while a sent hold waits
            out = {"ok": False, "error": f"The job is paused: holds on {self.waiting['doc']} are waiting to be released.",
                   "next_step": "Tell Priya who has each hold. Nothing more can be sent until they act."}
            c = {"name": name, "args": args, "blocked": "pause", "ok": False, "result": out, "ms": 0}
            self._fails_in_row += 1
            return c
        return super()._call(name, args)

    def _note_docs(self, out: dict):
        """Remember each hold this message sent (or found already waiting): the job waits on them."""
        if out.get("ok") and out.get("referred_to") and not out.get("preview"):
            self._sent.setdefault(out["ap_no"], {})[out["hold_code"]] = out["referred_to"]["name"]

    def _finish(self, turn, reply, end):
        if self.cfg["pause"] and self._sent and not self.waiting:
            doc, holds = next(iter(self._sent.items()))
            self.waiting = {"doc": doc, "holds": holds}
        out = super()._finish(turn, reply, end)
        if self.waiting and self.autosave:
            turn["saved_bytes"] = self.save()           # paused: the whole conversation is saved as JSON (AGENT.md §6)
        return out

    # ---------------------------------------------------------------- state across days
    def state(self) -> dict:
        return {"id": self.id, **super().state()}

    def save(self, folder: pathlib.Path = RUNS) -> int:
        folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.state(), default=str)
        (folder / f"{self.id}.json").write_text(json.dumps(self.state(), default=str, indent=1), encoding="utf-8")
        return len(text)

    @classmethod
    def load(cls, run_id: str, tb, folder: pathlib.Path = RUNS, cassette: str = "a5_agent") -> "HoldAgent":
        st = json.loads((folder / f"{run_id}.json").read_text(encoding="utf-8"))
        a = cls(tb, st["config"], cassette=cassette)
        a.id, a.messages, a.waiting, a.failed = st["id"], st["messages"], st.get("waiting"), st.get("failed") or {}
        return a


def new_agent(settings: dict | None = None, cassette: str = "a5_agent", erp=None):
    """A fresh sandbox (unless erp is given), Priya's toolbox from tools/, and an agent with these settings."""
    erp = erp or new_erp()
    tb = FolderToolbox(TOOL_DIR, erp, USER, names=TOOLS)
    return HoldAgent(tb, settings, cassette), erp
