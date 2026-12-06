"""Self-contained HTML report: inline SVG, tabs, a segment switcher, light and dark themes."""

from __future__ import annotations

import math
from html import escape
from typing import Any

from loss_triangle import __version__
from loss_triangle._style import CSS as BASE_CSS
from loss_triangle.analysis import ALL, BASES, Analysis, Segment
from loss_triangle.diagnostics import Residual, group_means
from loss_triangle.methods import AVERAGE_LABELS
from loss_triangle.policy import line_label
from loss_triangle.reports import (
    MACK_BASIS,
    NOTE,
    avg_label,
    material,
    rule_counts,
    seg_summary,
    story_lines,
    totals,
)
from loss_triangle.rules import RULES

TABS = (("overview", "Overview"), ("triangles", "Triangles"), ("factors", "Factors"),
        ("methods", "Methods"), ("variability", "Variability"), ("diagnostics", "Diagnostics"),
        ("flags", "Flags"))
TRI_VIEWS = (("paid-c", "Paid, cumulative"), ("paid-i", "Paid, incremental"),
             ("incurred-c", "Incurred, cumulative"), ("incurred-i", "Incurred, incremental"),
             ("reported-c", "Reported counts"), ("closed-c", "Closed counts"))

EXTRA_CSS = """
.vtabs{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.vtabs button{border:1px solid var(--edge);background:var(--pill);color:var(--ink);
border-radius:999px;padding:4px 12px;font:inherit;font-size:12px;cursor:pointer}
.vtabs button.on{background:var(--pill-on);color:var(--pill-on-ink)}
.segbar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 16px}
.segbar span{font-size:12px;color:var(--muted);margin-right:4px}
.segbar button{border:1px solid var(--edge);background:var(--panel);color:var(--ink);
border-radius:999px;padding:5px 14px;font:inherit;font-size:13px;cursor:pointer;
backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px)}
.segbar button.on{background:var(--pill-on);color:var(--pill-on-ink)}
.callout{border-left:4px solid var(--accent);padding:8px 14px;margin:0 0 10px;font-size:14px}
.illus{border:1px dashed var(--warn);border-radius:14px;padding:8px 14px;margin:0 0 12px;
font-size:13px}
.tiles{grid-template-columns:repeat(4,minmax(0,1fr))}
@media (max-width:640px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}
.three{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}
@media (max-width:860px){.two,.three{grid-template-columns:1fr}}
table.tri td,table.tri th{padding:5px 7px;font-size:12px}
table.tri td.c{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
table.tri td.x{text-decoration:line-through;opacity:.55}
table.tri tr.sel td{font-weight:650;border-top:2px solid var(--ink)}
table.tri tr.avg td{color:var(--muted)}
tr.sel td{font-weight:650}
.grid{stroke:var(--track);stroke-width:1}
.pt{stroke:var(--panel);stroke-width:1}
.mean{stroke:var(--ink);stroke-width:2;fill:none}
.zero{stroke:var(--muted);stroke-width:1;stroke-dasharray:4 3}
.fitln{stroke:var(--blue);stroke-width:2;fill:none}
.fitx{stroke:var(--blue);stroke-width:2;fill:none;stroke-dasharray:5 4}
.pctl{stroke:var(--bad);stroke-width:1.5;stroke-dasharray:4 3}
.cl-line{stroke:var(--ink);stroke-width:2.5}
.narrow{max-width:640px}
a:focus-visible,button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
"""

JS = """
(function(){
var p=new URLSearchParams(location.search),t=p.get('theme');
if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}
var tabs=%TABS%;
function show(id){if(tabs.indexOf(id)<0)id='overview';
tabs.forEach(function(x){var s=document.getElementById(x);if(s)s.hidden=(x!==id);
var a=document.querySelector('nav a[href="#'+x+'"]');if(a){a.classList.toggle('on',x===id);
if(x===id)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}});}
window.addEventListener('hashchange',function(){show(location.hash.slice(1));});
show(p.get('tab')||location.hash.slice(1));window.scrollTo(0,0);
document.getElementById('theme').addEventListener('click',function(){
var r=document.documentElement,d=r.getAttribute('data-theme');
var dark=d?d==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
r.setAttribute('data-theme',dark?'light':'dark');});
function group(sel,attr,panel){document.querySelectorAll(sel+' button').forEach(function(b){
b.addEventListener('click',function(){var k=b.getAttribute(attr);
document.querySelectorAll(sel+' button').forEach(function(x){x.classList.toggle('on',x===b);
x.setAttribute('aria-pressed',x===b?'true':'false');});
document.querySelectorAll(panel).forEach(function(pn){pn.hidden=pn.getAttribute(attr)!==k;});});});}
group('#segs','data-s','.segp');group('#tview','data-t','.tpanel');
group('#fview','data-b','.fpanel');
var s=p.get('seg');if(s){var b=document.querySelector('#segs button[data-s="'+s+'"]');
if(b)b.click();}
document.querySelectorAll('#rfilter button').forEach(function(b){
b.addEventListener('click',function(){var k=b.getAttribute('data-k');
document.querySelectorAll('#rfilter button').forEach(function(x){x.classList.toggle('on',x===b);
x.setAttribute('aria-pressed',x===b?'true':'false');});
document.querySelectorAll('#issuetable tbody tr').forEach(function(tr){
tr.hidden=!(k==='all'||tr.getAttribute('data-g')===k);});});});
})();
""".replace("%TABS%", "[" + ",".join(f"'{k}'" for k, _ in TABS) + "]")


