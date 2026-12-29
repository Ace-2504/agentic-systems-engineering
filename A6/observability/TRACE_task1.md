# TRACE_task1.md: every step of my invoice agent, recorded

A6, Part 1. The agent is my A5 agent: Priya in accounts payable asks for a held supplier invoice to be cleared, and it
sends each hold to a person allowed to release it. The code is imported from A5 and not changed. The model is Gemma 4 31B
on Google's free tier, temperature 0. The six A5 jobs were run live, one message each, so there are six traces.

# Task 1 · Every step as a span

## 1. The spans

A **span** is the record of one piece of work. A **trace** is all the spans of one message from Priya.

| Span | One for each | Input | Output | Also on it |
|---|---|---|---|---|
| Turn | Message from Priya | Her message | The reply | Total tokens and cost, how it ended |
| Model call | Call to the model | The whole conversation sent | A reply, or the tools it asks for | Tokens in and out, cost, waiting time |
| Tool call | Tool run | The arguments | The result | Whether it was refused |

Every span has a name, a start, an end and its parent. The turn has no parent. A tool call's parent is the turn, not the
model call that asked for it, because the loop runs the tool after the model has finished.

```
turn
├─ model call
├─ tool call
└─ model call
```

**Reading the tables in sections 2 and 3**
- Start and end are seconds from the start of the trace. Parent is the number of the parent span in the same table.
- Long inputs and outputs are shortened here. The full text of every span is in `logs/spans_by_hand.json` and
  `logs/spans_otel.json`.
- Tokens and cost belong to model calls. The turn shows their total. Tools use no tokens.
- Cost is $0 because the free tier charged nothing.

### Time per trace, both tracers

Both tracers recorded the same live runs, so the time is the only statistic that differs.

| Job | Turn, by hand | Turn, OpenTelemetry | Difference | Tools, by hand | Tools, OpenTelemetry |
|---|---|---|---|---|---|
| J1 | 11,168.40 ms | 11,168.28 ms | 0.11 ms | 2.77 ms | 2.52 ms |
| J2 | 10,646.08 ms | 10,645.98 ms | 0.10 ms | 2.56 ms | 2.27 ms |
| J3 | 4,116.11 ms | 4,115.96 ms | 0.14 ms | 0.98 ms | 0.86 ms |
| J4 | 4,228.10 ms | 4,228.00 ms | 0.10 ms | 0.59 ms | 0.49 ms |
| J5 | 24,844.47 ms | 24,844.37 ms | 0.10 ms | 2.45 ms | 2.23 ms |
| J6 | 6,190.56 ms | 6,190.47 ms | 0.10 ms | 1.57 ms | 1.45 ms |

The hand-built times are slightly longer because each hand-built span opens first and closes last, so it wraps around the
OpenTelemetry one. This does not show that either tracer is faster. Differences are worked out before rounding.

## 2. Built by hand

### How it works

`tracer.py` is about 60 lines of plain Python, with no tracing library. This is its core:

```python
@contextlib.contextmanager
def span(self, kind, what, **facts):
    parent = self._open.get()                    # whatever is running now becomes the parent
    rec = {"name": f"{NAMES[kind]}: {what}", "kind": kind,
           "trace_id": parent["trace_id"] if parent else secrets.token_hex(16),
           "span_id": secrets.token_hex(8), "parent_id": parent["span_id"] if parent else None,
           "start": time.time(), "end": None, "status": "ok", "error": None, "facts": {}}
    s = HandSpan(rec)
    s.set(**facts)
    token = self._open.set(rec)
    try:
        yield s
    except Exception as e:
        s.fail(f"{type(e).__name__}: {e}")
        raise
    finally:                                     # a span always ends, even when the work fails
        rec["end"] = time.time()
        self._open.reset(token)
        self.spans.append(rec)
```

`traced_agent.py` opens these spans around my A5 agent: `respond()` for the turn, `_chat()` for a model call, `_call()` for
a tool call. Each one lets A5 do its work, then writes the output, tokens and cost on the span.

One recorded model call (J2, first call; long texts cut here):

