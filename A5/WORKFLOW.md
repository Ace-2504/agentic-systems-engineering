# WORKFLOW.md: `clear_hold`

A workflow that gets a held supplier invoice cleared: it finds the invoice, sends each open hold to a person allowed to release it, waits until they do, and tells Priya where things stand.

Built on my capstone (`A1/CAPSTONE.md`) and the course's Ledgerline sandbox with my data (`capstone_seed.py`). The sandbox date is Monday 26th October 2026.

## 1. The job

| | |
|---|---|
| **Who asks** | Priya Shah (accounts payable), in her own Ledgerline login (`PSHAH`) |
| **What she says** | "Get Voltway's invoice 4471 cleared" |
| **How often** | When Priya asks, and once a week for every held invoice (the Monday sweep). Section 9 lists the three ways in. |
| **What "done" means** | Every open hold on the invoice is released in Ledgerline by a person allowed to release it, and the invoice is clear to pay |
| **What the workflow never does** | Release a hold itself. Releasing needs the right person's recorded authority (capstone never-event 1). So the toolbox has no release tool at all. |

## 2. The system

```mermaid
flowchart LR
    P(["Priya Shah<br/>accounts payable"])

    subgraph OURS["Our code (Assignment A5)"]
        AS["Assistant (assistant.py)<br/>the model decides; clear_hold<br/>runs the workflow"]
        WF["Workflow runner<br/>runs the blocks in order"]
        RUNS[("runs/*.json<br/>saved runs that are waiting")]
        SCH["Scheduler<br/>hourly tick · Monday sweep"]
        subgraph TB["Toolbox (tools/), session PSHAH"]
            EH["explain_hold<br/>read · built in A4"]
            RH["refer_hold<br/>write · new in A5"]
            IR["inform_rejection<br/>write · new in A5"]
        end
    end

    subgraph M[" "]
        LLM["Model: gemma-4-31b-it (free)<br/>picks a tool, or reads words to fields"]
    end

    subgraph LL["Ledgerline (system of record)"]
        SVC["Services<br/>ap_inv_list · ap_inv_get · usr_get<br/>po_pending_appr · ap_hold_refer · ntf_send"]
        DB[("Tables<br/>ap_inv · ap_hold_log<br/>approval · app_user")]
        REL["FIN-AP-03 Release<br/>ap_hold_release"]
    end

    A(["Daniel Okafor · Ganesh Pawar · Vikram Nair<br/>in their own logins"])

    P -- "request" --> AS
    AS -- "message + 2 tools" --> LLM
    AS -- "clear_hold" --> WF
    AS -- "a question" --> EH
    WF -- "reply, word for word" --> P
    P -. "on its own (the race)" .-> WF
    WF -. "read step only" .-> LLM
    WF --> EH
    WF --> RH
    WF --> IR
    WF -- "waiting: save" --> RUNS
    RUNS -- "resume: load" --> WF
    SCH -- "each tick: resume waiting runs" --> RUNS
    SCH -- "Monday: start a run per held invoice" --> WF
    SCH -- "e-mail: finished runs, Monday list" --> P
    EH --> SVC
    RH --> SVC
    IR --> SVC
    A -- "or rejects it, with a reason" --> REJ[("rejections/*.json")]
    REJ --> EH
    SVC --> DB
    A -- "releases the hold" --> REL
    REL --> DB
```

**What each part does:**
- **Workflow runner:** runs the blocks in section 3, one after another. Each block reads named facts and adds new ones. It is plain Python: no model decides the order.
- **Assistant:** Priya's way in. The model decides whether to run this workflow, which it sees as one tool, `clear_hold`, or to answer a question. WORKFLOW_TOOL.md describes it.
- **Model:** through the assistant, it picks the tool and passes the invoice number and supplier, so block 1 is skipped and no model runs inside the workflow. When the workflow is started on its own, as in the race, the model is used once, in block 1, to turn Priya's words into fields. Every later step is code. It is **one fixed model**, Gemma 4 31B (`gemini:gemma-4-31b-it`), reached through Google's Gemini API free tier and used by both the workflow's read step and the agent in Part 2. Free tier only: two keys from two Google projects, neither with a billing account, so Google can't charge; past the free limits it just refuses, and the call tries the other key or waits.
- **Toolbox:** the only way the workflow touches Ledgerline. It runs in Priya's own session, so Ledgerline checks her permissions on every call.
- **Saved runs:** when a hold is waiting for someone, the whole run is saved as one JSON file and the runner stops. Nothing is kept in memory, so a run can wait for days.
- **Approvers:** release holds on their own screen (FIN-AP-03), in their own login. The workflow only reads the result.
- **Scheduler:** wakes up every hour, resumes the waiting runs, starts the weekly sweep on Mondays from 9:00, and e-mails Priya what she has not been told (section 9).

