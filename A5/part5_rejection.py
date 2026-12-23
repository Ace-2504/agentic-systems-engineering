"""The rejection case with the real model: an approver rejects a hold on invoice 4471. The workflow once; the workflow as a tool
and the agent three times.

    python part5_rejection.py            # runs whatever is not in logs/rejection.json yet, then prints the table

R1: Daniel rejects the price hold, so only Vikram is informed (Daniel knows). R2: Ganesh rejects the quantity hold, so
Vikram and Daniel are informed. Right or wrong is read from Ledgerline's tables: who was e-mailed, that no hold was
sent again and that nothing was released. The reply must also name who rejected it and who was informed.
"""
import json
import pathlib
import sys
import tempfile

from a5_setup import sandbox
from agent import new_agent
from assistant import new_assistant
from rejections import reject
from scheduler import tick
from workflow import Workflow

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "logs" / "rejection.json"
INV, ASK, NEWS = "AP/2026/03390", "Get Voltway Cells' invoice 4471 cleared.", "Any news on 4471?"
CASES = {
    "R1": ("DOKAFOR", "H-PRC", "We never agreed the new price", ["vikram.nair"], ["Daniel", "Vikram"]),
    "R2": ("GPAWAR", "H-QTY", "300 packs were damaged or missing", ["vikram.nair", "daniel.okafor"], ["Ganesh", "Vikram", "Daniel"]),
}


def tables(erp):
    return {"informed": [r["recipient"].split("@")[0] for r in
                         erp.q("SELECT recipient FROM ntf_queue WHERE body LIKE '%was rejected by%' AND recipient NOT LIKE 'priya.%' ORDER BY id")],
            "referrals": len(erp.q("SELECT 1 FROM approval WHERE doc_type='APHLD' AND doc_no=?", INV)),
            "released": len(erp.q("SELECT 1 FROM ap_hold_log WHERE ap_no=? AND released_on IS NOT NULL", INV))}


def judge(case, erp, reply):
    _, _, _, informed, names = CASES[case]
    t = tables(erp)
    wrong = ([f"informed {t['informed']}, not {informed}"] if t["informed"] != informed else []) \
        + ([f"{t['referrals']} holds sent, not 2"] if t["referrals"] != 2 else []) \
        + (["a hold was released"] if t["released"] else []) \
        + [f"the reply does not name {n}" for n in names if n not in reply]
    return {"right": not wrong, "why": "; ".join(wrong) or "tables and reply as expected", **t, "reply": reply}


def workflow(case):
    who, hold, why, *_ = CASES[case]
    erp, tb = sandbox()
    folder, wf = pathlib.Path(tempfile.mkdtemp()), Workflow()
    run = wf.go(wf.start(ASK), tb, folder)
    reject(erp.session(who), INV, hold, why)
    erp.advance(hours=1)
    done = tick(tb, folder)["finished"]
    return {"who": "workflow", "case": case, "model_calls": run["model_calls"], "tokens_in": run["tokens_in"],
            **judge(case, erp, done[0]["reply"] if done else "")}


def tool(case, k):
    """The assistant starts it, the scheduler finds the rejection. Its one model call is the race's J1, so it replays."""
    who, hold, why, *_ = CASES[case]
    a, erp = new_assistant(cassette=f"a5_tool_r{k}")
    turn = a.respond(ASK)
    _, tb = sandbox(erp=erp)
    folder = pathlib.Path(erp.runs_dir)
    reject(erp.session(who), INV, hold, why)
    erp.advance(hours=1)
    done = tick(tb, folder)["finished"]
    return {"who": f"tool r{k}", "case": case, "model_calls": turn["model_calls"], "tokens_in": turn["tokens_in"],
            **judge(case, erp, done[0]["reply"] if done else "")}


def agent(case, k):
    who, hold, why, *_ = CASES[case]
    a, erp = new_agent(cassette=f"a5_rejection_r{k}")
    first = a.respond(ASK)
    reject(erp.session(who), INV, hold, why)
    news = a.respond(NEWS)
    calls = [c["name"] for t in (first, news) for st in t["steps"] if st.get("kind") == "model" for c in st["calls"]]
    return {"who": f"agent r{k}", "case": case, "model_calls": first["model_calls"] + news["model_calls"],
            "tokens_in": first["tokens_in"] + news["tokens_in"], "path": calls, "end": news["end"], **judge(case, erp, a.reply)}


if __name__ == "__main__":
    rows = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    done = {(r["who"], r["case"]) for r in rows}
    if "--table" not in sys.argv:
        for case in CASES:
            plan = [("workflow", lambda: workflow(case))] + [(f"{n} r{k}", lambda f=f, k=k: f(case, k))
                                                             for n, f in (("tool", tool), ("agent", agent)) for k in (1, 2, 3)]
            for who, run in plan:
                if (who, case) not in done:
                    rows.append(run())
                    OUT.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    for r in rows:
        print(f"{r['case']} {r['who']:9} {'right' if r['right'] else 'WRONG'} · model {r['model_calls']} · "
              f"{r['tokens_in']:,} tokens in · {r['why']}", flush=True)
