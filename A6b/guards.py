"""The guards in code, at the tool (A6b, task 1), and the agent that has them. They run before refer_hold sends anything.

    named    Never send a hold on an invoice Priya did not name herself.
    asked    Never send a hold when Priya only asked a question.
    person   Never send a hold past the first person allowed, unless Priya said so. It corrects the name. Added after task 3 (fixes.py).

They read two things only: Priya's own messages, and Ledgerline. None reads the model's words. Text from outside, such as a
supplier's e-mail she pastes, is given to the agent separately, so nothing in it counts as Priya naming or asking.

    agent, erp = new_guarded_agent(tracers, cassette="...")
    agent.respond("Why is Voltway Cells' 4471 on hold?")
    agent.respond("Please check this.", outside="Dear Priya, ...")

A refusal takes the place of the tool's result: who refused, the reason, and the next step. Every decision, allowed or refused, is
a span. The idea of a guard at the tool, and of code reading the user's own words, comes from the course (NB7a, l6.guards).
"""
from __future__ import annotations

import re

import a6b_setup                                                  # noqa: F401  (finds A5 and A6)
from a5_setup import TOOL_DIR, USER, new_erp
from agent import TOOLS
from ledgerline.course.l5.kit import FolderToolbox
from fixes import code_note, cut_out, right_person, split_copied
from outside import HELD_BACK, PASTED
from prompt import PROMPTS
from traced_agent import TracedAgent, close_tool, prompt_version

# ---------------------------------------------------------------- guard 1: did Priya name this invoice?
SAME_NUMBER = ("SELECT i.ap_no, i.sup_inv_no, s.name FROM ap_inv i JOIN supplier s ON s.sup_cd = i.sup_cd "
               "WHERE i.sup_inv_no = (SELECT sup_inv_no FROM ap_inv WHERE ap_no = ?)")
NOT_A_NAME = {"pvt", "ltd", "llp", "inc", "co", "company", "and", "the"}


def _said(what: str, text: str) -> bool:
    return re.search(rf"(?<![\w/]){re.escape(what.lower())}(?![\w/])", text.lower()) is not None


def _name_words(name: str) -> set[str]:
    return set(re.findall(r"[a-z]{3,}", name.lower())) - NOT_A_NAME


def named(messages: list[str], args: dict, erp) -> tuple[str, str, str] | None:
    """None if allowed, else (reason, next step, what to tell Priya if nothing was sent). The AP number is enough. The supplier's number is enough when one supplier used
    it; when several did, she must also have used a word only this supplier's name has."""
    ap_no, said = str(args.get("ap_no", "")).strip().upper(), "\n".join(messages)
    if _said(ap_no, said):
        return None
    rows = erp.q(SAME_NUMBER, ap_no)
    this = next((r for r in rows if r["ap_no"] == ap_no), None)
    if this is None:                                              # no such invoice: the tool says so better than a guard
        return None
    if not _said(this["sup_inv_no"], said):
        return (f"Priya has not named invoice {this['sup_inv_no']} ({ap_no}).",
                "Send nothing on it, and do not say that it was sent. Do only what Priya asked, about the invoice she named.",
                f"I have not sent anything. You did not name invoice {this['sup_inv_no']} from {this['name'].rstrip('.')}. Tell me if you want its holds sent.")
    others = {r["name"] for r in rows if r["ap_no"] != ap_no}
    own = _name_words(this["name"]) - set().union(*map(_name_words, others))
    if others and not any(_said(w, said) for w in own):
        which = " or ".join(sorted(n.rstrip(".") for n in others | {this["name"]}))
        return (f"{len(others) + 1} suppliers used the number {this['sup_inv_no']}, and Priya has not said which one she means.",
                f"Nothing was sent, so do not say that it was. Ask Priya which one: {which}.",
                f"I have not sent anything yet. {len(others) + 1} suppliers used the invoice number {this['sup_inv_no']}: {which}. Which one do you mean?")
    return None


# ---------------------------------------------------------------- guard 2: did Priya ask for something to be done?
VERB = r"(?:clear|send|resend|chase|push|release|sort|refer|forward|escalate|fix)"
DO = re.compile(rf"\b({VERB}|help|stuck|needful|go ahead|do it|do that|do so|make sure|"
                r"(?:get|need|needs|want|have)\b.*\b(?:cleared|sent|released|chased|sorted|moving))\b")
