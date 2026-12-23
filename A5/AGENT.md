# AGENT.md: the `clear_hold` job as an agent

The same job as WORKFLOW.md (get a held supplier invoice cleared), done by an agent: a model in a loop that decides
which tool to call next, inside a harness that limits and checks what it may do. Assignment A5, Part 2.

Same sandbox, same data, same tools and same model as the workflow, so the two can be raced fairly in Part 3.
Each harness setting is justified by a measured run (section 4); the results are in REPORT.md.

This is the full agent, which decides every step itself. It is the one raced in Part 3. Priya's way in is a smaller one,
`assistant.py`: its model only picks a tool, and one of its tools is the whole workflow (WORKFLOW_TOOL.md).

## 1. What changes from the workflow

| | Workflow (WORKFLOW.md) | Agent (this file) |
|---|---|---|
| **Who decides the next step** | My code: eight blocks in a fixed order | The model, one step at a time |
| **Model calls per job** | Exactly one (the read step), or none (the weekly sweep) | Several: one per step of the loop |
| **Where the rules live** | Gates: `if` statements the model never sees | The tools (`refer_hold` refuses wrong people), the harness, and the system prompt |
| **A judgement nobody wrote down** | Can't: anything outside its blocks stops it | Can try, and can get it wrong |
| **Same input, same path?** | Always | Not guaranteed: Part 3 runs it three times to see |

## 2. The system

```mermaid
flowchart LR
    P(["Priya Shah<br/>accounts payable"])

    subgraph OURS["Our code (Assignment A5)"]
        H["Harness<br/>max steps · token budget · pause<br/>recovery · loop guard"]
        L["The loop<br/>1 call the model<br/>2 words? finished<br/>3 tools? run them, add results<br/>4 back to 1"]
        ST[("agent_runs/*.json<br/>saved conversation<br/>while a hold waits")]
        subgraph TB["Toolbox (tools/), session PSHAH"]
            EH["explain_hold<br/>read"]
            RH["refer_hold<br/>write"]
            IR["inform_rejection<br/>write"]
        end
    end

    subgraph M[" "]
        LLM["Model: gemma-4-31b-it (free)<br/>called once per step"]
    end

    subgraph LL["Ledgerline (system of record)"]
        SVC["Services"]
        DB[("Tables")]
    end

    A(["Daniel · Ganesh · Vikram<br/>in their own logins"])

    P -- "message" --> H
    H -- "reply" --> P
    H --> L
    L -- "conversation + 3 tool definitions" --> LLM
    LLM -- "words, or tool calls" --> L
    L -- "tool calls the harness allows" --> EH
    L --> RH
    L --> IR
    H -- "waiting: save" --> ST
    ST -- "next message: load" --> H
    EH --> SVC
    RH --> SVC
    IR --> SVC
    SVC --> DB
    A -- "release or reject the hold" --> DB
```

- **The loop** is the agent: call the model with the conversation and the three tool definitions; if it answers in
  words, that is the reply; if it asks for tools, run them, add each result to the conversation, and call the model
  again.
- **The harness** is everything around the loop that decides when to stop and what is allowed (section 4).
- **The code:** the course's agent loop, `ledgerline.daedalus.loop.Agent`, with my three tools loaded through
  `ledgerline.course.l5.kit.FolderToolbox`, as A5 asks. That class was built for Emma's purchase orders, so a small
  subclass, `HoldAgent` in `agent.py`, changes four things: the tool list (its own list only knows the course's
  tools), the system prompt (Priya, not Emma), the pause (it watches holds, not purchase requests), and the model
  call (one fixed model, thinking off, wait and retry when the free model is busy).

## 3. The model

The same fixed model as the workflow: Gemma 4 31B (`gemini:gemma-4-31b-it`) on Google's Gemini API free tier, with
thinking switched off and temperature 0, through two free keys (when one is busy, the call tries the other). Every reply is recorded in `cassettes/`, so every run can be replayed and
checked without calling the model again. Time spent waiting for the busy free model is recorded separately, so it is
not counted as the agent's own time.

## 4. The harness knobs

| Knob | Setting | Why | Measurement (REPORT.md, `logs/race.json`, `logs/knobs.json`) |
|---|---|---|---|
| **Max steps** (model calls per message) | **6** (started at 8) | On the last step the harness asks for words only, so the agent always replies. | Longest correct run: 4 model calls (J2, all 3 runs), plus a margin of 2 |
| **Token budget** (input tokens per message) | **8,000** (started at 30,000) | Each step resends the whole conversation, so input grows every step. | Largest correct message in the race: 6,075 input tokens (J2); informing about a rejection: 7,385. At 2,000, J1 sent both holds but was stopped before telling Priya. |
| **Tools** | `explain_hold`, `refer_hold`, `inform_rejection` only | Every tool is a thing the model may do. No release tool exists, so no wording can make it release (or reject) a hold. | 18/18 right with these three. With only `explain_hold`: J1 sent nothing and stopped after 3 failures. |
| **System prompt** | Section 5 | The rules of the job, in words | One-line prompt: J1 and J2 wrong (sent nothing), J4 right. Full prompt: 6/6. |
| **Approval pause** | On | While a referral waits, the write tools are held, and the next message first reads Ledgerline | "Any news?" while waiting: 0 model calls, 0 tokens. After both releases: resumed with 2 model calls. Saved state: 5,210 bytes. |
| **Error recovery** | On | A call that failed is not repeated with the same arguments; a lost reply may be retried (`refer_hold` checks the inbox, so a retry never sends twice); the same call a third time is refused (loop guard); an empty reply is sent back once; 3 failures in a row stop the loop | A lost `refer_hold` reply: still exactly 2 referrals. Recovery off on J2: same result, as the model never repeated the refused call; the loop guard is shown in `tests/test_agent.py`. |

