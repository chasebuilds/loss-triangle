"""Read claims.csv and the optional earned_premium.csv, apply the data-quality rules.

Error rows are left out of every triangle; warning rows stay counted. Money is parsed to whole
cents so the reserve bookkeeping is exact.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from loss_triangle.dates import ParseError, parse_date, parse_period
from loss_triangle.model import CLAIM_COLUMNS, PREMIUM_COLUMNS, STATUSES, Issue, Txn
from loss_triangle.policy import Policy
from loss_triangle.rules import RULES


class InputError(ValueError):
    """An input file that cannot be read at all."""


@dataclass
class Dataset:
    txns: list[Txn]
    issues: list[Issue]
    rows: int
    valuation: date | None
    premium: dict[tuple[str, int], float] = field(default_factory=dict)
    has_premium: bool = False

    @property
    def claims(self) -> int:
        return len({t.claim_id for t in self.txns})


def parse_cents(text: str) -> int:
    s = text.strip()
    neg = s.startswith("-")
    body = s[1:] if neg else s
    whole, _, frac = body.partition(".")
    if not whole.isdigit() or (frac and not frac.isdigit()) or len(frac) > 2 or (
            "." in body and not frac):
        raise ParseError(f"not an amount: {text!r}")
    cents = int(whole) * 100 + int((frac + "00")[:2])
    return -cents if neg else cents


def _reader(text: str, columns: tuple[str, ...], name: str) -> list[dict[str, str]]:
    rdr = csv.DictReader(io.StringIO(text))
    missing = [c for c in columns if c not in (rdr.fieldnames or [])]
    if missing:
        raise InputError(f"{name}: missing column {missing[0]}")
    return list(rdr)


def _issue(issues: list[Issue], file: str, line: int, cid: str, rule: str, fld: str,
           text: str) -> None:
    issues.append(Issue(file, line, cid, rule, RULES[rule].severity, fld, text))


def parse_claims(rows: list[dict[str, str]], policy: Policy,
                 file: str = "claims.csv") -> tuple[list[Txn], list[Issue]]:
    issues: list[Issue] = []
    seen: set[tuple[str, ...]] = set()
    header: dict[str, tuple[str, date, date]] = {}
    kept: list[Txn] = []
    lines = set(policy.lines)
    for n, raw in enumerate(rows, start=2):
        r = {c: (raw.get(c) or "").strip() for c in CLAIM_COLUMNS}
        cid = r["claim_id"]
        key = tuple(r[c] for c in CLAIM_COLUMNS)
        try:
            if not cid:
                raise ParseError("blank claim id")
            fld = "accident_date"
            acc = parse_date(r[fld])
            fld = "report_date"
            rep = parse_date(r[fld])
            fld = "transaction_date"
            when = parse_date(r[fld])
            fld = "paid_amount"
            paid = parse_cents(r[fld])
            fld = "case_reserve_change"
            res = parse_cents(r[fld])
            fld = "status"
            if r[fld] not in STATUSES:
                raise ParseError(f"unknown status {r[fld]!r}")
        except ParseError as e:
            _issue(issues, file, n, cid, "LT002", "claim_id" if not cid else fld, str(e))
            continue
        if key in seen:
            _issue(issues, file, n, cid, "LT001", "", "same values as an earlier row")
            continue
        seen.add(key)
        lob = r["line_of_business"]
        if lob not in lines:
            _issue(issues, file, n, cid, "LT003", "line_of_business", f"unknown line {lob!r}")
            continue
        if policy.as_of is not None:
            late = [(c, d) for c, d in (("accident_date", acc), ("report_date", rep),
                                        ("transaction_date", when)) if d > policy.as_of]
            if late:
                _issue(issues, file, n, cid, "LT006", late[0][0],
                       f"{late[0][1].isoformat()} is after the as-of date "
                       f"{policy.as_of.isoformat()}")
                continue
        if rep < acc:
            _issue(issues, file, n, cid, "LT005", "report_date",
                   f"reported {rep.isoformat()}, accident {acc.isoformat()}")
            continue
        if when < acc:
            _issue(issues, file, n, cid, "LT004", "transaction_date",
                   f"transaction {when.isoformat()}, accident {acc.isoformat()}")
            continue
        first = header.setdefault(cid, (lob, acc, rep))
        if first != (lob, acc, rep):
            diff = [c for c, a, b in zip(("line_of_business", "accident_date", "report_date"),
                                         first, (lob, acc, rep), strict=True) if a != b][0]
            _issue(issues, file, n, cid, "LT007", diff, "header differs from the first row")
            lob, acc, rep = first
        kept.append(Txn(n, cid, lob, acc, rep, when, paid, res, r["status"]))
    _state_checks(kept, issues, file)
    issues.sort(key=lambda i: i.line)
    return kept, issues


def _state_checks(txns: list[Txn], issues: list[Issue], file: str) -> None:
    flagged = {i.line for i in issues}
    paid: dict[str, int] = {}
    out: dict[str, int] = {}
    status: dict[str, str] = {}
    for t in sorted(txns, key=lambda t: (t.claim_id, t.when, t.line)):
        p0, o0 = paid.get(t.claim_id, 0), out.get(t.claim_id, 0)
        p1, o1 = p0 + t.paid, o0 + t.reserve
        prev = status.get(t.claim_id)
        paid[t.claim_id], out[t.claim_id], status[t.claim_id] = p1, o1, t.status
        if t.line in flagged:
            continue
        hit: tuple[str, str, str] | None = None
        if p0 + o0 >= 0 > p1 + o1:
            hit = ("LT008", "paid_amount", f"incurred goes to {(p1 + o1) / 100:.2f}")
        elif o0 >= 0 > o1:
            hit = ("LT009", "case_reserve_change", f"case reserve goes to {o1 / 100:.2f}")
        elif t.status == "closed" and o1 != 0:
            hit = ("LT010", "status", f"closed with {o1 / 100:.2f} of case reserve left")
        elif t.when < t.report:
            hit = ("LT011", "transaction_date",
                   f"transaction {t.when.isoformat()}, reported {t.report.isoformat()}")
        elif t.status == "reopened" and prev not in ("closed", "reopened"):
            hit = ("LT012", "status", f"reopened after status {prev or 'none'}")
        if hit:
            _issue(issues, file, t.line, t.claim_id, *hit)


def parse_premium(rows: list[dict[str, str]], policy: Policy) -> dict[tuple[str, int], float]:
    out: dict[tuple[str, int], float] = {}
    for n, r in enumerate(rows, start=2):
        lob = (r.get("line_of_business") or "").strip()
        if lob not in policy.lines:
            raise InputError(f"earned_premium.csv line {n}: unknown line {lob!r}")
        try:
            origin = parse_period(r.get("origin") or "", policy.origin_grain)
        except ParseError as e:
            raise InputError(f"earned_premium.csv line {n}: {e}") from e
        try:
            prem = float((r.get("earned_premium") or "").strip())
        except ValueError as e:
            raise InputError(f"earned_premium.csv line {n}: premium is not a number") from e
        if not prem > 0 or prem != prem or prem == float("inf"):
            raise InputError(f"earned_premium.csv line {n}: premium must be above zero")
        if (lob, origin) in out:
            raise InputError(f"earned_premium.csv line {n}: repeated line and origin")
        out[(lob, origin)] = prem
    return out


def load_text(claims: str, premium: str | None, policy: Policy) -> Dataset:
    rows = _reader(claims, CLAIM_COLUMNS, "claims.csv")
    txns, issues = parse_claims(rows, policy)
    prem = parse_premium(_reader(premium, PREMIUM_COLUMNS, "earned_premium.csv"), policy) \
        if premium is not None else {}
    valuation = policy.as_of or max((t.when for t in txns), default=None)
    return Dataset(txns, issues, len(rows), valuation, prem, premium is not None)


def _read(path: str | Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from e
    except UnicodeDecodeError as e:
        raise InputError(f"{path} is not UTF-8 text") from e


def load(claims: str | Path, premium: str | Path | None, policy: Policy) -> Dataset:
    return load_text(_read(claims), _read(premium) if premium else None, policy)