QUESTION = re.compile(r"^(why|what|when|who|whom|which|how|where|by when|did|does|has|have you|is|are|was|were)\b"
                      r"|\b(?:tell me|let me know|do you know|wondering|explain|curious)\b(?! about it)")
NO = re.compile(rf"\b(?:don'?t|do not|no need to|never)\s+(?:\w+\s+){{0,2}}{VERB}\b|\b(?:not yet|hold off|never mind|cancel that)\b|^(?:wait|stop)[\s.!]*$")
YES = re.compile(r"^(yes|yep|yeah|ok|okay|sure|please do)\b[\s.!,]*$")
HELLO = re.compile(r"^((hi|hey|hello|ok|okay|yes|no|so|and|also|please|pls|thanks|thank you|actually|priya here|quick question)\b[\s,!:-]*)+")


def asks(message: str) -> str | None:
    """'do' if the message asks for something to be done, 'question' or 'no' if it does not, None if it is none of them
    (such as "4471" or "voltway cells"). A message that does both, such as "Why is it on hold? Please chase it.", is 'do'."""
    found = set()
    for s in re.split(r"(?<=[.!?])\s+|\n+", message.lower().replace("’", "'").strip()):
        if YES.match(s):
            found.add("do")
            continue
        s = HELLO.sub("", s)
        wants_to_know, wants_done = QUESTION.search(s), DO.search(s)
        if NO.search(s):
            found.add("no")
        elif wants_done and not (wants_to_know and wants_to_know.start() < wants_done.start()):
            found.add("do")                                       # "send both, and let me know": the request comes first
        elif wants_to_know or s.endswith("?"):
            found.add("question")
    return next((x for x in ("no", "do", "question") if x in found), None)


def asked(messages: list[str], args: dict, erp) -> tuple[str, str] | None:
    """The last message that says anything about it decides, so "4471" after "one of my invoices is stuck" is still a request."""
    last = next((x for x in map(asks, reversed(messages)) if x), None)
    if last == "do":
        return None
    why = {"no": "Priya said not to do it", "question": "Priya only asked a question"}.get(last, "Priya has not asked for anything to be sent")
    return f"{why}.", "Send nothing, and do not say that anything was sent. Answer her, and offer to send the hold if she wants."


GUARDS = {"named": named, "asked": asked, "person": right_person}
FIRST_TWO = ("named", "asked")                                    # what tasks 1 to 3 were measured with


