from dataclasses import dataclass
from typing import Literal

Tier = Literal["own_probe", "same_asn", "geo_fallback"]


@dataclass
class ProbeCandidate:
    probe_id: int
    is_connected: bool
    asn_v4: int | None = None
    country_code: str | None = None
    distance_km: float | None = None


@dataclass
class ProbeSelection:
    probe_id: int
    tier: Tier


def _connected(candidates: list[ProbeCandidate]) -> list[ProbeCandidate]:
    return [c for c in candidates if c.is_connected]


def _sort_by_distance(candidates: list[ProbeCandidate]) -> list[ProbeCandidate]:
    return sorted(candidates, key=lambda c: c.distance_km if c.distance_km is not None else float("inf"))


def select_probe(
    same_asn_candidates: list[ProbeCandidate],
    geo_candidates: list[ProbeCandidate],
) -> ProbeSelection | None:
    connected_same_asn = _connected(same_asn_candidates)
    if connected_same_asn:
        return ProbeSelection(probe_id=connected_same_asn[0].probe_id, tier="same_asn")

    connected_geo = _sort_by_distance(_connected(geo_candidates))
    if connected_geo:
        return ProbeSelection(probe_id=connected_geo[0].probe_id, tier="geo_fallback")

    return None


def select_probes(
    same_asn_candidates: list[ProbeCandidate],
    geo_candidates: list[ProbeCandidate],
    count: int = 1,
    own_probe: ProbeCandidate | None = None,
) -> list[ProbeSelection]:
    """Fill up to `count` probes: the user's own probe first (if connected), then
    same-ASN candidates, then nearest geo-fallback candidates for any remaining
    slots. Returns fewer than `count` if not enough connected candidates exist —
    never pads or duplicates."""
    selections: list[ProbeSelection] = []
    chosen_ids: set[int] = set()

    if own_probe is not None and own_probe.is_connected and len(selections) < count:
        selections.append(ProbeSelection(probe_id=own_probe.probe_id, tier="own_probe"))
        chosen_ids.add(own_probe.probe_id)

    for c in _connected(same_asn_candidates):
        if len(selections) >= count:
            break
        if c.probe_id in chosen_ids:
            continue
        selections.append(ProbeSelection(probe_id=c.probe_id, tier="same_asn"))
        chosen_ids.add(c.probe_id)

    if len(selections) < count:
        for c in _sort_by_distance(_connected(geo_candidates)):
            if len(selections) >= count:
                break
            if c.probe_id in chosen_ids:
                continue
            selections.append(ProbeSelection(probe_id=c.probe_id, tier="geo_fallback"))
            chosen_ids.add(c.probe_id)

    return selections
