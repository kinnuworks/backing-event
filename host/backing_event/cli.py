"""backing-event: boot a QNX image many times and gate build-file changes on rear-camera timing.

  backing-event run    --target T --image I -n N --out boots.json
  backing-event gate   --target T --base main.build --cand pr.build -n N --out verdict/
  backing-event report --cand boots.json [--base boots.json] --out report.html
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from . import buildfile, gate, report, results, runner


def _progress(b: results.Boot) -> None:
    v = b.reverse_to_image_ms
    shown = "no image" if v is None else f"{v:.0f} ms"
    print(f"boot {b.index:4d}: reverse at {b.reverse_after_power_s:.2f} s, image {shown}", file=sys.stderr)


def cmd_run(a) -> int:
    t = runner.load_target(a.target)
    boots = runner.run(t, a.image, a.n, start=a.start, log_dir=a.logs, progress=_progress)
    results.save(a.out, boots, {"target": a.target, "image": a.image, "n": a.n})
    s = results.summarise(boots)
    print(json.dumps(s.to_json()))
    return 0


def _boot_buildfile(t: dict, text: str, work: str, name: str, n: int, start: int) -> list[results.Boot]:
    os.makedirs(work, exist_ok=True)
    bf = os.path.join(work, f"{name}.build")
    img = os.path.join(work, f"{name}.ifs")
    with open(bf, "w") as f:
        f.write(text)
    runner.build_image(t, bf, img)
    return runner.run(t, img, n, start=start, log_dir=os.path.join(work, f"{name}-logs"), progress=_progress)


def cmd_gate(a) -> int:
    t = runner.load_target(a.target)
    with open(a.base) as f:
        base_text = f.read()
    with open(a.cand) as f:
        cand_text = f.read()
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    base = _boot_buildfile(t, base_text, a.out, "base", a.n, 0)
    cand = _boot_buildfile(t, cand_text, a.out, "cand", a.n, 0)
    v = gate.judge(cand, base, tolerance_ms=a.tolerance)
    chs = buildfile.changes(base_text, cand_text)
    if not v.passed and chs:
        def run_change(ch):
            only = buildfile.apply_only(base_text, cand_text, ch)
            safe = f"change-{(ch.new_line or ch.old_line):04d}"
            return _boot_buildfile(t, only, a.out, safe, a.attr_n, 0)
        v = gate.attribute(v, chs, run_change, tolerance_ms=a.tolerance)
    meta = {"target": a.target, "base": a.base, "candidate": a.cand, "boots per build": a.n,
            "boots per change (attribution)": a.attr_n, "wall time": f"{time.time() - t0:.0f} s"}
    results.save(os.path.join(a.out, "base.json"), base, meta)
    results.save(os.path.join(a.out, "cand.json"), cand, meta)
    with open(os.path.join(a.out, "verdict.json"), "w") as f:
        json.dump(v.to_json(), f, indent=1)
    with open(os.path.join(a.out, "report.html"), "w") as f:
        f.write(report.render(v, cand, base, meta))
    print(("PASS" if v.passed else "BLOCKED") + ": " + "; ".join(v.reasons or ["on time"]))
    for g in v.guilty:
        print("  caused by " + g["change"])
    return 0 if v.passed else 1


def cmd_report(a) -> int:
    meta, cand = results.load(a.cand)
    base = results.load(a.base)[1] if a.base else None
    v = gate.judge(cand, base)
    with open(a.out, "w") as f:
        f.write(report.render(v, cand, base, meta))
    print(a.out)
    return 0


def _boots(text: str) -> int:
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("needs at least 1 boot; with none there is no evidence")
    return n


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="backing-event", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="boot one image n times")
    r.add_argument("--target", required=True)
    r.add_argument("--image", required=True)
    r.add_argument("-n", type=_boots, default=20)
    r.add_argument("--start", type=int, default=0)
    r.add_argument("--logs")
    r.add_argument("--out", required=True)
    r.set_defaults(fn=cmd_run)
    g = sub.add_parser("gate", help="compare a candidate build file with the base")
    g.add_argument("--target", required=True)
    g.add_argument("--base", required=True)
    g.add_argument("--cand", required=True)
    g.add_argument("-n", type=_boots, default=20)
    g.add_argument("--attr-n", type=_boots, default=5)
    g.add_argument("--tolerance", type=float, default=100.0)
    g.add_argument("--out", required=True)
    g.set_defaults(fn=cmd_gate)
    rp = sub.add_parser("report", help="write the HTML report from saved boots")
    rp.add_argument("--cand", required=True)
    rp.add_argument("--base")
    rp.add_argument("--out", required=True)
    rp.set_defaults(fn=cmd_report)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
