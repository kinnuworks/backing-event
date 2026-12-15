"""TEST DOUBLE, not QNX. Stands in for `qemu-system-* ...` so the host harness can be tested
without a QNX image: it opens the gear line as a Unix socket server, prints the same BE lines
the real image prints, and makes the first frame slower for each line containing `slow`
that comes before the `rearcam` line in its "image" (the build file, copied as-is), and reads
the gear line late for a `late-gear <s>` line.

usage: fake_target.py <image> <gear-socket>
"""
import os
import socket
import sys
import time

image, gear = sys.argv[1], sys.argv[2]
lines = [l.strip() for l in open(image) if l.strip() and not l.strip().startswith("#")]
slow_before = 0
for l in lines:
    if "rearcam" in l:
        break
    if "slow" in l:
        slow_before += 1
camera_ready_s = 0.05 + 0.6 * slow_before
frame_after_reverse_s = 0.05 if slow_before == 0 else 0.4 * slow_before
if "no-frame" in " ".join(lines):
    frame_after_reverse_s = None
# "late-gear <s>": the gear line is not read until <s> seconds after power-on (a slow boot).
late_gear_s = 0.0
for l in lines:
    p = l.split()
    if len(p) >= 2 and p[0] == "late-gear":
        late_gear_s = float(p[1])
# "deaf-gear <s>": the gear line's driver is not running until <s> s after power-on, and bytes
# that arrive before then are lost (a serial driver started late resets its receive FIFO).
deaf_gear_s = 0.0
for l in lines:
    p = l.split()
    if len(p) >= 2 and p[0] == "deaf-gear":
        deaf_gear_s = float(p[1])

t0 = time.monotonic_ns()
now = lambda: time.monotonic_ns() - t0
srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
srv.bind(gear)
srv.listen(1)
print("fake target: booting (TEST DOUBLE)", flush=True)
conn, _ = srv.accept()
conn.setblocking(False)
ready_at = None
reverse_at = None
while True:
    t = now()
    if ready_at is None and t >= camera_ready_s * 1e9:
        ready_at = t
        print(f"BE camera-ready {t}", flush=True)
    if t < deaf_gear_s * 1e9:
        try:
            conn.recv(64)
        except BlockingIOError:
            pass
    elif reverse_at is None and t >= late_gear_s * 1e9:
        try:
            if conn.recv(1) == b"R":
                reverse_at = t
                print(f"BE reverse {t}", flush=True)
        except BlockingIOError:
            pass
    if reverse_at is not None and ready_at is not None and frame_after_reverse_s is not None:
        start = max(reverse_at, ready_at)
        if t >= start + frame_after_reverse_s * 1e9:
            print(f"BE frame {t} 1", flush=True)
            time.sleep(5)
            os._exit(0)
    time.sleep(0.002)
