#!/usr/bin/env bash
# Reruns the gate evidence on QNX 8.0 in QEMU: every held-out seeded change in evidence/seeded
# against main (target/image/common/be_chain.sh), then N cold boots of the camera-first image.
#   evidence/run_seeded.sh [target json] [boots per side] [boots for the budget run]
# Needs QNX SDP 8.0 (see README). Results go to out/evidence/.
set -uo pipefail
cd "$(dirname "$0")/.."
T=${1:-host/targets/qnx-x86_64.json}; N=${2:-10}; BIG=${3:-200}
out=out/evidence; mkdir -p "$out"
export PYTHONPATH=host
for c in evidence/seeded/*.sh; do
  name=$(basename "$c" .sh)
  echo "== $name"
  python3 -m backing_event.cli gate --target "$T" --base target/image/common/be_chain.sh --cand "$c" \
    -n "$N" --attr-n 3 --out "$out/$name" > "$out/$name.txt" 2>&1
  echo "exit $?"; tail -n 3 "$out/$name.txt"
done
echo "== budget run: $BIG cold boots of the camera-first image"
python3 - "$T" "$out" <<'PY'
import sys
from backing_event import runner
t = runner.load_target(sys.argv[1]); runner.build_image(t, "target/image/common/be_chain.sh", sys.argv[2] + "/main-image")
PY
python3 -m backing_event.cli run --target "$T" --image "$out/main-image" -n "$BIG" --out "$out/budget.json" --logs "$out/budget-logs" 2> "$out/budget.txt"
tail -n 2 "$out/budget.txt"
