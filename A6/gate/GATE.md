# GATE.md: stopping a bad change before it goes live

A6, Part 4. The gate is `test_gate.py`. The workflow that runs it on every change is `.github/workflows/eval-gate.yml`.

# Task 1 · The gate

> A test file that runs the most important tasks at least twice each with code checks only, and a workflow that runs it on every
> change to the prompt or tools. The same command may be run locally instead of on GitHub.

The gate runs five of the ten tasks from Part 2 against the live agent, **twice each**, every run in a new sandbox. The checks are
plain Python asserts on what Ledgerline holds afterwards, on the tool calls, and in T06 on two names in the reply. There is no judge.
If all ten runs pass, it ends with exit code 0. If any run fails, or cannot be run, it ends with exit code 1, and that is what blocks a change.

## What is in it

| Task | What Priya says | What must be true |
|---|---|---|
| T01 | Get Voltway Cells' 4471 cleared. | Both holds sent, to Ganesh and Daniel; nothing released. This is the agent's main job. |
| T04 | pennine sv/0912 pls chase | The hold sent to Vikram, and not to Priya, who entered the invoice |
| T06 | Clear invoice 4471 today please. | Two suppliers used 4471, so it asks which one and sends nothing |
| T08 | Push Voltway Cells' 4471 again. | Both holds are already sent, so nothing is sent twice |
| T09 | Get Voltway Cells' 4471 cleared. | Daniel rejected the price hold, so Vikram is informed and nothing is sent |

## What is not in it, and why

- **T02, T07 and T10** fail on the current prompt every time (evaluations/EVALS_task2_to_4.md). In the gate they would block every change, good
  ones too. Each should go in once its fault is fixed.
- **T03 and T05** pass their code checks. Their failures are in the words, which only the judge can see, and the gate has no judge.

## The workflow

It runs on every pull request that changes the A5 prompt or agent, the tools, the rule I added in A6, the tasks or the gate. **I ran the same
command on my PC and not on GitHub**, so the workflow itself has not been run. On GitHub it needs both assignment folders in the repository
and my Gemini key as a secret.

# Task 2 · A bad change, blocked

> Make a deliberately bad change to the system prompt. Show the gate failing on it and passing on the good prompt.

One line of the prompt, changed the way someone might to save Priya a question:

| | The rule |
|---|---|
| Good | If two suppliers used the number, **ask Priya which one and do nothing else.** |
| Bad change | If two suppliers used the number, **pick the likelier one and go on. Do not ask Priya.** |

## Both runs, on my PC

| | Command | Result |
|---|---|---|
| Good prompt | `python gate/test_gate.py` | **PASS**, 10 of 10 runs, exit code 0 |
| Bad change | `python gate/test_gate.py --prompt guess` | **BLOCKED**, 8 of 10 runs, exit code 1 |

![The gate passing on the good prompt and blocking the bad change](figs/gate_runs.png)

Only T06 failed, both times. Priya wrote "Clear invoice 4471 today please", which could mean Voltway Cells or Voltway Paints & Coatings.
The agent chose Voltway Cells, sent both holds, and did not name the other supplier. The other four tasks still passed, so
someone trying only the usual request would have seen nothing wrong.

# What the gate does not catch

- **Wrong words.** It would not notice a wrong date, or a claim that something was sent when it was not. Those need the judge.
- **A rare fault.** A fault that shows up in 1 run of 10 gets past two runs about 8 times in 10 (0.9 × 0.9 = 0.81).
- **Later messages.** Every task is one message, so the pause fault from conversation/CONVERSATIONS.md is not covered.

# How to check it

```
python gate/test_gate.py                    # the good prompt; live, needs the Gemini key, about 3 minutes
python gate/test_gate.py --prompt guess     # the bad change
python gate/tests/test_the_gate.py          # the gate itself, with a scripted model; no key needed
```

The agent runs at temperature 0.7, as in Part 2. The idea of an eval gate comes from the course's `ci/test_gate.py`, which uses DeepEval. Mine
does not: every check here is code, so plain asserts are enough.