def _e(v: object) -> str:
    return escape(str(v), quote=True)


def _n(v: float | None, nd: int = 0) -> str:
    return "-" if v is None else f"{v:,.{nd}f}"


def _pct(v: float | None, nd: int = 1) -> str:
    return "-" if v is None else f"{100 * v:.{nd}f}%"


def _tile(k: str, v: str, hi: bool = False) -> str:
    return (f'<div class="tile{" hi" if hi else ""}"><div class="k">{_e(k)}</div>'
            f'<div class="v">{_e(v)}</div></div>')


def _table(headers: list[str], rows: list[list[Any]], left: int = 1, table_id: str = "",
           keys: list[str] | None = None, row_cls: list[str] | None = None) -> str:
    head = "".join(f'<th class="{"" if i < left else "n"}">{_e(h)}</th>'
                   for i, h in enumerate(headers))
    body = []
    for k, r in enumerate(rows):
        cells = "".join(f'<td class="{"" if i < left else "n"}">{_e(c)}</td>'
                        for i, c in enumerate(r))
        attr = f' data-g="{_e(keys[k])}"' if keys else ""
        rc = f' class="{row_cls[k]}"' if row_cls and row_cls[k] else ""
        body.append(f"<tr{attr}{rc}>{cells}</tr>")
    tid = f' id="{table_id}"' if table_id else ""
    return (f'<div class="scroll"><table{tid}><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def _svg(w: int, h: int, aria: str, body: str) -> str:
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{_e(aria)}" '
            f'xmlns="http://www.w3.org/2000/svg">{body}</svg>')


def fmt_axis(v: float) -> str:
    a = abs(v)
    if a >= 1e6:
        return f"{v / 1e6:g}M"
    if a >= 1e3:
        return f"{v / 1e3:g}k"
    return f"{v:g}"


def ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    """Round tick values covering lo to hi, about n of them."""
    if hi <= lo:
        return [lo]
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    out, v = [], math.ceil(lo / step) * step
    while v <= hi + 1e-9 * step:
        out.append(round(v, 10))
        v += step
    return out


def heat(rows: list[list[float]], origins: list[str], ages: list[int], scale: str) -> str:
    """A triangle as a table, cells shaded by size or (scale "row") by share of the row's
    latest value."""
    top = max((abs(v) for r in rows for v in r), default=0) or 1
    head = "".join(f'<th class="n">{a}</th>' for a in ages)
    body = []
    for i, r in enumerate(rows):
        cells = []
        base = (abs(r[-1]) or 1) if (scale == "row" and r) else top
        for v in r:
            pct = max(0, min(70, round(70 * abs(v) / base)))
            color = "var(--accent)" if v >= 0 else "var(--blue)"
            cells.append(f'<td class="c" style="background:color-mix(in srgb,{color} {pct}%,'
                         f'transparent)">{_n(v)}</td>')
        cells += ["<td></td>"] * (len(ages) - len(r))
        body.append(f"<tr><th>{_e(origins[i])}</th>{''.join(cells)}</tr>")
    return (f'<div class="scroll"><table class="tri"><thead><tr><th>Origin</th>{head}</tr>'
            f'</thead><tbody>{"".join(body)}</tbody></table></div>')


