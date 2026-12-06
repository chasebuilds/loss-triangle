"""The policy file: periods, factor averaging, tail, a-priori loss ratios, bootstrap, limits.

Every number in the built-in policy is an illustrative example for the synthetic demo, not a
benchmark and not a recommendation. Set them for your own book.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from loss_triangle.dates import ParseError, parse_date, parse_period

POLICY_TOML = """\
# loss-triangle policy. Every value here is an illustrative example for the synthetic demo,
# not a benchmark and not a recommendation: set them for your own book.

[triangle]
origin = "year"            # origin (accident) period: "year" or "quarter"
development = "year"       # development period: "year" or "quarter" (not longer than origin)
as_of = "2025-12-31"       # valuation date; later dates are flagged LT006 and left out
lines = ["auto_liability", "general_liability", "property"]

[factors]
# Average used for the selected age-to-age factors: "volume", "simple", "volume_latest",
# "simple_latest" or "medial_latest" (latest n, highest and lowest left out).
average = "volume"
latest_n = 5
# Calendar periods whose link ratios are left out of every average, such as ["2023"].
excluded_diagonals = []
# Tail: "none", "value" (use tail_value) or "exponential" (fit ln(f - 1) against age).
tail = "exponential"
tail_value = 1.0
tail_fit_from = 24         # first age in months whose factor feeds the exponential fit

# User picks: a selected factor for an age-to-age step overrides the average, such as
# "12-24" = 1.85. Keys are the from and to ages in months.
[factors.selected]

[apriori]
# A-priori loss ratios for Bornhuetter-Ferguson, per line of business.
auto_liability = 0.72
general_liability = 0.66
property = 0.58

[bootstrap]
n = 1000                   # ODP bootstrap iterations per line
seed = 20251231

