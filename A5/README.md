# A5: getting a held invoice cleared

Assignment A5, The Loop. Start with **REPORT.md** (one page). The designs: WORKFLOW.md, AGENT.md, WORKFLOW_TOOL.md.

## Where each part is

| A5 asks for | File |
|---|---|
| Part 1 · the workflow, waiting, saved, resumed, run twice | `workflow.py`, `scheduler.py`, `part1_demo.py` → `logs/part1_demo.txt` |
| Part 2 · the agent and its knobs | `agent.py`, `part2_knobs.py` → `logs/knobs.json` |
| Part 3 · six jobs, `score()`, the race | `jobs.py`, `race.py` → `logs/race.json` |
| Part 4 · one honest failure | `part4_failure.py` → `logs/part4.json` |
| When an approver rejects a hold | `rejections.py`, `part5_rejection.py` → `logs/rejection.json` |
| The workflow as one tool | `assistant.py`, `tools/clear_hold/`, `part6_workflow_tool.py` → `logs/tool.json` |
| "Any news?": which design follows a conversation | `part7_news.py` → `logs/news.json` |

Also: `policy.py` (who may release, who is informed), `tools/` (the four tools), `a5_setup.py` and `capstone_seed.py` (the
sandbox and my data), `cassettes/` (every recorded model reply), `tests/`.

## Try it

[invoice-router.vercel.app](https://invoice-router.vercel.app), an interactive comparison of the three designs, built from the recorded runs in logs/

## Run it

It needs the course's `ledgerline` package.

```
python race.py --table                    # the recorded race
python part6_workflow_tool.py --table     # the workflow as a tool
python part5_rejection.py --table         # when an approver rejects a hold
python part7_news.py --table              # "Any news on 4471?"
python part1_demo.py                      # a run that waits, resumes and finishes
python tests/test_workflow.py             # and the other files in tests/ (61 tests)
```

The recorded runs replay from `cassettes/` without a key. For new runs, put your own `GEMINI_API_KEY` in a file named
`.env` here. All data is made up.
