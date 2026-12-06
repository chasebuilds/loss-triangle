"""The data-quality rules. Each row gets at most one finding: the first that applies."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    title: str


_R = (
    ("LT001", "error", "Duplicate transaction row (the later copy is ignored)"),
    ("LT002", "error", "Unreadable or impossible value: date, amount, status or blank claim id"),
    ("LT003", "error", "Line of business not in the policy list"),
    ("LT004", "error", "Transaction dated before the accident date"),
    ("LT005", "error", "Report date before the accident date"),
    ("LT006", "error", "Accident, report or transaction date after the as-of date"),
    ("LT007", "warning", "Claim header differs from the claim's first row (first row wins)"),
    ("LT008", "warning", "Transaction takes cumulative incurred below zero"),
    ("LT009", "warning", "Transaction takes the case reserve below zero"),
    ("LT010", "warning", "Claim closed with case reserve left open"),
    ("LT011", "warning", "Transaction dated before the report date"),
    ("LT012", "warning", "Claim marked reopened without having been closed"),
)
RULES = {r: Rule(r, s, t) for r, s, t in _R}
