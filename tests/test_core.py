from fleet.alerts import should_page
from fleet.drift import detect
from fleet.waves import plan, run

TARGETS = [f"c{i:02d}" for i in range(20)]


def test_waves_start_with_canary_and_respect_cap():
    w = plan(TARGETS, "c05")
    assert w[0] == ["c05"] and sum(len(x) for x in w) == 20
    assert max(len(x) for x in w) <= 5                       # 25% cap
    assert sorted(sum(w, [])) == sorted(TARGETS)


def test_run_halts_at_first_failed_wave():
    w = plan(TARGETS, "c00")
    r = run(w, lambda t: t != w[2][0])
    assert r["status"] == "halted" and r["wave"] == 3 and r["failed"] == [w[2][0]]
    assert len(r["applied"]) == len(w[0]) + len(w[1])


def test_drift_classification():
    d = detect({"a": {"size": 3}, "b": {"size": 1}}, {"a": {"size": 5}, "z": {}})
    assert [(x["resource"], x["kind"]) for x in d] == [("a", "manual-change"), ("b", "missing"), ("z", "unmanaged")]


def test_suppression_never_hides_real_errors():
    a = {"name": "PodRestart", "severity": "high"}
    assert not should_page(a, rollout_active=True, error_rate=0.001)
    assert should_page(a, rollout_active=False, error_rate=0.001)
    assert should_page(a, rollout_active=True, error_rate=0.2)
