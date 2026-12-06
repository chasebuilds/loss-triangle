"""Seeded generator for the synthetic demo: three lines of business, ten accident years.

Everything comes from one random.Random(seed) and fixed dates, so the output is the same on
every machine. No real insurer, policyholder or claim is described; claim ids are invented.

The planted stories:
- Calendar-year inflation: every payment made in calendar 2023 is 25% larger than it would
  have been, on every line and accident year.
- General liability reporting slows down: from accident year 2023 the report lag is three
  times longer, so fewer claims are known at 12 months.
- Each data-quality rule LT001 to LT012 is planted a fixed number of times (PLANTED).

Because the data is made up, the generator also knows each accident year's true ultimate
(every payment, including those after the valuation date); it writes them to
true_ultimate.csv as an answer key the methods never see.
"""

from __future__ import annotations

import csv
import io
import math
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from loss_triangle.model import CLAIM_COLUMNS, PREMIUM_COLUMNS
from loss_triangle.policy import POLICY_TOML

SEED = 20260115
FIRST_YEAR, LAST_YEAR = 2016, 2025
AS_OF = date(2025, 12, 31)
SPIKE_YEAR, SPIKE = 2023, 1.25
SLOW_LINE, SLOW_FROM, SLOW_FACTOR = "general_liability", 2023, 3.0
TREND = 0.04

PLANTED = {"LT001": 3, "LT002": 4, "LT003": 3, "LT004": 2, "LT005": 2, "LT006": 3,
           "LT007": 2, "LT008": 2, "LT009": 2, "LT010": 3, "LT011": 2, "LT012": 2}


@dataclass(frozen=True)
class Line:
    key: str
    prefix: str
    claims: int
    report_days: float
    settle_days: float
    settle_sigma: float
    sev_median: float
    sev_sigma: float
    no_pay: float
    loss_ratio: float


LINES = (
    Line("auto_liability", "AL", 400, 25.0, 300.0, 0.9, 7000.0, 0.8, 0.12, 0.70),
    Line("general_liability", "GL", 160, 75.0, 700.0, 0.8, 16000.0, 0.9, 0.18, 0.64),
    Line("property", "PR", 320, 8.0, 120.0, 1.0, 5000.0, 0.8, 0.08, 0.60),
)


def _money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    return f"{sign}{c // 100}.{c % 100:02d}"


def _infl(d: date) -> float:
    return SPIKE if d.year == SPIKE_YEAR else 1.0


@dataclass
class Claim:
    cid: str
    lob: str
    accident: date
    report: date
    rows: list[tuple[date, int, int, str]]  # date, paid cents, reserve change cents, status

    def paid_total(self) -> int:
        return sum(p for _, p, _, _ in self.rows)


def _dates(rng: random.Random, start: date, end: date, k: int) -> list[date]:
    span = max((end - start).days - 1, 0)
    picks = sorted({rng.randint(1, span) for _ in range(k)}) if span >= 1 else []
    return [start + timedelta(days=d) for d in picks]


def _claim(rng: random.Random, line: Line, cid: str, year: int) -> Claim:
    acc = date(year, 1, 1) + timedelta(days=rng.randrange(365))
    lag = line.report_days * (SLOW_FACTOR if line.key == SLOW_LINE and year >= SLOW_FROM
                              else 1.0)
    report = acc + timedelta(days=int(rng.expovariate(1 / lag)))
    sev = line.sev_median * math.exp(rng.gauss(0, line.sev_sigma)) * (1 + TREND) ** (
        year - FIRST_YEAR)
    settle = report + timedelta(days=5 + int(line.settle_days * math.exp(
        rng.gauss(0, line.settle_sigma))))
    rows: list[tuple[date, int, int, str]] = []
    out = max(100, round(sev * rng.uniform(0.45, 0.95) / 100) * 100) * 100
    rows.append((report, 0, out, "open"))
    if rng.random() < line.no_pay:
        mids = _dates(rng, report, settle, 1)
        for d in mids:
            new = max(10000, round(out * rng.uniform(0.6, 1.3) / 10000) * 10000)
            rows.append((d, 0, new - out, "open"))
            out = new
        rows.append((settle, 0, -out, "closed"))
        return Claim(cid, line.key, acc, report, rows)
    k = rng.choice((0, 1, 1, 2, 3))
    pays = _dates(rng, report, settle, k)
    cuts = sorted(rng.uniform(0.1, 0.9) for _ in pays)
    shares = [b - a for a, b in zip([0.0, *cuts], [*cuts, 1.0], strict=True)]
    nominal = sev
    for j, d in enumerate(pays):
        paid = round(nominal * shares[j] * _infl(d) * 100)
        left = nominal * (1 - sum(shares[: j + 1]))
        new = round(left * rng.uniform(0.75, 1.1)) * 100 if j == 0 else max(out - paid, 0)
        rows.append((d, paid, new - out, "open"))
        out = new
    paid = round(nominal * shares[-1] * _infl(settle) * 100)
    rows.append((settle, paid, -out, "closed"))
    if rng.random() < 0.03:
        back = settle + timedelta(days=rng.randint(40, 300))
        extra = round(sev * rng.uniform(0.1, 0.3)) * 100
        done = back + timedelta(days=rng.randint(20, 200))
        rows.append((back, 0, extra, "reopened"))
        rows.append((done, round(extra * rng.uniform(0.8, 1.2) * _infl(done)), -extra,
                     "closed"))
    return Claim(cid, line.key, acc, report, rows)


