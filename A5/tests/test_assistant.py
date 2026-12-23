"""Tests for the workflow as a tool (tools/clear_hold, assistant.py) and for what the scheduler tells Priya. The model
is replaced by a script, so these check the code. Run with `python tests/test_assistant.py` or pytest."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from a5_setup import sandbox                                 # noqa: E402
from assistant import new_assistant                          # noqa: E402
from ledgerline.llm import Reply, ToolCall                   # noqa: E402
from rejections import reject                                # noqa: E402
from scheduler import tick                                   # noqa: E402

INV, PENNINE = "AP/2026/03390", "AP/2026/03374"
V4471 = {"invoice_no": "4471", "supplier": "Voltway Cells", "confirm": True}


class Script:
    """Plays a fixed list of model turns: a list of tool calls (name, args), or a string reply."""
    def __init__(self, turns):
        self.turns, self.calls = list(turns), 0

    def chat(self, messages, tools=None, **kw):
        self.calls += 1
        t = self.turns.pop(0)
        if isinstance(t, str):
            return Reply(t, [], 100, 10, 0.0, "script")
        return Reply("", [ToolCall(f"c{self.calls}{i}", n, a) for i, (n, a) in enumerate(t)], 100, 10, 0.0, "script")


def start(turns):
    """The assistant with a scripted model, and the scheduler's own toolbox and folder on the same sandbox."""
    a, erp = new_assistant()
    s = Script(turns)
    a._llm = lambda m: s
    _, tb = sandbox(erp=erp)
    return a, erp, s, tb, pathlib.Path(erp.runs_dir)


def pending(erp, ap_no=INV):
    return [(r["approver"], r["comment"]) for r in erp.q("SELECT approver, comment FROM approval WHERE doc_type='APHLD' "
                                                       "AND doc_no=? AND status='PENDING' ORDER BY appr_id", ap_no)]


def to_priya(erp):
    return [r["body"] for r in erp.q("SELECT body FROM ntf_queue WHERE recipient LIKE 'priya.%' ORDER BY id")]


def release(erp, user, hold, ap_no=INV):
    assert erp.session(user).call("ap_hold_release", ap_no=ap_no, hold_cd=hold, reason="checked")["rc"] == "S"


def test_one_model_call_runs_the_whole_workflow():
    a, erp, s, _, folder = start([[("clear_hold", V4471)]])
    turn = a.respond("Get Voltway Cells' invoice 4471 cleared")
    assert s.calls == 1 and turn["end"] == "workflow"
    assert pending(erp) == [("GPAWAR", "H-QTY"), ("DOKAFOR", "H-PRC")]
    assert "Ganesh Pawar" in a.reply and "Daniel Okafor" in a.reply and len(list(folder.glob("w*.json"))) == 1


def test_preview_sends_nothing():
    a, erp, _, _, folder = start([[("clear_hold", {"invoice_no": "4471", "supplier": "Voltway Cells"})], "Shall I?"])
    a.respond("clear it")
    assert pending(erp) == [] and not list(folder.glob("w*.json"))


def test_asking_twice_keeps_one_run():
    a, erp, _, _, folder = start([[("clear_hold", V4471)], [("clear_hold", V4471)]])
    a.respond("clear 4471")
    a.respond("clear 4471")
    assert len(pending(erp)) == 2 and len(list(folder.glob("w*.json"))) == 1


def test_one_named_hold_then_all_of_them():
    a, erp, _, _, _ = start([[("clear_hold", V4471 | {"hold": "price"})], [("clear_hold", V4471)]])
    a.respond("push the price hold")
    assert pending(erp) == [("DOKAFOR", "H-PRC")]
    a.respond("now clear all of it")
    assert sorted(pending(erp)) == [("DOKAFOR", "H-PRC"), ("GPAWAR", "H-QTY")]


def test_two_invoices_in_one_message():
    a, erp, s, _, _ = start([[("clear_hold", V4471), ("clear_hold", {"invoice_no": "SV/0912", "confirm": True})]])
    a.respond("clear Voltway Cells' 4471 and SV/0912")
    assert s.calls == 1 and len(pending(erp)) == 2 and pending(erp, PENNINE) == [("VNAIR", "H-GRN")]
    assert "4471" in a.reply and "SV/0912" in a.reply