## 3. The blocks

```mermaid
flowchart TD
    S(["Priya's message,<br/>workflow on its own"]) --> B1["1 · read<br/>model step"]
    B1 --> B2["2 · explain<br/>explain_hold"]
    T(["clear_hold tool<br/>(the assistant)"]) -- "fields already known" --> B2
    M(["Scheduler, Monday from 9:00<br/>one run per held invoice"]) --> B2
    B2 --> G1{"3 · gate:<br/>exactly one invoice found?"}
    G1 -- "none, or two suppliers" --> X1(["stop: no such invoice, or ask which supplier"])
    G1 -- "yes" --> Q{"3 · did Priya ask to clear it,<br/>or only ask a question?"}
    Q -- "only a question" --> R1(["reply: the holds and who can release them<br/>(nothing sent)"])
    Q -- "clear it" --> G2{"4 · gate<br/>on hold?"}
    G2 -- "no" --> X2(["stop: not on hold, say its status"])
    G2 -- "yes" --> G3{"5 · gate:<br/>someone allowed to<br/>release each hold?"}
    G3 -- "no one for a hold" --> X3(["stop: nobody allowed, pass it to<br/>Vikram Nair (financial controller)"])
    G3 -- "yes" --> B6["6 · send each hold to its person<br/>(refer_hold); skip any<br/>already in their inbox"]
    B6 --> B7A{"7 · approval<br/>any hold rejected?"}
    B7A -- "yes" --> X4(["stop: inform Vikram Nair (financial controller)<br/>and the purchase manager; tell Priya"])
    B7A -- "no" --> B7{"7 · approval<br/>every hold released?"}
    B7 -- "not yet" --> W[("save run as JSON, stop")]
    W --> H["Scheduler, every hour"]
    H -. "resume: read Ledgerline again" .-> B7A
    B7 -- "waiting 1 working day" --> E["escalate once:<br/>refer to Vikram Nair"]
    E --> W
    B7 -- "yes" --> R2(["8 · reply: released, clear to pay<br/>(e-mailed if the scheduler finds it)"])
```

| # | Block | Kind | Reads | Adds | What it does |
|---|---|---|---|---|---|
| 1 | `read` | model | `text` | `invoice_no`, `supplier`, `hold_hint`, `wants_clear` | One model call turns Priya's words into fields. It never guesses a field she didn't give: it uses null. |
| 2 | `explain` | tool | `invoice_no`, `supplier` | `ap_no`, `status`, `holds`, `payment`, `matches` | `explain_hold`: the invoice, every open hold, what is wrong, who may release each one, and the payment dates |
| 3 | `found` | gate | `ap_no`, `matches` | | Stop if no invoice was found, or if two suppliers used the number (say which, and ask) |
| | *(end of 3)* | | `wants_clear` | | Part of block 3: if Priya only asked a question, reply with the holds and who may release them. Nothing is written. Through the assistant, a question never reaches the workflow. |
| 4 | `on_hold` | gate | `status`, `holds` | | Stop if the invoice has no open hold (clear to pay, paid, cancelled). Say its status. If Priya named one hold ("push the price hold"), keep only that hold; stop if it isn't open. Also stop if a hold was already rejected. |
| 5 | `releaser` | gate | `holds` | `refer_to` | For each hold, pick the first person on its release list who still has the role and **did not enter the invoice**. It asks `refer_hold` for a preview (nothing is sent), so the gate and the tool apply exactly the same rules. Stop if any hold has nobody. |
| 6 | `refer` | tool | `ap_no`, `holds`, `refer_to` | `referrals` | `refer_hold`, once for each hold. If that hold is already waiting in that person's inbox, it does not refer again. |
| 7 | `approval` | approval | `ap_no` | `released`, `rejected` | Reads the invoice again (`explain_hold`). Any hold rejected: inform the financial controller and the purchase manager (`inform_rejection`), tell Priya, and stop. All holds released: carry on. Any still open: save the run and stop. After 1 working day: escalate once to Vikram Nair. |
| 8 | `reply` | reply | all | | Tells Priya what happened, from the facts. No model. |

