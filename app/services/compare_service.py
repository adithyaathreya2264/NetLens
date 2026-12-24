import socket
from dataclasses import asdict

from app.config import settings
from app.services.alignment_engine import AlignedHop, align_paths, generate_summary
from app.services.asn_lookup import AsnLookupService
from app.services.atlas_client import AtlasClient, AtlasError, group_results_by_probe, parse_atlas_result_to_hops
from app.services.geolocation import lookup_geolocation
from app.services.probe_selection import select_probes
from app.services.server_ip import get_server_public_ip
from app.services.traceroute_parser import TracerouteError, parse_traceroute_output, run_traceroute


class CompareError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def resolve_target(target: str) -> str:
    try:
        return socket.gethostbyname(target)
    except socket.gaierror as exc:
        raise CompareError(400, f"could not resolve target '{target}': {exc}") from exc


def _enrich_with_asn(hops, asn_service: AsnLookupService) -> list[AlignedHop]:
    return [AlignedHop(hop=h.hop, ip=h.ip, asn=asn_service.lookup(h.ip), rtt_ms=h.rtt_ms) for h in hops]


def _alignment_dict(alignment) -> dict:
    return {
        "shared_asns": alignment.shared_asns,
        "divergence_point": asdict(alignment.divergence_point) if alignment.divergence_point else None,
    }


def run_compare(
    target: str,
    *,
    probe_count: int = 1,
    asn_service: AsnLookupService | None = None,
    atlas_client: AtlasClient | None = None,
) -> dict:
    asn_service = asn_service or AsnLookupService()
    atlas_client = atlas_client or AtlasClient()

    resolved_ip = resolve_target(target)

    try:
        forward_raw = run_traceroute(resolved_ip)
    except TracerouteError as exc:
        raise CompareError(502, str(exc)) from exc
    forward_aligned = _enrich_with_asn(parse_traceroute_output(forward_raw), asn_service)

    target_asn = asn_service.lookup(resolved_ip)

    same_asn_candidates = []
    if target_asn:
        same_asn_candidates = atlas_client.fetch_probes_by_asn(int(target_asn.removeprefix("AS")))

    geo_candidates = []
    geo = lookup_geolocation(resolved_ip)
    if geo:
        geo_candidates = atlas_client.fetch_probes_near(*geo)

    own_probe = None
    if settings.own_probe_id is not None:
        own_probe = atlas_client.fetch_probe_by_id(settings.own_probe_id)

    selections = select_probes(same_asn_candidates, geo_candidates, count=probe_count, own_probe=own_probe)
    if not selections:
        raise CompareError(404, "no RIPE Atlas probe available near the target (same-ASN or geo fallback)")

    server_ip = get_server_public_ip()
    try:
        measurement_id = atlas_client.submit_traceroute_measurement([s.probe_id for s in selections], server_ip)
    except AtlasError as exc:
        raise CompareError(502, f"RIPE Atlas measurement submission failed: {exc}") from exc

    results = atlas_client.poll_for_result(measurement_id)
    if not results:
        raise CompareError(504, "RIPE Atlas measurement did not return a result in time")

    results_by_probe = group_results_by_probe(results)

    return_paths = []
    alignments = []
    for selection in selections:
        result_entry = results_by_probe.get(selection.probe_id)
        if result_entry is None:
            continue  # this probe never returned a result; skip rather than fail the whole request
        return_aligned = _enrich_with_asn(parse_atlas_result_to_hops(result_entry), asn_service)
        alignment = align_paths(forward_aligned, return_aligned)
        return_paths.append(
            {
                "probe_id": selection.probe_id,
                "probe_selection_tier": selection.tier,
                "hops": [asdict(h) for h in return_aligned],
                "alignment": _alignment_dict(alignment),
            }
        )
        alignments.append(alignment)

    if not return_paths:
        raise CompareError(504, "none of the requested RIPE Atlas probes returned a result in time")

    best = return_paths[0]

    return {
        "target": target,
        "resolved_ip": resolved_ip,
        "forward_path": [asdict(h) for h in forward_aligned],
        "return_path": {
            "probe_id": best["probe_id"],
            "probe_selection_tier": best["probe_selection_tier"],
            "hops": best["hops"],
        },
        "alignment": best["alignment"],
        "summary": generate_summary(alignments[0]),
        "return_paths": return_paths,
    }
