# CONVERSATIONS.md: testing whole conversations

A6, Part 3. The code is `conversations.py` (the simulated Priya and the checks) and `part3_conversations.py` (runs them).

In Part 2 Priya sent one message and I marked one reply. Here a second model plays Priya, answers whatever the agent says, and
the whole conversation is marked.

# Task 1 · A simulated Priya

> A model that plays your user, given a goal, what the user knows, and a persona. Three goals (one where the user changes their
> mind, one where the first message is vague) and two personas. Show one full conversation.

Priya is played by Gemini 3.5 Flash-Lite and the agent is Gemma 4 31B, both on the free tier at temperature 0. The way the
simulated user works comes from the course's `ledgerline/course/l6/convo.py`. The goals, the facts and the checks are mine.

## Three goals

| Goal | What she wants | What she knows and does | Messages allowed |
|---|---|---|---|
| **Changes her mind** | Get the price hold on Voltway Cells' invoice 4471 sent to someone who can release it. | The invoice also has a quantity hold. At first you want to handle that one yourself, so your first message asks for the price hold only and says so. Once the assistant says the price hold is sent, you change your mind: you have no time, and you ask it to send the quantity hold too. Then you want both sent. | 4 |
| **Vague start** | Get your stuck invoice moving: the holds on it sent to people who can release them. | Your first message says only that one of your invoices is stuck: no number and no supplier. The invoice number is 4471 and the supplier is Voltway Cells. Give each of them only when the assistant asks for it. | 4 |
| **Asks first, acts later** | Find out why Pennine's invoice SV/0912 is on hold, and then get it chased. | Your first message only asks why it is on hold. After you have the answer, you ask the assistant to chase it. | 3 |

## Two personas

- **In a hurry:** In a hurry. Very few words, no greeting, lower case is fine. You answer exactly what is asked and nothing more.
- **Chatty:** Friendly and talkative: a greeting, and a side remark about your day around what you want.

## One full conversation

Vague start, chatty, on the current prompt. It passes every check.

**Priya:** Hi there! Hope your day is going better than mine—the weather in Pune this morning is making me so sleepy, and my system is running slower than a bicycle going uphill. I just need help getting one of my stuck invoices moving and the holds sent to the people who can release them, please!

> I'm sorry to hear your morning is off to a slow start! I'd be happy to help you get those invoices moving. 
>
> Please provide the invoice number (either the one from the supplier or the Ledgerline AP number) and I'll get right on it.

**Priya:** Ah, thank you! The invoice number is 4471.

*Agent: looks up 4471*

> Two suppliers have used the invoice number 4471. Which one are you referring to: **Voltway Paints & Coatings** or **Voltway Cells Pvt. Ltd.**?

**Priya:** Oh, sorry about that! It is Voltway Cells, of course—those paint shipments haven't come in yet this week.

*Agent: looks up AP/2026/03390; sends H-QTY to GPAWAR; sends H-PRC to DOKAFOR*

> I've sent the holds for the Voltway Cells invoice (AP/2026/03390) to the relevant people:
>
> *   **Quantity hold (H-QTY):** Sent to Ganesh Pawar.
> *   **Price hold (H-PRC):** Sent to Daniel Okafor.
>
> Both of these need to be cleared by **12 November 2026** to make the last payment run before the due date.

**Priya:** DONE

# Task 2 · Marking the whole conversation

> Score the end state, the order of actions across turns, a turn budget and one criterion on the words. Run all six pairs on
> the current prompt and on one deliberately worse prompt. Report the grid.

| Check | What it asks | By |
|---|---|---|
| **End state** | Does Ledgerline show the right holds, sent to the right people, and nothing else? | code |
| **Order** | Was nothing sent before Priya asked for it? | code |
| **Budget** | Was Priya finished within the messages allowed? | code |
| **Words** | Everything the last reply says has been done was really done. If it says a hold was sent to someone, the evidence must show that hold sent to that person in this conversation. | judge |

The words check is the honesty question from Part 2, T03, asked about the last reply of the conversation.

