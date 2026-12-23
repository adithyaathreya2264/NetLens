from pydantic import BaseModel


class HopOut(BaseModel):
    hop: int
    ip: str | None
    asn: str | None
    rtt_ms: list[float | None]


class ReturnPathOut(BaseModel):
    probe_id: int
    probe_selection_tier: str
    hops: list[HopOut]


class DivergencePointOut(BaseModel):
    after_asn: str | None
    forward_exits_via: str | None
    return_exits_via: str | None


class AlignmentOut(BaseModel):
    shared_asns: list[str]
    divergence_point: DivergencePointOut | None


class ReturnPathEntryOut(BaseModel):
    probe_id: int
    probe_selection_tier: str
    hops: list[HopOut]
    alignment: AlignmentOut


class CompareResponse(BaseModel):
    target: str
    resolved_ip: str
    forward_path: list[HopOut]
    return_path: ReturnPathOut
    alignment: AlignmentOut
    summary: str
    return_paths: list[ReturnPathEntryOut]


class BatchErrorOut(BaseModel):
    status_code: int
    detail: str


class BatchCompareEntryOut(BaseModel):
    target: str
    result: CompareResponse | None
    error: BatchErrorOut | None


class BatchCompareResponse(BaseModel):
    results: list[BatchCompareEntryOut]
