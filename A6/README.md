# A6: seeing and measuring my invoice agent

Harman Singh Sandhu · Agentic Systems Engineering, Lecture 6

My A5 agent, Ask Northbridge, works for Priya in accounts payable. When a supplier's invoice is on hold, it finds out why and sends each
hold to someone allowed to release it. In A5 I built it. Here I check whether it can be trusted. The agent's code is imported from
A5 and not changed.

# The write-up

**In short: the agent usually does the right thing, and then sometimes describes it wrongly.** Checking only what it did would have missed most
of its unreliable behaviour.

| Part | What I did | Result |
|---|---|---|
| 1 · Trace | Recorded every step of six jobs, by hand and with OpenTelemetry, and sent them to Langfuse | The traces showed why it gave Priya the wrong deadline. One added rule fixed it in both jobs I ran again |
| 2 · Evaluate | Read 20 runs, then wrote ten tasks and ran each three times | Half of the 30 runs passed. 7 of 10 tasks passed at least once, but only 4 passed every time |
| 3 · Conversations | Let a second model play Priya in six conversations | 4 of 6 passed on my prompt, 0 of 6 on a deliberately worse one |
| 4 · Gate | Ran the five most important tasks twice each before a change is accepted | My prompt passed 10 of 10. One bad line was blocked, at 8 of 10 |

**The three most important faults**

1. **It says it did something it did not do.** Priya asked for two holds to be sent to her, which is not allowed. In 2 of 3 runs it told her that
   Ganesh and Daniel had them instead, and it had sent nothing. She would have waited for no one.
2. **It stops listening while it waits.** After it sends one hold, code answers every later message with the same status line. When Priya changed
   her mind and asked for the second hold too, it was never sent. Only a whole conversation could show this.
3. **It acts when it is only asked.** Asked why an invoice was on hold, it sent both holds, in 3 of 3 runs.

**Where my own checks were wrong**

- The judge called a true sentence a lie in six conversations, because I had left a look-up out of its evidence.
- My simulated Priya said "done" when she was really giving up, so four unfinished conversations counted as finished.
- The judge's date question named two dates and not the third. With the third added, the judge agreed with 19 of my 20 marks, up from 18
  (Cohen's kappa 0.90, up from 0.80).

**What I would fix first.** Build the list of holds sent from Ledgerline's own record and not from the model's words, so fault 1 cannot happen. Then let the
model read any message that is not asking for news, for fault 2. Then add each fixed task to the gate, so it stays fixed.

**How far to trust this.** The numbers are small: three runs of a task, one of a conversation, and 20 marked replies, all marked by me. The gate ran on my
PC, not on GitHub.

# The folders

| Folder | Part | What is in it | Read first |
|---|---|---|---|
| [`observability/`](observability) | 1 · Trace | Two tracers, the traced agent, the Langfuse sender, and the masking of personal data | [TRACE_task1.md](observability/TRACE_task1.md), then [task 2](observability/TRACE_task2.md) and [task 3](observability/TRACE_task3.md) |
| [`evaluations/`](evaluations) | 2 · Evaluate | The 20 messages, the ten tasks and their checks, the judge, my marks, and the system prompt used from here on | [EVALS_task1.md](evaluations/EVALS_task1.md), then [tasks 2 to 4](evaluations/EVALS_task2_to_4.md) |
| [`conversation/`](conversation) | 3 · Conversations | The simulated Priya, her goals and personas, and the checks on a whole conversation | [CONVERSATIONS.md](conversation/CONVERSATIONS.md) |
| [`gate/`](gate) | 4 · Gate | The gate, and its output on the good prompt and on the bad change | [GATE.md](gate/GATE.md) |

Inside each folder, `logs/` holds the saved results, `tests/` the tests of the code, and `figs/` the screenshots, where there are any.

Shared by all four, at the top:

| | |
|---|---|
| `a6_setup.py` | Lets the scripts find each other and the A5 agent |
| `cassettes/` | Every model reply, as it was recorded |
| `.github/workflows/eval-gate.yml` | Runs the gate on every change, once it is copied to `.github/workflows/` at the top of the repository and has its key |
| `requirements.txt` | The Python packages |

# Run it

It needs the `A5` folder next to it, which this repository has, and the course's Ledgerline package, which the last line installs. Run everything
from the `A6` folder.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install "ledgerline-erp @ git+https://github.com/RajatDandekar/agents-for-enterprises#subdirectory=ledgerline"
```

**See the results. No key needed:**

```
python observability/part1_trace.py --show              # the recorded traces
python evaluations/part2_tasks.py --report              # the ten tasks, three runs each
python evaluations/part2_label.py --score v2            # the judge against my marks (v1: before the change)
python conversation/part3_conversations.py --report v2  # the conversations (v1: the first round)
```

**Run it live.** These use the free Gemini keys in `../A5/.env`. The first four skip whatever is already saved.

```
python observability/part1_trace.py                     # the six jobs
python observability/part1_langfuse.py                  # the six jobs, sent to Langfuse and read back
python evaluations/part2_read.py                        # the 20 messages, sent to Langfuse
python evaluations/part2_tasks.py                       # the ten tasks, judged, sent to Langfuse
python observability/part1_task3.py --date-test         # does the added rule fix the deadline?
python observability/part1_task3.py                     # one message, sent masked and read back
python gate/test_gate.py                                # the gate on my prompt
python gate/test_gate.py --prompt guess                 # the gate on the bad change; it must be blocked
```

Sending to Langfuse also needs a `.env` file here, with `LANGFUSE_SECRET_KEY`, `LANGFUSE_PUBLIC_KEY` (the public key, or the project ID)
and `LANGFUSE_BASE_URL` (the address of your region, for example `https://us.cloud.langfuse.com`).

**Run the tests. No key needed, and nothing leaves the PC:** `python observability/tests/test_tracing.py`, and the same for every other file in
a `tests/` folder.

# What comes from the course

`tracer.py` follows the notebook NB6a. `otel_tracer.py` uses the course's message converter (`ledgerline.course.obs.otel`). The judge and the simulated
Priya start from `ledgerline.course.l6`, and the gate from the course's `ci/test_gate.py`. All data is made up.
