"""QNX smoke check for ./check.sh (real QNX 8.0, not the test double).

1. The target programs build with the QNX SDP 8.0 compiler (qcc, x86_64, -Werror).
2. The camera-first image is rebuilt when any target source is newer than it.
3. One cold boot in QEMU with the seeded reverse instant shows the first frame after reverse
   within the FMVSS 111 2.0 s budget, timed on the host clock, after the same quiet-host wait
   as the evidence runs (at most 3 minutes here).
Fails loudly if the QNX VM or SDP is missing.
"""
import glob
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "host"))
from backing_event import runner  # noqa: E402

TARGET = os.path.join(ROOT, "host/targets/qnx-x86_64.json")
IMAGE = os.path.join(ROOT, "out/check-image")
CHAIN = os.path.join(ROOT, "target/image/common/be_chain.sh")


def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"qnx_smoke: FAILED: {cmd}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r.stdout


def main():
    sh("orb run -m qnx bash -c 'source ~/qnx800/qnxsdp-env.sh >/dev/null && cd " + ROOT +
       "/target && make ARCH=x86_64 CFLAGS=\"-O2 -Wall -Wextra -Werror -std=gnu11\"'")
    sources = glob.glob(os.path.join(ROOT, "target/*.[ch]")) + glob.glob(os.path.join(ROOT, "target/image/**/*"), recursive=True) \
        + glob.glob(os.path.join(ROOT, "target/build/x86_64/*"))
    newest = max(os.path.getmtime(p) for p in sources if os.path.isfile(p))
    stamp = os.path.join(IMAGE, "ifs.bin")
    t = runner.load_target(TARGET)
    if not os.path.exists(stamp) or os.path.getmtime(stamp) < newest:
        runner.build_image(t, CHAIN, IMAGE)
    # Same quiet-host wait as the evidence runs (emulation slows with host load), capped for a check.
    t["quiet_wait_s"] = min(t.get("quiet_wait_s", 600), 180)
    b = runner.run(t, IMAGE, 1)[0]
    v = b.reverse_to_image_ms
    if v is None or not b.within_budget or b.faults:
        sys.exit(f"qnx_smoke: FAILED: reverse-to-image {v}, faults {b.faults}, host load {b.host_load}")
    print(f"qnx_smoke: QNX 8.0 camera-first image: reverse at {b.reverse_after_power_s:.2f} s, "
          f"first frame {v:.0f} ms later (host clock; target clock {b.target_reverse_to_image_ms:.0f} ms)")


if __name__ == "__main__":
    main()
