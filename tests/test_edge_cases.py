import json
import math

import pytest

from lab.bundle import compute_digest, load_bundle
from lab.config import BUNDLES_DIR, REPO_ROOT
from lab.drift import psi
from lab.gate import REQUIRED_METRICS, decide
from lab.registry import LocalRegistry
from lab.release import AUDIT_FIELDS, decide_and_record


def test_digest_nested_order_and_absent_fields():
    data = {"tools": [{"parameters": {"a": 0, "b": 1}}]}
    assert compute_digest(data) == compute_digest({"tools": [{"parameters": {"b": 1, "a": 0}}]})
    assert compute_digest(data) != compute_digest({**data, "params": None})


@pytest.mark.parametrize("side", ["baseline", "candidate"])
@pytest.mark.parametrize("field", REQUIRED_METRICS)
def test_gate_missing_precedes_failure(metrics, policy, side, field):
    pair = {"baseline": metrics(), "candidate": metrics(tool_error_rate=1)}
    pair[side].pop(field)
    result = decide(**pair, policy=policy)
    assert result["decision"] == "INCONCLUSIVE"
    assert any(side in reason and field in reason for reason in result["reasons"])


def test_gate_limits_and_all_failures(metrics, policy):
    edge = metrics(n=15, judge_coverage=.9, json_valid_rate=.95, tool_error_rate=.05,
                   score=.78, p95_latency_ms=1300, cost_per_item_usd=.0002)
    assert decide(metrics(), edge, policy)["decision"] == "PASS"
    bad = metrics(json_valid_rate=.9, tool_error_rate=.1, score=.77,
                  p95_latency_ms=1301, cost_per_item_usd=.00021)
    assert len(decide(metrics(), bad, policy)["reasons"]) == 5
    for value in (None, 0, -1):
        assert decide(metrics(cost_per_item_usd=value), bad, policy)["decision"] == "INCONCLUSIVE"


def test_release_pause_invalid_override_then_promote(tmp_path, policy):
    registry = LocalRegistry(tmp_path / "registry.json")
    baseline = registry.register(load_bundle(BUNDLES_DIR / "v1.yaml"))
    registry.set_label(1)
    audit = tmp_path / "audit.jsonl"
    kwargs = dict(gate_result={"decision": "INCONCLUSIVE"}, registry=registry, baseline_entry=baseline,
                  audit_path=audit, policy=policy, dataset_version="test", evidence={}, actor="test",
                  candidate=load_bundle(REPO_ROOT / "scratch/v1-temp.yaml"))
    assert decide_and_record(**kwargs, release_id="a")["action"] == "paused"
    override = dict(name=policy["allowed_overrides"][0], reason="test", ticket="INC-2")
    with pytest.raises(ValueError):
        decide_and_record(**kwargs, release_id="b", override={**override, "reason": " "})
    assert registry.by_label()["version"] == 1
    record = decide_and_record(**kwargs, release_id="c", override=override)
    assert record["action"] == "override-promoted"
    assert record["production_version_after"] == 2
    assert set(record) == set(AUDIT_FIELDS)
    assert [json.loads(line)["release_id"] for line in audit.read_text().splitlines()] == ["a", "c"]


def test_psi_disjoint_and_identical():
    assert psi({"x": 1}, {"x": 1}) == 0
    assert psi({"x": 1}, {"y": 1}, eps=.01) == pytest.approx(1.98 * math.log(100))
