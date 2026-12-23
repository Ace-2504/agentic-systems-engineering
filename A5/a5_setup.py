"""One place that builds the A5 sandbox: the course kit's fin_payables Ledgerline, my capstone's records, my tools.

    from a5_setup import sandbox
    erp, tb = sandbox()            # Ledgerline as Priya Shah (PSHAH, accounts payable), my three tools loaded

Used by the tests, the workflow, the scheduler and the agent.
"""
import os
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# Before any ledgerline import: the model client reads these when it loads.
os.environ.setdefault("LEDGER_ENV_FILE", str(HERE / ".env"))
os.environ.setdefault("LEDGER_CASSETTES", str(HERE / "cassettes"))   # recorded model replies live with the code

from ledgerline.erp.engine import ERP                     # noqa: E402
from ledgerline.toolbox import Toolbox                    # noqa: E402
from ledgerline.course.l4 import add_tool_folder          # noqa: E402
from capstone_seed import apply_capstone                  # noqa: E402


USER = "PSHAH"
MODEL = "gemini:gemma-4-31b-it"      # one fixed model: Gemma 4 31B on Google's Gemini API free tier (WORKFLOW.md, section 2)
ENV_FILE = HERE / ".env"              # GEMINI_API_KEY=... and GEMINI_API_KEY_2=... (never committed)
TOOLS = ["explain_hold", "refer_hold", "inform_rejection"]
TOOL_DIR = HERE / "tools"


def _keys() -> list[str]:
    """The Gemini keys in .env, the second one first (it answered when the first was refused as busy)."""
    vals = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    return [vals[k] for k in ("GEMINI_API_KEY_2", "GEMINI_API_KEY") if vals.get(k)]


KEYS = _keys()
if KEYS:
    os.environ["GEMINI_API_KEY"] = KEYS[0]


def _use_key(llm, i):
    os.environ["GEMINI_API_KEY"] = KEYS[i % len(KEYS)]
    llm._client = None                              # the model client reads the key when it is (re)built


def chat(llm, messages, waits=(5, 10, 20, 40, 60, 120, 180, 300), **kw):
    """One model call that waits and retries when the free model is busy (HTTP 429 or 503). A refusal costs nothing.
    Two keys (two Google projects, both free, same model): the second key is used first. If it is busy, the call
    waits a little and tries it again; every other try goes to the first key. It waits longer each time.
    Thinking is switched off: on Google's service, Gemma's thinking text would land inside the reply.
    Returns (reply, seconds spent waiting)."""
    kw.setdefault("reasoning_effort", "none")
    import time
    waited = 0
    for n, w in enumerate(list(waits) + [None]):
        if len(KEYS) > 1:
            _use_key(llm, 1 if n % 3 == 2 else 0)        # mostly the second key; the first key every third try
        try:
            return llm.chat(messages, **kw), waited
        except Exception as e:                          # the client raises RuntimeError or openai.RateLimitError
            if not any(c in str(e) for c in ("429", "503", "UNAVAILABLE")):   # broken, not busy
                raise
        if w is None:
            raise RuntimeError(f"{getattr(llm, 'model', 'model')}: still busy after {waited} s of waiting")
        time.sleep(w)
        waited += w


def load_tools() -> list[str]:
    return [add_tool_folder(TOOL_DIR / t) for t in TOOLS]


def new_erp(faults=None) -> ERP:
    erp = ERP(modules=["fin_payables"], faults=faults)
    apply_capstone(erp)
    erp.rejections_dir = tempfile.mkdtemp(prefix="rejections_")   # the sandbox lives in memory, so its rejections do not outlive it
    erp.runs_dir = tempfile.mkdtemp(prefix="runs_")               # and neither do the runs clear_hold saves
    return erp


def sandbox(user: str = USER, faults=None, erp=None):
    names = load_tools()
    erp = erp or new_erp(faults)
    return erp, Toolbox(erp, user, names=names)
