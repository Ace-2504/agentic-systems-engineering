# TRACE_task2.md: my agent's traces in Langfuse

A6, Part 1, task 2.

> Send the spans to LangSmith or Langfuse (both have a free tier). Add the four labels to every turn: who, which
> conversation, which prompt version, cost. Include one screenshot of a trace, and read one trace back through the tool's
> API to show that the input and the output really arrived.

## 1. The spans are sent to Langfuse

I used Langfuse free tier and ran the six jobs which were in A5. J1 got a second message, "Any news on 4471?", so that one conversation has two turns. In all: 7 turns, 7 traces, 36 spans.

```
agent runs → span finishes ─┬→ saved in logs/
                            └→ langfuse_sender.py → Langfuse
```

- The sender is one more exporter on the OpenTelemetry tracer from task 1. The agent does not change.
- It adds Langfuse's own names for the input, output, tokens, cost and labels, so Langfuse shows them in the right place.
- It checks every span for my API keys first, and never sends a span that contains one.

## 2. The four labels on every turn

| Label | What I send | Name in Langfuse |
|---|---|---|
| Who | Priya's login ID, not her name or e-mail | User |
| Which conversation | One id for each chat | Session |
| Which prompt version | The prompt's name and a short code worked out from its text, so any edit gives a new version | Version |
| Cost | What the turn cost | `cost_usd` on the turn, and the cost of each model call |

As Langfuse returned them for each turn:

| Turn | Who | Conversation | Prompt version | Cost | Spans sent | Spans stored | Trace |
|---|---|---|---|---|---|---|---|
| J1 | PSHAH | `ac705037c` | `full-d94e4a` | $0.00 | 7 | 7 | [open](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/691b67c178a132e43e060b6947e508c2) |
| J1 follow-up | PSHAH | `ac705037c` | `full-d94e4a` | $0.00 | 2 | 2 | [open](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/263e18956584c3a683f9320d73c899da) |
| J2 | PSHAH | `a9ade895c` | `full-d94e4a` | $0.00 | 8 | 8 | [open](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/3892f976c354633294c9efcee96c5a75) |
| J3 | PSHAH | `a107c2add` | `full-d94e4a` | $0.00 | 4 | 4 | [open](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/247ce00a1f59e995a3dd383e90d81734) |
| J4 | PSHAH | `ade84e02d` | `full-d94e4a` | $0.00 | 4 | 4 | [open](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/26d581d0ed9f220f6274c6dc032d1681) |
| J5 | PSHAH | `af0e19b19` | `full-d94e4a` | $0.00 | 7 | 7 | [open](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/b26d095eb64d390cd9c216e91eb95a75) |
| J6 | PSHAH | `a9a669c38` | `full-d94e4a` | $0.00 | 4 | 4 | [open](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/d6a1a7149420cfcc35a05676c0c8464a) |

- J1 and its follow-up have the same conversation id, because they are one chat.
- In the follow-up the harness looked the invoice up by itself, with no model call. So it has 2 spans: the turn and one
  tool call.
- Cost is $0.00 because the free tier charged nothing. I send that figure, so Langfuse does not work out its own.
- Who, conversation and prompt version are on every span, not only the turn, because Langfuse filters spans by the labels
  each one has.
- The trace links open only for members of my Langfuse project.

## 3. One trace, as Langfuse shows it

J2: "Pennine's invoice SV/0912 is stuck. Please push it."

![The J2 trace in Langfuse, with the refused refer_hold open](figs/langfuse_J2.png)

- **Left:** the whole turn (9.57 s), with its 4 model calls and 3 tool calls.
- **Right:** the first `refer_hold`. Its input shows the agent chose Priya (`PSHAH`). Its output shows the tool refused,
  because she entered the invoice herself. The agent then sent the hold to Vikram, in the second `refer_hold`.
- **The order on the left is slightly off.** The third model call is listed above the refused `refer_hold`, but it came
  after it. The tool finished faster than the PC's clock could measure, so both have the same start time and Langfuse
  can't tell which was first. The table in section 4 has the real order.

## 4. The same trace, read back through the API

`part1_langfuse.py` asks Langfuse for the J2 trace and compares every span with what was sent:

```
GET https://us.cloud.langfuse.com/api/public/v2/observations?traceId=3892f976c354633294c9efcee96c5a75
```

**The input and the output really arrived:**