def _claims(rng: random.Random) -> list[Claim]:
    out = []
    for line in LINES:
        for year in range(FIRST_YEAR, LAST_YEAR + 1):
            n = round(line.claims * 1.03 ** (year - FIRST_YEAR) * rng.uniform(0.92, 1.08))
            for s in range(n):
                out.append(_claim(rng, line, f"{line.prefix}{year % 100:02d}{s + 1:05d}", year))
    return out


def _row(c: Claim, d: date, paid: int, res: int, status: str, **over: str) -> dict[str, str]:
    r = {"claim_id": c.cid, "line_of_business": c.lob, "accident_date": c.accident.isoformat(),
         "report_date": c.report.isoformat(), "transaction_date": d.isoformat(),
         "paid_amount": _money(paid), "case_reserve_change": _money(res), "status": status}
    r.update(over)
    return r


PREFIX = {line.key: line.prefix for line in LINES}


def _fault_claims() -> list[Claim]:
    """Small hand-built claims that each plant one state rule on one row."""
    a = date(2024, 3, 10)
    rep = date(2024, 4, 9)

    def c(n: int, lob: str, rows: list[tuple[int, int, int, str]], report: date = rep
          ) -> Claim:
        return Claim(f"{PREFIX[lob]}2499{n:03d}", lob, a, report,
                     [(rep + timedelta(days=d), p, r, s) for d, p, r, s in rows])

    al, gl, pr = "auto_liability", "general_liability", "property"
    return [
        # LT008: a recovery takes incurred below zero.
        c(1, al, [(0, 0, 200000, "open"), (30, 0, -200000, "closed"),
                  (60, -50000, 0, "closed")]),
        c(2, pr, [(0, 0, 150000, "open"), (20, 0, -150000, "closed"),
                  (90, -20000, 0, "closed")]),
        # LT009: a reserve takedown larger than the reserve.
        c(3, al, [(0, 0, 300000, "open"), (25, 100000, -400000, "open"),
                  (50, 0, 100000, "closed")]),
        c(4, gl, [(0, 0, 500000, "open"), (40, 200000, -600000, "open"),
                  (80, 0, 100000, "closed")]),
        # LT010: closed with reserve left.
        c(5, al, [(0, 0, 500000, "open"), (45, 300000, -300000, "closed")]),
        c(6, gl, [(0, 0, 800000, "open"), (60, 500000, -500000, "closed")]),
        c(7, pr, [(0, 0, 250000, "open"), (15, 100000, -150000, "closed")]),
        # LT011: paid before the report date.
        c(8, pr, [(-20, 0, 100000, "open"), (10, 100000, -100000, "closed")]),
        c(9, al, [(-12, 50000, 150000, "open"), (30, 150000, -150000, "closed")]),
        # LT012: reopened while still open.
        c(10, al, [(0, 0, 200000, "open"), (20, 0, 50000, "reopened"),
                   (70, 250000, -250000, "closed")]),
        c(11, gl, [(0, 0, 400000, "open"), (35, 0, 100000, "reopened"),
                   (90, 500000, -500000, "closed")]),
    ]


