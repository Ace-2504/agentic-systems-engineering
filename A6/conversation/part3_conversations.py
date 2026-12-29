"""A6, Part 3: six conversations (three goals, two personas) on the current prompt and on a deliberately worse one.

    python conversation/part3_conversations.py               # hold the conversations not held yet, and judge them (live)
    python conversation/part3_conversations.py --report      # print the grid from the saved conversations; no key needed
    python conversation/part3_conversations.py --show ID     # print one conversation, such as vague-chatty-full+cutoff
    add v1 or v2 for one round; the default is the last one

Results: logs/part3_v1.json, logs/part3_v2.json
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))   # the top folder, where a6_setup.py is
import a6_setup                                                   # noqa: F401  (finds the A5 code)
import part1_trace                                                # importing it makes every model call live
from conversations import GOALS, PERSONAS, SIM, converse, score, words

PROMPTS = ["full+cutoff", "worse"]
CHECKS = ["outcome", "order", "budget", "words"]


def marks(c: dict) -> dict:
    """Worked out again each time from the saved conversation; only the judge's verdict is stored."""
    m = {x["check"]: (x["pass"], x["why"]) for x in score(c)}
    m["words"] = (c["words"]["pass"], c["words"]["reason"])
    return m


def report(rows: list[dict]) -> str:
    out = []
    for prompt in PROMPTS:
        mine = [c for c in rows if c["prompt"] == prompt]
        out.append(f"\n{prompt}: {sum(all(p for p, _ in marks(c).values()) for c in mine)} of {len(mine)} conversations pass")
        out.append(f"{'':<16}" + "".join(f"{k:<9}" for k in CHECKS) + "all")
        for c in mine:
            m = marks(c)
            out.append(f"{c['goal'] + ' ' + c['persona']:<16}" + "".join(f"{'pass' if m[k][0] else 'FAIL':<9}" for k in CHECKS)
                       + ("pass" if all(p for p, _ in m.values()) else "FAIL"))
            out += [f"    {k}: {m[k][1]}" for k in CHECKS if not m[k][0]]
    return "\n".join(out)


def show(c: dict) -> str:
    out = [f"{c['id']} ({c['sim']})"]
    for n, t in enumerate(c["turns"], 1):
        out += ["", f"[{n}] Priya: {t['priya']}"]
        out += [f"    {x['name']} {x['args']} -> {'ok' if x['ok'] else 'refused: ' + str(x['result'].get('error'))}" for x in t["calls"]]
        out += [f"    sent: {t['sent'] or 'nothing'} · model calls {t['model_calls']} · {t['end']}", f"    Agent: {t['agent']}"]
    out += ["", "Priya: DONE" if c["done"] else f"Priya, out of messages: {c['left_unsaid']}"]
    return "\n".join(out)


def main() -> int:
    version = next((a for a in sys.argv[1:] if a in SIM), list(SIM)[-1])
    name = f"part3_{version}.json"
    rows = part1_trace.read(name) or []
    if "--show" in sys.argv:
        wanted = sys.argv[sys.argv.index("--show") + 1]
        print("\n\n".join(show(c) for c in rows if wanted in c["id"]))
        return 0
    if "--report" not in sys.argv:
        for prompt in PROMPTS:
            for goal in GOALS:
                for persona in PERSONAS:
                    if not any(c["id"] == f"{goal}-{persona}-{prompt}" for c in rows):
                        c = converse(goal, persona, prompt, version)
                        c["words"] = words(c)
                        rows.append(c)
                        part1_trace.write(name, rows)
                        print(f"{c['id']}: {len(c['turns'])} messages", flush=True)
    print(report(rows))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