def factor_exhibit(an: Analysis, s: Segment, basis: str) -> str:
    e = s.exhibit[basis]
    tri = s.tri[basis]
    ages, origins = tri.ages, tri.origin_labels
    steps = [f"{ages[k]}-{ages[k + 1]}" for k in range(len(ages) - 1)]
    head = "".join(f'<th class="n">{st}</th>' for st in steps)
    body = []
    for i, r in enumerate(e.ratios):
        cells = []
        for k, v in enumerate(r):
            if v is None:
                cells.append('<td class="c">-</td>')
                continue
            ref = e.selected[k]
            d = (v - ref) / (ref - 1) if ref > 1.0005 else (v - ref) * 50
            pct = max(0, min(60, round(40 * abs(d))))
            color = "var(--accent)" if d > 0 else "var(--blue)"
            x = " x" if e.excluded[i][k] else ""
            cells.append(f'<td class="c{x}" style="background:color-mix(in srgb,{color} {pct}%,'
                         f'transparent)">{v:.3f}</td>')
        cells += ["<td></td>"] * (len(steps) - len(r))
        body.append(f"<tr><th>{_e(origins[i])}</th>{''.join(cells)}</tr>")
    for key, avg in e.averages.items():
        label = AVERAGE_LABELS[key].format(n=an.policy.latest_n)
        avg_cells = "".join(f'<td class="c">{"-" if v is None else f"{v:.3f}"}</td>'
                            for v in avg)
        body.append(f'<tr class="avg"><td>{_e(label)}</td>{avg_cells}</tr>')
    sel = "".join(f'<td class="c" title="{_e(src)}">{v:.3f}{"*" if src == "user" else ""}</td>'
                  for v, src in zip(e.selected, e.source, strict=True))
    body.append(f'<tr class="sel"><td>Selected</td>{sel}</tr>')
    cdf = "".join(f'<td class="c">{v:.3f}</td>' for v in e.cdf[:-1])
    body.append(f'<tr class="avg"><td>To ultimate (CDF)</td>{cdf}</tr>')
    return (f'<div class="scroll"><table class="tri"><thead><tr><th>Origin</th>{head}</tr>'
            f'</thead><tbody>{"".join(body)}</tbody></table></div>')


def tail_chart(s: Segment, basis: str) -> str:
    t = s.exhibit[basis].tail
    if t.method != "exponential" or t.a is None or t.b is None or len(t.points) < 3:
        return f'<p class="note">Tail: {_e(t.method)}, factor {t.factor:.4f}. {_e(t.note)}</p>'
    ages = s.tri[basis].ages
    grain = ages[0]
    a, b = t.a, t.b

    def fit(age: int) -> float:
        return a + b * (age / grain - 1)

    pts = [(age, math.log(f - 1)) for age, f in t.points]
    x_max = ages[-1] + grain * 6
    ys = [y for _, y in pts] + [fit(x_max)]
    lo, hi = min(ys) - 0.3, max(ys) + 0.3
    w, h, left, right, top, bot = 560, 240, 56, 16, 14, 34
    sx = (w - left - right) / (x_max - grain)
    sy = (h - top - bot) / (hi - lo)

    def px(age: float) -> float:
        return left + (age - grain) * sx

    def py(v: float) -> float:
        return top + (hi - v) * sy

    p = []
    for v in ticks(lo, hi, 6):
        p.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{py(v):.1f}" '
                 f'y2="{py(v):.1f}"/><text class="muted" x="{left - 6}" y="{py(v) + 4:.1f}" '
                 f'text-anchor="end">{math.exp(v):.2g}</text>')
    stride = grain * max(1, (x_max // grain) // 8)
    for age in range(grain, x_max + 1, stride):
        p.append(f'<text class="muted" x="{px(age):.1f}" y="{h - 12}" text-anchor="middle">'
                 f"{age}</text>")
    last = ages[-2]
    seen = " ".join(f"{px(ag):.1f},{py(fit(ag)):.1f}" for ag in range(pts[0][0], last + 1,
                                                                       grain))
    ext = " ".join(f"{px(ag):.1f},{py(fit(ag)):.1f}" for ag in range(last, x_max + 1, grain))
    p.append(f'<polyline class="fitln" points="{seen}"/><polyline class="fitx" points="{ext}"/>')
    for age, y in pts:
        p.append(f'<circle class="f0 pt" cx="{px(age):.1f}" cy="{py(y):.1f}" r="4.5"><title>'
                 f"{age} months: {1 + math.exp(y):.4f}</title></circle>")
    p.append(f'<line class="zero" x1="{px(ages[-1]):.1f}" x2="{px(ages[-1]):.1f}" y1="{top}" '
             f'y2="{h - bot}"/><text class="muted" x="{px(ages[-1]) + 4:.1f}" y="{top + 10}">'
             f"tail beyond {ages[-1]} months</text>")
    r2 = f"{t.r2:.3f}" if t.r2 is not None else "-"
    chart = _svg(w, h, f"Exponential tail fit, {basis}", "".join(p))
    return f'<div class="narrow">{chart}</div>' + (
        f'<p class="note">ln(f - 1) = {a:.3f} {b:+.3f} x step, R squared {r2}, fitted on '
        f"{len(pts)} selected factors from {t.points[0][0]} months. Dashed: extrapolation. "
        f"Tail factor {t.factor:.4f}. The vertical axis is f - 1 on a log scale.</p>")


def bars(origins: list[str], series: list[tuple[str, list[float], int]], aria: str,
         marker: list[float] | None = None) -> str:
    w, h, left, right, top, bot = 1040, 300, 56, 10, 12, 34
    top_v = max([v for _, vs, _ in series for v in vs] + (marker or [0])) * 1.08 or 1
    sy = (h - top - bot) / top_v
    gw = (w - left - right) / len(origins)
    bw = gw * 0.78 / len(series)
    p = []
    for v in ticks(0, top_v, 4):
        y = h - bot - v * sy
        p.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y:.1f}" y2="{y:.1f}"/>'
                 f'<text class="muted" x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">'
                 f"{fmt_axis(v)}</text>")
    for i, o in enumerate(origins):
        x0 = left + gw * i + gw * 0.11
        for j, (name, vs, c) in enumerate(series):
            bh = max(vs[i], 0) * sy
            p.append(f'<rect class="bar b{c}" x="{x0 + j * bw:.1f}" y="{h - bot - bh:.1f}" '
                     f'width="{max(bw - 1, 1):.1f}" height="{bh:.1f}" rx="2"><title>{_e(o)} '
                     f"{_e(name)}: {vs[i]:,.0f}</title></rect>")
        if marker:
            y = h - bot - marker[i] * sy
            p.append(f'<line class="cl-line" x1="{x0 - 2:.1f}" x2="{x0 + gw * 0.78 + 2:.1f}" '
                     f'y1="{y:.1f}" y2="{y:.1f}"><title>{_e(o)} incurred to date: '
                     f"{marker[i]:,.0f}</title></line>")
        p.append(f'<text class="muted" x="{left + gw * (i + 0.5):.1f}" y="{h - 12}" '
                 f'text-anchor="middle">{_e(o)}</text>')
    legend = "".join(f'<span><i class="sw b{c}"></i>{_e(n)}</span>' for n, _, c in series)
    if marker:
        legend += ('<span><i class="sw" style="background:var(--ink);height:3px"></i>'
                   "Incurred to date</span>")
    return _svg(w, h, aria, "".join(p)) + f'<div class="legend">{legend}</div>'