def _build(seed: int) -> tuple[list[dict[str, str]], list[Claim]]:
    rng = random.Random(seed)
    claims = _claims(rng)
    keyed: list[tuple[tuple[str, str, int], dict[str, str]]] = []
    for c in claims:
        for j, (d, p, r, s) in enumerate(c.rows):
            if d <= AS_OF:
                keyed.append(((d.isoformat(), c.cid, 2 * j), _row(c, d, p, r, s)))
    clean = list(keyed)
    for c in _fault_claims():
        for j, (d, p, r, s) in enumerate(c.rows):
            keyed.append(((d.isoformat(), c.cid, 2 * j), _row(c, d, p, r, s)))
    # LT007: a later row on a fault claim with a different accident date.
    lt7 = [c for c in _fault_claims() if c.cid.endswith(("005", "006"))]
    for c in lt7:
        d = c.rows[0][0] + timedelta(days=5)
        keyed.append(((d.isoformat(), c.cid, 1), _row(c, d, 0, 0, "open",
                                                      accident_date="2024-03-11")))
    picks = rng.sample([kr for kr in clean if kr[0][0] <= "2025-06-30"],
                       sum(PLANTED[r] for r in ("LT001", "LT002", "LT003", "LT004", "LT005",
                                                "LT006")))
    it = iter(picks)

    def add(rule_mods: list[dict[str, str]]) -> None:
        for mods in rule_mods:
            (key, cid, j), row = next(it)
            keyed.append(((key, cid, j + 1), {**row, **mods}))

    add([{}] * PLANTED["LT001"])
    add([{"accident_date": "2021-02-30"}, {"paid_amount": "12O.00"}, {"status": "pending"},
         {"claim_id": ""}])
    add([{"line_of_business": "marine"}] * PLANTED["LT003"])
    for _ in range(PLANTED["LT004"]):
        (key, cid, j), row = next(it)
        before = date.fromisoformat(row["accident_date"]) - timedelta(days=9)
        keyed.append(((key, cid, j + 1), {**row, "transaction_date": before.isoformat(),
                                        "report_date": row["accident_date"]}))
    for _ in range(PLANTED["LT005"]):
        (key, cid, j), row = next(it)
        before = date.fromisoformat(row["accident_date"]) - timedelta(days=4)
        keyed.append(((key, cid, j + 1), {**row, "report_date": before.isoformat()}))
    for n in range(PLANTED["LT006"]):
        (key, cid, j), row = next(it)
        keyed.append((("2026-01-0" + str(n + 2), cid, j + 1),
                      {**row, "transaction_date": f"2026-01-0{n + 2}"}))
    keyed.sort(key=lambda kr: kr[0])
    return [r for _, r in keyed], claims


def _csv(columns: tuple[str, ...], rows: list[dict[str, str]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(columns), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def truth(claims: list[Claim]) -> dict[tuple[str, int], tuple[int, int]]:
    """(line, accident year) to (claims, true ultimate paid in cents)."""
    out: dict[tuple[str, int], tuple[int, int]] = {}
    for c in claims:
        n, t = out.get((c.lob, c.accident.year), (0, 0))
        out[(c.lob, c.accident.year)] = (n + 1, t + c.paid_total())
    return out


def premium_rows(rng_seed: int, tr: dict[tuple[str, int], tuple[int, int]]
                 ) -> list[dict[str, str]]:
    """Earned premium priced from the expected (not actual) losses at each line's loss ratio."""
    rng = random.Random(rng_seed + 1)
    rows = []
    for line in LINES:
        mean_sev = line.sev_median * math.exp(line.sev_sigma**2 / 2) * (1 - line.no_pay)
        for year in range(FIRST_YEAR, LAST_YEAR + 1):
            expected = line.claims * 1.03 ** (year - FIRST_YEAR) * mean_sev * (
                1 + TREND) ** (year - FIRST_YEAR)
            prem = round(expected / line.loss_ratio * rng.uniform(0.97, 1.03) / 1000) * 1000
            rows.append({"line_of_business": line.key, "origin": str(year),
                         "earned_premium": str(prem)})
    return rows


def demo_inputs(seed: int = SEED) -> dict[str, str]:
    rows, claims = _build(seed)
    tr = truth(claims)
    key = [{"line_of_business": lob, "origin": str(y), "claims": str(n),
            "true_ultimate": _money(t)} for (lob, y), (n, t) in sorted(tr.items())]
    return {"claims.csv": _csv(CLAIM_COLUMNS, rows),
            "earned_premium.csv": _csv(PREMIUM_COLUMNS, premium_rows(seed, tr)),
            "true_ultimate.csv": _csv(("line_of_business", "origin", "claims", "true_ultimate"),
                                      key),
            "policy.toml": POLICY_TOML}


def write_demo(folder: str | Path, inputs_only: bool = False) -> list[Path]:
    from loss_triangle.analysis import analyze
    from loss_triangle.html_report import to_html
    from loss_triangle.loader import load_text
    from loss_triangle.policy import default_policy
    from loss_triangle.reports import issues_csv, summary_csv, to_json, to_text

    root = Path(folder)
    files = demo_inputs()
    if not inputs_only:
        policy = default_policy()
        an = analyze(load_text(files["claims.csv"], files["earned_premium.csv"], policy),
                     policy)
        files |= {"out/issues.csv": issues_csv(an), "out/summary.csv": summary_csv(an),
                  "out/report.txt": to_text(an), "out/report.json": to_json(an),
                  "out/report.html": to_html(an)}
    written = []
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written