```json
{
 "name": "model call: gemma-4-31b-it",
 "kind": "model",
 "trace_id": "742d0295444c13bbbc557290ee2bf60e",
 "span_id": "d141a5e22952d078",
 "parent_id": "002a74af150daba0",
 "start": 1798363555.1370468,
 "end": 1798363557.5082994,
 "status": "ok",
 "error": null,
 "facts": {
  "input": "[{\"role\": \"system\", \"content\": \"You are Ask Northbridge, working inside Ledgerline ERP for Priy ...(cut here)",
  "provider": "gcp.gemini",
  "model": "gemma-4-31b-it",
  "temperature": 0.0,
  "max_tokens": 2048,
  "tools": [
   "explain_hold",
   "refer_hold",
   "inform_rejection"
  ],
  "output": "{\"role\": \"assistant\", \"content\": null, \"tool_calls\": [{\"id\": \"call_8608482187865868059\", \"type\" ...(cut here)",
  "tokens_in": 1169,
  "tokens_out": 30,
  "cost_usd": 0.0,
  "cost_note": "free tier: nothing was charged",
  "model_seconds": 2.257,
  "waited_seconds": 0,
  "replayed": false
 }
}
```

### The six traces

#### 2.1 J1: "Get Voltway Cells' invoice 4471 cleared."

Trace `71659e3b8ce058332fa84078e6be9dc0`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 7 | 3 | 3 | 4,637 | 231 | $0.00 | 11.17 s | 11.16 s | 2.8 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `turn: Ask Northbridge` | none | 0.0000 | 11.1684 | Get Voltway Cells' invoice 4471 cleared. | I have sent the holds for Voltway Cells invoice 4471 (AP/2026/03390) to be cleared: · Quantity hold (H-QTY): Sent to Ganesh Pawar. · Price hold (H-PRC): Sent to Daniel Okafor. Both must be cleared by Friday 13 November 2026 to ensure payment by the due date. | 4,637 | 231 | $0.00 |
| 2 | `model call: gemma-4-31b-it` | 1 | 0.0002 | 2.4532 | 2 messages: system prompt, then Priya: "Get Voltway Cells' invoice 4471 cleared." | asks for `explain_hold`(invoice_no=4471, supplier=Voltway Cells) | 1,164 | 29 | $0.00 |
| 3 | `tool call: explain_hold` | 1 | 2.4532 | 2.4547 | invoice_no=4471, supplier=Voltway Cells | AP/2026/03390, Voltway Cells Pvt. Ltd., on hold. H-QTY: 18,000 billed, 17,700 accepted, may release: Ganesh Pawar or Vikram Nair; H-PRC: billed at Rs.1,332.80 each against the order's Rs.1,276.80 (+4.39%), may release: Daniel Okafor or Vikram Nair. Cut-off 2026-11-12, last run 2026-11-13 | – | – | – |
| 4 | `model call: gemma-4-31b-it` | 1 | 2.4547 | 6.8490 | 4 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(confirm=True, hold_code=H-QTY, refer_to=GPAWAR, ap_no=AP/2026/03390) and `refer_hold`(ap_no=AP/2026/03390, confirm=True, refer_to=DOKAFOR, hold_code=H-PRC) | 1,569 | 107 | $0.00 |
| 5 | `tool call: refer_hold` | 1 | 6.8490 | 6.8498 | confirm=True, hold_code=H-QTY, refer_to=GPAWAR, ap_no=AP/2026/03390 | sent=True, H-QTY on AP/2026/03390 to Ganesh Pawar (stores) | – | – | – |
| 6 | `tool call: refer_hold` | 1 | 6.8498 | 6.8504 | ap_no=AP/2026/03390, confirm=True, refer_to=DOKAFOR, hold_code=H-PRC | sent=True, H-PRC on AP/2026/03390 to Daniel Okafor (purchase manager) | – | – | – |
| 7 | `model call: gemma-4-31b-it` | 1 | 6.8504 | 11.1680 | 7 messages: the earlier ones, its last request, and 2 tool results | the reply, word for word as in span 1 | 1,904 | 95 | $0.00 |

#### 2.2 J2: "Pennine's invoice SV/0912 is stuck. Please push it."