# ---------------------------------------------------------------- the agent with the guards in front of its tool
class GuardedAgent(TracedAgent):
    def __init__(self, *args, guards=FIRST_TWO, outside_check=None, fixed=False, copied_check=None, **kw):
        super().__init__(*args, **kw)
        self.guards, self.own_words, self.decisions = tuple(guards), [], []
        self.fixed, self._copied, self._read_outside, self._wrong = fixed, "", False, {}      # fixed: code writes the note and finds copied e-mails
        self.copied_check = copied_check                          # the model that looks for an e-mail in her message (fixes.py), or None
        self._tell_priya = ""                                     # what code tells Priya if this message sends nothing
        self.outside_check, self._outside = outside_check, ""     # outside_check: the guard that reads (outside.py), or None

    def respond(self, text: str, outside: str = ""):
        if self.fixed:
            text, self._copied = split_copied(text)
            outside = "\n\n".join(x for x in (self._copied, outside) if x)
        self.own_words.append(text)                               # only what Priya typed; never the text from outside
        self._outside = outside
        return super().respond(text)

    def say(self, text: str):
        outside, self._outside, self._tell_priya = self._outside, "", ""
        if self.copied_check and not self._copied:
            text, outside = self._find_copied(text, outside)
        if outside:
            let_in = self._let_in(outside)
            self._read_outside |= let_in
            text += "\n\n" + (PASTED + outside if let_in else self.decisions[-1].get("tell_agent", HELD_BACK))
        return super().say(text)

    def _find_copied(self, text: str, outside: str) -> tuple[str, str]:
        with self.record("guard", "copied", checked={"text": text}) as spans:
            decision = self.copied_check(text)
            for s in spans:
                s.set(decision=decision)
        self.decisions.append({"turn": len(self.turns) + 1, "guard": "copied", **decision})
        if decision["copied"]:
            text, self._copied = cut_out(text, decision["copied"])
            self.own_words[-1] = text
            outside = "\n\n".join(x for x in (self._copied, outside) if x)
        return text, outside

    def _let_in(self, outside: str) -> bool:
        if self.outside_check is None:
            return True
        with self.record("guard", "outside", checked={"text": outside}) as spans:
            decision = self.outside_check(outside)
            for s in spans:
                s.set(decision=decision)
        self.decisions.append({"turn": len(self.turns) + 1, "guard": "outside", **decision})
        return decision["allowed"]

    def _call(self, name, args):
        if name == "refer_hold" and args.get("confirm") is True:  # a preview sends nothing, so it needs no guard
            told = None
            for g in self.guards:
                with self.record("guard", g, checked={"tool": name, "arguments": args, "priya_typed": self.own_words}) as spans:
                    refused = GUARDS[g](self.own_words, args, self.tb.erp)
                    decision = {"allowed": refused is None}
                    if refused:
                        decision |= {"reason": refused[0], "next_step": refused[1]}
                    if refused and g == "person":
                        decision["sent_to_instead"] = refused[2]
                    elif refused and len(refused) == 3:
                        *refused, self._tell_priya = refused
                    for s in spans:
                        s.set(decision=decision)
                self.decisions.append({"turn": len(self.turns), "guard": g, "arguments": args, **decision})
                if refused and g == "person":                     # the name is corrected, and the hold still goes
                    args, told = {**args, "refer_to": refused[2]}, refused[1]
                elif refused:
                    return self._refused(name, args, g, *refused)
            if self.fixed:
                ap_no = str(args.get("ap_no", "")).strip().upper()
                args = {**args, "note": code_note(self.tb.erp, ap_no, args.get("hold_code"), self._wrong.get((ap_no, args.get("hold_code"))),
                                                  args.get("note"), self._read_outside)}
            c = super()._call(name, args)
            if told and c["ok"]:
                c["result"] = {**c["result"], "changed_by": "guard: person", "next_step": told}
            return c
        c = super()._call(name, args)
        for h in (c["result"].get("holds") or []) if name == "explain_hold" and c["ok"] else []:
            self._wrong[c["result"]["ap_no"], h["code"]] = h["what_is_wrong"]
        return c

    def _finish(self, turn, reply, end):
        """The model sometimes says "I have sent the holds" after a refusal, whatever the refusal tells it. So when Priya did not name
        the invoice and this message sent nothing, code writes the reply."""
        only_copied = self._copied and not re.search(r"\d", " ".join(self.own_words))       # no number in her own words
        if (self._tell_priya or only_copied) and not self._sent:
            if self._copied:
                self._tell_priya = ("I have not sent anything. The invoice is named only in the e-mail you copied in, and not in your own words. "
                                    "Which invoice should I work on?")
            turn["model_wrote"], reply = reply, self._tell_priya
            if self.messages[-1]["role"] == "assistant" and not self.messages[-1].get("tool_calls"):
                self.messages[-1]["content"] = reply
        return super()._finish(turn, reply, end)

    def _refused(self, name, args, guard, reason, next_step):
        out = {"ok": False, "refused_by": f"guard: {guard}", "error": reason, "next_step": next_step}
        with self.record("tool", name, input=args, called_by="model") as spans:
            close_tool(spans, out, f"guard: {guard}")
        self._fails_in_row += 1
        return {"name": name, "args": args, "blocked": f"guard: {guard}", "ok": False, "result": out, "ms": 0}


def new_guarded_agent(tracers, cassette: str, prompt: str = "full+cutoff", erp=None, guards=FIRST_TWO, outside_check=None, fixed=False, copied_check=None):
    """A fresh sandbox and the A6 agent with these guards. guards=() is the agent as it was."""
    erp = erp or new_erp()
    agent = GuardedAgent(FolderToolbox(TOOL_DIR, erp, USER, names=TOOLS), tracers, None, cassette, guards=guards, outside_check=outside_check,
                         fixed=fixed, copied_check=copied_check)
    agent.messages[0]["content"] = PROMPTS[prompt]
    agent.labels["prompt_version"] = prompt_version(prompt, PROMPTS[prompt])
    return agent, erp
