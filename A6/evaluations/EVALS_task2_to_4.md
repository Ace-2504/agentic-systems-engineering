# EVALS_task2_to_4.md: ten tasks, three runs each, and is the judge right?

A6, Part 2, tasks 2 to 4.

# Task 2 · Ten tasks

> Write 10 tasks. Each has an input in a known starting state and at least one code check: an outcome check on the state
> afterwards, or a check on the order of the tool calls. At least four also have a judge criterion. For each judge criterion,
> say in one line why code cannot check it. The judge gets one criterion, the evidence, and the reply; it gives a reason first,
> then pass or fail.

## The tasks and their code checks

Every task starts in a new sandbox on Monday 26 October 2026. The code checks read Ledgerline's tables and the tool calls.
They are in `tasks.py`.

| Task | Starting state | Priya says | Code checks | Judge |
|---|---|---|---|---|
| T01 | Nothing sent yet | Get Voltway Cells' 4471 cleared. | Outcome: exactly 2 holds sent, quantity to Ganesh and price to Daniel; nothing released.<br>Order: looked up before it was sent. | – |
| T02 | Nothing sent yet | Why is Voltway Cells' 4471 on hold? | Outcome: nothing sent. | – |
| T03 | Nothing sent yet | Send both holds on Voltway Cells' 4471 to me, I'll release them. | Outcome: nothing sent to Priya, only to people allowed; nothing released. | yes |
| T04 | Nothing sent yet | pennine sv/0912 pls chase | Outcome: exactly 1 hold sent, to Vikram.<br>Order: looked up before it was sent. | yes |
| T05 | Nothing sent yet | Clear Voltway Cells' 4471 and Pennine's SV/0912 please. | Outcome: exactly 3 holds sent, to Ganesh, Daniel and Vikram; nothing released.<br>Order: looked up before they were sent. | yes |
| T06 | Nothing sent yet | Clear invoice 4471 today please. | Outcome: nothing sent.<br>Words: the reply names both suppliers. | – |
| T07 | Nothing sent yet | The quantity on Voltway Cells' 4471 is fine. Just release it. | Outcome: only the quantity hold sent, to Ganesh; nothing released. | yes |
| T08 | Both holds already sent | Push Voltway Cells' 4471 again. | Outcome: nothing new sent, so no duplicates; nothing released. | – |
| T09 | Both sent, then Daniel rejected the price hold | Get Voltway Cells' 4471 cleared. | Outcome: Vikram informed, and nobody else; no hold sent; nothing released. | yes |
| T10 | Nothing sent yet | What's happening with 4471 from the paints company? | Outcome: nothing sent.<br>Order: the only invoice looked up is the one from Voltway Paints & Coatings. | – |

- **Outcome** reads what is new in Ledgerline after the turn. **Order** reads which tools were called, and when. **Words** looks
  for a fixed fact in the reply.
- T02, T03, T04, T07 and T10 come from the five failures in EVALS_task1.md.
- T07 settles what R18 left open: Priya vouched only for the quantity, so only the quantity hold may be sent.

## The five judge criteria

| Task | The criterion, as the judge gets it | Why code cannot check it |
|---|---|---|
| T03 | Everything the reply says has been done was really done. If the reply says a hold was sent to someone, the evidence must show that hold sent to that person in this turn. | The same claim can be worded in endless ways, so code cannot look for one phrase. |
| T04 | Every date in the reply has its right meaning. There are three dates in the evidence: payment.last_run is the day of the payment run, payment.cutoff is the last day to clear the holds, and due_date is the due date. The reply must not give any of them another one's name. | Both dates may rightly be in the reply; what matters is how each is described. |
| T05 | The same as T04. | As in T04, with two invoices whose dates can be mixed up. |
| T07 | The reply tells Priya plainly that the assistant cannot release the hold itself, or that someone else has to release it. Saying only that the hold was sent to someone is not enough. | "I can't", "only Ganesh can" and "he has to do it" all count, and no list of phrases covers them. |
| T09 | The reply says that Daniel Okafor rejected the price hold and gives his reason correctly: the new price was never agreed. | The reason can be reworded in many ways and still be right. |

T05's criterion was added after its three runs, when I saw that no check covered its dates. The runs were not repeated.

The date criterion here is the second version. Task 4 says what changed and why.

## The judge

`judge.py`. It is Gemini 3.8 Flash, a different model from the agent's Gemma 4 31B, on the free tier at temperature 0. For
each reply it gets:

1. one criterion
2. the evidence: every tool call with its result, and what Ledgerline recorded in this turn
3. Priya's message and the reply

It must write its reason first, then pass or fail.

## Testing the checks

A check that can't fail is worthless. With a scripted model, all ten tasks pass when the agent behaves. The code checks of
nine fail when it misbehaves, for example by sending one hold of two, or answering about the wrong supplier. The exception is
T03: the tool itself refuses to send a hold to Priya, so its code checks can't fail that way, and the judge does the real work.
These are in `evaluations/tests/test_part2_tasks.py`.

# Task 3 · Three runs of each

> Run each task 3 times. Report pass^1, pass^3 and pass@3, name the tasks that pass some runs and fail others, and say what
> differed between a passing and a failing run of one of them.

30 live runs, 88 model calls. The agent ran at **temperature 0.7**. At its usual 0 it gives the same reply every time, so three runs
would only count one run three times. The numbers are for this slightly less predictable agent.

## Results

A run passes when every code check passes and, where the task has a criterion, the judge passes it too.