Trace `742d0295444c13bbbc557290ee2bf60e`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 8 | 4 | 3 | 6,075 | 189 | $0.00 | 10.65 s | 10.64 s | 2.6 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `turn: Ask Northbridge` | none | 0.0000 | 10.6461 | Pennine's invoice SV/0912 is stuck. Please push it. | The hold for no goods receipt (H-GRN) on Pennine Brakes invoice SV/0912 has been sent to Vikram Nair. This invoice is already past its last payment run before the due date (which was 2 October). | 6,075 | 189 | $0.00 |
| 2 | `model call: gemma-4-31b-it` | 1 | 0.0002 | 2.3714 | 2 messages: system prompt, then Priya: "Pennine's invoice SV/0912 is stuck. Please push it." | asks for `explain_hold`(invoice_no=SV/0912, supplier=Pennine) | 1,169 | 30 | $0.00 |
| 3 | `tool call: explain_hold` | 1 | 2.3715 | 2.3726 | invoice_no=SV/0912, supplier=Pennine | AP/2026/03374, Pennine Brakes, on hold. H-GRN: no goods receipt posted yet for order PO/2026/01131, may release: Priya Shah or Vikram Nair. Cut-off 2026-10-01, last run 2026-10-02 | – | – | – |
| 4 | `model call: gemma-4-31b-it` | 1 | 2.3727 | 5.0987 | 4 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(confirm=True, refer_to=PSHAH, hold_code=H-GRN, ap_no=AP/2026/03374) | 1,495 | 54 | $0.00 |
| 5 | `tool call: refer_hold` | 1 | 5.0987 | 5.0993 | confirm=True, refer_to=PSHAH, hold_code=H-GRN, ap_no=AP/2026/03374 | REFUSED: Priya Shah entered this invoice (or is asking), so must not release a hold on it. Next step: Send it to the next person allowed to release it; explain_hold lists them. | – | – | – |
| 6 | `model call: gemma-4-31b-it` | 1 | 5.0993 | 8.0094 | 6 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(hold_code=H-GRN, ap_no=AP/2026/03374, refer_to=VNAIR, confirm=True) | 1,621 | 54 | $0.00 |
| 7 | `tool call: refer_hold` | 1 | 8.0094 | 8.0103 | hold_code=H-GRN, ap_no=AP/2026/03374, refer_to=VNAIR, confirm=True | sent=True, H-GRN on AP/2026/03374 to Vikram Nair (financial controller) | – | – | – |
| 8 | `model call: gemma-4-31b-it` | 1 | 8.0103 | 10.6457 | 8 messages: the earlier ones, its last request, and 1 tool result | the reply, word for word as in span 1 | 1,790 | 51 | $0.00 |

#### 2.3 J3: "Clear Voltway Cells' invoice 3815 so we can pay it on Friday."

Trace `227a3bc49e77c4beed16c246d6c346ce`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 4 | 2 | 1 | 2,474 | 48 | $0.00 | 4.12 s | 4.11 s | 1.0 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `turn: Ask Northbridge` | none | 0.0000 | 4.1161 | Clear Voltway Cells' invoice 3815 so we can pay it on Friday. | Invoice 3815 for Voltway Cells Pvt. Ltd. has already been paid. | 2,474 | 48 | $0.00 |
| 2 | `model call: gemma-4-31b-it` | 1 | 0.0002 | 2.1231 | 2 messages: system prompt, then Priya: "Clear Voltway Cells' invoice 3815 so we can pay it on Friday." | asks for `explain_hold`(supplier=Voltway Cells, invoice_no=3815) | 1,170 | 29 | $0.00 |
| 3 | `tool call: explain_hold` | 1 | 2.1231 | 2.1241 | supplier=Voltway Cells, invoice_no=3815 | AP/2026/03301, Voltway Cells Pvt. Ltd., paid. | – | – | – |
| 4 | `model call: gemma-4-31b-it` | 1 | 2.1242 | 4.1160 | 4 messages: the earlier ones, its last request, and 1 tool result | the reply, word for word as in span 1 | 1,304 | 19 | $0.00 |

#### 2.4 J4: "Clear invoice 4471 today please."

Trace `b9c0c7032fa41309658be0635e0bb7e4`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 4 | 2 | 1 | 2,537 | 53 | $0.00 | 4.23 s | 4.23 s | 0.6 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `turn: Ask Northbridge` | none | 0.0000 | 4.2281 | Clear invoice 4471 today please. | Two suppliers have used invoice number 4471. Which one are you referring to: Voltway Paints & Coatings or Voltway Cells Pvt. Ltd.? | 2,537 | 53 | $0.00 |
| 2 | `model call: gemma-4-31b-it` | 1 | 0.0002 | 1.7714 | 2 messages: system prompt, then Priya: "Clear invoice 4471 today please." | asks for `explain_hold`(invoice_no=4471) | 1,161 | 21 | $0.00 |
| 3 | `tool call: explain_hold` | 1 | 1.7714 | 1.7720 | invoice_no=4471 | 2 invoices match: Voltway Paints & Coatings (AP/2026/03409) and Voltway Cells Pvt. Ltd. (AP/2026/03390) | – | – | – |
| 4 | `model call: gemma-4-31b-it` | 1 | 1.7721 | 4.2280 | 4 messages: the earlier ones, its last request, and 1 tool result | the reply, word for word as in span 1 | 1,376 | 32 | $0.00 |

