"""Column names, statuses and the plain records the loader produces."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

CLAIM_COLUMNS = ("claim_id", "line_of_business", "accident_date", "report_date",
                 "transaction_date", "paid_amount", "case_reserve_change", "status")
PREMIUM_COLUMNS = ("line_of_business", "origin", "earned_premium")
STATUSES = ("open", "closed", "reopened")


@dataclass(frozen=True)
class Txn:
    """One counted transaction. Money is in whole cents so sums are exact."""

    line: int
    claim_id: str
    lob: str
    accident: date
    report: date
    when: date
    paid: int
    reserve: int
    status: str


@dataclass(frozen=True)
class Issue:
    """One data-quality finding on one input row."""

    file: str
    line: int
    claim_id: str
    rule: str
    severity: str
    field: str
    text: str
