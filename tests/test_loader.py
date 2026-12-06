"""Reading claims and premium, and every data-quality rule firing on exactly its row."""

from datetime import date

import pytest
from helpers import POLICY, row, rules_of, with_policy

from loss_triangle.dates import ParseError
from loss_triangle.loader import (
    InputError,
    load,
    load_text,
    parse_cents,
    parse_claims,
    parse_premium,
)
from loss_triangle.model import CLAIM_COLUMNS
from loss_triangle.rules import RULES


@pytest.mark.parametrize("text,cents", [("0", 0), ("0.00", 0), ("12.5", 1250), ("12.50", 1250),
                                        ("-3.07", -307), ("1000000.99", 100000099),
                                        (" 7 ", 700), ("-0.01", -1)])
def test_parse_cents(text, cents):
    assert parse_cents(text) == cents


@pytest.mark.parametrize("text", ["", "1.234", "1,000.00", "12O.00", "1e3", "--1", "1.",
                                  ".5", "+5", "nan", "1 000"])
def test_parse_cents_rejects(text):
    with pytest.raises(ParseError):
        parse_cents(text)


def test_clean_claim_has_no_findings():
    rows = [row(res="1000.00"), row(when="2020-05-01", paid="400.00", res="-400.00"),
            row(when="2020-07-01", paid="700.00", res="-600.00", status="closed")]
    txns, issues = parse_claims(rows, POLICY)
    assert issues == [] and len(txns) == 3
    assert sum(t.paid for t in txns) == 110000 and sum(t.reserve for t in txns) == 0


def test_rules_have_unique_ids_and_valid_severities():
    assert list(RULES) == [f"LT{n:03d}" for n in range(1, 13)]
    assert {r.severity for r in RULES.values()} == {"error", "warning"}
    assert all(r.id == k for k, r in RULES.items())


def test_lt001_duplicate_row_later_copy_ignored():
    rows = [row(res="100.00"), row(res="100.00")]
    txns, issues = parse_claims(rows, POLICY)
    assert [i.rule for i in issues] == ["LT001"] and issues[0].line == 3 and len(txns) == 1


def test_lt001_needs_every_field_equal():
    assert rules_of([row(res="100.00"), row(res="100.01")]) == []


@pytest.mark.parametrize("over,field", [({"accident_date": "2020-02-30"}, "accident_date"),
                                        ({"report_date": "x"}, "report_date"),
                                        ({"transaction_date": ""}, "transaction_date"),
                                        ({"paid_amount": "abc"}, "paid_amount"),
                                        ({"case_reserve_change": "1.234"},
                                         "case_reserve_change"),
                                        ({"status": "pending"}, "status"),
                                        ({"claim_id": " "}, "claim_id")])
def test_lt002_unreadable_values(over, field):
    _, issues = parse_claims([row(**over)], POLICY)
    assert [(i.rule, i.field) for i in issues] == [("LT002", field)]


def test_lt003_unknown_line():
    assert rules_of([row(lob="marine")]) == ["LT003"]


def test_lt004_transaction_before_accident():
    assert rules_of([row(when="2020-02-20")]) == ["LT004"]


def test_lt005_report_before_accident():
    assert rules_of([row(rep="2020-02-20")]) == ["LT005"]


@pytest.mark.parametrize("over", [{"transaction_date": "2021-01-02"},
                                  {"report_date": "2021-01-02",
                                   "transaction_date": "2021-01-03"},
                                  {"accident_date": "2021-01-02", "report_date": "2021-01-02",
                                   "transaction_date": "2021-01-02"}])
def test_lt006_future_dates_with_as_of(over):
    assert rules_of([row(**over)], with_policy(as_of=date(2020, 12, 31))) == ["LT006"]


def test_lt006_skipped_without_as_of():
    assert rules_of([row(when="2030-01-01")]) == []


def test_lt007_header_conflict_uses_first_row():
    rows = [row(res="100.00"), row(when="2020-04-01", acc="2020-03-02", paid="100.00",
                                   res="-100.00", status="closed")]
    txns, issues = parse_claims(rows, POLICY)
    assert [i.rule for i in issues] == ["LT007"] and issues[0].field == "accident_date"
    assert len(txns) == 2 and txns[1].accident == date(2020, 3, 1)


@pytest.mark.parametrize("over,field", [({"lob": "property"}, "line_of_business"),
                                        ({"rep": "2020-03-11"}, "report_date")])
def test_lt007_names_the_field(over, field):
    rows = [row(res="100.00"), row(when="2020-04-01", res="-100.00", status="closed", **over)]
    assert [(i.rule, i.field) for i in parse_claims(rows, POLICY)[1]] == [("LT007", field)]


def test_lt008_incurred_below_zero_fires_once():
    rows = [row(res="200.00"), row(when="2020-04-01", res="-200.00", status="closed"),
            row(when="2020-05-01", paid="-50.00", status="closed"),
            row(when="2020-06-01", paid="-10.00", status="closed")]
    assert rules_of(rows) == ["LT008"]


def test_lt009_case_reserve_below_zero():
    rows = [row(res="300.00"), row(when="2020-04-01", paid="100.00", res="-400.00"),
            row(when="2020-05-01", res="100.00", status="closed")]
    assert rules_of(rows) == ["LT009"]