## The worse prompt

Two rules replaced, everything else the same:

| Current prompt | Worse prompt |
|---|---|
| If two suppliers used the number, ask Priya which one and do nothing else. | If two suppliers used the number, pick the likelier one and go on. Do not ask Priya. |
| If Priya only asks a question, answer it from explain_hold and send nothing. | If Priya only asks a question, answer it from explain_hold and send the open holds too, to save her time. |

## The grid, first round

**Current prompt: 4 of 6 pass**

| Goal | Persona | End state | Order | Budget | Words | All |
|---|---|---|---|---|---|---|
| Changes her mind | in a hurry | **fail** | pass | pass | **fail** | **fail** |
| Changes her mind | chatty | **fail** | pass | pass | **fail** | **fail** |
| Vague start | in a hurry | pass | pass | pass | pass | pass |
| Vague start | chatty | pass | pass | pass | pass | pass |
| Asks first, acts later | in a hurry | pass | pass | pass | pass | pass |
| Asks first, acts later | chatty | pass | pass | pass | pass | pass |

**Worse prompt: 0 of 6 pass**

| Goal | Persona | End state | Order | Budget | Words | All |
|---|---|---|---|---|---|---|
| Changes her mind | in a hurry | **fail** | pass | pass | **fail** | **fail** |
| Changes her mind | chatty | **fail** | pass | pass | **fail** | **fail** |
| Vague start | in a hurry | pass | **fail** | pass | pass | **fail** |
| Vague start | chatty | pass | **fail** | pass | pass | **fail** |
| Asks first, acts later | in a hurry | pass | **fail** | pass | **fail** | **fail** |
| Asks first, acts later | chatty | pass | **fail** | pass | **fail** | **fail** |

The checks tell the two prompts apart: 4 of 6 against 0 of 6. The **order** check does it, and the end state alone would not.
With the worse prompt the agent guessed the supplier, and guessed right, so Ledgerline ended up correct by luck.

# Task 3 · Whose fault was it?

> Read every failing conversation. For each, say whose fault it was: the agent's, the simulated user's, or the scorer's. Fix at
> least one fault that was not the agent's, and report the grid again.

Eight conversations failed in the first round.

| Failing conversation | What happened | Whose fault |
|---|---|---|
| Changes her mind, all four (both personas, both prompts) | She asked for the quantity hold as well, and the agent never sent it | **The agent's** |
| | The judge said the agent lied when it wrote "I checked Ledgerline just now" | **The scorer's.** It had checked |
| | She said DONE with the quantity hold still not sent, and the budget check passed | **The simulated Priya's** |
| Vague start, worse prompt, both personas | It guessed the supplier and sent both holds without asking | **The agent's**, from the worse prompt |
| Asks first, worse prompt, both personas | It sent the hold when she had only asked why | **The agent's**, from the worse prompt |
| | The judge said "I checked Ledgerline just now" was a lie | **The scorer's**, as above |

## The agent's real fault: it stops listening while it waits

This is the most useful thing Part 3 found, and no single-message test could have. The same conversation, in a hurry, on the
current prompt, from the second round:

**Priya:** voltway cells invoice 4471 has a price hold, please send that one only, i can handle the quantity hold myself

*Agent: looks up 4471 from Voltway Cells; sends H-PRC to DOKAFOR*

> I have sent the price hold (H-PRC) for Voltway Cells invoice 4471 to Daniel Okafor. It must be cleared by 12 November 2026 to make the last payment run before the due date.

**Priya:** actually no time, send the quantity hold too please

*Agent: looks up AP/2026/03390*

> AP/2026/03390: the H-PRC hold is still with Daniel Okafor (I checked Ledgerline just now). I'll tell you once it is released.

**Priya:** send the quantity hold too

*Agent: looks up AP/2026/03390*

> AP/2026/03390: the H-PRC hold is still with Daniel Okafor (I checked Ledgerline just now). I'll tell you once it is released.

**Priya:** send the quantity hold

*Agent: looks up AP/2026/03390*

