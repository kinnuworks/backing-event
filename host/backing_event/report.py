"""Writes the gate's verdict as one static HTML page: verdict first, then the boots plot.

Plain HTML, CSS and inline SVG with the fonts built in: no scripts or external assets, so the
page opens from a CI artifact or a file path. The look follows design/ (direction A).
"""
from __future__ import annotations

import base64
import html
import math
import os

from .gate import Verdict
from .results import BUDGET_MS, Boot

_FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FONTS: list[tuple[str, str, str]] = [("Cascadia Code", "CascadiaCode.woff2", "200 700"),
                                     ("Inter", "Inter.woff2", "400 700")]  # (family, file in fonts/, weight range), embedded so the page needs no network


def _font_faces() -> str:
    out = []
    for family, name, weight in FONTS:
        path = os.path.join(_FONT_DIR, name)
        if not os.path.exists(path):
            raise FileNotFoundError(f"report font missing: {path}")
        with open(path, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        out.append(f'@font-face{{font-family:"{family}";src:url(data:font/woff2;base64,{data}) format("woff2");'
                   f'font-weight:{weight};font-display:swap}}')
    return "".join(out)


CSS = """
:root{--page:#e7e5e4;--panel:#d6d3d1;--card:#e7e5e4;--ink:#1c1917;--body:#57534d;--muted:#57534d;--rule:#d6d3d1;
--scope:#0b1d0b;--scope-line:#6b8c7b;--scope-grid:#253f30;--scope-ink:#e7e5e4;--scope-muted:#a6a09b;
--pass:#a7e68f;--late:#eef39a;--main-dot:#a6a09b;--budget:#ffffff;
--font-display:"Cascadia Code",ui-monospace,Menlo,monospace;--font-body:Inter,system-ui,-apple-system,sans-serif;
--font-mono:"Cascadia Code",ui-monospace,Menlo,monospace;--radius:12px;--accent:var(--late)}
*{box-sizing:border-box}
html{background:var(--page)}
body{margin:0;font:16px/1.6 var(--font-body);color:var(--body);background:var(--page)}
code,.plot,.be-status,.stat b,td{font-variant-ligatures:none}
a{color:inherit}
.wrap{max-width:1280px;margin:0 auto;padding:0 8px}
main.wrap,.be-foot .wrap{border-left:1px solid var(--rule);border-right:1px solid var(--rule)}
.be-head{position:sticky;top:0;z-index:2;background:rgba(231,229,227,.92);backdrop-filter:blur(8px);
 -webkit-backdrop-filter:blur(8px);border-bottom:1px solid var(--rule)}
.be-head .wrap{display:flex;align-items:center;gap:28px;min-height:63px;padding:0 32px;
 border-left:1px solid var(--rule);border-right:1px solid var(--rule)}
.be-mark{font:600 18px/1 var(--font-body);color:var(--ink);letter-spacing:-.02em}
.be-nav{display:flex;gap:24px;margin-left:auto;font-size:15px}
.be-nav a{text-decoration:none;color:var(--body)}
.be-nav a:hover{color:var(--ink)}
.be-run{background:var(--ink);color:#fff;border-radius:8px;padding:12px 16px;font:600 14px/1 var(--font-body)}
.be-panel{position:relative;margin:8px 0;background:var(--scope);border-radius:var(--radius);color:var(--scope-ink)}
.be-panel::before{content:"";position:absolute;inset:16px;border:1px solid var(--scope-line);pointer-events:none}
.be-hero{padding:56px 64px 48px}
.be-status{display:inline-flex;align-items:center;gap:8px;font:400 14px/1 var(--font-mono);color:var(--scope-ink);
 border:1px solid var(--scope-line);border-radius:6px;padding:8px 12px}
.be-status::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--accent)}
.verdict{margin:28px 0 20px;font:350 42px/1.08 var(--font-display);letter-spacing:-.05em;color:#fff;max-width:20ch}
.reasons{margin:0;padding:0;list-style:none;font-size:20px;line-height:1.45;color:var(--scope-ink)}
.reasons li{padding:2px 0}
.stats{display:grid;grid-template-columns:repeat(3,1fr);margin:40px 0 0;border:1px solid var(--scope-line)}
.stat{padding:22px 24px;border-right:1px solid var(--scope-line)}
.stat:last-child{border-right:0}
.stat b{display:block;margin-bottom:8px;font:350 42px/1 var(--font-display);letter-spacing:-.05em;color:#fff}
.stat span{font-size:14px;color:var(--scope-muted)}
.stat.is-late b{color:var(--late)}
.be-sec{margin:8px 0;padding:48px 64px;background:var(--panel);border-radius:var(--radius)}
.be-sec h2{margin:0 0 24px;font:450 42px/1.15 var(--font-body);letter-spacing:-.02em;color:var(--ink)}
.cause{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.cause li{background:var(--card);border-radius:8px;padding:16px 20px}
.cause code{font:16px/1.5 var(--font-mono);color:var(--ink);white-space:pre-wrap;word-break:break-word}
#cause .cause code{background:var(--late);padding:2px 4px;box-decoration-break:clone;-webkit-box-decoration-break:clone}
.cause span{display:block;margin-top:6px;font-size:15px;color:var(--body)}
#boots.be-sec{background:var(--scope);position:relative;color:var(--scope-ink)}
#boots.be-sec::before{content:"";position:absolute;inset:16px;border:1px solid var(--scope-line);pointer-events:none}
#boots h2{color:#fff;font:350 42px/1.1 var(--font-display);letter-spacing:-.05em}
.legend{display:flex;flex-wrap:wrap;gap:20px;margin:0 0 12px;font-size:15px;color:var(--scope-ink)}
.legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:7px;vertical-align:0}
.legend .k-main i{background:var(--main-dot)}
.legend .k-cand i{background:var(--accent)}
.legend .k-budget i{width:20px;height:0;border-radius:0;border-top:2px dashed var(--budget);vertical-align:4px}
svg.plot{display:block;width:100%;height:auto}
.plot .grid{stroke:var(--scope-grid);stroke-width:1}
.plot .grid.minor{stroke-dasharray:2 4}
.plot .tick,.plot .axis{fill:var(--scope-ink);font:14px var(--font-mono)}
.plot .budget{stroke:var(--budget);stroke-width:1.5;stroke-dasharray:6 4}
.plot .budget-label{fill:var(--budget);font:400 14px var(--font-mono)}
.plot .d-main{fill:var(--main-dot)}
.plot .d-cand{fill:var(--accent)}
.plot .over{stroke:var(--accent);stroke-width:8;stroke-opacity:.25}
.plot .d-main.over{stroke:var(--main-dot)}
.plot .miss{fill:var(--accent);font:400 18px var(--font-mono)}
table{width:100%;border-collapse:collapse;font-size:15px}
th,td{padding:11px 14px;border-bottom:1px solid var(--rule);text-align:left;vertical-align:top}
tr:last-child th,tr:last-child td{border-bottom:0}
thead th{font-weight:500;color:var(--body);font-size:14px}
tbody th{color:var(--ink);font-weight:600}
td{font:15px/1.5 var(--font-mono);color:var(--ink)}
.numbers{background:var(--card);border-radius:8px;overflow-x:auto}
.method p{max-width:68ch;margin:0 0 20px}
.meta td{font-size:14px;word-break:break-all}
.meta th{width:30%;font-weight:500;color:var(--body)}
.be-foot .wrap{padding:24px 64px 48px;font-size:14px;color:var(--body)}
@media (max-width:720px){.be-nav{display:none}.be-head .wrap{padding:0 16px}.be-run{font-size:13px;padding:10px 12px;margin-left:auto}
 .be-hero,.be-sec,#boots.be-sec{padding:40px 28px}.verdict{font-size:34px}.reasons{font-size:17px}
 .stats{grid-template-columns:1fr}.stat{border-right:0;border-bottom:1px solid var(--scope-line)}.stat:last-child{border-bottom:0}
 .stat b{font-size:34px}.be-sec h2,#boots h2{font-size:26px}.be-foot .wrap{padding:24px 28px 40px}
 .plot-scroll{overflow-x:auto;margin:0 -12px;padding:0 12px}svg.plot{min-width:640px}
 .numbers table:not(.meta) td,.numbers table:not(.meta) th{white-space:nowrap}}
"""


def _tick_label(t: float) -> str:
    return f"{t:g} ms" if t < 1000 else f"{t / 1000:g} s"


def _plot(series: list[tuple[str, list[Boot], str]], budget_ms: float, w: int = 960, h: int = 400) -> str:
    """Log time axis, so main's tens of milliseconds and a late change's seconds both read on one plot."""
    vals = [b.reverse_to_image_ms for _, boots, _ in series for b in boots
            if b.reverse_to_image_ms is not None and b.reverse_to_image_ms > 0]
    lo = 10 ** math.floor(math.log10(min(vals + [budget_ms])))
    hi = 10 ** math.ceil(math.log10(max(vals + [budget_ms * 1.25])))
    span = math.log10(hi) - math.log10(lo)
    pad_l, pad_r, pad_t, pad_b = 72, 12, 14, 40
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    n = max([len(boots) for _, boots, _ in series] + [1])
    offs = [0.5] if len(series) == 1 else [0.32, 0.68]  # main and this change side by side in each boot's slot

    def x(i: int, k: int) -> float:
        return pad_l + (i + offs[k]) * pw / n

    def y(v: float) -> float:
        return pad_t + ph - (math.log10(max(v, lo)) - math.log10(lo)) / span * ph

    r = 4.5 if n <= 40 else 3.2 if n <= 120 else 2.6
    parts = [f'<svg class="plot" viewBox="0 0 {w} {h}" role="img" '
             f'aria-label="Reverse-to-image time for each boot on a log scale, with the {budget_ms / 1000:.1f} s budget line">']
    d = lo
    while d <= hi:
        for m in (1, 2, 5):
            t = d * m
            if t > hi:
                break
            parts.append(f'<line class="grid{"" if m == 1 else " minor"}" x1="{pad_l}" x2="{w - pad_r}" '
                         f'y1="{y(t):.1f}" y2="{y(t):.1f}"/>'
                         f'<text class="tick" x="{pad_l - 8}" y="{y(t) + 5:.1f}" text-anchor="end">{_tick_label(t)}</text>')
        d *= 10
    parts.append(f'<line class="budget" x1="{pad_l}" x2="{w - pad_r}" y1="{y(budget_ms):.1f}" y2="{y(budget_ms):.1f}"/>'
                 f'<text class="budget-label" x="{w - pad_r}" y="{y(budget_ms) - 7:.1f}" text-anchor="end">'
                 f'FMVSS 111 budget, {budget_ms / 1000:.1f} s</text>')
    for k, (name, boots, cls) in enumerate(series):
        for i, b in enumerate(boots):
            v = b.reverse_to_image_ms
            if v is None:
                parts.append(f'<text class="miss" x="{x(i, k):.1f}" y="{pad_t + 12}" text-anchor="middle">'
                             f'&#215;<title>{html.escape(name)} boot {b.index}: no image</title></text>')
                continue
            over = " over" if v > budget_ms else ""
            parts.append(f'<circle class="{cls}{over}" cx="{x(i, k):.1f}" cy="{y(v):.1f}" r="{r}">'
                         f'<title>{html.escape(name)} boot {b.index}: {v:.0f} ms</title></circle>')
    parts.append(f'<text class="axis" x="{pad_l + pw / 2:.0f}" y="{h - 10}" text-anchor="middle">'
                 f'cold boot, in order (n = {n}); time on a log scale</text></svg>')
    return "".join(parts)


def _summary_row(label: str, s) -> str:
    if s is None:
        return ""
    f = lambda v: "n/a" if v is None else f"{v:.0f} ms"
    return (f"<tr><th>{html.escape(label)}</th><td>{s.within} of {s.n}</td><td>{f(s.worst_ms)}</td>"
            f"<td>{f(s.p99_ms)}</td><td>{f(s.median_ms)}</td><td>{s.wilson_low:.3f} to {s.wilson_high:.3f}</td></tr>")


def _secs(v: float | None) -> str:
    return "n/a" if v is None else f"{v / 1000:.2f} s" if v >= 1000 else f"{v:.0f} ms"


def _stats(verdict: Verdict, budget_ms: float) -> str:
    c, b = verdict.cand, verdict.base
    late = c.worst_ms is not None and c.worst_ms > budget_ms
    tiles = [(_secs(c.worst_ms), "worst boot, this change", late),
             (f"{c.within} of {c.n}", "boots on time, this change", c.within < c.n)]
    if b is not None:
        tiles.append((_secs(b.worst_ms), "worst boot, main", False))
    else:
        tiles.append((_secs(c.median_ms), "median boot, this change", False))
    return '<div class="stats">' + "".join(
        f'<div class="stat{" is-late" if bad else ""}"><b>{v}</b><span>{html.escape(k)}</span></div>'
        for v, k, bad in tiles) + "</div>"


def _alone(entry: dict) -> str:
    """One build-file line applied on its own to main, as the gate measured it."""
    s = entry.get("summary") or {}
    if not s:
        return "applied alone to main"
    return (f"applied alone to main: {s['within']} of {s['n']} boots on time, "
            f"worst {_secs(s.get('worst_ms'))}")


def _pass_reasons(verdict: Verdict, budget_ms: float) -> str:
    c, b = verdict.cand, verdict.base
    out = [f"{c.within} of {c.n} boots showed the image within the {budget_ms / 1000:.1f} s budget."]
    if b is not None and c.worst_ms is not None and b.worst_ms is not None:
        out.append(f"Worst boot {_secs(c.worst_ms)}, against {_secs(b.worst_ms)} on main.")
    return "".join(f"<li>{html.escape(t)}</li>" for t in out)


def render(verdict: Verdict, cand: list[Boot], base: list[Boot] | None, meta: dict,
           budget_ms: float = BUDGET_MS) -> str:
    ok = verdict.passed
    state = "pass" if ok else "blocked"
    head = ("Passes: the rear camera stays on time" if ok else
            "Blocked: no boots were measured, so nothing can pass" if not cand else
            "Blocked: this change makes the rear camera late")
    series = []
    if base:
        series.append(("main", base, "d-main"))
    series.append(("this change", cand, "d-cand"))
    reasons = "".join(f"<li>{html.escape(r)}</li>" for r in verdict.reasons) or _pass_reasons(verdict, budget_ms)
    guilty = ""
    if verdict.guilty:
        guilty = ('<section class="be-sec" id="cause"><h2>Caused by</h2><ul class="cause">' + "".join(
            f"<li><code>{html.escape(g['change'])}</code><span>{_alone(g)}</span></li>" for g in verdict.guilty)
            + "</ul></section>")
    if verdict.cleared:
        guilty += ('<section class="be-sec"><h2>Checked and cleared</h2><ul class="cause is-cleared">' + "".join(
            f"<li><code>{html.escape(c['change'])}</code><span>{_alone(c)}</span></li>" for c in verdict.cleared)
            + "</ul></section>")
    legend = ('<p class="legend">' + ('<span class="k-main"><i></i>main</span>' if base else "")
              + '<span class="k-cand"><i></i>this change</span>'
              + f'<span class="k-budget"><i></i>FMVSS 111 budget, {budget_ms / 1000:.1f} s</span></p>')
    m = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in meta.items())
    n = len(cand)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Backing Event: {state}</title>
