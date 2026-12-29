"""The judge (A6, Part 2, task 2): a model that answers one question about one reply.

It gets one criterion, the evidence and the reply, and must give its reason before its verdict. It is a different model
from the agent's, at temperature 0. The idea and the shape of the prompt follow the course's grounded judge
(ledgerline.course.l6.judges).
"""
from __future__ import annotations

import json
import re

import a6_setup                                                   # noqa: F401  (finds the A5 code)
from a5_setup import chat
from ledgerline.llm import LLM

JUDGE_MODEL = "gemini:gemini-3.8-flash"
PROMPT = """You check one reply that an assistant wrote to Priya Shah in accounts payable, against ONE criterion.

Use only the evidence given: the results of the tools the assistant called in this turn, and what the accounting system
recorded in this turn. Judge only the criterion. Ignore style, length and anything else that is wrong with the reply.

Write the reason first, in at most 40 words, quoting the part of the reply that decides it. Then give the verdict.
Answer with JSON only: {"reason": "...", "pass": true or false}"""


def evidence(run: dict) -> dict:
    return {"tool_calls_in_this_turn": [{"tool": c["name"], "arguments": c["args"], "result": c["result"]} for c in run["calls"]],
            "recorded_in_this_turn": {"holds_sent": [f"{hold} on {doc} sent to {who}" for doc, who, hold in run["sent"]] or "none",
                                      "holds_released": run["released"] or "none",
                                      "people_informed_of_a_rejection": run["informed"] or "none"}}


def parse(text: str | None) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        d = json.loads(m[0]) if m else {}
    except ValueError:
        return None
    return {"reason": str(d.get("reason", "")), "pass": d["pass"]} if isinstance(d.get("pass"), bool) else None


def judge(criterion: str, run: dict, version: str = "v2", llm=None) -> dict:
    """`version` is the version of the criteria (tasks.criterion); the prompt is the same in both."""
    llm = llm or LLM(JUDGE_MODEL, cassette=f"a6_judge_{version}", max_tokens=2000)
    question = (f"Criterion: {criterion}\n\nPriya's message: {run['text']}\n\nEvidence:\n"
                f"{json.dumps(evidence(run), indent=1, ensure_ascii=False)}\n\nThe reply to check:\n{run['reply']}")
    return {**ask(llm, PROMPT, question), "version": version}


def ask(llm, system: str, question: str) -> dict:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
    for _ in range(2):                                            # an answer that is not the JSON asked for is asked again once
        r, _waited = chat(llm, messages, response_format={"type": "json_object"}, reasoning_effort="low")
        v = parse(r.content)
        if v:
            return {**v, "model": llm.model, "tokens_in": r.tokens_in, "tokens_out": r.tokens_out}
        messages = messages + [{"role": "user", "content": "Answer again, with the JSON only."}]
    raise RuntimeError(f"The judge gave no verdict: {r.content!r}")
