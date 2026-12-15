# Backing Event

![Backing Event blocking a change: ten QNX cold boots show the rear camera 3.2 to 4.6 s after reverse, above the dashed FMVSS 111 2.0 s line, and the gate names the build-file line that caused it](design/out/readme-hero.png)

Backing Event boots a QNX 8.0 head-unit image over and over, selects reverse the way the FMVSS 111 test does, and blocks any build change that makes the rear camera late, naming the start-up line that caused it.

It needs QNX because the thing it checks is a time. US rule FMVSS 111 wants the rear image on screen within 2.0 seconds of the driver selecting reverse. A QNX boot image can start the camera path from its own start-up script before the disks mount, and QNX message passing runs the gear service at the priority of the display waiting on it.

**Where it stands.** Evidence, stated plainly: no real users yet; it was built for this hackathon. Instead: our own test boots of the QNX 8.0 image in QEMU (x86_64, software emulation), on seeded changes we wrote, modelled on the recalls below. Each one reruns from the repo with one command.

- Claim: the camera-first image shows the rear image within 2.0 s of reverse. Evidence type: our own test boots in QEMU, not real users. Result: 200 of 200 cold boots within 2.0 s (95% Wilson interval 98.1% to 100%): median 21 ms, worst 36 ms from reverse to the first frame posted, timed on the host. Rerun: `evidence/run_seeded.sh`.
- Claim: the gate blocks a change that makes the rear camera late, and names the line. Evidence type: our own test boots in QEMU, not real users. Result: 3 of 3 seeded regressions blocked, each with its line named (95% Wilson interval 43.9% to 100%). The worst: `waitfor /dev/hd0 10` ahead of the camera took the worst case from 25 ms to 6.27 s, with 10 of 10 boots over 2.0 s. Rerun: `evidence/run_seeded.sh`.
- Claim: clean changes pass. Result: 2 of 3 passed (95% Wilson interval 20.8% to 93.9%). The third, an 8-second migration at priority 5 started after the camera, was blocked: the worst case rose from 29 ms to 136 ms on the host clock, over the 100 ms tolerance (21 ms to 56 ms on the guest's own clock). Rerun: `evidence/run_seeded.sh`.
- The camera chain is armed 0.6 s after power-on, before the system disks mount.

Limits: n is small (3 and 3, 10 boots per side), the changes are ours, and QEMU is not a car (see "What doesn't work yet"). A first run on a heavily loaded host is reported in [evidence/EVAL_PLAN.md](evidence/EVAL_PLAN.md) with what changed after it.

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
