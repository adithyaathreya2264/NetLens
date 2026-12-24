import time

import httpx

from app.config import settings
from app.services.geolocation import haversine_km
from app.services.probe_selection import ProbeCandidate
from app.services.traceroute_parser import Hop

ATLAS_BASE = "https://atlas.ripe.net/api/v2"


class AtlasError(RuntimeError):
    pass


class AtlasClient:
    def __init__(self, client: httpx.Client | None = None):
        headers = {"Authorization": f"Key {settings.ripe_atlas_api_key}"}
        self._client = client or httpx.Client(base_url=ATLAS_BASE, headers=headers, timeout=30.0)

    def fetch_probe_by_id(self, probe_id: int) -> ProbeCandidate | None:
        resp = self._client.get(f"/probes/{probe_id}/")
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return _parse_probe(resp.json())

    def fetch_probes_by_asn(self, asn: int, limit: int = 20) -> list[ProbeCandidate]:
        resp = self._client.get("/probes/", params={"asn_v4": asn, "status": 1, "page_size": limit})
        resp.raise_for_status()
        return [_parse_probe(p) for p in resp.json().get("results", [])]

    def fetch_probes_near(self, lat: float, lon: float, radius_km: float = 500, limit: int = 20) -> list[ProbeCandidate]:
        resp = self._client.get(
            "/probes/",
            params={"radius": f"{lat},{lon}:{radius_km}", "status": 1, "page_size": limit},
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        candidates = [_parse_probe(p) for p in results]
        for candidate, raw in zip(candidates, results):
            coords = (raw.get("geometry") or {}).get("coordinates")
            if coords and len(coords) == 2:
                probe_lon, probe_lat = coords
                candidate.distance_km = haversine_km(lat, lon, probe_lat, probe_lon)
        return candidates

    def submit_traceroute_measurement(self, probe_ids: list[int], target: str, packets: int = 3) -> int:
        body = {
            "definitions": [
                {
                    "target": target,
                    "description": "NetLens return-path traceroute",
                    "type": "traceroute",
                    "af": 4,
                    "protocol": "ICMP",
                    "packets": packets,
                    "is_oneoff": True,
                }
            ],
            "probes": [{"type": "probes", "value": ",".join(str(p) for p in probe_ids), "requested": len(probe_ids)}],
        }
        resp = self._client.post("/measurements/", json=body)
        if resp.status_code == 400:
            raise AtlasError(f"measurement request rejected: {resp.text}")
        resp.raise_for_status()
        return resp.json()["measurements"][0]

    def poll_for_result(self, measurement_id: int, timeout_s: float = 90.0, poll_interval_s: float = 2.0) -> list[dict] | None:
        start = time.monotonic()
        while time.monotonic() - start < timeout_s:
            resp = self._client.get(f"/measurements/{measurement_id}/results/")
            resp.raise_for_status()
            results = resp.json()
            if results:
                return results
            time.sleep(poll_interval_s)
        return None


def group_results_by_probe(results: list[dict]) -> dict[int, dict]:
    """Map probe id -> its result entry. A multi-probe measurement's results list
    interleaves entries from all requested probes; a probe that never responded
    simply has no entry here rather than raising."""
    return {entry["prb_id"]: entry for entry in results if "prb_id" in entry}


def _parse_probe(raw: dict) -> ProbeCandidate:
    status = raw.get("status") or {}
    return ProbeCandidate(
        probe_id=raw["id"],
        is_connected=status.get("name") == "Connected",
        asn_v4=raw.get("asn_v4"),
        country_code=raw.get("country_code"),
    )


def parse_atlas_result_to_hops(measurement_result: dict) -> list[Hop]:
    hops: list[Hop] = []
    for hop_entry in measurement_result.get("result", []):
        hop_num = hop_entry.get("hop")
        canonical_ip: str | None = None
        rtts: list[float | None] = []

        for probe_result in hop_entry.get("result", []):
            if "from" in probe_result and "rtt" in probe_result:
                if canonical_ip is None:
                    canonical_ip = probe_result["from"]
                rtts.append(probe_result["rtt"])
            else:
                rtts.append(None)

        hops.append(Hop(hop=hop_num, ip=canonical_ip, rtt_ms=rtts))

    return hops