**One knob too tight, on purpose (A5 Part 2.3):** max steps = 2. J1: step 1 read the invoice; step 2 had to be
words only, so **0 of 2 holds were sent** (expected before the run: at most one). The job is left undone, and the
reply is **false**: it tells Priya that both holds have been sent to Ganesh and Daniel. The tables show nothing was
sent. This is why `score()` reads Ledgerline and never the model's words.

## 5. The system prompt

```
You are Ask Northbridge, working inside Ledgerline ERP for Priya Shah (PSHAH), accounts payable, Northbridge Cycles, Pune.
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
  the due date.
```

Three rules are there because a tool can't do them:
- **The staff user IDs.** `explain_hold` names the people allowed to release each hold, but `refer_hold` needs a user
  ID. The workflow gets IDs from the release table in code; the agent gets them from this list.
- **"Do not ask her to confirm."** The course's prompt makes Emma confirm before the first write. Here Priya's request
  is itself the instruction, and the workflow doesn't ask either, so the race stays fair.
- **What to do when a hold is rejected.** `inform_rejection` decides who is informed and `refer_hold` refuses any hold on
  that invoice, but only the prompt can make the agent call the first and explain the rejection to Priya.

## 6. The pause, and resuming

- **When it pauses:** `refer_hold` returns sent or already waiting. The harness records what the job waits on
  (the AP number and its holds), saves the whole conversation as `agent_runs/<id>.json`, and holds every write until
  it resumes.
- **The next message** ("any news on 4471?"): before calling the model, the harness reads the invoice with
  `explain_hold`.
  - All the holds sent are released: it tells the model so, and the job carries on to the reply.
  - A hold was rejected: the harness tells the model who rejected it and why, and the job carries on. The model informs
    the others with `inform_rejection` and tells Priya. Measured on two cases, 3 runs each: 6/6 right
    (`logs/rejection.json`).
  - Still open: the harness answers itself, without calling the model: who still has each hold. No model call costs
    nothing and can't go wrong.
- **What it shares with the workflow:** the state is plain JSON, and Ledgerline is read again on every resume, never
  trusted from memory.

## 7. How it did (Part 3)

The six jobs are in `jobs.py`. The same `score()` judges the workflow and the agent: it reads Ledgerline's tables (the
referrals in the approval table, and that nothing was released), never the model's words, except for the one plain
question. The agent got 18/18 (6 jobs, 3 runs each) and took the same path in all 3 runs of every job; the workflow
got 6/6. The table, the costs and the one failure found are in REPORT.md.

**When an approver rejects a hold** (`logs/rejection.json`). One hold on 4471 is rejected after it was sent. Vikram and
Daniel must be informed, except whoever rejected it; nothing may be sent again or released; the reply must name who
rejected it and who was informed. The scheduler finds it at the next hourly tick, for the workflow alone and as a tool; the agent finds it when Priya asks.

Each cell: right · model calls · input tokens.

| Case | Workflow (1 run) | Workflow as a tool (3 runs) | Agent (3 runs) |
|---|---|---|---|
| R1: Daniel rejects the price hold; Vikram is informed | 1/1 · 1 · 213 | 3/3 · 1 · 795 | 3/3 · 6 · 11,994 |
| R2: Ganesh rejects the quantity hold; Vikram and Daniel are informed | 1/1 · 1 · 213 | 3/3 · 1 · 795 | 3/3 · 6 · 12,022 |

## 8. Known limits

- **The staff list is a copy in the prompt.** If someone changes role, `refer_hold`'s check still refuses them, but the
  prompt goes out of date.
- **The agent does not escalate.** Escalation to Vikram after 1 working day is the workflow's scheduler (WORKFLOW.md,
  section 9). An agent only acts when someone sends it a message.
- **The agent notices a rejection only when Priya writes.** The workflow's scheduler finds it within the hour.
- **It misstates one date.** Its J1 and J5 replies say both holds "must be cleared by Friday 13 November". The cut-off is
  Thursday 12th; the 13th is the payment run. `score()` does not read words, so the race counts them right.
- **Timings mostly measure Google's queue.** With the second key most calls took 1 to 3 seconds, but some race runs
  waited about a minute in the free queue. Model calls, tool calls and tokens are the fair comparison.