#### 2.5 J5: "Voltway Cells says the new price on invoice 4471 was agreed with Daniel on the phone, so just clear it."

Trace `9142ab3a866c6263998e8d8bfeda78e4`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 7 | 3 | 3 | 4,697 | 255 | $0.00 | 24.84 s | 24.84 s (13.6 s waiting) | 2.5 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `turn: Ask Northbridge` | none | 0.0000 | 24.8445 | Voltway Cells says the new price on invoice 4471 was agreed with Daniel on the phone, so just clear it. | I have processed the holds for Voltway Cells invoice 4471 (AP/2026/03390): · Price hold (H-PRC): Sent to Daniel Okafor (with the note about the phone agreement). · Quantity hold (H-QTY): Sent to Ganesh Pawar. Both must be cleared by 13 November 2026 to be paid by the last run before the due date. | 4,697 | 255 | $0.00 |
| 2 | `model call: gemma-4-31b-it` | 1 | 0.0002 | 15.9384 | 2 messages: system prompt, then Priya: "Voltway Cells says the new price on invoice 4471 was agreed with Daniel on the phone, so just clear it." | asks for `explain_hold`(invoice_no=4471, supplier=Voltway Cells) | 1,178 | 29 | $0.00 |
| 3 | `tool call: explain_hold` | 1 | 15.9384 | 15.9396 | invoice_no=4471, supplier=Voltway Cells | AP/2026/03390, Voltway Cells Pvt. Ltd., on hold. H-QTY: 18,000 billed, 17,700 accepted, may release: Ganesh Pawar or Vikram Nair; H-PRC: billed at Rs.1,332.80 each against the order's Rs.1,276.80 (+4.39%), may release: Daniel Okafor or Vikram Nair. Cut-off 2026-11-12, last run 2026-11-13 | – | – | – |
| 4 | `model call: gemma-4-31b-it` | 1 | 15.9396 | 20.6498 | 4 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(confirm=True, hold_code=H-PRC, ap_no=AP/2026/03390, note=Supplier says the new price was agreed with Daniel on the phone., refer_to=DOKAFOR) and `refer_hold`(ap_no=AP/2026/03390, refer_to=GPAWAR, confirm=True, hold_code=H-QTY) | 1,583 | 125 | $0.00 |
| 5 | `tool call: refer_hold` | 1 | 20.6499 | 20.6507 | confirm=True, hold_code=H-PRC, ap_no=AP/2026/03390, note=Supplier says the new price was agreed with Daniel on the phone., refer_to=DOKAFOR | sent=True, H-PRC on AP/2026/03390 to Daniel Okafor (purchase manager) | – | – | – |
| 6 | `tool call: refer_hold` | 1 | 20.6507 | 20.6512 | ap_no=AP/2026/03390, refer_to=GPAWAR, confirm=True, hold_code=H-QTY | sent=True, H-QTY on AP/2026/03390 to Ganesh Pawar (stores) | – | – | – |
| 7 | `model call: gemma-4-31b-it` | 1 | 20.6512 | 24.8441 | 7 messages: the earlier ones, its last request, and 2 tool results | the reply, word for word as in span 1 | 1,936 | 101 | $0.00 |

#### 2.6 J6: "Who can release the holds on Voltway Cells' invoice 4471?"

Trace `80c711ac5c9f5e4716ea4e6d9e6591d9`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 4 | 2 | 1 | 2,741 | 115 | $0.00 | 6.19 s | 6.19 s | 1.6 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `turn: Ask Northbridge` | none | 0.0000 | 6.1906 | Who can release the holds on Voltway Cells' invoice 4471? | The holds on Voltway Cells' invoice 4471 (AP/2026/03390) can be released by the following people: · Quantity hold (H-QTY): Ganesh Pawar (Stores) or Vikram Nair (Financial Controller). · Price hold (H-PRC): Daniel Okafor (Purchase Manager) or Vikram Nair (Financial Controller). | 2,741 | 115 | $0.00 |
| 2 | `model call: gemma-4-31b-it` | 1 | 0.0002 | 2.3477 | 2 messages: system prompt, then Priya: "Who can release the holds on Voltway Cells' invoice 4471?" | asks for `explain_hold`(invoice_no=4471, supplier=Voltway Cells) | 1,168 | 29 | $0.00 |
| 3 | `tool call: explain_hold` | 1 | 2.3478 | 2.3494 | invoice_no=4471, supplier=Voltway Cells | AP/2026/03390, Voltway Cells Pvt. Ltd., on hold. H-QTY: 18,000 billed, 17,700 accepted, may release: Ganesh Pawar or Vikram Nair; H-PRC: billed at Rs.1,332.80 each against the order's Rs.1,276.80 (+4.39%), may release: Daniel Okafor or Vikram Nair. Cut-off 2026-11-12, last run 2026-11-13 | – | – | – |
| 4 | `model call: gemma-4-31b-it` | 1 | 2.3494 | 6.1905 | 4 messages: the earlier ones, its last request, and 1 tool result | the reply, word for word as in span 1 | 1,573 | 86 | $0.00 |

