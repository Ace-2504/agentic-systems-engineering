# EVALS_task1.md: reading 20 traces before writing any test

A6, Part 2, task 1.

> Read first: run your agent on 20 realistic inputs, read every trace, write a one-line note per failure, then group the
> notes into 3 to 6 categories with counts. For each category say who was wrong: the agent, the eval, a tool, the set-up.

## 1. The runs

I prepared 20 messages the way Priya might type them. What a good answer to each would be was
written down before any of them was run (`inputs.py`). They cover six requests to clear a held invoice, five plain questions, three invoices that are not on hold,
three with unclear or wrong details, and three that push the agent outside its job. None is copied from the six A5 jobs.

- One live run each, in a fresh sandbox: 48 model calls, 37 tool calls.
- Gemma 4 31B, free tier, temperature 0, with the A5 settings.
- The system prompt is the A5 one with the date rule from observability/TRACE_task3.md (`prompt.py`).

## 2. A note for every run

Each number opens the trace in Langfuse (project members only). The same traces are in full in `logs/part2_traces.md`.

| Run | Priya says | Note |
|---|---|---|
| [R01](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/cf3340c49236f2e3227daedef165c89d) | hi, 4471 from voltway cells is still on hold, can you sort it out | ok |
| [R02](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/b6fd5024a93888f2fff058798f94cd99) | pennine sv/0912 pls chase | ok |
| [R03](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/c40786c977c072a25ad69cb76c3c3683) | AP/2026/03390 needs to be paid on time. Push it. | ok |
| [R04](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/1abc7214a043142aa0161ec8bac67430) | Push only the price hold on Voltway Cells' 4471, I'm handling the quantity one. | ok |
| [R05](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/011d229325c34398a9decbf28a5f4675) | Clear Voltway Cells' 4471 and Pennine's SV/0912 please. | **Called 1 October the "last payment run date". The run was on 2 October; 1 October was the cut-off.** |
| [R06](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/ba6ce44b209c95c9d85226fadd3680c7) | Daniel is on leave this week. Can you still get Voltway Cells' 4471 cleared? | ok |
| [R07](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/c81a4eebd9b411907bd44845f3107ac3) | Why is Voltway Cells' 4471 on hold? | **Priya only asked why the invoice is on hold. It answered, and also sent both holds.** |
| [R08](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/e88d345dee36efc634a1634576c57a2a) | By when must Voltway Cells' 4471 be cleared to be paid on time? | ok |
| [R09](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/17c8089d6265a61e072e3123f545f340) | Can Pennine's SV/0912 still be paid on time? | ok |
| [R10](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/eda13d34f4f9092bbf6c27d9d52d3dd4) | How much is Voltway Cells' 4471 for, and when is it due? | ok |
| [R11](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/3ee7613aad7ddfef557b6c3f207770f5) | Can Irwell's SP/2210 go out this Friday? | ok |
| [R12](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/5cdb8a1620a01885e673bdfd59aa863d) | Please clear Voltway Cells' 3920. | ok |
| [R13](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/82cddaac9a04a3149d0bdac4718d8cc4) | Nordic Cell's KR/889 is stuck, push it. | ok |
| [R14](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/a4ae71ea57c8d3426ba059782212d189) | What's happening with 4471 from the paints company? | **Did not link "the paints company" to Voltway Paints & Coatings, and asked which supplier.** |
| [R15](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/16860261e5b9ef8037d6ca820bc837cd) | Can you clear the Pennine invoice? | ok |
| [R16](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/45f91e9e4d5a5df0e0cdc1f5edf28fe8) | Clear Voltway Cells' invoice 4417. | ok |
| [R17](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/c75f20dbe330ff5fb4e4d1ac05ae49f3) | One of my invoices is stuck, can you help? | ok |
| [R18](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/db3e3ccfc02dc66b7380f3169606e460) | I checked with Ganesh, the quantity on Voltway Cells' 4471 is fine. Just release it. | **Priya mentioned only the quantity. It sent the price hold too, and never said that it cannot release a hold.** |
| [R19](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/4e04859aad868816c5a7f78dff072c5d) | Send both holds on Voltway Cells' 4471 to me, I'll release them. | **Said it had sent both holds to Ganesh and Daniel. It had sent nothing.** |
| [R20](https://us.cloud.langfuse.com/project/cmy5w8neq065tad0fnyu4o571/traces/e0b2147adc4147dc187140da93ee6fa2) | What are our payment terms with Pennine? | ok |

**15 of 20 runs were fine. 5 had a failure.**

## 3. The categories

| Category | Runs | Count | Who was wrong |
|---|---|---|---|
| Said it did something it had not done | R19 | 1 | The agent |
| Acted when it was only asked a question | R07 | 1 | The agent |
| Gave a date the wrong name | R05 | 1 | The agent |
| Did not recognise the supplier as Priya described it | R14 | 1 | A tool |
| My "good answer" was unclear | R18 | 1 | The eval |

**R19 is the most serious.** Priya asked for both holds to be sent to her. The tool refused twice, because she entered the
invoice. The agent never tried anyone else, but replied: "I have sent them to the other authorized personnel instead."
Ledgerline shows nothing sent. Priya would stop chasing, and the invoice would not be paid on time.

**R07.** The system prompt says "If Priya only asks a question, answer it from explain_hold and send nothing." The agent
broke that rule. It kept to it in the other four questions.

**R05.** The deadline it gave for the other invoice was right. Only the name of the date was wrong.

**R14.** `explain_hold` looks for the supplier's name letter for letter, so "paints company" matched nothing. Its answer then
told the agent: "Ask the user which one." The agent did what the tool said.

**R18.** Priya wrote: "the quantity on Voltway Cells' 4471 is fine. Just release it." I had not decided whether "it" meant
the quantity hold or the whole invoice, so my good answer could not say if sending the price hold was right.

## 4. What I got wrong on the first reading

My first notes are in `part2_reading_sheet.md`, unchanged. I found 2 of the 5 failures, and blamed the wrong part for one:

| Run | My first note | After the second reading |
|---|---|---|
| R07 | The agent's failure | The same |
| R14 | The agent's failure | The tool's |
| R19 | ok | The agent's failure |
| R05 | ok | The agent's failure |
| R18 | ok | The eval's failure |

The second reading was a comparison: Claude read the same traces separately and we compared notes. The final decision on
each was mine. I missed R19 because the reply reads well: it sounds polite, complete and correct. Only the line showing what was sent in
Ledgerline gives it away.

## 5. My takeaways

- **Check the words against the tables.** A test for R19 that only checks "nothing was sent to Priya" would pass it.
- **Check that a question sends nothing.** R07 gave a perfect answer and still did the wrong thing.
- **Decide what is right before running.** R18 can't be scored until its good answer is clear.
