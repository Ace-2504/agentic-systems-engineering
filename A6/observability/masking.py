"""Takes personal data out of the spans we send (A6, Part 1, task 3).

    mask("Ask Priya Shah, priya@x.example, +91 98765 43210")   ->   "Ask PSHAH, [email], [phone]"

- Staff names become their Ledgerline login ID, so a reader can still follow who did what. The list of names is read
  from Ledgerline, not typed here.
- E-mail addresses and phone, card, bank and tax numbers become a word in brackets.
- Login IDs, invoice numbers, amounts, dates and supplier names stay: a run can't be understood without them.
Known limit: a person who is not in Ledgerline's user list (a supplier's contact, say) is not recognised by name.
"""
from __future__ import annotations

import functools
import re


def luhn(digits: str) -> bool:
    """The check that real card numbers pass and most other long numbers do not."""
    n = [int(d) for d in reversed(digits)]
    return (sum(n[::2]) + sum(sum(divmod(2 * d, 10)) for d in n[1::2])) % 10 == 0


def _card(m) -> str:
    return "[card number]" if luhn(re.sub(r"\D", "", m[0])) else m[0]


# (?<!\w) keeps long numbers that are part of an id, such as call_7465785446155970398, out of reach.
PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?<!\w)\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z](?!\w)"), "[tax number]"),                 # GSTIN
    (re.compile(r"(?<!\w)[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?(?!\w)"), "[bank account]"),   # IBAN
    (re.compile(r"(?i)((?:a/c|account|acct)(?: ?(?:no|number))?\.?:? ?)\d{9,18}(?!\w)"), r"\1[bank account]"),
    (re.compile(r"(?<![\w.])\d(?:[ -]?\d){12,18}(?!\w)"), _card),
    (re.compile(r"(?<![\w.])\+\d{1,3}[ -]?\d(?:[ -]?\d){7,11}(?!\w)"), "[phone]"),                          # +91 98765 43210
    (re.compile(r"(?<![\w.])0?[6-9]\d{4}[ -]?\d{5}(?![\w.])"), "[phone]"),                                  # 98765 43210
]


@functools.lru_cache(1)
def staff() -> list[tuple[re.Pattern, str]]:
    """Each member of staff in Ledgerline: full name first, then first name, then surname -> login ID."""
    from a5_setup import new_erp
    people = [(u["name"], u["user_id"]) for u in new_erp().q("SELECT user_id, name FROM app_user") if not u["user_id"].startswith("SVC")]
    names = people + [(name.split()[i], uid) for i in (0, -1) for name, uid in people]
    return [(re.compile(rf"(?<!\w){re.escape(n)}(?!\w)"), uid) for n, uid in names]


def mask(text: str) -> str:
    for pattern, word in PATTERNS:
        text = pattern.sub(word, text)
    for pattern, uid in staff():
        text = pattern.sub(uid, text)
    return re.sub(r"(?<!\w)([A-Z]{4,}) \(\1\)", r"\1", text)            # "Priya Shah (PSHAH)" -> "PSHAH", not "PSHAH (PSHAH)"