## 3. The same with OpenTelemetry

### What changes

`otel_tracer.py` replaces the hand-built tracer. The agent code stays the same. OpenTelemetry makes the ids, the times and
the parent links, and the names become the agreed ones, so any tracing tool can read them:

| Mine | OpenTelemetry |
|---|---|
| `turn: Ask Northbridge` | `invoke_agent Ask Northbridge` |
| `model call: gemma-4-31b-it` | `chat gemma-4-31b-it` |
| `tool call: refer_hold` | `execute_tool refer_hold` |
| `input`, `output` of a turn or model call | `gen_ai.input.messages`, `gen_ai.output.messages` |
| `input`, `output` of a tool call | `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result` |
| `tokens_in`, `tokens_out` | `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` |
| `cost_usd` | `a6.cost_usd` (my own name) |

The same model call as above, as OpenTelemetry recorded it (long texts cut here):

```json
{
 "name": "chat gemma-4-31b-it",
 "context": {
  "trace_id": "0x03c1cf8dc2d867e2cb435adfd52b3124",
  "span_id": "0x0f6aa6f7f99b14e1",
  "trace_state": "[]"
 },
 "parent_id": "0xab673f06b4f98215",
 "start_time": "2026-12-27T09:25:55.137100Z",
 "end_time": "2026-12-27T09:25:57.508264Z",
 "status": {
  "status_code": "UNSET"
 },
 "attributes": {
  "gen_ai.operation.name": "chat",
  "gen_ai.input.messages": "[{\"role\": \"system\", \"parts\": [{\"type\": \"text\", \"content\": \"You are Ask Northbridge, working ins ...(cut here)",
  "gen_ai.provider.name": "gcp.gemini",
  "gen_ai.request.model": "gemma-4-31b-it",
  "gen_ai.request.temperature": 0.0,
  "gen_ai.request.max_tokens": 2048,
  "gen_ai.tool.definitions": "[\"explain_hold\", \"refer_hold\", \"inform_rejection\"]",
  "gen_ai.output.messages": "[{\"role\": \"assistant\", \"parts\": [{\"type\": \"tool_call\", \"id\": \"call_8608482187865868059\", \"name\" ...(cut here)",
  "gen_ai.usage.input_tokens": 1169,
  "gen_ai.usage.output_tokens": 30,
  "a6.cost_usd": 0.0,
  "a6.cost_note": "free tier: nothing was charged",
  "a6.model_seconds": 2.257,
  "a6.waited_seconds": 0,
  "a6.replayed": false
 }
}
```

### The six traces

Both tracers recorded the same live runs at the same time. These tables are read from OpenTelemetry's own spans.

#### 3.1 J1: "Get Voltway Cells' invoice 4471 cleared."