![Langfuse's API answering for the J2 trace: the input and output sent and returned are the same](figs/langfuse_J2_api.png)

This is `python observability/part1_langfuse.py --proof`, which asks Langfuse for the trace live. The time is from Langfuse's own clock,
27 December 2026, 14:21:45 GMT. The refused `refer_hold` is the same call as in the picture in section 3. The same check as
a table:

| | Sent | Came back from Langfuse | Same |
|---|---|---|---|
| The turn: input | Pennine's invoice SV/0912 is stuck. Please push it. | Pennine's invoice SV/0912 is stuck. Please push it. | yes |
| The turn: output | The hold for no goods receipt (H-GRN) on Pennine Brakes invoice SV/0912 has been sent to Vikram Nair. This invoice is already past its last payment run before the due date (which was 2 October). | The hold for no goods receipt (H-GRN) on Pennine Brakes invoice SV/0912 has been sent to Vikram Nair. This invoice is already past its last payment run before the due date (which was 2 October). | yes |
| The refused `refer_hold`: input | {"hold_code": "H-GRN", "confirm": true, "refer_to": "PSHAH", "ap_no": "AP/2026/03374"} | {"hold_code": "H-GRN", "confirm": true, "refer_to": "PSHAH", "ap_no": "AP/2026/03374"} | yes |
| The refused `refer_hold`: output | Priya Shah entered this invoice (or is asking), so must not release a hold on it. | Priya Shah entered this invoice (or is asking), so must not release a hold on it. | yes |

**All 8 spans of the trace, from Langfuse's answer.** Long texts are shortened here. The full answer is in
`logs/task2_readback.json`.

| # | Name | Type | Parent | Input | Output | Tokens in | Tokens out | Cost | Level | Same as sent |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `invoke_agent Ask Northbridge` | AGENT | none | Pennine's invoice SV/0912 is stuck. Please push it. | The hold for no goods receipt (H-GRN) on Pennine Brakes invoice SV/0912 has been sent to Vikram Nair. This invoice is already past its last payment run before the due date (which was 2 October). | – | – | $0.00 | DEFAULT | yes |
| 2 | `chat gemma-4-31b-it` | GENERATION | 1 | 2 messages: system prompt, then Priya: "Pennine's invoice SV/0912 is stuck. Please push it." | asks for `explain_hold`(supplier=Pennine, invoice_no=SV/0912) | 1,169 | 30 | $0.00 | DEFAULT | yes |
| 3 | `explain_hold` | TOOL | 1 | supplier=Pennine, invoice_no=SV/0912 | AP/2026/03374, Pennine Brakes, on hold. H-GRN: no goods receipt posted yet for order PO/2026/01131, may release: Priya Shah or Vikram Nair. Cut-off 2026-10-01, last run 2026-10-02 | – | – | – | DEFAULT | yes |
| 4 | `chat gemma-4-31b-it` | GENERATION | 1 | 4 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(hold_code=H-GRN, confirm=True, refer_to=PSHAH, ap_no=AP/2026/03374) | 1,495 | 54 | $0.00 | DEFAULT | yes |
| 5 | `refer_hold` | TOOL | 1 | hold_code=H-GRN, confirm=True, refer_to=PSHAH, ap_no=AP/2026/03374 | REFUSED: Priya Shah entered this invoice (or is asking), so must not release a hold on it. Next step: Send it to the next person allowed to release it; explain_hold lists them. | – | – | – | ERROR | yes |
| 6 | `chat gemma-4-31b-it` | GENERATION | 1 | 6 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(ap_no=AP/2026/03374, confirm=True, hold_code=H-GRN, refer_to=VNAIR) | 1,621 | 54 | $0.00 | DEFAULT | yes |
| 7 | `refer_hold` | TOOL | 1 | ap_no=AP/2026/03374, confirm=True, hold_code=H-GRN, refer_to=VNAIR | sent=True, H-GRN on AP/2026/03374 to Vikram Nair (financial controller) | – | – | – | DEFAULT | yes |
| 8 | `chat gemma-4-31b-it` | GENERATION | 1 | 8 messages: the earlier ones, its last request, and 1 tool result | the reply, word for word as in span 1 | 1,790 | 51 | $0.00 | DEFAULT | yes |

**All seven traces were read back the same way.** All 36 spans came back with the same input, output, parent, error status
and labels as were sent. The tokens on the 16 model calls, and the cost on those and on the 7 turns, are also the same.

**One difference:** Langfuse shortens the names of tool spans. I send `execute_tool refer_hold`, and it stores
`refer_hold`. This is so for all 13 tool spans.
