# Results of run 3 (QNX 8.0 in QEMU, 2026-12-15)

Copied from `out/evidence/` by `evidence/collect.sh` after `evidence/run_seeded.sh` and `evidence/run_baseline.sh`. Every number here is our own test boots of the QNX 8.0 image in QEMU (x86_64, software emulation), not a vehicle and not real users.

| Folder | What it is | Result |
|---|---|---|
| `budget/` | 200 cold boots of the camera-first image, reverse held from 4.0-6.0 s after power-on | 200 of 200 within 2.0 s; median 22 ms, p99 132 ms, worst 600 ms (host clock) |
| `reg-1-migration-before-camera/` | seeded regression: an 8 s migration at priority 40 started before the display | blocked, `on -p 40 migrate -s 8 &` named; worst 23 ms to 4.73 s |
| `reg-2-camera-waits-for-storage/` | seeded regression: the camera waits for the disk | blocked, `waitfor /dev/hd0 10` named; worst 36 ms to 6.74 s |
| `reg-3-migration-after-camera/` | seeded regression: the same migration at priority 40, started after the display | blocked, the line named; worst 26 ms to 4.70 s |
| `clean-1-low-priority-migration/` | the same migration at priority 5, below the camera chain | passed |
| `clean-2-boot-message/` | an extra boot message | passed |
| `clean-3-short-task-after-camera/` | a 0.2 s task after the display | passed |
| `baseline-app-last/` | baseline (b): the same chain started last, where an app goes in the stock image; 10 boots on a busy host (load 23-39) | 0 of 10 on time; no image within the 40 s each boot is given |

Each gate folder has `gate.txt` (the command's output), `verdict.json`, `report.html` (open it in a browser), the boot tables `base.json` and `cand.json`, and one raw console log with the `BE` timing lines.