**The block list, in the same shape as the course's `SHIPPED_BLOCKS`:**

```python
DEFAULT_OPTS = {"retries": 1, "on_fail": "stop", "stop_days": 0}
CLEAR_HOLD_BLOCKS = [{"block": b, **DEFAULT_OPTS} for b in
                     ["read", "explain", "found", "on_hold", "releaser", "refer", "approval", "reply"]]
CLEAR_HOLD_BLOCKS[6]["stop_days"] = 1      # approval: escalate to Vikram after 1 working day
```

**The read step's prompt:**

```
Today is Monday 26 October 2026. Turn Priya's message into fields. Reply with one JSON object and nothing else:
{"wants_clear": true if she asks to clear, release, push or chase a hold, false if she only asks a question,
 "invoice_no": the invoice number as she wrote it (e.g. 4471, SV/0912, AP/2026/03390), or null,
 "supplier": the supplier's name as she wrote it, or null,
 "hold_hint": "price", "quantity", "receipt" or "duplicate" only if she asks about that one hold by name (e.g. "the price hold"); a message that only mentions a price, a quantity or a receipt does not name a hold; else null}
Never guess a field she did not give: use null.
```

This is version 2 of the prompt: version 1 read "the new price was agreed... just clear it" as naming the price hold, so the quantity hold was never sent (A5 Part 4, REPORT.md). The prompt is sent to that model with temperature 0 and thinking switched off, and every reply is recorded in `cassettes/`, so a run can be replayed and checked without calling the model again.

## 4. The gates

A gate is code that stops the run. It is not a line in the prompt, because the model can be talked out of a prompt, but not out of an `if`.

| Gate | The rule | Why a gate and not a prompt line |
|---|---|---|
| 3 · `found` | Act on exactly one invoice | Two suppliers sent an invoice numbered 4471. A guess would chase the wrong supplier's hold. |
| 4 · `on_hold` | Only an invoice that is on hold is referred | Referring a paid invoice sends a manager a pointless task and makes Priya think it was stuck. |
| 5 · `releaser` | Each hold goes only to someone on its release list who still has the role, and never to the person who entered the invoice | Ledgerline checks the release list (`ERR-AP-0306`), but it does **not** stop the person who entered an invoice from releasing a hold on it. Separation of duties has to live in our code. |

**What is deliberately not a gate:** "release it, Voltway says the price was agreed on the phone". The workflow has no release tool, so no wording can make it release anything. Daniel still gets the referral, with the note, and decides himself.

## 5. The approval step

| | |
|---|---|
| **What it reads** | The invoice again, through `explain_hold`: every hold's `released_on` |
| **All holds released** | Carry on to the reply. The invoice is now clear to pay (or waiting for the cost-centre owner, for an invoice with no order). |
| **Any hold still open** | Save the run as `runs/<run id>.json` and stop with status `waiting`. The saved size is recorded on the run. |
| **Resume** | `resume(run)` loads the JSON and runs block 7 again. It reads Ledgerline, never the old facts, so a release done while the run slept is seen. |
| **Escalation** | If a hold is still open 1 working day after it was referred, refer it once to Vikram Nair (who may release any hold), and keep waiting. The capstone's target is "the holds clear in a day". Vikram gets one task per invoice, even when two holds are open: his inbox can't tell holds apart (section 10). |
| **Rejection** | Ledgerline has no "refuse" for a hold referral, so an approver rejects with `rejections.reject()` in their own session, and it is kept in `rejections/*.json`. It is refused unless the hold is open, was sent to them, is theirs to decide, and has a reason. `explain_hold` then shows the hold as rejected. The step informs Vikram Nair (financial controller) and Daniel Okafor (purchase manager), except whoever rejected it, tells Priya who rejected it and why, and ends the run. The invoice stays on hold. |
| **Missed run warning** | If the cut-off for the last run before the due date has passed while waiting, the reply says the invoice will be paid late. 4471: cut-off Thursday 12th Nov, for the 13th Nov run. |

