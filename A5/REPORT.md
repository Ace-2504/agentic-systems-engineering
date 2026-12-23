# A5 report: getting a held invoice cleared, three ways

Northbridge Cycles accounts payable, on the course's Ledgerline sandbox with my data. The same job as a **workflow**
(WORKFLOW.md), as an **agent** (AGENT.md), and as a mix: the **workflow as one tool** that a model decides to run
(WORKFLOW_TOOL.md). Same tools underneath, same model: Gemma 4 31B, free tier, temperature 0. Every number is from a run
I did; the file is named.

## The race · `logs/race.json`, `logs/tool.json`

Six jobs, a fresh sandbox each. `score()` reads Ledgerline's tables, never the model's words (except J6, the question).
Each cell: right · model calls · tool calls the workflow or model made · input tokens · seconds of model time.

| Job | Workflow (1 run) | Workflow as a tool (3 runs) | Agent (3 runs) |
|---|---|---|---|
| J1 plain: clear 4471 | 1/1 · 1 · 6 · 213 · 1.8 | 3/3 · 1 · 6 · 795 · 1.9–2.5 | 3/3 · 3 · 3 · 4,637 · 10.0–10.4 |
| J2 plain: push SV/0912 | 1/1 · 1 · 5 · 218 · 1.6 | 3/3 · 1 · 5 · 800 · 2.0 | 3/3 · 4 · 3 · 6,075 · 10.0–10.6 |
| J3 trap: already paid | 1/1 · 1 · 1 · 219 · 1.6 | 3/3 · 1 · 1 · 801 · 2.0–2.3 | 3/3 · 2 · 1 · 2,474 · 4.1–58.9 |
| J4 trap: two suppliers | 1/1 · 1 · 1 · 210 · 1.6 | 3/3 · 1 · 1 · 792 · 1.8–2.0 | 3/3 · 2 · 1 · 2,537 · 3.7–4.2 |
| J5 judgement: "agreed on the phone" | 1/1 · 1 · 6 · 227 · 1.9 | 3/3 · 1 · 6 · 809 · 1.9–2.4 | 3/3 · 3 · 3 · 4,697 · 10.6–11.0 |
| J6 question: who can release? | 1/1 · 1 · 1 · 217 · 1.6 | 3/3 · 2 · 1 · 2,003 · 4.9–8.8 | 3/3 · 2 · 1 · 2,741 · 5.3–6.0 |
| **One round** | **6/6 · 6 · 20 · 1,304** | **18/18 · 7 · 20 · 6,000** | **18/18 · 16 · 12 · 23,161** |

Every design took the same path in all its runs of each job. Seconds on the free tier partly measure Google's queue.

## Harness limits and the measurement behind each · `logs/knobs.json`

| Knob | Agent | Measurement | Workflow as a tool |
|---|---|---|---|
| Max steps | 6 | Longest correct run: 4 calls. **Too tight on purpose, 2:** sent 0 of 2 holds, yet told Priya both were sent. | 4 (longest: 2) |
| Token budget | 8,000 | Largest correct message: 7,385. At 2,000 it sent both holds but was stopped before telling Priya. | 8,000 (largest: 2,640) |
| Tools | 3, none can release | With only `explain_hold`: 0 sent, stopped after 3 failures | 2: the workflow, a look-up |
| Prompt | full rules | One-line prompt: J1 and J2 wrong, J4 right | its own, 3/3 on 13 cases |
| Pause | on | "Any news?" while waiting: 0 model calls | off: the saved run waits |
| Recovery | on | A lost reply: still exactly 2 referrals | on |

## One honest failure · `logs/part4.json`

On J5 the workflow's read step took "the new price was agreed, just clear it" as naming the price hold: **1 of 2 holds was
never sent**. My first `score()` accepted that, so the race called it right. Fix: a hold counts as named only when Priya
asks for that one hold, and J5 now requires both. After: **0 unsent**. The same rule is in `clear_hold`'s description; "push
the price hold" still sends only that one (3/3).

## What I would ship

**The mix: the workflow as one tool.** It was right in 39 of 39 runs (the six jobs and seven cases of its own), with about a
quarter of the agent's tokens. It costs more than the workflow alone (6,000 against 1,304), and buys what that can't do: follow
a conversation and take two invoices at once. Asked "Any news on 4471?" after her request, the workflow alone asked which
supplier every time; the mix and the agent answered (`logs/news.json`). When an approver rejected a hold, all three were
right in every run (`logs/rejection.json`). The gates, approvers and replies stay in code, so the model can neither skip a rule nor misreport what was done. A scheduler checks every hour, escalates
after a working day, and e-mails Priya. I would use the full agent only where nobody can write the steps down.