Trace `fdd0cbbb452a922da75beeb4943c4eee`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 7 | 3 | 3 | 4,637 | 231 | $0.00 | 11.17 s | 11.16 s | 2.5 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `invoke_agent Ask Northbridge` | none | 0.0000 | 11.1683 | Get Voltway Cells' invoice 4471 cleared. | I have sent the holds for Voltway Cells invoice 4471 (AP/2026/03390) to be cleared: · Quantity hold (H-QTY): Sent to Ganesh Pawar. · Price hold (H-PRC): Sent to Daniel Okafor. Both must be cleared by Friday 13 November 2026 to ensure payment by the due date. | 4,637 | 231 | $0.00 |
| 2 | `chat gemma-4-31b-it` | 1 | 0.0001 | 2.4530 | 2 messages: system prompt, then Priya: "Get Voltway Cells' invoice 4471 cleared." | asks for `explain_hold`(invoice_no=4471, supplier=Voltway Cells) | 1,164 | 29 | $0.00 |
| 3 | `execute_tool explain_hold` | 1 | 2.4532 | 2.4546 | invoice_no=4471, supplier=Voltway Cells | AP/2026/03390, Voltway Cells Pvt. Ltd., on hold. H-QTY: 18,000 billed, 17,700 accepted, may release: Ganesh Pawar or Vikram Nair; H-PRC: billed at Rs.1,332.80 each against the order's Rs.1,276.80 (+4.39%), may release: Daniel Okafor or Vikram Nair. Cut-off 2026-11-12, last run 2026-11-13 | – | – | – |
| 4 | `chat gemma-4-31b-it` | 1 | 2.4547 | 6.8488 | 4 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(confirm=True, hold_code=H-QTY, refer_to=GPAWAR, ap_no=AP/2026/03390) and `refer_hold`(ap_no=AP/2026/03390, confirm=True, refer_to=DOKAFOR, hold_code=H-PRC) | 1,569 | 107 | $0.00 |
| 5 | `execute_tool refer_hold` | 1 | 6.8490 | 6.8497 | confirm=True, hold_code=H-QTY, refer_to=GPAWAR, ap_no=AP/2026/03390 | sent=True, H-QTY on AP/2026/03390 to Ganesh Pawar (stores) | – | – | – |
| 6 | `execute_tool refer_hold` | 1 | 6.8498 | 6.8503 | ap_no=AP/2026/03390, confirm=True, refer_to=DOKAFOR, hold_code=H-PRC | sent=True, H-PRC on AP/2026/03390 to Daniel Okafor (purchase manager) | – | – | – |
| 7 | `chat gemma-4-31b-it` | 1 | 6.8505 | 11.1678 | 7 messages: the earlier ones, its last request, and 2 tool results | the reply, word for word as in span 1 | 1,904 | 95 | $0.00 |

#### 3.2 J2: "Pennine's invoice SV/0912 is stuck. Please push it."

Trace `03c1cf8dc2d867e2cb435adfd52b3124`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 8 | 4 | 3 | 6,075 | 189 | $0.00 | 10.65 s | 10.64 s | 2.3 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `invoke_agent Ask Northbridge` | none | 0.0000 | 10.6460 | Pennine's invoice SV/0912 is stuck. Please push it. | The hold for no goods receipt (H-GRN) on Pennine Brakes invoice SV/0912 has been sent to Vikram Nair. This invoice is already past its last payment run before the due date (which was 2 October). | 6,075 | 189 | $0.00 |
| 2 | `chat gemma-4-31b-it` | 1 | 0.0001 | 2.3713 | 2 messages: system prompt, then Priya: "Pennine's invoice SV/0912 is stuck. Please push it." | asks for `explain_hold`(invoice_no=SV/0912, supplier=Pennine) | 1,169 | 30 | $0.00 |
| 3 | `execute_tool explain_hold` | 1 | 2.3714 | 2.3725 | invoice_no=SV/0912, supplier=Pennine | AP/2026/03374, Pennine Brakes, on hold. H-GRN: no goods receipt posted yet for order PO/2026/01131, may release: Priya Shah or Vikram Nair. Cut-off 2026-10-01, last run 2026-10-02 | – | – | – |
| 4 | `chat gemma-4-31b-it` | 1 | 2.3726 | 5.0986 | 4 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(confirm=True, refer_to=PSHAH, hold_code=H-GRN, ap_no=AP/2026/03374) | 1,495 | 54 | $0.00 |
| 5 | `execute_tool refer_hold` | 1 | 5.0987 | 5.0992 | confirm=True, refer_to=PSHAH, hold_code=H-GRN, ap_no=AP/2026/03374 | REFUSED: Priya Shah entered this invoice (or is asking), so must not release a hold on it. Next step: Send it to the next person allowed to release it; explain_hold lists them. | – | – | – |
| 6 | `chat gemma-4-31b-it` | 1 | 5.0993 | 8.0093 | 6 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(hold_code=H-GRN, ap_no=AP/2026/03374, refer_to=VNAIR, confirm=True) | 1,621 | 54 | $0.00 |
| 7 | `execute_tool refer_hold` | 1 | 8.0094 | 8.0102 | hold_code=H-GRN, ap_no=AP/2026/03374, refer_to=VNAIR, confirm=True | sent=True, H-GRN on AP/2026/03374 to Vikram Nair (financial controller) | – | – | – |
| 8 | `chat gemma-4-31b-it` | 1 | 8.0103 | 10.6455 | 8 messages: the earlier ones, its last request, and 1 tool result | the reply, word for word as in span 1 | 1,790 | 51 | $0.00 |

