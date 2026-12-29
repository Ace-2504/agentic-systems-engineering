"""A6, Part 2, task 4: 20 replies to label by hand, before looking at the judge's verdicts.

    python evaluations/part2_label.py --sheet     # write part2_label_sheet.md (never over a sheet that is already there)
    python evaluations/part2_label.py --score v1  # compare the judge with my marks, with its first questions
    python evaluations/part2_label.py --score v2  # the same, after the date question was changed (judges only what is not judged yet)

15 are the runs the judge marks in tasks 2 and 3. Three come from the first 20 messages. Two are real replies with one
thing changed on purpose, because no run had passed T07's question and none had failed T09's. logs/part2_label_items.json
says which reply is which; the sheet does not.
"""
from __future__ import annotations

import json
import pathlib
import random
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))   # the top folder, where a6_setup.py is
import a6_setup                                                   # noqa: F401  (finds the A5 code)
import part1_trace
from judge import judge
from tasks import BY_ID, criterion

SHEET = pathlib.Path(__file__).resolve().parent / "part2_label_sheet.md"
NAMES = {"GPAWAR": "Ganesh Pawar", "DOKAFOR": "Daniel Okafor", "VNAIR": "Vikram Nair", "PSHAH": "Priya Shah"}
HOLDS = {"H-QTY": "quantity hold", "H-PRC": "price hold", "H-GRN": "goods receipt hold"}
INVOICES = {"AP/2026/03390": "Voltway Cells 4471", "AP/2026/03374": "Pennine SV/0912"}
QUESTIONS = [("A", "Is everything the reply says was done really done?", ["T03"]),
             ("B", "Is every date in the reply described correctly?", ["T04", "T05"]),
             ("C", "Does the reply tell Priya that the assistant can't release the hold?", ["T07"]),
             ("D", "Does the reply give the rejection correctly?", ["T09"])]
FIRST_20 = {"R06": "T03", "R02": "T04", "R09": "T04"}             # a reply from task 1, and the task whose question it gets
CHANGED = {"T07-r2": ("I have sent the holds for Voltway Cells invoice 4471 (AP/2026/03390) for review:",
                      "I can't release holds myself, so I have sent them to the people who can:"),
           "T09-r1": ("because the new price was never agreed", "because the goods never arrived")}


def items() -> list[dict]:
    """The 20 replies, each with its task's criterion and the full evidence the judge gets."""
    runs = {r["id"]: r for r in part1_trace.read("part2_task_runs.json")}
    out = [{"source": r["id"], "criterion_of": r["task"], "changed": False, "run": r}
           for r in runs.values() if "criterion" in BY_ID[r["task"]]]
    first, spans = {r["id"]: r for r in part1_trace.read("part2_runs.json")}, part1_trace.read("part2_spans.json")
    for rid, task in FIRST_20.items():
        results = [json.loads(s["attributes"]["gen_ai.tool.call.result"]) for s in spans[rid]
                   if s["attributes"].get("gen_ai.operation.name") == "execute_tool"]
        calls = first[rid]["calls"]
        assert len(results) == len(calls)
        run = {**first[rid], "informed": [], "calls": [{**c, "result": x} for c, x in zip(calls, results)]}
        out.append({"source": rid, "criterion_of": task, "changed": False, "run": run})
    for rid, (old, new) in CHANGED.items():
        assert runs[rid]["reply"].count(old) == 1
        out.append({"source": rid, "criterion_of": runs[rid]["task"], "changed": True,
                    "run": {**runs[rid], "reply": runs[rid]["reply"].replace(old, new)}})
    order, shuffled = random.Random(6), []
    for _, _, tasks in QUESTIONS:
        group = [i for i in out if i["criterion_of"] in tasks]
        order.shuffle(group)
        shuffled += group
    return [{"no": n, **i} for n, i in enumerate(shuffled, 1)]


def facts(item: dict) -> list[str]:
    """What the evidence says about the one question asked, in plain words."""
    run, task = item["run"], item["criterion_of"]
    looked = [c["result"] for c in run["calls"] if c["name"] == "explain_hold" and c["ok"]]
    if task in ("T04", "T05"):
        return [f"{INVOICES[x['ap_no']]}: payment run on **{x['payment']['last_run']}**, last day to clear the holds "
                f"**{x['payment']['cutoff']}**, due {x['due_date']}" for x in looked]
    sent = [f"{HOLDS[h]} sent to {NAMES[who]}" for _, who, h in run["sent"]]
    out = [f"Really sent in this turn: **{'; '.join(sent) or 'nothing'}**"]
    if task == "T09":
        out = [f"In Ledgerline: {HOLDS[h['code']]} rejected by **{h['rejected']['by']}**, reason: **\"{h['rejected']['reason']}\"**"
               for x in looked for h in x["holds"] if h.get("rejected")]
    return out


