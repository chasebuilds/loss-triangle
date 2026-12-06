"""The policy file parses, validates and rejects bad values with a clear message."""

import pytest

from loss_triangle.policy import (
    AVERAGES,
    POLICY_TOML,
    PolicyError,
    default_policy,
    line_label,
    load_policy,
    parse_policy,
)

BASE = POLICY_TOML


def edit(old, new):
    assert old in BASE, old
    return parse_policy(BASE.replace(old, new, 1))


def test_default_policy_values():
    p = default_policy()
    assert p.origin_grain == 12 and p.dev_grain == 12
    assert p.as_of is not None and p.as_of.isoformat() == "2025-12-31"
    assert p.lines == ("auto_liability", "general_liability", "property")
    assert p.average == "volume" and p.latest_n == 5 and p.tail == "exponential"
    assert p.apriori == {"auto_liability": 0.72, "general_liability": 0.66, "property": 0.58}
    assert p.boot_n == 1000 and p.boot_seed == 20251231
    assert p.selected == {} and p.excluded_diagonals == ()


def test_policy_text_says_illustrative():
    assert "illustrative example" in POLICY_TOML and "not a benchmark" in POLICY_TOML


@pytest.mark.parametrize("avg", AVERAGES)
def test_every_average_is_accepted(avg):
    assert edit('average = "volume"', f'average = "{avg}"').average == avg


def test_quarter_grains():
    p = parse_policy(BASE.replace('origin = "year"', 'origin = "quarter"').replace(
        'development = "year"', 'development = "quarter"'))
    assert p.dev_grain == 3 and p.origin_name == "quarter" and p.dev_name == "quarter"


def test_year_origin_quarter_development():
    p = edit('development = "year"', 'development = "quarter"')
    assert p.origin_grain == 12 and p.dev_grain == 3


def test_user_selected_factor():
    p = edit("[factors.selected]", '[factors.selected]\n"12-24" = 1.85\n"24-36" = 1.2')
    assert p.selected == {(12, 24): 1.85, (24, 36): 1.2}


def test_excluded_diagonals():
    assert edit("excluded_diagonals = []", 'excluded_diagonals = ["2023", "2020"]'
                ).excluded_diagonals == ("2023", "2020")


def test_as_of_may_be_a_toml_date_or_missing():
    assert edit('as_of = "2025-12-31"', "as_of = 2025-06-30").as_of.isoformat() == "2025-06-30"
    assert edit('as_of = "2025-12-31"', "").as_of is None


BAD = [
    ('origin = "year"', 'origin = "month"', "triangle.origin"),
    ('development = "year"', 'development = "week"', "triangle.development"),
    ('origin = "year"', 'origin = "quarter"', "cannot be longer"),
    ('as_of = "2025-12-31"', 'as_of = "2025-02-30"', "triangle.as_of"),
    ('as_of = "2025-12-31"', "as_of = 20251231", "triangle.as_of"),
    ('lines = ["auto_liability", "general_liability", "property"]', "lines = []",
     "triangle.lines"),
    ('lines = ["auto_liability", "general_liability", "property"]',
     'lines = ["a", "a"]', "repeated"),
    ('average = "volume"', 'average = "mean"', "factors.average"),
    ("latest_n = 5", "latest_n = 1", "factors.latest_n"),
    ("latest_n = 5", "latest_n = 2.5", "whole number"),
    ("latest_n = 5", "latest_n = true", "whole number"),
    ("excluded_diagonals = []", 'excluded_diagonals = ["2023Q1"]', "excluded_diagonals"),
    ("excluded_diagonals = []", "excluded_diagonals = [2023]", "excluded_diagonals"),
    ('tail = "exponential"', 'tail = "inverse_power"', "factors.tail"),
    ("tail_value = 1.0", "tail_value = 0.9", "factors.tail_value"),
    ("tail_fit_from = 24", "tail_fit_from = 0", "factors.tail_fit_from"),
    ("[factors.selected]", '[factors.selected]\n"12-36" = 1.5', "one development step"),
    ("[factors.selected]", '[factors.selected]\n"24-12" = 1.5', "ages must rise"),
    ("[factors.selected]", '[factors.selected]\n"a-b" = 1.5', "look like"),
    ("[factors.selected]", '[factors.selected]\n"12-24" = 0.1', "factors.selected"),
    ("[factors.selected]", '[factors.selected]\n"12-24" = "x"', "must be a number"),
    ("property = 0.58", "marine = 0.5", "not a line"),
    ("property = 0.58", "property = 0", "apriori.property"),
    ("n = 1000", "n = 5", "bootstrap.n"),
    ("seed = 20251231", "seed = -1", "bootstrap.seed"),
    ("ave_tolerance_pct = 10.0", "ave_tolerance_pct = -1", "ave_tolerance_pct"),
    ("residual_limit = 3.0", "residual_limit = 0.1", "residual_limit"),
]


@pytest.mark.parametrize("old,new,msg", BAD, ids=[b[2] + str(i) for i, b in enumerate(BAD)])
def test_bad_values_are_rejected(old, new, msg):
    with pytest.raises(PolicyError, match=msg):
        edit(old, new)


def test_unknown_section_and_bad_toml():
    with pytest.raises(PolicyError, match="unknown policy section"):
        parse_policy(BASE + "\n[extra]\nx = 1\n")
    with pytest.raises(PolicyError, match="not valid TOML"):
        parse_policy("[triangle\n")
    with pytest.raises(PolicyError, match="must be a table"):
        parse_policy('triangle = "x"\n')


def test_load_policy_none_and_missing(tmp_path):
    assert load_policy(None) == default_policy()
    with pytest.raises(PolicyError, match="cannot read"):
        load_policy(tmp_path / "nope.toml")
    f = tmp_path / "p.toml"
    f.write_text(BASE, encoding="utf-8")
    assert load_policy(f) == default_policy()


@pytest.mark.parametrize("key,label", [("auto_liability", "Auto liability"),
                                       ("property", "Property"), ("all", "All lines")])
def test_line_label(key, label):
    assert line_label(key) == label
