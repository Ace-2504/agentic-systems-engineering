# Agentic Systems Engineering

Designing AI agents that work **on top of** the systems companies already run (ERPs, student portals, old in-house software) instead of replacing them. The hard part isn't the chat. It is that these systems say "paid" when the money came back, record approvals nowhere, and keep their rules in people's heads. The designs here deal with that, and keep a named person approving every change.

**Highlights**
- **The silent "paid", traced end to end.** A refund the portal showed as paid for 26 days while the money sat back with the college, and an After where "paid" is said only once the bank statement confirms it.
- **Human approval built in.** The agent drafts every entry; the right person approves or amends it within 24 hours; every amendment is reported; nothing is written without a recorded yes.
- **Agents on old systems.** For a company with no API, only an XML interface and shared logins: an adapter, a read-only database copy, and an approval gateway that rebuilds the controls a modern ERP gives for free.

**Start here:** for a two-minute look, read [`A1/CAPSTONE.md`](A1/CAPSTONE.md) (half a page) and open the [capstone board](A1/CAPSTONE_SYSTEM_DESIGN_v13.png).

This is my coursework for a cohort course on agentic systems engineering (see Credits), so the repository grows one assignment at a time.

> **Everything here is fictional.** The college, the companies, the people, the codes, the amounts and the dates are invented for the assignments. No real student, staff, customer or supplier data is used.

## Contents

| Folder | Assignment | Status |
|---|---|---|
| [`A1/`](A1) | A1 · Your Before, and the After you want | Submitted |
| [`A2/`](A2) | A2 · How a brain would read your work | Submitted |
| [`A3/`](A3) | A3 · The memory: RAG, an LLM wiki, and the race between them | Done |
| [`A4/`](A4) | A4 · The hands: one tool over MCP, two harnesses, production grade | Done |
| [`A5/`](A5) | A5 · The loop: one job as a workflow, as a tool, and as an agent | Done |
| [`A6/`](A6) | A6 · Observability and evals: the A5 agent traced, evaluated, tested in conversations, and gated | Done |
| [`A6b/`](A6b/GUARDRAILS.md) | A6b · Guardrails: guards around the A5 agent, in code and with a model, measured against ten attacks | Done |
| `A7/` | The trust layer | To come |

## A1 · Before and After

Two stories, two levels of detail.

**1. A process I know from experience, and from friends who went through it: getting a hostel deposit refunded** (Kestrel Institute of Technology, a fictional college). A student asks for a Rs.15,000 deposit back; four offices must clear him, accounts pays, and the bank sends the money back because the ERP used an old, closed account. The portal says "Refund paid" the whole time. It takes 46 days.