<style>{_font_faces()}{CSS}
:root{{--accent:var(--{'pass' if ok else 'late'})}}</style></head>
<body class="is-{state}">
<header class="be-head"><div class="wrap"><span class="be-mark">Backing Event</span>
<nav class="be-nav"><a href="#boots">Boots</a><a href="#numbers">Numbers</a><a href="#method">How it was measured</a></nav>
<span class="be-run">rear-camera gate, {n} boots</span></div></header>
<main class="wrap">
<section class="be-panel be-hero"><span class="be-status">{'Passed' if ok else 'Blocked'}</span>
<p class="verdict" data-verdict="{state}">{head}</p>
<ul class="reasons">{reasons}</ul>
{_stats(verdict, budget_ms)}</section>
{guilty}
<section class="be-sec" id="boots"><h2>Reverse to image, every boot</h2>
<div class="scope">{legend}<div class="plot-scroll">{_plot(series, budget_ms)}</div></div></section>
<section class="be-sec" id="numbers"><h2>Numbers</h2><div class="numbers"><table>
<thead><tr><th></th><th>On time</th><th>Worst</th><th>p99</th><th>Median</th><th>95% interval, on-time share</th></tr></thead>
<tbody>{_summary_row('main', verdict.base)}{_summary_row('this change', verdict.cand)}</tbody></table></div></section>
<section class="be-sec method" id="method"><h2>How this was measured</h2>
<p>Each boot is a cold start of the QNX image in QEMU. Reverse is selected 4.0 to 6.0 s after power-on, as in the
FMVSS 111 S14.2 test procedure, and the time from reverse to the first frame is read on the host clock: from the
moment reverse goes out on the gear line to the moment the target reports that frame.
QEMU leaves out real flash load times and camera link lock-up, so these are relative numbers for catching regressions,
not hardware timings.</p>
<div class="numbers"><table class="meta">{m}</table></div></section>
</main>
<footer class="be-foot"><div class="wrap">Backing Event, a rear-camera timing gate for QNX 8.0 head-unit images.</div></footer>
</body></html>
"""
