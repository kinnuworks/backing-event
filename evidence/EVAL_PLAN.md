# Evaluation plan

This plan is written and committed before any evaluation run. The commit hash and time of this file show that the question, the data, the baseline and the success rule were fixed before any result existed. If something has to change after a run, the change goes under "Changes after the first run" with its reason, and the original lines stay as they were.

There are no real users in this evaluation. Nobody was recruited, messaged or contacted for it, and our own traffic counts as testing, never as usage.

## Question
Does Backing Event's gate catch rear-camera timing regressions modelled on public recalls before merge, without flagging clean changes, and does the camera-first QNX 8.0 image keep reverse-to-image within the FMVSS 111 2.0 s budget across repeated cold boots?

## Metric and threshold
- Metric 1 (budget): k of n cold boots where reverse-to-first-frame (reverse selected 4.0-6.0 s after power-on, per FMVSS 111 S14.2; time from the reverse event to the first frame posted, on the guest's ClockCycles clock) is at most 2.0 s; plus worst case and p99.
- Metric 2 (detection): k of n seeded regressions blocked by the gate (recall patterns: camera service started late or stalled after an update, a hog that blocks the feed, a frozen stream), and k of n clean changes passed.
- Threshold: Metric 1: n = 200 boots, all within 2.0 s and the low end of the Wilson 95% interval for k/n above 0.98. Metric 2: every seeded regression blocked and no clean change flagged, reported as k of n with Wilson intervals.
- Interval: 95%, from `python3 evidence/interval.py` (Wilson for k of n, bootstrap for a mean or a difference)

## Data
- Dataset: our own boot runs of the QNX 8.0 image under QEMU (generated, not real vehicles). Camera frames from a public-domain or CC-licensed rear-camera video clip (named in the README with its licence).
- Version or hash: the commit of the build files and harness; SHA-256 of the clip recorded in the rerun script.
- Split: seeded regressions are written as a held-out set (evidence/seeded/) before the gate's attribution logic is tuned; the gate is developed on a separate dev set of 3 changes only.

## Baseline
- Whose: (a) the legal line, FMVSS 111 S6.2.3, 2.0 s (https://www.law.cornell.edu/cfr/text/49/571.111); (b) QNX's default mkqnximage QEMU image with the same app started at the end of its startup script (the out-of-the-box order); (c) the failure the recalls describe: up to 11 s after an OTA build (Tesla 26V283, NHTSA).

## Success rule
Success: Metric 1 meets its threshold on the camera-first image and its worst case is below baseline (b)'s worst case; Metric 2 blocks every held-out seeded regression and passes every clean change. Anything else is reported as it came out, failures next to successes.

## Models and seeds
- Models: none in the measured system.
- Seeds: reverse instant drawn uniformly in [4.0, 6.0] s with seed 20261215 (boot i uses seed 20261215+i).

## How results are reported
Every result names its kind at first mention, gives n, the source, the period and a 95% interval, and links its rerun command and commit. Measured numbers and estimates are kept apart, and failures are shown next to successes.

| Kind | Label at first mention | Travels with the number | Never used for this kind |
|---|---|---|---|
| Replay on public data | Back-test on public data (<dataset>, <years>) | n records, source and licence, period, whose baseline, 95% interval, rerun command and commit | `users`, `patients helped`, `customers`, `pilot`, `deployed with`, `proven`, `clinically validated` |
| Estimate from a replay | Estimate, not an observed result | the assumptions, and the data fields used to price it | `impact achieved`, `saved X hours for users`, `lives saved` |
| Real public system | Test transactions from wallets we control (addresses listed), or replayed in our own forks | counts, links, addresses | `users`, `volume`, `traction` |
| Break test | Our own break test (we tried to make it fail) | what we tried, how many attempts, what broke and what we fixed | `users`, `testers`, `validated` |

The README and the submission text open their evidence section with one line before any number:

> Evidence, stated plainly: no real users yet; it was built for this hackathon. Instead: <a back-test on <dataset> against <published baseline>>, <test transactions from wallets we control>, <our own break test of <the main claim>>. Each one reruns from the repo with one command.

Then one card per claim:

> Claim: <product> <does k of n <cases>> at <budget>.
> Evidence type: <label from the table above>, not real users.
> Data: <dataset, link, licence>, <period>, <n rows>. Baseline: <source> scores <x> on the same split.
> Result: <y> (95% interval <a> to <b>).
> Rerun: `<command>` at commit <hash>. Limits: <historical data, no live behaviour; any specific skew>.

Then a short limits paragraph, in numbers: zero real users, the interval, the data's years, and the next real test, with the metric and threshold that would change the conclusion.

## Changes after the first run
- 2026-12-15, before any evaluation run (only a 5-boot smoke run existed): reverse-to-image is timed on the host clock, from the moment the harness sends reverse on the gear line to the moment the first frame line after reverse reaches the host, instead of on the guest's clock. Why: FMVSS 111 counts from the start of the backing event, so a target that is still booting or notices reverse late must be charged; the guest clock alone would hide that. The guest's own stamps are still recorded next to every host number.
- 2026-12-15, before any evaluation run: the frozen-stream pattern is not in the seeded set; the gate measures the first frame after reverse, not whether later frames keep changing. It is listed under what doesn't work yet.
- 2026-12-15: no public rear-camera clip is used yet; the camera publishes a labelled test pattern (target/rearcam.c), so no clip hash applies.
- 2026-12-15 ~16:30-17:00 IST, first evaluation run (run 1), stopped part-way and kept as it came out in `out/evidence-run1/` (not in git; summary in the README): it blocked all three clean changes, so it fails the success rule. Two causes, both in the harness, not the gate rule: (1) the QNX console sometimes puts a flow-control byte (XON, 0x11) in front of the frame line, and the parser missed those lines, logging boots that did show an image as "no image"; (2) the Mac ran at a 1-minute load average of about 44 (other jobs), and software emulation slowed down with it: main's own worst case went from 95 ms in the smoke run to 1352 ms. Changes for run 2: the parser reads timing lines after control bytes (tests in host/tests); each boot waits up to 10 minutes for the host's 1-minute load to fall under 8.0 (10-core Mac) and records the load it started at. The gate rule (2.0 s budget, no missing image, worst case at most 100 ms slower than main) and the held-out seeded changes are unchanged.
- 2026-12-15 ~18:15 IST, after run 2 and before baseline (b) was measured: baseline (b) showed no image in any boot, because reverse was one byte sent 4.0-6.0 s after power-on, and the app-last image's gear-line driver only starts about 20 s in, so the byte was lost. A gear selector stays in reverse, and its state repeats on a vehicle bus, so the harness now holds reverse: it repeats the signal every 20 ms from the moment of selection, and timing still counts from the first one. The image also carries target/becapture (a Screen grab for the record), which the timed chain does not start. Run 3 repeats every measurement on this harness: the six seeded changes, the 200-boot budget run and baseline (b). Run 2's numbers stay in the ledger as run 2.
- 2026-12-15 ~19:45 IST, during run 3's baseline (b): other jobs held the Mac at a load average of about 24, and each baseline boot waited the full 10 minutes for a quiet host. Baseline (b)'s first three boots showed the image 18.0 to 29.7 s after reverse, about a thousand times the emulation noise, so its boots no longer wait for a quiet host, and n is 10 instead of 20. Each boot still records its host load. The camera-first measurements are unchanged.
