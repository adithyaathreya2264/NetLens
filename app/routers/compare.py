from fastapi import APIRouter, HTTPException, Query

from app.schemas import BatchCompareResponse, CompareResponse
from app.services.batch_compare_service import DEFAULT_MAX_TARGETS, run_batch_compare
from app.services.compare_service import CompareError, run_compare

router = APIRouter()


@router.get("/compare", response_model=CompareResponse)
def compare(target: str = Query(..., min_length=1), probes: int = Query(1, ge=1, le=5)):
    try:
        return run_compare(target, probe_count=probes)
    except CompareError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/compare/batch", response_model=BatchCompareResponse)
def compare_batch(targets: str = Query(...), probes: int = Query(1, ge=1, le=5)):
    target_list = [t.strip() for t in targets.split(",") if t.strip()]
    try:
        return run_batch_compare(target_list, probe_count=probes, max_targets=DEFAULT_MAX_TARGETS)
    except CompareError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