def histogram(values: list[float], marks: dict[int, float], aria: str, ref: float | None,
              bins: int = 36) -> str:
    lo, hi = min(values), max(values)
    width = (hi - lo) / bins or 1.0
    counts = [0] * bins
    for v in values:
        counts[min(int((v - lo) / width), bins - 1)] += 1
    w, h, left, right, top, bot = 640, 250, 46, 12, 22, 34
    sx = (w - left - right) / ((hi - lo) or 1.0)
    sy = (h - top - bot) / max(counts)
    p = []
    for v in ticks(0, max(counts), 4):
        y = h - bot - v * sy
        p.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y:.1f}" y2="{y:.1f}"/>'
                 f'<text class="muted" x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">'
                 f"{v:g}</text>")
    for k, c in enumerate(counts):
        x = left + k * width * sx
        p.append(f'<rect class="bar" x="{x:.1f}" y="{h - bot - c * sy:.1f}" '
                 f'width="{max(width * sx - 1, 1):.1f}" height="{c * sy:.1f}"><title>'
                 f"{lo + k * width:,.0f} to {lo + (k + 1) * width:,.0f}: {c}</title></rect>")
    for v in ticks(lo, hi, 5):
        p.append(f'<text class="muted" x="{left + (v - lo) * sx:.1f}" y="{h - 12}" '
                 f'text-anchor="middle">{fmt_axis(v)}</text>')
    for q, v in marks.items():
        x = left + (v - lo) * sx
        p.append(f'<line class="pctl" x1="{x:.1f}" x2="{x:.1f}" y1="{top}" y2="{h - bot}"/>'
                 f'<text x="{x:.1f}" y="{top - 7}" text-anchor="middle">P{q}</text>')
    if ref is not None and lo <= ref <= hi:
        x = left + (ref - lo) * sx
        p.append(f'<line class="cl-line" x1="{x:.1f}" x2="{x:.1f}" y1="{top}" y2="{h - bot}">'
                 f"<title>Chain-ladder unpaid {ref:,.0f}</title></line>")
    return _svg(w, h, aria, "".join(p))