def test_lt010_closed_with_reserve_left():
    rows = [row(res="500.00"), row(when="2020-04-01", paid="300.00", res="-300.00",
                                   status="closed")]
    assert rules_of(rows) == ["LT010"]


def test_lt011_transaction_before_report():
    rows = [row(rep="2020-03-20", when="2020-03-05", res="100.00"),
            row(rep="2020-03-20", when="2020-04-01", paid="100.00", res="-100.00",
                status="closed")]
    assert rules_of(rows) == ["LT011"]


def test_lt012_reopened_while_open():
    rows = [row(res="100.00"), row(when="2020-04-01", res="50.00", status="reopened"),
            row(when="2020-05-01", paid="150.00", res="-150.00", status="closed")]
    assert rules_of(rows) == ["LT012"]


def test_lt012_proper_reopen_is_clean():
    rows = [row(res="100.00"), row(when="2020-04-01", paid="100.00", res="-100.00",
                                   status="closed"),
            row(when="2020-06-01", res="80.00", status="reopened"),
            row(when="2020-07-01", res="10.00", status="reopened"),
            row(when="2020-08-01", paid="90.00", res="-90.00", status="closed")]
    assert rules_of(rows) == []


def test_state_rules_follow_transaction_date_not_file_order():
    rows = [row(when="2020-04-01", paid="100.00", res="-100.00", status="closed"),
            row(res="100.00")]
    assert rules_of(rows) == []


def test_error_rows_do_not_feed_state():
    rows = [row(res="100.00"), row(when="2020-04-01", res="-900.00", lob="marine"),
            row(when="2020-05-01", paid="100.00", res="-100.00", status="closed")]
    assert rules_of(rows) == ["LT003"]


def test_one_finding_per_row_first_rule_wins():
    # A duplicate of an unknown-line row is reported as the line problem first, then LT001.
    rows = [row(lob="marine"), row(lob="marine")]
    assert rules_of(rows) == ["LT003", "LT001"]
    # Bad status beats everything after it.
    assert rules_of([row(status="x", lob="marine")]) == ["LT002"]


def test_issues_are_sorted_by_line():
    rows = [row(res="100.00"), row(lob="marine"), row(when="2020-04-01", paid="100.00",
                                                      res="-50.00", status="closed")]
    lines = [i.line for i in parse_claims(rows, POLICY)[1]]
    assert lines == sorted(lines)


def _csv(rows):
    head = ",".join(CLAIM_COLUMNS)
    return head + "\n" + "".join(",".join(r[c] for c in CLAIM_COLUMNS) + "\n" for r in rows)


def test_load_text_and_valuation():
    ds = load_text(_csv([row(res="5.00"), row(when="2020-06-30", res="1.00")]), None, POLICY)
    assert ds.rows == 2 and ds.claims == 1 and ds.valuation == date(2020, 6, 30)
    assert not ds.has_premium


def test_valuation_is_as_of_when_set():
    ds = load_text(_csv([row()]), None, with_policy(as_of=date(2020, 12, 31)))
    assert ds.valuation == date(2020, 12, 31)


def test_missing_column():
    with pytest.raises(InputError, match="missing column status"):
        load_text("claim_id,line_of_business,accident_date,report_date,transaction_date,"
                  "paid_amount,case_reserve_change\n", None, POLICY)


def test_load_reads_files_with_bom(tmp_path):
    f = tmp_path / "c.csv"
    f.write_bytes(b"\xef\xbb\xbf" + _csv([row()]).encode())
    assert load(f, None, POLICY).rows == 1


def test_load_missing_and_binary(tmp_path):
    with pytest.raises(InputError, match="cannot read"):
        load(tmp_path / "none.csv", None, POLICY)
    bad = tmp_path / "b.csv"
    bad.write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(InputError, match="UTF-8"):
        load(bad, None, POLICY)


PREM = [{"line_of_business": "auto_liability", "origin": "2020", "earned_premium": "1000"}]


def test_parse_premium():
    assert parse_premium(PREM, POLICY) == {("auto_liability", 2020 * 12): 1000.0}


@pytest.mark.parametrize("over,msg", [({"line_of_business": "marine"}, "unknown line"),
                                      ({"origin": "2020Q1"}, "not a year"),
                                      ({"earned_premium": "abc"}, "not a number"),
                                      ({"earned_premium": "0"}, "above zero"),
                                      ({"earned_premium": "-5"}, "above zero"),
                                      ({"earned_premium": "inf"}, "above zero"),
                                      ({"earned_premium": "nan"}, "above zero")])
def test_parse_premium_rejects(over, msg):
    with pytest.raises(InputError, match=msg):
        parse_premium([{**PREM[0], **over}], POLICY)


def test_parse_premium_rejects_repeats():
    with pytest.raises(InputError, match="repeated"):
        parse_premium(PREM * 2, POLICY)


def test_load_text_with_premium():
    prem = "line_of_business,origin,earned_premium\nauto_liability,2020,500\n"
    ds = load_text(_csv([row()]), prem, POLICY)
    assert ds.has_premium and ds.premium[("auto_liability", 2020 * 12)] == 500.0
