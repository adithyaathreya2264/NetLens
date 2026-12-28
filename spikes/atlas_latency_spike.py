"""
Phase 0 spike: measure real RIPE Atlas one-off traceroute turnaround time
and credit cost, to decide sync vs. async design for /compare.

Usage:
    .venv/Scripts/python.exe spikes/atlas_latency_spike.py [target] [runs]
"""

import sys
import time

import httpx

from app.config import settings

ATLAS_BASE = "https://atlas.ripe.net/api/v2"


def submit_measurement(client: httpx.Client, target: str) -> int:
    body = {
        "definitions": [
            {
                "target": target,
                "description": "NetLens Phase 0 latency spike",
                "type": "traceroute",
                "af": 4,
                "protocol": "ICMP",
                "packets": 3,
                "is_oneoff": True,
            }
        ],
        "probes": [{"type": "area", "value": "WW", "requested": 1}],
    }
    resp = client.post(f"{ATLAS_BASE}/measurements/", json=body)
    resp.raise_for_status()
    data = resp.json()
    return data["measurements"][0]


def poll_until_result(client: httpx.Client, measurement_id: int, timeout_s: float = 120.0):
    start = time.monotonic()
    while time.monotonic() - start < timeout_s:
        resp = client.get(f"{ATLAS_BASE}/measurements/{measurement_id}/results/")
        resp.raise_for_status()
        results = resp.json()
        if results:
            return results, time.monotonic() - start
        time.sleep(2)
    return None, time.monotonic() - start


def get_credit_balance(client: httpx.Client) -> int | None:
    resp = client.get(f"{ATLAS_BASE}/credits/")
    if resp.status_code != 200:
        return None
    return resp.json().get("current_balance")


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "google.com"
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 3

    if not settings.ripe_atlas_api_key:
        print("ERROR: RIPE_ATLAS_API_KEY not set in .env")
        sys.exit(1)

    headers = {"Authorization": f"Key {settings.ripe_atlas_api_key}"}
    with httpx.Client(headers=headers, timeout=30.0) as client:
        balance_before = get_credit_balance(client)
        print(f"Credit balance before: {balance_before}")

        latencies = []
        for i in range(runs):
            print(f"\n--- Run {i + 1}/{runs} against {target} ---")
            t0 = time.monotonic()
            measurement_id = submit_measurement(client, target)
            print(f"Submitted measurement {measurement_id}")
            results, elapsed = poll_until_result(client, measurement_id)
            total = time.monotonic() - t0
            if results is None:
                print(f"TIMED OUT waiting for result after {elapsed:.1f}s")
            else:
                print(f"Result available after {total:.1f}s (submit->result)")
                latencies.append(total)

        balance_after = get_credit_balance(client)
        print(f"\nCredit balance after: {balance_after}")
        if balance_before is not None and balance_after is not None:
            spent = balance_before - balance_after
            print(f"Total credits spent for {runs} run(s): {spent}")
            if latencies:
                print(f"Approx credits per measurement: {spent / len(latencies):.2f}")

        if latencies:
            print(f"\nLatencies: {[f'{l:.1f}s' for l in latencies]}")
            print(f"Min: {min(latencies):.1f}s  Max: {max(latencies):.1f}s  Avg: {sum(latencies)/len(latencies):.1f}s")


if __name__ == "__main__":
    main()