def scatter(points: list[Residual], key: str, aria: str, limit: float) -> str:
    gm = group_means(points, key)
    groups = [g for g, _, _ in gm]
    pos = {g: i for i, g in enumerate(groups)}
    means = {g: m for g, m, _ in gm}
    span = max(3.0, max((abs(p.value) for p in points), default=0) * 1.1)
    w, h, left, right, top, bot = 380, 220, 34, 8, 10, 34
    gx = (w - left - right) / max(len(groups), 1)
    sy = (h - top - bot) / (2 * span)

    def py(v: float) -> float:
        return top + (span - v) * sy

    p = []
    for v in (-limit, 0.0, limit):
        p.append(f'<line class="{"zero" if v else "grid"}" x1="{left}" x2="{w - right}" '
                 f'y1="{py(v):.1f}" y2="{py(v):.1f}"/><text class="muted" x="{left - 4}" '
                 f'y="{py(v) + 4:.1f}" text-anchor="end">{v:g}</text>')
    for pt in points:
        g = str(getattr(pt, key))
        p.append(f'<circle class="f1" opacity=".55" cx="{left + gx * (pos[g] + 0.5):.1f}" '
                 f'cy="{py(pt.value):.1f}" r="3"><title>{_e(pt.origin)} at {pt.age} months '
                 f"(calendar {_e(pt.calendar)}): {pt.value:+.2f}</title></circle>")
    line = " ".join(f"{left + gx * (pos[g] + 0.5):.1f},{py(means[g]):.1f}" for g in groups)
    p.append(f'<polyline class="mean" points="{line}"/>')
    for g in groups[::max(1, len(groups) // 6)]:
        p.append(f'<text class="muted" x="{left + gx * (pos[g] + 0.5):.1f}" y="{h - 12}" '
                 f'text-anchor="middle">{_e(g)}</text>')
    return _svg(w, h, aria, "".join(p))


def _seg_div(name: str, inner: str) -> str:
    return f'<div class="segp" data-s="{_e(name)}"{"" if name == ALL else " hidden"}>{inner}</div>'


def _triangles(s: Segment) -> str:
    out = []
    for key, _ in TRI_VIEWS:
        kind, mode = key.split("-")
        tri = s.tri[kind]
        rows = tri.rows if mode == "c" else tri.incremental()
        out.append(f'<div class="tpanel" data-t="{key}"{"" if key == "paid-c" else " hidden"}>'
                   f'{heat(rows, tri.origin_labels, tri.ages, "row" if mode == "c" else "all")}'
                   "</div>")
    return "".join(out)


def _methods(an: Analysis, s: Segment) -> str:
    origins = s.tri["paid"].origin_labels
    inc = s.tri["incurred"].latest()
    cols: list[tuple[str, list[float]]] = [
        ("Paid", s.tri["paid"].latest()), ("Incurred", inc), ("Case", s.case),
        ("CL paid", s.cl["paid"].ultimate), ("CL incurred", s.cl["incurred"].ultimate)]
    if "incurred" in s.bf:
        cols.append(("BF incurred", s.bf["incurred"].ultimate))
    if "incurred" in s.cc:
        cols.append(("Cape Cod incurred", s.cc["incurred"].ultimate))
    head = ["Origin", *[c for c, _ in cols]]
    if s.apriori:
        head.append("A-priori LR")
    rows = []
    for i, o in enumerate(origins):
        row = [o, *[_n(v[i]) for _, v in cols]]
        if s.apriori:
            row.append(_pct(s.apriori[i]))
        rows.append(row)
    rows.append(["Total", *[_n(sum(v)) for _, v in cols]] + ([""] if s.apriori else []))
    series = [("CL paid", s.cl["paid"].ultimate, 1),
              ("CL incurred", s.cl["incurred"].ultimate, 0)]
    if "incurred" in s.bf:
        series.append(("BF incurred", s.bf["incurred"].ultimate, 2))
    if "incurred" in s.cc:
        series.append(("Cape Cod incurred", s.cc["incurred"].ultimate, 3))
    if s.cc_elr:
        note = (f'<p class="note">Cape Cod expected loss ratio (incurred): '
                f'{_pct(s.cc_elr["incurred"])}, from latest incurred over used-up premium '
                "(premium / CDF). Bornhuetter-Ferguson uses the a-priori loss ratios in the "
                "policy.</p>")
    else:
        note = ('<p class="note">No earned premium for this segment, so Bornhuetter-Ferguson '
                "and Cape Cod are not run.</p>")
    return (f'<div class="chartbox"><h3>Ultimate by origin</h3>'
            f'{bars(origins, series, "Ultimate by method and origin", inc)}</div>{note}'
            + _table(head, rows, 1, row_cls=[""] * len(origins) + ["sel"]))


CV_FLOOR = 0.005


def mack_gap(an: Analysis, s: Segment, basis: str) -> str:
    """Why Mack's reserve differs from the chain-ladder unpaid shown elsewhere."""
    m, cl = s.mack[basis], s.cl[basis]
    e = s.exhibit[basis]
    why = []
    if an.policy.average != "volume":
        why.append(f"the {avg_label(an).lower()} average")
    if "user" in e.source:
        why.append("user-selected factors")
    if an.policy.excluded_diagonals:
        why.append("excluded diagonals")
    if e.tail.factor != 1.0:
        why.append(f"a tail of {e.tail.factor:.4f}")
    if not why:
        return (f"Here the chain-ladder {basis} projection uses the same factors, so its "
                f"unpaid ({cl.total_unpaid:,.0f}) matches Mack's reserve.")
    return (f"Mack's reserve ({m.total_reserve:,.0f}) differs from the chain-ladder {basis} "
            f"unpaid in Methods and Overview ({cl.total_unpaid:,.0f}), which uses "
            + ", ".join(why) + ".")


def _variability(an: Analysis, s: Segment) -> str:
    origins = s.tri["paid"].origin_labels
    out = []
    if s.boot:
        b = s.boot
        pct = b.percentiles()
        case = sum(s.case)
        rows = [["Mean", _n(b.mean), _n(b.mean - case)], ["SD", _n(b.sd), _n(b.sd)],
                *[[f"P{q}", _n(v), _n(v - case)] for q, v in pct.items()]]
        hist = histogram(b.totals, pct, "Distribution of bootstrap unpaid",
                         s.cl["paid"].total_unpaid)
        out.append(
            f'<div class="panel"><h2>ODP bootstrap of unpaid claims</h2><p class="note">'
            f"{b.n:,} pseudo triangles from resampled Pearson residuals of the paid triangle "
            f"(scale phi {b.fit.phi:,.0f}, {b.fit.dof} degrees of freedom), refit with "
            f"volume-weighted chain-ladder and the selected tail factor "
            f"({s.exhibit['paid'].tail.factor:.4f}), with gamma process variance; "
            f"seed {b.seed}. "
            f"IBNR = unpaid less case reserves of {case:,.0f}. Solid line: chain-ladder "
            f'unpaid.</p><div class="split"><div class="chartbox">{hist}</div>'
            f'<div>{_table(["Statistic", "Unpaid", "IBNR"], rows)}</div></div></div>')
    for basis in BASES:
        m = s.mack[basis]
        rows = [[o, _n(m.latest[i]), _n(m.ultimate[i]), _n(m.reserve[i]), _n(m.se[i]),
                 _pct(m.cv[i]) if m.reserve[i] > CV_FLOOR * m.latest[i] else "-",
                 _n(m.process_se[i]), _n(m.parameter_se[i])]
                for i, o in enumerate(origins)]
        rows.append(["Total", _n(sum(m.latest)), _n(sum(m.ultimate)), _n(m.total_reserve),
                     _n(m.total_se), _pct(m.total_cv), "", ""])
        out.append(f'<div class="panel"><h2>Mack standard errors, {basis}</h2><p class="note">'
                   "Volume-weighted chain-ladder with no tail and no exclusions, as Mack (1993) "
                   "defines it. The total includes the covariance between origins. "
                   f"{_e(mack_gap(an, s, basis))} CV is SE over reserve, shown only where the "
                   f"reserve is above {100 * CV_FLOOR:g}% of the latest amount; below that a "
                   "ratio of two tiny numbers says little.</p>"
                   + _table(["Origin", "Latest", "Ultimate", "Reserve", "SE", "CV", "Process SE",
                             "Parameter SE"], rows, 1, row_cls=[""] * len(origins) + ["sel"])
                   + "</div>")
    return "".join(out)


def _diagnostics(an: Analysis, s: Segment) -> str:
    pol = an.policy
    out = []
    if s.residuals:
        sc = "".join(f'<div class="chartbox"><h3>By {lab}</h3>'
                     f'{scatter(s.residuals, key, f"Residuals by {lab}", pol.residual_limit)}'
                     "</div>" for key, lab in (("origin", "origin"), ("age", "age (months)"),
                                               ("calendar", "calendar period")))
        big = [p for p in s.residuals if abs(p.value) > pol.residual_limit]
        out.append(f'<div class="panel"><h2>Residuals</h2><p class="note">Standardized Pearson '
                   "residuals of the paid triangle under the ODP chain-ladder fit. Solid line: "
                   "mean per group. A run of high or low means by calendar period points to a "
                   f"calendar-year effect. {len(big)} beyond +/-{pol.residual_limit:g}.</p>"
                   f'<div class="three">{sc}</div></div>')
    for basis in BASES:
        ct = s.caltest[basis]
        rows = [[d.label, d.small, d.large, d.z, f"{d.expected:.3f}", f"{d.p:.3f}"]
                for d in ct.diagonals]
        verdict = ("calendar effect at 5%" if ct.rejects else
                   "no significant calendar effect at 5%")
        out.append(f'<div class="panel"><h2>Calendar-year test, {basis}</h2><p class="note">'
                   f"Mack (1994): Z = {ct.z}, expected {ct.expected:.3f}, variance "
                   f"{ct.variance:.3f}, 95% interval {ct.low:.2f} to {ct.high:.2f}: "
                   f"<b>{verdict}</b>. Per diagonal, p is an exact two-sided binomial test of "
                   "large against small link ratios.</p>"
                   + _table(["Calendar", "Small", "Large", "Z", "E[Z]", "p"], rows) + "</div>")
    head = ["Origin", "Step", "Expected", "Actual", "Difference", "Pct", "Flag"]
    for basis in (*BASES, "reported"):
        rows = [[a.origin, f"{a.age_from}-{a.age_to}", _n(a.expected), _n(a.actual),
                 _n(a.diff), "-" if a.pct is None else f"{a.pct:+.1f}%",
                 "yes" if material(a, pol.ave_tolerance_pct) else ""] for a in s.ave[basis]]
        out.append(f'<div class="panel"><h2>Actual vs expected, latest diagonal, {basis}</h2>'
                   '<p class="note">Development in the latest calendar period against what the '
                   "factors selected one period earlier expected. Flagged beyond "
                   f"{pol.ave_tolerance_pct:g}% of expected and beyond 0.5% of the prior "
                   "amount.</p>" + _table(head, rows, 2) + "</div>")
    origins = s.tri["paid"].origin_labels
    paid, inc = s.tri["paid"].latest(), s.tri["incurred"].latest()
    rep, clo = s.tri["reported"].latest(), s.tri["closed"].latest()
    ages = s.tri["paid"].ages
    rows = []
    for i, o in enumerate(origins):
        cp, ci = s.cl["paid"].ultimate[i], s.cl["incurred"].ultimate[i]
        rows.append([o, _pct(paid[i] / inc[i] if inc[i] else None), _n(cp), _n(ci),
                     "-" if not ci else f"{100 * (cp / ci - 1):+.1f}%", _n(rep[i]),
                     _pct(clo[i] / rep[i] if rep[i] else None), _pct(s.first_share[i])])
    second = ages[1] if len(ages) > 1 else ages[0]
    out.append('<div class="panel"><h2>Paid against incurred, and claim counts</h2>'
               '<p class="note">A falling paid-to-incurred ratio or closure rate at the same age '
               "can mean slower settlement; a falling share reported by the first age means "
               "slower reporting, which chain-ladder will not see until the claims arrive.</p>"
               + _table(["Origin", "Paid / incurred", "CL paid ult", "CL incurred ult",
                         "Paid vs incurred", "Reported", "Closed / reported",
                         f"Reported at {ages[0]} / at {second} months"], rows) + "</div>")
    if s.sensitivity:
        sv = s.sensitivity
        out.append(f'<div class="panel"><h2>Sensitivity</h2><p class="callout">The most skewed '
                   f"calendar diagonal in the paid triangle is {_e(sv.diagonal)} "
                   f"(p = {sv.p:.3f}). Leaving its link ratios out of the averages moves "
                   f"chain-ladder paid unpaid from {sv.unpaid:,.0f} to {sv.unpaid_excluded:,.0f}"
                   f" ({100 * (sv.unpaid_excluded / sv.unpaid - 1):+.1f}%).</p></div>")
    return "".join(out)


def _overview(an: Analysis) -> str:
    t = totals(an)
    a = an.segments[ALL]
    sa = seg_summary(a)
    p95 = sa.get("boot_percentiles", {}).get(95)
    tiles = "".join([
        _tile("Claims", f"{t['claims']:,}"), _tile("Paid to date", _n(sa["paid"])),
        _tile("Case reserves", _n(sa["case"])), _tile("Incurred to date", _n(sa["incurred"])),
        _tile("CL paid unpaid", _n(sa["cl_paid_unpaid"]), True),
        _tile("CL incurred IBNR", _n(sa["cl_incurred_ibnr"]), True),
        _tile("Mack CV, paid (no tail)", _pct(sa["mack_paid_cv"])),
        _tile("Bootstrap P95 unpaid", _n(p95))])
    story = "".join(f'<p class="callout">{_e(x)}</p>' for x in story_lines(an))
    rows = []
    for k, s in an.segments.items():
        sm = seg_summary(s)
        rows.append([line_label(k), _n(sm["paid"]), _n(sm["incurred"]),
                     _n(sm["cl_paid_ultimate"]), _n(sm["cl_incurred_ultimate"]),
                     _n(sm.get("bf_incurred_ultimate")), _n(sm.get("cc_incurred_ultimate")),
                     _n(sm["cl_paid_unpaid"]), _n(sm["mack_paid_se"]),
                     _n(sm.get("boot_percentiles", {}).get(95))])
    lines_sum = sum(an.segments[k].cl["paid"].total_unpaid for k in an.lines)
    return (
        f'<section id="overview"><div class="panel"><p class="illus"><b>{_e(NOTE)}</b> The '
        "numbers show what each method gives on this data; choosing a reserve is a judgment "
        f'this report does not make.</p><div class="tiles">{tiles}</div></div>'
        f'<div class="panel"><h2>What stands out</h2>'
        f'{story or "<p class=note>Nothing stands out.</p>"}</div>'
        '<div class="panel"><h2>By segment</h2>'
        + _table(["Segment", "Paid", "Incurred", "CL paid ult", "CL incurred ult",
                  "BF incurred ult", "Cape Cod ult", "CL paid unpaid", "Mack SE (paid, no tail)",
                  "Bootstrap P95"], rows, 1, row_cls=[""] * len(an.lines) + ["sel"])
        + '<p class="note">All lines is its own triangle with its own factors, so its unpaid '
        f"({a.cl['paid'].total_unpaid:,.0f}) differs from the sum of the lines "
        f"({lines_sum:,.0f}) when the mix of lines changes by accident year. "
        f"{_e(MACK_BASIS)} Mack's all-lines paid reserve is {a.mack['paid'].total_reserve:,.0f}; "
        "the Variability tab has it by origin.</p></div>"
        "</section>")


def to_html(an: Analysis) -> str:
    t = totals(an)
    pol = an.policy
    nav = "".join(f'<a href="#{k}">{_e(v)}</a>' for k, v in TABS)
    nav += '<button id="theme" type="button" aria-label="Switch light and dark">Theme</button>'
    head = (f'<header><div><h1>Loss triangle report</h1><div class="sub">Valuation '
            f'{t["valuation"]} - origins {t["first_origin"]} to {t["last_origin"]} by '
            f"{pol.origin_name}, development by {pol.dev_name} - loss-triangle {__version__}"
            f"</div></div><nav>{nav}</nav></header>")
    segbar = '<div class="segbar" id="segs"><span>Segment</span>' + "".join(
        f'<button type="button" data-s="{_e(k)}" class="{"on" if k == ALL else ""}" '
        f'aria-pressed="{"true" if k == ALL else "false"}">{_e(line_label(k))}</button>'
        for k in an.segments) + "</div>"
    tview = '<div class="vtabs" id="tview">' + "".join(
        f'<button type="button" data-t="{k}" class="{"on" if k == "paid-c" else ""}" '
        f'aria-pressed="{"true" if k == "paid-c" else "false"}">{_e(v)}'
        "</button>" for k, v in TRI_VIEWS) + "</div>"
    tri_sec = ('<section id="triangles" hidden><div class="panel"><h2>Development triangles</h2>'
               '<p class="note">Rows are origin periods, columns development age in months. '
               "Cumulative cells are shaded by their share of the row's latest value; "
               f"incremental cells by size.</p>{tview}"
               + "".join(_seg_div(k, _triangles(s)) for k, s in an.segments.items())
               + "</div></section>")
    fview = '<div class="vtabs" id="fview">' + "".join(
        f'<button type="button" data-b="{b}" class="{"on" if b == "paid" else ""}" '
        f'aria-pressed="{"true" if b == "paid" else "false"}">'
        f"{b.capitalize()}</button>" for b in BASES) + "</div>"
    fac = "".join(_seg_div(k, "".join(
        f'<div class="fpanel" data-b="{b}"{"" if b == "paid" else " hidden"}>'
        f"{factor_exhibit(an, s, b)}<h3>Tail</h3>{tail_chart(s, b)}</div>" for b in BASES))
        for k, s in an.segments.items())
    excl = ", ".join(pol.excluded_diagonals) or "none"
    fac_sec = ('<section id="factors" hidden><div class="panel"><h2>Age-to-age factors</h2>'
               '<p class="note">Link ratios shaded against the selected factor (warm above, '
               f"cool below). Selected: {_e(avg_label(an))}; user picks are starred. Excluded "
               f"diagonals: {_e(excl)} (struck through). Tail: {_e(pol.tail)}.</p>{fview}"
               f"{fac}</div></section>")
    meth_sec = ('<section id="methods" hidden><div class="panel"><h2>Ultimates by method</h2>'
                + "".join(_seg_div(k, _methods(an, s)) for k, s in an.segments.items())
                + "</div></section>")
    var_sec = ('<section id="variability" hidden>'
               + "".join(_seg_div(k, _variability(an, s)) for k, s in an.segments.items())
               + "</section>")
    diag_sec = ('<section id="diagnostics" hidden>'
                + "".join(_seg_div(k, _diagnostics(an, s)) for k, s in an.segments.items())
                + "</section>")
    counts = rule_counts(an)
    rule_rows = [[r, RULES[r].severity, RULES[r].title, n] for r, n in counts.items()]
    rfilt = ('<button type="button" data-k="all" class="on" aria-pressed="true">All</button>'
             + "".join(f'<button type="button" data-k="{r}" aria-pressed="false">{r}</button>'
                       for r, n in counts.items() if n))
    issue_rows = [[i.file, i.line, i.claim_id or "-", i.rule, i.severity, i.field, i.text]
                  for i in an.issues]
    flags = ('<section id="flags" hidden><div class="panel"><h2>Data-quality rules</h2>'
             f'<p class="note">{t["rows"]:,} rows read, {t["counted"]:,} counted. Error rows are '
             "left out of every triangle; warning rows stay in. Each row gets at most one "
             "finding.</p>" + _table(["Rule", "Severity", "Title", "Count"], rule_rows, 3)
             + '</div><div class="panel"><h2>Every finding</h2><div class="filters" '
             f'id="rfilter">{rfilt}</div>'
             + _table(["File", "Line", "Claim", "Rule", "Severity", "Field", "Text"], issue_rows,
                      7, "issuetable", [i.rule for i in an.issues]) + "</div></section>")
    body = head + segbar + _overview(an) + tri_sec + fac_sec + meth_sec + var_sec + diag_sec \
        + flags
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>loss-triangle report</title><style>{BASE_CSS}{EXTRA_CSS}</style></head>"
            f'<body><div class="wrap">{body}<footer>{_e(NOTE)}</footer></div>'
            f"<script>{JS}</script></body></html>\n")
