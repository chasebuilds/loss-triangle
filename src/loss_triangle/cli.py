"""Command line: demo, check, report, triangle, validate, policy, rules."""

from __future__ import annotations

import argparse
import csv
import io
import sys
from dataclasses import replace
from pathlib import Path

from loss_triangle import __version__
from loss_triangle.analysis import ALL, Analysis, analyze
from loss_triangle.dates import ParseError, parse_date
from loss_triangle.demo import write_demo
from loss_triangle.html_report import to_html
from loss_triangle.loader import InputError, load
from loss_triangle.policy import POLICY_TOML, PolicyError, load_policy
from loss_triangle.reports import issues_csv, summary_csv, to_json, to_text
from loss_triangle.rules import RULES
from loss_triangle.triangle import KINDS


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="loss-triangle", description=__doc__)
    p.add_argument("--version", action="version", version=f"loss-triangle {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("claims", help="the claims transactions CSV")
        sp.add_argument("--premium", help="earned premium CSV (needed for BF and Cape Cod)")
        sp.add_argument("--policy", help="policy TOML (default: the built-in example policy)")
        sp.add_argument("--as-of", help="valuation date; later dates are LT006, YYYY-MM-DD")
        sp.add_argument("-o", "--output", help="write to this file instead of stdout")

    d = sub.add_parser("demo", help="write the synthetic inputs and every output")
    d.add_argument("folder")
    d.add_argument("--inputs-only", action="store_true")
    c = sub.add_parser("check", help="list findings as CSV, exit 1 if any error")
    common(c)
    c.add_argument("--rule", help="only this rule, such as LT004")
    r = sub.add_parser("report", help="the full report")
    common(r)
    r.add_argument("--format", choices=["text", "json", "csv", "html"], default="text")
    t = sub.add_parser("triangle", help="print one triangle as CSV")
    common(t)
    t.add_argument("--kind", choices=list(KINDS), default="paid")
    t.add_argument("--line", default=ALL, help="a line of business, or all (default)")
    t.add_argument("--incremental", action="store_true")
    sub.add_parser("validate", help="reproduce Mack (1993) on the Taylor-Ashe triangle")
    po = sub.add_parser("policy", help="print the built-in example policy")
    po.add_argument("-o", "--output")
    sub.add_parser("rules", help="list the data-quality rules")
    return p


def _emit(text: str, output: str | None) -> None:
    if output:
        Path(output).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)


def _analysis(args: argparse.Namespace) -> Analysis:
    policy = load_policy(args.policy)
    if args.as_of:
        try:
            policy = replace(policy, as_of=parse_date(args.as_of))
        except ParseError as e:
            raise PolicyError(f"--as-of: {e}") from e
    data = load(args.claims, args.premium, policy)
    if not data.txns:
        raise InputError("no transaction survived the data-quality rules")
    return analyze(data, policy)


def _triangle_csv(an: Analysis, kind: str, line: str, incremental: bool) -> str:
    if line not in an.segments:
        raise InputError(f"unknown line {line!r}; choose from {', '.join(an.segments)}")
    tri = an.segments[line].tri[kind]
    rows = tri.incremental() if incremental else tri.rows
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["origin", *tri.ages])
    for o, r in zip(tri.origin_labels, rows, strict=True):
        w.writerow([o, *[f"{v:.2f}" if kind in ("paid", "incurred") else f"{v:.0f}"
                         for v in r]])
    return buf.getvalue()


def _validate() -> int:
    from loss_triangle.reference import checks

    results = checks()
    print("Taylor-Ashe triangle, as published in Mack (1993), against this package")
    for c in results:
        print(f"{c.name:<16} published {c.published:>14,.3f}  computed {c.computed:>16,.3f}  "
              f"{'ok' if c.ok else 'MISMATCH'}")
    bad = sum(not c.ok for c in results)
    print(f"{len(results) - bad} of {len(results)} figures match within published rounding")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "demo":
            files = write_demo(args.folder, args.inputs_only)
            print(f"wrote {len(files)} files under {args.folder}")
            return 0
        if args.cmd == "policy":
            _emit(POLICY_TOML, args.output)
            return 0
        if args.cmd == "rules":
            for r in RULES.values():
                print(f"{r.id}  {r.severity:<8} {r.title}")
            return 0
        if args.cmd == "validate":
            return _validate()
        if args.cmd == "check" and args.rule and args.rule.upper() not in RULES:
            print(f"error: unknown rule {args.rule}", file=sys.stderr)
            return 2
        an = _analysis(args)
        if args.cmd == "check":
            if args.rule:
                an.issues[:] = [i for i in an.issues if i.rule == args.rule.upper()]
            _emit(issues_csv(an), args.output)
            return 1 if any(i.severity == "error" for i in an.issues) else 0
        if args.cmd == "triangle":
            _emit(_triangle_csv(an, args.kind, args.line, args.incremental), args.output)
            return 0
        out = {"html": to_html, "json": to_json, "csv": summary_csv, "text": to_text}
        _emit(out[args.format](an), args.output)
        return 0
    except (InputError, PolicyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