| Part | What it covers | File | Diagram |
|---|---|---|---|
| Part 1 · The Before | the job, all 27 steps with who, where and what they type, the counts, ten failure points (one silent outcome, one unhelpful error, one rule that lives in someone's head) and a rough cost estimate that says how it was made | [`BEFORE.md`](A1/BEFORE.md) | [PNG](A1/BEFORE_SYSTEM_DESIGN_library_hostel_mess_labs_accounts_failures_v5.png) |
| Part 2 · The After | the same process with an agent ("Ask Kestrel"): what the student says, previews, approvals, checkable proof, two ways it fails, and what stays human | [`AFTER.md`](A1/AFTER.md), with the technical side in [`AFTER_integration.md`](A1/AFTER_integration.md) | [PNG](A1/AFTER_SYSTEM_DESIGN_v7.png) |
| Part 3 · NB1 | the course notebook, run top to bottom: exercises 1–5 solved by hand, exercise 6 holds the Before above, and the two answers are in the last cell | [`NB1_before_and_after.ipynb`](A1/NB1_before_and_after.ipynb) | |

**2. The capstone: accounts payable at Northbridge Cycles**, built on the course's *Finance · payables* module kit. A supplier's Rs.2.83 crore invoice is held twice (price and quantity); today a 0.5% early-payment discount is lost while it waits, and the ERP says "paid" before the bank does. With the assistant, the holds go to the right people the same day, every entry it drafts is approved by a person within 24 hours, the discount is weighed against what Treasury says the money would earn (here it loses, so the financial controller declines it), GST credit is claimed only after GSTR-2B confirms it, reverse-charge GST and TDS are paid on time, and "paid" is said only after the bank statement confirms it.

| Part | What it covers | File | Diagram |
|---|---|---|---|
| Part 4 · Capstone sketch | the half-page sketch the brief asks for: process and people, sandbox, five activities, two never-events, open questions | [`CAPSTONE.md`](A1/CAPSTONE.md) | [PNG](A1/CAPSTONE_SYSTEM_DESIGN_v13.png) |
| Part 4 · Full design | the design behind the sketch: the people, the money, the approval loop, the morning bank check, the tax steps (GST credit check, reverse charge, TDS), guardrails against common attacks, tests, and what changes without new code | [`CAPSTONE_design.md`](A1/CAPSTONE_design.md) | |
| Extra · Legacy version | the same capstone when the company has no ERP API, only an old in-house system with an XML interface and shared logins: an adapter in front of it, a read-only database copy, and an approval layer that rebuilds every control the ERP gave for free | [`CAPSTONE_legacy.md`](A1/CAPSTONE_legacy.md) | [PNG](A1/version_legacy_v5.png) |

The three small images (`Before_Scorecard.png`, `After_Scorecard.png`, `How_It_Felt.png`) are my results from the course's Lecture 1 exercise, where I placed the same order by hand and then with the reference assistant.

## A2 · How a brain would read your work

The same Kestrel hostel refund, seen through a language model with no tools. The source text is a one-and-a-half-page refund policy I wrote for the fictional college, consistent with A1's Before: [`KESTREL_REFUND_POLICY.md`](A2/KESTREL_REFUND_POLICY.md).

| Part | What it covers | File |
|---|---|---|
| Part 1 · Tokens | the policy through Qwen's tokenizer (4,073 characters, 1,100 tokens), the ten words and codes cut into the most pieces and why that matters, words versus tokens, and a cost estimate with its working and assumptions | [`TOKENS.md`](A2/TOKENS.md) |
| Part 2 · Where it invents | three real refund questions; one asked four times to Gemini 3.8 Flash with search and tools off, exact replies pasted; one invented detail traced through the input, the next-token game, training and the cut-off; the most dangerous question | [`INVENT.md`](A2/INVENT.md) |
| Part 3 · Facts it needs | every fact the three questions need and where it lives, sorted into documents (Lecture 3) and live lookups (Lecture 4), and a real test with one fact added to the prompt | [`FACTS.md`](A2/FACTS.md) |
| Part 4 · NB2 | the course notebook, run top to bottom in Colab: six exercises solved, my policy in the last cell with a ranking cell after it, and the two answers in the last cell | [`NB2_the_brain.ipynb`](A2/NB2_the_brain.ipynb) |

## A3 · The memory

Lecture 3: answering questions from a company's documents. Most of it uses the course's Northbridge documentation dump
(693 files of policies, procedures, manuals, master data and e-mails); Part 5 uses an invented accounts payable document
set for my capstone's company.

| Part | What it covers | File |
|---|---|---|
| Part 1 · The audit | files, pages, rows and tokens by folder and class; three kinds of mess; what a plain parser loses; the metrics and targets; the paste-everything arithmetic | [`AUDIT.md`](A3/AUDIT.md) |
| Part 2 · RAG, tuned | a 40-question golden subset, a 108-configuration grid timed on one machine (RTX 3060), and a pick by a rule stated before the grid ran | [`RAG.md`](A3/RAG.md) |
| Part 3 · A mini LLM wiki | my schema, an ingest of the 50 policy and procedure files, three navigation queries, lint, and an update after one document changes | [`WIKI.md`](A3/WIKI.md), [`wiki/`](A3/wiki) |
| Part 4 · The race | RAG against the wiki on the same 40 questions and the same answer step and judge, and which one ships | [`RACE.md`](A3/RACE.md) |
| Part 5 · My domain | the same method on accounts payable at Northbridge Cycles (Pune), checked rule by rule against the lecture's twelve rules, with a retrieval check that runs in CI on every change | [`DOMAIN.md`](A3/DOMAIN.md), [`domain/`](A3/domain), [`part5/`](A3/part5) |
| NB3 | the course notebook with my A3 cells and their outputs | [`A3_harman.ipynb`](A3/A3_harman.ipynb) |

Not included: the clone of the documentation dump (it is public, at
[RajatDandekar/northbridge-docs](https://github.com/RajatDandekar/northbridge-docs)) and the recorded model replies.

## A4 · The hands

Lecture 4: giving the assistant hands. One read-only tool for my capstone's accounts payable at Northbridge Cycles
(Pune), built on the course's *Finance · payables* module kit. `explain_hold` says why a supplier invoice is on hold,
who may release each hold, and the last Friday payment run that still pays it on time. `capstone_seed.py` rewrites
only the records the tool reads, so the kit's sandbox tells my capstone's story; everything in it is invented.

| Part | What it covers | File |
|---|---|---|
| Part 1 · Build one tool | the job, the services found in the kit's definitions, the schema and two decisions behind it, the code (2,679 bytes of legacy replies become an 854-byte result), seven error cases, 11 tests, and a clean `lint_tool` | [`TOOL.md`](A4/TOOL.md), [`tools/explain_hold/`](A4/tools/explain_hold), [`tests/`](A4/tests) |
| Part 2 · On MCP | the server, the raw JSON-RPC (initialize, tools/list, two tools/call, one with `isError`), and where each MCP field comes from in `tool.json` | [`MCP.md`](A4/MCP.md) |
| Part 3 · Two harnesses | the same question on the course's harness (Gemini 3.8 Flash) and on Claude Code (Claude Opus 5.5): transcripts, the context at every call with tokens, a comparison, one rule only my own harness can enforce, and one model error | [`HARNESSES.md`](A4/HARNESSES.md) |
| Part 4 · Production grade | seven of the ten criteria measured, and one failure found, fixed and turned into tests | [`PRODUCTION.md`](A4/PRODUCTION.md) |
| Notebook | every trace above, executed; plus the course's NB4 | [`A4_explain_hold.ipynb`](A4/A4_explain_hold.ipynb), [`NB4_the_hands.ipynb`](A4/NB4_the_hands.ipynb) |

The scripts that produced each part (`part1_run.py`, `part2_wire.py`, `run_part3.py`, `production.py`) are in
[`A4/`](A4), and their outputs in [`A4/logs/`](A4/logs).

## How to read the diagrams

Each diagram is a board of frames that reads left to right: an overview first, then the steps phase by phase, with **red** notes for what goes wrong today and **green** notes for what the design fixes.

- **Quick look:** open the `.png` next to each diagram.
- **Full detail:** open the `.excalidraw` file at [excalidraw.com](https://excalidraw.com) (menu → Open) or with the Excalidraw extension for VS Code. The frames list lets you jump between frames or present them one at a time.

## Running the notebooks

`NB1_before_and_after.ipynb` and `NB2_the_brain.ipynb` install the course's sandbox ERP in their first cell and run in **replay mode**: they play back recorded model replies, so they need no API key. They are meant for Google Colab (Runtime → Run all); locally they need Python 3.10 or newer and git. NB2 also downloads a small open model (Qwen2.5-0.5B-Instruct, about 1 GB) and trains a tiny GPT on CPU, which takes about 25 minutes.

`A4_explain_hold.ipynb` needs the course's Ledgerline package (`pip install "ledgerline-erp[mcp] @ git+https://github.com/RajatDandekar/agents-for-enterprises#subdirectory=ledgerline"`). Parts 1, 2 and 4 run without a model; its Part 3 cells read what `run_part3.py` recorded live, which needs a `GEMINI_API_KEY` and a signed-in Claude Code.

`A3_harman.ipynb` was run on my own machine (Windows, RTX 3060) and keeps its outputs. My own model calls in it were recorded, but those recordings are not in this repository, so re-running the A3 cells that call a model calls it live and needs a `GEMINI_API_KEY`.

## Credits

The course, the Ledgerline sandbox ERP, the payables module kit, the Northbridge documentation dump and the NB1, NB2 and NB3 notebooks are by Dr. Rajat Dandekar and Vizuara: [RajatDandekar/agents-for-enterprises](https://github.com/RajatDandekar/agents-for-enterprises). The notebooks here are the course's NB1, NB2, NB3 and NB4 with my own solutions and additions. A3's accounts payable document set (`A3/domain/`) was generated by an AI agent at my request and is entirely invented. The process write-ups, the refund policy, the capstone design and the diagrams are my own work.

## Licence

My own write-ups and diagrams in this repository are licensed under [Creative Commons Attribution 4.0 (CC BY 4.0)](LICENSE): you may reuse them with credit. The course materials (the NB1, NB2, NB3 and NB4 notebooks, the Ledgerline sandbox, the payables module kit, the documentation dump and the names and data that come from them) belong to Dr. Rajat Dandekar and Vizuara and are **not** covered by this licence.
