# reverse-traceroute-align

A small, dependency-free Python library that compares two AS-level network paths and reports where they agree and where they diverge.

It was extracted from [NetLens](../..), a tool that compares a forward traceroute against an inferred return-path traceroute (via a RIPE Atlas probe near the destination). This library is the reusable core of that comparison — it has no knowledge of NetLens, RIPE Atlas, or traceroute at all. It operates purely on two sequences of `{hop, ip, asn, rtt_ms}` records and can be reused against any two AS-level paths, regardless of how they were measured.

## Why ASN, not IP

Two traceroutes taken at different times, or of different destinations, or by different tools, will rarely share exact IP hops even when they follow effectively the same route — router IPs vary hop-to-hop for reasons unrelated to the route itself (interface addressing, per-packet load balancing), and hop *count* varies for structural reasons even along "the same" path. ASN is coarser but much more stable: it identifies which network operator is carrying the traffic, which is usually what you actually want to compare.

## What it does

Given two hop sequences, `align_paths()`:

1. Finds ASNs present in both sequences.
2. Picks an anchor: the shared ASN that occurs latest along the first sequence — the deepest point of agreement.
3. For each sequence independently, finds the next distinct ASN after its own occurrence of that anchor — the point where each path "exits" the shared route.

`generate_summary()` turns that into a plain-language sentence, e.g.:

> Forward and return traffic both cross AS13335, then diverge — forward exits via AS15133, return path (as seen near the destination) exits via AS64500.

No fault attribution — divergence is reported as a fact, not a diagnosis.

## Usage

```python
from reverse_traceroute_align import AlignedHop, align_paths, generate_summary

path_a = [
    AlignedHop(hop=1, ip="10.0.0.1", asn=None, rtt_ms=[1.0]),
    AlignedHop(hop=2, ip="1.1.1.1", asn="AS13335", rtt_ms=[5.0]),
    AlignedHop(hop=3, ip="93.184.216.34", asn="AS15133", rtt_ms=[10.0]),
]
path_b = [
    AlignedHop(hop=1, ip="10.0.9.1", asn=None, rtt_ms=[2.0]),
    AlignedHop(hop=2, ip="1.1.1.1", asn="AS13335", rtt_ms=[6.0]),
    AlignedHop(hop=3, ip="198.51.100.9", asn="AS64500", rtt_ms=[12.0]),
]

result = align_paths(path_a, path_b)
print(generate_summary(result))
```

## Data contract

- `AlignedHop(hop: int, ip: str | None, asn: str | None, rtt_ms: list[float | None])` — one hop. `ip`/`asn` are `None` for non-replies or unresolvable ASNs; `rtt_ms` entries are `None` for individual non-replying probes within that hop (never dropped — the caller decides how to render a miss).
- `align_paths(forward, return_path) -> AlignmentResult` — pure function, no I/O, no side effects.
- `AlignmentResult(shared_asns: list[str], divergence_point: DivergencePoint | None)`.
- `DivergencePoint(after_asn, forward_exits_via, return_exits_via)` — `after_asn` is the anchor ASN; the two `_exits_via` fields are `None` when that side's path ends exactly at the anchor with no further ASN observed.

## Requirements

None beyond the Python standard library (`dataclasses`). This is enforced by a test (`tests/test_alignment_engine.py::test_alignment_engine_has_zero_non_stdlib_imports`) that inspects the module's imports.

## Running the tests

```
cd contrib/reverse-traceroute-align
pytest tests/
```

## Status

This is a proposal artifact, packaged out of NetLens for evaluation as a potential contribution to RIPE's own tooling ecosystem (see [../../docs/upstream-proposal.md](../../docs/upstream-proposal.md)). It has not yet been submitted anywhere.
