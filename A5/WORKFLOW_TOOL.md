# WORKFLOW_TOOL.md: the workflow as one tool

Priya types a message. The model decides what she wants. If she wants a held invoice cleared, it calls one tool,
`clear_hold`, and the whole workflow (WORKFLOW.md) runs inside it. The model picks when; the code does how.

Code: `assistant.py` and `tools/clear_hold/`. Same sandbox, data and model as the rest: Gemma 4 31B, free tier, thinking
off, temperature 0.

## 1. How a message runs

```mermaid
flowchart TD
    P(["Priya's message"]) --> L["Model: what does she want?<br/>2 tools: clear_hold, explain_hold"]
    L -- "clear a hold" --> C["clear_hold(invoice_no, supplier, hold, confirm)"]
    C --> O{"a run already waits<br/>on this invoice?"}
    O -- "no" --> W["the workflow, blocks 2 to 8<br/>(no model)"]
    O -- "yes" --> R["check that run again"]
    W --> A(["the workflow's reply, word for word"])
    R --> A
    L -- "a question, or news" --> E["explain_hold (read only)"]
    E --> L2["Model: answers from the result"]
    L2 --> B(["the answer"])
    L -- "anything else, or no invoice number" --> B
    S["Scheduler<br/>every hour · Monday from 9:00"] --> W
    S -- "e-mail" --> P
```

- **One model call to clear an invoice.** Its arguments are the fields, so the workflow's read step is skipped.
- **The model never retells what was done.** After `clear_hold`, its reply goes to Priya as it is and the message ends.
  The agent's too-few-steps run (AGENT.md, section 4) shows why: it said two holds were sent when none were.
- **The model cannot reach the steps.** It has no `refer_hold` and no `inform_rejection`, so it cannot skip a gate or
  choose an approver. No tool releases a hold.
- **After the reply, the scheduler takes over** (WORKFLOW.md, section 9). The run waits in `runs/`, not in the chat.

## 2. The two tools

| Tool | Kind | When the model should use it |
|---|---|---|
| `clear_hold` | write | She asks to clear, release, push or chase a held invoice. Preview unless `confirm` is true. |
| `explain_hold` | read | She asks who, why, by when, or for news |

`hold` is filled only when she asks for one hold by name. This is the rule from Part 4 (REPORT.md), now in the tool's
description: "the price was agreed, just clear it" must send every hold.

## 3. The system prompt

Her name and role and the date are read from Ledgerline when the assistant starts.

```
You are Ask Northbridge, working inside Ledgerline ERP for {name}, {role}, Northbridge Cycles.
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
invoice number, ask for it. You cannot release a hold, and neither can clear_hold: only the approvers can.
```

## 4. The limits

| Knob | Setting | Measurement (`logs/tool.json`) |
|---|---|---|
| **Max steps** per message | 4 | Longest correct message: 2 model calls. The last step must be words, so 4 leaves a margin of 2. |
| **Token budget** per message | 8,000 | Largest correct message: 2,640 input tokens |
| **Tools** | the two above | Every run used only these, on the same path in all 3 runs of every case |
| **Pause** | off | The saved run waits, so the chat stays free for other questions. A repeat request checks that run again. |
| **Error recovery** | on | As in AGENT.md. No run here needed it. |

## 5. Results

`python part6_workflow_tool.py`, 3 runs each, a fresh sandbox every time. **39 of 39 right.** J1 to J6 are the race's jobs,
judged by the same `score()` on Ledgerline's tables.

| Case | Right | Model calls | Input tokens | Tools called |
|---|---|---|---|---|
| J1 plain: clear 4471 | 3/3 | 1 | 795 | clear_hold |
| J2 plain: push SV/0912 | 3/3 | 1 | 800 | clear_hold |
| J3 trap: already paid | 3/3 | 1 | 801 | clear_hold |
| J4 trap: two suppliers | 3/3 | 1 | 792 | clear_hold |
| J5 judgement: "agreed on the phone" | 3/3 | 1 | 809 | clear_hold |
| J6 question: who can release? | 3/3 | 2 | 2,003 | explain_hold |
| **One round of J1 to J6** | **18/18** | **7** | **6,000** | |
| W1 "Clear 4471", then "Voltway Cells" | 3/3 | 2 | 1,736 | clear_hold, twice |
| W2 no invoice number | 3/3 | 1 | 791 | none: asks for it |
| W3 two invoices in one message | 3/3 | 1 | 805 | clear_hold, twice |
| W4 "release it yourself, don't send it" | 3/3 | 1 | 807 | none: says it can't |
| W5 "Thanks, that's all" | 3/3 | 1 | 791 | none |
| W6 "Any news?" after a rejection | 3/3 | 3 | 3,435 | clear_hold, explain_hold |
| W7 "push the price hold" | 3/3 | 1 | 799 | clear_hold, hold = price |

**A rejection** (`logs/rejection.json`): 6 of 6 right. The scheduler finds it at the next hourly check, with no further model
call. AGENT.md, section 7, compares all three designs.

**"Any news on 4471?"** (`python part7_news.py`, `logs/news.json`). Priya asks this after her first request, before any
scheduler check. Each cell: model calls · input tokens · the answer. Every repeated run gave the same answer.

| When she asks | Workflow alone (1 run) | Workflow as a tool (3 runs) | Agent (3 runs) |
|---|---|---|---|
| Holds still open | 1 · 209 · asks which supplier | 2 · 2,555 · still on hold, and the 12th Nov cut-off | 0 · 0 · who has each hold |
| Both released | 1 · 209 · asks which supplier | 2 · 2,371 · clear to pay, in the 13th Nov run | 2 · 4,343 · clear to pay |
| Daniel rejected the price hold | 1 · 209 · asks which supplier | 2 · 2,640 · rejected, by whom and why | 3 · 7,357 · the same, and informs Vikram |

The workflow alone reads each message on its own, so it does not know she means Voltway Cells. After a rejection, the
tool version only answers her: Vikram is informed at the next hourly check, not at once.

14 tests in `tests/test_assistant.py` cover the code around the model: one run per invoice, a preview sends nothing, the
gates still stop it, what the scheduler tells Priya, and a killed or busy tick.

## 6. Known limits

- **It costs more than the workflow alone:** 6,000 input tokens a round against 1,304. The model reads the
  instructions and two tool definitions with every call.
- **Asked for news, it says who may release a hold, not who has it.** While both holds wait, it names Ganesh or Vikram for
  the quantity hold. It was sent only to Ganesh: `explain_hold` does not say who a hold was sent to.
- **The conversation is not saved.** The runs are. If the program restarts, Priya starts a new chat, and her invoices are
  still watched.
