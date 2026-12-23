"""What each design does when Priya asks "Any news on 4471?" after her request, with the real model.

    python part7_news.py            # runs whatever is not in logs/news.json yet, then prints the table

Three moments: the holds are still open, both were released, or Daniel rejected the price hold. No scheduler tick has
run in between, so this is only what her question gets. The workflow alone is run once, the other two three times.
"""
import json
import pathlib
import sys
import tempfile

from a5_setup import sandbox
from agent import new_agent
from assistant import new_assistant
from rejections import reject
from workflow import Workflow

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "logs" / "news.json"
INV, ASK, NEWS = "AP/2026/03390", "Get Voltway Cells' invoice 4471 cleared.", "Any news on 4471?"


def then(erp, moment):
    if moment == "released":
        for user, hold in (("GPAWAR", "H-QTY"), ("DOKAFOR", "H-PRC")):
            assert erp.session(user).call("ap_hold_release", ap_no=INV, hold_cd=hold, reason="checked")["rc"] == "S"
    elif moment == "rejected":
        reject(erp.session("DOKAFOR"), INV, "H-PRC", "We never agreed the new price")


def one(who, moment, k):
    if who == "workflow":
        erp, tb = sandbox()
        wf, folder = Workflow(), pathlib.Path(tempfile.mkdtemp())
        wf.go(wf.start(ASK), tb, folder)
        then(erp, moment)
        r = wf.go(wf.start(NEWS), tb, folder)
        return {"model_calls": r["model_calls"], "tokens_in": r["tokens_in"], "path": [c["name"] for s in r["steps"] for c in s["calls"]],
                "reply": r["reply"]}
    a, erp = (new_assistant if who == "tool" else new_agent)(cassette=f"a5_news_{who}_r{k}")
    a.respond(ASK)
    then(erp, moment)
    t = a.respond(NEWS)
    return {"model_calls": t["model_calls"], "tokens_in": t["tokens_in"],
            "path": [c["name"] for s in t["steps"] if s.get("kind") == "model" for c in s["calls"]], "reply": a.reply}


if __name__ == "__main__":
    rows = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    done = {(r["who"], r["moment"]) for r in rows}
    if "--table" not in sys.argv:
        for moment in ("open", "released", "rejected"):
            for who, k in [("workflow", 0)] + [(w, k) for w in ("tool", "agent") for k in (1, 2, 3)]:
                name = who if who == "workflow" else f"{who} r{k}"
                if (name, moment) not in done:
                    rows.append({"who": name, "moment": moment, **one(who, moment, k)})
                    OUT.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    for r in rows:
        print(f"{r['moment']:9} {r['who']:9} model {r['model_calls']} · {r['tokens_in']:,} tokens in · {' > '.join(r['path'])} · {r['reply'][:300]!r}")