## 6. Nothing twice

Ledgerline's `ap_hold_refer` has no duplicate check. I tested it in the sandbox: calling it twice for 4471's price hold created two pending referrals in Daniel's inbox (approval ids 3 and 4). So:

- **`refer_hold` checks first.** Before it refers, it reads the approver's inbox (`po_pending_appr`). If a pending referral for the same invoice is already there, it returns `already_done: true` and refers nothing. This is the same pattern as the course's `create_purchase_request`.
- **A rejection is told once, and never sent round again.** `inform_rejection` records each person it has informed. `refer_hold` refuses any hold on an invoice with a rejected hold, so neither a new request nor the Monday sweep starts it again.
- **Escalation checks too.** Vikram's referral goes through the same tool, so a second resume doesn't refer him twice.
- **The test for Part 1.5:** run the workflow twice on "Get Voltway's 4471 cleared". The approval table must show exactly one pending referral per hold.

## 7. The tools

| Tool | Kind | Status | Services | What the workflow uses it for |
|---|---|---|---|---|
| `explain_hold` | read | built in A4 | `ap_inv_list`, `ap_inv_get`, `usr_get` | Blocks 2 and 7: the invoice, its holds, who may release each |
| `refer_hold` | write | built in A5 | `ap_inv_get`, `usr_get`, `po_pending_appr`, `ap_hold_refer` | Blocks 5 (preview) and 6, and the escalation: one referral per hold, never twice |
| `inform_rejection` | write | built in A5 | `ap_inv_get`, `usr_get`, `ntf_send` | Block 7 (and 4, if an earlier run found it): inform the people the policy names, never twice |

A fourth tool, `clear_hold`, is this whole workflow. The workflow does not use it: the assistant does (WORKFLOW_TOOL.md).

`refer_hold`'s inputs: `ap_no`, `hold_code`, `refer_to` (a user ID), `note`, and `confirm` (the course's rule: a write tool shows a preview first and writes only with `confirm=true`). The workflow calls it without `confirm` in block 5 and with `confirm=true` in block 6.

`refer_hold` does not choose who gets a hold, but it **refuses** the person who entered the invoice (or who is asking). Gate 5 already prevents that in the workflow; the agent in Part 2 calls the tool without the workflow's gates, so the rule must live in the tool too.

## 8. The run record

Every run is one JSON document, the same shape as the following:

```json
{"id": "w3f9a1c2e", "trigger": "priya", "blocks": [...], "text": "Get Voltway's 4471 cleared", "status": "waiting", "at": 6,
 "facts": {"invoice_no": "4471", "supplier": "Voltway Cells", "ap_no": "AP/2026/03390",
           "holds": [...], "refer_to": {"H-QTY": "GPAWAR", "H-PRC": "DOKAFOR"},
           "referrals": [{"hold": "H-QTY", "to": "GPAWAR", "already_done": false}, ...]},
 "steps": [...], "waiting_for": {"doc": "AP/2026/03390", "holds": ["H-QTY", "H-PRC"], "since": "2026-10-26"},
 "reply": "...", "model_calls": 1, "tool_calls": 6, "tokens_in": 212, "tokens_out": 39, "seconds": 1.8,
 "waited_for_model": 0, "saved_bytes": 7938}
```

`trigger` is `priya`, `tool` or `sweep`. A run the scheduler has resumed also has `tell`: whether Priya still has to be e-mailed (`pending`), has been (`sent`), or read the answer in the chat.

**How a run can end:**

| Status | When | Example reply |
|---|---|---|
| `done` | Every hold released | "The price and quantity holds on Voltway Cells' invoice 4471 are released. It is clear to pay, in the 13th Nov run." (It does not say who released each hold: `explain_hold` shows only open holds.) |
| `waiting` | A hold is still open | "The quantity hold is with Ganesh Pawar and the price hold with Daniel Okafor. I'll check again; it must clear by Thursday 12th Nov for the 13th Nov run." |
| `stopped` | A gate stopped it | "2 suppliers used invoice number 4471: Voltway Paints & Coatings or Voltway Cells Pvt. Ltd. Which one do you mean?" |
| `stopped` | An approver rejected a hold | "The price hold was rejected by Daniel Okafor (purchase manager): "We never agreed the new price". Vikram Nair (financial controller) has been informed. The invoice stays on hold and nothing more will be sent." |
| `failed` | A tool or Ledgerline error | "Ledgerline did not answer (ERR-SYS-0503). Nothing was referred." |

