#!/usr/bin/env bash
# Baseline (b) from evidence/EVAL_PLAN.md: the same camera chain started where an app normally
# goes in QNX's stock mkqnximage QEMU image, at the end of its startup (post_startup.sh), then
# N cold boots with reverse selected 4.0-6.0 s after power-on, as for the camera-first image.
#   evidence/run_baseline.sh [boots, default 20]
# Needs QNX SDP 8.0 in the "qnx" VM (see README). Results go to out/evidence/baseline-app-last*.
set -euo pipefail
cd "$(dirname "$0")/.."
N=${1:-10}; out=out/evidence; mkdir -p "$out"; root=$(pwd)
orb run -m qnx bash -c "source ~/qnx800/qnxsdp-env.sh >/dev/null && $root/target/image/mkimage.sh app-last x86_64 $root/$out/app-last.work $root/target/image/common/be_chain.sh >/dev/null"
rm -rf "$out/app-last-image" && cp -r "$out/app-last.work/out" "$out/app-last-image"
# Baseline (b) lands 18-30 s after reverse, far above emulation noise, so its boots do not wait
# for a quiet host (a temporary copy of the target without quiet_load).
python3 -c 'import json,sys; t=json.load(open("host/targets/qnx-x86_64.json")); t.pop("quiet_load",None); json.dump(t,open(sys.argv[1],"w"))' "$out/target-anyload.json"
PYTHONPATH=host python3 -m backing_event.cli run --target "$out/target-anyload.json" --image "$out/app-last-image" \
  -n "$N" --out "$out/baseline-app-last.json" --logs "$out/baseline-app-last-logs" 2> "$out/baseline-app-last.txt"
tail -n 2 "$out/baseline-app-last.txt"
