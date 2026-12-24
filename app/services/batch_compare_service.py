from concurrent.futures import ThreadPoolExecutor

from app.services.asn_lookup import AsnLookupService
from app.services.atlas_client import AtlasClient
from app.services.compare_service import CompareError, run_compare

# Deliberately capped and stateless: this endpoint compares a handful of targets
# in one request, nothing more. Not a dashboard, not scheduling, no persistence,
# no accounts/tenancy — see the spec's growth-path scope boundary.
DEFAULT_MAX_TARGETS = 5


def run_batch_compare(
    targets: list[str],
    *,
    probe_count: int = 1,
    max_targets: int = DEFAULT_MAX_TARGETS,
    asn_service: AsnLookupService | None = None,
    atlas_client: AtlasClient | None = None,
) -> dict:
    if not targets:
        raise CompareError(400, "at least one target is required")
    if len(targets) > max_targets:
        raise CompareError(400, f"too many targets: {len(targets)} (max {max_targets})")

    asn_service = asn_service or AsnLookupService()
    atlas_client = atlas_client or AtlasClient()

    def _run_one(target: str) -> dict:
        try:
            result = run_compare(target, probe_count=probe_count, asn_service=asn_service, atlas_client=atlas_client)
            return {"target": target, "result": result, "error": None}
        except CompareError as exc:
            return {"target": target, "result": None, "error": {"status_code": exc.status_code, "detail": exc.detail}}

    with ThreadPoolExecutor(max_workers=len(targets)) as executor:
        # run_compare blocks on subprocess (traceroute) and HTTP I/O (Atlas, RIPEstat),
        # not CPU, so threads are appropriate here — no async rewrite needed.
        futures = [executor.submit(_run_one, target) for target in targets]
        results = [future.result() for future in futures]  # submission order == input order

    return {"results": results}
