from dataclasses import dataclass


@dataclass
class AlignedHop:
    hop: int
    ip: str | None
    asn: str | None
    rtt_ms: list[float | None]


@dataclass
class DivergencePoint:
    after_asn: str | None
    forward_exits_via: str | None
    return_exits_via: str | None


@dataclass
class AlignmentResult:
    shared_asns: list[str]
    divergence_point: DivergencePoint | None


def _ordered_unique_asns(hops: list[AlignedHop]) -> list[str]:
    seen: dict[str, None] = {}
    for h in hops:
        if h.asn is not None and h.asn not in seen:
            seen[h.asn] = None
    return list(seen.keys())


def _last_index_of_asn(hops: list[AlignedHop], asn: str) -> int:
    for i in range(len(hops) - 1, -1, -1):
        if hops[i].asn == asn:
            return i
    raise ValueError(f"{asn} not present in hop sequence")


def _next_distinct_asn(hops: list[AlignedHop], after_index: int, exclude_asn: str) -> str | None:
    for h in hops[after_index + 1 :]:
        if h.asn is not None and h.asn != exclude_asn:
            return h.asn
    return None


def align_paths(forward: list[AlignedHop], return_path: list[AlignedHop]) -> AlignmentResult:
    forward_asns = set(_ordered_unique_asns(forward))
    return_asns = set(_ordered_unique_asns(return_path))
    shared = forward_asns & return_asns

    if not shared:
        return AlignmentResult(shared_asns=[], divergence_point=None)

    # Anchor = the shared ASN that appears latest along the forward path — the
    # deepest point (from the source's perspective) where the two paths still agree.
    anchor = max(shared, key=lambda asn: _last_index_of_asn(forward, asn))

    forward_anchor_idx = _last_index_of_asn(forward, anchor)
    return_anchor_idx = _last_index_of_asn(return_path, anchor)

    forward_exits_via = _next_distinct_asn(forward, forward_anchor_idx, anchor)
    return_exits_via = _next_distinct_asn(return_path, return_anchor_idx, anchor)

    shared_ordered = [asn for asn in _ordered_unique_asns(forward) if asn in shared]

    return AlignmentResult(
        shared_asns=shared_ordered,
        divergence_point=DivergencePoint(
            after_asn=anchor,
            forward_exits_via=forward_exits_via,
            return_exits_via=return_exits_via,
        ),
    )


def generate_summary(alignment: AlignmentResult) -> str:
    if alignment.divergence_point is None:
        return "Forward and return paths share no common ASN in this sample; no comparison point is available."

    dp = alignment.divergence_point

    if dp.forward_exits_via is None and dp.return_exits_via is None:
        return f"Forward and return traffic both cross {dp.after_asn}; neither path shows further route beyond it in this sample."
    if dp.forward_exits_via is None:
        return f"Forward and return traffic both cross {dp.after_asn}; the forward path ends there, while the return path (as seen near the destination) continues via {dp.return_exits_via}."
    if dp.return_exits_via is None:
        return f"Forward and return traffic both cross {dp.after_asn}; the return path (as seen near the destination) ends there, while the forward path continues via {dp.forward_exits_via}."

    return (
        f"Forward and return traffic both cross {dp.after_asn}, then diverge — "
        f"forward exits via {dp.forward_exits_via}, return path (as seen near the destination) exits via {dp.return_exits_via}."
    )