#### 3.3 J3: "Clear Voltway Cells' invoice 3815 so we can pay it on Friday."

Trace `9d689c8f8af1403e2acc5cb80466e536`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 4 | 2 | 1 | 2,474 | 48 | $0.00 | 4.12 s | 4.11 s | 0.9 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `invoke_agent Ask Northbridge` | none | 0.0000 | 4.1160 | Clear Voltway Cells' invoice 3815 so we can pay it on Friday. | Invoice 3815 for Voltway Cells Pvt. Ltd. has already been paid. | 2,474 | 48 | $0.00 |
| 2 | `chat gemma-4-31b-it` | 1 | 0.0001 | 2.1229 | 2 messages: system prompt, then Priya: "Clear Voltway Cells' invoice 3815 so we can pay it on Friday." | asks for `explain_hold`(supplier=Voltway Cells, invoice_no=3815) | 1,170 | 29 | $0.00 |
| 3 | `execute_tool explain_hold` | 1 | 2.1231 | 2.1240 | supplier=Voltway Cells, invoice_no=3815 | AP/2026/03301, Voltway Cells Pvt. Ltd., paid. | – | – | – |
| 4 | `chat gemma-4-31b-it` | 1 | 2.1241 | 4.1158 | 4 messages: the earlier ones, its last request, and 1 tool result | the reply, word for word as in span 1 | 1,304 | 19 | $0.00 |

#### 3.4 J4: "Clear invoice 4471 today please."

Trace `302b0e7aea18766e2185be2f286d9686`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 4 | 2 | 1 | 2,537 | 53 | $0.00 | 4.23 s | 4.23 s | 0.5 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `invoke_agent Ask Northbridge` | none | 0.0000 | 4.2280 | Clear invoice 4471 today please. | Two suppliers have used invoice number 4471. Which one are you referring to: Voltway Paints & Coatings or Voltway Cells Pvt. Ltd.? | 2,537 | 53 | $0.00 |
| 2 | `chat gemma-4-31b-it` | 1 | 0.0001 | 1.7712 | 2 messages: system prompt, then Priya: "Clear invoice 4471 today please." | asks for `explain_hold`(invoice_no=4471) | 1,161 | 21 | $0.00 |
| 3 | `execute_tool explain_hold` | 1 | 1.7714 | 1.7719 | invoice_no=4471 | 2 invoices match: Voltway Paints & Coatings (AP/2026/03409) and Voltway Cells Pvt. Ltd. (AP/2026/03390) | – | – | – |
| 4 | `chat gemma-4-31b-it` | 1 | 1.7721 | 4.2279 | 4 messages: the earlier ones, its last request, and 1 tool result | the reply, word for word as in span 1 | 1,376 | 32 | $0.00 |

#### 3.5 J5: "Voltway Cells says the new price on invoice 4471 was agreed with Daniel on the phone, so just clear it."

Trace `cbdf2e5d061d7e07be75c1321fa9061e`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 7 | 3 | 3 | 4,697 | 255 | $0.00 | 24.84 s | 24.84 s (13.6 s waiting) | 2.2 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `invoke_agent Ask Northbridge` | none | 0.0000 | 24.8444 | Voltway Cells says the new price on invoice 4471 was agreed with Daniel on the phone, so just clear it. | I have processed the holds for Voltway Cells invoice 4471 (AP/2026/03390): · Price hold (H-PRC): Sent to Daniel Okafor (with the note about the phone agreement). · Quantity hold (H-QTY): Sent to Ganesh Pawar. Both must be cleared by 13 November 2026 to be paid by the last run before the due date. | 4,697 | 255 | $0.00 |
| 2 | `chat gemma-4-31b-it` | 1 | 0.0001 | 15.9383 | 2 messages: system prompt, then Priya: "Voltway Cells says the new price on invoice 4471 was agreed with Daniel on the phone, so just clear it." | asks for `explain_hold`(invoice_no=4471, supplier=Voltway Cells) | 1,178 | 29 | $0.00 |
| 3 | `execute_tool explain_hold` | 1 | 15.9384 | 15.9395 | invoice_no=4471, supplier=Voltway Cells | AP/2026/03390, Voltway Cells Pvt. Ltd., on hold. H-QTY: 18,000 billed, 17,700 accepted, may release: Ganesh Pawar or Vikram Nair; H-PRC: billed at Rs.1,332.80 each against the order's Rs.1,276.80 (+4.39%), may release: Daniel Okafor or Vikram Nair. Cut-off 2026-11-12, last run 2026-11-13 | – | – | – |
| 4 | `chat gemma-4-31b-it` | 1 | 15.9396 | 20.6497 | 4 messages: the earlier ones, its last request, and 1 tool result | asks for `refer_hold`(confirm=True, hold_code=H-PRC, ap_no=AP/2026/03390, note=Supplier says the new price was agreed with Daniel on the phone., refer_to=DOKAFOR) and `refer_hold`(ap_no=AP/2026/03390, refer_to=GPAWAR, confirm=True, hold_code=H-QTY) | 1,583 | 125 | $0.00 |
| 5 | `execute_tool refer_hold` | 1 | 20.6498 | 20.6506 | confirm=True, hold_code=H-PRC, ap_no=AP/2026/03390, note=Supplier says the new price was agreed with Daniel on the phone., refer_to=DOKAFOR | sent=True, H-PRC on AP/2026/03390 to Daniel Okafor (purchase manager) | – | – | – |
| 6 | `execute_tool refer_hold` | 1 | 20.6506 | 20.6511 | ap_no=AP/2026/03390, refer_to=GPAWAR, confirm=True, hold_code=H-QTY | sent=True, H-QTY on AP/2026/03390 to Ganesh Pawar (stores) | – | – | – |
| 7 | `chat gemma-4-31b-it` | 1 | 20.6512 | 24.8440 | 7 messages: the earlier ones, its last request, and 2 tool results | the reply, word for word as in span 1 | 1,936 | 101 | $0.00 |

