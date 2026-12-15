"""The merge gate: does a candidate build file keep the rear camera on time?

A candidate fails when any boot misses the budget (or never shows a frame), or when its
worst case regresses past the base build's worst case by more than the tolerance. On a
failure the gate attributes it: each changed build-file line is applied to the base on its
own, booted, and named when that change alone fails.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .buildfile import Change
from .results import BUDGET_MS, Boot, Summary, summarise


@dataclass
class Verdict:
    passed: bool
    reasons: list[str]
    base: Summary | None
    cand: Summary
    guilty: list[dict] = field(default_factory=list)   # {"change": label, "summary": {...}}
    cleared: list[dict] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "passed": self.passed,
            "reasons": self.reasons,
            "base": self.base.to_json() if self.base else None,
            "cand": self.cand.to_json(),
            "guilty": self.guilty,
            "cleared": self.cleared,
        }


def judge(cand: list[Boot], base: list[Boot] | None = None, budget_ms: float = BUDGET_MS,
          tolerance_ms: float = 100.0) -> Verdict:
    cs = summarise(cand, budget_ms)
    bs = summarise(base, budget_ms) if base else None
    reasons = []
    if not cand:
        reasons.append("no boots: nothing was measured, so nothing can pass")
    if cs.missing:
        reasons.append(f"{cs.missing} of {cs.n} boots showed no image after reverse")
    if cs.measured and cs.within < cs.measured:
        reasons.append(f"{cs.measured - cs.within} of {cs.n} boots over the {budget_ms / 1000:.1f} s budget "
                       f"(worst {cs.worst_ms / 1000:.2f} s)")
    if bs and bs.worst_ms is not None and cs.worst_ms is not None and cs.worst_ms > bs.worst_ms + tolerance_ms:
        reasons.append(f"worst case regressed from {bs.worst_ms:.0f} ms to {cs.worst_ms:.0f} ms "
                       f"(tolerance {tolerance_ms:.0f} ms)")
    return Verdict(passed=not reasons, reasons=reasons, base=bs, cand=cs)


def attribute(verdict: Verdict, changes: list[Change], run_change, budget_ms: float = BUDGET_MS,
              tolerance_ms: float = 100.0) -> Verdict:
    """run_change(change) -> list[Boot] for the base with only that change applied."""
    base_boots = None
    for ch in changes:
        boots = run_change(ch)
        v = judge(boots, None, budget_ms, tolerance_ms)
        s = v.cand
        regressed = (verdict.base is not None and verdict.base.worst_ms is not None and s.worst_ms is not None
                     and s.worst_ms > verdict.base.worst_ms + tolerance_ms)
        entry = {"change": ch.label(), "summary": s.to_json()}
        if not v.passed or regressed:
            verdict.guilty.append(entry)
        else:
            verdict.cleared.append(entry)
    del base_boots
    return verdict
