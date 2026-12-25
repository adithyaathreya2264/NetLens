import httpx
import pytest

from app.services.atlas_client import AtlasClient, AtlasError, group_results_by_probe, parse_atlas_result_to_hops


def make_client(handler):
    return AtlasClient(client=httpx.Client(transport=httpx.MockTransport(handler), base_url="https://atlas.ripe.net/api/v2"))


def test_fetch_probe_by_id_returns_parsed_candidate():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/probes/999/")
        return httpx.Response(200, json={"id": 999, "asn_v4": 64500, "country_code": "US", "status": {"id": 1, "name": "Connected"}})

    client = make_client(handler)
    candidate = client.fetch_probe_by_id(999)
    assert candidate.probe_id == 999
    assert candidate.is_connected is True


def test_fetch_probe_by_id_returns_none_on_404():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"detail": "not found"}})

    client = make_client(handler)
    assert client.fetch_probe_by_id(999) is None


def test_fetch_probes_by_asn_parses_connected_status():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["asn_v4"] == "15169"
        return httpx.Response(
            200,
            json={
                "results": [
                    {"id": 1001, "asn_v4": 15169, "country_code": "US", "status": {"id": 1, "name": "Connected"}},
                    {"id": 1002, "asn_v4": 15169, "country_code": "US", "status": {"id": 2, "name": "Disconnected"}},
                ]
            },
        )

    client = make_client(handler)
    candidates = client.fetch_probes_by_asn(15169)
    assert len(candidates) == 2
    assert candidates[0].probe_id == 1001
    assert candidates[0].is_connected is True
    assert candidates[1].is_connected is False


def test_fetch_probes_near_computes_distance_from_geometry():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "radius" in request.url.params
        return httpx.Response(
            200,
            json={
                "results": [
                    # same point as the search origin -> distance should be ~0
                    {"id": 5, "status": {"id": 1, "name": "Connected"}, "geometry": {"coordinates": [4.90, 52.37]}},
                ]
            },
        )

    client = make_client(handler)
    candidates = client.fetch_probes_near(52.37, 4.90, radius_km=100)
    assert candidates[0].probe_id == 5
    assert candidates[0].distance_km == pytest.approx(0.0, abs=0.01)


def test_fetch_probes_near_missing_geometry_leaves_distance_none():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [{"id": 5, "status": {"id": 1, "name": "Connected"}}]})

    client = make_client(handler)
    candidates = client.fetch_probes_near(52.37, 4.90, radius_km=100)
    assert candidates[0].distance_km is None


def test_submit_traceroute_measurement_returns_id():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        return httpx.Response(200, json={"measurements": [7654321]})

    client = make_client(handler)
    assert client.submit_traceroute_measurement(probe_ids=[1001], target="203.0.113.5") == 7654321


def test_submit_traceroute_measurement_raises_on_400():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"detail": "not enough credit"}})

    client = make_client(handler)
    with pytest.raises(AtlasError):
        client.submit_traceroute_measurement(probe_ids=[1001], target="203.0.113.5")


def test_submit_traceroute_measurement_joins_multiple_probe_ids():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content)
        captured["probes"] = body["probes"][0]
        return httpx.Response(200, json={"measurements": [42]})

    client = make_client(handler)
    client.submit_traceroute_measurement(probe_ids=[1001, 1002, 1003], target="203.0.113.5")
    assert captured["probes"] == {"type": "probes", "value": "1001,1002,1003", "requested": 3}


def test_poll_for_result_returns_immediately_when_ready():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"prb_id": 1001, "result": []}])

    client = make_client(handler)
    result = client.poll_for_result(measurement_id=1, timeout_s=5, poll_interval_s=0.01)
    assert result == [{"prb_id": 1001, "result": []}]


def test_poll_for_result_times_out_when_empty():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[])

    client = make_client(handler)
    result = client.poll_for_result(measurement_id=1, timeout_s=0.05, poll_interval_s=0.02)
    assert result is None


def test_parse_atlas_result_to_hops_normal_and_timeout_probes():
    raw = {
        "result": [
            {
                "hop": 1,
                "result": [
                    {"from": "192.168.1.1", "rtt": 0.5},
                    {"from": "192.168.1.1", "rtt": 0.6},
                    {"x": "*"},
                ],
            },
            {
                "hop": 2,
                "result": [{"x": "*"}, {"x": "*"}, {"x": "*"}],
            },
        ]
    }
    hops = parse_atlas_result_to_hops(raw)
    assert hops[0].hop == 1
    assert hops[0].ip == "192.168.1.1"
    assert hops[0].rtt_ms == [0.5, 0.6, None]
    assert hops[1].hop == 2
    assert hops[1].ip is None
    assert hops[1].rtt_ms == [None, None, None]


def test_group_results_by_probe_keys_by_prb_id():
    results = [
        {"prb_id": 1001, "result": [{"hop": 1, "result": []}]},
        {"prb_id": 1002, "result": [{"hop": 1, "result": []}]},
    ]
    grouped = group_results_by_probe(results)
    assert set(grouped.keys()) == {1001, 1002}
    assert grouped[1001]["prb_id"] == 1001


def test_group_results_by_probe_skips_entries_without_prb_id():
    results = [{"prb_id": 1001, "result": []}, {"result": []}]
    grouped = group_results_by_probe(results)
    assert set(grouped.keys()) == {1001}


def test_group_results_by_probe_handles_empty_list():
    assert group_results_by_probe([]) == {}
