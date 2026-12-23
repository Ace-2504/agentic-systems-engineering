"""AP policy tables that Ledgerline has no read service for. Update them here when the policy or the people change."""

# Who may release each hold. Copied from AP policy POL-AP-001 v2.1, section 4.1 (effective 1 April 2026).
# Ledgerline keeps this in table ap_hold, which only the release check reads.
RELEASERS = {
    "H-PRC": [("DOKAFOR", "PUR-MGR"), ("VNAIR", "FIN-CTRL")],
    "H-QTY": [("GPAWAR", "STORES"), ("VNAIR", "FIN-CTRL")],
    "H-GRN": [("PSHAH", "AP-EXEC"), ("VNAIR", "FIN-CTRL")],   # accounts payable, once the goods receipt is posted
    "H-DUP": [("VNAIR", "FIN-CTRL")],
}
ROLE_WORDS = {"PUR-MGR": "purchase manager", "FIN-CTRL": "financial controller", "STORES": "stores",
              "AP-EXEC": "accounts payable", "PUR-EXEC": "purchasing", "SYS-ADMIN": "system administrator"}
CODE_WORDS = {"H-PRC": "price", "H-QTY": "quantity", "H-GRN": "goods receipt", "H-DUP": "duplicate"}

# Who is informed when a hold is rejected: user ID -> e-mail (usr_get does not return addresses).
INFORM_ON_REJECTION = {
    "VNAIR": "vikram.nair@northbridgecycles.example",        # financial controller
    "DOKAFOR": "daniel.okafor@northbridgecycles.example",    # purchase manager
}

# Who the scheduler writes to: the person whose invoices it watches.
REQUESTER_EMAIL = {"PSHAH": "priya.shah@northbridgecycles.example"}
