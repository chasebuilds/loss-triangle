# loss-triangle

[![ci](https://github.com/chasebuilds/loss-triangle/actions/workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/loss-triangle/actions) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![license MIT](https://img.shields.io/badge/license-MIT-green)

Claims reserving on synthetic claims data, modeled on standard reserving methods. It reads a
claims transaction file (payments, case reserve changes and status by claim), an optional earned
premium file and a policy file, and builds paid and incurred development triangles, cumulative
and incremental, plus reported and closed claim count triangles. On those it runs chain-ladder
with an age-to-age factor exhibit (volume-weighted, simple, latest-n and medial averages, user
picks and excluded diagonals), a tail factor (none, a user value, or an exponential decay fit
that is shown), Bornhuetter-Ferguson, Cape Cod, Mack standard errors and an over-dispersed
Poisson bootstrap with percentiles of the unpaid and IBNR distribution. Diagnostics cover
residuals by origin, development and calendar period, Mack's calendar-year test, actual against
expected on the latest diagonal, paid against incurred, and twelve data-quality rules `LT001`
to `LT012`. The output is text, JSON, CSV, and a single-file HTML report with inline SVG, tabs,
triangle heatmaps and light and dark themes.

**Who it's for:** reserving and pricing analysts, actuarial students and insurance data teams who
have a claims transaction extract and want to see the triangles, what each standard method gives,
how uncertain the answer is and which rows cannot be trusted, in one place and from code they can
read.

**All data in this repository is synthetic.** The demo comes from a seeded generator in the repo.
It describes no real insurer, policyholder or claim: claim ids are invented (`AL1600001` and so
on), the three lines of business are generic, and there are no names, policy numbers or other
personal columns. The one exception is the validation triangle, the public Taylor and Ashe
(1983) data, used only to check the methods against published results.

**Not an actuarial opinion, and not a reserve recommendation.** The report shows what each method
gives on the data; choosing a reserve is a judgment it does not make. The a-priori loss ratios,
tail settings and every other value in `policy.toml` are illustrative examples for the demo, not
benchmarks: set them for your own book.

![Overview of the loss-triangle report, light theme](docs/overview-light.png)

![Bootstrap distribution and Mack standard errors, dark theme](docs/variability-dark.png)

[Live example report](https://chasebuilds.github.io/loss-triangle/example-report.html) (the committed demo, rendered from synthetic data).

## What it answers

Numbers below are from the committed synthetic demo (`examples/demo/`, three lines of business, accident years 2016 to 2025, valued 2025-12-31).

- How clean is the feed? 31,853 transaction rows leave 31,836 counted on 10,056 claims; 30 findings (17 error, 13 warning). Every rule fires exactly the number of times the generator planted it, and nothing else fires.
- What is still unpaid? Across all lines, 104,533,655 is paid and 16,012,417 sits in case reserves. Paid chain-ladder puts unpaid at 19,033,825; incurred chain-ladder puts IBNR at 4,341,667. Mack's model (volume-weighted factors, no tail, as Mack published it) puts the paid reserve at 18,896,447, the whole gap is the tail factor; its standard error on the paid triangle is 1,428,964 (CV 7.6%).
- How uncertain is it? The ODP bootstrap (1,000 iterations, seeded) gives unpaid of 19,035,402 at the median, 19,986,106 at P75, 21,386,998 at P95 and 22,742,346 at P99; less case reserves, IBNR of 3,022,985 at the median and 5,374,581 at P95.
- What changed, and when? This is the planted story. Every payment in calendar 2023 is 25% larger than it would have been. The all-lines paid residuals average +0.96 in calendar 2023, the highest of any calendar period, and link ratios out of 2023 run 0 large to 8 small against their column medians. Mack's aggregate calendar-year test does not reject at 5% (Z = 11, interval 9.0 to 16.5): a one-year spike is easy to see in the residuals and easy to miss in the aggregate test.
- Did reporting slow down? General liability reporting slowed: claims known at 12 months were 79.1% of those known at 24 months for 2016 to 2022, then 55.0% for 2023 and 53.0% for 2024.
- Which method should I trust where? General liability accident year 2025: incurred chain-ladder gives 4,119,720, Bornhuetter-Ferguson 4,868,442 and Cape Cod 4,889,525. The generator's answer key (`true_ultimate.csv`, which the methods never see) says 6,088,195: chain-ladder is 32% short because the slowdown leaves too little reported to develop, and BF, which leans on premium, is closer. On general liability as a whole, paid chain-ladder's unpaid (8,710,454) is less than the case reserves already posted (9,843,851), so its implied IBNR is negative at the median; the paid and incurred views disagree, and the answer key (46,874,122) sits above both.
- Do the lines add up? The all-lines triangle, projected on its own factors, gives unpaid of 19,033,825; the three lines projected separately give 17,241,681. The mix shifts toward general liability, which develops more slowly, so the pooled factors are not the same as the line factors.
- Is the tail material? The exponential fit on the all-lines paid factors from 24 months gives a tail of 1.0011.

- Validation: the methods reproduce the chain-ladder factors, reserves and standard errors that
  Mack (1993) published for the Taylor and Ashe triangle: 31 of 31 figures match within the
  published rounding (`loss-triangle validate`), including the total reserve of 18,680,856 and
  its standard error of 2,447,095.
- Stdlib only at runtime (Python 3.11+). No dependencies. Typed, ruff clean.
- 1,000+ tests (the suite collects at least 1,000), ruff clean. The count overstates the number
  of distinct behaviors tested. Honest breakdown: about 350 are repo hygiene, mostly one check
  repeated per file (no em dash, LF endings, typed, stdlib only, URL allowlist); about 210 are
  invariants repeated for each demo segment and origin; about 20 repeat a check per committed
  example file (same bytes as a fresh run, LF endings); 31 are the published validation figures;
  about 70 check that README claims match the demo output. The remaining 400 or so are unit and
  end-to-end tests of the loader and every rule, the triangles, each averaging method,
  the tail fit, BF and Cape Cod, Mack, the bootstrap, the diagnostics, the outputs and the CLI.
- Everything is deterministic: the generator and the bootstrap each use their own seeded
  `random.Random(int)`, and every check is plain code. The fitted tail is rounded to six decimals
  and each bootstrap process draw to whole cents, so the committed outputs do not hinge on
  last-bit differences between platforms' math libraries; CI regenerates them on Linux and
  Windows.
- Related: [wrvu-prod](https://github.com/chasebuilds/wrvu-prod), physician productivity,
  [lab-tat](https://github.com/chasebuilds/lab-tat), lab turnaround times, and
  [case-mix](https://github.com/chasebuilds/case-mix), case mix index, built the same way.

## Quickstart

```text
pip install -e ".[dev]"
loss-triangle demo examples/demo
loss-triangle validate
loss-triangle check examples/demo/claims.csv
loss-triangle check examples/demo/claims.csv --rule LT010
loss-triangle report examples/demo/claims.csv --premium examples/demo/earned_premium.csv
loss-triangle report examples/demo/claims.csv --premium examples/demo/earned_premium.csv --format html -o report.html
loss-triangle report examples/demo/claims.csv --premium examples/demo/earned_premium.csv --format json
loss-triangle report examples/demo/claims.csv --format csv
loss-triangle triangle examples/demo/claims.csv --kind incurred --line general_liability --incremental
loss-triangle policy -o my-policy.toml
loss-triangle report claims.csv --premium earned_premium.csv --policy my-policy.toml --as-of 2026-06-30
loss-triangle rules
```

`check` exits 1 when any error-level finding exists. `--as-of` sets the valuation date: later
dates are flagged `LT006` and left out. Without it the policy value is used (the example policy
says 2025-12-31, the demo's valuation), and with neither the latest transaction date is used and
`LT006` is skipped. Without `--premium`, Bornhuetter-Ferguson and Cape Cod are not run.

## Input

`claims.csv`, one row per claim transaction: `claim_id, line_of_business, accident_date,
report_date, transaction_date, paid_amount, case_reserve_change, status`. Amounts are
currency with at most two decimals and may be negative (a recovery, a reserve takedown). Status
is the claim's status after the transaction: `open`, `closed` or `reopened`.

`earned_premium.csv` (optional): `line_of_business, origin, earned_premium`, one row per line
and origin period (`2024`, or `2024Q3` for quarterly origins). A bad row here stops the run,
since it is reference data.

`policy.toml` (`loss-triangle policy` prints it): origin and development period (`year` or
`quarter`), the valuation date, the lines of business, the factor average (`volume`,
`simple`, `volume_latest`, `simple_latest`, `medial_latest`) and `latest_n`, excluded
diagonals, user-selected factors such as `"12-24" = 1.85`, the tail method, a-priori loss
ratios for BF, bootstrap `n` and `seed`, and diagnostic limits. Dates are `YYYY-MM-DD`.

## Definitions

| Term | Meaning |
| --- | --- |
| origin period | the accident year (or quarter) of the claim's accident date |
| age | months from the start of the origin period to the end of a development period; a cell holds everything dated on or before that end and the valuation date |
| incurred | cumulative paid plus the case reserve (the running sum of case reserve changes) |
| link ratio | C(i, k+1) / C(i, k) for origin i from age k to the next age |
| volume-weighted | sum of C(i, k+1) over sum of C(i, k) for the origins that reached age k+1; latest-n uses the n most recent of them |
| medial | the simple average of the latest n link ratios with the highest and lowest left out |
| excluded diagonal | a calendar period whose link ratios are left out of every average |
| tail factor | development beyond the last age; the exponential fit regresses ln(f - 1) on the step for factors from tail_fit_from and multiplies the fitted factors beyond the last age until they fall below 1.000001; the product is rounded to six decimals |
| CDF | the product of the selected factors from an age to the last, times the tail |
| chain-ladder | ultimate = latest x CDF |
| Bornhuetter-Ferguson | ultimate = latest + premium x a-priori loss ratio x (1 - 1 / CDF) |
| Cape Cod | BF with the loss ratio taken from the data: sum of latest over sum of premium / CDF (used-up premium) |
| unpaid, IBNR | unpaid = ultimate less paid to date; IBNR = ultimate less incurred to date, or unpaid less case reserves |
| Mack standard error | Mack (1993) on volume-weighted chain-ladder, no tail and no exclusions; the last sigma squared, from one ratio, uses Mack's extrapolation. Its reserve can differ from chain-ladder unpaid, which uses the selected factors and tail; every report shows both. CV (SE over reserve) is shown only where the reserve is above 0.5% of the latest amount |
| ODP bootstrap | Pearson residuals of the paid triangle under the chain-ladder fit, scaled by the degrees-of-freedom factor, resampled into pseudo triangles that are refit, with gamma process variance (mean m, variance phi x m); cells whose residual is zero by construction stay out of the pool; each process draw is rounded to whole cents so sums and percentiles do not hinge on last-bit differences between platforms' math libraries |
| percentile | linear interpolation between order statistics (R type 7, Excel PERCENTILE.INC) |
| residual | standardized Pearson residual: scaled residual / sqrt(phi) |
| calendar-year test | Mack (1994): link ratios above their column median are large, below are small; Z = sum of min(small, large) per diagonal, tested against its mean and variance at 5%; each diagonal also gets an exact two-sided binomial p |
| actual vs expected | development in the latest calendar period against what factors selected one period earlier expected; flagged beyond ave_tolerance_pct of expected and 0.5% of the prior amount |

The all-lines segment is its own triangle with its own factors, not the sum of the line results.
The bootstrap runs per segment with its own seed (the policy seed plus the segment's position),
so its spread for all lines is that of the pooled triangle. Every number in the policy TOML is
an illustrative example; set averages, tails, loss ratios and limits for your own book.

Each transaction row gets at most one finding, the first that applies, so a count of findings is
a count of bad rows. Error rows are left out of every triangle; warning rows stay in.

## Rules

| Rule | Severity | What it flags |
| --- | --- | --- |
| LT001 | error | Duplicate transaction row (the later copy is ignored) |
| LT002 | error | Unreadable or impossible value: date, amount, status or blank claim id |
| LT003 | error | Line of business not in the policy list |
| LT004 | error | Transaction dated before the accident date |
| LT005 | error | Report date before the accident date |
| LT006 | error | Accident, report or transaction date after the as-of date |
| LT007 | warning | Claim header differs from the claim's first row (first row wins) |
| LT008 | warning | Transaction takes cumulative incurred below zero |
| LT009 | warning | Transaction takes the case reserve below zero |
| LT010 | warning | Claim closed with case reserve left open |
| LT011 | warning | Transaction dated before the report date |
| LT012 | warning | Claim marked reopened without having been closed |

## Validation

`src/loss_triangle/reference.py` holds the Taylor and Ashe triangle, a public 10 x 10 dataset of
cumulative claims widely reproduced in the reserving literature, and the figures Mack published
for it. `tests/test_validation.py` checks every one: the nine volume-weighted factors to three
decimals, the ten reserves and the ten standard errors to the unit, and the totals. On the same
triangle it also checks that the bootstrap mean lands within 3% of the chain-ladder reserve and
its spread within the same order as Mack's; those two are consistency checks, not published
figures.

- G. C. Taylor and F. R. Ashe (1983), "Second moments of estimates of outstanding claims",
  Journal of Econometrics 23(1), 37-61.
- T. Mack (1993), "Distribution-free calculation of the standard error of chain ladder reserve
  estimates", ASTIN Bulletin 23(2), 213-225.
- T. Mack (1994), "Measuring the variability of chain ladder reserve estimates", Casualty
  Actuarial Society Forum, Spring 1994 (the calendar-year test; its mean and variance formulas
  are checked against exact enumeration in the tests).
- P. D. England and R. J. Verrall (2002), "Stochastic claims reserving in general insurance",
  British Actuarial Journal 8(3) (the ODP bootstrap the implementation is modeled on).

## Scope

This is a reserving sketch built from the standard published methods. It is modeled on standard
reserving methods, but it is not an actuarial opinion, not a reserve recommendation and not a
statement of adequacy. It has no premium or exposure trending, no Berquist-Sherman adjustments,
no inverse power or curve-fit tails beyond the exponential, and no correlation between lines in
the bootstrap. Do not book reserves from its numbers.

## Development

```text
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # on Windows: .venv\Scripts\pip
ruff check .
python -m pytest
```

The demo is regenerated byte for byte by `loss-triangle demo examples/demo`; a test compares it
with the committed files, and `docs/example-report.html` is the same file as
`examples/demo/out/report.html` (copy it after regenerating).
