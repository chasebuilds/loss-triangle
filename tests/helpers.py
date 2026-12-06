"""Small builders shared by the tests."""

from dataclasses import replace

from loss_triangle.analysis import analyze
from loss_triangle.loader import Dataset, parse_claims
from loss_triangle.policy import default_policy

POLICY = replace(default_policy(), as_of=None, boot_n=50)
LINES = ("auto_liability", "general_liability", "property")


def row(cid="C1", lob="auto_liability", acc="2020-03-01", rep="2020-03-10",
        when="2020-03-10", paid="0.00", res="0.00", status="open", **over):
    r = {"claim_id": cid, "line_of_business": lob, "accident_date": acc,
         "report_date": rep, "transaction_date": when, "paid_amount": paid,
         "case_reserve_change": res, "status": status}
    r.update(over)
    return r


def rules_of(rows, policy=POLICY):
    return [i.rule for i in parse_claims(rows, policy)[1]]


def with_policy(**kw):
    return replace(POLICY, **kw)


def dataset(rows, policy=POLICY, premium=None):
    txns, issues = parse_claims(rows, policy)
    val = policy.as_of or max(t.when for t in txns)
    return Dataset(txns, issues, len(rows), val, premium or {}, premium is not None)


def run(rows, policy=POLICY, premium=None):
    return analyze(dataset(rows, policy, premium), policy)


def book(years=range(2016, 2021), lob="auto_liability", per_year=3, base=1000):
    """Claim n of year y pays base * (n + 1) at report, a share that varies by year a year
    later, and a fifth of it the year after, when those dates fall in `years`."""
    out = []
    last = max(years)
    for y in years:
        for n in range(per_year):
            cid = f"{lob[:2].upper()}{y}{n}"
            amt = base * (n + 1)
            second = amt * (0.4 + 0.05 * ((y + n) % 3))
            steps = [(f"{y}-02-10", amt, 500, "open"), (f"{y + 1}-03-01", second, -250, "open"),
                     (f"{y + 2}-03-01", amt * 0.2, -250, "closed")]
            for k, (when, paid, res, status) in enumerate(steps):
                if y + k <= last:
                    out.append(row(cid, lob, f"{y}-02-01", f"{y}-02-10", when, f"{paid:.2f}",
                                   f"{res}.00", status))
    return out


# Small hand triangle (cumulative) used by the method tests.
TRI = [[100.0, 150.0, 165.0, 170.0],
       [110.0, 170.0, 187.0],
       [120.0, 175.0],
       [130.0]]
