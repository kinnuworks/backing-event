# Backing Event

Backing Event boots a QNX head-unit image hundreds of times and blocks any change that makes the rear camera late, naming the build-file line that caused it.

It needs QNX because the answer it checks for is a time. US rule FMVSS 111 wants the rear image on screen within 2.0 seconds of the driver selecting reverse, and QNX lets a boot image start the camera path first, in a fixed order, with message passing that hands the camera chain the priority of the display waiting on it.

Status: the host side (runner, gate, report, CLI) runs and is tested against a stand-in target. The QNX image is being built for QEMU. No numbers from a real QNX boot are in this repo yet.

## Try it in 30 seconds

```bash
git clone https://github.com/kinnuworks/backing-event && cd backing-event
./check.sh
```

`check.sh` runs the whole gate loop against a stand-in target (`host/targets/selftest.json`, a test double that prints the same timing lines as the QNX image). One change passes; one that adds a slow job ahead of the camera is blocked:

```
BLOCKED: worst case regressed from 52 ms to 871 ms (tolerance 100 ms)
  caused by added (line 7): migrate-db slow &
```

Those milliseconds come from the stand-in, not from QNX.

## Why this exists

Software changes keep making rear cameras late or blank, and today owners and NHTSA find out before the build does:

- Tesla recall 26V283: after firmware 2026.8.6, camera streams could fail to reach the main computer for up to 11 seconds after power-up, on 218,868 vehicles ([NHTSA report](https://static.nhtsa.gov/odi/rcl/2026/RCLRPT-26V283-7135.pdf)).
- Ford recall 25V-315: the rear-view image may be frozen, missing or delayed, on 1,076,138 vehicles, from a sequencing fault in SYNC software (NHTSA).
- Stellantis recall 26V531: radio software may keep the rear-view image from displaying, on 844,028 vehicles (NHTSA).

## How it works

1. **The image.** A QNX 8.0 build file starts the camera chain first: `gear` (the transmission signal), `rearcam` (camera frames in a shared-memory ring) and `rearview` (a Screen window, set up before reverse). The rest of the system starts after.
2. **The boots.** `backing-event run` cold-boots the image in QEMU. Reverse is selected 4.0 to 6.0 seconds after power-on, as in the FMVSS 111 S14.2 test, at a seeded random instant. The target stamps reverse and the first posted frame on its own clock.
3. **The gate.** `backing-event gate` boots the main build and the candidate. The candidate fails if any boot misses 2.0 s, shows no image, or its worst case is more than 100 ms slower than main's. On a failure it applies each changed build-file line to main on its own, boots it, and names the lines that fail alone.
4. **The report.** One HTML page: the verdict, the guilty line, and every boot plotted against the 2.0 s line.

## How it uses QNX

- **Message passing with priority inheritance** ([target/gear.c](target/gear.c)): `rearview` sends `gear` a request and stays reply-blocked until reverse arrives. The kernel runs `gear` at the waiting client's priority.
- **The global name service** (`name_attach`, `name_open`) connects the three programs without fixed paths.
- **Shared memory** ([target/rearcam.c](target/rearcam.c)): the camera writes frames to a ring the display maps read-only.
- **Screen** ([target/rearview.c](target/rearview.c)): the window and buffers exist before reverse, so the first frame is one copy and one post.
- **mkifs build files** are what the gate reads, diffs and boots.

## What doesn't work yet

- No QNX boot numbers yet; the QNX image and its QEMU target are in progress.
- QEMU leaves out flash load time and the camera's link lock-up, so its numbers can catch regressions between builds but are not hardware timings.
- Without a clip file the camera draws a labelled test pattern.

## Licence

Apache-2.0