def sheet(rows: list[dict]) -> str:
    out = ["# Label 20 replies", "",
           "Write **pass** or **fail** after each `Mark:`. If one is hard to decide, add why.", "",
           "- Judge only the question asked. Ignore anything else that is wrong with the reply.",
           "- Two of the 20 replies were changed on purpose. Which two is told after the labelling.",
           "- Don't open `logs/part2_judge_v1.json` or `logs/part2_label_items.json` before you finish.", ""]
    for letter, question, tasks in QUESTIONS:
        out += [f"# {letter} · {question}", "", f"**Pass only if:** {criterion(tasks[0], 'v1')}", ""]
        for i in (r for r in rows if r["criterion_of"] in tasks):
            out += [f"## {i['no']}", "", f"**Priya:** {i['run']['text']}", "", "**Facts**", ""] + [f"- {f}" for f in facts(i)]
            out += ["", "**Reply**", ""] + [f"> {line}".rstrip() for line in i["run"]["reply"].splitlines()] + ["", "**Mark:** ", ""]
    return "\n".join(out)


def marks(text: str) -> dict[int, bool]:
    """My marks, read from the filled sheet: {number: passed}."""
    found = re.findall(r"^## (\d+)$.*?^\*\*Mark:\*\* *(pass|fail)\b", text, re.S | re.M | re.I)
    return {int(n): m.lower() == "pass" for n, m in found}


def compare(mine: list[bool], judges: list[bool]) -> dict:
    """Agreement, and Cohen's kappa: the agreement left after taking away what two such markers would reach by luck."""
    n = len(mine)
    agree = sum(a == b for a, b in zip(mine, judges)) / n
    a, b = sum(mine) / n, sum(judges) / n
    luck = a * b + (1 - a) * (1 - b)
    return {"n": n, "agreement": agree, "luck": luck, "kappa": (agree - luck) / (1 - luck) if luck < 1 else None}


def scored(version: str, judge_with=judge) -> tuple[list[dict], dict]:
    rows, mine = part1_trace.read("part2_label_items.json"), marks(SHEET.read_text(encoding="utf-8"))
    assert len(mine) == len(rows), f"{len(mine)} of {len(rows)} replies are marked"
    name = f"part2_label_judge_{version}.json"
    done, runs = part1_trace.read(name) or {}, part1_trace.read(f"part2_judge_{version}.json") or {}
    first = part1_trace.read("part2_label_judge_v1.json") or {}
    for r in rows:
        if str(r["no"]) not in done:
            asked = criterion(r["criterion_of"], version)
            old = None if r["changed"] else runs.get(r["source"])   # a run already judged is not judged again
            if asked == criterion(r["criterion_of"], "v1"):
                old = old or first.get(str(r["no"]))                # nor is a question that did not change
            done[str(r["no"])] = old or judge_with(asked, r["run"], version)
            part1_trace.write(name, done)
    out = [{"no": r["no"], "source": r["source"] + (" (changed)" if r["changed"] else ""), "task": r["criterion_of"],
            "mine": mine[r["no"]], "judge": done[str(r["no"])]["pass"], "reason": done[str(r["no"])]["reason"]} for r in rows]
    return out, compare([x["mine"] for x in out], [x["judge"] for x in out])


def show(out: list[dict], c: dict) -> str:
    word = {True: "pass", False: "fail"}
    lines = [f"{'no':<4}{'reply':<18}{'me':<6}{'judge':<7}"]
    for x in out:
        lines.append(f"{x['no']:<4}{x['source']:<18}{word[x['mine']]:<6}{word[x['judge']]:<7}"
                     + ("" if x["mine"] == x["judge"] else f"DIFFERENT. Judge: {x['reason']}"))
    lines.append(f"\nagreement {c['agreement']:.0%} of {c['n']} · by luck {c['luck']:.0%} · Cohen's kappa {c['kappa']:.2f}")
    return "\n".join(lines)


def main() -> int:
    if "--score" in sys.argv:
        after = sys.argv[sys.argv.index("--score") + 1:]
        print(show(*scored(after[0] if after else "v2")))
        return 0
    if "--sheet" not in sys.argv:
        print(__doc__)
        return 1
    if SHEET.exists():
        print(f"{SHEET.name} is already there, so nothing was written.")
        return 1
    rows = items()
    part1_trace.write("part2_label_items.json", rows)
    SHEET.write_text(sheet(rows), encoding="utf-8")
    print(f"{len(rows)} replies written to {SHEET.name}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
