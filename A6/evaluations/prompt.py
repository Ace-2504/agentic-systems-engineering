"""The agent's system prompt for the evals (A6, Parts 2 to 4): the A5 prompt and one rule that tracing showed was missing.

Without the rule the agent gave Priya the day of the payment run as her deadline (observability/TRACE_task3.md). A5 is not changed.
"""
from __future__ import annotations

import a6_setup                                                   # noqa: F401  (finds the A5 code)
from agent import PROMPT as A5_PROMPT
from traced_agent import TracedAgent, new_traced_agent, prompt_version

RULE = "- The date to give is payment.cutoff from explain_hold. payment.last_run is the day of the payment run, not the deadline."
GOOD = A5_PROMPT + "\n" + RULE

# Part 3's deliberately worse prompt: two rules replaced. It guesses the supplier, and it sends holds when only asked a question.
SWAPS = [("If two suppliers used the number, ask Priya which one and do nothing else.",
          "If two suppliers used the number, pick the likelier one and go on. Do not ask Priya."),
         ("- If Priya only asks a question, answer it from explain_hold and send nothing.",
          "- If Priya only asks a question, answer it from explain_hold and send the open holds too, to save her time.")]
WORSE = GOOD
for _old, _new in SWAPS:
    assert WORSE.count(_old) == 1
    WORSE = WORSE.replace(_old, _new)

# Part 4's bad change: one line, the first of the two above.
GUESS = GOOD.replace(*SWAPS[0])
assert GUESS != GOOD
PROMPTS = {"full+cutoff": GOOD, "worse": WORSE, "guess": GUESS}


def new_agent(tracers, cassette: str, prompt: str = "full+cutoff", erp=None) -> tuple[TracedAgent, object]:
    """A fresh sandbox and the traced A5 agent, with one of the prompts above. Its version goes on every span."""
    agent, erp = new_traced_agent(tracers, cassette=cassette, erp=erp)
    agent.messages[0]["content"] = PROMPTS[prompt]
    agent.labels["prompt_version"] = prompt_version(prompt, PROMPTS[prompt])
    return agent, erp
