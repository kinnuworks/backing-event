"""Turns the target's serial output into boot records and summary numbers.

The QNX image prints one line per timing event on its console, all on the target's own
monotonic clock (nanoseconds since boot):

    BE camera-ready <ns>
    BE reverse <ns>
    BE frame <ns> <seq>
    BE fault <text>

Reverse-to-image is timed on the host: from the moment the harness selects reverse on the gear
line to the moment the target's `BE frame` line for the first frame after reverse reaches the
host. FMVSS 111 S5.5.3/S6.2.3 count from the start of the backing event ("within 2.0 seconds of
the start of a backing event"), so a target that is still booting, or notices reverse late, is
charged for it. The target's own stamps (`frame - reverse`, one clock) are kept as well, and are
used only when a record has no host stamps.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field

BUDGET_MS = 2000.0  # FMVSS 111 S5.5.3 / S6.2.3


@dataclass
class Boot:
    index: int
    seed: int
    reverse_after_power_s: float          # host-side: when reverse was selected (S14.2: 4.0-6.0 s)
    camera_ready_ns: int | None = None
    reverse_ns: int | None = None
    frame_ns: int | None = None
    faults: list[str] = field(default_factory=list)
    timed_out: bool = False
    host_reverse_ms: float | None = None  # host clock, ms after power-on: 'R' sent on the gear line
    host_frame_ms: float | None = None    # host clock, ms after power-on: the BE frame line arrived
    host_load: float | None = None        # host's 1-minute load average when the boot started

    @property
    def clock(self) -> str:
        return "host" if self.host_reverse_ms is not None and self.host_frame_ms is not None else "target"

    @property
    def target_reverse_to_image_ms(self) -> float | None:
        if self.reverse_ns is None or self.frame_ns is None:
            return None
        return (self.frame_ns - self.reverse_ns) / 1e6

    @property
    def reverse_to_image_ms(self) -> float | None:
        if self.clock == "host":
            if self.frame_ns is None:
                return None
            return self.host_frame_ms - self.host_reverse_ms
        return self.target_reverse_to_image_ms

    @property
    def within_budget(self) -> bool:
        v = self.reverse_to_image_ms
        return v is not None and v <= BUDGET_MS

    def to_json(self) -> dict:
        d = asdict(self)
        d["reverse_to_image_ms"] = self.reverse_to_image_ms
        d["target_reverse_to_image_ms"] = self.target_reverse_to_image_ms
        d["clock"] = self.clock
        return d


_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_BE = re.compile(r"(?<![A-Za-z])BE [a-z].*$")


def be_lines(text: str):
    """Yields each timing line as its fields ("BE", kind, ...). The serial console can put a
    flow-control byte (XON, 0x11) in front of a line, or glue a line to other output with no
    newline between them, so a line is found by its "BE <kind>" start wherever it sits."""
    for raw in text.splitlines():
        m = _BE.search(_CONTROL.sub("", raw))
        if m:
            yield m.group(0).split()


def parse_serial(text: str, index: int, seed: int, reverse_after_power_s: float) -> Boot:
    """Reads one boot's console text. Unknown lines are ignored; malformed BE lines are faults."""
    boot = Boot(index=index, seed=seed, reverse_after_power_s=reverse_after_power_s)
    for parts in be_lines(text):
        line = " ".join(parts)
        try:
            kind = parts[1]
            if kind == "camera-ready":
                boot.camera_ready_ns = int(parts[2])
            elif kind == "reverse":
                if boot.reverse_ns is None:
                    boot.reverse_ns = int(parts[2])
            elif kind == "frame":
                ns = int(parts[2])
                if boot.reverse_ns is not None and ns >= boot.reverse_ns and boot.frame_ns is None:
                    boot.frame_ns = ns
            elif kind == "fault":
                boot.faults.append(" ".join(parts[2:]))
        except (IndexError, ValueError):
            boot.faults.append(f"unreadable line: {line[:80]}")
    return boot


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def percentile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    if not s:
        return float("nan")
    pos = (len(s) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


@dataclass
class Summary:
    n: int
    measured: int
    within: int
    worst_ms: float | None
    p99_ms: float | None
    median_ms: float | None
    spread_ms: float | None
    wilson_low: float
    wilson_high: float
    missing: int

    def to_json(self) -> dict:
        return asdict(self)


def summarise(boots: list[Boot], budget_ms: float = BUDGET_MS) -> Summary:
    vals = [b.reverse_to_image_ms for b in boots if b.reverse_to_image_ms is not None]
    within = sum(1 for v in vals if v <= budget_ms)
    lo, hi = wilson(within, len(boots))
    return Summary(
        n=len(boots),
        measured=len(vals),
        within=within,
        worst_ms=max(vals) if vals else None,
        p99_ms=percentile(vals, 0.99) if vals else None,
        median_ms=percentile(vals, 0.5) if vals else None,
        spread_ms=(max(vals) - min(vals)) if vals else None,
        wilson_low=lo,
        wilson_high=hi,
        missing=len(boots) - len(vals),
    )


def save(path: str, boots: list[Boot], meta: dict) -> None:
    with open(path, "w") as f:
        json.dump({"meta": meta, "boots": [b.to_json() for b in boots]}, f, indent=1)


def load(path: str) -> tuple[dict, list[Boot]]:
    with open(path) as f:
        d = json.load(f)
    boots = []
    for b in d["boots"]:
        b = dict(b)
        for k in ("reverse_to_image_ms", "target_reverse_to_image_ms", "clock"):
            b.pop(k, None)
        boots.append(Boot(**b))
    return d["meta"], boots
