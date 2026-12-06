"""The HTML report: one self-contained file with every tab and segment."""

import re

import pytest
from helpers import run
from test_analysis import BOOK, PREMIUM

from loss_triangle.html_report import TABS, TRI_VIEWS, fmt_axis, histogram, ticks, to_html

AN = run(BOOK, premium=PREMIUM)
HTML = to_html(AN)


def test_document_shape():
    assert HTML.startswith("<!doctype html>") and HTML.endswith("</html>\n")
    assert "<title>loss-triangle report</title>" in HTML and 'lang="en"' in HTML


@pytest.mark.parametrize("tab", [k for k, _ in TABS])
def test_every_tab_has_a_section(tab):
    assert f'<section id="{tab}"' in HTML and f'href="#{tab}"' in HTML


@pytest.mark.parametrize("seg", ["auto_liability", "property", "all"])
def test_every_segment_has_panels_and_a_button(seg):
    assert f'data-s="{seg}"' in HTML
    assert HTML.count(f'class="segp" data-s="{seg}"') == 5


@pytest.mark.parametrize("view", [k for k, _ in TRI_VIEWS])
def test_every_triangle_view(view):
    assert HTML.count(f'data-t="{view}"') == 1 + 3


def test_no_external_resources():
    assert "<script src" not in HTML and "<link" not in HTML and "@import" not in HTML
    urls = set(re.findall(r"https?://[^\s\"'<>)]+", HTML))
    assert urls <= {"http://www.w3.org/2000/svg"}


def test_light_and_dark_themes():
    assert "prefers-color-scheme:dark" in HTML and ":root[data-theme=dark]" in HTML
    assert 'id="theme"' in HTML


def test_inline_svg_charts():
    assert HTML.count("<svg") >= 3 * 5
    assert 'aria-label="Distribution of bootstrap unpaid"' in HTML
    assert 'aria-label="Ultimate by method and origin"' in HTML


def test_disclaimer_shown_twice():
    assert HTML.count("not a reserve recommendation") >= 2


def test_values_are_escaped():
    a = run(BOOK + [{"claim_id": "<b>x</b>", "line_of_business": "marine",
                     "accident_date": "2020-01-01", "report_date": "2020-01-01",
                     "transaction_date": "2020-01-01", "paid_amount": "0",
                     "case_reserve_change": "0", "status": "open"}])
    h = to_html(a)
    assert "<b>x</b>" not in h and "&lt;b&gt;x&lt;/b&gt;" in h


def test_without_premium_says_so():
    assert "Bornhuetter-Ferguson and Cape Cod are not run" in to_html(run(BOOK))


def test_deterministic():
    assert to_html(AN) == HTML


@pytest.mark.parametrize("lo,hi", [(0, 1), (0, 97), (3.2, 18.9), (1e5, 2.3e7), (-3, 3)])
def test_ticks_cover_and_are_round(lo, hi):
    t = ticks(lo, hi, 5)
    assert t[0] >= lo - 1e-9 and t[-1] <= hi + 1e-9 and 2 <= len(t) <= 12
    steps = {round(b - a, 9) for a, b in zip(t, t[1:], strict=False)}
    assert len(steps) == 1


@pytest.mark.parametrize("v,s", [(2_500_000, "2.5M"), (12_000, "12k"), (5, "5"), (0, "0")])
def test_fmt_axis(v, s):
    assert fmt_axis(v) == s


def test_histogram_marks_percentiles():
    svg = histogram([float(x) for x in range(100)], {50: 49.5, 95: 94.0}, "h", 60.0)
    assert ">P50<" in svg and ">P95<" in svg and svg.count('class="bar"') == 36


def test_mack_panel_explains_its_basis_and_cv_rule():
    assert "Mack&#x27;s reserve (" in HTML or "matches Mack&#x27;s reserve" in HTML
    assert "CV is SE over reserve, shown only where the reserve is above 0.5%" in HTML
    assert "Mack SE (paid, no tail)" in HTML and "Mack CV, paid (no tail)" in HTML


def test_toggle_buttons_start_with_aria_pressed():
    for group in ("segs", "tview", "fview", "rfilter"):
        block = HTML.split(f'id="{group}"')[1].split("</div>")[0]
        buttons = re.findall(r"<button[^>]*>", block)
        assert buttons and all("aria-pressed=" in b for b in buttons), group
        assert sum('aria-pressed="true"' in b for b in buttons) == 1, group


def test_focus_is_visible():
    assert "button:focus-visible" in HTML
