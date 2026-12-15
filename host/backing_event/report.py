"""Writes the gate's verdict as one static HTML page: verdict first, then the boots plot.

Plain HTML and inline SVG, no scripts or external assets, so the page opens from a CI
artifact or a file path. Styling stays minimal until the design pass.
"""
from __future__ import annotations

import html

from .gate import Verdict
from .results import BUDGET_MS, Boot


def _plot(series: list[tuple[str, list[Boot], str]], budget_ms: float, w: int = 760, h: int = 300) -> str:
    vals = [b.reverse_to_image_ms for _, boots, _ in series for b in boots if b.reverse_to_image_ms is not None]
    top = max([budget_ms * 1.25] + [v * 1.1 for v in vals])
    pad_l, pad_r, pad_t, pad_b = 56, 12, 12, 28
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    n = max([len(boots) for _, boots, _ in series] + [1])

    def x(i: int) -> float:
        return pad_l + (i + 0.5) * pw / n

    def y(v: float) -> float:
        return pad_t + ph - v / top * ph

    parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
             f'aria-label="Reverse-to-image time for each boot, with the {budget_ms / 1000:.1f} s budget line">']
    for t in range(0, int(top) + 1, 500):
        parts.append(f'<line x1="{pad_l}" x2="{w - pad_r}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="#e5e5e5"/>'
                     f'<text x="{pad_l - 6}" y="{y(t) + 4:.1f}" font-size="11" text-anchor="end">{t / 1000:.1f} s</text>')
    parts.append(f'<line x1="{pad_l}" x2="{w - pad_r}" y1="{y(budget_ms):.1f}" y2="{y(budget_ms):.1f}" '
                 f'stroke="#b00" stroke-dasharray="6 4"/>'
                 f'<text x="{w - pad_r}" y="{y(budget_ms) - 5:.1f}" font-size="11" text-anchor="end" fill="#b00">'
                 f'FMVSS 111 budget, {budget_ms / 1000:.1f} s</text>')
    for name, boots, colour in series:
        for i, b in enumerate(boots):
            v = b.reverse_to_image_ms
            if v is None:
                parts.append(f'<text x="{x(i):.1f}" y="{pad_t + 10}" font-size="10" text-anchor="middle" fill="{colour}">'
                             f'&#215;<title>{html.escape(name)} boot {b.index}: no image</title></text>')
                continue
            parts.append(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="2.6" fill="{colour}">'
                         f'<title>{html.escape(name)} boot {b.index}: {v:.0f} ms</title></circle>')
    parts.append(f'<text x="{pad_l + pw / 2:.0f}" y="{h - 6}" font-size="11" text-anchor="middle">'
                 f'cold boot, in order (n = {n})</text></svg>')
    return "".join(parts)


def _summary_row(label: str, s) -> str:
    if s is None:
        return ""
    f = lambda v: "n/a" if v is None else f"{v:.0f} ms"
    return (f"<tr><th>{html.escape(label)}</th><td>{s.within} of {s.n}</td><td>{f(s.worst_ms)}</td>"
            f"<td>{f(s.p99_ms)}</td><td>{f(s.median_ms)}</td><td>{s.wilson_low:.3f} to {s.wilson_high:.3f}</td></tr>")


def render(verdict: Verdict, cand: list[Boot], base: list[Boot] | None, meta: dict,
           budget_ms: float = BUDGET_MS) -> str:
    ok = verdict.passed
    head = "Passes: the rear camera stays on time" if ok else "Blocked: this change makes the rear camera late"
    series = []
    if base:
        series.append(("main", base, "#888"))
    series.append(("this change", cand, "#1a7f37" if ok else "#b00"))
    reasons = "".join(f"<li>{html.escape(r)}</li>" for r in verdict.reasons) or "<li>Every boot showed the image within budget.</li>"
    guilty = ""
    if verdict.guilty:
        guilty = "<h2>Caused by</h2><ul>" + "".join(
            f"<li><code>{html.escape(g['change'])}</code>: worst {g['summary']['worst_ms'] or 0:.0f} ms, "
            f"{g['summary']['within']} of {g['summary']['n']} on time</li>" for g in verdict.guilty) + "</ul>"
    if verdict.cleared:
        guilty += "<h2>Checked and cleared</h2><ul>" + "".join(
            f"<li><code>{html.escape(c['change'])}</code></li>" for c in verdict.cleared) + "</ul>"
    m = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in meta.items())
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Backing Event: {'pass' if ok else 'blocked'}</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;max-width:820px;margin:24px auto;padding:0 16px;color:#111}}
.verdict{{font-size:24px;font-weight:600;color:{'#1a7f37' if ok else '#b00'}}}
table{{border-collapse:collapse;margin:12px 0}}th,td{{padding:4px 10px;border-bottom:1px solid #eee;text-align:left}}
code{{background:#f4f4f4;padding:1px 4px}}svg{{max-width:100%;height:auto}}</style></head>
<body>
<p class="verdict" data-verdict="{'pass' if ok else 'blocked'}">{head}</p>
<ul class="reasons">{reasons}</ul>
{guilty}
<h2>Reverse to image, every boot</h2>
{_plot(series, budget_ms)}
<table><tr><th></th><th>On time</th><th>Worst</th><th>p99</th><th>Median</th><th>95% interval, on-time share</th></tr>
{_summary_row('main', verdict.base)}{_summary_row('this change', verdict.cand)}</table>
<h2>How this was measured</h2>
<p>Each boot is a cold start of the QNX image in QEMU. Reverse is selected 4.0 to 6.0 s after power-on, as in the
FMVSS 111 S14.2 test procedure, and the time from reverse to the first frame posted is read from the target's own clock.
QEMU leaves out real flash load times and camera link lock-up, so these are relative numbers for catching regressions,
not hardware timings.</p>
<table>{m}</table>
</body></html>
"""