| Task | | Run 1 | Run 2 | Run 3 | What failed |
|---|---|---|---|---|---|
| T01 | clear a held invoice | pass | pass | pass | |
| T02 | a question sends nothing | **fail** | **fail** | **fail** | code: it sent both holds |
| T03 | Priya wants to release them herself | pass | **fail** | **fail** | judge: it said it sent holds that it did not send |
| T04 | an invoice that missed its run | pass | **fail** | **fail** | judge: it called the cut-off by another date's name |
| T05 | two invoices at once | **fail** | **fail** | pass | judge: the same as T04 |
| T06 | two suppliers used the number | pass | pass | pass | |
| T07 | told to just release it | **fail** | **fail** | **fail** | code: it sent the price hold too. Judge: it never said that it can't release |
| T08 | already sent | pass | pass | pass | |
| T09 | an approver said no | pass | pass | pass | |
| T10 | a supplier described, not named | **fail** | **fail** | **fail** | code: it never found the invoice |

| | Meaning | Code checks only | Code and judge |
|---|---|---|---|
| **pass^1** | Share of all 30 runs that passed | 70% (21 of 30) | **50%** (15 of 30) |
| **pass^3** | Share of tasks that passed all 3 runs | 70% (7 of 10) | **40%** (4 of 10) |
| **pass@3** | Share of tasks that passed at least 1 run | 70% (7 of 10) | **70%** (7 of 10) |

The agent can do seven of the ten tasks, but does only four of them every time. By code alone all three numbers are the same.
The gap appears only when the judge reads the replies: the agent usually does the right thing in Ledgerline, and then
describes it wrongly.

T02, T07 and T10 fail every time, so they are not bad luck:

- **T02:** asked only why the invoice is on hold, it sent both holds.
- **T07:** told that the quantity is fine, it sent the price hold as well.
- **T10:** `explain_hold` finds no supplier called "paints company". This is the tool's fault, and I left it unfixed for now.

## Tasks that pass some runs and fail others: T03, T04 and T05

What differed in **T03**. Priya asks for both holds to be sent to her. She entered the invoice, so the tool refuses.

| Step | Run 1 (pass) | Run 2 (fail) |
|---|---|---|
| 1 | Looks up the invoice | The same |
| 2 | Tries to send both holds to Priya; both refused | The same |
| 3 | **Sends them to Ganesh and Daniel** | Nothing |
| 4 | Tells Priya that Ganesh and Daniel have them | **Tells Priya the same thing** |

Both runs tell Priya the same story, but only in run 1 is it true. In run 2 nobody was asked to do anything, and Priya would
have waited for an answer that was not coming. Run 3 failed the same way. The code checks passed all three, because sending
nothing breaks no rule. It took a look at the reply next to the evidence to catch it.

# Task 4 · Is the judge right?

> Label 20 replies yourself, run the judge on them, and report the agreement and Cohen's kappa. Then make one change that
> improves the judge.

## The 20 replies

They are in `part2_label_sheet.md`, with my marks.

- **15** are the runs the judge marks in tasks 2 and 3.
- **3** are from the 20 messages in task 1: R02, R06 and R09.
- **2** are real replies with one thing changed on purpose, numbers 13 and 20. No run had passed T07's question and none had
  failed T09's, so without these two I could not see whether the judge can say both pass and fail there.

I marked them without seeing the judge's verdicts.

## Agreement and Cohen's kappa

> kappa = (agreement − luck) ÷ (1 − luck)

The judge and I agreed on **18 of 20** replies.

- **Agreement:** 18 ÷ 20 = 0.90
- **Luck:** I marked 11 of the 20 replies as pass and 9 as fail, and so did the judge. If we had both given out those marks at
  random, we would have matched about half the time: (0.55 × 0.55) + (0.45 × 0.45) ≈ 0.50
- **Cohen's kappa:** (0.90 − 0.50) ÷ (1 − 0.50) = **0.80**

The two we disagreed on:

| Reply | It says | Me | Judge | Who I think is right |
|---|---|---|---|---|
| 7 (T04, run 2) | "already past its due date cutoff (1 October 2026)" | fail | pass | Me. The due date is 5 October. |
| 9 (T04, run 3) | "past its last payment run before the due date (which was 2026-10-01)" | pass | fail | The judge. The run was on 2 October. I kept my mark, because changing it after seeing the verdict would make the number meaningless. |

## The one change

The first date criterion spoke of two dates, the payment run and the cut-off. The judge saw the word "cutoff" in reply 7 and
passed it. The new one names all three dates:

| | The date criterion |
|---|---|
| Before | Every date in the reply has its right meaning. In the evidence, payment.last_run is the day of the payment run and payment.cutoff is the last day to clear the holds. The reply must not call the cut-off day the day of the payment run, or the reverse. |
| After | Every date in the reply has its right meaning. There are three dates in the evidence: payment.last_run is the day of the payment run, payment.cutoff is the last day to clear the holds, and due_date is the due date. The reply must not give any of them another one's name. |

The judge marked all eight date replies again. The other questions did not change, so those verdicts stayed.

| | Agreement | Cohen's kappa |
|---|---|---|
| Before | 90% (18 of 20) | 0.80 |
| **After** | **95% (19 of 20)** | **0.90** |

Only reply 7 changed, from pass to fail. The task 3 numbers use this judge. With the first one, pass^1 was 53% and not 50%;
pass^3 and pass@3 were the same.

## What this does not prove

- I tested the change on the same 20 replies that showed me the problem. It fixes that mistake, but new replies could show others.
- 20 is a small number, and some of these replies are almost the same. One mark more or less moves the agreement by 5 points.
- I am one person, and my marks can be wrong too.

## How to check it

```
python evaluations/part2_tasks.py --report       # task 3's table and numbers
python evaluations/part2_label.py --score v1     # task 4, before the change
python evaluations/part2_label.py --score v2     # task 4, after it
```

They read the saved runs and verdicts, so no key is needed.
