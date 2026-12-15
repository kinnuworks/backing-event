"""Renders the gate report from saved QNX results for design work, without booting anything.

    python3 design/preview.py            # writes design/preview/{blocked,pass,blocked-flaky}.html and index.html

States, all real gate results from QNX 8.0 boots in QEMU saved under out/evidence:
  blocked        reg-1: a change the gate blocked and attributed to one build-file line
  pass           clean-3: a change that passed
  blocked-flaky  clean-1: a change blocked with no single line to blame
index.html opens the blocked state; ?state=pass|blocked-flaky|result switches.
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "host"))
from backing_event import report, results  # noqa: E402
from backing_event.gate import Verdict  # noqa: E402
from backing_event.results import Summary  # noqa: E402

EV = os.path.join(ROOT, "out", "evidence")
OUT = os.path.join(ROOT, "design", "preview")
# index.html only: ?state=pass|blocked-flaky|result opens that page, for the screenshot checks.
SCRIPT = """<script>(function(){var s=new URLSearchParams(location.search).get('state');
if(s){location.replace(s+'.html');}})();</script>"""


def _summary(d):
    return Summary(**d) if d else None


def _verdict(path):
    with open(path) as f:
        d = json.load(f)
    return Verdict(passed=d["passed"], reasons=d["reasons"], base=_summary(d["base"]), cand=_summary(d["cand"]),
                   guilty=d.get("guilty", []), cleared=d.get("cleared", []))


def _case(name):
    d = os.path.join(EV, name)
    if not os.path.exists(os.path.join(d, "verdict.json")):
        d = os.path.join(ROOT, "out", "evidence-run1", name)
    meta, cand = results.load(os.path.join(d, "cand.json"))
    _, base = results.load(os.path.join(d, "base.json"))
    return _verdict(os.path.join(d, "verdict.json")), cand, base, meta


def _write(name, page):
    if name == "index.html":
        page = page.replace("</title>", "</title>" + SCRIPT, 1)
    with open(os.path.join(OUT, name), "w") as f:
        f.write(page)


def main():
    os.makedirs(OUT, exist_ok=True)
    cases = {"blocked": os.environ.get("BE_BLOCKED", "reg-1-migration-before-camera"),
             "pass": os.environ.get("BE_PASS", "clean-3-short-task-after-camera"),
             "blocked-flaky": os.environ.get("BE_FLAKY", "clean-1-low-priority-migration")}
    for state, name in cases.items():
        v, cand, base, meta = _case(name)
        page = report.render(v, cand, base, meta)
        _write(state + ".html", page)
        if state == "blocked":
            _write("index.html", page)
        if state == "pass":
            _write("result.html", page)
    # every saved run-2 case, under its own name
    for name in sorted(os.listdir(EV)):
        if os.path.exists(os.path.join(EV, name, "verdict.json")):
            v, cand, base, meta = _case(name)
            _write(name + ".html", report.render(v, cand, base, meta))
    print(OUT)


if __name__ == "__main__":
    main()
