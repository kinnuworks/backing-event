# Backing Event

[![host tests](https://github.com/kinnuworks/backing-event/actions/workflows/host-tests.yml/badge.svg)](https://github.com/kinnuworks/backing-event/actions/workflows/host-tests.yml)

![Backing Event blocking a change: on main the rear camera shows 18 to 36 ms after reverse; with the line `waitfor /dev/hd0 10` added, all ten QNX cold boots take 5.4 to 6.7 s, above the dashed FMVSS 111 2.0 s line, and the gate names that line](design/out/readme-hero.png)

Backing Event boots a QNX 8.0 head-unit image over and over, selects reverse the way the FMVSS 111 test does, and blocks any build change that makes the rear camera late, naming the start-up line that caused it.

It needs QNX because the thing it checks is a time: US rule FMVSS 111 wants the rear image on screen within 2.0 seconds of the driver selecting reverse.

**Why QNX and not any OS.** FMVSS 111 is a deadline, and two things in this repo decide whether it is met. Both are QNX features, and both are measured here:

- *The boot image starts the camera first.* The camera chain runs from the QNX boot image's own start-up script, before the disks mount. Across the 200 boots it was ready a median 0.29 s after boot on the QNX monotonic clock (worst 1.12 s). Started last, where an app goes in the stock image, the same programs showed no image within 40 s in 10 of 10 boots.
- *Priority decides who waits.* QNX schedules strictly by priority. The same 8-second migration job passes at priority 5, below the camera chain, and is blocked at priority 40, above it, where the camera went from 23 ms to 4.73 s. `rearview` waits on `gear` through QNX message passing, so `gear` runs at its client's priority. Because the outcome follows from the priorities, the gate can name the line that broke it.

Both comparisons are QNX against QNX: the same programs with and without these features. We have not run the camera chain on another operating system, so we make no measured claim about one.

**What it found on QNX 8.0 (in QEMU):**

- The camera-first image showed the rear image within 2.0 s of reverse in 200 of 200 cold boots, median 22 ms.
- Three seeded regressions were all blocked, each with its start-up line named. Worst case over 10 boots each, against 23 to 36 ms on main:

  | Seeded change | Line named | Worst case |
  |---|---|---|
  | 8 s migration at priority 40, started before the display | 12 | 4.73 s |
  | the camera waits for the disk, `waitfor /dev/hd0 10` (pictured above) | 10 | 6.74 s |
  | the same migration, started after the display | 13 | 4.70 s |

  The gate then boots each changed line alone on main, 3 boots per line, to name it; those runs have their own worst cases (6.43 s for `waitfor`).
- The same camera chain started last, where an app goes in the stock image, missed 2.0 s in 10 of 10 boots.
- Raw console logs with the timing lines, every boot table and every report page: [evidence/results](evidence/results) ([its README](evidence/results/README.md) lists each result).

### Evidence

Evidence, stated plainly: no real users yet; it was built for this hackathon. Instead: our own test boots of the QNX 8.0 image in QEMU (x86_64, software emulation), on seeded changes we wrote, modelled on the recalls below. Each one reruns from the repo with one command, and the results, report pages and console logs are in [evidence/results](evidence/results).

- Claim: the camera-first image shows the rear image within 2.0 s of reverse. Evidence type: our own test boots in QEMU, not real users. Result: 200 of 200 cold boots within 2.0 s (95% Wilson interval 98.1% to 100%); median 22 ms, p99 132 ms, worst 600 ms, timed on the host from reverse to the first frame posted. Rerun: `evidence/run_seeded.sh`.
- Claim: the gate blocks a change that makes the rear camera late, and names the line. Evidence type: our own test boots in QEMU, not real users. Result: 3 of 3 seeded regressions blocked, each with its line named (95% Wilson interval 43.9% to 100%): an 8-second migration at priority 40 (above the camera chain) started before or after the display, and the camera waiting for the disk. Rerun: `evidence/run_seeded.sh`.
- Claim: clean changes pass. Result: 3 of 3 passed (95% Wilson interval 43.9% to 100%), including the same 8-second migration at priority 5, below the camera chain. In an earlier run that one was blocked (29 ms to 136 ms, over the 100 ms tolerance), so under emulation it sits close to the line. Rerun: `evidence/run_seeded.sh`.
- Baseline (b), the out-of-the-box order: the chain started from the stock image's post-start script, 10 boots on a busy host. 0 of 10 showed an image within the 40 s each boot is given. Rerun: `evidence/run_baseline.sh`.

Limits: zero real users; n is 3 and 3 for the seeded changes (10 boots per side), 200 for the budget run and 10 for the baseline; the changes are ours; QEMU is not a car, and its tail moves with the load on the machine running it (an earlier 200-boot run had a worst case of 36 ms). A first run on an overloaded host, and every change after it, is in [evidence/EVAL_PLAN.md](evidence/EVAL_PLAN.md).

## Try it in 30 seconds

Without QNX, the gate loop runs against a stand-in target:

```bash
git clone https://github.com/kinnuworks/backing-event && cd backing-event
python3 host/tests/test_backing_event.py
```

One change passes. One that adds a slow job ahead of the camera is blocked and named:

```
BLOCKED: worst case regressed from 56 ms to 869 ms (tolerance 100 ms)
  caused by added (line 7): migrate-db slow &
```

Those milliseconds come from the stand-in (`host/tests/fake_target.py`), not from QNX. With QNX SDP 8.0 installed, `./check.sh` also builds the target programs with `qcc` and boots the real image once.

## Why this exists

Software changes keep making rear cameras late or blank, and owners and NHTSA find out before the build does:

- Tesla recall 26V283: after firmware 2026.8.6, camera streams could fail to reach the main computer for up to 11 seconds after power-up, on 218,868 vehicles ([NHTSA report](https://static.nhtsa.gov/odi/rcl/2026/RCLRPT-26V283-7135.pdf)).
- Ford recall 25V-315: the rear-view image "may be frozen, missing, or delayed", on 1,076,138 vehicles, from a sequencing fault in SYNC software (NHTSA).
- Stellantis recall 26V531: radio software may keep the rear-view image from displaying, on 844,028 vehicles (NHTSA).

## How it works

1. **The image.** [target/image/mkimage.sh](target/image/mkimage.sh) builds a QNX 8.0 QEMU image with `mkqnximage` and adds the camera chain ([target/image/common/be_chain.sh](target/image/common/be_chain.sh)) to the boot image's start-up script, ahead of `startup.sh`. The chain starts the gear-line serial driver, `gear`, Screen on a virtual display, `rearcam` and `rearview`, in that order.
2. **The boots.** `backing-event run` cold-boots the image in QEMU with `-snapshot`, so every boot starts from the same disk. Reverse goes down a second UART at a seeded instant 4.0 to 6.0 seconds after power-on, as in the FMVSS 111 S14.2 procedure. Reverse-to-image is timed on the host, from the moment reverse is sent to the moment the target reports the first frame posted after it. A slow boot counts against the budget, as it would in a car. The target's own timestamps are kept next to each host number.
3. **The gate.** `backing-event gate` boots main and the change. The change fails if any boot misses 2.0 s, shows no image, or has a worst case more than 100 ms slower than main's. It then applies each changed start-up line to main on its own, boots it, and names the lines that fail alone.
4. **The report.** One HTML page: the verdict, the guilty line, and every boot plotted against the 2.0 s line.

## How it uses QNX

- **Boot image start-up script**: the camera chain runs from the IFS start-up script, before the system and data partitions mount ([target/image/common/be_chain.sh](target/image/common/be_chain.sh), snippets in [target/image/common](target/image/common)).
- **Message passing with priority inheritance** ([target/gear.c](target/gear.c), [target/rearview.c](target/rearview.c)): `rearview` sends `gear` a request and stays reply-blocked until reverse arrives. The kernel runs `gear` at the waiting client's priority.
- **Name service** (`name_attach`, `name_open`) connects the programs without fixed paths.
- **Shared memory** ([target/rearcam.c](target/rearcam.c)): the camera writes frames to a ring that the display maps.
- **Screen** ([target/rearview.c](target/rearview.c)): the window and its buffers exist before reverse, so the first frame is one copy, one post and one flush.
- **Priorities** (`on -p`): the held-out changes in [evidence/seeded](evidence/seeded) start the same CPU-heavy migration ([target/migrate.c](target/migrate.c)) below and above the camera's priority.

## Build and run with QNX

- QNX SDP 8.0 (free non-commercial licence from QNX Everywhere), installed with QNX Software Center on a Linux x86_64 host. We use an Ubuntu 24.04 x86_64 VM.
- Toolchain: `qcc -Vgcc_ntox86_64` (gcc 12.2). Target: QNX 8.0 x86_64 under QEMU (`qemu-system-x86_64`, 2 vCPUs, 1 GB).

```bash
source ~/qnx800/qnxsdp-env.sh
make -C target ARCH=x86_64                             # gear, rearcam, rearview, migrate
target/image/mkimage.sh camera-first x86_64 out/img    # image in out/img/out
PYTHONPATH=host python3 -m backing_event.cli run \
  --target host/targets/qnx-x86_64.json --image out/img/out -n 20 --out boots.json
evidence/run_seeded.sh                                 # every number in this README
```

`host/targets/qnx-x86_64.json` holds the QEMU command line and the image build command. Its build command runs inside our VM through `orb run -m qnx`; change that prefix for your own Linux host.

## What doesn't work yet

- This is QEMU with software emulation, not a car. It leaves out flash load and the camera's link lock-up, and its timing moves with host load. The numbers catch regressions between builds; they are not hardware timings.
- No real camera: `rearcam` publishes a labelled test pattern. SDP 8.0 has no QEMU display driver, so Screen composes into a virtual display.
- A frozen stream, where frames stop changing after the first, is not detected yet. The gate checks the first frame after reverse.

## Licence

Apache-2.0
