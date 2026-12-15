"""Cold-boots a QNX image in QEMU and times reverse-to-image, the way FMVSS 111 S14.2 does.

Each boot starts with QEMU powered off (a fresh process). After a seeded delay of 4.0 to 6.0 s
from power-on (S14.2 selects reverse 4.0-6.0 s after the driver's door opens; we count from
power-on, which is stricter), the harness sends 'R' down the gear line, a second serial port
the target's gear resource manager reads. The harness stamps on its own clock when it sent 'R'
and when the first frame line after reverse arrived; the target also prints its own stamps.
See results.py for which clock decides.

The QEMU command comes from the target config (targets/*.json), with {image}, {gear} and
{serial} filled in, so the same harness drives an aarch64 image under HVF or an x86_64 image
under TCG with -icount.
"""
from __future__ import annotations

import json
import os
import random
import shlex
import socket
import subprocess
import tempfile
import threading
import time

from . import results
from .results import Boot, parse_serial

SEED_BASE = 20261215


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the repo
HOLD_PERIOD_S = 0.02  # reverse repeats every 20 ms while held


def reverse_delay(seed: int, lo: float = 4.0, hi: float = 6.0) -> float:
    """Seconds after power-on to select reverse. FMVSS 111 S14.2 uses 4.0-6.0 s after the door
    opens; targets may set "reverse_window" only for fast self-tests with a stand-in target."""
    return random.Random(seed).uniform(lo, hi)


def load_target(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def _send_reverse(sock_path: str, at: float, t0: float, stop: threading.Event, sent: list) -> None:
    # The target listens on the gear line; connect early, then send 'R' at the right moment.
    deadline = t0 + 30
    conn = None
    while not stop.is_set() and time.monotonic() < deadline:
        try:
            conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            conn.connect(sock_path)
            break
        except OSError:
            conn.close()
            conn = None
            time.sleep(0.02)
    if conn is None:
        return
    with conn:
        _hold_reverse(conn, at, t0, stop, sent)


def _hold_reverse(conn: socket.socket, at: float, t0: float, stop: threading.Event, sent: list) -> None:
    while not stop.is_set():
        left = t0 + at - time.monotonic()
        if left <= 0:
            break
        time.sleep(min(left, 0.005))
    # The selector stays in reverse, so the signal repeats every HOLD_PERIOD_S, as a gear
    # state does on a vehicle bus; timing counts from the first one.
    while not stop.is_set():
        try:
            conn.sendall(b"R")
        except OSError:
            return
        if not sent:
            sent.append(time.monotonic())
        stop.wait(HOLD_PERIOD_S)


def boot_once(target: dict, image: str, index: int, timeout_s: float = 60.0,
              log_dir: str | None = None) -> Boot:
    seed = SEED_BASE + index
    lo, hi = target.get("reverse_window", [4.0, 6.0])
    at = reverse_delay(seed, lo, hi)
    tmp = tempfile.mkdtemp(prefix="be-")
    gear = os.path.join(tmp, "gear.sock")
    cmd = [part.format(image=image, gear=gear) for part in target["qemu"]]
    stop = threading.Event()
    sent: list[float] = []
    frame_seen_at = None
    t0 = time.monotonic()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, bufsize=0)
    sender = threading.Thread(target=_send_reverse, args=(gear, at, t0, stop, sent), daemon=True)
    sender.start()
    out = bytearray()
    timed_out = True
    saw_reverse = False
    assert proc.stdout is not None
    os.set_blocking(proc.stdout.fileno(), False)
    while time.monotonic() - t0 < timeout_s:
        try:
            chunk = proc.stdout.read(4096)
        except BlockingIOError:
            chunk = None
        if chunk:
            out += chunk
            text = out.decode(errors="replace")
            if "BE reverse" in text:
                saw_reverse = True
            if saw_reverse and _frame_after_reverse(text):
                frame_seen_at = time.monotonic()
                timed_out = False
                break
        elif proc.poll() is not None:
            break
        else:
            time.sleep(0.005)
    stop.set()
    proc.kill()
    proc.wait()
    proc.stdout.close()
    sender.join(timeout=2)
    text = out.decode(errors="replace")
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, f"boot-{index:04d}.log"), "w") as f:
            f.write(text)
    boot = parse_serial(text, index, seed, at)
    boot.timed_out = timed_out
    if sent:
        boot.host_reverse_ms = (sent[0] - t0) * 1e3
        if frame_seen_at is not None:
            boot.host_frame_ms = (frame_seen_at - t0) * 1e3
    if timed_out:
        boot.faults.append(f"no frame after reverse within {timeout_s:.0f} s")
    return boot


def _frame_after_reverse(text: str) -> bool:
    rev = None
    for p in results.be_lines(text):
        if len(p) >= 3:
            if p[1] == "reverse" and rev is None:
                rev = int(p[2]) if p[2].isdigit() else None
            elif p[1] == "frame" and rev is not None and p[2].isdigit() and int(p[2]) >= rev:
                return True
    return False


def run(target: dict, image: str, n: int, start: int = 0, log_dir: str | None = None,
        progress=None, load=None, sleep=None) -> list[Boot]:
    """Boots the image n times. Software emulation runs slower on a busy host, so when the
    target sets quiet_load, each boot first waits (up to quiet_wait_s) for the host's 1-minute
    load average to drop under it. Every boot records the load it started at."""
    load = load or (lambda: os.getloadavg()[0])
    sleep = sleep or time.sleep
    quiet = target.get("quiet_load")
    max_wait = target.get("quiet_wait_s", 600)
    boots = []
    for i in range(start, start + n):
        host_load = load()
        waited = 0
        while quiet is not None and host_load >= quiet and waited < max_wait:
            sleep(10)
            waited += 10
            host_load = load()
        b = boot_once(target, image, i, timeout_s=target.get("timeout_s", 60), log_dir=log_dir)
        b.host_load = round(host_load, 2)
        boots.append(b)
        if progress:
            progress(b)
    return boots


def build_image(target: dict, buildfile: str, out_image: str) -> None:
    """Builds an IFS from a build file with the target's build command (mkifs in the QNX host)."""
    cmd = target["build"].format(buildfile=shlex.quote(os.path.abspath(buildfile)),
                                 out=shlex.quote(os.path.abspath(out_image)),
                                 root=shlex.quote(ROOT))
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"image build failed ({r.returncode}):\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
