#!/usr/bin/env bash
# The checks that prove this project works: tests, typecheck, and the end-to-end script
# that walks the demo path in a real browser against the real API, recording a screen
# video of it. Exits non-zero when anything fails.
#
# Keep it fast enough to run often (a few minutes at most), stop any server it starts
# before it exits, and never make a check pass by skipping, weakening or special-casing it.
set -euo pipefail
cd "$(dirname "$0")"

# Host harness: parser, S14.2 reverse window, build-file diff, gate, report, and the whole
# gate loop against the TEST DOUBLE target (host/targets/selftest.json, never a reported number).
python3 -W error::ResourceWarning host/tests/test_backing_event.py

# Real QNX 8.0: the target programs build with qcc, and one cold boot of the camera-first
# image in QEMU shows a frame after reverse within 2.0 s (host clock).
python3 -I host/tests/qnx_smoke.py

# Evidence labels: once evidence/EVAL_PLAN.md exists, the public text (README, submission text,
# video script) must label every evidence claim for its kind.
if [ -f evidence/EVAL_PLAN.md ] && [ -f evidence_lint.py ]; then
  python3 -I evidence_lint.py
fi

echo "check.sh: host harness and QNX checks passed"