## 9. Triggers and the scheduler

**Three ways in.** All join at block 2, so the gates and the duplicate check protect all three.

| | Priya asks the assistant (`clear_hold`) | Weekly sweep | On its own (the race) |
|---|---|---|---|
| **Starts with** | Her message. The model calls `clear_hold` with the invoice number, the supplier and, if she named one, the hold | Every invoice on hold, one run each. The scheduler calls Ledgerline's `ap_inv_list` (status on hold) directly: no tool lists all held invoices. | Her message, read by block 1 |
| **Block 1 (read)** | Skipped: the tool's arguments are the fields | Skipped: there are no words, and the AP number is already known | Used: the model turns her words into fields |
| **Gate 3** | Can stop: no such invoice, or ask which supplier | Always passes: each run starts from one AP number | Can stop |
| **"Clear it or only a question?"** | The model decides before the workflow starts | Always "clear it" | Either |
| **Blocks 4 to 8** | Same | Same | Same |

**The scheduler.** Ledgerline can't tell us when a hold is released (it has no events), so a small program, `scheduler.py`, checks on a timer. It runs every hour. Each run of it is one "tick", which does four things in order:

1. **Resume** every waiting run in `runs/`. Each one reads Ledgerline again: a hold rejected, it informs and finishes; all holds released, it replies and finishes; any still open, it saves and waits.
2. **Escalate** any hold still open 1 working day (Monday to Friday) after it was referred: send it once to Vikram Nair, through `refer_hold`.
3. **Sweep**, on Mondays from 9:00, if this week's sweep hasn't run yet: start a run for each held invoice. Monday gives Daniel and Ganesh until the Thursday cut-off to release, so the invoice can still make that Friday's run.

4. **Inform Priya** by e-mail (`ntf_send`): each run that finished, released or rejected, and on Monday one list of every held invoice and where it stands. Each message is marked once sent. If Ledgerline is busy, the next tick sends it.

**Nothing twice, whoever starts it.**
- **One run per invoice.** The sweep doesn't start a run for an invoice that already has a waiting run in `runs/`, for example one Priya started earlier in the week. If Priya asks again about an invoice with a waiting run, `clear_hold` checks that run instead of starting another.
- **Told once.** An answer Priya has read in the chat is not e-mailed as well.
- **One referral per hold.** `refer_hold` checks the inbox first (section 6), whoever started the run.
- **One tick at a time.** A tick takes a lock file when it starts and removes it when it ends. If a tick finds the lock, it stops at once. So two ticks never run together. A tick that was killed leaves its lock behind; after 30 minutes the next tick takes it over and runs again, because every step it repeats is safe to repeat.

**How it is run.** In real use, Windows Task Scheduler (or cron on a server) would call `python scheduler.py tick` every hour, pointed at the real Ledgerline; here the command builds a fresh sandbox, so it only shows that a tick runs. The scheduler needs the workflow's own three tools and refuses to run without them. In the sandbox, the clock is moved with `erp.advance(hours=1)` and `tick()` is called by hand, so a whole week can be shown in a few seconds.

## 10. Known limits

- **The inbox check can't see which hold.** `po_pending_appr` shows the invoice number but not the hold code. If one person is referred two holds on the same invoice (Vikram, after escalating both), the second looks "already done". The fix needs a read service that shows the hold code, which Ledgerline doesn't have.
- **The release lists are a copy.** They come from AP policy 4.1, in `policy.py` with the addresses of the people informed about a rejection, not from Ledgerline.
- **A rejection lives outside Ledgerline.** Its own screens still show the hold as waiting. If the approver releases the hold later, the rejection stops counting.
- **Priya is not e-mailed about an escalation.** She sees it if she asks, or in Monday's list.
- **A Monday with no tick has no sweep.** If nothing runs on Monday from 9:00, that week's list is skipped; waiting runs are still checked by the next tick.
- **After a rejection a person takes over.** The workflow informs people; it does not write to the supplier for a corrected invoice or a credit note.
