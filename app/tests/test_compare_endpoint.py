from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.services.batch_compare_service as batch_compare_service
import app.services.compare_service as compare_service
from app.main import app
from app.services.probe_selection import ProbeCandidate

FIXTURES = Path(__file__).parent / "fixtures"

FORWARD_TRACEROUTE_RAW = """traceroute to example.com (93.184.216.34), 5 hops max, 60 byte packets
 1  10.0.0.1 (10.0.0.1)  1.0 ms  1.1 ms  1.2 ms
 2  1.1.1.1 (1.1.1.1)  5.0 ms  5.1 ms  5.2 ms
 3  93.184.216.34 (93.184.216.34)  10.0 ms  10.1 ms  10.2 ms
"""

def _atlas_result(prb_id: int) -> dict:
    return {
        "prb_id": prb_id,
        "result": [
            {"hop": 1, "result": [{"from": "10.0.9.1", "rtt": 2.0}, {"from": "10.0.9.1", "rtt": 2.1}, {"x": "*"}]},
            {"hop": 2, "result": [{"from": "1.1.1.1", "rtt": 6.0}, {"from": "1.1.1.1", "rtt": 6.1}, {"from": "1.1.1.1", "rtt": 6.2}]},
            {"hop": 3, "result": [{"from": "198.51.100.9", "rtt": 12.0}, {"from": "198.51.100.9", "rtt": 12.1}, {"x": "*"}]},
        ],
    }


ATLAS_RESULT_RAW = _atlas_result(111)

ASN_MAP = {
    "10.0.0.1": None,
    "1.1.1.1": "AS13335",
    "93.184.216.34": "AS15133",
    "10.0.9.1": None,
    "198.51.100.9": "AS64500",
}


class FakeAsnService:
    def lookup(self, ip):
        return ASN_MAP.get(ip) if ip else None


class FakeAtlasClient:
    def fetch_probes_by_asn(self, asn):
        return [ProbeCandidate(probe_id=111, is_connected=True, asn_v4=asn)]

    def fetch_probes_near(self, lat, lon, radius_km=500, limit=20):
        return []

    def submit_traceroute_measurement(self, probe_ids, target, packets=3):
        return 999999

    def poll_for_result(self, measurement_id, timeout_s=90.0, poll_interval_s=2.0):
        return [ATLAS_RESULT_RAW]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(compare_service, "resolve_target", lambda target: "93.184.216.34")
    monkeypatch.setattr(compare_service, "run_traceroute", lambda ip: FORWARD_TRACEROUTE_RAW)
    monkeypatch.setattr(compare_service, "lookup_geolocation", lambda ip: (0.0, 0.0))
    monkeypatch.setattr(compare_service, "get_server_public_ip", lambda: "203.0.113.1")
    monkeypatch.setattr(compare_service, "AsnLookupService", FakeAsnService)
    monkeypatch.setattr(compare_service, "AtlasClient", FakeAtlasClient)
    monkeypatch.setattr(batch_compare_service, "AsnLookupService", FakeAsnService)
    monkeypatch.setattr(batch_compare_service, "AtlasClient", FakeAtlasClient)
    return TestClient(app)


def test_compare_happy_path_matches_spec_shape(client):
    resp = client.get("/compare", params={"target": "example.com"})
    assert resp.status_code == 200
    body = resp.json()

    assert body["target"] == "example.com"
    assert body["resolved_ip"] == "93.184.216.34"

    assert body["forward_path"][0] == {"hop": 1, "ip": "10.0.0.1", "asn": None, "rtt_ms": [1.0, 1.1, 1.2]}
    assert body["forward_path"][1]["asn"] == "AS13335"

    assert body["return_path"]["probe_id"] == 111
    assert body["return_path"]["probe_selection_tier"] == "same_asn"
    assert body["return_path"]["hops"][1]["asn"] == "AS13335"

    assert body["alignment"]["shared_asns"] == ["AS13335"]
    dp = body["alignment"]["divergence_point"]
    assert dp["after_asn"] == "AS13335"
    assert dp["forward_exits_via"] == "AS15133"
    assert dp["return_exits_via"] == "AS64500"

    assert "AS13335" in body["summary"]

    assert len(body["return_paths"]) == 1
    assert body["return_paths"][0]["probe_id"] == 111
    assert body["return_paths"][0]["probe_selection_tier"] == "same_asn"
    assert body["return_paths"][0]["alignment"] == body["alignment"]


def test_compare_multi_probe_returns_one_entry_per_probe(client, monkeypatch):
    class MultiProbeAtlasClient(FakeAtlasClient):
        def fetch_probes_by_asn(self, asn):
            return [
                ProbeCandidate(probe_id=111, is_connected=True, asn_v4=asn),
                ProbeCandidate(probe_id=222, is_connected=True, asn_v4=asn),
                ProbeCandidate(probe_id=333, is_connected=True, asn_v4=asn),
            ]

        def submit_traceroute_measurement(self, probe_ids, target, packets=3):
            assert probe_ids == [111, 222, 333]
            return 999999

        def poll_for_result(self, measurement_id, timeout_s=90.0, poll_interval_s=2.0):
            return [_atlas_result(111), _atlas_result(222), _atlas_result(333)]

    monkeypatch.setattr(compare_service, "AtlasClient", MultiProbeAtlasClient)
    resp = client.get("/compare", params={"target": "example.com", "probes": 3})
    assert resp.status_code == 200
    body = resp.json()

    assert len(body["return_paths"]) == 3
    assert [rp["probe_id"] for rp in body["return_paths"]] == [111, 222, 333]
    assert all(rp["probe_selection_tier"] == "same_asn" for rp in body["return_paths"])

    # legacy singular fields mirror the first (best) probe
    assert body["return_path"]["probe_id"] == 111
    assert body["alignment"] == body["return_paths"][0]["alignment"]