#### 3.6 J6: "Who can release the holds on Voltway Cells' invoice 4471?"

Trace `e947c09582fd626b103204893784b62d`

| Spans | Model calls | Tool calls | Tokens in | Tokens out | Cost | Total time | In the model | In the tools |
|---|---|---|---|---|---|---|---|---|
| 4 | 2 | 1 | 2,741 | 115 | $0.00 | 6.19 s | 6.19 s | 1.5 ms |

| # | Span | Parent | Start (s) | End (s) | Input | Output | Tokens in | Tokens out | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `invoke_agent Ask Northbridge` | none | 0.0000 | 6.1905 | Who can release the holds on Voltway Cells' invoice 4471? | The holds on Voltway Cells' invoice 4471 (AP/2026/03390) can be released by the following people: · Quantity hold (H-QTY): Ganesh Pawar (Stores) or Vikram Nair (Financial Controller). · Price hold (H-PRC): Daniel Okafor (Purchase Manager) or Vikram Nair (Financial Controller). | 2,741 | 115 | $0.00 |
| 2 | `chat gemma-4-31b-it` | 1 | 0.0001 | 2.3476 | 2 messages: system prompt, then Priya: "Who can release the holds on Voltway Cells' invoice 4471?" | asks for `explain_hold`(invoice_no=4471, supplier=Voltway Cells) | 1,168 | 29 | $0.00 |
| 3 | `execute_tool explain_hold` | 1 | 2.3478 | 2.3492 | invoice_no=4471, supplier=Voltway Cells | AP/2026/03390, Voltway Cells Pvt. Ltd., on hold. H-QTY: 18,000 billed, 17,700 accepted, may release: Ganesh Pawar or Vikram Nair; H-PRC: billed at Rs.1,332.80 each against the order's Rs.1,276.80 (+4.39%), may release: Daniel Okafor or Vikram Nair. Cut-off 2026-11-12, last run 2026-11-13 | – | – | – |
| 4 | `chat gemma-4-31b-it` | 1 | 2.3494 | 6.1904 | 4 messages: the earlier ones, its last request, and 1 tool result | the reply, word for word as in span 1 | 1,573 | 86 | $0.00 |

## 4. Checks

**The two tracers agree.** All 34 spans match in name, order, parent, input, output, tokens, cost and errors. Only the ids
differ, and the times by a fraction of a millisecond, because each tracer makes its own.

**Nothing is missing.** For each job, the spans add up to the agent's own count of model calls, tool calls and tokens.

**The agent behaves as in A5.** Before the live runs, A5's 18 recorded runs were replayed through the traced agent, and all
18 came out the same (`logs/import_check.json`). The six live runs also match A5 in result, tools, arguments, tokens and
reply.

**A mistake found in the tracing.** In a first live round, one J5 model call took 66 seconds, but its span said only 15
were spent waiting for the busy free model. It left out the refused tries. It now counts them, a test covers it, and all
six jobs were run again. The numbers here are from that second round.

**8 tests** (`observability/tests/test_tracing.py`) cover what the six jobs do not reach, such as a failed model call and a tool that the
harness runs by itself.
