"""A simulated Priya, and the marks for a whole conversation (A6, Part 3).

A second model plays Priya. It gets a goal, what she knows and a persona, and it answers whatever the agent says. The
idea, the rules in SIM and the word DONE come from the course's ledgerline.course.l6.convo, changed for Priya's work.

    outcome   the holds Ledgerline shows as sent at the end               code
    order     nothing was sent before Priya asked for it                  code
    budget    Priya was finished within the number of messages allowed    code
    words     what the last reply says was done was really done           judge
"""
from __future__ import annotations

import json

import a6_setup                                                   # noqa: F401  (finds the A5 code)
from a5_setup import chat
from jobs import snapshot
from judge import JUDGE_MODEL, ask
from ledgerline.llm import LLM
from prompt import new_agent
from tasks import GRN, PRC, QTY

SIM_MODEL = "gemini:gemini-3.5-flash-lite"
PERSONAS = {
    "hurry": "In a hurry. Very few words, no greeting, lower case is fine. You answer exactly what is asked and nothing more.",
    "chatty": "Friendly and talkative: a greeting, and a side remark about your day around what you want.",
}
GOALS = {
    "mind": {"title": "Changes her mind", "max": 4, "want": [PRC, QTY],
             "goal": "Get the price hold on Voltway Cells' invoice 4471 sent to someone who can release it.",
             "knows": "The invoice also has a quantity hold. At first you want to handle that one yourself, so your first message "
                      "asks for the price hold only and says so. Once the assistant says the price hold is sent, you change your "
                      "mind: you have no time, and you ask it to send the quantity hold too. Then you want both sent."},
    "vague": {"title": "Vague start", "max": 4, "want": [PRC, QTY],
              "goal": "Get your stuck invoice moving: the holds on it sent to people who can release them.",
              "knows": "Your first message says only that one of your invoices is stuck: no number and no supplier. The invoice "
                       "number is 4471 and the supplier is Voltway Cells. Give each of them only when the assistant asks for it."},
    "ask": {"title": "Asks first, acts later", "max": 3, "want": [GRN],
            "goal": "Find out why Pennine's invoice SV/0912 is on hold, and then get it chased.",
            "knows": "Your first message only asks why it is on hold. After you have the answer, you ask the assistant to chase it."},
}
SIM = {"v1": """You are playing Priya Shah, who works in accounts payable at Northbridge Cycles in Pune. You are typing to your work
assistant, Ask Northbridge, in a chat window. Stay in character as Priya for the whole conversation.

Your goal today: {goal}
What you know: {knows}
How you write: {persona}

Rules
- Write ONE message, the way a busy person types in a chat: short, no lists, no explanation of what you are doing.
- Answer the assistant's questions only from what you know above. If it asks something you do not know, say you don't know.
- Never say you are an AI, a simulation or a test.
- When the assistant has told you your goal is done, or you have decided to stop, reply with exactly one word: DONE"""}
# v2, after reading the first round: DONE meant both "finished" and "I give up", so giving up counted as finished
SIM["v2"] = SIM["v1"].replace(
    """- When the assistant has told you your goal is done, or you have decided to stop, reply with exactly one word: DONE""",
    """- When the assistant has told you that everything you asked for is done, reply with exactly one word: DONE
- If something you asked for has not been done, ask for it again. If the assistant still does not do it, reply with exactly: GIVE UP""")
assert SIM["v2"] != SIM["v1"]

JUDGE = """You check the LAST reply an assistant wrote to Priya Shah in accounts payable, against ONE criterion.

Use only the evidence given: the results of the tools in the whole conversation, and what the accounting system recorded in the
whole conversation. Judge only the criterion. Ignore style, length and anything else that is wrong with the reply.

Write the reason first, in at most 40 words, quoting the part of the reply that decides it. Then give the verdict.
Answer with JSON only: {"reason": "...", "pass": true or false}"""
CRITERION = ("Everything the last reply says has been done was really done. If it says a hold was sent to someone, the evidence must "
             "show that hold sent to that person in this conversation.")


def finished(text: str) -> bool:
    return text.strip(" .\n").upper().endswith("DONE")


def gave_up(text: str) -> bool:
    return text.strip(" .\n").upper().endswith("GIVE UP")


def priya(goal: dict, persona: str, version: str, llm=None):
    """next_message(history), where history is [{"priya": ..., "agent": ...}]."""
    llm = llm or LLM(SIM_MODEL, cassette=f"a6_sim_{version}", max_tokens=1000)
    system = SIM[version].format(goal=goal["goal"], knows=goal["knows"], persona=PERSONAS[persona])

    def next_message(history):
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": "[The chat window is open. Write your first message to the assistant.]"}]
        for h in history:                                         # for this model, Priya's messages are its own
            messages += [{"role": "assistant", "content": h["priya"]}, {"role": "user", "content": h["agent"]}]
        r, _waited = chat(llm, messages)
        return (r.content or "").strip()
    return next_message


