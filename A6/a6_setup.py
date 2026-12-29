"""Lets every script here find the other folders and the A5 agent, without copying or changing anything in A5.

    import a6_setup            # first, before anything from A5 or ledgerline

- The code, the tools and the .env with the Gemini keys stay in the A5 folder next to this one, named A5 or Assignment_A5.
- Model replies are recorded in this folder's cassettes/, unless LEDGER_CASSETTES says otherwise.
- The course's model client can move to OpenRouter when a Gemini key runs out of credit. That could cost money, so the
  OpenRouter key is never loaded: only the free Gemini keys are used.
"""
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
A5 = next((p for p in (HERE.parent / "Assignment_A5", HERE.parent / "A5") if p.exists()), HERE.parent / "A5")
COURSE = HERE.parent / "agents-for-enterprises" / "ledgerline"

sys.dont_write_bytecode = True                                    # no __pycache__ in A5
os.environ.setdefault("LEDGER_CASSETTES", str(HERE / "cassettes"))
os.environ["LEDGER_ENV_FILE"] = str(HERE / "no-env-file")         # a5_setup reads the Gemini keys itself
os.environ.pop("OPENROUTER_API_KEY", None)

sys.path.insert(0, str(A5))
sys.path.insert(0, str(HERE))
for _part in ("observability", "evaluations", "conversation", "gate"):
    sys.path[:0] = [str(HERE / _part), str(HERE / _part / "tests")]
try:
    import ledgerline                                             # noqa: F401
except ImportError:
    sys.path.append(str(COURSE))
