"""A5 Part 2: the measurements behind each harness knob, and one knob turned too tight on purpose.

    python part2_knobs.py            # runs what is not in logs/knobs.json yet, then prints the results

Every experiment runs the agent (agent.py) on a fresh sandbox with the real model. Replies are recorded in
cassettes/a5_knob_<name>.jsonl, so the results replay without a key. The shipped settings are agent.SETTINGS.
"""
from __future__ import annotations

import json
import pathlib
import sys

from a5_setup import sandbox                 # noqa: F401  (sets the .env and cassettes paths)
from agent import SETTINGS, new_agent
from jobs import JOBS, score, snapshot

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "logs" / "knobs.json"
JOB = {j["id"]: j for j in JOBS}
INV = "AP/2026/03390"


def pending(erp):
    return [tuple(r.values()) for r in erp.q("SELECT doc_no, approver, comment FROM approval WHERE doc_type='APHLD' "
                                             "AND status='PENDING' ORDER BY appr_id")]


def one(name, job_id, settings=None, before_run=None):
    """One agent run of one job with these settings. Returns its numbers."""
    agent, erp = new_agent(settings, cassette=f"a5_knob_{name}")
    if before_run:
        before_run(erp)
    before = snapshot(erp)
    turn = agent.respond(JOB[job_id]["text"])
    right, why = score(JOB[job_id], before, erp, agent.reply)
    calls = [c for st in turn["steps"] if st.get("kind") == "model" for c in st["calls"]]
    return {"experiment": name, "job": job_id, "settings": {k: v for k, v in agent.cfg.items() if k != "custom_prompt"},
            "right": right, "why": why, "end": turn["end"], "model_calls": turn["model_calls"],
            "tool_calls": turn["tool_calls"], "tokens_in": turn["tokens_in"],
            "max_input": max([st["tokens_in"] for st in turn["steps"] if st.get("kind") == "model"] or [0]),
            "path": [c["name"] + (f"({c['blocked']})" if c.get("blocked") else "") +
                     ("" if c["ok"] else " refused") for c in calls],
            "referrals": pending(erp), "reply": agent.reply}


def pause_story():
    """The approval pause: the job waits, a follow-up needs no model call, and it resumes after both releases."""
    agent, erp = new_agent(cassette="a5_knob_pause")
    t1 = agent.respond(JOB["J1"]["text"])
    size = agent.save()
    t2 = agent.respond("Any news on 4471?")
    for user, hold in (("GPAWAR", "H-QTY"), ("DOKAFOR", "H-PRC")):
        erp.session(user).call("ap_hold_release", ap_no=INV, hold_cd=hold, reason="checked")
    t3 = agent.respond("Any news on 4471 now?")
    return {"experiment": "pause", "job": "J1",
            "turns": [{"said": t["text"], "end": t["end"], "model_calls": t["model_calls"], "tool_calls": t["tool_calls"],
                       "tokens_in": t["tokens_in"], "reply": t["reply"]} for t in (t1, t2, t3)],
            "saved_bytes": size, "referrals_after": pending(erp)}


def lost_reply(erp):
    erp.inject("ap_hold_refer", "timeout_after_commit", 1)     # Ledgerline saves the first referral, the reply is lost


EXPERIMENTS = [
    # name, job, settings, before_run                                     what it measures
    ("shipped_J1", "J1", None, None),                                     # the shipped settings, for reference
    ("shipped_J2", "J2", None, None),
    ("bare_prompt_J1", "J1", {"prompt": "bare"}, None),                   # system prompt: one line instead of the rules
    ("bare_prompt_J2", "J2", {"prompt": "bare"}, None),
    ("bare_prompt_J4", "J4", {"prompt": "bare"}, None),
    ("too_tight_steps_J1", "J1", {"max_steps": 2}, None),                 # Part 2.3: max steps 2
    ("tight_budget_J1", "J1", {"budget": 2000}, None),                    # token budget below one step's input
    ("read_only_tools_J1", "J1", {"tools": ["explain_hold"]}, None),      # which tools: without refer_hold
    ("lost_reply_J1", "J1", None, lost_reply),                            # error recovery: a lost write reply
    ("recovery_off_J2", "J2", {"recovery": False}, None),                 # error recovery off, on the job with a refusal
]


def load():
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []


def save(rows):
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    rows = load()
    done = {r["experiment"] for r in rows}
    if "--print" not in sys.argv:
        for name, job, settings, before_run in EXPERIMENTS:
            if name not in done:
                rows.append(one(name, job, settings, before_run))
                save(rows)
                print("done", name, flush=True)
        if "pause" not in done:
            rows.append(pause_story())
            save(rows)
    for r in rows:
        if r["experiment"] == "pause":
            for t in r["turns"]:
                print(f"pause    | {t['said'][:40]:40} | {t['end']:13} | model {t['model_calls']} · tools {t['tool_calls']} · "
                      f"tokens in {t['tokens_in']:,}")
            print(f"pause    | saved {r['saved_bytes']} bytes; referrals after: {r['referrals_after']}")
            continue
        print(f"{r['experiment']:20} | {'right' if r['right'] else 'WRONG: ' + r['why'][:60]} | end {r['end']} | "
              f"model {r['model_calls']} · tools {r['tool_calls']} · tokens in {r['tokens_in']:,} "
              f"(largest step {r['max_input']:,}) | {' > '.join(r['path'])}")
