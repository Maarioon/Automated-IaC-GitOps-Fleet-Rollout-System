"""Rollout-aware alert suppression: hide known noise, never hide real degradation."""
from __future__ import annotations

NOISY = {"PodRestart", "TargetDeregistered", "AutoscalingEvent"}


def should_page(alert: dict, rollout_active: bool, error_rate: float, max_error_rate: float = 0.02) -> bool:
    if error_rate > max_error_rate:
        return True                                  # sustained degradation always pages
    if rollout_active and alert["name"] in NOISY:
        return False
    return alert.get("severity") in ("critical", "high")
