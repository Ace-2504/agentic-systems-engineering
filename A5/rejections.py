"""Rejected holds. In Ledgerline an approver can release a hold or do nothing: there is no service to refuse one.
So a refusal is recorded here, one JSON file per hold, and explain_hold shows it with the hold.

    from rejections import reject
    reject(erp.session("DOKAFOR"), "AP/2026/03390", "H-PRC", "We never agreed the new price")

The hold itself stays open in Ledgerline, so the invoice cannot be paid. If an approver later releases the hold, it is
no longer open and the rejection stops counting. Priya's toolbox has no tool that rejects: only an approver can.
"""
from __future__ import annotations

import json
import os
import pathlib

from ledgerline.agent.tools import ToolError, _ledgerline
from policy import CODE_WORDS, RELEASERS, ROLE_WORDS

FOLDER = pathlib.Path(__file__).resolve().parent / "rejections"


def _path(erp, ap_no: str, hold_code: str) -> pathlib.Path:
    folder = pathlib.Path(getattr(erp, "rejections_dir", FOLDER))      # each sandbox has its own folder (a5_setup.py)
    return folder / f"{ap_no.replace('/', '-')}_{hold_code}.json"


def save(erp, rec: dict) -> None:
    p = _path(erp, rec["ap_no"], rec["hold_code"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def get(erp, ap_no: str, hold_code: str) -> dict | None:
    p = _path(erp, ap_no, hold_code)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def reject(s, ap_no: str, hold_code: str, reason: str) -> dict:
    """An approver refuses a hold, in their own Ledgerline session s. Refused unless the hold is open, they are on its
    release list, it was sent to them, and they give a reason. Rejecting twice keeps the first record."""
    ap_no, reason = ap_no.strip().upper(), (reason or "").strip()
    if not reason:
        raise ToolError("A rejection needs a reason.", "Say why: Priya and the supplier will need it.")
    inv = _ledgerline(s, "ap_inv_get", ap_no=ap_no)
    if not any(h["hold_cd"] == hold_code and not h["released_on"] for h in inv["holds"]):
        raise ToolError(f"{ap_no} has no open {hold_code} hold.", "Only an open hold can be rejected.")
    if s.user_id not in [uid for uid, _ in RELEASERS.get(hold_code, [])]:
        raise ToolError(f"{s.user_id} may not decide a {hold_code} hold.", "Only a person allowed to release it may reject it.")
    inbox = _ledgerline(s, "po_pending_appr", approver=s.user_id)["rows"]
    if not any(r["doc_type"] == "APHLD" and r["doc_no"] == ap_no for r in inbox):
        raise ToolError(f"{ap_no} was not sent to {s.user_id}.", "Only the person it was sent to may reject it.")
    done = get(s.erp, ap_no, hold_code)
    if done:
        return done
    u = _ledgerline(s, "usr_get", user_id=s.user_id)
    rec = {"ap_no": ap_no, "hold_code": hold_code, "by": s.user_id, "name": u["name"],
           "role": ROLE_WORDS.get(u["role_cd"], u["role_cd"]), "reason": reason, "at": s.erp.now(), "informed": []}
    save(s.erp, rec)
    return rec


def words(rec: dict) -> str:
    """The rejection in one sentence, for a message."""
    return f"The {CODE_WORDS[rec['hold_code']]} hold on {rec['ap_no']} was rejected by {rec['name']} ({rec['role']}): \"{rec['reason']}\""
