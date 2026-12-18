"""Rollout wave planning with a blast-radius cap."""
from __future__ import annotations

import math


def plan(targets: list[str], canary: str, max_pct: float = 0.25, first_pct: float = 0.1) -> list[list[str]]:
    if canary not in targets:
        raise ValueError("canary must be one of the targets")
    rest = [t for t in sorted(targets) if t != canary]
    waves = [[canary]]
    cap = max(1, math.floor(len(targets) * max_pct))
    i, size = 0, max(1, math.ceil(len(targets) * first_pct))
    while i < len(rest):
        size = min(size, cap)
        waves.append(rest[i:i + size])
        i += size
        size *= 2
    return waves


def run(waves: list[list[str]], apply) -> dict:
    done = []
    for n, w in enumerate(waves, 1):
        failed = [t for t in w if not apply(t)]
        if failed:
            return {"status": "halted", "wave": n, "failed": failed, "applied": done}
        done.extend(w)
    return {"status": "complete", "applied": done}