[diagnostics]
ave_tolerance_pct = 10.0   # actual vs expected on the latest diagonal: flag beyond this
residual_limit = 3.0       # standardized Pearson residuals beyond this are listed
"""

AVERAGES = ("volume", "simple", "volume_latest", "simple_latest", "medial_latest")
TAILS = ("none", "value", "exponential")
GRAINS = {"year": 12, "quarter": 3}


class PolicyError(ValueError):
    """A policy file that cannot be used."""


@dataclass(frozen=True)
class Policy:
    origin_grain: int = 12
    dev_grain: int = 12
    as_of: date | None = None
    lines: tuple[str, ...] = ()
    average: str = "volume"
    latest_n: int = 5
    excluded_diagonals: tuple[str, ...] = ()
    selected: dict[tuple[int, int], float] = field(default_factory=dict)
    tail: str = "none"
    tail_value: float = 1.0
    tail_fit_from: int = 24
    apriori: dict[str, float] = field(default_factory=dict)
    boot_n: int = 1000
    boot_seed: int = 1
    ave_tolerance_pct: float = 10.0
    residual_limit: float = 3.0

    @property
    def origin_name(self) -> str:
        return "year" if self.origin_grain == 12 else "quarter"

    @property
    def dev_name(self) -> str:
        return "year" if self.dev_grain == 12 else "quarter"


def _table(data: dict[str, Any], key: str) -> dict[str, Any]:
    v = data.get(key, {})
    if not isinstance(v, dict):
        raise PolicyError(f"[{key}] must be a table")
    return v


def _num(t: dict[str, Any], key: str, where: str, lo: float, hi: float, default: float) -> float:
    v = t.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int | float):
        raise PolicyError(f"{where}.{key} must be a number")
    if not lo <= v <= hi:
        raise PolicyError(f"{where}.{key} must be between {lo:g} and {hi:g}")
    return float(v)


def _int(t: dict[str, Any], key: str, where: str, lo: int, hi: int, default: int) -> int:
    v = t.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int):
        raise PolicyError(f"{where}.{key} must be a whole number")
    if not lo <= v <= hi:
        raise PolicyError(f"{where}.{key} must be between {lo} and {hi}")
    return v


def _choice(t: dict[str, Any], key: str, where: str, options: tuple[str, ...],
            default: str) -> str:
    v = t.get(key, default)
    if v not in options:
        raise PolicyError(f"{where}.{key} must be one of {', '.join(options)}")
    return str(v)


def _step(key: str) -> tuple[int, int]:
    parts = key.split("-")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise PolicyError(f"factors.selected key {key!r} must look like 12-24")
    a, b = int(parts[0]), int(parts[1])
    if not 0 < a < b:
        raise PolicyError(f"factors.selected key {key!r}: ages must rise")
    return a, b


def parse_policy(text: str) -> Policy:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise PolicyError(f"policy is not valid TOML: {e}") from e
    tri, fac, apr = _table(data, "triangle"), _table(data, "factors"), _table(data, "apriori")
    boot, diag = _table(data, "bootstrap"), _table(data, "diagnostics")
    unknown = set(data) - {"triangle", "factors", "apriori", "bootstrap", "diagnostics"}
    if unknown:
        raise PolicyError(f"unknown policy section: {sorted(unknown)[0]}")
    og = GRAINS[_choice(tri, "origin", "triangle", tuple(GRAINS), "year")]
    dg = GRAINS[_choice(tri, "development", "triangle", tuple(GRAINS), "year")]
    if dg > og:
        raise PolicyError("triangle.development cannot be longer than triangle.origin")
    as_of = None
    if "as_of" in tri:
        raw = tri["as_of"]
        if isinstance(raw, date):
            as_of = raw
        elif isinstance(raw, str):
            try:
                as_of = parse_date(raw)
            except ParseError as e:
                raise PolicyError(f"triangle.as_of: {e}") from e
        else:
            raise PolicyError("triangle.as_of must be a YYYY-MM-DD string")
    lines = tri.get("lines", [])
    if not isinstance(lines, list) or not lines or not all(
            isinstance(x, str) and x.strip() for x in lines):
        raise PolicyError("triangle.lines must be a non-empty list of names")
    if len(set(lines)) != len(lines):
        raise PolicyError("triangle.lines has a repeated name")
    excl = fac.get("excluded_diagonals", [])
    if not isinstance(excl, list) or not all(isinstance(x, str) for x in excl):
        raise PolicyError("factors.excluded_diagonals must be a list of period labels")
    for x in excl:
        try:
            parse_period(x, dg)
        except ParseError as e:
            raise PolicyError(f"factors.excluded_diagonals: {e}") from e
    sel_raw = fac.get("selected", {})
    if not isinstance(sel_raw, dict):
        raise PolicyError("[factors.selected] must be a table")
    selected: dict[tuple[int, int], float] = {}
    for k in sel_raw:
        step = _step(k)
        if step[1] - step[0] != dg or step[0] % dg:
            raise PolicyError(f"factors.selected key {k!r} is not one development step")
        selected[step] = _num(sel_raw, k, "factors.selected", 0.5, 100.0, 1.0)
    apriori: dict[str, float] = {}
    for k in apr:
        if k not in lines:
            raise PolicyError(f"apriori.{k} is not a line in triangle.lines")
        apriori[k] = _num(apr, k, "apriori", 0.01, 5.0, 1.0)
    return Policy(
        origin_grain=og, dev_grain=dg, as_of=as_of, lines=tuple(lines),
        average=_choice(fac, "average", "factors", AVERAGES, "volume"),
        latest_n=_int(fac, "latest_n", "factors", 2, 100, 5),
        excluded_diagonals=tuple(excl), selected=selected,
        tail=_choice(fac, "tail", "factors", TAILS, "none"),
        tail_value=_num(fac, "tail_value", "factors", 1.0, 10.0, 1.0),
        tail_fit_from=_int(fac, "tail_fit_from", "factors", 1, 1200, 24),
        apriori=apriori,
        boot_n=_int(boot, "n", "bootstrap", 10, 100_000, 1000),
        boot_seed=_int(boot, "seed", "bootstrap", 0, 2**63 - 1, 1),
        ave_tolerance_pct=_num(diag, "ave_tolerance_pct", "diagnostics", 0.0, 1000.0, 10.0),
        residual_limit=_num(diag, "residual_limit", "diagnostics", 0.5, 100.0, 3.0),
    )


def default_policy() -> Policy:
    return parse_policy(POLICY_TOML)


def load_policy(path: str | Path | None) -> Policy:
    if path is None:
        return default_policy()
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise PolicyError(f"cannot read policy {path}: {e.strerror}") from e
    return parse_policy(text)


def line_label(key: str) -> str:
    return key.replace("_", " ").capitalize() if key != "all" else "All lines"
