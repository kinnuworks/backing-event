#!/usr/bin/env bash
# Copies the results of evidence/run_seeded.sh and evidence/run_baseline.sh from out/evidence
# into evidence/results/ so they can be read without QNX: each gate verdict, report page and
# boot table, the budget run's boots, baseline (b)'s boots, and one raw console log per run.
set -euo pipefail
cd "$(dirname "$0")/.."
src=out/evidence; dst=evidence/results; rm -rf "$dst"; mkdir -p "$dst"
for c in evidence/seeded/*.sh; do
  n=$(basename "$c" .sh); mkdir -p "$dst/$n"
  cp "$src/$n.txt" "$dst/$n/gate.txt"
  for f in verdict.json base.json cand.json report.html; do [ -f "$src/$n/$f" ] && cp "$src/$n/$f" "$dst/$n/"; done
  [ -f "$src/$n/cand-logs/boot-0000.log" ] && tr -d '\r' < "$src/$n/cand-logs/boot-0000.log" > "$dst/$n/cand-boot-0000.log"
done
mkdir -p "$dst/budget" "$dst/baseline-app-last"
cp "$src/budget.json" "$dst/budget/boots.json"; tr -d '\r' < "$src/budget-logs/boot-0000.log" > "$dst/budget/boot-0000.log"
cp "$src/baseline-app-last.json" "$dst/baseline-app-last/boots.json"
tr -d '\r' < "$src/baseline-app-last-logs/boot-0000.log" > "$dst/baseline-app-last/boot-0000.log"
du -sh "$dst"
