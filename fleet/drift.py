"""Compare desired and live resource attributes."""
from __future__ import annotations


def detect(desired: dict[str, dict], live: dict[str, dict]) -> list[dict]:
    out = []
    for name, want in desired.items():
        have = live.get(name)
        if have is None:
            out.append({"resource": name, "kind": "missing"})
            continue
        for k, v in want.items():
            if have.get(k) != v:
                out.append({"resource": name, "kind": "manual-change", "attr": k, "desired": v, "live": have.get(k)})
    for name in live.keys() - desired.keys():
        out.append({"resource": name, "kind": "unmanaged"})
    return sorted(out, key=lambda d: (d["resource"], d["kind"]))
