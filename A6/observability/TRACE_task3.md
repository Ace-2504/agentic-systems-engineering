# TRACE_task3.md: one failure explained, and what stays out of the spans

A6, Part 1, task 3.

> Find one failure, or one odd behaviour, in a trace. Show the span that explains it and say in three sentences what
> happened and why. Say what you put in the spans and what you kept out (personal data, secrets), and how.

## 1. The failure: the wrong deadline

J1: "Get Voltway Cells' invoice 4471 cleared." The trace is `691b67c178a132e43e060b6947e508c2` in Langfuse.

### The spans that explain it

| Span | What it shows |
|---|---|
| `explain_hold`, output | `"last_run": "2026-11-13"`, `"cutoff": "2026-11-12"` |
| Last `chat`, output | "Both must be cleared by **Friday 13 November 2026** to ensure payment by the due date." |

![J1's explain_hold span in Langfuse: last_run is 2026-11-13 and cutoff is 2026-11-12](figs/langfuse_J1_dates.png)

This is the `explain_hold` span. Under `payment`, `last_run` is 13 November, the day of the payment run, and `cutoff` is
12 November, the last day to release the holds.

### What happened and why

The agent told Priya to clear the holds by Friday 13 November, but the last day to do it is Thursday the 12th. The tool had
returned both dates correctly, and the model gave the day of the payment run instead of the cut-off. Nothing sent to the
model says what `cutoff` means: the system prompt asks only for "the date it must clear by", and the tool's description mentions
only "the last Friday run".

### Testing the reason

I ran J1 and J5 again, live, with one rule added to the end of the agent's **system prompt**. Priya's messages were the same,
and nothing else changed:

> The date to give is payment.cutoff from explain_hold. payment.last_run is the day of the payment run, not the deadline.

<details>
<summary><b>Click to see the full system prompt</b></summary>

The A5 system prompt, word for word:

```text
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

The rule added at the end for this test:

```text
- The date to give is payment.cutoff from explain_hold. payment.last_run is the day of the payment run, not the deadline.
```

</details>

| Job | System prompt as it was | With the rule added | Right date | Job still done right |
|---|---|---|---|---|
| J1 | 13 November | **12 November** | 12 November | yes |
| J5 | 13 November | **12 November** | 12 November | yes |

With the system prompt as it was, the agent gave this date in three turns sent to Langfuse, and it was wrong in all three:
J1, J5 and the masking test in section 2. The full replies of J1 and J5 are in `logs/task3_date_test.json`. The A5
agent is unchanged. The evals in Part 2 use the system prompt with the rule (`evaluations/prompt.py`). A5's scoring marked these replies right, because it checks who the holds were sent
to and not the date.

## 2. What is in the spans, and what is kept out

| | What | What happens to it |
|---|---|---|
| **Put in** | Priya's message, the reply, the prompt, each tool's arguments and result | Sent, after masking |
| **Put in** | Login IDs, invoice numbers, amounts, dates, supplier names | Sent as they are: a run can't be understood without them |
| **Put in** | Tokens, cost, times, errors, the four labels | Sent as they are |
| **Kept out** | Staff names | Replaced with the login ID: `Priya Shah` becomes `PSHAH` |
| **Kept out** | E-mail addresses, and phone, card, bank and tax numbers | Replaced with `[email]`, `[phone]` and so on |
| **Kept out** | API keys | The whole span is held back, and the run stops with a message |

### How

```
span finishes ─┬→ logs/ on my PC, complete
               └→ key check → masking → Langfuse
```

- **Where:** in `langfuse_sender.py`, so it happens before anything leaves the PC. My own logs stay complete.
- **Everywhere in the span:** input, output, error message and labels all go through `masking.py`.
- **Staff names** are looked up in Ledgerline's user list, not typed into the code, so a new employee is covered.
- **Keys** are compared with the ones in my `.env` files.

### Proof

I sent one message with a made-up e-mail address and phone number, then read the trace back through Langfuse's API:

![Langfuse's answer: the e-mail and phone number arrived masked, and no staff names arrived](figs/langfuse_masking.png)

| In the trace | My own log | Langfuse |
|---|---|---|
| The e-mail address | 10 times | 0 |
| The phone number | 10 times | 0 |
| Staff names | 60 times | 0 |

They appear so often because every model call resends the whole conversation. All 7 spans came back exactly as sent, after
masking. The trace is `b0923485557787fd14a39e0d957531eb`, and Langfuse's full answer is in `logs/task3_masking.json`.

### Limits

- A person who is not in Ledgerline, such as a supplier's contact, is not recognised by name. Their e-mail address and
  phone number are masked.
- A login ID still points to one person for anyone who has the staff list.
- The seven traces from task 2 were sent before the masking existed, so they show staff names. All names are made up.
