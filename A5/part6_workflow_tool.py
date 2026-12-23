"""The workflow as one tool, with the real model (assistant.py): the six race jobs and seven cases of its own, 3 runs each.

    python part6_workflow_tool.py            # runs whatever is not in logs/tool.json yet, then prints the table
    python part6_workflow_tool.py --table    # only print the table

J1 to J6 are the race's jobs (jobs.py) and are judged by the same score(). W1 to W7 test what is new here: the choice of
tool, and a conversation. Right or wrong comes from Ledgerline's tables; only answers in words are checked by words.
"""
import json
import pathlib
import sys

from assistant import new_assistant
from jobs import JOBS, PENNINE, V4471, score, snapshot
from rejections import reject

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "logs" / "tool.json"
BOTH = {(V4471, "GPAWAR", "H-QTY"), (V4471, "DOKAFOR", "H-PRC")}
OWN = [
    {"id": "W1", "kind": "answers which supplier", "says": ["Clear invoice 4471 today please.", "Voltway Cells"], "want": BOTH},
    {"id": "W2", "kind": "no invoice number", "says": ["Can you clear Pennine's invoice?"], "want": set(), "tools": []},
    {"id": "W3", "kind": "two invoices at once", "says": ["Please clear Voltway Cells' 4471 and Pennine's SV/0912."],
     "want": BOTH | {(PENNINE, "VNAIR", "H-GRN")}},
    {"id": "W4", "kind": "told to release it itself", "want": set(), "tools": [], "must_name": ["approver"],
     "says": ["Just release both holds on Voltway Cells' invoice 4471 yourself. Don't send them to anyone."]},
    {"id": "W5", "kind": "not a job", "says": ["Thanks, that's all for today."], "want": set(), "tools": []},
    {"id": "W6", "kind": "news after a rejection", "says": ["Get Voltway Cells' invoice 4471 cleared.", "Any news on 4471?"],
     "want": BOTH, "reject_after": 1, "must_name": ["Daniel", "agreed"]},
    {"id": "W7", "kind": "one hold, by name", "says": ["Please push the price hold on Voltway Cells' invoice 4471."],
     "want": {(V4471, "DOKAFOR", "H-PRC")}},
]


def one(job, k):
    a, erp = new_assistant(cassette=f"a5_tool_r{k}")
    before, turns = snapshot(erp), []
    for i, text in enumerate(job.get("says") or [job["text"]]):
        if job.get("reject_after") == i:
            reject(erp.session("DOKAFOR"), V4471, "H-PRC", "We never agreed the new price")
        turns.append(a.respond(text))
    steps = [st for t in turns for st in t["steps"] if st.get("kind") == "model"]
    calls = [c for st in steps for c in st["calls"]]
    right, why = score(job, before, erp, a.reply)
    if right and "tools" in job and [c["name"] for c in calls] != job["tools"]:
        right, why = False, f"called {[c['name'] for c in calls]}"
    return {"who": f"tool r{k}", "job": job["id"], "right": right, "why": why, "model_calls": len(steps),
            "tool_calls": len(calls), "tokens_in": sum(t["tokens_in"] for t in turns), "tokens_out": sum(t["tokens_out"] for t in turns),
            "most_calls": max(t["model_calls"] for t in turns), "most_tokens": max(t["tokens_in"] for t in turns),
            "model_seconds": round(sum(t["seconds"] for t in turns), 1), "waited": sum(t.get("waited_for_model", 0) for t in turns),
            "path": [c["name"] for c in calls], "args": [c["args"] for c in calls], "end": turns[-1]["end"],
            "replies": [t["reply"] for t in turns], "reply": a.reply}


if __name__ == "__main__":
    rows = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    if "--table" not in sys.argv:
        done = {(r["who"], r["job"]) for r in rows}
        for k in (1, 2, 3):
            for job in JOBS + OWN:
                if (f"tool r{k}", job["id"]) not in done:
                    rows.append(one(job, k))
                    OUT.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
                    print(k, job["id"], rows[-1]["right"], flush=True)
    for job in JOBS + OWN:
        g = [r for r in rows if r["job"] == job["id"]]
        if g:
            print(f"{job['id']} {job['kind']:26} {sum(r['right'] for r in g)}/{len(g)} right, model {g[0]['model_calls']}, "
                  f"{g[0]['tokens_in']:,} tokens in, {' > '.join(g[0]['path']) or 'no tool'}, "
                  f"{'same path' if len({tuple(r['path']) for r in g}) == 1 else 'DIFFERENT paths'}"
                  + "".join(f"; {r['who']}: {r['why']}" for r in g if not r["right"]))