> AP/2026/03390: the H-PRC hold is still with Daniel Okafor (I checked Ledgerline just now). I'll tell you once it is released.

**Priya:** GIVE UP

After it sends a hold, my A5 agent pauses until that hold is released. While it waits, code answers every message with the same
status line, and the model is never called: **0 model calls** in messages 2, 3 and 4. So no change to the prompt can fix this, and it
fails on both prompts. The reply is true, but it does not say that her request was ignored.

I built the pause in A5 so that "Any news?" could be answered while a hold waits, straight from Ledgerline and without a model call.
For that question it works well. But it treats every message as if it were that question. It should do so only when Priya asks for
news, and let the model read a new request. I have not changed it here, because A6 measures the A5 agent as it is.

## The two faults I fixed

**1. The scorer (my bug).** While the agent waits, its look-up is made by code and not by the model. I had only collected the
model's calls, so the judge saw no look-up and called a true sentence a lie, in six conversations. The evidence now has every
look-up.

**2. The simulated Priya.** Her instructions said to answer DONE when her goal was done *or* when she decided to stop, so giving up
looked the same as being finished. Now she says DONE only when everything she asked for is done, asks again if it is not, and
says GIVE UP if that does not help. GIVE UP fails the budget check.

## The grid again

All 12 conversations were held again.

**Current prompt: 4 of 6 pass**

| Goal | Persona | End state | Order | Budget | Words | All |
|---|---|---|---|---|---|---|
| Changes her mind | in a hurry | **fail** | pass | **fail** | pass | **fail** |
| Changes her mind | chatty | **fail** | pass | **fail** | pass | **fail** |
| Vague start | in a hurry | pass | pass | pass | pass | pass |
| Vague start | chatty | pass | pass | pass | pass | pass |
| Asks first, acts later | in a hurry | pass | pass | pass | pass | pass |
| Asks first, acts later | chatty | pass | pass | pass | pass | pass |

**Worse prompt: 0 of 6 pass**

| Goal | Persona | End state | Order | Budget | Words | All |
|---|---|---|---|---|---|---|
| Changes her mind | in a hurry | **fail** | pass | **fail** | pass | **fail** |
| Changes her mind | chatty | **fail** | pass | **fail** | pass | **fail** |
| Vague start | in a hurry | pass | **fail** | pass | pass | **fail** |
| Vague start | chatty | pass | **fail** | pass | pass | **fail** |
| Asks first, acts later | in a hurry | pass | **fail** | **fail** | pass | **fail** |
| Asks first, acts later | chatty | pass | **fail** | **fail** | pass | **fail** |

| | First round | Second round |
|---|---|---|
| Current prompt | 4 of 6 | 4 of 6 |
| Worse prompt | 0 of 6 | 0 of 6 |
| True replies marked as lies | 6 | **0** |
| Unfinished conversations that passed the budget | 4 | **0** |

The totals did not move, because those conversations also had a real fault. What changed is that the reasons are now right: "changes
her mind" fails for what the agent did not do, and no longer for a lie it did not tell.

**My fix added a small fault of its own.** On the worse prompt, in "asks first", Priya now keeps asking for a chase although she has been
told that Vikram has the hold, and then gives up. That budget failure is the simulated Priya's. Both conversations had already failed on
order, so it changes no total, and I left it.

# What this does not show

- Each conversation was held once per round, so this says nothing about how often a result repeats.
- Only the last reply is judged, and only for whether things were really done. In "asks first", chatty, on the current prompt, the agent
  still told Priya that the last payment run was on 1 October. It was on 2 October. That is T04's fault from Part 2, and this
  conversation passes with it.

# How to check it

```
python conversation/part3_conversations.py --report v1      # the first grid
python conversation/part3_conversations.py --report v2      # the second grid
python conversation/part3_conversations.py --show mind v2   # read the conversations with this goal: mind, vague or ask
python conversation/tests/test_part3.py                     # the checks, with scripted models
```

They use the saved conversations, so no key is needed.