def test_compare_multi_probe_skips_probes_missing_from_results(client, monkeypatch):
    class PartialResultsAtlasClient(FakeAtlasClient):
        def fetch_probes_by_asn(self, asn):
            return [
                ProbeCandidate(probe_id=111, is_connected=True, asn_v4=asn),
                ProbeCandidate(probe_id=222, is_connected=True, asn_v4=asn),
            ]

        def submit_traceroute_measurement(self, probe_ids, target, packets=3):
            return 999999

        def poll_for_result(self, measurement_id, timeout_s=90.0, poll_interval_s=2.0):
            return [_atlas_result(111)]  # probe 222 never responded

    monkeypatch.setattr(compare_service, "AtlasClient", PartialResultsAtlasClient)
    resp = client.get("/compare", params={"target": "example.com", "probes": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["return_paths"]) == 1
    assert body["return_paths"][0]["probe_id"] == 111


def test_compare_own_probe_selected_first_when_configured(client, monkeypatch):
    class OwnProbeAtlasClient(FakeAtlasClient):
        def fetch_probe_by_id(self, probe_id):
            assert probe_id == 999
            return ProbeCandidate(probe_id=999, is_connected=True)

        def submit_traceroute_measurement(self, probe_ids, target, packets=3):
            assert probe_ids == [999]  # own probe alone fills count=1
            return 999999

        def poll_for_result(self, measurement_id, timeout_s=90.0, poll_interval_s=2.0):
            return [_atlas_result(999)]

    monkeypatch.setattr(compare_service.settings, "own_probe_id", 999)
    monkeypatch.setattr(compare_service, "AtlasClient", OwnProbeAtlasClient)
    resp = client.get("/compare", params={"target": "example.com"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["return_path"]["probe_id"] == 999
    assert body["return_path"]["probe_selection_tier"] == "own_probe"


def test_compare_own_probe_disconnected_falls_back_to_same_asn(client, monkeypatch):
    class DisconnectedOwnProbeAtlasClient(FakeAtlasClient):
        def fetch_probe_by_id(self, probe_id):
            return ProbeCandidate(probe_id=999, is_connected=False)

    monkeypatch.setattr(compare_service.settings, "own_probe_id", 999)
    monkeypatch.setattr(compare_service, "AtlasClient", DisconnectedOwnProbeAtlasClient)
    resp = client.get("/compare", params={"target": "example.com"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["return_path"]["probe_id"] == 111
    assert body["return_path"]["probe_selection_tier"] == "same_asn"


def test_compare_no_probe_available_returns_404(client, monkeypatch):
    class NoProbeAtlasClient(FakeAtlasClient):
        def fetch_probes_by_asn(self, asn):
            return []

    monkeypatch.setattr(compare_service, "AtlasClient", NoProbeAtlasClient)
    resp = client.get("/compare", params={"target": "example.com"})
    assert resp.status_code == 404


def test_compare_atlas_timeout_returns_504(client, monkeypatch):
    class TimeoutAtlasClient(FakeAtlasClient):
        def poll_for_result(self, measurement_id, timeout_s=90.0, poll_interval_s=2.0):
            return None

    monkeypatch.setattr(compare_service, "AtlasClient", TimeoutAtlasClient)
    resp = client.get("/compare", params={"target": "example.com"})
    assert resp.status_code == 504


def test_compare_unresolvable_hostname_returns_400(monkeypatch):
    monkeypatch.setattr(compare_service, "resolve_target", lambda target: (_ for _ in ()).throw(compare_service.CompareError(400, "nope")))
    client = TestClient(app)
    resp = client.get("/compare", params={"target": "not-a-real-host.invalid"})
    assert resp.status_code == 400


def test_compare_batch_happy_path_returns_one_entry_per_target(client):
    resp = client.get("/compare/batch", params={"targets": "example.com,example.org"})
    assert resp.status_code == 200
    body = resp.json()

    assert [r["target"] for r in body["results"]] == ["example.com", "example.org"]
    for entry in body["results"]:
        assert entry["error"] is None
        assert entry["result"]["resolved_ip"] == "93.184.216.34"


def test_compare_batch_partial_failure_does_not_abort_others(client, monkeypatch):
    def selective_resolve(target):
        if target == "bad.invalid":
            raise compare_service.CompareError(400, f"could not resolve target '{target}'")
        return "93.184.216.34"

    monkeypatch.setattr(compare_service, "resolve_target", selective_resolve)

    resp = client.get("/compare/batch", params={"targets": "good.example,bad.invalid"})
    assert resp.status_code == 200
    body = resp.json()

    assert [r["target"] for r in body["results"]] == ["good.example", "bad.invalid"]
    assert body["results"][0]["error"] is None
    assert body["results"][0]["result"] is not None
    assert body["results"][1]["result"] is None
    assert body["results"][1]["error"]["status_code"] == 400


def test_compare_batch_strips_whitespace_and_ignores_empty_entries(client):
    resp = client.get("/compare/batch", params={"targets": " example.com , , example.org "})
    assert resp.status_code == 200
    body = resp.json()
    assert [r["target"] for r in body["results"]] == ["example.com", "example.org"]


def test_compare_batch_too_many_targets_returns_400(client):
    resp = client.get("/compare/batch", params={"targets": "a,b,c,d,e,f"})
    assert resp.status_code == 400


def test_compare_batch_empty_targets_returns_400(client):
    resp = client.get("/compare/batch", params={"targets": ""})
    assert resp.status_code == 400