def test_a_gate_still_stops_it():
    a, erp, _, _, _ = start([[("clear_hold", {"invoice_no": "4471", "confirm": True})]])
    a.respond("clear 4471")
    assert "2 suppliers" in a.reply and pending(erp) == []


def test_the_model_cannot_reach_the_steps():
    a, erp, _, _, _ = start([[("refer_hold", {"ap_no": INV, "hold_code": "H-PRC", "refer_to": "VNAIR", "confirm": True})], "No."])
    a.respond("send it to Vikram")
    assert pending(erp) == []


def test_hourly_check_tells_priya_once_when_released():
    a, erp, _, tb, folder = start([[("clear_hold", V4471)]])
    a.respond("clear 4471")
    tick(tb, folder)                                         # Monday 9:00: the sweep's list
    n = len(to_priya(erp))
    release(erp, "GPAWAR", "H-QTY")
    erp.advance(hours=1)
    assert tick(tb, folder)["told"] == [], "one hold is still open: nothing to tell yet"
    release(erp, "DOKAFOR", "H-PRC")
    erp.advance(hours=1)
    tick(tb, folder)
    tick(tb, folder)
    assert len(to_priya(erp)) == n + 1 and "are released" in to_priya(erp)[-1]


def test_hourly_check_tells_priya_about_a_rejection():
    a, erp, _, tb, folder = start([[("clear_hold", V4471)]])
    a.respond("clear 4471")
    tick(tb, folder)
    reject(erp.session("DOKAFOR"), INV, "H-PRC", "We never agreed the new price")
    erp.advance(hours=1)
    tick(tb, folder)
    assert "rejected by Daniel Okafor" in to_priya(erp)[-1]


def test_monday_list_names_every_held_invoice():
    a, erp, _, tb, folder = start([[("clear_hold", V4471)]])
    a.respond("clear 4471")
    tick(tb, folder)
    tick(tb, folder)
    msgs = to_priya(erp)
    assert len(msgs) == 1 and "2 invoice(s) on hold" in msgs[0] and "4471" in msgs[0] and "SV/0912" in msgs[0]


def test_told_in_chat_is_not_mailed_too():
    a, erp, _, tb, folder = start([[("clear_hold", V4471)], [("clear_hold", V4471)]])
    a.respond("clear 4471")
    tick(tb, folder)
    n = len(to_priya(erp))
    release(erp, "GPAWAR", "H-QTY")
    release(erp, "DOKAFOR", "H-PRC")
    a.respond("clear 4471")
    assert "are released" in a.reply
    tick(tb, folder)
    assert len(to_priya(erp)) == n


def test_a_message_that_could_not_go_is_sent_by_the_next_tick():
    a, erp, _, tb, folder = start([[("clear_hold", V4471)]])
    a.respond("clear 4471")
    import scheduler
    from ledgerline.agent.tools import ToolError
    real = scheduler._ledgerline

    def busy(s, svc, **kw):
        if svc == "ntf_send":
            raise ToolError("Ledgerline is busy.", "Try later.", "ERR-SYS-0503")
        return real(s, svc, **kw)
    scheduler._ledgerline = busy
    try:
        assert tick(tb, folder)["not_told"] and to_priya(erp) == []
    finally:
        scheduler._ledgerline = real
    tick(tb, folder)
    assert len(to_priya(erp)) == 1


def test_a_killed_tick_does_not_block_the_next_ones():
    import os
    import time
    _, _, _, tb, folder = start([])
    lock = folder / "tick.lock"
    lock.write_text("99999")
    assert "busy" in tick(tb, folder), "a fresh lock: another tick may be running"
    os.utime(lock, (time.time() - 3600, time.time() - 3600))
    assert "busy" not in tick(tb, folder) and not lock.exists()


def test_scheduler_refuses_the_assistants_toolbox():
    a, _, _, _, folder = start([])
    try:
        tick(a.tb, folder)
    except ValueError as e:
        assert "refer_hold" in str(e)
    else:
        raise AssertionError("it must not run without the workflow's tools")


if __name__ == "__main__":
    tests = [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    for n, f in tests:
        f()
        print("ok  ", n)
    print(f"{len(tests)} passed")