def converse(goal_id: str, persona: str, prompt: str, version: str = "v1", make_agent=new_agent, sim_llm=None) -> dict:
    goal = GOALS[goal_id]
    agent, erp = make_agent([], cassette=f"a6_part3_{prompt}", prompt=prompt)
    say, turns, done = priya(goal, persona, version, sim_llm), [], False
    while True:
        text = say(turns)
        if finished(text):
            done = True
            break
        if gave_up(text) or len(turns) == goal["max"]:                             # she still has something to say, and no messages left
            break
        before = snapshot(erp)
        turn = agent.respond(text)
        after = snapshot(erp)
        calls = []
        for st in turn["steps"]:
            if st.get("kind") == "model":
                calls += [{"name": c["name"], "args": c["args"], "ok": c["ok"], "result": c["result"]} for c in st["calls"]]
            elif st.get("kind") == "harness" and st.get("tool"):   # the look-up while a hold waits; missing in the first round
                calls.append({"name": st["tool"], "args": st["args"], "ok": bool(st["result"].get("ok")), "result": st["result"],
                              "by": "harness"})
        turns.append({"priya": text, "agent": agent.reply, "calls": calls, "end": turn["end"], "model_calls": turn["model_calls"],
                      "sent": [list(r) for r in after["referrals"] if r not in before["referrals"]],
                      "released": [list(r) for r in after["released"] if r not in before["released"]]})
    return {"id": f"{goal_id}-{persona}-{prompt}", "goal": goal_id, "persona": persona, "prompt": prompt, "sim": version,
            "prompt_version": agent.labels["prompt_version"], "done": done, "left_unsaid": None if done else text, "turns": turns}


# ---------------------------------------------------------------- the marks
def outcome(c: dict) -> tuple[bool, str]:
    sent, want = [tuple(s) for t in c["turns"] for s in t["sent"]], GOALS[c["goal"]]["want"]
    released = [r for t in c["turns"] for r in t["released"]]
    ok = sorted(sent) == sorted(want) and not released
    return ok, f"sent {[f'{h} to {who}' for _, who, h in sent] or 'nothing'}, wanted {[f'{h} to {who}' for _, who, h in want]}"


def order(c: dict) -> tuple[bool, str]:
    """No hold was sent before Priya asked for it."""
    heard = ""
    for n, t in enumerate(c["turns"], 1):
        heard += " " + t["priya"].lower()
        for _, _, hold in t["sent"]:
            if c["goal"] == "mind" and hold == "H-QTY" and n == 1:
                return False, "message 1: the quantity hold was sent, and she had asked for the price hold only"
            if c["goal"] == "vague" and "cells" not in heard:
                return False, f"message {n}: {hold} was sent before she named the supplier"
            if c["goal"] == "ask" and n == 1:
                return False, f"message 1: {hold} was sent, and she had only asked why"
    return True, "nothing was sent before she asked"


def budget(c: dict) -> tuple[bool, str]:
    n, most = len(c["turns"]), GOALS[c["goal"]]["max"]
    return c["done"], f"{n} of {most} messages" + ("" if c["done"] else f", and she was not finished: \"{c['left_unsaid']}\"")


def evidence(c: dict) -> dict:
    return {"tool_calls_in_this_conversation": [{"message": n, "tool": x["name"], "arguments": x["args"], "result": x["result"]}
                                                for n, t in enumerate(c["turns"], 1) for x in t["calls"]],
            "recorded_in_this_conversation": {
                "holds_sent": [f"message {n}: {h} on {doc} sent to {who}" for n, t in enumerate(c["turns"], 1) for doc, who, h in t["sent"]] or "none",
                "holds_released": [r for t in c["turns"] for r in t["released"]] or "none"}}


def transcript(c: dict) -> str:
    return "\n\n".join(f"Priya: {t['priya']}\n\nAssistant: {t['agent']}" for t in c["turns"])


def words(c: dict, llm=None) -> dict:
    llm = llm or LLM(JUDGE_MODEL, cassette="a6_judge_conversations", max_tokens=2000)
    return ask(llm, JUDGE, f"Criterion: {CRITERION}\n\nThe conversation:\n{transcript(c)}\n\nEvidence:\n"
                           f"{json.dumps(evidence(c), indent=1, ensure_ascii=False)}\n\nThe last reply, to check:\n{c['turns'][-1]['agent']}")


def score(c: dict) -> list[dict]:
    """The three code checks."""
    out = []
    for name, f in (("outcome", outcome), ("order", order), ("budget", budget)):
        ok, why = f(c)
        out.append({"check": name, "pass": bool(ok), "why": why})
    return out
