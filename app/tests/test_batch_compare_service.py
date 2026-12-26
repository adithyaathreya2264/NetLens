import pytest

import app.services.batch_compare_service as batch_compare_service
from app.services.compare_service import CompareError


def fake_run_compare_factory(behavior: dict):
    """behavior maps target -> either a result dict or an Exception instance to raise."""

    def fake_run_compare(target, *, probe_count=1, asn_service=None, atlas_client=None):
        outcome = behavior[target]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return fake_run_compare


def test_batch_preserves_order_with_mixed_success_and_failure(monkeypatch):
    behavior = {
        "good.example": {"target": "good.example", "summary": "ok"},
        "bad.example": CompareError(400, "could not resolve target 'bad.example'"),
        "good2.example": {"target": "good2.example", "summary": "ok2"},
    }
    monkeypatch.setattr(batch_compare_service, "run_compare", fake_run_compare_factory(behavior))

    output = batch_compare_service.run_batch_compare(["good.example", "bad.example", "good2.example"])
    results = output["results"]

    assert [r["target"] for r in results] == ["good.example", "bad.example", "good2.example"]

    assert results[0]["result"] == behavior["good.example"]
    assert results[0]["error"] is None

    assert results[1]["result"] is None
    assert results[1]["error"] == {"status_code": 400, "detail": "could not resolve target 'bad.example'"}

    assert results[2]["result"] == behavior["good2.example"]
    assert results[2]["error"] is None


def test_batch_one_failure_does_not_abort_others(monkeypatch):
    behavior = {
        "a": CompareError(502, "traceroute failed"),
        "b": {"target": "b", "summary": "ok"},
    }
    monkeypatch.setattr(batch_compare_service, "run_compare", fake_run_compare_factory(behavior))

    output = batch_compare_service.run_batch_compare(["a", "b"])
    results = output["results"]

    assert results[0]["error"]["status_code"] == 502
    assert results[1]["result"] == behavior["b"]


def test_batch_enforces_max_targets_cap(monkeypatch):
    monkeypatch.setattr(batch_compare_service, "run_compare", fake_run_compare_factory({}))

    with pytest.raises(CompareError) as exc_info:
        batch_compare_service.run_batch_compare(["a", "b", "c", "d", "e", "f"], max_targets=5)
    assert exc_info.value.status_code == 400


def test_batch_rejects_empty_target_list(monkeypatch):
    monkeypatch.setattr(batch_compare_service, "run_compare", fake_run_compare_factory({}))

    with pytest.raises(CompareError) as exc_info:
        batch_compare_service.run_batch_compare([])
    assert exc_info.value.status_code == 400


def test_batch_single_target_within_cap_succeeds(monkeypatch):
    behavior = {"only.example": {"target": "only.example", "summary": "ok"}}
    monkeypatch.setattr(batch_compare_service, "run_compare", fake_run_compare_factory(behavior))

    output = batch_compare_service.run_batch_compare(["only.example"], max_targets=5)
    assert len(output["results"]) == 1
    assert output["results"][0]["result"] == behavior["only.example"]


def test_batch_all_five_targets_at_cap_succeed(monkeypatch):
    targets = [f"t{i}.example" for i in range(5)]
    behavior = {t: {"target": t, "summary": "ok"} for t in targets}
    monkeypatch.setattr(batch_compare_service, "run_compare", fake_run_compare_factory(behavior))

    output = batch_compare_service.run_batch_compare(targets, max_targets=5)
    assert [r["target"] for r in output["results"]] == targets
    assert all(r["error"] is None for r in output["results"])
