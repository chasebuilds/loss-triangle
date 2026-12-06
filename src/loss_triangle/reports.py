"""Text, JSON and CSV outputs, and the plain-language story lines every output shares."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from typing import Any

from loss_triangle import __version__
from loss_triangle.analysis import ALL, BASES, Analysis, Segment
from loss_triangle.bootstrap import PERCENTILES
from loss_triangle.diagnostics import AvE, group_means
from loss_triangle.methods import AVERAGE_LABELS
from loss_triangle.policy import line_label
from loss_triangle.rules import RULES

NOTE = ("All data synthetic. Modeled on standard reserving methods; not an actuarial opinion "
        "and not a reserve recommendation.")
MACK_BASIS = ("Unpaid and IBNR use the selected factors and tail. Mack reserve, SE and CV use "
              "volume-weighted factors with no tail and no exclusions, as Mack (1993) defines "
              "the model, so the Mack reserve can differ from chain-ladder unpaid.")
METHODS = (("cl", "Chain-ladder"), ("bf", "Bornhuetter-Ferguson"), ("cc", "Cape Cod"))


def rule_counts(an: Analysis) -> dict[str, int]:
    c = Counter(i.rule for i in an.issues)
    return {r: c.get(r, 0) for r in RULES}


def avg_label(an: Analysis, key: str | None = None) -> str:
    return AVERAGE_LABELS[key or an.policy.average].format(n=an.policy.latest_n)


def totals(an: Analysis) -> dict[str, Any]:
    errors = sum(1 for i in an.issues if i.severity == "error")
    origins = an.origin_labels
    return {"rows": an.data.rows, "counted": len(an.data.txns), "claims": an.data.claims,
            "issues": len(an.issues), "errors": errors, "warnings": len(an.issues) - errors,
            "flagged_rows": len({i.line for i in an.issues}),
            "valuation": an.valuation.isoformat(), "first_origin": origins[0],
            "last_origin": origins[-1], "origins": len(origins),
            "lines": len(an.lines), "premium": an.data.has_premium}


def material(a: AvE, tol: float) -> bool:
    """Flag when the miss is beyond tol% of expected and beyond 0.5% of the prior amount."""
    return a.pct is not None and abs(a.pct) > tol and abs(a.diff) > 0.005 * abs(a.prior)


def seg_summary(s: Segment) -> dict[str, Any]:
    paid, inc = s.tri["paid"].latest(), s.tri["incurred"].latest()
    out: dict[str, Any] = {
        "paid": sum(paid), "incurred": sum(inc), "case": sum(s.case),
        "cl_paid_ultimate": s.cl["paid"].total_ultimate,
        "cl_paid_unpaid": s.cl["paid"].total_unpaid,
        "cl_incurred_ultimate": s.cl["incurred"].total_ultimate,
        "cl_incurred_ibnr": s.cl["incurred"].total_unpaid,
        "mack_paid_reserve": s.mack["paid"].total_reserve,
        "mack_paid_se": s.mack["paid"].total_se, "mack_paid_cv": s.mack["paid"].total_cv,
        "mack_incurred_se": s.mack["incurred"].total_se,
        "tail_paid": s.exhibit["paid"].tail.factor,
        "tail_incurred": s.exhibit["incurred"].tail.factor,
    }
    for key, attr in (("bf", s.bf), ("cc", s.cc)):
        for b in BASES:
            if b in attr:
                out[f"{key}_{b}_ultimate"] = attr[b].total_ultimate
    if s.cc_elr:
        out["cc_elr_incurred"] = s.cc_elr["incurred"]
    if s.premium:
        out["premium"] = sum(s.premium)
    if s.boot:
        out["boot_mean"] = s.boot.mean
        out["boot_sd"] = s.boot.sd
        out["boot_percentiles"] = s.boot.percentiles()
        out["ibnr_percentiles"] = {q: v - sum(s.case) for q, v in s.boot.percentiles().items()}
    return out


def _pct(v: float) -> str:
    return f"{100 * v:.1f}%"


def _m(v: float) -> str:
    return f"{v / 1e6:,.2f}M"


def calendar_story(an: Analysis) -> str | None:
    s = an.segments[ALL]
    if not s.residuals:
        return None
    means = group_means(s.residuals, "calendar")
    hi = max(means, key=lambda g: g[1])
    diags = {d.label: d for d in s.caltest["paid"].diagonals}
    nxt = str(int(hi[0]) + 1) if hi[0].isdigit() else ""
    d_hi, d_nx = diags.get(hi[0]), diags.get(nxt)
    text = (f"Calendar {hi[0]} stands out: the all-lines paid residuals average {hi[1]:+.2f} "
            f"there, the highest calendar period")
    if d_hi and d_nx:
        text += (f"; link ratios into {hi[0]} run {d_hi.large} large to {d_hi.small} small "
                 f"against their column medians, and ratios out of it {d_nx.large} large to "
                 f"{d_nx.small} small")
    ct = s.caltest["paid"]
    verdict = "rejects" if ct.rejects else "does not reject"
    return text + (f". Mack's aggregate calendar-year test {verdict} at 5% (Z = {ct.z}, "
                   f"interval {ct.low:.1f} to {ct.high:.1f}).")


def reporting_story(an: Analysis) -> list[str]:
    out = []
    labels = an.origin_labels
    for lob in an.lines:
        share = an.segments[lob].first_share
        known = [(labels[i], v) for i, v in enumerate(share) if v is not None]
        if len(known) < 5:
            continue
        base = known[:-2]
        avg = sum(v for _, v in base) / len(base)
        recent = known[-2:]
        if all(v < avg - 0.1 for _, v in recent):
            age = an.segments[lob].tri["reported"].ages
            out.append(f"{line_label(lob)} reporting slowed: claims known at {age[0]} months "
                       f"were {_pct(avg)} of those known at {age[1]} months for "
                       f"{base[0][0]} to {base[-1][0]}, then {_pct(recent[0][1])} for "
                       f"{recent[0][0]} and {_pct(recent[1][1])} for {recent[1][0]}.")
    return out


def method_story(an: Analysis) -> list[str]:
    out = []
    last = an.origin_labels[-1]
    for lob in an.lines:
        s = an.segments[lob]
        if "incurred" not in s.bf:
            continue
        cl, bf = s.cl["incurred"].ultimate[-1], s.bf["incurred"].ultimate[-1]
        if cl and abs(bf / cl - 1) > 0.1:
            out.append(f"{line_label(lob)} accident year {last}: incurred chain-ladder gives "
                       f"{cl:,.0f}, Bornhuetter-Ferguson {bf:,.0f} ({100 * (bf / cl - 1):+.1f}%)"
                       f"; the methods disagree most where little has been reported.")
    return out


def story_lines(an: Analysis) -> list[str]:
    cal = calendar_story(an)
    return ([cal] if cal else []) + reporting_story(an) + method_story(an)


def _r(v: float | None, nd: int = 2) -> float | None:
    return None if v is None else round(v, nd)


def _rows(rows: list[list[float]], nd: int = 2) -> list[list[float | None]]:
    return [[_r(v, nd) for v in r] for r in rows]


def seg_json(an: Analysis, s: Segment) -> dict[str, Any]:
    t = s.tri["paid"]
    pol = an.policy
    out: dict[str, Any] = {"label": line_label(s.name), "origins": t.origin_labels,
                           "ages": t.ages}
    out["summary"] = {k: ({str(q): round(x, 2) for q, x in v.items()} if isinstance(v, dict)
                          else v if isinstance(v, bool) else _r(v, 6 if "cv" in k or "tail" in k
                                                               or "elr" in k else 2))
                      for k, v in seg_summary(s).items()}
    out["triangles"] = {k: _rows(tr.rows) for k, tr in s.tri.items()}
    out["factors"] = {b: {"ratios": [[_r(v, 4) for v in r] for r in e.ratios],
                          "excluded_diagonals": list(pol.excluded_diagonals),
                          "averages": {k: [_r(v, 4) for v in a] for k, a in e.averages.items()},
                          "average": pol.average, "selected": [_r(v, 4) for v in e.selected],
                          "source": e.source, "cdf": [_r(v, 4) for v in e.cdf],
                          "tail": {"method": e.tail.method, "factor": _r(e.tail.factor, 5),
                                   "a": _r(e.tail.a, 5), "b": _r(e.tail.b, 5),
                                   "r2": _r(e.tail.r2, 4), "note": e.tail.note}}
                      for b, e in s.exhibit.items()}
    proj: dict[str, Any] = {}
    for b in BASES:
        proj[b] = {}
        for key, name in METHODS:
            p = getattr(s, key).get(b)
            if p:
                proj[b][name] = {"ultimate": [_r(v) for v in p.ultimate],
                                 "unpaid": [_r(v) for v in p.unpaid], "cdf": [_r(v, 4) for v in
                                                                              p.cdf],
                                 "total_ultimate": _r(p.total_ultimate),
                                 "total_unpaid": _r(p.total_unpaid)}
    out["projections"] = proj
    out["premium"] = s.premium
    out["apriori_loss_ratio"] = [_r(v, 4) for v in s.apriori] if s.apriori else None
    out["cape_cod_elr"] = {b: _r(v, 4) for b, v in s.cc_elr.items()}
    out["mack"] = {b: {"sigma2": [_r(v, 2) for v in m.sigma2], "se": [_r(v) for v in m.se],
                       "process_se": [_r(v) for v in m.process_se],
                       "parameter_se": [_r(v) for v in m.parameter_se],
                       "total_reserve": _r(m.total_reserve), "total_se": _r(m.total_se),
                       "total_cv": _r(m.total_cv, 4)} for b, m in s.mack.items()}
    if s.boot:
        bt = s.boot
        out["bootstrap"] = {"n": bt.n, "seed": bt.seed, "phi": _r(bt.fit.phi),
                            "dof": bt.fit.dof, "mean": _r(bt.mean), "sd": _r(bt.sd),
                            "percentiles": {str(q): _r(v) for q, v in bt.percentiles().items()},
                            "origin_mean": [_r(v) for v in bt.origin_mean],
                            "origin_sd": [_r(v) for v in bt.origin_sd]}
    ct = {}
    for basis, c in s.caltest.items():
        ct[basis] = {"z": c.z, "expected": _r(c.expected, 4), "variance": _r(c.variance, 4),
                     "low": _r(c.low, 3), "high": _r(c.high, 3), "rejects": c.rejects,
                     "diagonals": [{"calendar": d.label, "small": d.small, "large": d.large,
                                    "p": _r(d.p, 4)} for d in c.diagonals]}
    out["diagnostics"] = {
        "calendar_test": ct,
        "residual_means": {k: [{"group": g, "mean": _r(m, 3), "n": n}
                               for g, m, n in group_means(s.residuals, k)]
                           for k in ("origin", "age", "calendar")},
        "large_residuals": [{"origin": p.origin, "age": p.age, "calendar": p.calendar,
                             "value": _r(p.value, 3)} for p in s.residuals
                            if abs(p.value) > pol.residual_limit],
        "actual_vs_expected": {b: [{"origin": a.origin, "from": a.age_from, "to": a.age_to,
                                    "expected": _r(a.expected), "actual": _r(a.actual),
                                    "pct": _r(a.pct, 1),
                                    "flag": material(a, pol.ave_tolerance_pct)} for a in v]
                               for b, v in s.ave.items()},
        "first_age_share": [_r(v, 4) for v in s.first_share],
        "sensitivity": None if s.sensitivity is None else {
            "diagonal": s.sensitivity.diagonal, "p": _r(s.sensitivity.p, 4),
            "unpaid": _r(s.sensitivity.unpaid),
            "unpaid_excluded": _r(s.sensitivity.unpaid_excluded)},
    }
    return out


def to_json(an: Analysis) -> str:
    counts = rule_counts(an)
    data = {
        "tool": "loss-triangle", "version": __version__, "note": NOTE,
        "policy": {"origin": an.policy.origin_name, "development": an.policy.dev_name,
                   "average": an.policy.average, "latest_n": an.policy.latest_n,
                   "tail": an.policy.tail, "bootstrap_n": an.policy.boot_n,
                   "bootstrap_seed": an.policy.boot_seed},
        "totals": totals(an), "story": story_lines(an),
        "rules": {r: {"severity": RULES[r].severity, "title": RULES[r].title, "count": n}
                  for r, n in counts.items()},
        "segments": {k: seg_json(an, s) for k, s in an.segments.items()},
        "issues": [{"file": i.file, "line": i.line, "claim_id": i.claim_id, "rule": i.rule,
                    "severity": i.severity, "field": i.field, "text": i.text}
                   for i in an.issues],
    }
    return json.dumps(data, indent=1) + "\n"


def issues_csv(an: Analysis) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["file", "line", "claim_id", "rule", "severity", "field", "text"])
    for i in an.issues:
        w.writerow([i.file, i.line, i.claim_id, i.rule, i.severity, i.field, i.text])
    return buf.getvalue()


SUMMARY_COLUMNS = ("segment", "origin", "paid", "incurred", "case_reserve", "cl_paid_ultimate",
                   "cl_incurred_ultimate", "bf_incurred_ultimate", "cape_cod_incurred_ultimate",
                   "cl_paid_unpaid", "cl_incurred_ibnr", "mack_paid_reserve", "mack_paid_se",
                   "boot_unpaid_mean",
                   "boot_unpaid_sd")


def summary_csv(an: Analysis) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(SUMMARY_COLUMNS)

    def f(v: float | None) -> str:
        return "" if v is None else f"{v:.2f}"

    for name, s in an.segments.items():
        paid, inc = s.tri["paid"].latest(), s.tri["incurred"].latest()
        bf, cc = s.bf.get("incurred"), s.cc.get("incurred")
        for i, o in enumerate([*an.origin_labels, "total"]):
            tot = o == "total"

            def pick(xs: list[float], i: int = i, tot: bool = tot) -> float:
                return sum(xs) if tot else xs[i]

            w.writerow([name, o, f(pick(paid)), f(pick(inc)), f(pick(s.case)),
                        f(pick(s.cl["paid"].ultimate)), f(pick(s.cl["incurred"].ultimate)),
                        f(pick(bf.ultimate)) if bf else "", f(pick(cc.ultimate)) if cc else "",
                        f(pick(s.cl["paid"].unpaid)), f(pick(s.cl["incurred"].unpaid)),
                        f(pick(s.mack["paid"].reserve)),
                        f(s.mack["paid"].total_se if tot else s.mack["paid"].se[i]),
                        f(s.boot.mean if tot else s.boot.origin_mean[i]) if s.boot else "",
                        f(s.boot.sd if tot else s.boot.origin_sd[i]) if s.boot else ""])
    return buf.getvalue()


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    width = [max(len(str(x)) for x in col) for col in zip(headers, *rows, strict=True)]
    fmt = "  ".join(f"{{:<{w}}}" if i == 0 else f"{{:>{w}}}" for i, w in enumerate(width))
    return [fmt.format(*headers), fmt.format(*["-" * w for w in width])] + [
        fmt.format(*r) for r in rows]


def to_text(an: Analysis) -> str:
    t = totals(an)
    pol = an.policy
    out = [f"loss-triangle {__version__}: claims reserving report", NOTE, "",
           f"Valuation {t['valuation']}; origin by {pol.origin_name}, development by "
           f"{pol.dev_name}; origins {t['first_origin']} to {t['last_origin']}.",
           f"{t['rows']:,} transaction rows, {t['counted']:,} counted on {t['claims']:,} claims; "
           f"{t['issues']} findings ({t['errors']} error, {t['warnings']} warning).",
           f"Selected factors: {avg_label(an)}; tail: {pol.tail}. Excluded diagonals: "
           f"{', '.join(pol.excluded_diagonals) or 'none'}.", ""]
    story = story_lines(an)
    if story:
        out += ["What stands out", *[f"- {x}" for x in story], ""]
    head = ["Segment", "Paid", "Incurred", "Case", "CL paid ult", "Unpaid", "CL inc ult",
            "IBNR", "BF inc ult", "Cape Cod ult", "Mack reserve", "Mack SE", "Mack CV"]
    rows = []
    for name, s in an.segments.items():
        sm = seg_summary(s)
        rows.append([line_label(name), f"{sm['paid']:,.0f}", f"{sm['incurred']:,.0f}",
                     f"{sm['case']:,.0f}", f"{sm['cl_paid_ultimate']:,.0f}",
                     f"{sm['cl_paid_unpaid']:,.0f}", f"{sm['cl_incurred_ultimate']:,.0f}",
                     f"{sm['cl_incurred_ibnr']:,.0f}",
                     f"{sm['bf_incurred_ultimate']:,.0f}" if "bf_incurred_ultimate" in sm
                     else "-",
                     f"{sm['cc_incurred_ultimate']:,.0f}" if "cc_incurred_ultimate" in sm
                     else "-", f"{sm['mack_paid_reserve']:,.0f}", f"{sm['mack_paid_se']:,.0f}",
                     _pct(sm["mack_paid_cv"]) if sm["mack_paid_cv"] else "-"])
    out += ["Summary (Mack on the paid triangle)", *_table(head, rows),
            MACK_BASIS, ""]
    head = ["Segment", "Mean", "SD", *[f"P{q}" for q in PERCENTILES]]
    rows = [[line_label(n), f"{s.boot.mean:,.0f}", f"{s.boot.sd:,.0f}",
             *[f"{v:,.0f}" for v in s.boot.percentiles().values()]]
            for n, s in an.segments.items() if s.boot]
    out += [f"ODP bootstrap of unpaid claims on the paid triangle ({pol.boot_n:,} iterations, "
            f"seed {pol.boot_seed}); IBNR = unpaid less case reserves",
            *_table(head, rows), ""]
    for name, s in an.segments.items():
        labels = s.tri["paid"].origin_labels
        out.append(f"== {line_label(name)} ==")
        e = s.exhibit["paid"]
        ages = s.tri["paid"].ages
        out.append("Paid selected factors: " + ", ".join(
            f"{ages[k]}-{ages[k + 1]} {f:.3f}" for k, f in enumerate(e.selected))
                   + f"; tail {e.tail.factor:.4f}")
        head = ["Origin", "Paid", "Incurred", "CL paid ult", "CL inc ult", "BF inc ult",
                "Mack SE"]
        rows = []
        for i, o in enumerate(labels):
            rows.append([o, f"{s.tri['paid'].latest()[i]:,.0f}",
                         f"{s.tri['incurred'].latest()[i]:,.0f}",
                         f"{s.cl['paid'].ultimate[i]:,.0f}", f"{s.cl['incurred'].ultimate[i]:,.0f}",
                         f"{s.bf['incurred'].ultimate[i]:,.0f}" if s.bf else "-",
                         f"{s.mack['paid'].se[i]:,.0f}"])
        out += _table(head, rows)
        ct = s.caltest["paid"]
        out.append(f"Calendar-year test (paid): Z = {ct.z}, expected {ct.expected:.2f}, "
                   f"interval {ct.low:.2f} to {ct.high:.2f}: "
                   f"{'calendar effect' if ct.rejects else 'no significant calendar effect'}.")
        flags = [a for a in s.ave["incurred"] if material(a, pol.ave_tolerance_pct)]
        if flags:
            out.append("Actual vs expected (incurred, latest diagonal) beyond "
                       f"{pol.ave_tolerance_pct:g}%: " + "; ".join(
                           f"{a.origin} {a.pct:+.1f}%" for a in flags if a.pct is not None))
        if s.sensitivity:
            sv = s.sensitivity
            out.append(f"Sensitivity: leaving out calendar {sv.diagonal} (p = {sv.p:.3f}) moves "
                       f"chain-ladder paid unpaid from {sv.unpaid:,.0f} to "
                       f"{sv.unpaid_excluded:,.0f}.")
        out.append("")
    counts = rule_counts(an)
    out.append("Data-quality rules")
    out += _table(["Rule", "Severity", "Count", "Title"],
                  [[r, RULES[r].severity, str(n), RULES[r].title] for r, n in counts.items()])
    return "\n".join(out) + "\n"
