"""Reads mkifs build files and works out which lines a change touched.

A QNX build file is plain text: attribute lines in [brackets], file lines (`name=path`),
inline files (`name = { ... }`), and the startup script (`[+script] .script = { ... }`),
whose lines start processes in order. For the gate, what matters is the order and content of
the startup script and which lines a candidate change adds, removes or moves.
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass


@dataclass(frozen=True)
class Change:
    kind: str            # "added", "removed", "moved"
    text: str            # the build-file line, stripped
    old_line: int | None  # 1-based line number in the base file
    new_line: int | None  # 1-based line number in the candidate file

    def label(self) -> str:
        where = f"line {self.new_line}" if self.new_line else f"was line {self.old_line}"
        return f"{self.kind} ({where}): {self.text}"


def significant(line: str) -> bool:
    s = line.strip()
    return bool(s) and not s.startswith("#")


def changes(base: str, cand: str) -> list[Change]:
    """Lines added, removed or moved between two build files (comments and blanks ignored)."""
    a = base.splitlines()
    b = cand.splitlines()
    sm = difflib.SequenceMatcher(a=[x.strip() for x in a], b=[x.strip() for x in b], autojunk=False)
    added: list[tuple[int, str]] = []
    removed: list[tuple[int, str]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "delete"):
            removed += [(i + 1, a[i].strip()) for i in range(i1, i2) if significant(a[i])]
        if tag in ("replace", "insert"):
            added += [(j + 1, b[j].strip()) for j in range(j1, j2) if significant(b[j])]
    out: list[Change] = []
    rem_texts = {t: ln for ln, t in removed}
    used = set()
    for ln, t in added:
        if t in rem_texts and t not in used:
            out.append(Change("moved", t, rem_texts[t], ln))
            used.add(t)
        else:
            out.append(Change("added", t, None, ln))
    for ln, t in removed:
        if t not in used:
            out.append(Change("removed", t, ln, None))
    out.sort(key=lambda c: (c.new_line or c.old_line or 0))
    return out


def apply_only(base: str, cand: str, keep: Change) -> str:
    """The base file with just one change from the candidate applied (for attribution)."""
    a = base.splitlines()
    b = cand.splitlines()
    if keep.kind == "added":
        # insert after the candidate's preceding significant line, found in base
        prev = None
        for j in range(keep.new_line - 2, -1, -1):
            if significant(b[j]):
                prev = b[j].strip()
                break
        out = list(a)
        idx = 0
        if prev is not None:
            for i, line in enumerate(a):
                if line.strip() == prev:
                    idx = i + 1
                    break
        out.insert(idx, b[keep.new_line - 1])
        return "\n".join(out) + "\n"
    if keep.kind == "removed":
        out = [line for i, line in enumerate(a) if i != keep.old_line - 1]
        return "\n".join(out) + "\n"
    # moved: remove from old place, insert where the candidate has it
    without = [line for i, line in enumerate(a) if i != keep.old_line - 1]
    prev = None
    for j in range(keep.new_line - 2, -1, -1):
        if significant(b[j]) and b[j].strip() != keep.text:
            prev = b[j].strip()
            break
    idx = 0
    if prev is not None:
        for i, line in enumerate(without):
            if line.strip() == prev:
                idx = i + 1
                break
    without.insert(idx, b[keep.new_line - 1])
    return "\n".join(without) + "\n"
